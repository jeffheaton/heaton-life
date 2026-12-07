using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsTsunamiTests
    {
        private static JsonDocument Reference() => JsonDocument.Parse(File.ReadAllText(Path.Combine(
            TestPaths.VectorRoot(), "planets", "tsunami-coast", "params.json")));

        [Fact]
        public void FloodDepthsAndRecessionFollowSharedCoastProfiles()
        {
            using var doc = Reference();
            foreach (var row in doc.RootElement.GetProperty("cases").EnumerateArray())
            {
                double[] Values(string key) => row.GetProperty(key).EnumerateArray().Select(v => v.GetDouble()).ToArray();
                var expected = Values("expected_depths_km");
                var result = PlanetsTsunami.FloodDepths(row.GetProperty("width").GetInt32(), row.GetProperty("height").GetInt32(),
                    row.GetProperty("sea_level_km").GetDouble(), Values("ground_km"),
                    row.GetProperty("ocean").EnumerateArray().Select(v => v.GetBoolean()).ToArray(), Values("runup_km"),
                    Values("east_west_step_km"), Values("north_south_step_km"), row.GetProperty("wrap_longitude").GetBoolean());
                Assert.Equal(expected.Length, result.Length);
                for (int i = 0; i < expected.Length; i++) Assert.Equal(expected[i], result[i], 11);
            }
            foreach (var row in doc.RootElement.GetProperty("residue_by_elapsed_year").EnumerateArray())
                Assert.Equal(row.GetProperty("fraction").GetDouble(), PlanetsTsunami.ResidueFraction(row.GetProperty("elapsed_years").GetInt64()));
        }

        [Fact]
        public void ModernCoastDamageIsLimitedToExposedCoastalLand()
        {
            using var doc = Reference();
            var row = doc.RootElement.GetProperty("modern");
            var session = PlanetsSession.Create(row.GetProperty("starter").GetString()!, row.GetProperty("seed").GetInt32());
            var before = session.ObserveSurface();
            int site = row.GetProperty("region").GetInt32();
            var report = session.TriggerDisaster("tsunami", site);
            var wave = report.Tsunami!;
            Assert.Equal(report.Year, report.EndYear);
            Assert.Equal(row.GetProperty("affected_regions").GetInt32(), report.AffectedRegions);
            Assert.Equal(row.GetProperty("sea_level_km").GetDouble(), wave.SeaLevelKm, 13);
            foreach (var cell in row.GetProperty("cells").EnumerateArray())
            {
                int i = cell.GetProperty("region_id").GetInt32();
                Assert.Equal(cell.GetProperty("runup_km").GetDouble(), wave.RunupKm[i], 13);
                Assert.Equal(cell.GetProperty("exposed_land_fraction").GetDouble(), wave.ExposedLandFraction[i], 12);
                Assert.Equal(before.elevation_km[i], wave.GroundKm[i]);
            }
            Assert.Equal(row.GetProperty("managed_food_before").GetDouble(), report.ManagedFoodBefore, 12);
            Assert.Equal(row.GetProperty("managed_food_after").GetDouble(), report.ManagedFoodAfter, 12);
            Assert.Equal(row.GetProperty("biomass_before").GetDouble(), report.BiomassBefore, 12);
            Assert.Equal(row.GetProperty("biomass_after").GetDouble(), report.BiomassAfter, 12);
            Assert.Equal(row.GetProperty("intelligent_population_before").GetInt64(), report.IntelligentPopulationBefore);
            Assert.Equal(row.GetProperty("intelligent_population_after").GetInt64(), report.IntelligentPopulationAfter);
            Assert.Equal(before.elevation_km, session.ObserveSurface().elevation_km);
            Assert.Equal(before.water_depth_km, session.ObserveSurface().water_depth_km);
            Assert.NotEmpty(wave.LiquidSeaRegions);
            Assert.All(wave.LiquidSeaRegions, i => Assert.True(before.water_depth_km[i] > 0));
        }

        [Theory]
        [InlineData("planets-coastal/19")]
        [InlineData("planets-coastal/19-original-weathering")]
        public void RewindAndLaterTerrainEditsPreserveTheOriginalShore(string olderModel)
        {
            string model = olderModel.EndsWith("-original-weathering", StringComparison.Ordinal)
                ? PlanetsSession.Model + "-original-weathering" : PlanetsSession.Model;
            var session = PlanetsSession.Create("earth-modern", 58104, model);
            long start = session.OpeningYear + 1;
            session.AdvanceTo(start);
            var first = session.TriggerDisaster("tsunami", 5600, 1).Tsunami!;
            var second = session.TriggerDisaster("tsunami", 5600, 2).Tsunami!;
            double coast = first.GroundKm[5600];
            Assert.Single(first.RunupKm);
            Assert.True(second.RunupKm.Count > 1);
            session.TriggerDisaster("explosive_eruption", 5600);
            Assert.NotEqual(coast, session.ObserveSurface().elevation_km[5600]);
            Assert.Equal(coast, first.GroundKm[5600]);
            Assert.Empty(first.Craters);
            Assert.Single(session.Craters);
            session.AdvanceTo(start + 1);
            using var save = new MemoryStream();
            session.Save(save);
            using var migrated = new MemoryStream(Encoding.UTF8.GetBytes(Encoding.UTF8.GetString(save.ToArray()).Replace(model, olderModel)));
            var reopened = PlanetsSession.Load(migrated);
            Assert.Equal(olderModel, reopened.UpgradedFromModel);
            Assert.Empty(reopened.ReplayTo(start, includeActionsAtYear: false).World.DisasterHistory);
            var events = reopened.ReplayTo(start).World.DisasterHistory;
            Assert.Equal(3, events.Count);
            Assert.Equal(first.GroundKm.ToArray(), events[0].Tsunami!.GroundKm.ToArray());
            Assert.Equal(second.ExposedLandFraction.ToArray(), events[1].Tsunami!.ExposedLandFraction.ToArray());
            Assert.Empty(events[1].Tsunami!.Craters);
            Assert.Null(events[2].Tsunami);
        }
    }
}
