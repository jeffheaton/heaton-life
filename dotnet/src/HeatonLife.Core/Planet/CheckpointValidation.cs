using System;
using System.Diagnostics.CodeAnalysis;

namespace HeatonLife.Planet
{
    // Validation only. Never change reservoir values in a saved history.
    public static class CheckpointValidation
    {
        private const double PoolEpsilon = 1e-13;
        private const double MeanMaterialEpsilon = 1e-9;

        private static void CheckArray(string name, [NotNull] double[]? values, int n,
                                       double minimum = -PoolEpsilon, double maximum = double.MaxValue)
        {
            if (values == null || values.Length != n)
                throw new ArgumentException($"Checkpoint {name} must have one value per region");
            foreach (double x in values)
                if (!(minimum <= x && x <= maximum))
                    throw new ArgumentException($"Invalid checkpoint {name} value");
        }

        public static void Validate(PlanetConfig config, Biosphere bio, long anchorYear, int lineageCap = 0)
            => Validate(config, bio, anchorYear, lineageCap,
                        bio?.prey_composition != null ? Engine.NutritionModel : bio?.civilizations != null ? Engine.SpeciesModel : bio?.grazing_flux != null ? Engine.DispersalModel :
                        bio?.knowledge_received != null ? Engine.CultureModel : Engine.PreviousModel,
                        bio?.communication_works != null && Array.Exists(bio.communication_works, c => c > 0) ? "two_uses" : "baseline");

