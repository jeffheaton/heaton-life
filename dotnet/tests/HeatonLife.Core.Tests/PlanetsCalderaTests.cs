using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsCalderaTests
    {
        private const string Eruption = "explosive_eruption";

        [Fact]
        public void PermanentCollapseAndSeaLevelFollowSharedTerrainVector()
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(), "planets", "volcanic-caldera", "params.json")));
            var reference = doc.RootElement;
            var session = PlanetsSession.Create(reference.GetProperty("starter").GetString()!, reference.GetProperty("seed").GetInt32());
            int site = reference.GetProperty("region").GetInt32();
            var before = session.ObserveSurface();
            Assert.Equal(site, session.World.DisasterSite(Eruption, site));
            Assert.Empty(session.Craters);
            var eruption = session.TriggerDisaster(Eruption, site, reference.GetProperty("setting").GetInt32());
            Assert.Equal(reference.GetProperty("clearing_years").GetInt32(), eruption.EndYear - eruption.Year);
            var after = session.ObserveSurface();
            void Near(JsonElement element, string name, double actual) =>
                Assert.InRange(Math.Abs(element.GetProperty(name).GetDouble() - actual), 0, 1e-11);

            Near(reference, "center_elevation_before_km", before.elevation_km[site]);
            Near(reference, "center_elevation_after_km", after.elevation_km[site]);
            Near(reference, "waterline_before_km", before.elevation_km[site] + before.water_depth_km[site]);
            Near(reference, "waterline_after_km", after.elevation_km[site] + after.water_depth_km[site]);
            var caldera = Assert.Single(session.Craters);
            Assert.Equal(PlanetsCraterKind.VolcanicCaldera, caldera.Kind);
            Near(reference, "nominal_radius_radians", caldera.RadiusRadians);
            foreach (var sample in reference.GetProperty("radial_samples").EnumerateArray())
            {
                var azimuth = sample.GetProperty("bearing_degrees_east_to_north").GetDouble() * Math.PI / 180;
                var radius = caldera.RimRadiusAtBearing(azimuth);
                Near(sample, "rim_radius_radians", radius);
                Near(sample, "relief_km", caldera.ReliefKmAtDistance(radius * sample.GetProperty("radius_fraction").GetDouble(), azimuth));
                Near(sample, "relief_km", caldera.ReliefKmAt(sample.GetProperty("latitude_radians").GetDouble(), sample.GetProperty("longitude_radians").GetDouble()));
            }
            var means = new double[before.elevation_km.Length];
            foreach (var item in reference.GetProperty("regional_means").EnumerateArray())
                means[item.GetProperty("region").GetInt32()] = item.GetProperty("relief_km").GetDouble();
            for (int i = 0; i < means.Length; i++)
                Assert.InRange(Math.Abs(means[i] - session.CraterMeanReliefKm(i)), 0, 1e-11);
            Assert.InRange(Math.Abs(before.water_depth_km.Average() - after.water_depth_km.Average()), 0, 1e-11);
            Assert.True(session.World.DisasterSunlightFraction < 1);
            session.AdvanceTo(eruption.EndYear);
            Assert.Equal(1, session.World.DisasterSunlightFraction);
            Assert.Equal(after.elevation_km, session.ObserveSurface().elevation_km);
        }

        [Theory]
        [InlineData("planets-coastal/18")]
        [InlineData("planets-coastal/18-original-weathering")]
        public void EruptionFollowsSavedActionAndItsCrust(string oldModel)
        {
            var model = oldModel.EndsWith("-original-weathering", StringComparison.Ordinal)
                ? PlanetsSession.Model + "-original-weathering" : PlanetsSession.Model;
            var session = PlanetsSession.Create("solar-earth", 20005, model);
            const int site = 32;
            session.AdvanceTo(100);
            var report = session.TriggerDisaster(Eruption, site);
            var opening = Assert.Single(session.Craters);
            Assert.Empty(session.ReplayTo(99).Craters);
            session.AdvanceTo(report.EndYear);
            using var save = new MemoryStream();
            session.Save(save);
            string older = Encoding.UTF8.GetString(save.ToArray()).Replace(model, oldModel);
            using var recipe = new MemoryStream(Encoding.UTF8.GetBytes(older));
            var reopened = PlanetsSession.Load(recipe);
            Assert.Equal(oldModel, reopened.UpgradedFromModel);
            Assert.Equal(session.ObserveSurface().elevation_km, reopened.ObserveSurface().elevation_km);
            reopened.AdvanceTo(50_000_000);
            var moved = Assert.Single(reopened.Craters);
            Assert.Equal(PlanetsCraterKind.VolcanicCaldera, moved.Kind);
            Assert.NotEqual(site, moved.Region);
            Assert.Equal(reopened.World.FoodWeb!.RegionOfCrust(site), moved.Region);
            Assert.Equal(opening.ShapeKey, moved.ShapeKey);
            Assert.Equal(opening.ReliefKmAtDistance(opening.RadiusRadians, 1.1), moved.ReliefKmAtDistance(moved.RadiusRadians, 1.1));
            Assert.Equal(site, Assert.Single(reopened.World.DisasterHistory).Region);
        }

        [Fact]
        public void AshSettingsOnlyChangeWinterAndASecondLandformAddsRelief()
        {
            const int region = 72;
            var session = PlanetsSession.Create("solar-earth", 23);
            Assert.Throws<ArgumentOutOfRangeException>(() => session.TriggerDisaster(Eruption, region, 3));
            Assert.Empty(session.Craters);
            var eruption = session.TriggerDisaster(Eruption, region, 1);
            double first = session.CraterMeanReliefKm(region);
            Assert.True(first < 0);
            Assert.Throws<InvalidOperationException>(() => session.TriggerDisaster(Eruption, region, 2));
            Assert.Single(session.Craters);
            session.AdvanceTo(eruption.EndYear);
            var next = session.TriggerDisaster(Eruption, region, 2);
            Assert.NotEqual(eruption.EndYear - eruption.Year, next.EndYear - next.Year);
            Assert.Equal(2 * first, session.CraterMeanReliefKm(region), 11);
            session.TriggerAsteroidImpact(region);
            Assert.Equal(PlanetsCraterKind.Impact, session.Craters[2].Kind);
            var onlyImpact = session.RestartFromFormation();
            onlyImpact.TriggerAsteroidImpact(region);
            Assert.Equal(2 * first + onlyImpact.CraterMeanReliefKm(region), session.CraterMeanReliefKm(region), 11);
        }
    }
}
