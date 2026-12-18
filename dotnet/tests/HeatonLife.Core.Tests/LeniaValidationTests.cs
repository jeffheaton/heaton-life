using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaValidationTests
    {
        [Fact]
        public void WallTopologyRespectsBothEdgesAndLinearMotion()
        {
            var world = LeniaCourse.Create(LeniaCourse.Published);
            var cells = new double[2 * 64 * 64];
            cells[30 * 64] = cells[30 * 64 + 63] = 1;
            world.SetState(cells, 0, true);
            var bounded = new LeniaTracker(64, 64).Observe(world)!;
            var wrapped = new LeniaTracker(64, 64, "torus").Observe(world)!;
            Assert.Equal("wall", bounded.Topology);
            Assert.Equal(2, bounded.Components.Count);
            Assert.Equal(31.5, bounded.X);
            Assert.Single(wrapped.Components);
            Assert.Equal(63.5, wrapped.X!.Value, 9);
            Assert.Contains("topology", LeniaTracker.ToCsv(new[] { bounded }));
            Assert.DoesNotContain("topology", LeniaTracker.ToCsv(new[] { wrapped }));
            var tracker = new LeniaTracker(12, 8, "wall");
            cells = new double[96];
            cells[0] = 1;
            tracker.Measure(cells, 0, 0);
            cells[0] = 0;
            cells[95] = 1;
            var moved = tracker.Measure(cells, 1, 1);
            Assert.Equal(11.0, moved.DisplacementX);
            Assert.Equal(7.0, moved.DisplacementY);
            cells[0] = 1;
            Assert.Equal(2, tracker.Measure(cells, 2, 2).Components.Count);
            Assert.Throws<ArgumentException>(() => new LeniaTracker(12, 8, "sphere"));
        }

        [Fact]
        public void ConstantMassShapePeriodAndDaughterChecks()
        {
            foreach (bool oscillates in new[] { false, true })
            {
                var tracker = new LeniaTracker(24, 24);
                var shapes = new LeniaShapes(24, 24);
                for (int t = 0; t < 16; t++)
                {
                    var field = new double[24 * 24];
                    bool flip = oscillates && t % 2 != 0;
                    for (int y = 8; y < 10; y++)
                        for (int x = 8; x < 14; x++)
                            field[(flip ? x : y) * 24 + ((flip ? y : x) + t + 7) % 24] = 1;
                    var sample = tracker.Measure(field, t, t);
                    shapes.Observe(sample, tracker.Labels);
                }
                Assert.Equal(oscillates ? 2 : 0, shapes.Period(1));
            }
            foreach (int side in new[] { 2, 4 })
            {
                var tracker = new LeniaTracker(24, 24);
                var shapes = new LeniaShapes(24, 24);
                for (int t = 0; t < 5; t++)
                {
                    var field = new double[24 * 24];
                    for (int y = 8; y < 12; y++) Array.Fill(field, 1.0, y * 24 + 2, 4);
                    if (t > 0)
                        for (int y = 8; y < 8 + side; y++) Array.Fill(field, 1.0, y * 24 + 15, side);
                    if (t == 1) Array.Fill(field, 1.0, 8 * 24 + 6, 9);
                    var sample = tracker.Measure(field, t, t);
                    shapes.Observe(sample, tracker.Labels);
                }
                Assert.Equal(side == 4 ? 3 : 0, shapes.Matched);
            }
        }

        [Fact]
        public void CrossingAndStressCasesDoNotChangeTheSource()
        {
            foreach (int index in new[] { 3, 6 })
            {
                var world = LeniaCourse.Create(LeniaCourse.Published, index);
                byte[] saved = LeniaExperiment.Write(world);
                var result = LeniaValidation.Crossing(world);
                Assert.Equal(0, result.Initial);
                Assert.Equal(index == 3 ? 19 : (int?)null, result.FirstSustained);
                Assert.Equal(index == 3 ? .16160778606893247 : 0, result.Final, 10);
                Assert.Equal(saved, LeniaExperiment.Write(world));
            }
        }

        [Fact]
        public void IndependentChallengesMatchSharedCsvAndLeaveSearchUntouched()
        {
            var world = LeniaCatalog.Get("chan-d6475252fc81b1c0").CreateWorld(64, 64);
            var recipe = new LeniaSearchRecipe(world, new LeniaSearchOptions(mover: 3, oscillator: 1, replicator: 1),
                size: 1, horizon: 16, warmup: 4, validationSeeds: new uint[] { 17, 731 });
            var search = new LeniaSearch(recipe).Run();
            var saved = LeniaSearchFile.Write(search);
            var candidate = search.Results[0];
            var report = LeniaValidation.Validate(candidate, new[] { 32, 128 });
            Assert.Equal(2, report.Version);
            Assert.Equal("blend-3-1-1", report.Objective);
            var challenges = report.Trials.Where(t => t.Horizon == 128 && t.Arm != "control" && t.Arm != "ancestor").ToArray();
            Assert.Equal(new uint?[] { 732, 733 }, challenges.Where(t => t.Arm == "seed").Select(t => t.Seed));
            Assert.Equal(report.Trials[3].Score, report.AncestorScore);
            Assert.Equal(challenges.Average(t => t.Score), report.Score, 10);
            Assert.Equal(challenges.Min(t => t.Score), report.WorstScore);
            Assert.Equal(challenges.Count(t => t.Survived) / 5.0, report.Survival);
            Assert.Equal(Math.Sqrt(challenges.Average(t => Math.Pow(t.Score - report.Score, 2))), report.ScoreStdDev, 10);
            var expected = File.ReadAllLines(Path.Combine(TestPaths.VectorRoot(), "lenia-validation", "orbium.csv"));
            var actual = report.ToCsv().TrimEnd().Split('\n');
            Assert.Equal(15, actual.Length);
            Assert.Equal(expected.Length, actual.Length);
            Assert.Equal(expected[0], actual[0]);
            for (int i = 1; i < expected.Length; i++)
            {
                var want = expected[i].Split(',');
                var got = actual[i].Split(',');
                Assert.Equal(want.Length, got.Length);
                for (int j = 0; j < want.Length; j++)
                {
                    if (j == 10 || (j >= 15 && j <= 20) || j == 25)
                    {
                        double diff = double.Parse(got[j], CultureInfo.InvariantCulture) - double.Parse(want[j], CultureInfo.InvariantCulture);
                        Assert.True(Math.Abs(diff) < 1e-6, $"Row {i}, column {j} error {diff:R}");
                    }
                    else Assert.Equal(want[j], got[j]);
                }
            }
            Assert.Throws<ArgumentException>(() => LeniaValidation.Validate(candidate, seeds: new uint[] { 17 }));
            Assert.Throws<ArgumentException>(() => LeniaValidation.Validate(candidate, seeds: new uint[] { 42 }));
            Assert.Throws<ArgumentException>(() => LeniaValidation.Validate(candidate, seeds: new uint[] { 5, 5 }));
            Assert.Throws<ArgumentException>(() => LeniaValidation.Validate(candidate, new[] { 4, 4 }));
            Assert.Throws<ArgumentException>(() => LeniaValidation.Validate(candidate, new[] { 5 }));
            Assert.Throws<OperationCanceledException>(() => LeniaValidation.Validate(candidate, cancellationToken: new CancellationToken(true)));
            Assert.Equal(saved, LeniaSearchFile.Write(search));
        }
    }
}
