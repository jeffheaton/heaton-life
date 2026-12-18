using System;

namespace HeatonLife.Planet
{
    /// <summary>One coastal strategy, with a single living species at a time. Origin numbers are per strategy.</summary>
    public sealed partial class ShoreSpecies
    {
        internal readonly double[] Sites;
        internal int LatestParentOrigin;
        internal readonly bool[] Suitable;
        internal readonly string[] Loss;
        public FoodWebPopulation Population { get; }
        public int ParentRegion { get; internal set; } = -1;
        public int ParentOrigin { get; internal set; }
        public double EligibleParentProduction { get; internal set; }

        internal ShoreSpecies(int count, string group, int seed, ulong sequence)
        {
            Population = new FoodWebPopulation(count, group, seed, sequence);
            Sites = new double[count];
            Suitable = new bool[count];
            Loss = new string[count];
        }
    }

    public sealed partial class ShoreFoodWeb
    {
        public ShoreSpecies Plants { get; }
        public ShoreSpecies Grazers { get; }
        public double PlantGrowth { get; internal set; }
        public double PlantsEaten { get; internal set; }
        /// <summary>Overlapping searches reduce the food found in sparse shore vegetation. Disable to reproduce the original feeding rule.</summary>
        public bool EncounterLimitedGrazing { get; set; } = true;
        internal readonly double[] AlgalSurplus, GrazerSurplus, PlantProduction;
        internal readonly double[] ForageCeiling, ForageRate, ForageBudget, FieldBudget;
        internal readonly bool[] Tended;
        internal readonly Pcg32 SeedWind;

        internal ShoreFoodWeb(int count, int seed)
        {
            Plants = new ShoreSpecies(count, "Plants", seed, 481);
            Grazers = new ShoreSpecies(count, "Shore grazers", seed, 482);
            SeedWind = new Pcg32(unchecked((ulong)seed), 483);
            PlantProduction = new double[count];
            Tended = new bool[count];
            ForageCeiling = new double[count];
            ForageRate = new double[count];
            ForageBudget = new double[count];
            FieldBudget = new double[count];
            AlgalSurplus = new double[count];
            GrazerSurplus = new double[count];
        }

        internal bool HasLivingStock => Plants.Population.RawOccupied + Grazers.Population.RawOccupied > 0;
    }

    public sealed partial class PlanetsFoodWeb
    {
        public ShoreFoodWeb? Shore { get; private set; }

        /// <summary>Enable the coastal plant and plant-eater pilot. The planet must earn both branches.</summary>
        public ShoreFoodWeb EnableShoreFoodWeb() => Shore ??= new ShoreFoodWeb(RegionCount, historySeed);

        // Size up growing conditions without advancing either food web.
        private double UpdateLandClimate(int i, PlanetsHabitat climate, double flux)
        {
            double moisture = ShoreMoisture(i);
            int band = regionBand[i];
            if (diversity != null)
            {
                // Evaporation above exposed seas supplies regional rainfall as well as wet banks.
                // Higher ground receives less usable surface water. Inland vegetation still
                // requires light, locally available primary production, and a living propagule.
                double height = elevation[i] - Math.Max(waterline, lastWaterline);
                double surface = Math.Min(exposed[band], lastExposed[band]);
                double rain = height >= 0 ? surface * Math.Min(1, climate.SurfaceWaterInventory / .15)
                    * (.30 + .25 * light[i]) / (1 + .40 * height) : 0;
                moisture = Math.Max(moisture, rain);
                if (divertedWater != null) moisture = Math.Clamp(moisture + DivertedWaterAt(i), 0, 1);
                diversity.Moisture[i] = moisture;
                diversity.Warmth[i] = Math.Min(1, light[i] * flux);
            }
            return moisture;
        }

