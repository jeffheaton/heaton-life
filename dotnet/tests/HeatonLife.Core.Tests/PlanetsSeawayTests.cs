using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsSeawayTests
    {
        [Fact]
        public void EachPlateStepMatchesTheSharedVectorAndConservesRelief()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "opening-seaway", "params.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var spec = doc.RootElement;
            Assert.Equal(PlanetsSeaway.TerrainProfile, spec.GetProperty("terrain_profile").GetString());
            double[] height = spec.GetProperty("opening_elevation_km").EnumerateArray().Select(v => v.GetDouble()).ToArray();
            int sectors = spec.GetProperty("sectors").GetInt32();
            double sea = spec.GetProperty("waterline_km").GetDouble();
            double[] initial = (double[])height.Clone();
            foreach (var step in spec.GetProperty("steps").EnumerateArray())
            {
                int[] movement = PlanetsSeaway.Destinations(height, sectors, sea);
                Assert.Equal(step.GetProperty("destination_by_source").EnumerateArray().Select(v => v.GetInt32()), movement);
                Assert.Equal(Enumerable.Range(0, height.Length), movement.OrderBy(cell => cell));
                PlanetsSeaway.Transport(height, movement);
                Assert.Equal(step.GetProperty("elevation_km").EnumerateArray().Select(v => v.GetDouble()), height);
                for (int row = 0; row < height.Length; row += sectors)
                    Assert.Equal(initial.Skip(row).Take(sectors).OrderBy(v => v), height.Skip(row).Take(sectors).OrderBy(v => v));
            }
        }

        [Fact]
        public void SaveBeforeTheRiftReproducesBothNewCoastsAndLivingCommunities()
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            config.terrain_profile = PlanetsSeaway.TerrainProfile;
            var session = PlanetsSession.Create(config, 20005);
            long before = PlanetsSeaway.FirstShiftYear - 1;
            session.AdvanceTo(before);
            Assert.Equal(0, session.World.FoodWeb!.SeawaySteps);
            using var recipe = new MemoryStream();
            session.Save(recipe);
            var opening = session.ObserveSurface();
            recipe.Position = 0;
            var reopened = PlanetsSession.Load(recipe);
            var web = session.World.FoodWeb;
            int migrations = 0, waterArrivals = 0;
            web.LandDispersed += (_, _, _, target, _) =>
            {
                migrations++;
                if (web.DepthAt(target) > 0) waterArrivals++;
            };
            session.AdvanceTo(PlanetsSeaway.LastShiftYear);
            Assert.True(migrations > 0);
            Assert.Equal(0, waterArrivals);
            reopened.AdvanceTo(PlanetsSeaway.FirstShiftYear);
            Assert.Equal(1, reopened.World.FoodWeb!.SeawaySteps);
            reopened.AdvanceTo(PlanetsSeaway.LastShiftYear);
            var actual = session.ObserveSurface();
            var replay = reopened.ObserveSurface();
            Assert.Equal(2, session.World.FoodWeb.SeawaySteps);
            Assert.Equal(0d, opening.water_depth_km[443]);
            Assert.Equal(0d, opening.water_depth_km[444]);
            Assert.Equal(opening.elevation_km[443], actual.elevation_km[441]);
            Assert.Equal(opening.elevation_km[444], actual.elevation_km[446]);
            Assert.All(actual.water_depth_km.Skip(442).Take(4), depth => Assert.True(depth > .2));
            Assert.Equal(actual.elevation_km, replay.elevation_km);
            Assert.Equal(actual.water_depth_km, replay.water_depth_km);
            Assert.Equal(session.Snapshot().Biomass, reopened.Snapshot().Biomass);
            Assert.Equal(session.Snapshot().Settlements.Select(s => (s.Region, s.SpeciesId, s.CurrentLevel)),
                reopened.Snapshot().Settlements.Select(s => (s.Region, s.SpeciesId, s.CurrentLevel)));
        }
    }
}
