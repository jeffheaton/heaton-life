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
            const long firstLink = 1_248_012_842;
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
                Assert.Equal(393, earth.ObserveSurface().water_depth_km.Count(d => d == 0));
                Assert.Equal(9, earth.Snapshot().CurrentLevel);
                var web = earth.World.FoodWeb!;
                Assert.Equal((518, 566), Assert.Single(web.WorkingDigitalPairs()));
                for (long year = firstLink; year <= firstLink + 21; year++)
                {
                    if (year > firstLink)
                    {
                        Assert.Equal(year <= firstLink + 13 ? year : 1_248_014_638, earth.World.NextCivilizationYear);
                        earth.AdvanceTo(year);
                    }
                    Assert.Contains((518, 566), web.WorkingDigitalPairs());
                    foreach (int region in new[] { 518, 566 })
                    {
                        Assert.Contains(earth.InspectRegion(region).Settlements,
                            site => site.Group == "Invertebrates" && site.CurrentLevel == 9);
                        var endpoint = web.Societies!.Settlements.Single(site =>
                            site.Region == region && site.SpeciesId == 29);
                        Assert.Equal(year, endpoint.Industry.LastMessageYear);
                    }
                }
                // Paid service continues between workshop shifts.
                earth.AdvanceTo(firstLink + 70);
                Assert.Equal((518, 566), Assert.Single(web.WorkingDigitalPairs()));
                foreach (int region in new[] { 518, 566 })
                {
                    var terminal = web.Societies!.Settlements.Single(site =>
                        site.Region == region && site.SpeciesId == 29);
                    Assert.Equal(earth.AgeYears, terminal.Industry.LastMessageYear);
                }

                // Compare a single jump with annual observations around each transition.
                void ObserveThrough(long year)
                {
                    if (ReferenceEquals(earth, reopened))
                        while (earth.AgeYears < year) earth.AdvanceTo(earth.AgeYears + 1);
                    else
                        earth.AdvanceTo(year);
                }
                const long outage = 1_248_012_941;
                earth.AdvanceTo(outage - 25);
                ObserveThrough(outage - 1);
                Assert.Equal((518, 566), Assert.Single(web.WorkingDigitalPairs()));
                ObserveThrough(outage);
                Assert.Equal(7, earth.Snapshot().CurrentLevel);
                Assert.Equal(0, earth.Snapshot().WorkingDigitalLinks);
                Assert.Equal(9, earth.Snapshot().KnowledgeLevel);
                Assert.Equal(9, earth.Snapshot().PeakLevel);
                earth.AdvanceTo(1_248_020_302);
                Assert.Empty(web.WorkingDigitalPairs());
                Assert.Equal(8, earth.Snapshot().KnowledgeLevel);
                earth.AdvanceTo(1_248_020_303);
                Assert.Equal((518, 566), Assert.Single(web.WorkingDigitalPairs()));

                // Satellite repair plans connect three geographically isolated pairs. After service
                // ends, losing a sixth pair forces the remaining five to regroup by ground links.
                const long expansion = 1_396_000_000;
                earth.AdvanceTo(expansion);
                Assert.Equal(3, earth.Snapshot().WorkingDigitalLinks);
                Assert.Contains((694, 695), web.WorkingDigitalPairs());
                Assert.Equal(expansion + 1, earth.World.NextCivilizationYear);
                ObserveThrough(expansion + 13);
                Assert.Equal(new[] { 647, 648, 792, 840 }, earth.Snapshot().Settlements
                    .Where(site => site.PlanetaryLinkReady && site.CoordinatedLinks == 2 && site.CoordinatedReach == 4)
                    .Select(site => site.Region).OrderBy(region => region));
                Assert.Equal(9, earth.Snapshot().CurrentLevel);
                Assert.Equal(15, earth.Snapshot().WorkingDigitalLinks);
                ObserveThrough(expansion + 14);
                Assert.Equal(new[] { 548, 596, 647, 648, 792, 840 }, earth.Snapshot().Settlements
                    .Where(site => site.PlanetaryLinkReady && site.CurrentLevel == 10 &&
                        site.CoordinatedLinks == 3 && site.CoordinatedReach == 4)
                    .Select(site => site.Region).OrderBy(region => region));
                earth.AdvanceTo(1_396_108_980);
                ObserveThrough(1_396_108_995);
                Assert.Equal(10, earth.Snapshot().CurrentLevel);
                Assert.Contains((839, 887), web.WorkingDigitalPairs());
                Assert.Equal(6, earth.Snapshot().WorkingDigitalLinks);
                Assert.Equal(6, earth.Snapshot().Settlements.Max(t => t.CoordinatedLinks));
                ObserveThrough(1_396_108_996);
                Assert.DoesNotContain((839, 887), web.WorkingDigitalPairs());
                Assert.Equal(5, earth.Snapshot().WorkingDigitalLinks);
                Assert.Equal(9, earth.Snapshot().CurrentLevel);
                Assert.Equal(2, earth.Snapshot().Settlements.Max(t => t.CoordinatedLinks));
                Assert.Equal(10, earth.Snapshot().Settlements.Count(t => t.PlanetaryLinkReady));

                // Another ground pair goes dark later, after the network has already split.
                earth.AdvanceTo(1_396_125_260);
                ObserveThrough(1_396_125_275);
                Assert.Equal(9, earth.Snapshot().CurrentLevel);
                Assert.Contains((452, 500), web.WorkingDigitalPairs());
                Assert.Equal(5, earth.Snapshot().WorkingDigitalLinks);
                Assert.Equal(2, earth.Snapshot().Settlements.Max(t => t.CoordinatedLinks));
                ObserveThrough(1_396_125_276);
                Assert.DoesNotContain((452, 500), web.WorkingDigitalPairs());
                Assert.Equal(4, earth.Snapshot().WorkingDigitalLinks);
                Assert.Equal(9, earth.Snapshot().CurrentLevel);
                Assert.Equal(2, earth.Snapshot().Settlements.Max(t => t.CoordinatedLinks));
                Assert.Equal(10, earth.Snapshot().PeakLevel);
                earth.AdvanceTo(1_396_167_180);
                Assert.Equal((736, 737), Assert.Single(web.WorkingDigitalPairs()));
            }
        }

        [Fact]
        public void OriginalConditionsReachAnOperatingDigitalNetwork()
        {
            var session = SolarFixture.Create(20043, PlanetsSession.OriginalModel);
            var opening = session.Snapshot();
            session.AdvanceTo(1_312_010_655);
            var world = session.Snapshot();

            // Compare the actual inhabitants and network endpoints at this point in the replay.
            Assert.Equal(0, opening.AgeYears);
            Assert.Equal(0, opening.Biomass);
            Assert.Empty(opening.Settlements);
            Assert.Equal(47_000_000, session.World.MicrobialYear);
            Assert.Equal(771_000_000, session.World.ComplexMulticellularityYear);
            Assert.Equal(9, world.CurrentLevel);
            Assert.Equal(10, world.PeakLevel);
            Assert.Equal(1, world.WorkingDigitalLinks);
            Assert.Equal(68, world.Settlements.Count);
            Assert.Equal(.0035218088658101445, world.Groups.Single(g => g.Group == "Plants").Biomass, 15);
            Assert.Equal((449, 450), Assert.Single(session.World.FoodWeb!.WorkingDigitalPairs()));
            Assert.Equal(12, world.Groups.Select(g => g.Group).Distinct().Count());
            var city = world.Settlements.First(s => s.CurrentLevel == 9);
            var region = session.InspectRegion(city.Region);
            Assert.Contains(region.Settlements, s => s.SpeciesId == city.SpeciesId && s.CurrentLevel == 9);
            Assert.Contains(region.Groups, g => g.Group == city.Group && g.LivingSpecies > 0 && g.Biomass > 0);
            Assert.Equal(session.World.FoodWeb!.HabitatAt(city.Region), region.Habitat);
            Assert.Equal(session.World.FoodWeb.DepthAt(city.Region), region.DepthKm);
            Assert.Throws<ArgumentOutOfRangeException>(() => session.InspectRegion(world.RegionCount));

            // Observe the last paid exchange before service fails.
            Assert.Equal(1_312_016_029, session.World.NextCivilizationYear);
            session.AdvanceTo(1_312_010_659);
            Assert.Equal((449, 450), Assert.Single(session.World.FoodWeb.WorkingDigitalPairs()));
            session.AdvanceTo(1_312_010_660);
            var offline = session.Snapshot();
            Assert.Equal(0, offline.WorkingDigitalLinks);
            Assert.Equal(8, offline.CurrentLevel);
            Assert.Equal(9, offline.KnowledgeLevel);
            Assert.Equal(10, offline.PeakLevel);

            // Knowledge erodes, then a successor reconnects before the next ecology update.
            session.AdvanceTo(1_312_016_004);
            Assert.Equal(8, session.Snapshot().KnowledgeLevel);
            session.AdvanceTo(1_312_016_103);
            Assert.Equal(7, session.Snapshot().KnowledgeLevel);
            Assert.Equal(10, session.Snapshot().PeakLevel);
            session.AdvanceTo(1_312_016_700);
            Assert.Equal(9, session.Snapshot().CurrentLevel);
            var rebuilt = new[] { (449, 450), (497, 498), (544, 545), (547, 595) };
            Assert.Equal(rebuilt,
                session.World.FoodWeb.WorkingDigitalPairs().OrderBy(pair => pair.From));
            // Only three original pairs still fund their replacement crews here.
            session.AdvanceTo(1_312_106_355);
            Assert.Equal(rebuilt.Take(3),
                session.World.FoodWeb.WorkingDigitalPairs().OrderBy(pair => pair.From));
            Assert.Equal(.0035102046605793623, session.Snapshot().Groups.Single(g => g.Group == "Plants").Biomass, 15);
            session.AdvanceTo(1_313_000_000);
            Assert.Equal((592, 593), Assert.Single(session.World.FoodWeb.WorkingDigitalPairs()));
            Assert.Equal(10, session.Snapshot().PeakLevel);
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
        [InlineData("planets-coastal/57", PlanetsSession.Model)]
        [InlineData("planets-coastal/57-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/53", PlanetsSession.Model)]
        [InlineData("planets-coastal/53-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/52", PlanetsSession.Model)]
        [InlineData("planets-coastal/52-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/51", PlanetsSession.Model)]
        [InlineData("planets-coastal/51-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/50", PlanetsSession.Model)]
        [InlineData("planets-coastal/50-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/49", PlanetsSession.Model)]
        [InlineData("planets-coastal/49-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/48", PlanetsSession.Model)]
        [InlineData("planets-coastal/48-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/47", PlanetsSession.Model)]
        [InlineData("planets-coastal/47-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/46", PlanetsSession.Model)]
        [InlineData("planets-coastal/46-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/45", PlanetsSession.Model)]
        [InlineData("planets-coastal/45-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/44", PlanetsSession.Model)]
        [InlineData("planets-coastal/44-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/43", PlanetsSession.Model)]
        [InlineData("planets-coastal/43-original-weathering", PlanetsSession.OriginalModel)]
        [InlineData("planets-coastal/42", PlanetsSession.Model)]
        [InlineData("planets-coastal/42-original-weathering", PlanetsSession.OriginalModel)]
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
