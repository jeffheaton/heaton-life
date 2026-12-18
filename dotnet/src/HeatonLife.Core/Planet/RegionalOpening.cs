using System;
using System.Collections.Generic;
using System.Linq;

namespace HeatonLife.Planet
{
    /// <summary>A dated regional survey from which the normal model can run forward and replay.</summary>
    [Serializable]
    public sealed partial class RegionalOpening
    {
        public long age_years, biosphere_duration_years;
        public double greenhouse_k = 33;
        public int? calendar_year;
        public double? atmospheric_co2_ppm;
        public double[] elevation_km = Array.Empty<double>();
        public double[]? regional_temperature_k;
        public SpeciesTemplate[]? species;
        public double[]? producer_biomass, consumer_biomass, settlement_density;
        public double[]? buried_works, standing_ruins;

        internal RegionalOpening Clone()
        {
            var copy = (RegionalOpening)MemberwiseClone();
            copy.species = species?.Select(t => t.Copy()).ToArray();
            copy.elevation_km = (double[])elevation_km.Clone();
            copy.regional_temperature_k = (double[]?)regional_temperature_k?.Clone();
            copy.producer_biomass = (double[]?)producer_biomass?.Clone();
            copy.consumer_biomass = (double[]?)consumer_biomass?.Clone();
            copy.settlement_density = (double[]?)settlement_density?.Clone();
            copy.buried_works = (double[]?)buried_works?.Clone();
            copy.standing_ruins = (double[]?)standing_ruins?.Clone();
            return copy;
        }

        internal static bool Same(RegionalOpening? a, RegionalOpening? b)
        {
            if (a == null || b == null) return a == b;
            static bool Equal(double[]? x, double[]? y) =>
                x == null || y == null ? x == y : x.SequenceEqual(y);
            return a.age_years == b.age_years && a.calendar_year == b.calendar_year && a.greenhouse_k == b.greenhouse_k
                && a.atmospheric_co2_ppm == b.atmospheric_co2_ppm
                && a.biosphere_duration_years == b.biosphere_duration_years
                && (a.species == null || b.species == null ? a.species == b.species : a.species.Length == b.species.Length && a.species.Select((t, i) => t.Same(b.species[i])).All(v => v))
                && Equal(a.elevation_km, b.elevation_km) && Equal(a.producer_biomass, b.producer_biomass)
                && Equal(a.regional_temperature_k, b.regional_temperature_k)
                && Equal(a.consumer_biomass, b.consumer_biomass) && Equal(a.settlement_density, b.settlement_density)
                && Equal(a.buried_works, b.buried_works) && Equal(a.standing_ruins, b.standing_ruins);
        }

        internal void Validate(int cells)
        {
            if (atmospheric_co2_ppm.HasValue) CarbonCycle.Validate(atmospheric_co2_ppm.Value);
            if (age_years < 0 || age_years > Engine.MaxYear || biosphere_duration_years < 0
                || biosphere_duration_years > age_years || !(greenhouse_k >= 0 && greenhouse_k <= 100))
                throw new ArgumentException("Invalid regional opening age, ecological duration or greenhouse warming");
            void Check(double[]? values, double min, double max, string name)
            {
                if (values == null || values.Length != cells || Array.Exists(values, v => !(v >= min && v <= max)))
                    throw new ArgumentException("Invalid regional opening field: " + name);
            }
            if (species != null)
            {
                foreach (var t in species)
                {
                    SpeciesEcology.ValidateTemplate(t);
                    if ((t.society_names == null) != (t.regional_societies == null) ||
                        t.society_names != null && (!t.intelligent || t.stock != "settlement" || t.society_names.Length == 0 ||
                        t.society_names.Any(string.IsNullOrWhiteSpace) || t.society_names.Distinct().Count() != t.society_names.Length ||
                        t.regional_societies!.Length != cells || t.regional_societies.Any(id => id < 0 || id > t.society_names.Length)))
                        throw new ArgumentException("Invalid surveyed settlement affiliations.");
                    ValidateCivicCounts(t, cells);
                    if (t.regional_individuals != null)
                    {
                        Check(t.regional_individuals, 0, double.MaxValue, nameof(t.regional_individuals));
                        if (!t.individuals.HasValue || Math.Abs(t.regional_individuals.Sum() - t.individuals.Value) > 0.001)
                            throw new ArgumentException("Regional population counts must sum to the surveyed total");
                    }
                }
                if (species.Select(t => (t.group, t.name)).Distinct().Count() != species.Length)
                    throw new ArgumentException("Each opening species must have a distinct name within its group");
            }
            Check(elevation_km, -20, 20, nameof(elevation_km));
            if (regional_temperature_k != null) Check(regional_temperature_k, 0, 10000, nameof(regional_temperature_k));
            if (producer_biomass != null) Check(producer_biomass, 0, 1, nameof(producer_biomass));
            if (consumer_biomass != null) Check(consumer_biomass, 0, 1, nameof(consumer_biomass));
            if (buried_works != null) Check(buried_works, 0, double.MaxValue, nameof(buried_works));
            if (standing_ruins != null) Check(standing_ruins, 0, double.MaxValue, nameof(standing_ruins));
            if (settlement_density != null) Check(settlement_density, 0, 1, nameof(settlement_density));
        }

