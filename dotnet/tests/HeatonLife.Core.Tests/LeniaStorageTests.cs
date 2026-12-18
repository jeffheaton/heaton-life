using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaStorageTests
    {
        [Fact]
        public void NativeRuleAndSelectionRoundTripEntireInventory()
        {
            foreach (var record in LeniaCatalog.BuiltIn)
            {
                var data = LeniaRuleStorage.Write(record.Rule);
                var rule = LeniaRuleStorage.Read(data);
                Assert.True(rule.Matches(record.Rule), record.Id);
                Assert.Equal(record.Rule.WeightText, rule.WeightText);
                Assert.Equal(record.Rule.T, rule.T);
                Assert.False(rule.HasExplicitDt);
                var text = LeniaCatalog.WriteCells(rule, record.DecodedCells(), record.Width, record.Height,
                    record.Code, record.Name, record.CName);
                Assert.Equal(LeniaCatalog.Write(record), text);
            }
        }

        [Fact]
        public void LegacyScalarRuleRetainsTimeAndMalformedMetadataNeverFallsBack()
        {
            var scalars = new Dictionary<string, object> { ["radius"] = 12.0, ["mu"] = 0.15, ["sigma"] = 0.02, ["dt"] = 0.19 };
            var rule = LeniaRuleStorage.Read(scalars);
            Assert.Equal((12, 0.19, "1", 2, 2), (rule.Radius, rule.Dt, rule.WeightText, rule.KernelId, rule.GrowthId));
            var data = LeniaRuleStorage.Write(rule);
            Assert.Equal(0.19, data["dt"]);
            Assert.False(data.ContainsKey("T"));
            Assert.True(LeniaRuleStorage.Read(data).HasExplicitDt);
            foreach (var pair in new Dictionary<string, object>
            {
                ["version"] = 2,
                ["T"] = 10,
                ["weights"] = "0,0",
                ["radius"] = 2.5,
                ["sigma"] = true,
                ["mu"] = double.NaN,
                ["kernel_id"] = 4,
                ["growth_id"] = "1",
            })
            {
                var bad = new Dictionary<string, object>(data) { [pair.Key] = pair.Value };
                Assert.Throws<InvalidDataException>(() => LeniaRuleStorage.Read(bad));
            }
            data.Remove("weights");
            Assert.Throws<InvalidDataException>(() => LeniaRuleStorage.Read(data));
        }

        [Fact]
        public void StampWrapsWithoutAdoptingRuleOrChangingResetPoint()
        {
            var target = new ClassicLenia(9, 7, 2);
            var start = StateCodec.Save(target);
            target.Step(3);
            var before = StateCodec.Save(target);
            var other = new LeniaSpecimen(new LeniaRule(2, 0.12, 0.017, 10, "1/2,1", 1, 3), "oA$B.!");
            Assert.Throws<ArgumentException>(() => other.Stamp(target, -1, -1));
            Assert.Equal(before, StateCodec.Save(target));
            other.Stamp(target, -1, -1, allowMismatch: true);
            Assert.Equal(1.0, target.State[62]);
            Assert.Equal(1.0 / 255, target.State[54]);
            Assert.Equal(2.0 / 255, target.State[8]);
            Assert.Equal(0.0, target.State[0]);
            Assert.Equal(3, target.Generation);
            Assert.Equal(2, target.Rule.GrowthId);
            target.Reset();
            Assert.Equal(start, StateCodec.Save(target));
            var equivalent = LeniaRule.FromDt(2, 0.12, 0.017, 0.1, "0.5,1", 1, 3);
            Assert.True(other.Rule.Matches(equivalent));
            Assert.False(other.Rule.Matches(LeniaRule.FromDt(2, 0.12, 0.017, 0.1, "1,0.5", 1, 3)));
        }

        [Fact]
        public void SelectionPlacementRetainsNativeDoublesEvenForTinyCaptures()
        {
            var rule = LeniaCatalog.Search("3GH2s").Single().Rule;
            double[] cells = { 0.12345678912345678, 0.5, 1 };
            var start = LeniaSpecimen.Place(rule, cells, 3, 1, 64, 63);
            Assert.True(start.AsSpan(31 * 64 + 30, 3).SequenceEqual(cells));
            var json = LeniaCatalog.WriteCells(rule, cells, 3, 1);
            Assert.Equal(128, LeniaCatalog.Read(json).Cells[1]);
            Assert.Throws<ArgumentException>(() => LeniaSpecimen.Place(rule, cells, 3, 2));
            Assert.Throws<ArgumentException>(() => LeniaSpecimen.Place(rule, cells, 3, 1, 5, 4));
            Assert.Throws<ArgumentException>(() => LeniaSpecimen.Place(rule, new[] { double.NaN }, 1, 1));
        }

        [Theory]
        [InlineData("3GH2s")]
        [InlineData("chan-5eee3cb8e158551d")]
        [InlineData("chan-13700c0894222687")]
        public void ResumeAndResetAreIndependentOfSourceAndLiveWorld(string query)
        {
            var world = LeniaCatalog.Search(query).Single().CreateWorld();
            byte[] first = StateCodec.Save(world);
            world.Step(10);
            var saved = world.Snapshot();
            Assert.Equal(first, saved.Start.ToArray());
            Assert.Equal(StateCodec.Save(world), saved.State.ToArray());
            var restored = new LeniaSnapshot(saved.Width, saved.Height, saved.Generation,
                LeniaRuleStorage.Read(LeniaRuleStorage.Write(saved.Rule)), saved.State, saved.Start).Restore();
            Assert.Equal(10, restored.Generation);
            Assert.Equal(StateCodec.Save(world), StateCodec.Save(restored));
            world.Step();
            restored.Step();
            Assert.Equal(StateCodec.Save(world), StateCodec.Save(restored));
            restored.Reset();
            Assert.Equal(first, StateCodec.Save(restored));
            Assert.Equal(11, world.Generation);
            Assert.Throws<ArgumentException>(() => new LeniaSnapshot(256, 256, 10, world.Rule, first, first.AsSpan(1)));
        }

        [Fact]
        public void RuleEditAndSnapshotKeepRandomResetWithNoMutation()
        {
            var world = new ClassicLenia(32, 33, 4);
            world.SeedSoup(0.7, 82);
            var first = StateCodec.Save(world);
            world.Step(2);
            var edited = world.WithRule(LeniaRule.FromDt(4, 0.16, 0.02, 0.19));
            var saved = edited.Snapshot();
            Assert.Equal(2, saved.Generation);
            Assert.Equal(StateCodec.Save(world), saved.State.ToArray());
            Assert.Equal(first, saved.Start.ToArray());
            Assert.Equal(0.19, saved.Rule.Dt);
            Assert.Equal(0.1, world.Dt);
            Assert.Equal(2, edited.Generation);
        }
    }
}