        private void AdvanceShore(ShoreFoodWeb shore, PlanetsHabitat climate, ReadOnlySpan<double> bandFood,
            int parentBands, double unconsumedSupplyFraction, double flux)
        {
            var plants = shore.Plants;
            var grazers = shore.Grazers;
            for (int i = 0; i < RegionCount; i++)
            {
                shore.PlantProduction[i] = 0;
                int band = regionBand[i];
                double moisture = UpdateLandClimate(i, climate, flux);
                if (diversity != null) diversity.ShoreReproduction[i] = 0;
                double sun = Math.Min(1, flux * light[i]);
                double share = (parentBands & (1 << band)) == 0 ? 1 : unconsumedSupplyFraction;
                // Spend only the unused regional primary-production allowance. This location must
                // remain above water, so no aquatic producer can spend the same region's allowance.
                double budget = .18 * bandFood[band] / regionsPerBand[band] * share * moisture * sun;
                double rate = .65 * climate.BandProductivity[band] * moisture * sun;
                plants.Suitable[i] = budget >= founderStock && rate > AlgalUpkeep;
                double p = plants.Population.Stock[i], g = grazers.Population.Stock[i];
                double grazeRate = moisture > 0 ? .72 * p / (p + .003 / RegionCount) : 0;
                grazers.Suitable[i] = plants.Population.Established[i] && grazeRate * GrazingYield > GrazerUpkeep;
                // A cultivated field can outlast the wild food web in this region.
                shore.FieldBudget[i] = budget;
                shore.ForageCeiling[i] = 0;
                if (p + g == 0) continue;
                if (moisture <= 0)
                {
                    plants.Population.Stock[i] = grazers.Population.Stock[i] = 0;
                    plants.Loss[i] = grazers.Loss[i] = "This region lost its moist, exposed shoreline.";
                    continue;
                }
                double grown = Math.Min(p * rate, budget);
                // All tended fields share the production unused by wild vegetation this season.
                shore.FieldBudget[i] -= grown;
                double eaten = GrazerIntake(p, g * grazeRate, shore.EncounterLimitedGrazing);
                double plantCost = Math.Min(p - eaten, p * AlgalUpkeep);
                shore.ForageRate[i] = rate - AlgalUpkeep;
                shore.ForageBudget[i] = budget;
                double plantGain = grown - eaten - plantCost;
                double grazerGain = eaten > 0 ? GrazingYield * eaten - GrazerUpkeep * g : -g;
                plants.Population.Stock[i] = p + plantGain;
                grazers.Population.Stock[i] = g + grazerGain;
                shore.PlantProduction[i] = Math.Max(0, plantGain);
                if (diversity != null)
                    diversity.ShoreReproduction[i] = ReproductiveOutput(grazerGain, g * GrazerUpkeep);
                plants.Population.LocalGrowth[i] = Math.Max(0, plants.Population.LocalGrowth[i] + plantGain);
                grazers.Population.LocalGrowth[i] = Math.Max(0, grazers.Population.LocalGrowth[i] + grazerGain);
                FlowerOrSpawn(true, i, plantGain, moisture, plants.Population);
                shore.PlantGrowth += grown;
                shore.PlantsEaten += eaten;
                if (plants.Population.Stock[i] < viableStock)
                    plants.Loss[i] = eaten > 0 && p + grown - p * AlgalUpkeep >= viableStock
                        ? "Shore grazers consumed the remaining plant cover." : "Plant growth fell below maintenance.";
                if (grazers.Population.Stock[i] < viableStock)
                    grazers.Loss[i] = eaten > 0 ? "The plant meal could not cover upkeep." : "No shore plants remained to eat.";
            }
            Disperse(plants.Population, shoreSpecies: plants);
            Disperse(grazers.Population, shoreSpecies: grazers);
            FoundOnShore(plants, Algae, shore.AlgalSurplus);
            FoundOnShore(grazers, Grazers, hunters.Length == 0 ? shore.GrazerSurplus : grazerSurplus);
            if (diversity != null)
            {
                Array.Clear(shore.Tended, 0, RegionCount);
                if (societies != null)
                    foreach (var site in societies.Settlements)
                        if (CanCultivateSeed(site)) shore.Tended[site.Region] = true;
                AdvanceLand(shore, diversity);
                if (societies != null) AdvanceInheritance(diversity);
            }
            DisperseSeeds(shore);
            Commit(plants.Population, plants.Loss);
            Commit(grazers.Population, grazers.Loss);
        }

        /// <summary>Long-distance plant arrival. Year, source, target, biomass spent and biomass arriving.</summary>
        public event Action<long, int, int, double, double>? PlantDispersed;

        // Airborne seeds and spores spend only new growth left after local meals. See spec/planets.md.
        internal void DisperseSeeds(ShoreFoodWeb shore)
        {
            var plants = shore.Plants;
            var pop = plants.Population;
            if (pop.Count == 0) return;
            int rows = RegionCount / Sectors;
            for (int source = 0; source < RegionCount; source++)
            {
                if (!pop.Established[source] || !plants.Suitable[source]) continue;
                double offer = Math.Min(.04 * shore.PlantProduction[source],
                    Math.Min(founderStock, pop.Stock[source] - founderStock));
                if (offer < viableStock || shore.SeedWind.Uniform() >= 1.0 / 16) continue;
                int target = (int)(shore.SeedWind.Uniform() * RegionCount);
                if (!plants.Suitable[target] || pop.Stock[target] > 0 || Array.IndexOf(neighbors[source], target) >= 0)
                    continue;

                // Equal-area rows are uniform in sine of latitude. Cosine wraps the seam.
                double y1 = (2.0 * (source / Sectors) + 1) / rows - 1;
                double y2 = (2.0 * (target / Sectors) + 1) / rows - 1;
                double longitude = 2 * Math.PI * Math.Abs(source % Sectors - target % Sectors) / Sectors;
                double radial = Math.Sqrt(1 - y1 * y1) * Math.Sqrt(1 - y2 * y2);
                double chordSquared = Math.Max(0, 2 - 2 * (y1 * y2 + radial * DetMath.Cos(longitude)));
                double arrival = offer / (1 + 4 * chordSquared);
                if (arrival < viableStock) continue;
                pop.Stock[source] -= offer;
                shore.PlantProduction[source] -= offer;
                pop.LocalGrowth[source] = Math.Max(0, pop.LocalGrowth[source] - offer);
                // An airborne arrival cannot establish that migrants used a land bridge.
                if (earthworks != null) ObservePassageTransfer(pop, source, target);
                pop.Stock[target] = arrival;
                PlantDispersed?.Invoke(year, source, target, offer, arrival);
            }
        }

