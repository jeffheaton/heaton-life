using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsImpactTerrainTests
    {
        [Fact]
        public void FineProfileAndCellMeansMatchSharedGoldenCase()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "impact-crater", "params.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var vector = doc.RootElement;
            var session = PlanetsSession.Create(vector.GetProperty("starter").GetString()!, vector.GetProperty("seed").GetInt32());
            int at = vector.GetProperty("region").GetInt32();
            var before = session.ObserveSurface();
            EqualField(vector, "elevation_before_km", before.elevation_km[at]);
            EqualField(vector, "waterline_before_km", before.elevation_km[at] + before.water_depth_km[at]);
            session.TriggerAsteroidImpact(at);
            var after = session.ObserveSurface();
            EqualField(vector, "elevation_after_km", after.elevation_km[at]);
            EqualField(vector, "waterline_after_km", after.elevation_km[at] + after.water_depth_km[at]);
            var crater = Assert.Single(session.Craters);
            Assert.Equal(vector.GetProperty("radius_radians").GetDouble(), crater.RadiusRadians, 12);
            foreach (var sample in vector.GetProperty("radial_samples").EnumerateArray())
            {
                double angle = sample.GetProperty("bearing_degrees_east_to_north").GetDouble() * Math.PI / 180;
                double radius = crater.RimRadiusAtBearing(angle);
                EqualField(sample, "rim_radius_radians", radius);
                double distance = sample.GetProperty("radius_fraction").GetDouble() * radius;
                EqualField(sample, "relief_km", crater.ReliefKmAtDistance(distance, angle));
                double change = sample.GetProperty("relief_km").GetDouble();
                double lat = sample.GetProperty("latitude_radians").GetDouble();
                double lon = sample.GetProperty("longitude_radians").GetDouble();
                Assert.InRange(Math.Abs(crater.ReliefKmAt(lat, lon) - change), 0, 1e-11);
                Assert.InRange(Math.Abs(crater.ReliefKmAt(lat, lon + 2 * Math.PI) - change), 0, 1e-11);
            }
            var expected = new double[session.World.FoodWeb!.RegionCount];
            foreach (var cell in vector.GetProperty("regional_means").EnumerateArray())
                expected[cell.GetProperty("region").GetInt32()] = cell.GetProperty("relief_km").GetDouble();
            // The cell means follow the Python reference operation for operation: equal to the bit.
            for (int r = 0; r < expected.Length; r++) Assert.Equal(expected[r], session.CraterMeanReliefKm(r));
            var coast = vector.GetProperty("coastal_case");
            var second = session.RestartFromFormation();
            second.AdjustWater(coast.GetProperty("water_adjustment_percent").GetInt32());
            int neighbor = coast.GetProperty("neighbor").GetInt32();
            var coastBefore = second.ObserveSurface();
            EqualField(coast, "neighbor_elevation_before_km", coastBefore.elevation_km[neighbor]);
            EqualField(coast, "neighbor_depth_before_km", coastBefore.water_depth_km[neighbor]);
            Assert.True(coastBefore.water_depth_km[neighbor] > 0);
            second.TriggerAsteroidImpact(coast.GetProperty("region").GetInt32());
            var rim = second.ObserveSurface();
            EqualField(coast, "neighbor_elevation_after_km", rim.elevation_km[neighbor]);
            int ocean = Array.FindIndex(rim.water_depth_km, depth => depth > 0);
            EqualField(coast, "waterline_after_km", rim.elevation_km[ocean] + rim.water_depth_km[ocean]);
            Assert.Equal(0, rim.water_depth_km[neighbor]);

            static void EqualField(JsonElement item, string key, double actual) =>
                Assert.InRange(Math.Abs(item.GetProperty(key).GetDouble() - actual), 0, 1e-11);
        }

        [Fact]
        public void ExcavationFloodsDryCoastWithoutCreatingWaterAndReplaysAfterDustClears()
        {
            const int region = 5600;
            var world = PlanetsSession.Create("earth-modern", 20005);
            long opening = world.AgeYears;
            var before = world.ObserveSurface();
            Assert.Equal(0, before.water_depth_km[region]);
            world.AdvanceTo(opening + 1);
            world.TriggerAsteroidImpact(region);
            var excavated = world.ObserveSurface();
            Assert.True(excavated.water_depth_km[region] > .1);
            Assert.InRange(Math.Abs(before.water_depth_km.Average() - excavated.water_depth_km.Average()), 0, 1e-12);
            Assert.Equal(excavated.water_depth_km[region], world.InspectRegion(region).DepthKm);

            world.AdvanceTo(opening + 1 + ChicxulubForcing.ClearingYears);
            Assert.Equal(1, world.World.ImpactSunlightFraction);
            Assert.Equal(excavated.elevation_km, world.ObserveSurface().elevation_km);
            using var save = new MemoryStream();
            world.Save(save);
            save.Position = 0;
            var reopened = PlanetsSession.Load(save);
            Assert.Equal(world.ObserveSurface().water_depth_km, reopened.ObserveSurface().water_depth_km);
            Assert.Equal(region, Assert.Single(reopened.Craters).Region);

            var prior = world.ReplayTo(opening);
            Assert.Empty(prior.Craters);
            Assert.Equal(before.elevation_km, prior.ObserveSurface().elevation_km);
            var onImpact = world.ReplayTo(opening + 1);
            Assert.Equal(excavated.elevation_km, onImpact.ObserveSurface().elevation_km);
            double first = onImpact.CraterMeanReliefKm(region);
            onImpact.TriggerAsteroidImpact(region);
            Assert.Equal(2, onImpact.Craters.Count);
            Assert.Equal(2 * first, onImpact.CraterMeanReliefKm(region), 11);
        }

        [Theory]
        [InlineData("planets-coastal/16")]
        [InlineData("planets-coastal/17")]
        [InlineData("planets-coastal/17-original-weathering")]
        public void ExistingReplayRecipesRecoverTheirRecordedImpacts(string previousModel)
        {
            string model = previousModel.EndsWith("-original-weathering", StringComparison.Ordinal)
                ? PlanetsSession.Model + "-original-weathering" : PlanetsSession.Model;
            var world = PlanetsSession.Create("solar-earth", 1, model);
            world.TriggerAsteroidImpact(123);
            using var save = new MemoryStream();
            world.Save(save);
            var text = Encoding.UTF8.GetString(save.ToArray()).Replace(model, previousModel);
            using var legacy = new MemoryStream(Encoding.UTF8.GetBytes(text));
            var reopened = PlanetsSession.Load(legacy);
            Assert.Equal(previousModel, reopened.UpgradedFromModel);
            Assert.Equal(123, Assert.Single(reopened.Craters).Region);
            Assert.Equal(world.ObserveSurface().elevation_km, reopened.ObserveSurface().elevation_km);
        }

        [Fact]
        public void MovingCrustCarriesExcavationButPreservesStrikeCoordinates()
        {
            const int region = 32;
            var world = PlanetsSession.Create("solar-earth", 20005);
            var control = world.RestartFromFormation();
            world.TriggerAsteroidImpact(region);
            var openingCrater = Assert.Single(world.Craters);
            world.AdvanceTo(50_000_000);
            control.AdvanceTo(50_000_000);
            Assert.Equal(region, Assert.Single(world.World.ImpactHistory).Region);
            var moved = Assert.Single(world.Craters);
            Assert.Equal(openingCrater.ShapeKey, moved.ShapeKey);
            for (int i = 0; i < 24; i++)
            {
                double angle = i * Math.PI / 12;
                double radius = openingCrater.RimRadiusAtBearing(angle);
                Assert.Equal(radius, moved.RimRadiusAtBearing(angle));
                Assert.Equal(openingCrater.ReliefKmAtDistance(radius, angle), moved.ReliefKmAtDistance(radius, angle));
            }
            int current = moved.Region;
            Assert.NotEqual(region, current);
            Assert.Equal(world.World.FoodWeb!.RegionOfCrust(region), current);
            var original = control.ObserveSurface();
            var changed = world.ObserveSurface();
            for (int i = 0; i < original.elevation_km.Length; i++)
                Assert.InRange(Math.Abs(changed.elevation_km[i] - original.elevation_km[i] - world.CraterMeanReliefKm(i)), 0, 1e-11);
        }
    }
}
