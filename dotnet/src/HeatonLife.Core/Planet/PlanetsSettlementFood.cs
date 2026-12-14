using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsFoodWeb
    {
        // Keep the initial conditions of each uninterrupted interval. Observing an
        // intermediate year rounds the published headcount, never the next projection.
        private sealed class SettlementFoodInterval
        {
            internal readonly PlanetsSettlement Site;
            internal readonly CensusSpecies Species;
            internal readonly double OpeningFood, FoodTarget, Capacity;
            internal readonly long OpeningResidents;

            internal SettlementFoodInterval(PlanetsSettlement site, CensusSpecies species, double foodTarget, double capacity)
            {
                Site = site;
                Species = species;
                OpeningFood = site.HouseholdFood;
                OpeningResidents = species.Residents![site.Region];
                FoodTarget = foodTarget;
                Capacity = capacity;
            }
        }

        private List<SettlementFoodInterval>? settlementFood;
        private long settlementFoodYear;
        private double foodSunlight = 1;
        private readonly HashSet<(int species, int region)> inhabitedSites = new();

        internal void ResetSettlementFood(long at, double transmission = 1)
        {
            settlementFood = null;
            settlementFoodYear = at;
            foodSunlight = transmission;
        }

        private List<SettlementFoodInterval> OpenSettlementFood()
        {
            var intervals = new List<SettlementFoodInterval>(societies!.Settlements.Count);
            foreach (var site in societies.Settlements)
            {
                int i = site.Region;
                var pop = SettlementPopulation(site, out var hunter, out var animal);
                if (site.Stock <= 0 || !censusSlots.TryGetValue(pop, out var slot)) continue;
                var species = slot.Species.Find(s => s.Id == site.SpeciesId);
                if (species?.Residents == null || species.Residents[i] <= 0 || pop.Stock[i] <= 0) continue;
                double harvest = Math.Clamp((site.ManagedHarvest + site.CooperativeCatch) / (.30 * site.Stock), 0, 1);
                double sun = Math.Clamp(light[i] * initialFlux * (1 + brightening * (year / 1_000_000L)) *
                    exposed[regionBand[i]] * foodSunlight, 0, 1);
                int wet = 0;
                foreach (int n in neighbors[i]) if (DepthAt(n) > 0) wet++;
                double access = (double)wet / neighbors[i].Length;
                bool aquatic = hunter != null || animal!.IsInherited && animal.ParentSlot == -1;
                double habitat = aquatic == (DepthAt(i) > 0) ? 1 : .25;
                double target = habitat * (.20 + .40 * harvest + .25 * sun + .15 * access);
                if (divertedWater != null && DepthAt(i) <= 0) target = Math.Clamp(target + .25 * DivertedWaterAt(i), 0, 1);
                double capacity = pop.Stock[i] * species.Fraction(i) * (species.LocalScale?[i] ?? species.BaseScale);
                intervals.Add(new SettlementFoodInterval(site, species, target, capacity));
            }
            return intervals;
        }

        internal bool ProjectSettlementFood(long through)
        {
            long elapsed = through - settlementFoodYear;
            if (elapsed <= 0 || societies == null || societies.Settlements.Count == 0) return false;
            settlementFood ??= OpenSettlementFood();
            double foodMemory = DetMath.Exp(-elapsed / 5.0), peopleMemory = DetMath.Exp(-elapsed / 50.0);
            foreach (var interval in settlementFood)
            {
                var site = interval.Site;
                double target = interval.FoodTarget;
                double initialSurplus = interval.OpeningFood - target;
                site.HouseholdFood = Math.Clamp(target + initialSurplus * foodMemory, 0, 1);
                // Integrate generation-scale population change while stores are
                // adjusting, so a shipment can bridge a shortage without conferring permanent growth.
                double supported = (.50 + .85 * target) * (1 - peopleMemory)
                    + .85 * initialSurplus * (peopleMemory - foodMemory) / 9;
                long count = Whole(interval.OpeningResidents * peopleMemory + interval.Capacity * supported);
                var residents = interval.Species.Residents!;
                interval.Species.Total = checked(interval.Species.Total + (count - residents[site.Region]));
                residents[site.Region] = count;
            }
            return settlementFood.Count != 0;
        }
    }

    public sealed partial class PlanetsEcology
    {
        private void ResetSettlementFood(long year, bool droughtAssessment = false)
        {
            FoodWeb?.RefreshWaterDiversions?.Invoke(year);
            FoodWeb?.ResetSettlementFood(year, (impacts?.TransmissionAt(year) ?? 1) * DisasterLightAt(year));
            CheckStandingWaterPartners(year);
            UpdateWaterReserves(year, droughtAssessment);
        }
    }
}
