using System;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsEcology
    {
        // A short sequence of dispersal opportunities between full food-web updates.
        // AdvanceTo, step sizes and intermediate observations share the same calendar.
        private static readonly int[] RangeOffsets = { 500, 1000, 1500, 2000, 2500, 3000, 5000, 10000, 25000, 50000 };
        private int rangeIndex;
        private long rangeOrigin = -1, nextRangeYear = long.MaxValue;

        private void ScheduleRange(long at)
        {
            rangeOrigin = FoodWeb?.HasRangeSources() == true ? at : -1;
            rangeIndex = 0;
            nextRangeYear = rangeOrigin < 0 ? long.MaxValue : at + RangeOffsets[0];
        }

        private void AdvanceRange(long at)
        {
            AdvanceDisturbances(at);
            bool emergency = activeDisasters != null || activeConflicts.Count > 0 || serviceRecovery != null ||
                impacts != null && impacts.TransmissionAt(at) < 1;
            bool more = emergency || FoodWeb!.ExpandRange(at);
            // A workshop may already have published this year's census.
            if (!emergency && more && biosphereSamples[biosphereSamples.Count - 1].Year == at)
                RecordBiosphere(at, observeNetwork: false);
            nextRangeYear = more && ++rangeIndex < RangeOffsets.Length ? rangeOrigin + RangeOffsets[rangeIndex] : long.MaxValue;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        internal bool HasRangeSources()
        {
            if (Shore == null || Shore.Plants.Population.Count == 0) return false;
            for (int i = 0; i < RegionCount; i++)
                if (Shore.Plants.Population.Established[i] && Shore.PlantProduction[i] >= viableStock * 25)
                    return true;
            foreach (var a in TerrestrialAnimals)
                if (a.Population.Count > 0) return true;
            return false;
        }

        // Cardinal routes preserve the longitude seam. Never wrap across a pole.
        private int AlongRoute(int origin, int first, int edges)
        {
            if (origin / Sectors != first / Sectors)
            {
                int next = origin + edges * (first - origin);
                return (uint)next < (uint)RegionCount ? next : -1;
            }
            if (edges >= Sectors) return -1;
            int col = origin % Sectors;
            int step = (col + 1) % Sectors == first % Sectors ? 1 : -1;
            return origin - col + (col + edges * step + Sectors) % Sectors;
        }

        internal bool ExpandRange(long at)
        {
            if (Shore == null || diversity == null) return false;
            long previousYear = year;
            year = at;
            try
            {
                // A dispersal round can move food and residents anywhere.
                InvalidateHouseholds();
                bool changed = RenewForage(Shore);
                changed |= PlantFront(Shore);
                bool settlementChange = false;
                foreach (var animal in TerrestrialAnimals)
                    if (animal.Population.Count > 0 && MoveForagers(animal, ref settlementChange))
                        changed = true;
                if (societies != null)
                {
                    int count = societies.Settlements.Count;
                    for (int k = 0; k < count; k++) TryColonization(societies.Settlements[k]);
                    if (count != societies.Settlements.Count) settlementChange = true;
                }
                if (settlementChange) ResetSettlementFood(at, foodSunlight);
                if (changed) RefreshStockCensus(Shore.Plants.Population);
                if (earthworks != null) FinishPassages();
                return changed || settlementChange;
            }
            finally { year = previousYear; }
        }

        // Recover grazed patches once per date, before any new meals.
        private bool RenewForage(ShoreFoodWeb shore)
        {
            var pop = shore.Plants.Population;
            bool grew = false;
            for (int i = 0; i < RegionCount; i++)
            {
                if (!pop.Established[i] || !shore.Plants.Suitable[i] || pop.Stock[i] >= shore.ForageCeiling[i] ||
                    recoveringPlants?.ContainsKey(i) == true || DepthAt(i) > 0) continue;
                double gain = Math.Min(shore.ForageCeiling[i] - pop.Stock[i],
                    Math.Min(shore.ForageBudget[i], pop.Stock[i] * shore.ForageRate[i]));
                if (gain <= 0) continue;
                pop.Stock[i] += gain;
                grew = true;
            }
            return grew;
        }

        private bool PlantFront(ShoreFoodWeb shore)
        {
            var plants = shore.Plants;
            var pop = plants.Population;
            bool moved = false;
            for (int i = 0; i < RegionCount; i++)
            {
                if (!pop.Established[i] || !plants.Suitable[i]) continue;
                double offer = Math.Min(.04 * shore.PlantProduction[i], Math.Min(founderStock, pop.Stock[i] - founderStock));
                double arrival = .98 * offer;
                if (arrival < viableStock) continue;
                int target = -1;
                foreach (int j in neighbors[i])
                    if (plants.Suitable[j] && pop.Stock[j] == 0 && DepthAt(j) == 0 &&
                        (target < 0 || diversity!.Moisture[j] > diversity.Moisture[target])) target = j;
                if (target < 0) continue;
                if (earthworks != null) ObservePassageTransfer(pop, i, target);
                pop.Stock[i] -= offer;
                shore.PlantProduction[i] -= offer;
                pop.LocalGrowth[i] = Math.Max(0, pop.LocalGrowth[i] - offer);
                pop.Stock[target] = arrival;
                pop.LocalGrowth[target] = 0;
                Commit(pop, plants.Loss, onlyRegion: target);
                PlantDispersed?.Invoke(year, i, target, offer, arrival);
                moved = true;
            }
            return moved;
        }

        private int ForagingDestination(PlanetsAnimal animal, int origin, bool intelligent, out int distance)
        {
            int target = -1;
            double best = 0;
            var plants = Shore!.Plants.Population;
            int reach = intelligent || animal.MovementRate >= .20 ? 2 : 1;
            for (int step = 1; step <= reach; step++)
            {
                foreach (int first in neighbors[origin])
                {
                    if (step > 1 && animal.MovementRate < .20 && DepthAt(first) > ShelfDepthKm) continue;
                    int j = step == 1 ? first : AlongRoute(origin, first, step);
                    if (j < 0 || animal.Population.Stock[j] != 0 || animal.Suitability[j] <= 0 || DepthAt(j) > 0 ||
                        !plants.Established[j] || plants.Stock[j] <= founderStock ||
                        societies?.At(animal.CultureSlot * RegionCount + j) != null) continue;
                    double score = FounderFoodBalanceAt(diversity!, animal, j) /
                        (1 + Math.Max(0, elevation[j] - elevation[origin]));
                    if (score > best) { target = j; best = score; }
                }
                if (target >= 0) { distance = step; return target; }
            }
            distance = 0;
            return -1;
        }

        // Nearby growers can demonstrate how to work a patch without consuming its roots.
        private bool CanTendForage(int region, PlanetsAnimal animal)
        {
            if (societies == null) return false;
            foreach (int neighbor in neighbors[region])
            {
                var farm = societies.At(animal.CultureSlot * RegionCount + neighbor);
                if (farm != null && farm.SpeciesId == animal.SpeciesId && farm.CurrentLevel >= 3 &&
                    farm.ManagedCrop && farm.Nursery > 0 && farm.ManagedHarvest > 0 && farm.TrainedHelpers > 0)
                    return true;
            }
            return false;
        }

        // New foragers can raise young before the next planet-wide harvest.
        // Pay for both upkeep and offspring from exposed forage. Leave roots,
        // other animals and the food budgets of inhabited towns untouched.
        private bool RaiseForagers(PlanetsAnimal animal, CensusSlot slot, CensusSpecies species)
        {
            var pop = animal.Population;
            var plants = Shore!.Plants.Population;
            var residents = species.Residents!;
            bool grew = false;
            for (int i = 0; i < RegionCount; i++)
            {
                if (!pop.Present[i] || pop.Established[i] || residents[i] < 2 || !plants.Established[i] ||
                    animal.Suitability[i] <= 0 || DepthAt(i) > 0 || species.Fraction(i) != 1 ||
                    societies?.At(animal.CultureSlot * RegionCount + i) != null) continue;
                double stock = pop.Stock[i];
                double upkeep = (animal.Upkeep + animal.AddedDevelopmentCost) * stock;
                double food = plants.Stock[i];
                double habitat = LandHabitat(animal, diversity!.Moisture[i], diversity.Warmth[i]);
                FeedingRates(animal, habitat, food / (food + 4 * founderStock), 0, out double intake, out _);
                double net = GrazingYield * intake * stock - upkeep;
                // Approximate repeated breeding over hundreds of years, up to the
                // normal establishment threshold. Never consume the same meal twice.
                bool tend = net > 0 && CanTendForage(i, animal);
                double budget = Math.Min((tend ? .22 : .10) * food, food - founderStock);
                double growth = Math.Min(Math.Min(2 * founderStock, 96 * net), budget * GrazingYield - upkeep);
                if (growth <= 0) continue;
                double meal = (growth + upkeep) / GrazingYield;
                long births = Whole(growth * (species.LocalScale?[i] ?? species.BaseScale));
                if (births <= 0) continue;
                if (tend)
                    Shore.ForageCeiling[i] = Math.Max(Shore.ForageCeiling[i], plants.Stock[i]);
                plants.Stock[i] -= meal;
                plants.LocalGrowth[i] = Math.Max(0, plants.LocalGrowth[i] - meal);
                pop.Stock[i] += growth;
                pop.LocalGrowth[i] += growth;
                residents[i] += births;
                species.Total += births;
                slot.PreviousStock[i] = pop.Stock[i];
                Commit(pop, Shore.Grazers.Loss, landAnimal: animal, onlyRegion: i);
                grew = true;
            }
            return grew;
        }

        private bool MoveForagers(PlanetsAnimal animal, ref bool settlementChange)
        {
            var pop = animal.Population;
            if (!censusSlots.TryGetValue(pop, out var slot) || slot.Species.Count != 1) return false;
            var species = slot.Species[0];
            var residents = species.Residents;
            if (species.Id != animal.SpeciesId || residents == null) return false;
            var plants = Shore!.Plants.Population;
            bool moved = RaiseForagers(animal, slot, species);
            for (int i = 0; i < RegionCount; i++)
            {
                if (!pop.Established[i] || residents[i] < 2 || pop.Stock[i] <= founderStock ||
                    animal.Suitability[i] <= 0 || DepthAt(i) > 0 || species.Fraction(i) != 1) continue;
                var site = societies?.At(animal.CultureSlot * RegionCount + i);
                if (site != null && (site.SpeciesId != species.Id || site.LocalLevel >= 3)) continue;
                bool intelligent = species.Intelligent || site?.PeakLevel >= 1;
                int target = ForagingDestination(animal, i, intelligent, out int distance);
                if (target < 0 || residents[target] != 0 || species.Fraction(target) != 1) continue;
                double mobility = Math.Min(.16, animal.MovementRate * (intelligent ? 1 : .5));
                long count = (long)Math.Floor(residents[i] * mobility / distance);
                if (count < 2) continue;
                double fraction = (double)count / residents[i];
                double mass = pop.Stock[i] * fraction;
                double meal = mass * animal.Upkeep * distance / GrazingYield;
                if (mass < viableStock || pop.Stock[i] - mass < founderStock ||
                    plants.Stock[target] - founderStock < meal) continue;

                // These are mobile residents. Do not create a town or grant technology.
                if (earthworks != null && distance == 1) ObservePassageTransfer(pop, i, target);
                plants.Stock[target] -= meal;
                plants.LocalGrowth[target] = Math.Max(0, plants.LocalGrowth[target] - meal);
                pop.Stock[i] -= mass;
                pop.Stock[target] = mass;
                pop.LocalGrowth[i] = Math.Max(0, pop.LocalGrowth[i] - mass);
                pop.LocalGrowth[target] = 0;
                residents[i] -= count;
                residents[target] = count;
                if (species.LocalScale != null) species.LocalScale[target] = species.LocalScale[i];
                slot.PreviousStock[i] = pop.Stock[i];
                slot.PreviousStock[target] = mass;
                if (site != null)
                {
                    site.Stock *= 1 - fraction;
                    site.TrainedHelpers *= 1 - fraction;
                    site.Apprentices *= 1 - fraction;
                    settlementChange = true;
                }
                Commit(pop, Shore.Grazers.Loss, landAnimal: animal, onlyRegion: target);
                LandDispersed?.Invoke(year, animal.SpeciesId, i, target, mass);
                moved = true;
            }
            if (moved) RefreshStockCensus(pop);
            return moved;
        }
    }
}
