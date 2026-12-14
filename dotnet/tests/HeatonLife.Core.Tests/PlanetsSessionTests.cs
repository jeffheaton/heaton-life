using System;
using System.IO;
using System.Linq;
using System.Text;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsSessionTests
    {
        [Theory]
        [InlineData("earth-modern")]
        [InlineData("solar-earth")]
        public void AllRegionalObservationsMatchIndependentInspections(string starter)
        {
            var session = PlanetStarters.Open(starter, atFormation: true);
            var regions = session.InspectRegions();
            var sites = session.Snapshot().Settlements;
            Assert.Equal(sites.Count, regions.Sum(region => region.Settlements.Count));
            var cells = new[] { 0, regions.Length / 2, regions.Length - 1 };
            var sample = cells.Concat(sites.Take(8).Select(site => site.Region)).Distinct();
            foreach (int region in sample)
            {
                var direct = session.InspectRegion(region);
                var bulk = regions[region];
                Assert.Equal(System.Text.Json.JsonSerializer.Serialize(direct),
                    System.Text.Json.JsonSerializer.Serialize(bulk));
            }
        }

        [Fact]
        public void LandSnowUsesReservedWaterAndSeaIceUsesLocalDepth()
        {
            var path = Path.Combine(TestPaths.VectorRoot(), "planets", "frozen-surface", "params.json");
            using var document = System.Text.Json.JsonDocument.Parse(File.ReadAllText(path));
            var spec = document.RootElement;
            var cfg = SolarFixture.Config(spec.GetProperty("starter").GetString()!);
            cfg.terrain_profile = spec.GetProperty("terrain_profile").GetString();
            cfg.terrain_seed = spec.GetProperty("terrain_seed").GetInt32();
            int seed = spec.GetProperty("seed").GetInt32();
            long age = spec.GetProperty("age_years").GetInt64();
            var world = PlanetsSession.Create(cfg, seed, PlanetsSession.OriginalModel);
            var hot = world.ObserveSurface();
            world.AdvanceTo(age);
            var cold = world.ObserveSurface();
            Assert.Equal(spec.GetProperty("land_water_film_km").GetDouble(), cold.land_water_film_km);
            foreach (var item in spec.GetProperty("polar_land_regions").EnumerateArray())
            {
                int i = item.GetInt32();
                Assert.Equal(0, hot.ice_fraction[i]);
                Assert.Equal(1, cold.ice_fraction[i]);
                Assert.Equal(spec.GetProperty("polar_temperature_k").GetDouble(), cold.temperature_k[i], 9);
                Assert.Equal(0, cold.water_depth_km[i]);
                Assert.Equal(cold.land_water_film_km, cold.FreezableWaterDepthKm(i));
            }
            int ocean = spec.GetProperty("ocean_region").GetInt32();
            Assert.Equal(spec.GetProperty("ocean_depth_km").GetDouble(), cold.FreezableWaterDepthKm(ocean), 9);
            Assert.Equal(cold.water_depth_km[ocean], cold.FreezableWaterDepthKm(ocean));
            cold.water_depth_km[ocean] = 0.00001;
            Assert.Equal(cold.water_depth_km[ocean], cold.FreezableWaterDepthKm(ocean));

            cfg.water_inventory = 0;
            var dry = PlanetsSession.Create(cfg, seed);
            dry.AdvanceTo(age);
            var desert = dry.ObserveSurface();
            Assert.Equal(0, desert.land_water_film_km);
            Assert.Equal(0, desert.FreezableWaterDepthKm(0));
        }

        [Fact]
        public void SolarEarthOpensItsFirstNetworkAndReplaysTheSameCoast()
        {
            var session = PlanetsSession.Create("solar-earth", 20005);
            const long firstLink = 1_389_009_566;
            session.AdvanceTo(firstLink - 1);
            Assert.Equal(firstLink, session.World.NextCivilizationYear);
            Assert.True(session.Snapshot().PeakLevel < 9);
            using var input = new MemoryStream(Save(session));
            var reopened = PlanetsSession.Load(input);
            session.AdvanceTo(firstLink + 1);
            var rewound = session.ReplayTo(firstLink - 1);
            foreach (var earth in new[] { rewound, reopened })
            {
                earth.AdvanceTo(firstLink);
                Assert.Equal(391, earth.ObserveSurface().water_depth_km.Count(d => d == 0));
                Assert.Equal(9, earth.Snapshot().CurrentLevel);
                var web = earth.World.FoodWeb!;
                Assert.Equal((612, 613), Assert.Single(web.WorkingDigitalPairs()));
                for (long year = firstLink; year <= firstLink + 21; year++)
                {
                    if (year > firstLink)
                    {
                        Assert.Equal(year, earth.World.NextCivilizationYear);
                        earth.AdvanceTo(year);
                    }
                    Assert.Contains((612, 613), web.WorkingDigitalPairs());
                    foreach (int region in new[] { 612, 613 })
                    {
                        Assert.Contains(earth.InspectRegion(region).Settlements,
                            site => site.Group == "Mammals" && site.CurrentLevel == 9);
                        var endpoint = web.Societies!.Settlements.Single(site =>
                            site.Region == region && site.SpeciesId == 1_000_020);
                        Assert.Equal(year, endpoint.Industry.LastMessageYear);
                    }
                    if (year >= firstLink + 3)
                        Assert.Contains((611, 659), web.WorkingDigitalPairs());
                }
                // A working pair must exchange fresh messages after the initial annual checks.
                earth.AdvanceTo(firstLink + 100);
                Assert.Equal(2, earth.Snapshot().WorkingDigitalLinks);
                foreach (int region in new[] { 612, 613 })
                {
                    var terminal = web.Societies!.Settlements.Single(site =>
                        site.Region == region && site.SpeciesId == 1_000_020);
                    Assert.Equal(earth.AgeYears, terminal.Industry.LastMessageYear);
                }
                earth.AdvanceTo(firstLink + 164);
                Assert.Equal(2, earth.Snapshot().WorkingDigitalLinks);
                earth.AdvanceTo(firstLink + 165);
                Assert.Equal((611, 659), Assert.Single(web.WorkingDigitalPairs()));
                foreach (int region in new[] { 612, 613 })
                    Assert.Contains(earth.InspectRegion(region).Settlements,
                        site => site.CurrentLevel < 9 && site.KnowledgeLevel == 9);
                earth.AdvanceTo(firstLink + 227);
                Assert.Single(web.WorkingDigitalPairs());
                earth.AdvanceTo(firstLink + 228);
                Assert.Equal(8, earth.Snapshot().CurrentLevel);
                Assert.Equal(0, earth.Snapshot().WorkingDigitalLinks);
                Assert.Equal(9, earth.Snapshot().KnowledgeLevel);
                Assert.Equal(9, earth.Snapshot().PeakLevel);
            }
        }

        [Fact]
        public void OriginalConditionsReachAnOperatingDigitalNetwork()
        {
            var session = SolarFixture.Create(20005, PlanetsSession.OriginalModel);
            var opening = session.Snapshot();
            session.AdvanceTo(1_741_002_744);
            var world = session.Snapshot();

            // Compare the actual inhabitants and network endpoints at this point in the replay.
            Assert.Equal(0, opening.AgeYears);
            Assert.Equal(0, opening.Biomass);
            Assert.Empty(opening.Settlements);
            Assert.Equal(42_000_000, session.World.MicrobialYear);
            Assert.Equal(1_002_000_000, session.World.ComplexMulticellularityYear);
            Assert.Equal(9, world.CurrentLevel);
            Assert.Equal(9, world.PeakLevel);
            Assert.Equal(1, world.WorkingDigitalLinks);
            Assert.Equal(32, world.Settlements.Count);
            Assert.Equal((769, 770), Assert.Single(session.World.FoodWeb!.WorkingDigitalPairs()));
            Assert.Equal(12, world.Groups.Select(g => g.Group).Distinct().Count());
            var city = world.Settlements.First(s => s.CurrentLevel == 9);
            var region = session.InspectRegion(city.Region);
            Assert.Contains(region.Settlements, s => s.SpeciesId == city.SpeciesId && s.CurrentLevel == 9);
            Assert.Contains(region.Groups, g => g.Group == city.Group && g.LivingSpecies > 0 && g.Biomass > 0);
            Assert.Equal(session.World.FoodWeb!.HabitatAt(city.Region), region.Habitat);
            Assert.Equal(session.World.FoodWeb.DepthAt(city.Region), region.DepthKm);
            Assert.Throws<ArgumentOutOfRangeException>(() => session.InspectRegion(world.RegionCount));

            // Observe the last paid exchange before service fails.
            Assert.Equal(1_741_092_123, session.World.NextCivilizationYear);
            session.AdvanceTo(1_741_003_238);
            Assert.Equal((769, 770), Assert.Single(session.World.FoodWeb.WorkingDigitalPairs()));
            session.AdvanceTo(1_741_003_239);
            var offline = session.Snapshot();
            Assert.Equal(0, offline.WorkingDigitalLinks);
            Assert.Equal(7, offline.CurrentLevel);
            Assert.Equal(9, offline.KnowledgeLevel);
            Assert.Equal(9, offline.PeakLevel);

            // Knowledge erodes, then a successor reconnects before the next ecology update.
            session.AdvanceTo(1_741_003_314);
            Assert.Equal(8, session.Snapshot().KnowledgeLevel);
            session.AdvanceTo(1_741_003_389);
            Assert.Equal(7, session.Snapshot().KnowledgeLevel);
            Assert.Equal(9, session.Snapshot().PeakLevel);
            session.AdvanceTo(1_741_092_973);
            Assert.Equal(9, session.Snapshot().CurrentLevel);
            Assert.Equal((769, 770), Assert.Single(session.World.FoodWeb.WorkingDigitalPairs()));
            session.AdvanceTo(1_762_009_769);
            Assert.Equal(0, session.Snapshot().WorkingDigitalLinks);
            Assert.Equal(9, session.Snapshot().PeakLevel);
        }

        private static byte[] Save(PlanetsSession session)
        {
            using var stream = new MemoryStream();
            session.Save(stream);
            Assert.True(stream.CanWrite);
            return stream.ToArray();
        }

        [Fact]
        public void OriginSurvivesExportAndRestartEvenForIdenticalConditions()
        {
            var earth = PlanetStarters.Open("solar-earth", atFormation: true, evolutionSeed: 42);
            var copy = PlanetsSession.Create(earth.InitialConditions, earth.Seed);
            Assert.Equal("solar-earth", earth.StarterId);
            Assert.Equal("", copy.StarterId);
            foreach (var original in new[] { earth, copy })
            {
                using var input = new MemoryStream(Save(original));
                using var normalized = new MemoryStream();
                PlanetsSession.WriteCurrentReplay(input, normalized, _ => "must not replace a recorded origin");
                normalized.Position = 0;
                Assert.Equal(original.StarterId, PlanetsSession.Load(normalized).RestartFromFormation().StarterId);
            }

            string json = Encoding.UTF8.GetString(Save(earth));
            string old = json.Replace(",\"starter_id\":\"solar-earth\"", "");
            Assert.NotEqual(json, old);
            using var untagged = new MemoryStream(Encoding.UTF8.GetBytes(old));
            Assert.Null(PlanetsSession.Load(untagged).RestartFromFormation().StarterId);
            untagged.Position = 0;
            var restored = PlanetsSession.Load(untagged, null, null, _ => "solar-earth");
            Assert.Equal(Save(earth), Save(restored));
        }

        [Fact]
        public void CustomConditionsAndOrderedImpactsReplayAcrossAnUpdateBoundary()
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            config.water_inventory = 10;
            config.bands = 8;
            config.sectors = 16;
            var direct = PlanetsSession.Create(config, 2);
            config.water_inventory = 0;
            config.sectors = 3;
            direct.AdvanceTo(3_199_999_997);
            direct.TriggerAsteroidImpact();
            direct.TriggerAsteroidImpact(23);
            direct.AdvanceTo(3_200_000_001);
            direct.TriggerAsteroidImpact(18);
            direct.AdvanceTo(3_200_000_004);

            byte[] save = Save(direct);
            using var input = new MemoryStream(save);
            var restored = PlanetsSession.Load(input);
            Assert.True(input.CanRead);
            Assert.Equal(save, Save(restored));
            foreach (long year in new long[] { 3_200_000_004, 3_200_000_009, 3_201_000_000 })
            {
                direct.AdvanceTo(year);
                restored.AdvanceTo(year);
                var a = direct.Snapshot();
                var b = restored.Snapshot();
                Assert.Equal(a.AgeYears, b.AgeYears);
                Assert.Equal(a.Biomass, b.Biomass);
                Assert.Equal(a.Groups.Select(g => (g.Biomass, g.LivingSpecies)), b.Groups.Select(g => (g.Biomass, g.LivingSpecies)));
                Assert.Equal(128, b.RegionCount);
                Assert.Equal(3, b.ImpactCount);
                Assert.Equal(direct.World.ImpactCoolingKelvin, restored.World.ImpactCoolingKelvin);
                Assert.Equal(direct.World.ImpactHistory.Select(e => (e.Year, e.Region, e.BiomassAfter)),
                             restored.World.ImpactHistory.Select(e => (e.Year, e.Region, e.BiomassAfter)));
                Assert.Equal(a.Settlements.Select(s => (s.Region, s.SpeciesId, s.CurrentLevel)),
                             b.Settlements.Select(s => (s.Region, s.SpeciesId, s.CurrentLevel)));
            }
        }

        [Fact]
        public void LegacyReplayReopensAndExportsUnderTheCurrentNames()
        {
            var session = PlanetsSession.Create("solar-earth", 20005, PlanetsSession.OriginalModel);
            session.AdvanceTo(42_999_999);
            session.TriggerAsteroidImpact(22);
            session.AdvanceTo(43_000_001);
            byte[] current = Save(session);
            string legacy = Encoding.UTF8.GetString(current)
                .Replace("heaton-planets-replay/1", "heaton-formation-replay/1")
                .Replace(PlanetsSession.OriginalModel, "formation-coastal/1");
            Assert.NotEqual(Encoding.UTF8.GetString(current), legacy);
            using var old = new MemoryStream(Encoding.UTF8.GetBytes(legacy));
            var reopened = PlanetsSession.Load(old);
            Assert.Equal(current, Save(reopened));
            Assert.Equal(PlanetsSession.OriginalModel, reopened.RestartFromFormation().ReplayModel);
            old.Position = 0;
            using var exported = new MemoryStream();
            PlanetsSession.WriteCurrentReplay(old, exported);
            exported.Position = 0;
            var restoredExport = PlanetsSession.Load(exported);
            Assert.Equal("planets-coastal/1", restoredExport.UpgradedFromModel);
            Assert.Equal(current, Save(restoredExport));
            Assert.True(old.CanRead);
            Assert.True(exported.CanWrite);
            session.AdvanceTo(44_000_000);
            reopened.AdvanceTo(44_000_000);
            Assert.Equal(session.Snapshot().Biomass, reopened.Snapshot().Biomass);
            Assert.Equal(session.World.ImpactSunlightFraction, reopened.World.ImpactSunlightFraction);
            Assert.Equal(session.World.ImpactHistory[0].Region, reopened.World.ImpactHistory[0].Region);
        }

        [Theory]
        [InlineData("planets-coastal/41", PlanetsSession.Model)]
        [InlineData("planets-coastal/41-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/40", PlanetsSession.Model)]
        [InlineData("planets-coastal/40-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/39", PlanetsSession.Model)]
        [InlineData("planets-coastal/39-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/38", PlanetsSession.Model)]
        [InlineData("planets-coastal/38-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/37", PlanetsSession.Model)]
        [InlineData("planets-coastal/37-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/36", PlanetsSession.Model)]
        [InlineData("planets-coastal/36-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/35", PlanetsSession.Model)]
        [InlineData("planets-coastal/34", PlanetsSession.Model)]
        [InlineData("planets-coastal/35-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/34-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/33", PlanetsSession.Model)]
        [InlineData("planets-coastal/33-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/32", PlanetsSession.Model)]
        [InlineData("planets-coastal/32-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/31", PlanetsSession.Model)]
        [InlineData("planets-coastal/31-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/30", PlanetsSession.Model)]
        [InlineData("planets-coastal/30-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/29", PlanetsSession.Model)]
        [InlineData("planets-coastal/29-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/28", PlanetsSession.Model)]
        [InlineData("planets-coastal/28-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/27", PlanetsSession.Model)]
        [InlineData("planets-coastal/27-original-weathering", PlanetsSession.OriginalModel)]
        public void OlderRecipesUpgradeOnceWhilePreservingWeathering(string old, string model)
        {
            var current = PlanetsSession.Create("solar-earth", 20005, model);
            current.AdvanceTo(1_000_000);
            var recipe = Encoding.UTF8.GetString(Save(current)).Replace(current.ReplayModel, old);
            using var input = new MemoryStream(Encoding.UTF8.GetBytes(recipe));
            var migrated = PlanetsSession.Load(input);
            Assert.Equal(old, migrated.UpgradedFromModel);
            Assert.Equal(current.ReplayModel, migrated.ReplayModel);
            Assert.Equal(Save(current), Save(migrated));
            using var rewritten = new MemoryStream(Save(migrated));
            Assert.Null(PlanetsSession.Load(rewritten).UpgradedFromModel);
        }

        [Fact]
        public void GasUpgradeKeepsOldTerrainWithoutRewritingTheInput()
        {
            var earth = PlanetsSession.Create("solar-earth", 20005);
            Assert.Equal(PlanetsDrift.TerrainProfile, earth.InitialConditions.terrain_profile);
            var old = Encoding.UTF8.GetString(Save(earth)).Replace(PlanetsSession.Model, "planets-coastal/2")
                .Replace(PlanetsDrift.TerrainProfile, "continental-v1");
            using var input = new MemoryStream(Encoding.UTF8.GetBytes(old), writable: false);
            var restored = PlanetsSession.Load(input);
            Assert.Equal("planets-coastal/2", restored.UpgradedFromModel);
            Assert.Equal(PlanetsSession.Model, restored.ReplayModel);
            Assert.Equal("continental-v1", restored.InitialConditions.terrain_profile);
            Assert.Equal("solar-earth", restored.StarterId);
            Assert.Equal(old, Encoding.UTF8.GetString(input.ToArray()));
        }

        [Fact]
        public void UnknownReplayRulesAndInvalidActionsAreRejected()
        {
            var world = PlanetsSession.Create("solar-mars", 3);
            world.AdvanceTo(2_000_000);
            world.TriggerAsteroidImpact(0);
            string json = Encoding.UTF8.GetString(Save(world));
            void Reject(string from, string to)
            {
                string changed = json.Replace(from, to);
                Assert.NotEqual(json, changed);
                using var copy = new MemoryStream(Encoding.UTF8.GetBytes(changed));
                Assert.Throws<InvalidDataException>(() => PlanetsSession.Load(copy));
            }
            Reject(PlanetsSession.Model, "other-model");
            Reject(PlanetsSession.Model, "formation-coastal/1");
            Reject(PlanetsSession.SaveFormat, "heaton-formation-replay/1");
            Reject("\"region\":0", "\"region\":-1");
            Reject("\"year\":2000000", "\"year\":2000001");
        }
    }
}
