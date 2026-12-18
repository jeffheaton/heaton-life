using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsCivilizationTests
    {
        [Fact]
        public void IndependentFoundersStayDistinctAfterContactAndColonistsKeepTheirFoundersIdentity()
        {
            int[][] neighbors = { new[] { 1 }, new[] { 0, 2 }, new[] { 1, 3 }, new[] { 2, 4 }, new[] { 3 } };
            var societies = new PlanetsSocieties(10, neighbors);
            PlanetsSettlement Found(int region, PlanetsSettlement? founder = null)
            {
                var site = societies.Add(region, region, 11, "Birds", 99, founder);
                site.Stock = 1;
                site.CurrentLevel = 1;
                return site;
            }
            var west = Found(0);
            var east = Found(4);
            Assert.NotEqual(west.CivilizationId, east.CivilizationId);
            Assert.Equal(west.CivilizationId, Found(1).CivilizationId);
            var colony = Found(3, west);
            Assert.Equal(west.CivilizationId, colony.CivilizationId);
            Assert.Equal(east.CivilizationId, societies.At(4)!.CivilizationId);
            var joined = Found(2);
            Assert.Equal(west.CivilizationId, joined.CivilizationId);
            societies.MoveWithCrust(new[] { 4, 3, 2, 1, 0 }, neighbors);
            Assert.Equal(1, colony.Region);
            Assert.Equal(4, east.Civilization.FoundingRegion);
            Assert.Equal(0, east.Region);
            Assert.Equal(99, west.Civilization.FoundedYear);
            Assert.Equal(11, west.Civilization.FounderSpeciesId);
            while (societies.Settlements.Count != 0) societies.Remove(0);
            var successor = Found(0);
            Assert.Equal(3, societies.Civilizations.Count);
            Assert.Equal("Birds · region 0 (#3)", successor.CivilizationName);
            Assert.NotEqual(west.CivilizationId, successor.CivilizationId);
        }

        [Fact]
        public void WorkshopSitesFollowTheGlobalOrderAfterNewArrivalsAndSwapDeletion()
        {
            var societies = new PlanetsSocieties(5);
            var west = societies.Add(0, 0, 11, "Birds");
            var east = societies.Add(1, 1, 11, "Birds");
            var first = societies.Add(2, 2, 11, "Birds", founder: west);
            Assert.Equal(new[] { west, first }, societies.WorkshopSites(west.CivilizationId));
            var last = societies.Add(3, 3, 11, "Birds", founder: west);
            Assert.Equal(new[] { west, first, last }, societies.WorkshopSites(west.CivilizationId));
            societies.Remove(1); // East disappears and the last arrival moves into its slot.
            Assert.Empty(societies.WorkshopSites(east.CivilizationId));
            Assert.Equal(new[] { west, last, first }, societies.WorkshopSites(west.CivilizationId));
        }

        [Fact]
        public void WorkshopSitesFollowTheNewGovernmentWhenAColonyBecomesIndependent()
        {
            int[][] neighbors = { new[] { 1 }, new[] { 0, 2 }, new[] { 1 } };
            var societies = new PlanetsSocieties(3, neighbors);
            var home = societies.Add(0, 0, 11, "Birds");
            var colony = societies.Add(2, 2, 11, "Birds", founder: home);
            colony.FoundedByMigrants = true;
            colony.LocalLevel = 3;
            colony.Stock = colony.ManagedHarvest = 1;
            Assert.Equal(new[] { home, colony }, societies.WorkshopSites(home.CivilizationId));
            societies.Report(10, colony, 3, "First harvest");
            Assert.NotEqual(home.CivilizationId, colony.CivilizationId);
            Assert.Same(home, Assert.Single(societies.WorkshopSites(home.CivilizationId)));
            Assert.Same(colony, Assert.Single(societies.WorkshopSites(colony.CivilizationId)));
        }

        [Fact]
        public void OlderSurveyKeepsItsSingleNamedCivilizationThroughMigration()
        {
            var opening = PlanetStarters.All.Single(s => s.Id == "earth-modern");
            var config = opening.Config;
            var human = config.opening!.species!.Single(s => s.name == "Humans");
            human.society_names = null;
            human.regional_societies = null;
            human.regional_society_populations = null;
            human.society = "Human civilization";
            var world = PlanetsSession.Create(config, opening.Seed);
            using var stream = new MemoryStream();
            world.Save(stream);
            string oldJson = Encoding.UTF8.GetString(stream.ToArray()).Replace(PlanetsSession.Model, "planets-coastal/4");
            using var input = new MemoryStream(Encoding.UTF8.GetBytes(oldJson));
            var loaded = PlanetsSession.Load(input);
            Assert.Equal("planets-coastal/4", loaded.UpgradedFromModel);
            var culture = loaded.World.FoodWeb!.Societies!;
            Assert.Equal("Human civilization", Assert.Single(culture.Civilizations).Name);
            Assert.All(culture.Settlements, site => Assert.Equal(1, site.CivilizationId));
        }

        [Fact]
        public void ModernOpeningAndFamineMatchTheSharedVectorAfterAdvancingRewindingAndReopening()
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(), "planets", "civilization-relief", "params.json")));
            var data = doc.RootElement;
            var world = PlanetsSession.Create(data.GetProperty("starter").GetString()!, data.GetProperty("seed").GetInt32());
            var societies = world.World.FoodWeb!.Societies!;
            long opening = world.OpeningYear;
            int region = data.GetProperty("region").GetInt32();
            Assert.Equal(data.GetProperty("opening_year").GetInt64(), opening);
            Assert.Equal(data.GetProperty("opening").GetArrayLength(), societies.Civilizations.Count);
            Assert.Equal(societies.Civilizations.ToArray(), world.Snapshot().Civilizations.ToArray());
            foreach (var expected in data.GetProperty("opening").EnumerateArray())
            {
                var civ = societies.Civilizations.Single(c => c.Id == expected.GetProperty("id").GetInt32());
                Assert.Equal(expected.GetProperty("name").GetString(), civ.Name);
                Assert.Equal(expected.GetProperty("settlements").GetInt32(), societies.Settlements.Count(s => s.CivilizationId == civ.Id));
            }
            var trace = new List<PlanetsFoodRelief>();
            societies.FoodReliefSent += trace.Add;
            world.TriggerDisaster(data.GetProperty("disaster").GetString()!, region, data.GetProperty("setting").GetInt32());
            foreach (var expected in data.GetProperty("observations").EnumerateArray())
            {
                world.AdvanceTo(opening + expected.GetProperty("years").GetInt32());
                var site = world.InspectRegion(region).Settlements.Single();
                Assert.Equal(expected.GetProperty("inhabitants").GetInt64(), site.Inhabitants);
                Assert.Equal(expected.GetProperty("food").GetDouble(), site.FoodInventory, 12);
                var incoming = trace.Where(d => d.ToRegion == region).ToList();
                Assert.Equal(expected.GetProperty("domestic").GetInt32(), incoming.Count(d => d.FromCivilizationId == d.ToCivilizationId));
                Assert.Equal(expected.GetProperty("foreign").GetInt32(), incoming.Count(d => d.FromCivilizationId != d.ToCivilizationId));
            }
            var deliveries = data.GetProperty("deliveries").EnumerateArray().ToArray();
            var received = trace.Where(d => d.ToRegion == region).ToArray();
            Assert.Equal(deliveries.Length, received.Length);
            for (int i = 0; i < deliveries.Length; i++)
            {
                var d = received[i];
                Assert.Equal(deliveries[i].GetProperty("year").GetInt64(), d.Year);
                Assert.Equal(deliveries[i].GetProperty("from_region").GetInt32(), d.FromRegion);
                Assert.Equal(deliveries[i].GetProperty("to_region").GetInt32(), d.ToRegion);
                Assert.Equal(deliveries[i].GetProperty("from_civilization_id").GetInt32(), d.FromCivilizationId);
                Assert.Equal(deliveries[i].GetProperty("to_civilization_id").GetInt32(), d.ToCivilizationId);
                Assert.Equal(deliveries[i].GetProperty("food").GetDouble(), d.FoodSent, 15);
                Assert.Equal(d.FoodSent, d.FoodReceived);
            }
            var replay = world.ReplayTo(opening + 1);
            replay.AdvanceTo(world.AgeYears);
            using var save = new MemoryStream();
            world.Save(save);
            save.Position = 0;
            foreach (var other in new[] { replay, PlanetsSession.Load(save) })
            {
                Assert.Equal(societies.FoodRelief.ToArray(), other.World.FoodWeb!.Societies!.FoodRelief.ToArray());
                Assert.Equal(world.Snapshot().Settlements.Select(s => (s.Region, s.CivilizationId, s.FoodInventory, s.Inhabitants)),
                    other.Snapshot().Settlements.Select(s => (s.Region, s.CivilizationId, s.FoodInventory, s.Inhabitants)));
                Assert.Equal(world.Snapshot().Settlements.SelectMany(s => s.CivicPopulation.Select(r => (s.Region, r.CivilizationId, r.Inhabitants))),
                    other.Snapshot().Settlements.SelectMany(s => s.CivicPopulation.Select(r => (s.Region, r.CivilizationId, r.Inhabitants))));
            }
        }

        [Fact]
        public void ModernCoastalSurveyPreservesResidentsAndTheirCivicAffiliations()
        {
            using var vector = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(), "planets", "civilization-relief", "params.json")));
            var census = vector.RootElement.GetProperty("mixed_census");
            var session = PlanetStarters.Open("earth-modern");
            var snapshot = session.Snapshot();
            Assert.Equal(census.GetProperty("mixed_regions").GetInt32(), snapshot.Settlements.Count(s => s.CivicPopulation.Count > 1));
            Assert.All(snapshot.Settlements, s => Assert.Equal(s.Inhabitants, s.CivicPopulation.Sum(r => r.Inhabitants)));
            var all = snapshot.Settlements.SelectMany(s => s.CivicPopulation).GroupBy(r => r.CivilizationName)
                .ToDictionary(group => group.Key, group => group.Sum(r => r.Inhabitants));
            CheckCounts(census.GetProperty("world"), all);
            Assert.Equal(snapshot.IntelligentPopulation, all.Values.Sum());
            foreach (var expected in census.GetProperty("regions").EnumerateArray())
            {
                int region = expected.GetProperty("region").GetInt32();
                var site = Assert.Single(session.InspectRegion(region).Settlements);
                Assert.Equal(expected.GetProperty("governing").GetString(), site.CivilizationName);
                CheckCounts(expected.GetProperty("residents"), site.CivicPopulation.ToDictionary(r => r.CivilizationName, r => r.Inhabitants));
            }

            static void CheckCounts(JsonElement expected, Dictionary<string, long> actual)
            {
                Assert.Equal(expected.EnumerateObject().Count(), actual.Count);
                foreach (var group in expected.EnumerateObject()) Assert.Equal(group.Value.GetInt64(), actual[group.Name]);
            }
        }

        [Fact]
        public void CivicSharesFollowMigrantsAndRoundByStableCivilizationId()
        {
            var societies = new PlanetsSocieties(3, new int[][] { new[] { 1 }, new[] { 0, 2 }, new[] { 1 } });
            var source = societies.Add(0, 0, 15, "Mammals", 0, surveyName: "North");
            var host = societies.Add(1, 1, 15, "Mammals", 0, surveyName: "South");
            var third = societies.Add(2, 2, 15, "Mammals", 0, surveyName: "East");
            source.SetCivicCensus(new[] {
                new PlanetsCivilizationResidents(third.CivilizationId, third.CivilizationName, 4),
                new PlanetsCivilizationResidents(source.CivilizationId, source.CivilizationName, 4) });
            Assert.Equal(3, source.CivicPopulationAt(5)[0].Inhabitants);
            Assert.Empty(source.CivicPopulationAt(0));
            source.MoveCivicResidents(host, 8, 3, 3);
            Assert.Equal(new[] { ("North", 2L), ("East", 3L) }, Groups(source, 5));
            Assert.Equal(new[] { ("North", 2L), ("South", 3L), ("East", 1L) }, Groups(host, 6));
            Assert.Equal("South", host.CivilizationName);
            static (string, long)[] Groups(PlanetsSettlement site, long people) =>
                site.CivicPopulationAt(people).Select(r => (r.CivilizationName, r.Inhabitants)).ToArray();
        }

        [Theory]
        [InlineData(6011, 3, 1)] // Governing population is already the remainder.
        [InlineData(6011, 2, 864537)] // No one left in the governing group.
        [InlineData(6011, 2, -1)]
        [InlineData(6011, 7, 1)]
        [InlineData(-1, 2, 1)]
        public void InvalidSurveyedCountsCannotLoseOrDuplicateResidents(int region, int society, long individuals)
        {
            var config = PlanetStarters.All.Single(s => s.Id == "earth-modern").Config;
            var humans = config.opening!.species!.Single(s => s.name == "Humans");
            humans.regional_society_populations = new[] { new SurveyedCivicPopulation {
                region = region, society = society, individuals = individuals } };
            Assert.Throws<ArgumentException>(() => Physics.Validate(config));
        }

        [Fact]
        public void SixCivilizationSaveWithOnlyOneSurveyedAffiliationKeepsItsRecordedGovernorAndResidents()
        {
            var starter = PlanetStarters.All.Single(s => s.Id == "earth-modern");
            var config = starter.Config;
            var species = config.opening!.species!.Single(s => s.name == "Humans");
            species.regional_society_populations = null;
            species.regional_societies![6011] = Array.IndexOf(species.society_names!, "Europe") + 1;
            var world = PlanetsSession.Create(config, starter.Seed);
            using var saved = new MemoryStream();
            world.Save(saved);
            saved.Position = 0;
            var site = Assert.Single(PlanetsSession.Load(saved).InspectRegion(6011).Settlements);
            var residents = Assert.Single(site.CivicPopulation);
            Assert.Equal("Europe", site.CivilizationName);
            Assert.Equal(site.CivilizationId, residents.CivilizationId);
            Assert.Equal(864_537L, residents.Inhabitants);
        }

        [Fact]
        public void DeliveriesDebitSurplusProtectDonorsAndServeDomesticNeighborsFirst()
        {
            var world = PlanetStarters.Open("earth-modern");
            var web = world.World.FoodWeb!;
            var societies = web.Societies!;
            foreach (var s in societies.Settlements) s.HouseholdFood = .58;
            var home = societies.Settlements.Single(s => s.Region == 5664);
            var local = societies.Settlements.Single(s => s.Region == 5663);
            var foreign = societies.Settlements.Single(s => s.Region == 5665);
            home.HouseholdFood = .05;
            local.HouseholdFood = .61;
            foreign.HouseholdFood = .80;
            Assert.True(web.DistributeRelief(world.AgeYears));
            var shipments = societies.FoodRelief.ToArray();
            Assert.Equal(new[] { local.Region, foreign.Region }, shipments.Select(d => d.FromRegion).ToArray());
            Assert.All(shipments, d => Assert.Equal(home.Region, d.ToRegion));
            Assert.Equal(local.CivilizationId, home.CivilizationId);
            Assert.NotEqual(foreign.CivilizationId, home.CivilizationId);
            Assert.True(local.HouseholdFood >= .60 && foreign.HouseholdFood >= .60);
            double sent = (.61 - local.HouseholdFood) * local.Stock + (.80 - foreign.HouseholdFood) * foreign.Stock;
            Assert.Equal(sent, (home.HouseholdFood - .05) * home.Stock, 15);
            Assert.Equal(sent, shipments.Sum(s => s.FoodSent), 15);
            Assert.False(web.DistributeRelief(world.AgeYears));
            Assert.Equal(shipments, societies.FoodRelief.ToArray());
        }
    }
}
