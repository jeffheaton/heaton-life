using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsSettlement
    {
        internal long LastDepartureYear = -1;
        internal bool FoundedByMigrants;
        internal double FoundingFeed;
        internal int FeedRounds;
    }

    /// <summary>Paid expeditions between ordinary harvests. See spec/planets.md, Migration to new territory.</summary>
    public sealed partial class PlanetsFoodWeb
    {
        private static bool IsSwimmer(AquaticHunter? hunter, PlanetsAnimal? animal) =>
            hunter != null || animal!.IsInherited && animal.ParentSlot == -1;

        private static double LocalReturn(AquaticHunter? hunter, PlanetsAnimal? animal, int region) =>
            hunter == null ? animal!.Suitability[region] : hunter.CatchRate[region] * GrazingYield - hunter.Upkeep;

        private readonly Queue<int> voyageFront = new();
        private readonly HashSet<int> voyageSeen = new();

        // Imported algae feed the starting herd, never the local harvest ledger.
        internal void FeedNewNursery(PlanetsSettlement site, bool betweenHarvests)
        {
            if (site.FeedRounds <= 0) return;
            if (betweenHarvests && DepthAt(site.Region) > 0)
            {
                double meal = Math.Min(site.FoundingFeed, .72 * site.Nursery);
                site.Nursery += GrazingYield * meal - GrazerUpkeep * site.Nursery;
                site.FoundingFeed -= meal;
                site.FeedRounds--;
            }
            if (!betweenHarvests || site.FeedRounds <= 0 || site.FoundingFeed <= 0)
            {
                site.FoundingFeed = 0;
                site.FeedRounds = 0;
            }
        }

        private void TryColonization(PlanetsSettlement home)
        {
            if (home.CurrentLevel < 3 || home.LocalLevel < 3 || home.Stock <= 2 * founderStock ||
                home.ManagedHarvest <= 0 || home.Nursery <= 0 || home.TrainedHelpers <= 0 ||
                home.HouseholdFood < RationFloor ||
                home.LastDepartureYear >= 0 && year - home.LastDepartureYear < 100) return;

            int origin = home.Region;
            var pop = SettlementPopulation(home, out var hunter, out var animal);
            bool wet = IsSwimmer(hunter, animal);
            if (wet != (DepthAt(origin) > 0) || !pop.Established[origin] ||
                home.SpeciesId != (hunter?.SpeciesId ?? animal!.SpeciesId) ||
                !censusSlots.TryGetValue(pop, out var slot)) return;
            var species = slot.FindSpecies(home.SpeciesId);
            if (species?.Residents == null) return;
            long residents = species.Residents[origin];
            long count = WholePlaces(residents * Math.Min(.08, (home.Stock - 2 * founderStock) / home.Stock));
            if (count < 2) return;
            double mass = pop.Stock[origin] * species.Fraction(origin) * ((double)count / residents);
            double seed = Math.Min(.10 * home.Nursery, .5 * mass);
            if (mass < .05 * founderStock || seed <= viableStock) return;

            int key = home.Slot - origin;
            int target = -1, distance = 1;
            double best = 0, cargo = 0;
            bool Consider(int region, int edges)
            {
                if (societies!.At(key + region) != null ||
                    (pop.Stock[region] > 0) != (species.Residents[region] > 0) ||
                    pop.Stock[region] > 0 && (!wet || species.Fraction(region) != 1) ||
                    wet != (DepthAt(region) > 0) || exposed[regionBand[region]] <= 0 || stoneTrial!.Relief[region] <= 0)
                    return false;
                double net = LocalReturn(hunter, animal, region);
                if (net <= 0) return false;
                double score, feed = 0;
                if (wet)
                {
                    if (DepthAt(region) >= ShelfDepthKm || !Algae.Established[region] ||
                        !Grazers.Established[region]) return false;
                    double prey = MobileGrazers(region);
                    if (prey <= 2 * founderStock) return false;
                    if (Algae.Stock[region] <= founderStock)
                    {
                        feed = (founderStock - Algae.Stock[region] + viableStock) / .8;
                        if (algalRate[region] <= AlgalUpkeep || feed > .25 * mass / edges ||
                            Algae.Stock[origin] - feed < founderStock) return false;
                    }
                    score = prey * net;
                }
                else
                {
                    var plants = Shore!.Plants.Population;
                    if (!plants.Established[region] || plants.Stock[region] <= founderStock ||
                        FounderFoodBalanceAt(diversity!, animal!, region) <= 0) return false;
                    score = plants.Stock[region] * net / edges;
                }
                if (score > best) { best = score; target = region; distance = edges; cargo = feed; }
                return true;
            }

            double upkeep = hunter?.Upkeep ?? animal!.Upkeep;
            double packed = .5 * mass * upkeep;
            foreach (int j in neighbors[origin]) Consider(j, 1);
            int reach = home.CurrentLevel >= 9 ? 6 : home.CurrentLevel >= 7 ? 4 : home.CurrentLevel >= 5 ? 3 : 2;
            if (target < 0 && wet && home.FoodForTrade > 0)
            {
                // Search one connected ring at a time. Deep channels are transit, not farms.
                voyageFront.Clear();
                voyageSeen.Clear();
                voyageFront.Enqueue(origin);
                voyageSeen.Add(origin);
                for (int step = 1; step <= reach && target < 0 && voyageFront.Count > 0; step++)
                {
                    if (home.Reserve - step * packed < .12 * home.Stock * upkeep) break;
                    int width = voyageFront.Count;
                    for (int k = 0; k < width; k++)
                    {
                        foreach (int j in neighbors[voyageFront.Dequeue()])
                        {
                            if (!voyageSeen.Add(j)) continue;
                            double depth = DepthAt(j);
                            if (depth <= 0 || home.CurrentLevel < 5 && depth > ShelfDepthKm) continue;
                            voyageFront.Enqueue(j);
                            if (step > 1) Consider(j, step);
                        }
                    }
                }
            }
            else if (target < 0 && !wet && home.FoodForTrade > 0)
            {
                foreach (int first in neighbors[origin])
                {
                    if (home.CurrentLevel < 5 && DepthAt(first) > ShelfDepthKm) continue;
                    for (int step = 2; step <= reach; step++)
                    {
                        int next = AlongRoute(origin, first, step);
                        if (next < 0 || Consider(next, step)) break;
                    }
                }
            }
            if (target < 0 || home.Reserve - distance * packed < .12 * home.Stock * upkeep) return;

            if (earthworks != null && distance == 1) ObservePassageTransfer(pop, origin, target);
            var away = societies!.Add(key + target, target, home.SpeciesId, home.Group, year, founder: home);
            home.LastDepartureYear = year;
            home.Nursery -= seed;
            home.Reserve -= distance * packed;
            if (cargo > 0)
            {
                Algae.Stock[origin] -= cargo;
                Algae.LocalGrowth[origin] = Math.Max(0, Algae.LocalGrowth[origin] - cargo);
                if (Shore != null) Shore.AlgalSurplus[origin] = Math.Max(0, Shore.AlgalSurplus[origin] - cargo);
                RefreshStockCensus(Algae);
                away.FoundingFeed = .8 * cargo;
                away.FeedRounds = 2;
            }
            away.Nursery = .85 * seed;
            away.Stock = pop.Stock[target];
            away.HouseholdFood = 0;
            away.Reserve = .8 * packed;
            away.ManagedCrop = home.ManagedCrop;
            away.WorkingToolUses = 1;
            away.FoundedByMigrants = true;
            var party = new MovingHouseholds(home, count, year, 0, false, false);
            MoveHouseholds(year, party, away, residents, count, count, 0, founding: true);
        }
    }
}