        internal static void Validate(PlanetConfig config, Biosphere bio, long anchorYear, int lineageCap, string model, string variant)
        {
            int n = config.bands * config.sectors;
            SpeciesValidation.Validate(bio, config, n, anchorYear, model);
            bool culture = Engine.HasCulture(model);
            bool twoUses = variant == "two_uses" || variant == "two_uses_no_exchange";
            if (bio == null || bio.lineages == null)
                throw new ArgumentException("Checkpoint requires a biosphere and lineage list");
            if (bio.atmospheric_co2_ppm.HasValue && !(bio.atmospheric_co2_ppm >= CarbonCycle.MinimumPpm && bio.atmospheric_co2_ppm <= CarbonCycle.MaximumPpm))
                throw new ArgumentException("Atmospheric CO2 must be between 1 and 1,000,000 ppm.");
            if (bio.capacity_refusals < 0)
                throw new ArgumentException("Invalid checkpoint capacity refusal count");

            CheckArray("resource", bio.resource, n);
            CheckArray("rock", bio.rock, n);
            CheckArray("infrastructure", bio.infrastructure, n);
            CheckArray("trace", bio.trace, n);
            CheckArray("knowledge", bio.knowledge, n, maximum: 1 + PoolEpsilon);
            CheckArray("primary_flux", bio.primary_flux, n);
            CheckArray("construction_flux", bio.construction_flux, n);
            if (Engine.HasFeeding(model))
            {
                CheckArray("grazing_flux", bio.grazing_flux, n, minimum: 0);
                CheckArray("communication_works", bio.communication_works, n, minimum: 0);
                for (int i = 0; i < n; i++)
                    if (bio.communication_works[i] > bio.infrastructure[i] + PoolEpsilon ||
                        (!twoUses && bio.communication_works[i] != 0))
                        throw new ArgumentException("Invalid communication share of regional construction");
            }
            else if (bio.grazing_flux != null || bio.communication_works != null)
                throw new ArgumentException("Grazing observations and communication works require model 0.4.0");
            if (culture)
            {
                // Contact and positive knowledge difference are each at most one.
                double elapsed = anchorYear / 1_000_000.0 * (twoUses ? 2 : 1);
                double limit = 0.02 * (n / 24.0) * elapsed;
                double maximum = anchorYear == 0 ? 0 : limit + 1e-9 * Math.Max(1.0, limit);
                if (Engine.HasSphere(model)) maximum = double.MaxValue;
                if (variant == "no_exchange" || variant == "two_uses_no_exchange") maximum = 0;
                CheckArray("knowledge_received", bio.knowledge_received, 4 * n, minimum: 0, maximum: maximum);
                if (Engine.HasSphere(model)) KnowledgeFront.ValidateReceipts(config, bio.knowledge_received, elapsed);
                for (int i = 0; i < config.sectors; i++)
                {
                    if (bio.knowledge_received[4 * i + 2] != 0 ||
                        bio.knowledge_received[4 * (n - config.sectors + i) + 3] != 0)
                        throw new ArgumentException("Knowledge cannot arrive across a polar boundary");
                }
            }
            else if (bio.knowledge_received != null)
                throw new ArgumentException("Knowledge contact records require model 0.3.0");
            double material = PlanetMath.Sum(bio.resource) / n + PlanetMath.Sum(bio.rock) / n
                            + PlanetMath.Sum(bio.infrastructure) / n + PlanetMath.Sum(bio.trace) / n;

            int alive = 0;
            var standing = culture ? new double[n] : null;
            var buried = culture ? new double[n] : null;
            long previousBirth = 0;
            for (int i = 0; i < bio.lineages.Count; i++)
            {
                var lin = bio.lineages[i];
                if (lin == null || lin.id != i + 1)
                    throw new ArgumentException("Checkpoint lineage IDs must be consecutive in birth order");
                if (lin.parent_id < 0 || lin.parent_id >= lin.id)
                    throw new ArgumentException("Checkpoint lineage must reference an earlier parent or zero");
                if (lin.birth_year < previousBirth || lin.birth_year > anchorYear)
                    throw new ArgumentException("Invalid checkpoint lineage birth year");
                previousBirth = lin.birth_year;
                if (lin.birth_cell < 0 || lin.birth_cell >= n)
                    throw new ArgumentException("Invalid checkpoint lineage birth region");
                if (Engine.HasFeeding(model))
                {
                    CheckArray("primary_intake", lin.primary_intake, n, minimum: 0);
                    CheckArray("grazing_intake", lin.grazing_intake, n, minimum: 0);
                }
                else if (lin.primary_intake != null || lin.grazing_intake != null)
                    throw new ArgumentException("Lineage feeding observations require model 0.4.0");
                if (double.IsNaN(lin.optimum_k) || double.IsInfinity(lin.optimum_k)
                    || !(lin.skill >= 0 && lin.skill <= 1 && lin.trophic >= 0 && lin.trophic <= 1))
                    throw new ArgumentException("Invalid checkpoint lineage trait");
                if (culture)
                {
                    if (!(lin.learning >= 0 && lin.learning <= 1 && lin.mobility >= 0 && lin.mobility <= 1))
                        throw new ArgumentException("Missing or invalid checkpoint mobility or learning");
                    CheckArray("standing_built", lin.standing_built, n, minimum: 0);
                    CheckArray("buried_built", lin.buried_built, n, minimum: 0);
                    for (int cell = 0; cell < n; cell++)
                    {
                        standing![cell] += lin.standing_built[cell];
                        buried![cell] += lin.buried_built[cell];
                    }
                }
                else if (lin.mobility.HasValue || lin.learning.HasValue ||
                         lin.standing_built != null || lin.buried_built != null)
                    throw new ArgumentException("Independent traits and builder records require model 0.3.0");
                if (lin.parent_id > 0)
                {
                    var parent = bio.lineages[lin.parent_id - 1];
                    if (Math.Abs(lin.optimum_k - parent.optimum_k) > 12 + PoolEpsilon)
                        throw new ArgumentException("Checkpoint optimum exceeds the inherited mutation range");
                }
                else if (lin.optimum_k < 285 || lin.optimum_k > 313)
                    throw new ArgumentException("Checkpoint founder optimum outside the origin range");
                CheckArray("biomass", lin.biomass, n, minimum: 0);
                double total = PlanetMath.Sum(lin.biomass);
                if ((total == 0) != lin.extinct)
                    throw new ArgumentException("Checkpoint extinction status disagrees with biomass");
                if (!lin.extinct) alive++;
                material += total / n;
            }
            if (lineageCap > 0 && alive > lineageCap)
                throw new ArgumentException("Checkpoint exceeds simultaneous lineage capacity");
            if (culture)
            {
                for (int i = 0; i < n; i++)
                {
                    if (Math.Abs(standing![i] - bio.infrastructure[i]) > MeanMaterialEpsilon ||
                        Math.Abs(buried![i] - bio.trace[i]) > MeanMaterialEpsilon)
                        throw new ArgumentException("Lineage construction records must sum to the regional inventories");
                }
            }
            if (Math.Abs(material - 3.0) > MeanMaterialEpsilon)
                throw new ArgumentException("Checkpoint mean material is inconsistent with the closed inventory");
        }
    }
}
