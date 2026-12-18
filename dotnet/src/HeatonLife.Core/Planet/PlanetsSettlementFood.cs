using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsSettlement
    {
        internal long ProjectedResidents;
        internal double ResidentFraction;
    }

    public sealed partial class PlanetsFoodWeb
    {
        // Game-scale assumptions, per thousand residents per year at low density.
        private static readonly int[] Births = { 38, 38, 40, 43, 39, 38, 34, 32, 21, 13, 13 };
        private static readonly int[] Deaths = { 37, 37, 38, 37, 34, 32, 21, 10, 8, 7, 7 };
        private static readonly int[] FarmDensity = { 0, 0, 0, 12, 28, 60, 140, 320, 420, 450, 450 };
        private readonly double cellAreaKm2;
        // Moisture and warmth change with the ecology update. Surface forcing
        // refreshes exposure and sunlight. Recompute plant cover and farm output
        // for the whole region whenever a workshop affects its food supply.
        private partial struct FoodRegion
        {
            internal int Interval, First;
            internal bool Underwater;
            internal double Sun, Access, FarmOutput, GrowingConditions;
        }
        private FoodRegion[]? foodRegions;
        private int foodInterval;
        private long foodClimateMyr;

        private static double FarmSurplus(PlanetsSettlement site)
        {
            if (site.CurrentLevel < 3 || site.Stock <= 0 || site.ProductiveHarvests < 2 || site.TrainedHelpers <= 0) return 0;
            return site.ManagedHarvest - .15 * site.Stock;
        }

        private double FarmOutput(PlanetsSettlement site)
        {
            double surplus = FarmSurplus(site);
            if (surplus <= 0) return 0;
            SettlementPopulation(site, out var hunter, out var animal);
            return IsSwimmer(hunter, animal) == (DepthAt(site.Region) > 0) ? surplus : 0;
        }

        // A region's productive area is shared across species and governments.
        internal void SumFarmOutputs(Dictionary<int, double> totals)
        {
            totals.Clear();
            foreach (var site in societies!.Settlements)
            {
                double surplus = FarmOutput(site);
                if (surplus > 0) totals[site.Region] = totals.GetValueOrDefault(site.Region) + surplus;
            }
        }

        internal double LocalCapacity(PlanetsSettlement site, double baseline, Dictionary<int, double> totals)
        {
            if (!totals.TryGetValue(site.Region, out double total)) return baseline;
            double surplus = FarmOutput(site);
            if (surplus <= 0) return baseline;
            SettlementPopulation(site, out var hunter, out var animal);
            return FarmCapacity(site, baseline, total, surplus, IsSwimmer(hunter, animal),
                DensityFactor(hunter?.BodySize ?? animal!.BodySize), GrowingConditions(site.Region));
        }

        private static double DensityFactor(double size) => 2.5 / (1 + size * size / 1.5);

        private double GrowingConditions(int region) => diversity == null ? 0 :
            diversity.Moisture[region] * diversity.Warmth[region] * exposed[regionBand[region]];

        private double FarmCapacity(PlanetsSettlement site, double baseline, double total, double surplus,
            bool aquatic, double density, double growingConditions)
        {
            int level = site.Industry.PowerConsumed > 0 ? site.CurrentLevel : Math.Min(6, site.CurrentLevel);
            level = Math.Max(level, site.RetainedFarmLevel);
            double share;
            if (aquatic)
                share = surplus / Math.Max(.10 * founderStock, total);
            else
            {
                if (diversity == null || Shore == null) return baseline;
                int i = site.Region;
                // A tended crop can persist even where grazing has depleted wild plants.
                double plants = Shore.Plants.Population.Stock[i] + (site.ManagedCrop ? site.Nursery : 0);
                double cover = Math.Min(1, plants / founderStock);
                double productive = growingConditions * cover;
                share = productive * surplus / (total + .10 * founderStock);
            }
            double area = cellAreaKm2 * share;
            double services = .25 + .75 * Math.Min(1, site.Industry.PublicWorks / .1);
            return Math.Max(baseline, area * density * FarmDensity[level] * services);
        }

        internal (double births, double deaths, long capacity) VitalRates(PlanetsSettlement site, long residents,
            Dictionary<int, double> totals)
        {
            if (residents <= 0) return default;
            double limit = LocalCapacity(site, LocalCensusCapacity(site), totals) * (.50 + .85 * site.HouseholdFood);
            if (limit <= 0) return default;
            int b = Births[site.CurrentLevel], d = Deaths[site.CurrentLevel];
            double crowding = (b - d) * Math.Min(1, residents / limit);
            double loss = 20 * Math.Max(0, 1 - limit / residents);
            return (b - .60 * crowding, d + .40 * crowding + loss, Whole(limit));
        }

        internal static double ProjectResidents(double opening, double limit, int level, long elapsed)
        {
            double memory = opening >= limit ? DetMath.Exp(-elapsed / 50.0) : GrowthMemory(level, elapsed);
            return ProjectWithMemory(opening, limit, memory);
        }

        private static double GrowthMemory(int level, long elapsed)
        {
            double rate = (Births[level] - Deaths[level]) / 1000.0;
            return DetMath.Exp(-elapsed * rate);
        }

        private static double ProjectWithMemory(double opening, double limit, double memory) =>
            opening >= limit ? limit + (opening - limit) * memory : opening / (memory + (opening / limit) * (1 - memory));

        internal void FinishHouseholds(long when)
        {
            // A large clock step can include a dated farm or service failure.
            if (when <= settlementFoodYear) return;
            ProjectSettlementFood(when);
            RestartHouseholds(when);
        }

        // Keep the initial conditions of each uninterrupted interval. Observing an
        // intermediate year rounds the published headcount, never the next projection.
        private partial struct SettlementFoodInterval
        {
            internal PlanetsSettlement Site;
            internal CensusSpecies Species;
            internal double InitialSurplus, FoodTarget, Capacity;
            internal double OpeningResidents;
            internal int Level;

            internal void Open(PlanetsSettlement site, CensusSpecies species, double foodTarget, double capacity)
            {
                // Most appointments reuse these references. Avoid writing them back
                // into the array unless membership changed.
                if (Site != site) Site = site;
                if (Species != species) Species = species;
                InitialSurplus = site.HouseholdFood - foodTarget;
                long residents = species.Residents![site.Region];
                OpeningResidents = residents + (site.ProjectedResidents == residents ? site.ResidentFraction : 0);
                Level = site.CurrentLevel;
                FoodTarget = foodTarget;
                Capacity = capacity;
            }
        }

        // Thousands of settlements can reopen the interval on every workshop date.
        // Reuse the backing storage without carrying balances across intervals.
        private SettlementFoodInterval[] settlementFood = Array.Empty<SettlementFoodInterval>();
        private int settlementFoodCount;
        private bool settlementFoodOpen;
        private long settlementFoodYear;
        private double foodSunlight = 1;
        private readonly HashSet<(int species, int region)> inhabitedSites = new();

        internal void ResetSettlementFood(long at, double transmission = 1, bool refreshSurface = false)
        {
            // A full ecology update or intervention can change the coast even
            // without changing the waterline. Workshop resets leave it intact.
            if (refreshSurface || transmission != foodSunlight) foodInterval = 0;
            if (settlementFoodCount > 0 && societies!.Settlements.Count == 0)
            {
                Array.Clear(settlementFood, 0, settlementFoodCount);
                settlementFoodCount = 0;
            }
            InvalidateHouseholds();
            RestartHouseholds(at);
            foodSunlight = transmission;
        }

        // Body plans often recur in nonadjacent sites. Their census entries can
        // change at each harvest, so only reuse lookups within one opening.
        private partial struct FoodPlan
        {
            internal FoodWebPopulation? Population;
            internal CensusSlot? Census;
            internal CensusSpecies? Species;
            internal bool Aquatic;
            internal double Density;
        }

        private FoodPlan[] foodPlans = Array.Empty<FoodPlan>();
        private (int Plan, int Next, double Surplus)[] foodFarms = Array.Empty<(int, int, double)>();

        // When household stores and the population both equal their targets, every
        // year reproduces the same values exactly. Track the other sites and any
        // whose inputs changed. Region lists include all competing farms, including
        // those with no residents. Both passes still run in global settlement order.
        private uint[] changedFoodInputs = Array.Empty<uint>();
        private uint[] projectingHouseholds = Array.Empty<uint>();

        private int indexedFoodSites = -1, householdsWithFood;

        // Refresh inputs at the next opening only. A partially observed interval
        // must always project from the same balances, even across AdvanceTo calls.
        internal void InvalidateHouseholds()
        {
            // A disaster or intervention can change network income between workshop dates.
            societies?.Service.Invalidate();
            indexedFoodSites = -1;
            Algae.StockCensusDirty = true;
            if (Shore != null) Shore.Plants.Population.StockCensusDirty = true;
        }

        internal void InvalidateFoodRegion(int region)
        {
            if (indexedFoodSites < 0) return;
            for (int k = foodRegions![region].First - 1; k >= 0; k = foodFarms[k].Next - 1)
                changedFoodInputs[k >> 5] |= 1u << (k & 31);
        }

        private void RestartHouseholds(long at)
        {
            settlementFoodOpen = false;
            settlementFoodYear = at;
        }

        internal struct SiteMask
        {
            private readonly uint[] blocks;
            private int block;
            private uint pending;

            internal SiteMask(uint[] blocks)
            {
                this.blocks = blocks;
                block = -1;
                pending = 0;
            }

            // Index the lowest set bit with a De Bruijn sequence. Unity's
            // netstandard2.1 profile lacks BitOperations.TrailingZeroCount.
            private static readonly byte[] Index = { 0, 1, 28, 2, 29, 14, 24, 3, 30, 22, 20, 15, 25, 17, 4, 8,
                31, 27, 13, 23, 21, 19, 16, 7, 26, 12, 18, 6, 11, 5, 10, 9 };

            internal int Next()
            {
                while (pending == 0)
                {
                    if (++block == blocks.Length) return -1;
                    pending = blocks[block];
                }
                uint bit = pending & unchecked(0u - pending);
                pending ^= bit;
                return (block << 5) + Index[unchecked(bit * 0x077CB531u) >> 27];
            }
        }

        private void OpenSettlementFood()
        {
            // Sum all farms in the same order as SumFarmOutputs, including sites
            // that will later fail the household census checks.
            var culture = societies!;
            int count = culture.Settlements.Count;
            if (settlementFood.Length < count)
            {
                settlementFood = new SettlementFoodInterval[Math.Max(count, 2 * settlementFood.Length)];
                foodFarms = new (int, int, double)[settlementFood.Length];
                changedFoodInputs = new uint[(settlementFood.Length + 31) >> 5];
                projectingHouseholds = new uint[changedFoodInputs.Length];
            }
            int plans = hunters.Length + (diversity?.Animals.Count ?? 0) + (inheritance?.Animals.Length ?? 0);
            if (foodPlans.Length < plans) foodPlans = new FoodPlan[plans];
            else Array.Clear(foodPlans, 0, foodPlans.Length);
            var regions = foodRegions ??= new FoodRegion[RegionCount];
            long climateMyr = year / 1_000_000L;
            if (foodInterval == 0 || foodInterval == int.MaxValue || climateMyr != foodClimateMyr)
            {
                Array.Clear(regions, 0, regions.Length);
                foodClimateMyr = climateMyr;
                foodInterval = 0;
            }
            if (indexedFoodSites != count || foodInterval == 0 || PlantRecoverySinceTick)
            {
                // Rebuild on a membership or climate change, on a full reset
                // and during vegetation recovery between harvests.
                householdsWithFood = 0;
                Array.Clear(settlementFood, 0, settlementFoodCount);
                Array.Clear(changedFoodInputs, 0, changedFoodInputs.Length);
                Array.Clear(projectingHouseholds, 0, projectingHouseholds.Length);
                for (int k = 0; k < regions.Length; k++) regions[k].First = 0;
                for (int k = count - 1; k >= 0; k--)
                {
                    int i = culture.SiteByIndex(k).Region;
                    foodFarms[k].Next = regions[i].First;
                    regions[i].First = k + 1;
                    changedFoodInputs[k >> 5] |= 1u << (k & 31);
                }
                indexedFoodSites = count;
            }
            int interval = ++foodInterval;
            double stellar = 1 + brightening * climateMyr;
            var sites = new SiteMask(changedFoodInputs);
            for (int k = sites.Next(); k >= 0; k = sites.Next())
            {
                var site = culture.SiteByIndex(k);
                if (site.Stock <= 0) continue;
                int i = site.Region;
                ref var region = ref regions[i];
                if (region.Interval == 0)
                {
                    region.Underwater = DepthAt(i) > 0;
                    region.GrowingConditions = GrowingConditions(i);
                    region.Sun = Math.Clamp(light[i] * initialFlux * stellar *
                        exposed[regionBand[i]] * foodSunlight, 0, 1);
                    int wet = 0;
                    foreach (int n in neighbors[i]) if (DepthAt(n) > 0) wet++;
                    region.Access = (double)wet / neighbors[i].Length;
                }
                if (region.Interval != interval)
                {
                    region.Interval = interval;
                    region.FarmOutput = 0;
                }
                int index = site.Slot / RegionCount;
                ref var plan = ref foodPlans[index];
                if (plan.Population == null)
                {
                    plan.Population = SettlementPopulation(site, out var hunter, out var animal);
                    plan.Aquatic = IsSwimmer(hunter, animal);
                    plan.Density = DensityFactor(hunter?.BodySize ?? animal!.BodySize);
                    censusSlots.TryGetValue(plan.Population, out plan.Census);
                }
                double surplus = plan.Aquatic == region.Underwater ? FarmSurplus(site) : 0;
                if (surplus > 0) region.FarmOutput += surplus;
                foodFarms[k].Plan = index;
                foodFarms[k].Surplus = surplus;
            }

            sites = new SiteMask(changedFoodInputs);
            for (int k = sites.Next(); k >= 0; k = sites.Next())
            {
                projectingHouseholds[k >> 5] &= ~(1u << (k & 31));
                if (settlementFood[k].Site != null)
                {
                    householdsWithFood--;
                    settlementFood[k] = default;
                }
                var site = culture.SiteByIndex(k);
                if (site.Stock <= 0) continue;
                int i = site.Region;
                ref readonly var farm = ref foodFarms[k];
                ref var plan = ref foodPlans[farm.Plan];
                if (plan.Census == null) continue;
                // A survey can attach several species to the same body plan.
                var species = plan.Species;
                if (species == null || species.Id != site.SpeciesId)
                {
                    species = null;
                    foreach (var candidate in plan.Census.Species)
                        if (candidate.Id == site.SpeciesId) { species = candidate; break; }
                    plan.Species = species;
                }
                if (species?.Residents == null || species.Residents[i] <= 0) continue;
                double stock = plan.Population!.Stock[i];
                if (stock <= 0) continue;
                double harvest = Math.Clamp((site.ManagedHarvest + site.CooperativeCatch) / (.30 * site.Stock), 0, 1);
                ref readonly var region = ref regions[i];
                double habitat = plan.Aquatic == region.Underwater ? 1 : .25;
                double target = habitat * (.20 + .40 * harvest + .25 * region.Sun + .15 * region.Access);
                if (divertedWater != null && !region.Underwater) target = Math.Clamp(target + .25 * DivertedWaterAt(i), 0, 1);
                double capacity = stock * species.Fraction(i) * (species.LocalScale?[i] ?? species.BaseScale);
                if (farm.Surplus > 0)
                    capacity = FarmCapacity(site, capacity, region.FarmOutput, farm.Surplus,
                        plan.Aquatic, plan.Density, region.GrowingConditions);
                householdsWithFood++;
                settlementFood[k].Open(site, species, target, capacity);
                projectingHouseholds[k >> 5] |= 1u << (k & 31);
            }
            settlementFoodCount = count;
            settlementFoodOpen = true;
        }

        internal bool ProjectSettlementFood(long through)
        {
            long elapsed = through - settlementFoodYear;
            if (elapsed <= 0 || societies == null || societies.Settlements.Count == 0) return false;
            bool opening = !settlementFoodOpen;
            if (opening) OpenSettlementFood();
            double foodMemory = DetMath.Exp(-elapsed / 5.0);
            double meanMemory = (1 - foodMemory) * 5 / elapsed;
            // Every settlement shares the same elapsed time. Compute each growth
            // factor once when first needed. Zero is a valid result for long jumps.
            double decline = DetMath.Exp(-elapsed / 50.0);
            Span<double> growth = stackalloc double[Births.Length];
            growth.Fill(-1);
            var sites = new SiteMask(projectingHouseholds);
            for (int k = sites.Next(); k >= 0; k = sites.Next())
            {
                ref var interval = ref settlementFood[k];
                var site = interval.Site;
                // Untouched regions retain capacity but still need the new
                // opening balances until both food and headcount have settled.
                if (opening && (changedFoodInputs[k >> 5] & (1u << (k & 31))) == 0)
                {
                    if (interval.Species.Residents![site.Region] == 0)
                    {
                        householdsWithFood--;
                        interval = default;
                        projectingHouseholds[k >> 5] &= ~(1u << (k & 31));
                        continue;
                    }
                    interval.Open(site, interval.Species, interval.FoodTarget, interval.Capacity);
                }
                double target = interval.FoodTarget;
                double initialSurplus = interval.InitialSurplus;
                site.HouseholdFood = target + initialSurplus * foodMemory; // The setter clamps to [0, 1].
                double meanFood = target + initialSurplus * meanMemory;
                double limit = interval.Capacity * (.50 + .85 * meanFood);
                double memory = decline;
                if (interval.OpeningResidents < limit)
                {
                    int level = interval.Level;
                    if (growth[level] < 0) growth[level] = GrowthMemory(level, elapsed);
                    memory = growth[level];
                }
                double projected = ProjectWithMemory(interval.OpeningResidents, limit, memory);
                long count = Whole(projected);
                site.ProjectedResidents = count;
                site.ResidentFraction = projected - count;
                var residents = interval.Species.Residents!;
                interval.Species.Total = checked(interval.Species.Total + (count - residents[site.Region]));
                residents[site.Region] = count;
                // At equality, the decline expression adds exactly zero for
                // every elapsed time. Also check the next opening's fractional carry.
                if (initialSurplus == 0 && interval.OpeningResidents == limit && count > 0 &&
                    count + site.ResidentFraction == limit)
                    projectingHouseholds[k >> 5] &= ~(1u << (k & 31));
            }
            if (opening) Array.Clear(changedFoodInputs, 0, changedFoodInputs.Length);
            return householdsWithFood != 0;
        }
    }

    public sealed partial class PlanetsEcology
    {
        private void ResetSettlementFood(long year, bool droughtAssessment = false)
        {
            FoodWeb?.RefreshWaterDiversions?.Invoke(year);
            FoodWeb?.ResetSettlementFood(year, (impacts?.TransmissionAt(year) ?? 1) * DisasterLightAt(year), refreshSurface: true);
            CheckStandingWaterPartners(year);
            UpdateWaterReserves(year, droughtAssessment);
        }
    }
}
