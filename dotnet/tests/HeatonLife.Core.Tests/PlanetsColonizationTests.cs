using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>See spec/planets.md, Migration to new territory.</summary>
    public sealed class PlanetsColonizationTests
    {
        private static FoodWebPopulation Population(PlanetsFoodWeb web, int id) =>
            web.Hunters.FirstOrDefault(h => h.SpeciesId == id)?.Population ??
            web.Diversity!.Animals.Concat(web.InheritedAnimals).Single(a => a.SpeciesId == id).Population;

        // A channel turns from 0 through 8, 9, ... around a dry headland. Only the last cell has prey.
        private static (PlanetsFoodWeb web, PlanetsSettlement home, int target) Voyage(
            int level, int distance, double transit = .125, double depth = .125, bool freight = true,
            bool? established = null)
        {
            const int size = 16;
            const double founder = .0001 / size;
            int target = 7 + distance;
            var heights = Enumerable.Repeat(.25, size).ToArray();
            heights[0] = -.125;
            for (int i = 8; i < target; i++) heights[i] = -transit;
            heights[target] = -depth;
            // The surface film retains ten percent of a small inventory, capped at five meters.
            double water = (.125 + (distance - 1) * transit + depth) / size;
            var config = new PlanetConfig(7, bands: 2, sectors: 8, waterInventory: Math.Min(water / .9, water + .005))
            {
                opening = new RegionalOpening { age_years = 100, elevation_km = heights }
            };
            var web = PlanetsEcology.WithCoastalCommunities(config, 7).FoodWeb!;
            Assert.Equal(depth, web.DepthAt(target), 12);
            var hunter = web.Hunters[0];
            hunter.SpeciesId = 42;
            foreach (int i in new[] { 0, target })
            {
                hunter.CatchRate[i] = .7;
                web.Grazers.Stock[i] = web.Algae.Stock[i] = 100 * founder;
                web.Grazers.Established[i] = web.Algae.Established[i] = true;
            }
            var pop = hunter.Population;
            pop.Stock[0] = pop.LocalGrowth[0] = 10 * founder;
            pop.Present[0] = pop.Established[0] = true;
            pop.RawOccupied = pop.Count = 1;
            var residents = new double[size];
            residents[0] = 1000;
            if (established.HasValue)
            {
                residents[target] = 40;
                pop.Stock[target] = (established.Value ? 3 : 1.5) * founder;
                pop.LocalGrowth[target] = 1.1 * founder;
                pop.Present[target] = true;
                pop.Established[target] = established.Value;
                pop.RawOccupied++;
                if (established.Value) pop.Count++;
            }
            web.SeedSurveyPopulation(pop, hunter.SpeciesId, new SpeciesTemplate
            {
                name = hunter.Name,
                group = hunter.Group,
                individuals = residents.Sum(),
                regional_individuals = residents
            }, pop.Stock);
            web.FinishSurveyCensus(100);
            var home = web.Societies!.Add(0, 0, hunter.SpeciesId, hunter.Group);
            home.Stock = home.Nursery = pop.Stock[0];
            home.CurrentLevel = home.PeakLevel = level;
            home.LocalLevel = 3;
            home.TrainedHelpers = home.Reserve = home.ManagedHarvest = .2 * home.Stock;
            home.Apprentices = .01 * home.Stock;
            home.HouseholdFood = .75;
            home.FoodForTrade = freight ? .1 : 0;
            return (web, home, target);
        }

        [Theory]
        [InlineData(3, 2)]
        [InlineData(5, 3)]
        [InlineData(7, 4)]
        [InlineData(9, 6)]
        public void SwimmersPayForEveryLegAndCannotExceedTheirRange(int level, int reach)
        {
            var (far, origin, _) = Voyage(level, reach + 1);
            Assert.False(far.ExpandRange(600));
            Assert.Empty(far.Societies!.Migrations);
            Assert.Equal(1000, far.RegionInhabitants(origin));

            var (web, home, target) = Voyage(level, reach);
            double reserve = home.Reserve;
            Assert.True(web.ExpandRange(600));
            var move = Assert.Single(web.Societies!.Migrations);
            Assert.Equal(target, move.ToRegion);
            Assert.Equal(80, move.Individuals);
            Assert.Equal(reserve - reach * .5 * move.BiomassMoved * web.Hunters[0].Upkeep, home.Reserve, 15);
        }

        [Theory]
        [InlineData(9, 2, 0, .125, true, false)] // Land breaks the route.
        [InlineData(9, 2, .125, .125, false, false)]
        [InlineData(4, 2, .5, .125, true, false)]
        [InlineData(5, 2, .5, .125, true, true)]
        [InlineData(9, 2, .125, .5, true, false)]
        [InlineData(9, 1, .125, .2, true, false)]
        [InlineData(3, 1, .125, .199, false, true)]
        public void SwimmersNeedAConnectedChannelAndAShallowDestination(int level, int distance,
            double transit, double depth, bool freight, bool reachable)
        {
            var (web, _, target) = Voyage(level, distance, transit, depth, freight);
            Assert.Equal(reachable, web.ExpandRange(600));
            if (reachable) Assert.Equal(target, Assert.Single(web.Societies!.Migrations).ToRegion);
            else Assert.Empty(web.Societies!.Migrations);
        }

        [Theory]
        [InlineData(true)]
        [InlineData(false)]
        public void FoundersJoinResidentsWithoutFreeFoodGrowthOrAdvancement(bool established)
        {
            var (web, home, target) = Voyage(3, 1, established: established);
            var pop = web.Hunters[0].Population;
            double stock = pop.Stock[target], growth = pop.LocalGrowth[target];
            Assert.True(web.ExpandRange(600));
            var move = Assert.Single(web.Societies!.Migrations);
            var away = Assert.Single(web.Societies.Settlements, s => s.Region == target);
            Assert.Equal((40L, 80L, 120L), (move.TargetBefore, move.Individuals, move.TargetAfter));
            Assert.Equal(120, web.RegionInhabitants(away));
            Assert.Equal(1040, web.RegionInhabitants(home) + web.RegionInhabitants(away));
            Assert.Same(home.Civilization, away.Civilization);
            Assert.Equal(stock + move.BiomassMoved, pop.Stock[target]);
            Assert.Equal(pop.Stock[target], away.Stock);
            Assert.Equal(move.FoodCarried, away.Stock * away.HouseholdFood, 15);
            Assert.Equal(growth, pop.LocalGrowth[target]);
            Assert.Equal(established, pop.Established[target]);
            Assert.Equal((0, 0, 0), (away.CurrentLevel, away.LocalLevel, away.KnowledgeLevel));
        }

        [Fact]
        public void FoundingFeedExpiresAndCannotSubstituteForARealLocalHarvest()
        {
            var earth = PlanetsSession.Create("solar-earth", 20005);
            var web = earth.World.FoodWeb!;
            earth.AdvanceTo(1_248_001_400);
            var away = Assert.Single(web.Societies!.Settlements, s => s.Region == 518);
            double unit = .0001 / web.RegionCount;
            Assert.Equal(2, away.FeedRounds);
            Assert.Equal(unit - web.Algae.Stock[away.Region] + .01 * unit, away.FoundingFeed, 14);

            // A small herd leaves unused feed after the second round.
            away.Nursery = .01 * unit;
            foreach (int left in new[] { 1, 0 })
            {
                double previous = away.Nursery;
                web.FeedNewNursery(away, true);
                Assert.True(away.Nursery > previous);
                Assert.Equal(left, away.FeedRounds);
                Assert.Equal(0, away.ManagedHarvest);
                Assert.Equal(0, away.LocalLevel);
            }
            Assert.Equal(0, away.FoundingFeed);
            double final = away.Nursery;
            web.FeedNewNursery(away, true);
            Assert.Equal(final, away.Nursery);
        }

        [Fact]
        public void ColonistsMoveBeforeTheNextEcologyUpdateAndEarnLocalEstablishment()
        {
            const long end = 1_400_000_000;
            var direct = PlanetsSession.Create("solar-earth", 20005);
            var web = direct.World.FoodWeb!;
            var societies = web.Societies!;
            var departures = new Dictionary<PlanetsSettlement, long>();
            var colonies = new Dictionary<PlanetsSettlement, long>();
            var moves = new List<PlanetsSettlementMigration>();
            bool established = false;
            societies.ResidentsMigrated += move =>
            {
                if (!move.IsFounding) return;
                moves.Add(move);
                var from = Assert.Single(societies.Settlements, s => s.Region == move.FromRegion && s.SpeciesId == move.SpeciesId);
                var to = Assert.Single(societies.Settlements, s => s.Region == move.ToRegion && s.SpeciesId == move.SpeciesId);
                if (departures.TryGetValue(from, out long last)) Assert.True(move.Year - last >= 100);
                if (colonies.TryGetValue(from, out long arrival)) Assert.True(move.Year > arrival);
                departures[from] = move.Year;
                colonies.Add(to, move.Year);

                Assert.NotEqual(0, move.Year % 1_000_000);
                Assert.True(from.CurrentLevel >= 3);
                Assert.Equal(web.DepthAt(from.Region) > 0, web.DepthAt(to.Region) > 0);
                bool swimmer = web.DepthAt(from.Region) > 0;
                if (swimmer) Assert.True(web.DepthAt(to.Region) < .2);
                if (!web.DisasterNeighbors(from.Region).Contains(to.Region))
                {
                    Assert.True(from.FoodForTrade > 0);
                    int rows = Math.Abs(from.Region / web.Sectors - to.Region / web.Sectors);
                    int cols = Math.Abs(from.Region % web.Sectors - to.Region % web.Sectors);
                    cols = Math.Min(cols, web.Sectors - cols);
                    if (!swimmer) Assert.True(rows == 0 || cols == 0);
                    int reach = from.CurrentLevel >= 9 ? 6 : from.CurrentLevel >= 7 ? 4 : from.CurrentLevel >= 5 ? 3 : 2;
                    Assert.InRange(rows + cols, 2, reach);
                    if (from.CurrentLevel < 5)
                        Assert.Contains(web.DisasterNeighbors(from.Region),
                            i => web.DepthAt(i) <= .2 && web.DisasterNeighbors(i).Contains(to.Region));
                }
                Assert.InRange(move.Individuals, 2L, (long)Math.Floor(.08 * move.SourceBefore));
                Assert.Equal(move.SourceBefore - move.Individuals, web.RegionInhabitants(from));
                Assert.Equal(move.TargetBefore + move.Individuals, web.RegionInhabitants(to));
                Assert.Equal(from.CivilizationId, move.FromCivilizationId);
                Assert.Equal(from.CivilizationId, move.ToCivilizationId);
                Assert.Same(from.Civilization, to.Civilization);
                Assert.Equal(move.TargetAfter, to.CivicPopulationAt(web.RegionInhabitants(to)).Sum(r => r.Inhabitants));

                var population = Population(web, move.SpeciesId);
                Assert.True(population.Present[to.Region]);
                Assert.True(move.BiomassMoved > 0);
                if (move.TargetBefore == 0)
                {
                    Assert.False(population.IsEstablished(to.Region));
                    Assert.Equal(0, population.LocalGrowth[to.Region]);
                    Assert.Equal(move.BiomassMoved, to.Stock);
                }
                else Assert.True(to.Stock > move.BiomassMoved);
                Assert.Equal(population.BiomassAt(to.Region), to.Stock);
                Assert.Equal(move.FoodCarried, to.Stock * to.HouseholdFood, 15);
                Assert.True(to.Nursery > 0 && to.Reserve > 0 && to.TrainedHelpers > 0);
                Assert.Equal(0, to.CurrentLevel);
                Assert.Equal(0, to.KnowledgeLevel);
                Assert.Equal(0, to.Industry.PublicWorks);
            };
            societies.Changed += change =>
            {
                if (change.Level < 1 || !colonies.TryGetValue(change.Site, out long arrival)) return;
                Assert.True(change.Year > arrival);
                Assert.True(Population(web, change.SpeciesId).IsEstablished(change.Region));
                if (change.Year / 1_000_000 == arrival / 1_000_000) established = true;
            };
            direct.AdvanceTo(end);
            Assert.NotEmpty(moves);
            Assert.True(established, "A colony should sustain itself before the next ecology update.");

            // Look on both sides of the first departure, then reload with the outpost still new.
            var first = moves[0];
            var stepped = direct.ReplayTo(first.Year - 1);
            var pop = Population(stepped.World.FoodWeb!, first.SpeciesId);
            double before = pop.BiomassAt(first.FromRegion);
            double local = pop.BiomassAt(first.ToRegion);
            bool wasEstablished = pop.IsEstablished(first.ToRegion);
            double growth = pop.LocalGrowth[first.ToRegion];
            stepped.AdvanceTo(first.Year);
            Assert.Equal(before - first.BiomassMoved, pop.BiomassAt(first.FromRegion), 15);
            Assert.Equal(local + first.BiomassMoved, pop.BiomassAt(first.ToRegion), 15);
            Assert.Equal(wasEstablished, pop.IsEstablished(first.ToRegion));
            Assert.Equal(growth, pop.LocalGrowth[first.ToRegion]);
            Assert.Contains(stepped.InspectRegion(first.ToRegion).Settlements,
                site => site.SpeciesId == first.SpeciesId && site.FoundedByMigrants && site.PeakLevel == 0);
            using var save = new MemoryStream();
            stepped.Save(save);
            save.Position = 0;
            var reopened = PlanetsSession.Load(save);
            var expected = direct.Snapshot();
            foreach (var session in new[] { stepped, reopened })
            {
                session.AdvanceTo(first.Year + 1);
                session.AdvanceTo(end);
                var actual = session.Snapshot();
                Assert.Equal(societies.Migrations.ToArray(), session.World.FoodWeb!.Societies!.Migrations.ToArray());
                Assert.Equal(expected.IntelligentPopulation, actual.IntelligentPopulation);
                Assert.Equal(expected.WorkingDigitalLinks, actual.WorkingDigitalLinks);
                Assert.Equal(expected.Settlements.Select(s => (s.SpeciesId, s.CivilizationId, s.Region, s.Inhabitants, s.CurrentLevel, s.FoodInventory)),
                    actual.Settlements.Select(s => (s.SpeciesId, s.CivilizationId, s.Region, s.Inhabitants, s.CurrentLevel, s.FoodInventory)));
            }
        }
    }
}
