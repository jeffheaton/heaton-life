using System;
using System.Collections.Generic;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Geographic expansion between harvests in spec/planets.md. See test_planets_colonization.py.</summary>
    public sealed class PlanetsRangeTests
    {
        private const double Founder = .0001 / 8;

        private static (PlanetsFoodWeb web, PlanetsSettlement home, PlanetsAnimal animal) Foragers(
            double depth = 0, int level = 1, bool shared = false)
        {
            // A flat two-row map, optionally separated from all three neighbors by water.
            var heights = Enumerable.Repeat(.1, 8).ToArray();
            heights[1] = heights[3] = heights[4] = -depth;
            var config = new PlanetConfig(7, bands: 2, sectors: 4,
                waterInventory: depth == 0 ? 0 : Math.Round(.005 + depth * 3 / 8, 8))
            {
                opening = new RegionalOpening { age_years = 100, elevation_km = heights }
            };
            var web = PlanetsEcology.WithCoastalCommunities(config, 7).FoodWeb!;
            var plants = web.Shore!.Plants;
            Array.Fill(plants.Suitable, true);
            Array.Fill(plants.Population.Stock, 100 * Founder);
            Array.Fill(plants.Population.Established, true);
            Array.Fill(plants.Population.Present, true);
            plants.Population.RawOccupied = plants.Population.Count = 8;
            Array.Fill(web.Diversity!.Warmth, 1);
            Array.Fill(web.Diversity.Moisture, 1);
            var animal = web.Diversity.Animals.Last();
            animal.SpeciesId = 42;
            Array.Fill(animal.Suitability, .3);
            var pop = animal.Population;
            pop.Stock[0] = pop.LocalGrowth[0] = 10 * Founder;
            pop.Present[0] = pop.Established[0] = true;
            pop.RawOccupied = pop.Count = 1;
            void Seed(int id, int residents, double fraction)
            {
                var regional = new double[8];
                regional[0] = residents;
                var surveyed = new SpeciesTemplate
                {
                    name = "Species " + id,
                    group = animal.Group,
                    individuals = residents,
                    regional_individuals = regional
                };
                web.SeedSurveyPopulation(pop, id, surveyed, pop.Stock.Select(x => x * fraction).ToArray());
            }
            Seed(42, 1000, shared ? .75 : 1);
            if (shared) Seed(73, 300, .25);
            web.FinishSurveyCensus(100);
            var home = web.Societies!.Add(animal.CultureSlot * 8, 0, animal.SpeciesId, animal.Group);
            home.Stock = home.Nursery = pop.Stock[0];
            home.LocalLevel = home.PeakLevel = home.CurrentLevel = level;
            home.TrainedHelpers = home.Reserve = home.ManagedHarvest = .2 * home.Stock;
            home.Apprentices = .01 * home.Stock;
            home.HouseholdFood = .75;
            home.FoodForTrade = .1;
            return (web, home, animal);
        }

        private static long Residents(PlanetsFoodWeb web, int? region) =>
            web.ObservePopulations(region).Single(r => r.SpeciesId == 42).Individuals;

        [Fact]
        public void ForagersMoveBeforeFarmingAndMustFeedLocallyToEstablish()
        {
            var (web, home, animal) = Foragers();
            var pop = animal.Population;
            var plants = web.Shore!.Plants.Population;
            int target = web.DisasterNeighbors(0)[0];
            Assert.Equal(3, target); // west across the longitude seam
            var moves = new List<(long, int, int, int, double)>();
            web.LandDispersed += (year, species, src, dst, mass) => moves.Add((year, species, src, dst, mass));
            double opening = pop.Stock[0], food = plants.Stock[target];
            double staff = home.TrainedHelpers, trainees = home.Apprentices;
            Assert.True(web.HasRangeSources());
            Assert.True(web.ExpandRange(600));
            double sent = opening * .12;
            Assert.Equal((600L, 42, 0, target, sent), Assert.Single(moves));
            Assert.Equal(880, Residents(web, 0));
            Assert.Equal(120, Residents(web, target));
            Assert.Equal(1000, Residents(web, null));
            Assert.Equal(opening, pop.Stock.Sum(), 15);
            Assert.Equal(opening - sent, pop.Stock[0]);
            Assert.Equal(pop.Stock[0], home.Stock, 15);
            Assert.Equal(food - sent * animal.Upkeep / .4, plants.Stock[target]);
            Assert.True(pop.Present[target]);
            Assert.False(pop.IsEstablished(target));
            Assert.Equal(0, pop.LocalGrowth[target]);
            Assert.Same(home, Assert.Single(web.Societies!.Settlements));
            Assert.Equal(staff * .88, home.TrainedHelpers);
            Assert.Equal(trainees * .88, home.Apprentices);

            // Keep the arrivals isolated. With only the protected seed stock, growth must stop.
            Array.Fill(animal.Suitability, 0);
            animal.Suitability[target] = .3;
            food = plants.Stock[target];
            plants.Stock[target] = Founder;
            Assert.False(web.ExpandRange(1100));
            Assert.Equal(120, Residents(web, target));
            Assert.False(pop.IsEstablished(target));
            plants.Stock[target] = food;
            Assert.True(web.ExpandRange(1600));
            Assert.True(pop.IsEstablished(target));
            double growth = pop.Stock[target] - sent;
            long births = (long)Math.Floor(growth * (1000 / opening) + .5);
            Assert.Equal(120 + births, Residents(web, target));
            Assert.Equal(1000 + births, Residents(web, null));
            Assert.Equal(growth + sent * animal.Upkeep, (food - plants.Stock[target]) * .4, 15);
        }

        [Theory]
        [InlineData(true, true)]
        [InlineData(false, true)]
        [InlineData(true, false)]
        public void ForagersRequireBothAWorkingNurseryAndRegrowthToEstablishOnSparseLand(
            bool stockedNursery, bool productive)
        {
            var (web, home, animal) = Foragers();
            var shore = web.Shore!;
            var plants = shore.Plants.Population;
            int target = web.DisasterNeighbors(0)[0];
            Assert.True(web.ExpandRange(600));
            Assert.Equal(120, Residents(web, target));

            // After migration the home farm can teach tending. Block further journeys.
            Array.Fill(animal.Suitability, 0);
            animal.Suitability[target] = .3;
            home.LocalLevel = home.CurrentLevel = home.PeakLevel = 3;
            home.ManagedCrop = true;
            if (!stockedNursery) home.Nursery = 0;
            double opening = plants.Stock[target] = 7.5 * Founder;
            shore.ForageRate[target] = .4;
            shore.ForageBudget[target] = productive ? 2 * Founder : 0;
            Assert.True(web.ExpandRange(1100));
            Assert.False(animal.Population.IsEstablished(target));
            Assert.Equal(stockedNursery ? opening : 0, shore.ForageCeiling[target]);
            double remaining = plants.Stock[target];
            Assert.Equal(opening * (stockedNursery ? .78 : .90), remaining, 15);

            // Only a tended patch with new production can supply a full second meal.
            Assert.True(web.ExpandRange(1600));
            bool restored = stockedNursery && productive;
            double second = restored ? opening : remaining;
            Assert.Equal(second * (stockedNursery ? .78 : .90), plants.Stock[target], 15);
            Assert.Equal(restored, animal.Population.IsEstablished(target));
            Assert.Same(home, Assert.Single(web.Societies!.Settlements));
        }

        [Fact]
        public void ConsumedForageRecoversWithinTheLocalRateBudgetAndCeiling()
        {
            var (web, _, _) = Foragers(shared: true);
            var shore = web.Shore!;
            var pop = shore.Plants.Population;
            Array.Fill(shore.ForageCeiling, 100 * Founder);
            Array.Fill(shore.ForageRate, .2);
            Array.Fill(shore.ForageBudget, 3 * Founder);
            Assert.False(web.ExpandRange(600)); // No forage has been eaten.

            pop.Stock[1] = pop.Stock[2] = 10 * Founder;
            pop.Stock[3] -= .5 * Founder;
            shore.ForageBudget[2] = Founder;
            Assert.True(web.ExpandRange(1100));
            Assert.Equal(12 * Founder, pop.Stock[1], 15); // Growth rate
            Assert.Equal(11 * Founder, pop.Stock[2], 15); // Primary production
            Assert.Equal(100 * Founder, pop.Stock[3], 15); // Pre-meal stock
            Assert.Equal(100 * Founder, pop.Stock[4]);
            // Replacing a meal does not grant a second seed crop.
            Assert.All(shore.PlantProduction, value => Assert.Equal(0, value));
            Assert.All(pop.LocalGrowth, value => Assert.Equal(0, value));
        }

        [Fact]
        public void LostUnsuitableFloodedAndDisasterPatchesCannotRenewForage()
        {
            var (web, _, _) = Foragers(depth: .2, shared: true);
            var shore = web.Shore!;
            var pop = shore.Plants.Population;
            Array.Fill(shore.ForageCeiling, 100 * Founder);
            Array.Fill(shore.ForageRate, .2);
            Array.Fill(shore.ForageBudget, 3 * Founder);
            var report = new PlanetsDisasterReport("explosive_eruption", 100, 2, 0, 5, 1)
            {
                Footprint = new Dictionary<int, double> { [2] = 1 }
            };
            web.ApplyLocalDisaster(report, 100, 1);
            Assert.True(web.PlantRecoverySinceTick);
            Assert.Equal(60 * Founder, pop.Stock[2], 15);
            Assert.True(pop.IsEstablished(2));
            pop.Stock[3] = pop.Stock[5] = pop.Stock[6] = 10 * Founder;
            Assert.True(web.DepthAt(3) > 0);
            shore.Plants.Suitable[5] = false;
            pop.Established[6] = false; // New seedlings
            pop.Stock[7] = 0;
            pop.Present[7] = pop.Established[7] = false;
            pop.RawOccupied--;
            pop.Count -= 2;
            var before = pop.Stock.ToArray();
            Assert.False(web.ExpandRange(600));
            Assert.Equal(before, pop.Stock);
        }

        [Fact]
        public void OnlyAnEstablishedPatchSendsSeedsToTheMoistestNeighbor()
        {
            var (web, home, animal) = Foragers(shared: true);
            var plants = web.Shore!.Plants.Population;
            Array.Clear(plants.Stock, 1, 7);
            Array.Clear(plants.Established, 1, 7);
            Array.Clear(plants.Present, 1, 7);
            plants.RawOccupied = plants.Count = 1;
            Array.Fill(web.Shore.PlantProduction, 10 * Founder);
            web.Diversity!.Moisture[3] = .7;
            web.Diversity.Moisture[1] = .6;
            web.Diversity.Moisture[4] = .9;
            double opening = plants.Stock[0], offer = .04 * web.Shore.PlantProduction[0];
            var moves = new List<(long, int, int, double, double)>();
            web.PlantDispersed += (y, a, b, cost, mass) => moves.Add((y, a, b, cost, mass));
            Assert.True(web.ExpandRange(600));
            Assert.Equal((600L, 0, 4, offer, .98 * offer), Assert.Single(moves));
            Assert.Equal(opening - offer, plants.Stock[0]);
            Assert.Equal(.98 * offer, plants.Stock[4]);
            Assert.Equal(2, plants.RawOccupied);
            Assert.Equal(1, plants.Count);
            Assert.False(plants.IsEstablished(4));
            Assert.Equal(0, plants.LocalGrowth[4]);
            Assert.Equal(home.Stock, animal.Population.Stock[0]);
        }

        [Fact]
        public void WildlifeMovesAtHalfSpeedAndCannotSendAnotherSpeciesPopulation()
        {
            var (wildlife, _, _) = Foragers(level: 0);
            Assert.True(wildlife.ExpandRange(600));
            Assert.Equal(60, Residents(wildlife, 3));
            var (mixed, home, _) = Foragers(shared: true);
            Assert.False(mixed.ExpandRange(600));
            Assert.Equal(1000, Residents(mixed, 0));
            Assert.Equal(300, mixed.ObservePopulations(0).Single(s => s.SpeciesId == 73).Individuals);
            Assert.Equal(-1, home.LastDepartureYear);
        }

        [Theory]
        [InlineData(.2, 0, false)]
        [InlineData(.2, 1, true)]
        [InlineData(.201, 1, false)]
        [InlineData(.2, 3, true)]
        [InlineData(.201, 4, false)]
        [InlineData(1, 5, true)]
        public void CrossingRequiresSuitableWaterDepthOrFundedTransport(double depth, int level, bool reachable)
        {
            var (web, home, _) = Foragers(depth, level);
            Assert.Equal(depth, web.DepthAt(3), 12);
            double reserve = home.Reserve;
            Assert.Equal(reachable, web.ExpandRange(600));
            if (!reachable)
            {
                Assert.Equal(1000, Residents(web, 0));
                Assert.Equal(reserve, home.Reserve);
            }
            else if (level < 3)
            {
                Assert.Equal(60, Residents(web, 2));
                Assert.Empty(web.Societies!.Migrations);
            }
            else
            {
                var move = Assert.Single(web.Societies!.Migrations);
                Assert.Equal(2, move.ToRegion);
                Assert.Equal(80, move.Individuals);
                Assert.True(home.Reserve < reserve);
            }
        }
    }
}
