using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public sealed class PlanetsDemographyTests
    {
        private static JsonDocument ReadCensus() => JsonDocument.Parse(File.ReadAllText(
            Path.Combine(TestPaths.VectorRoot(), "planets", "population-census", "params.json")));

        [Fact]
        public void ModernSurveyRunsTheSharedPopulationVectorThroughTheNextEcologyUpdate()
        {
            using var reference = JsonDocument.Parse(File.ReadAllText(
                Path.Combine(TestPaths.VectorRoot(), "planets", "demographics", "params.json")));
            var vector = reference.RootElement;
            var session = PlanetsSession.Create(vector.GetProperty("starter").GetString()!, vector.GetProperty("seed").GetInt32());
            long opening = vector.GetProperty("opening_year").GetInt64();
            foreach (var expected in vector.GetProperty("observations").EnumerateArray())
            {
                session.AdvanceTo(opening + expected.GetProperty("elapsed_years").GetInt64());
                var current = session.Snapshot();
                Assert.Equal(expected.GetProperty("intelligent_population").GetInt64(), current.IntelligentPopulation);
                var history = session.World.BiosphereHistory.Last();
                Assert.Equal(current.IntelligentPopulation, history.IntelligentPopulation);
                Assert.Equal(vector.GetProperty("first_intelligent_group").GetString(), history.FirstIntelligentGroup);
                Assert.Equal(vector.GetProperty("first_intelligent_year").GetInt64(), history.FirstIntelligentYear);
                Assert.Equal(expected.GetProperty("animal_population").GetInt64(), current.AnimalPopulation);
                Assert.Equal(expected.GetProperty("human_population").GetInt64(), current.Populations.Single(p => p.Name == "Humans").Individuals);
                Assert.Equal(expected.GetProperty("living_species").GetInt32(), current.Groups.Sum(g => g.LivingSpecies));
                Assert.Equal(expected.GetProperty("settlements").GetInt32(), current.Settlements.Count);
                Assert.Equal(expected.GetProperty("current_level").GetInt32(), current.CurrentLevel);
                Assert.Equal(expected.GetProperty("working_digital_links").GetInt32(), current.WorkingDigitalLinks);
            }
        }

        [Fact]
        public void SimultaneousFirstObservationUsesTheLowestIntelligentSpeciesId()
        {
            var starter = PlanetStarters.All.Single(s => s.Id == "earth-modern");
            var config = starter.Config;
            var bird = config.opening!.species!.First(t => t.group == "Birds");
            bird.intelligent = true;
            var session = PlanetsSession.Create(config, starter.Seed);
            var living = session.Snapshot().Populations.Where(p => p.Intelligent).OrderBy(p => p.SpeciesId).ToArray();
            Assert.Contains(living, p => p.Group == "Birds");
            Assert.Contains(living, p => p.Group == "Mammals");
            var reading = Assert.Single(session.World.BiosphereHistory);
            Assert.Equal(living[0].Group, reading.FirstIntelligentGroup);
            Assert.Equal(living.Sum(p => p.Individuals), reading.IntelligentPopulation);
            Assert.Equal(session.AgeYears, reading.FirstIntelligentYear);
        }

        [Fact]
        public void LossOfLastResidentPreservesTheFirstGroupAtTheSameAgeAndAfterReload()
        {
            var starter = PlanetStarters.All.Single(s => s.Id == "earth-modern");
            var config = starter.Config;
            var humans = config.opening!.species!.Single(t => t.name == "Humans");
            var distribution = humans.regional_individuals!;
            int region = System.Array.IndexOf(distribution, distribution.Max());
            System.Array.Clear(distribution, 0, distribution.Length);
            distribution[region] = 1;
            humans.individuals = 1;
            humans.society = null;
            humans.society_names = null;
            humans.regional_societies = null;
            humans.regional_society_populations = null;
            humans.society_capabilities = null;
            var session = PlanetsSession.Create(config, starter.Seed);
            Assert.Equal(1, session.Snapshot().IntelligentPopulation);
            session.TriggerAsteroidImpact(region);
            var reading = Assert.Single(session.World.BiosphereHistory);
            Assert.Equal(0, session.Snapshot().IntelligentPopulation);
            Assert.Equal(0, reading.IntelligentPopulation);
            Assert.Equal("Mammals", reading.FirstIntelligentGroup);
            Assert.Equal(session.AgeYears, reading.FirstIntelligentYear);
            using var save = new MemoryStream();
            session.Save(save);
            save.Position = 0;
            Assert.Equal(reading, Assert.Single(PlanetsSession.Load(save).World.BiosphereHistory));
        }

        [Fact]
        public void GeneratedEarthCountsResidentsWorldwideAndOutsideSettlements()
        {
            using var reference = ReadCensus();
            var vector = reference.RootElement;
            var session = SolarFixture.Create(vector.GetProperty("seed").GetInt32(), starter: vector.GetProperty("starter").GetString()!);
            var formation = session.Snapshot();
            Assert.Equal(0, formation.IntelligentPopulation);
            Assert.Equal(0, formation.AnimalPopulation);
            Assert.Empty(formation.Populations);
            Assert.Null(formation.Groups.Single(g => g.Group == "Bacteria").Individuals);
            Assert.Equal(0, formation.Groups.Single(g => g.Group == "Mammals").Individuals);

            session.AdvanceTo(vector.GetProperty("year").GetInt64());
            var world = session.Snapshot();
            Assert.Equal(vector.GetProperty("intelligent").GetInt64(), world.IntelligentPopulation);
            foreach (var group in vector.GetProperty("by_group_intelligent").EnumerateObject())
                Assert.Equal(group.Value.GetInt64(), world.Groups.Single(g => g.Group == group.Name).IntelligentPopulation);
            Assert.Equal(vector.GetProperty("animals").GetInt64(), world.AnimalPopulation);
            Assert.Equal(world.AnimalPopulation, world.Groups.Sum(g => g.Individuals ?? 0));
            Assert.Equal(world.IntelligentPopulation, world.Groups.Sum(g => g.IntelligentPopulation));
            Assert.Equal(world.IntelligentPopulation, Enumerable.Range(0, world.RegionCount)
                .Sum(region => session.InspectRegion(region).IntelligentPopulation));

            long inSettlements = 0;
            foreach (var site in world.Settlements)
            {
                var place = session.InspectRegion(site.Region);
                var residents = place.Populations.Single(p => p.SpeciesId == site.SpeciesId);
                Assert.Equal(residents.Individuals, site.Inhabitants);
                if (residents.Intelligent) inSettlements += site.Inhabitants;
            }
            Assert.InRange(inSettlements, 1, world.IntelligentPopulation - 1);
            Assert.Equal(world.Populations.Count, world.Populations.Select(p => p.SpeciesId).Distinct().Count());
        }

        [Fact]
        public void ImpactKillsResidentsAndReplaysTheirRegionalCounts()
        {
            using var reference = ReadCensus();
            var vector = reference.RootElement;
            var session = SolarFixture.Create(vector.GetProperty("seed").GetInt32(), starter: vector.GetProperty("starter").GetString()!);
            session.AdvanceTo(vector.GetProperty("year").GetInt64());
            int target = vector.GetProperty("impact_region").GetInt32();
            long before = session.InspectRegion(target).IntelligentPopulation;
            Assert.Equal(vector.GetProperty("regional_intelligent_before_impact").GetInt64(), before);
            session.TriggerAsteroidImpact(target);
            long survivors = session.InspectRegion(target).IntelligentPopulation;
            Assert.Equal(vector.GetProperty("regional_intelligent_after_impact").GetInt64(), survivors);
            Assert.InRange(survivors, 1, before - 1);
            session.AdvanceTo(session.AgeYears + 20);
            Assert.Equal(vector.GetProperty("after_twenty_years_animals").GetInt64(), session.Snapshot().AnimalPopulation);
            Assert.Equal(vector.GetProperty("after_twenty_years_intelligent").GetInt64(), session.Snapshot().IntelligentPopulation);
            using var file = new MemoryStream();
            session.Save(file);
            file.Position = 0;
            var reopened = PlanetsSession.Load(file);
            Assert.Equal(session.Snapshot().AnimalPopulation, reopened.Snapshot().AnimalPopulation);
            Assert.Equal(session.Snapshot().IntelligentPopulation, reopened.Snapshot().IntelligentPopulation);
            Assert.Equal(session.InspectRegion(target).AnimalPopulation, reopened.InspectRegion(target).AnimalPopulation);
        }
    }
}
