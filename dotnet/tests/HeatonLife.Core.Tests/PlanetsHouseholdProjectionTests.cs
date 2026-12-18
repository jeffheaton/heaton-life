using System;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Exact projections between workshop dates, per spec/planets.md.</summary>
    public sealed class PlanetsHouseholdProjectionTests
    {
        [Fact]
        public void FarmsSharingARegionReopenTogetherAfterReachingEquilibrium()
        {
            // Run the same changes with and without re-reading every farm at each opening.
            static (long shared, long competing, long solo, double carry, double food) Run(bool refreshAll)
            {
                var session = PlanetsSession.Create("earth-modern", 58104);
                var web = session.World.FoodWeb!;
                var culture = web.Societies!;
                var other = web.Diversity!.Animals.First(a => a.Group == "Invertebrates");
                var site = culture.Settlements
                    .Where(s => web.DepthAt(s.Region) == 0 && other.Population.Stock[s.Region] > 0 &&
                        s.CurrentLevel >= 3 && s.ProductiveHarvests >= 2 && s.TrainedHelpers > 0)
                    .OrderBy(web.RegionInhabitants).First();
                int region = site.Region;
                var neighbor = culture.Add(other.CultureSlot * web.RegionCount + region, region, other.SpeciesId, other.Group);
                double founder = .0001 / web.RegionCount;
                web.Diversity.Moisture[region] = web.Diversity.Warmth[region] = 1;
                web.Shore!.Plants.Population.Stock[region] = founder;
                neighbor.CurrentLevel = 3;
                neighbor.ProductiveHarvests = 3;
                neighbor.TrainedHelpers = founder;
                neighbor.Stock = other.Population.Stock[region];
                site.ManagedHarvest = .15 * site.Stock + founder;
                neighbor.ManagedHarvest = .15 * neighbor.Stock + founder;
                long at = session.AgeYears;
                web.ResetSettlementFood(at, refreshSurface: true);
                void Settle()
                {
                    if (refreshAll) web.ResetSettlementFood(at);
                    web.FinishHouseholds(at += 10_000);
                }

                for (int k = 0; k < 4; k++) Settle();
                long shared = web.RegionInhabitants(site);
                double carry = site.ResidentFraction;
                Settle();
                Assert.Equal(shared, web.RegionInhabitants(site));
                Assert.Equal(carry, site.ResidentFraction);
                Assert.NotEqual(0, carry);

                // One competitor's larger share reduces the other farm's capacity.
                neighbor.ManagedHarvest *= 10;
                web.InvalidateFoodRegion(region);
                Settle();
                long competing = web.RegionInhabitants(site);
                Assert.InRange(competing, 1, shared - 1);
                culture.Remove(culture.Settlements.Count - 1);
                Settle();
                long solo = web.RegionInhabitants(site);
                Assert.True(solo > shared);
                return (shared, competing, solo, site.ResidentFraction, site.HouseholdFood);
            }

            Assert.Equal(Run(true), Run(false));
        }

        [Fact]
        public void MidIntervalRefreshWaitsUntilTheNextOpening()
        {
            static (long count, double carry, double food, long later) Run(bool inspect)
            {
                var session = PlanetsSession.Create("earth-modern", 58104);
                var web = session.World.FoodWeb!;
                var site = web.Societies!.Settlements.First(s => s.CurrentLevel == 9 && web.DepthAt(s.Region) == 0);
                long start = session.AgeYears;
                site.HouseholdFood = .15;
                web.ResetSettlementFood(start);
                if (inspect)
                {
                    web.ProjectSettlementFood(start + 4);
                    web.InvalidateHouseholds();
                }
                web.FinishHouseholds(start + 37);
                long count = web.RegionInhabitants(site);
                double fraction = site.ResidentFraction, food = site.HouseholdFood;
                site.HouseholdFood = .06;
                if (inspect) web.InvalidateFoodRegion(site.Region);
                else web.ResetSettlementFood(start + 37);
                web.FinishHouseholds(start + 65);
                return (count, fraction, food, web.RegionInhabitants(site));
            }

            Assert.Equal(Run(false), Run(true));
        }
    }
}