        private static void ValidateCivicCounts(SpeciesTemplate species, int cells)
        {
            var records = species.regional_society_populations;
            if (records == null) return;
            var populations = species.regional_individuals;
            var governors = species.regional_societies;
            if (populations == null || populations.Length != cells || governors == null || species.society_names == null)
                throw new ArgumentException("Surveyed civic counts need regional population and affiliation.");
            if (records.Any(record => record == null)) throw new ArgumentException("Missing surveyed civic count.");
            foreach (var region in records.GroupBy(record => record.region))
            {
                int i = region.Key;
                if (i < 0 || i >= cells || governors[i] == 0 || !(populations[i] >= 1 && populations[i] < (double)long.MaxValue) ||
                    populations[i] != Math.Floor(populations[i]))
                    throw new ArgumentException("Invalid region for surveyed civic counts.");
                long remaining = (long)populations[i];
                var seen = new HashSet<int> { governors[i] };
                foreach (var record in region)
                {
                    if (record.society < 1 || record.society > species.society_names.Length || !seen.Add(record.society) ||
                        record.individuals <= 0 || record.individuals >= remaining)
                        throw new ArgumentException("Invalid surveyed civic count.");
                    remaining -= record.individuals;
                }
            }
        }

        internal void Populate(Biosphere bio)
        {
            int n = elevation_km.Length;
            void AddCommunity(double[]? weights, double scale, double optimum, double trophic,
                              double skill, double mobility, double learning, bool builders)
            {
                if (weights == null) return;
                int site = Array.FindIndex(weights, v => v > 0);
                if (site < 0) return;
                var lineage = new Lineage
                {
                    id = bio.lineages.Count + 1,
                    birth_year = age_years,
                    birth_cell = site,
                    optimum_k = optimum,
                    trophic = trophic,
                    skill = skill,
                    mobility = mobility,
                    learning = learning,
                    biomass = new double[n],
                    standing_built = new double[n],
                    buried_built = new double[n],
                    primary_intake = new double[n],
                    grazing_intake = new double[n]
                };
                for (int i = 0; i < n; i++)
                {
                    double p = weights[i];
                    double mass = p * scale;
                    lineage.biomass[i] = mass;
                    double works = builders ? .35 * p : 0;
                    if (builders && p > 0)
                    {
                        bio.knowledge[i] = .92;
                        bio.infrastructure[i] = lineage.standing_built[i] = works;
                        bio.construction_flux[i] = .025 * p;
                    }
                    // Transfer stocks out of the material already present in this cell.
                    double cost = mass + works;
                    double fromRock = Math.Min(cost, bio.rock[i]);
                    bio.rock[i] -= fromRock;
                    bio.resource[i] -= cost - fromRock;
                }
                bio.lineages.Add(lineage);
            }
            AddCommunity(producer_biomass, 1, 294, .05, .24, .10, .04, false);
            AddCommunity(consumer_biomass, 1, 296, .80, .38, .46, .08, false);
            AddCommunity(settlement_density, .025, 294, .57, .82, .48, .92, true);
        }
    }
}
