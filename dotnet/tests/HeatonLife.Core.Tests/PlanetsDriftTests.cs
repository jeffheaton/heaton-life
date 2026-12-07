using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsDriftTests
    {
        [Fact]
        public void FractionalTerrainAndMaterialMotionMatchSharedCase()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "plate-drift", "params.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var spec = doc.RootElement;
            var config = new PlanetConfig
            {
                terrain_profile = spec.GetProperty("terrain_profile").GetString(),
                bands = spec.GetProperty("bands").GetInt32(),
                sectors = spec.GetProperty("sectors").GetInt32(),
                terrain_seed = spec.GetProperty("terrain_seed").GetInt32(),
                geological_activity = spec.GetProperty("geological_activity").GetDouble()
            };
            var height = spec.GetProperty("opening_elevation_km").EnumerateArray().Select(x => x.GetDouble()).ToArray();
            var source = Enumerable.Range(0, height.Length).ToArray();
            var model = new PlanetsDrift(config, height, spec.GetProperty("waterline_km").GetDouble());
            double initialSum = height.Sum();
            foreach (var sample in spec.GetProperty("samples").EnumerateArray())
            {
                var dest = model.Advance(sample.GetProperty("age_myr").GetInt32(), height);
                if (dest != null) PlanetsSeaway.Transport(source, dest);
                var expected = sample.GetProperty("elevation_km").EnumerateArray().Select(x => x.GetDouble()).ToArray();
                for (int i = 0; i < height.Length; i++) Assert.InRange(Math.Abs(height[i] - expected[i]), 0, 1e-12);
                Assert.Equal(sample.GetProperty("source_by_region").EnumerateArray().Select(x => x.GetInt32()), source);
                Assert.InRange(Math.Abs(height.Sum() - initialSum), 0, 1e-10);
            }
        }

        [Fact]
        public void ReplayingTheFirstNaturalSplitRestoresBothPopulationsAndItsFloodedBridge()
        {
            var config = PlanetsSession.Create("solar-earth", 20005).InitialConditions;
            config.terrain_profile = PlanetsDrift.TerrainProfile;
            // The first newly flooded bridge separates an established animal population.
            var session = PlanetsSession.Create(config, 20005, PlanetsSession.OriginalModel);
            session.AdvanceTo(1_621_000_000);
            using var save = new MemoryStream();
            session.Save(save);
            save.Position = 0;
            var before = PlanetsSession.Load(save);
            Assert.Empty(before.World.FoodWeb!.Isolations);
            session.AdvanceTo(1_622_000_000);
            var web = session.World.FoodWeb!;
            Assert.Single(web.Isolations);
            foreach (var split in web.Isolations)
            {
                var original = before.World.FoodWeb!;
                int wasA = original.RegionOfCrust(split.FirstCrust), wasB = original.RegionOfCrust(split.SecondCrust);
                var speciesBefore = original.TerrestrialAnimals.Single(a => a.SpeciesId == split.SpeciesId);
                var speciesAfter = web.TerrestrialAnimals.Single(a => a.SpeciesId == split.SpeciesId);
                Assert.True(speciesBefore.Population.IsEstablished(wasA) && speciesBefore.Population.IsEstablished(wasB));
                Assert.True(speciesAfter.Population.IsEstablished(split.FirstRegion) && speciesAfter.Population.IsEstablished(split.SecondRegion));
                Assert.Equal(0d, original.DepthAt(split.BridgeRegion));
                Assert.True(web.DepthAt(split.BridgeRegion) > 0);
                Assert.Contains(wasB, Walk(original, wasA));
                Assert.DoesNotContain(split.SecondRegion, Walk(web, split.FirstRegion));
            }
            before.AdvanceTo(1_622_000_000);
            Assert.Equal(JsonSerializer.Serialize(web.Isolations), JsonSerializer.Serialize(before.World.FoodWeb!.Isolations));
            Assert.Equal(session.ObserveSurface().water_depth_km, before.ObserveSurface().water_depth_km);

            HashSet<int> Walk(PlanetsFoodWeb food, int start)
            {
                var found = new HashSet<int>();
                var stack = new Stack<int>();
                stack.Push(start);
                while (stack.Count > 0)
                {
                    int site = stack.Pop();
                    if (food.DepthAt(site) > 0 || !found.Add(site)) continue;
                    foreach (var next in Physics.Neighbors(config, site)) stack.Push(next);
                }
                return found;
            }
        }

        [Fact]
        public void GeologicallyInactiveProfilePreservesItsStaticWorld()
        {
            var cfg = PlanetsSession.Create("solar-earth", 20005).InitialConditions;
            cfg.geological_activity = 0;
            var control = PlanetsSession.Create(cfg, 20005);
            cfg.terrain_profile = PlanetsDrift.TerrainProfile;
            var quiet = PlanetsSession.Create(cfg, 20005);
            control.AdvanceTo(77_000_000); quiet.AdvanceTo(77_000_000);
            Assert.Equal(control.ObserveSurface().elevation_km, quiet.ObserveSurface().elevation_km);
            Assert.Equal(control.ObserveSurface().water_depth_km, quiet.ObserveSurface().water_depth_km);
            Assert.Empty(quiet.World.FoodWeb!.Isolations);
        }
    }
}
