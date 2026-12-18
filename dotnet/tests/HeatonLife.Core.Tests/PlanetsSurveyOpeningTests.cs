using System;
using System.IO;
using System.Text.Json;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsSurveyOpeningTests
    {
        [Theory]
        [InlineData("earth-snowball", 4, -13.0)]
        [InlineData("earth-pangaea", 12, 28.5)]
        [InlineData("earth-jurassic", 16, 24.5)]
        [InlineData("earth-miocene", 16, 24.1)]
        [InlineData("earth-modern", 21, 14.8)]
        public void SurveyStartsFromObservedTerrainSpeciesAndTemperature(string id, int species, double expectedCelsius)
        {
            var starter = PlanetStarters.All.Single(s => s.Id == id);
            var planet = PlanetStarters.Open(id);
            Assert.Equal(starter.OpeningYear, planet.AgeYears);
            var observation = planet.ObserveSurface();
            Assert.Equal(starter.Config.opening!.elevation_km, observation.elevation_km);
            Assert.InRange(observation.temperature_k.Average() - 273.15, expectedCelsius - .02, expectedCelsius + .02);
            var snapshot = planet.Snapshot();
            Assert.Equal(species, snapshot.Groups.Sum(g => g.LivingSpecies));
            if (id != "earth-modern") Assert.Empty(snapshot.Settlements);
            Assert.Throws<ArgumentOutOfRangeException>(() => planet.AdvanceTo(planet.OpeningYear - 1));
        }

        [Theory]
        [InlineData("24x48")]
        [InlineData("32x64")]
        public void CopperSurveyCarriesItsExcavatedSitesThroughAnOrdinaryReplay(string size)
        {
            var world = PlanetStarters.OpenRelic(size);
            var survey = world.InitialConditions.opening!;
            Assert.Contains(survey.standing_ruins!, v => v > 0);
            Assert.Contains(survey.buried_works!, v => v > 0);
            Assert.True(world.Snapshot().Biomass > 0);
            Assert.Empty(world.Snapshot().Settlements);
            world.AdvanceTo(world.OpeningYear + 1_100_003);
            using var output = new MemoryStream();
            world.Save(output);
            output.Position = 0;
            var restored = PlanetsSession.Load(output);
            Assert.Equal(survey.buried_works, restored.InitialConditions.opening!.buried_works);
            Assert.Equal(survey.standing_ruins, restored.InitialConditions.opening.standing_ruins);
            Assert.Equal(world.AgeYears, restored.AgeYears);
            Assert.Equal(world.Snapshot().AnimalPopulation, restored.Snapshot().AnimalPopulation);
        }

        [Fact]
        public void AnEmptyDatedSurveyHasNoInventedSpeciesPeopleOrCities()
        {
            var config = new PlanetConfig(2, bands: 4, sectors: 8);
            config.opening = new RegionalOpening { age_years = 213_000_007, elevation_km = new double[32] };
            var session = PlanetsSession.Create(config, 2);
            Assert.Equal(config.opening.age_years, session.AgeYears);
            var observed = session.Snapshot();
            Assert.Equal(0, observed.Biomass);
            Assert.Equal(0L, observed.IntelligentPopulation);
            Assert.All(observed.Groups, g => Assert.Equal(0, g.LivingSpecies));
            Assert.Empty(observed.Settlements);
            Assert.Equal(-1, session.World.MicrobialYear);
        }

        [Fact]
        public void RegionalTemperatureSurveyPreservesGlobalMeanAndReplaysClimateForcing()
        {
            var config = new PlanetConfig(42, bands: 4, sectors: 8);
            var survey = new RegionalOpening { age_years = 200_000_000, elevation_km = new double[32] };
            config.opening = survey;
            var baseline = PlanetsSession.Create(config, 42).ObserveSurface();
            var values = Enumerable.Range(0, 32).Select(i => i % 2 == 0 ? 245.0 : 295.0).ToArray();
            survey.regional_temperature_k = values;
            var world = PlanetsSession.Create(config, 42);
            var surface = world.ObserveSurface();
            double mean = baseline.temperature_k.Average();
            for (int i = 0; i < values.Length; i++)
                Assert.Equal(mean + (values[i] - 270), surface.temperature_k[i], 9);
            Assert.Equal(baseline.water_depth_km, surface.water_depth_km);
            Assert.Equal(baseline.wet, surface.wet);
            Assert.True(surface.ice_fraction[0] > surface.ice_fraction[1]);
            Assert.True(RegionalOpening.Same(survey, world.InitialConditions.opening));

            values[0] = 300;
            Assert.False(RegionalOpening.Same(survey, world.InitialConditions.opening));
            world.AdjustSunlight(20);
            double[] warmer = world.ObserveSurface().temperature_k;
            Assert.True(warmer[0] > surface.temperature_k[0]);
            Assert.Equal(50, warmer[1] - warmer[0], 10);
            world.AdvanceTo(world.OpeningYear + 1_000_000);
            using var output = new MemoryStream();
            world.Save(output);
            output.Position = 0;
            var replay = PlanetsSession.Load(output);
            Assert.True(RegionalOpening.Same(world.InitialConditions.opening, replay.InitialConditions.opening));
            Assert.Equal(world.ObserveSurface().temperature_k, replay.ObserveSurface().temperature_k);
            Assert.Equal(surface.ice_fraction, replay.RestartFromFormation().ObserveSurface().ice_fraction);
        }

        [Fact]
        public void RegionalTemperatureSurveyRequiresAValidReadingForEveryCell()
        {
            var config = new PlanetConfig(42, bands: 4, sectors: 8);
            config.opening = new RegionalOpening { elevation_km = new double[32], regional_temperature_k = new double[31] };
            Assert.Throws<ArgumentException>(() => Physics.Validate(config));
            var values = config.opening.regional_temperature_k = new double[32];
            foreach (double invalid in new[] { -1, double.NaN, double.PositiveInfinity, 10001 })
            {
                values[0] = invalid;
                Assert.Throws<ArgumentException>(() => Physics.Validate(config));
            }
        }

        [Theory]
        [InlineData(null)]
        [InlineData(424.68)]
        [InlineData(620.0)]
        public void SurveyedCarbonPreservesOpeningTemperatureAndReplays(double? ppm)
        {
            var config = new PlanetConfig(19, bands: 4, sectors: 8)
            {
                opening = new RegionalOpening { age_years = 100_000_000, elevation_km = Enumerable.Repeat(-1.0, 32).ToArray() }
            };
            var reference = PlanetsSession.Create(config, 19);
            config.opening.atmospheric_co2_ppm = ppm;
            var world = PlanetsSession.Create(config, 19);
            Assert.Equal(ppm ?? 280, world.AtmosphericCarbonPpm);
            var expected = reference.ObserveSurface().temperature_k;
            var actual = world.ObserveSurface().temperature_k;
            for (int i = 0; i < actual.Length; i++) Assert.Equal(expected[i], actual[i], 10);
            world.AdvanceTo(world.OpeningYear + 1_000_000);
            using var save = new MemoryStream();
            world.Save(save);
            using var json = JsonDocument.Parse(save.ToArray());
            Assert.Equal(ppm.HasValue, json.RootElement.GetProperty("config").GetProperty("opening").TryGetProperty("atmospheric_co2_ppm", out _));
            save.Position = 0;
            var loaded = PlanetsSession.Load(save);
            Assert.Equal(world.AtmosphericCarbonPpm, loaded.AtmosphericCarbonPpm);
            Assert.Equal(world.ObserveSurface().temperature_k, loaded.ObserveSurface().temperature_k);
            Assert.Equal(ppm ?? 280, loaded.RestartFromFormation().AtmosphericCarbonPpm);
        }

        [Fact]
        public void ModernSurveyKeepsWildlifeOffFrozenLandAndPreservesLocalCensus()
        {
            var world = PlanetStarters.Open("earth-modern");
            var surface = world.ObserveSurface();
            var regions = world.InspectRegions();
            Assert.Equal(0, regions[32].DepthKm);
            Assert.Equal(1, surface.ice_fraction[32]);
            Assert.Equal(0L, regions[32].AnimalPopulation);
            foreach (var region in regions)
            {
                if (region.DepthKm != 0 || surface.ice_fraction[region.Region] != 1) continue;
                Assert.Equal(region.IntelligentPopulation, region.AnimalPopulation);
                Assert.Equal(0, region.Groups.Single(g => g.Group == "Plants").LivingSpecies);
            }

            // Warm land with no human settlement should retain its native plants and animals.
            var warm = regions[2092];
            Assert.Equal(0, warm.DepthKm);
            Assert.Equal(0L, warm.IntelligentPopulation);
            Assert.True(warm.AnimalPopulation > 0);
            Assert.True(warm.Groups.Single(g => g.Group == "Plants").LivingSpecies > 0);
            // The surveyed climate can also support plants where the initial estimate froze the soil.
            Assert.True(regions[6046].AnimalPopulation > regions[6046].IntelligentPopulation);
            Assert.True(regions[6046].Groups.Single(g => g.Group == "Plants").LivingSpecies > 0);
            var humans = world.InitialConditions.opening!.species!.Single(t => t.name == "Humans");
            Assert.Equal(humans.regional_individuals!, regions.Select(r => (double)r.IntelligentPopulation).ToArray());
            Assert.Equal(8_300_678_396L, world.Snapshot().IntelligentPopulation);
        }

        [Fact]
        public void OpeningWildlifeUsesLocalTemperatureWithinOneLatitudeBand()
        {
            // Identical terrain, light and available stock. Only the middle site is temperate.
            var elevation = Enumerable.Repeat(-2.0, 32).ToArray();
            var stock = new double[32];
            var temperatures = Enumerable.Repeat(290.0, 32).ToArray();
            elevation[8] = elevation[9] = elevation[10] = 1;
            stock[8] = stock[9] = stock[10] = .5;
            temperatures[8] = 225;
            temperatures[10] = 380;
            var config = new PlanetConfig(42, bands: 4, sectors: 8)
            {
                opening = new RegionalOpening
                {
                    age_years = 100_000_000,
                    elevation_km = elevation,
                    regional_temperature_k = temperatures,
                    producer_biomass = stock,
                    consumer_biomass = (double[])stock.Clone(),
                    species = new[]
                    {
                        new SpeciesTemplate { name = "Shrub", group = "Plants", stock = "producer", habit = "land" },
                        new SpeciesTemplate { name = "Grazer", group = "Mammals", stock = "consumer", habit = "land" }
                    }
                }
            };
            var world = PlanetsSession.Create(config, 42);
            foreach (int i in new[] { 8, 9, 10 })
            {
                var region = world.InspectRegion(i);
                Assert.Equal(0, region.DepthKm);
                Assert.Equal(i == 9, region.AnimalPopulation > 0);
                Assert.Equal(i == 9 ? 1 : 0, region.Groups.Single(g => g.Group == "Plants").LivingSpecies);
            }
        }

        [Fact]
        public void ModernOpeningHasPolarIceAndOpenNorthAtlanticWater()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "modern-regional-climate", "params.json");
            using var vector = JsonDocument.Parse(File.ReadAllText(path));
            var root = vector.RootElement;
            var world = PlanetsSession.Create(root.GetProperty("starter").GetString()!, root.GetProperty("seed").GetInt32());
            Assert.Equal(root.GetProperty("atmospheric_co2_ppm").GetDouble(), world.AtmosphericCarbonPpm);
            var surface = world.ObserveSurface();
            double tolerance = root.GetProperty("abs_tol").GetDouble();
            Assert.InRange(Math.Abs(surface.temperature_k.Average() - root.GetProperty("mean_temperature_k").GetDouble()), 0, tolerance);
            foreach (var sample in root.GetProperty("samples").EnumerateArray())
            {
                int region = sample.GetProperty("region").GetInt32();
                Assert.InRange(Math.Abs(surface.temperature_k[region] - sample.GetProperty("temperature_k").GetDouble()), 0, tolerance);
                Assert.InRange(Math.Abs(surface.ice_fraction[region] - sample.GetProperty("ice_fraction").GetDouble()), 0, tolerance);
            }
        }

        [Fact]
        public void OpeningCarbonAndOrdinaryWeatheringAllowSnowballToThaw()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "snowball-climate", "params.json");
            using var vector = JsonDocument.Parse(File.ReadAllText(path));
            var root = vector.RootElement;
            var world = PlanetStarters.Open(root.GetProperty("starter").GetString()!);
            Assert.Equal(root.GetProperty("seed").GetInt32(), world.Seed);
            Assert.Equal(root.GetProperty("opening_year").GetInt64(), world.OpeningYear);
            double tolerance = root.GetProperty("abs_tol").GetDouble();
            var samples = root.GetProperty("samples");
            Assert.Equal(51, samples.GetArrayLength());
            int update = 0;
            foreach (var expected in samples.EnumerateArray())
            {
                long elapsed = update++ * 1_000_000L;
                Assert.Equal(elapsed, expected.GetProperty("elapsed_years").GetInt64());
                world.AdvanceTo(world.OpeningYear + elapsed);
                Assert.Equal(world.OpeningYear + elapsed, world.AgeYears);
                var surface = world.ObserveSurface();
                var oceanIce = surface.ice_fraction.Where((_, i) => surface.water_depth_km[i] > 0).ToArray();
                Assert.Equal(expected.GetProperty("ocean_regions").GetInt32(), oceanIce.Length);
                Assert.Equal(expected.GetProperty("ice_free_ocean_regions").GetInt32(), oceanIce.Count(v => v == 0));
                // Retained CO₂ measures both the volcanic supply and what weathering removed.
                Assert.InRange(Math.Abs(world.AtmosphericCarbonPpm - expected.GetProperty("co2_ppm").GetDouble()), 0, tolerance);
                Assert.InRange(Math.Abs(surface.temperature_k.Average() - expected.GetProperty("mean_temperature_k").GetDouble()), 0, tolerance);
                Assert.InRange(Math.Abs(oceanIce.Average() - expected.GetProperty("mean_ocean_ice_fraction").GetDouble()), 0, tolerance);
            }
        }

        [Fact]
        public void ModernShipsMessagesUsingTheOrdinaryPowerAndPopulationLedgers()
        {
            var session = PlanetStarters.Open("earth-modern");
            var opening = session.Snapshot();
            Assert.Equal(8_300_678_396L, opening.IntelligentPopulation);
            Assert.Equal(opening.IntelligentPopulation, opening.Populations.Single(p => p.Name == "Humans").Individuals);
            Assert.Equal(9, opening.CurrentLevel);
            Assert.True(opening.WorkingDigitalLinks > 0);
            var terminal = session.World.FoodWeb!.Societies!.Settlements.First(s => s.Industry.PortOperating);
            Assert.True(terminal.Industry.ComputerOperations > 0 && terminal.Industry.PowerConsumed > 0);
            Assert.True(terminal.Industry.PacketsSent > 0 && terminal.Industry.PacketsReceived > 0);
            Assert.True(terminal.Industry.RegionalPort!.Shipped > 0 && terminal.Industry.RegionalPort.Received > 0);
            var peer = session.World.FoodWeb.Societies.SiteInRegion(terminal, terminal.Industry.LastPacketPeer);
            Assert.NotNull(peer);
            Assert.Equal(terminal.Region, peer!.Industry.LastPacketPeer);
            foreach (var end in new[] { terminal, peer })
            {
                Assert.True(end.Reserve > 0 && end.ManagedHarvest > 0);
                var observation = session.InspectRegion(end.Region).Settlements.Single();
                Assert.True(observation.Inhabitants > 0);
                Assert.Equal(end.Industry.PowerConsumed, observation.PowerConsumed);
                Assert.True(observation.PowerConsumed > 0 && observation.StandingWorks > 0);
            }
            var headcounts = session.InitialConditions.opening!.species!.Single(t => t.name == "Humans").regional_individuals!;
            int city = Array.IndexOf(headcounts, headcounts.Max());
            Assert.Equal((long)headcounts[city], session.InspectRegion(city).IntelligentPopulation);
            var ocean = session.ObserveSurface().water_depth_km;
            int deep = Array.IndexOf(ocean, ocean.Max());
            var offshore = session.InspectRegion(deep);
            Assert.Equal(0, offshore.IntelligentPopulation);
            Assert.DoesNotContain(offshore.Populations, p => p.Name == "Humans");

            long next = session.OpeningYear + 1_000_000;
            using var save = new MemoryStream();
            session.Save(save);
            save.Position = 0;
            var replay = PlanetsSession.Load(save);
            session.AdvanceTo(session.OpeningYear + 100);
            Assert.Equal(opening.WorkingDigitalLinks, session.Snapshot().WorkingDigitalLinks);
            Assert.Equal(session.AgeYears, terminal.Industry.LastMessageYear);
            session.AdvanceTo(next);
            replay.AdvanceTo(next);
            var updated = session.Snapshot();
            Assert.NotEqual(opening.IntelligentPopulation, updated.IntelligentPopulation);
            using var reference = JsonDocument.Parse(File.ReadAllText(
                Path.Combine(TestPaths.VectorRoot(), "planets", "demographics", "params.json")));
            var million = reference.RootElement.GetProperty("observations").EnumerateArray()
                .Single(row => row.GetProperty("elapsed_years").GetInt64() == 1_000_000);
            Assert.Equal(million.GetProperty("working_digital_links").GetInt32(), updated.WorkingDigitalLinks);
            Assert.Equal(million.GetProperty("current_level").GetInt32(), updated.CurrentLevel);
            Assert.Equal(10, updated.PeakLevel);
            Assert.Equal(updated.PeakLevel, replay.Snapshot().PeakLevel);
            Assert.Equal(updated.IntelligentPopulation, replay.Snapshot().IntelligentPopulation);
            Assert.Equal(updated.WorkingDigitalLinks, replay.Snapshot().WorkingDigitalLinks);
            Assert.Equal(opening.IntelligentPopulation, session.RestartFromFormation().Snapshot().IntelligentPopulation);
        }
    }
}
