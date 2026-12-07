using System;
using System.IO;
using System.Text;
using System.Text.Json.Nodes;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsDisasterReplayTests
    {
        [Fact]
        public void ConfiguredDisastersMatchSharedMeasurementsThroughSaveAndRewind()
        {
            using var spec = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(), "planets", "player-disaster-settings", "params.json")));
            var root = spec.RootElement;
            foreach (var row in root.GetProperty("cases").EnumerateArray())
            {
                var session = PlanetsSession.Create(root.GetProperty("starter").GetString()!, root.GetProperty("seed").GetInt32());
                var report = session.TriggerDisaster(row.GetProperty("kind").GetString()!,
                    row.GetProperty("requested_region").GetInt32(), row.GetProperty("setting").GetInt32());
                Assert.Equal(row.GetProperty("resolved_region").GetInt32(), report.Region);
                Assert.Equal(row.GetProperty("affected_regions").GetInt32(), report.AffectedRegions);
                Assert.Equal(row.GetProperty("duration_years").GetInt32(), report.EndYear - report.Year);
                Assert.Equal(row.GetProperty("links_after").GetInt32(), report.WorkingLinksAfter);
                Assert.Equal(row.GetProperty("managed_food_after").GetDouble(), report.ManagedFoodAfter, 9);

                session.AdvanceTo(report.EndYear);
                Assert.True(report.Completed);
                Assert.Equal(row.GetProperty("links_at_end").GetInt32(), report.WorkingLinksAtEnd);
                Assert.Equal(row.GetProperty("managed_food_at_end").GetDouble(), report.ManagedFoodAtEnd, 9);
                using var saved = new MemoryStream();
                session.Save(saved);
                saved.Position = 0;
                var reopened = PlanetsSession.Load(saved);
                Assert.Equal(report.Setting, Assert.Single(reopened.Actions).Setting);
                Assert.Equal(session.Snapshot().Biomass, reopened.Snapshot().Biomass);
                Assert.Equal(report.ManagedFoodAtEnd, Assert.Single(reopened.World.DisasterHistory).ManagedFoodAtEnd);
                var rewind = reopened.ReplayTo(report.Year);
                Assert.Equal(report.Setting, Assert.Single(rewind.Actions).Setting);
                while (rewind.AgeYears < report.EndYear) rewind.AdvanceTo(rewind.AgeYears + 1);
                Assert.Equal(reopened.Snapshot().Biomass, rewind.Snapshot().Biomass);
            }
        }

        [Fact]
        public void SettingsAreVersionedAndRejectedBeforeAnInvalidActionMutatesTheWorld()
        {
            var session = PlanetsSession.Create("earth-modern", 20005);
            Assert.Throws<ArgumentOutOfRangeException>(() => session.TriggerDisaster("solar_storm", setting: 3));
            Assert.Empty(session.Actions);
            session.TriggerDisaster("tsunami");
            session.TriggerDisaster("solar_storm", setting: 2);
            using var saved = new MemoryStream();
            session.Save(saved);
            var recipe = JsonNode.Parse(saved.ToArray())!.AsObject();
            Assert.Equal(PlanetsSession.ConfiguredActionSaveFormat, recipe["format"]!.GetValue<string>());
            var actions = recipe["actions"]!.AsArray();
            Assert.False(actions[0]!.AsObject().ContainsKey("setting"));
            Assert.Equal(2, actions[1]!["setting"]!.GetValue<int>());
            void Reject()
            {
                using var input = new MemoryStream(Encoding.UTF8.GetBytes(recipe.ToJsonString()));
                Assert.Throws<InvalidDataException>(() => PlanetsSession.ReadReplayAge(input));
            }
            recipe["format"] = PlanetsSession.ActionSaveFormat;
            Reject();
            recipe["format"] = PlanetsSession.ConfiguredActionSaveFormat;
            actions[1]!["setting"] = -1;
            Reject();
            actions[1]!["setting"] = 0;
            Reject();
            actions[1]!["setting"] = 1;
            actions[0]!["kind"] = "chicxulub_impact";
            actions[0]!["setting"] = 0;
            Reject();
        }

        [Fact]
        public void PlayerActionsMatchSharedVectorAndSurviveRewind()
        {
            using var spec = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(), "planets", "player-disasters", "params.json")));
            var root = spec.RootElement;
            var session = PlanetsSession.Create(root.GetProperty("starter").GetString()!, root.GetProperty("seed").GetInt32());
            long opening = session.OpeningYear;
            foreach (var action in root.GetProperty("actions").EnumerateArray())
            {
                session.AdvanceTo(opening + action.GetProperty("offset").GetInt64());
                string kind = action.GetProperty("kind").GetString()!;
                int region = action.GetProperty("requested_region").GetInt32();
                int resolved = kind == "chicxulub_impact" ? session.TriggerAsteroidImpact(region).Region : session.TriggerDisaster(kind, region).Region;
                Assert.Equal(action.GetProperty("resolved_region").GetInt32(), resolved);
            }
            using var bytes = new MemoryStream();
            session.Save(bytes);
            bytes.Position = 0;
            using var recipe = JsonDocument.Parse(bytes);
            Assert.Equal(PlanetsSession.ActionSaveFormat, recipe.RootElement.GetProperty("format").GetString());
            Assert.False(recipe.RootElement.TryGetProperty("impacts", out _));
            Assert.Equal(session.Actions.Select(a => a.Kind), recipe.RootElement.GetProperty("actions").EnumerateArray().Select(x => x.GetProperty("kind").GetString()!));
            bytes.Position = 0;
            var reopened = PlanetsSession.Load(bytes);
            var before = reopened.ReplayTo(opening, includeActionsAtYear: false);
            Assert.Empty(before.Actions);
            Assert.True(before.Snapshot().WorkingDigitalLinks > 0);
            var after = reopened.ReplayTo(opening);
            Assert.Equal(3, after.Actions.Count);
            Assert.Equal(0, after.Snapshot().WorkingDigitalLinks);
            foreach (var row in root.GetProperty("observations").EnumerateArray())
            {
                long year = opening + row.GetProperty("offset").GetInt64();
                session.AdvanceTo(year);
                while (reopened.AgeYears < year) reopened.AdvanceTo(reopened.AgeYears + 1);
                var snap = reopened.Snapshot();
                var original = session.Snapshot();
                Assert.Equal(original.IntelligentPopulation, snap.IntelligentPopulation);
                Assert.Equal(original.Biomass, snap.Biomass);
                Assert.Equal(row.GetProperty("species").GetInt32(), snap.Groups.Sum(g => g.LivingSpecies));
                Assert.Equal(row.GetProperty("residents").GetInt64(), snap.IntelligentPopulation);
                Assert.Equal(row.GetProperty("level").GetInt32(), snap.CurrentLevel);
                Assert.Equal(row.GetProperty("links").GetInt32(), snap.WorkingDigitalLinks);
                Assert.Equal(row.GetProperty("biomass").GetDouble(), snap.Biomass, 9);
            }
            Assert.All(reopened.World.DisasterHistory, r => Assert.True(r.Completed));
        }
    }
}