        private double ShoreMoisture(int region)
        {
            if (elevation[region] < Math.Max(lastWaterline, waterline)) return 0;
            int band = regionBand[region];
            double surface = Math.Min(lastExposed[band], exposed[band]);
            if (surface <= 0) return 0;
            foreach (int neighbor in neighbors[region])
                if (algalRate[neighbor] > 0)
                {
                    // Adjacency to usable liquid supplies moisture to low banks most readily.
                    double height = elevation[region] - Math.Min(lastWaterline, waterline);
                    return surface * ShelfDepthKm / (ShelfDepthKm + height);
                }
            return 0;
        }

        private double ShoreInnovationCost(FoodWebPopulation parent) =>
            HuntingInnovationBiomass;

        private enum ShoreDonorStatus { Unavailable, LowSurplus, LowStock, BothLow, Funded }

        private ShoreDonorStatus AssessShoreDonor(ShoreSpecies branch, FoodWebPopulation parent,
            int region, double surplus, bool includeShortfalls = false)
        {
            if (!parent.Established[region]) return ShoreDonorStatus.Unavailable;
            bool hasSurplus = surplus >= founderStock;
            double stock = parent == Grazers ? MobileGrazers(region) : parent.Stock[region];
            bool hasStock = stock >= 2 * founderStock;
            if (!includeShortfalls && !(hasSurplus && hasStock)) return ShoreDonorStatus.Unavailable;
            foreach (int neighbor in neighbors[region])
            {
                if (!branch.Suitable[neighbor]) continue;
                if (hasSurplus) return hasStock ? ShoreDonorStatus.Funded : ShoreDonorStatus.LowStock;
                return hasStock ? ShoreDonorStatus.LowSurplus : ShoreDonorStatus.BothLow;
            }
            return ShoreDonorStatus.Unavailable;
        }

        private void FoundOnShore(ShoreSpecies branch, FoodWebPopulation parent, double[] surplus)
        {
            var child = branch.Population;
            bool canFound = child.RawOccupied == 0 && parent.Count > 0;
            if (canFound && branch.LatestParentOrigin != parent.Births)
            {
                if (branch.LatestParentOrigin != 0) child.ResetOpportunity();
                branch.LatestParentOrigin = parent.Births;
            }
            if (parent == Grazers && ShoreGrazerFoundingChecked != null) ObserveShoreFounder(branch, parent, surplus);
            if (!canFound) return;
            double opportunities = 0;
            for (int i = 0; i < RegionCount; i++)
            {
                double weight = AssessShoreDonor(branch, parent, i, surplus[i]) == ShoreDonorStatus.Funded
                    ? surplus[i] : 0;
                branch.Sites[i] = weight;
                opportunities += weight;
            }
            if (opportunities <= 0) return;
            branch.EligibleParentProduction += opportunities;
            // A foray onto a neighboring edible bank reuses the feeding apparatus of a living
            // grazer. Count viable exploratory broods produced at the water margin, then charge
            // the actual colonists against the selected donor, as for other origins.
            child.OpportunityLeft -= opportunities / ShoreInnovationCost(parent);
            if (child.OpportunityLeft > 0) return;
            int donor = ChooseWeightedSite(child, branch.Sites, opportunities);
            // Split a single donor's opportunity equally among accessible neighboring land cells.
            int choices = 0;
            foreach (int target in neighbors[donor]) if (branch.Suitable[target]) choices++;
            int pick = (int)(child.Random.Uniform() * choices);
            foreach (int target in neighbors[donor])
            {
                if (!branch.Suitable[target] || pick-- != 0) continue;
                parent.Stock[donor] -= founderStock;
                parent.LocalGrowth[donor] = Math.Max(0, parent.LocalGrowth[donor] - founderStock);
                surplus[donor] -= founderStock;
                child.Stock[target] += founderStock;
                child.Births++;
                branch.ParentRegion = donor;
                branch.ParentOrigin = parent.Births;
                Emit(child, target, "founder", parent == Algae
                    ? "Neighboring aquatic algae produced a shore plant founder."
                    : "Neighboring aquatic grazers produced a plant-eating shore founder.");
                return;
            }
        }
    }
}
