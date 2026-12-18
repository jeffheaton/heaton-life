using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Threading;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Search, reproducibility and behavior checks from spec/lenia-search.md.</summary>
    public class LeniaSearchTests
    {
        [Fact]
        public void OrbiumGridAndFirstOffspringAgreeWithIndependentChanFields()
        {
            var source = LeniaCatalog.Get("chan-5eee3cb8e158551d").CreateWorld();
            var recipe = new LeniaSearchRecipe(source, 3, 12, 4, 2, rounds: 1, batchSize: 3, mutateCells: true);
            Assert.Equal(12, recipe.Total);
            Assert.Equal(24, recipe.Simulations);
            Assert.Equal(288, recipe.Work);
            var search = new LeniaSearch(recipe);
            Assert.Throws<InvalidOperationException>(() => search.At(0, 0));
            search.Run(3);
            Assert.True(search.Complete);
            Assert.False(search.Advance());
            Assert.True(source.State.SequenceEqual(recipe.Initial));
            Assert.Equal(0, source.Generation);
            Assert.True(search.At(1, 1).Rule.Matches(source.Rule));
            Assert.Equal(4, search.Best!.Id);

            string path = Path.Combine(TestPaths.VectorRoot(), "lenia-search", "orbium.csv");
            using var fields = ZipFile.OpenRead(Path.ChangeExtension(path, ".zip"));
            int checkedFields = 0;
            string[] rows = File.ReadAllLines(path);
            Assert.Equal(search.NextId + 1, rows.Length);
            for (int i = 0; i < search.NextId; ++i)
            {
                string[] row = rows[i + 1].Split(',');
                int Integer(int col) => int.Parse(row[col], CultureInfo.InvariantCulture);
                void Check(int col, double value) =>
                    Assert.InRange(Math.Abs(value - double.Parse(row[col], CultureInfo.InvariantCulture)), 0, 1e-6);
                var r = search.Results[i];
                Assert.Equal(Integer(0), r.Id);
                Assert.Equal(Integer(1), r.Candidate.ParentId);
                Assert.Equal(Integer(2), r.Candidate.EditIndex);
                Check(3, r.Candidate.EditValue);
                Assert.Equal(Integer(4), r.Rule.Radius);
                Check(5, r.Rule.Mu);
                Check(6, r.Rule.Sigma);
                Check(7, r.Rule.Dt);
                Check(8, r.Score);
                Check(9, r.Speed);
                Check(10, r.MeanArea);
                Check(11, r.Primary.FinalMass);
                Assert.Equal(Integer(12), r.Primary.FinalArea);
                Assert.Equal(Integer(13), r.Bin);
                Check(14, r.Runs[1].Score);
                Assert.Equal(Math.Min(r.Primary.Score, r.Runs[1].Score), r.Score);
                if (i < recipe.GridCount)
                {
                    Assert.Same(r, search.At(i / 3, i % 3));
                    Assert.True(r.CreateWorld().State.SequenceEqual(recipe.Initial));
                }
                foreach (string trial in new[] { "base", "validation" })
                {
                    var world = trial == "base" ? r.CreateWorld() : r.Candidate.CreateValidationWorld(17);
                    for (int g = recipe.Warmup; g <= recipe.Horizon; g += recipe.Interval)
                    {
                        world.Step(g - world.Generation);
                        string key = $"{r.Id}/{trial}/{g}.f64";
                        var entry = fields.GetEntry(key);
                        Assert.NotNull(entry);
                        Assert.Equal(sizeof(double) * (long)world.State.Length, entry.Length);
                        using var stream = entry.Open();
                        var bytes = new byte[entry.Length];
                        stream.ReadExactly(bytes);
                        double[] expected = StateCodec.BytesToDoubles(bytes);
                        double maxError = 0;
                        for (int j = 0; j < expected.Length; ++j)
                            maxError = Math.Max(maxError, Math.Abs(expected[j] - world.State[j]));
                        Assert.True(maxError <= 1e-6, $"{key}: maximum cell error {maxError:R}");
                        ++checkedFields;
                    }
                }
            }
            Assert.Equal(120, checkedFields);
            var winner = search.Best;
            Assert.Equal(LeniaOutcome.Moving, winner.Outcome());
            Assert.Equal(LeniaOutcome.Stationary, winner.Outcome(100));
            Assert.Throws<ArgumentOutOfRangeException>(() => winner.Outcome(double.NaN));
            Assert.Same(winner, search.Best);
            Assert.Equal(search.Elites.Select(x => x.Bin).Distinct().Order(), search.Elites.Select(x => x.Bin));
            Assert.Contains(search.Elites, e => e.Id == 10);
            Assert.DoesNotContain(search.Elites, e => e.Id == 11);
        }

        [Fact]
        public void EveryClassicCatalogStartAndOneStepSurviveSearchAndReplay()
        {
            Assert.Equal(530, LeniaCatalog.BuiltIn.Count);
            foreach (var entry in LeniaCatalog.BuiltIn)
            {
                var live = entry.CreateWorld();
                var search = new LeniaSearch(new LeniaSearchRecipe(live, 1, 1, 0, 1,
                    validationSeeds: Array.Empty<uint>())).Run();
                var result = Assert.Single(search.Results);
                var replay = Assert.IsType<ClassicLenia>(result.CreateWorld());
                Assert.Equal(entry.Id, replay.Source!.Id);
                Assert.True(live.State.SequenceEqual(replay.State), entry.Id);
                Assert.True(live.Rule.Matches(replay.Rule), entry.Id);
                Assert.Equal(entry.Rule.WeightText, replay.Rule.WeightText);
                replay.Step();
                live.Step();
                Assert.True(live.State.SequenceEqual(replay.State), entry.Id);
                var tracker = new LeniaTracker(live.Width, live.Height);
                Assert.Equal(tracker.Observe(live)!.Mass, result.Primary.FinalMass);
            }
        }

        private static ClassicLenia Multiring()
        {
            var world = new ClassicLenia(32, 32, new LeniaRule(7, 0.15, 0.017, 100, "1/2,0,1", 1, 1));
            world.SeedBlobs(2, 77);
            world.Step(3);
            return world;
        }

        [Fact]
        public void CancellationRetainsCommittedBatchesAndParallelismNeverChangesTheArchive()
        {
            var original = Multiring();
            var recipe = new LeniaSearchRecipe(original, size: 3, horizon: 8, warmup: 0, interval: 1,
                rounds: 5, batchSize: 4, seed: uint.MaxValue, mutateCells: true);
            original.SetCell(0, 0, 0.785);
            Assert.NotEqual(original.State[0], recipe.Initial[0]);
            using var cancel = new CancellationTokenSource();
            var seen = new List<int>();
            var paused = new LeniaSearch(recipe).Run(3, cancel.Token, s =>
            {
                seen.Add(s.NextId);
                if (s.NextId >= 13) cancel.Cancel();
            });
            Assert.Equal(new[] { 4, 8, 9, 13 }, seen);
            Assert.False(paused.Complete);
            Assert.False(paused.Advance(2, cancel.Token));
            Assert.Equal(13, paused.Results.Count);
            Assert.Throws<ArgumentException>(() => LeniaSearch.Restore(recipe, 12, _ => throw new Exception()));
            var resumed = LeniaSearch.Restore(recipe, 13, c => paused.Results[c.Id].Runs.ToArray()).Run(2);
            var baseline = new LeniaSearch(recipe).Run();
            Assert.Equal(baseline.Best!.Id, resumed.Best!.Id);
            Assert.Equal(baseline.Elites.Select(r => r.Id), resumed.Elites.Select(r => r.Id));
            Assert.NotEmpty(baseline.Elites);
            foreach (var a in baseline.Results)
            {
                var b = resumed.Results[a.Id];
                Assert.Equal(a.Score, b.Score);
                Assert.Equal(a.Candidate.ParentId, b.Candidate.ParentId);
                Assert.True(a.Rule.Matches(b.Rule));
                Assert.Equal(recipe.Rule.KernelId, a.Rule.KernelId);
                Assert.Equal(recipe.Rule.GrowthId, a.Rule.GrowthId);
                Assert.InRange(a.Rule.Radius, 5, 9);
                Assert.InRange(a.Rule.Dt, 0.005, 0.02);
                Assert.InRange(a.Rule.Mu, recipe.MuMin, recipe.MuMax);
                Assert.InRange(a.Rule.Sigma, recipe.SigmaMin, recipe.SigmaMax);
                Assert.All(a.Rule.Weights, weight => Assert.InRange(weight, 0, 2));
                var start = a.CreateWorld();
                Assert.Equal(3, start.Generation);
                Assert.Equal(77u, start.Seed);
                Assert.True(start.State.SequenceEqual(b.CreateWorld().State));
                if (a.Id < 9) continue;
                var c = a.Candidate;
                Assert.True(c.ParentId < a.Id);
                if ((a.Id - 9) % 4 == 0) Assert.Equal(-1, c.ParentId);
                else Assert.True(c.ParentId >= 0);
                var expected = c.ParentId < 0 ? recipe.Initial.ToArray() : baseline.Results[c.ParentId].CreateWorld().State.ToArray();
                Assert.True(expected[c.EditIndex] > 0);
                expected[c.EditIndex] = c.EditValue;
                Assert.True(start.State.SequenceEqual(expected));
                start.Step(recipe.Horizon);
                Assert.Equal(a.Primary.FinalMass, new LeniaTracker(32, 32).Observe(start)!.Mass);
                var heldOut = c.CreateValidationWorld(17);
                heldOut.Step(recipe.Horizon);
                Assert.Equal(a.Runs[1].FinalMass, new LeniaTracker(32, 32).Observe(heldOut)!.Mass);
                start.Reset();
                Assert.True(start.State.SequenceEqual(expected));
                var pair = a.Compare();
                Assert.True(pair.A.State.SequenceEqual(expected));
                Assert.True(pair.B.State.SequenceEqual(expected));
                Assert.True(pair.A.Rule.Matches(recipe.Rule));
                Assert.True(pair.B.Rule.Matches(a.Rule));
                var nearby = a.Nearby();
                Assert.True(nearby.Initial.SequenceEqual(expected));
                Assert.Equal((recipe.MuMax - recipe.MuMin) / 2, nearby.MuMax - nearby.MuMin, 12);
                Assert.True(nearby.Rule.Matches(a.Rule));
            }
            Assert.Contains(baseline.Results, x => !x.Rule.Weights.SequenceEqual(recipe.Rule.Weights));
        }

        [Fact]
        public void BadRecipesAreRejectedBeforeAnyWork()
        {
            var world = Multiring();
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaSearchRecipe(world, 2));
            Assert.Throws<ArgumentException>(() => new LeniaSearchRecipe(world, interval: 3));
            Assert.Throws<ArgumentException>(() => new LeniaSearchRecipe(world, muMin: 0.3, muMax: 0.2));
            Assert.Throws<ArgumentException>(() => new LeniaSearchRecipe(world, sigmaMin: 0));
            Assert.Throws<ArgumentException>(() => new LeniaSearchRecipe(world, validationSeeds: new uint[] { 3, 3 }));
            Assert.Throws<ArgumentException>(() => new LeniaSearchRecipe(world, size: 1, rounds: 9999,
                batchSize: 10, validationSeeds: Enumerable.Range(1, 10).Select(i => (uint)i).ToArray()));
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaSearchRecipe(world, rounds: int.MaxValue));
            var search = new LeniaSearch(new LeniaSearchRecipe(world));
            Assert.Equal(162, search.Recipe.Simulations);
            Assert.Throws<ArgumentOutOfRangeException>(() => search.Advance(0));
            Assert.Throws<ArgumentOutOfRangeException>(() => search.At(-1, 0));
            world.SetState(world.State, int.MaxValue);
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaSearchRecipe(world));
        }

        [Fact]
        public void ExtinctionAndUniformGrowthDoNotBecomeElites()
        {
            foreach (double value in new[] { 0.0, 1.0 })
            {
                var field = Enumerable.Repeat(value, 32 * 32).ToArray();
                var world = new ClassicLenia(32, 32, LeniaRule.FromDt(7, 0.15, 0.017, 0.01), field);
                var recipe = new LeniaSearchRecipe(world, 3, 2, 0, 1, rounds: 1, batchSize: 2,
                    validationSeeds: Array.Empty<uint>());
                var search = new LeniaSearch(recipe).Run(2);
                Assert.Empty(search.Elites);
                Assert.Equal(0, search.Best!.Id);
                Assert.All(search.Results, r =>
                {
                    Assert.Equal(0, r.Score);
                    Assert.True(r.Primary.Uniform);
                    Assert.Equal(value == 0 ? LeniaOutcome.Extinct : LeniaOutcome.Expanded, r.Outcome());
                });
                Assert.Equal(-1, search.Results[9].Candidate.ParentId);
                Assert.Equal(4, search.Results[10].Candidate.ParentId);
            }
        }

        [Fact]
        public void TiedScoresKeepTheEarliestIdAndResultsAreIndependentOfControllerEdits()
        {
            var world = Multiring();
            var recipe = new LeniaSearchRecipe(world, 3, 3, 0, 1, muMin: world.Mu, muMax: world.Mu,
                sigmaMin: world.Sigma, sigmaMax: world.Sigma, validationSeeds: Array.Empty<uint>());
            var search = new LeniaSearch(recipe).Run(3);
            Assert.Equal(0, Assert.Single(search.Elites).Id);
            var first = search.Best!;
            Assert.Equal(0, first.Id);
            Assert.All(search.Results, r => Assert.Equal(first.Score, r.Score));
            var editable = first.CreateWorld();
            editable.SetCell(0, 0, 1);
            editable.SetStart();
            Assert.True(first.CreateWorld().State.SequenceEqual(world.State));
            Assert.Throws<ArgumentException>(() => LeniaSearch.Restore(recipe, 8, _ => Array.Empty<LeniaEvidence>()));
        }

        [Fact]
        public void ObjectiveNeedsSustainedDisplacementRepeatMotionOrVerifiedDescendants()
        {
            static double Fitness(LeniaObjective goal, double direction = 1, double period = 2, bool split = false) =>
                LeniaEvidence.Fitness(goal, 10, direction, 1, period, 9, 10, 0.8, false, false, false, split);
            Assert.Equal(0.8, Fitness(LeniaObjective.Mover));
            Assert.Equal(0.2, Fitness(LeniaObjective.Mover, direction: 0));
            Assert.Equal(0.2, Fitness(LeniaObjective.Oscillator, period: 0));
            Assert.Equal(0.8, Fitness(LeniaObjective.Oscillator));
            Assert.Equal(0.2, Fitness(LeniaObjective.Replicator));
            Assert.Equal(0.8, Fitness(LeniaObjective.Replicator, split: true));
        }

        [Fact]
        public void ThreeRecentCyclesMustRepeatWithoutDriftOrNumericalNoise()
        {
            static bool Repeat(int lag, params double[] values) =>
                LeniaEvaluator.Repeats(values.Select((v, i) => (v, (double)i)).ToArray(), lag);
            Assert.True(Repeat(2, 9, 2, 1, 2, 1.1, 2, 1));
            Assert.False(Repeat(1, 1, 2, 1, 2, 1, 2));
            Assert.False(Repeat(2, 1, 2, 1, 2));
            Assert.False(Repeat(2, 1, 2, 1.5, 2.5, 2, 3));
            Assert.False(Repeat(2, 10, 10.0000001, 10, 10.0000001, 10, 10.0000001));
            Assert.False(Repeat(2, 1, 2, 1, 2, 1, 1));
        }

        [Fact]
        public void ReplicationRequiresARealSplitWithStableSeparatedIdsToTheEnd()
        {
            static bool Check(int distance, bool connected, int frames, bool replaceLast)
            {
                const int width = 32, height = 16;
                var split = new LeniaEvaluator.SplitCheck(width, height, 10);
                var tracker = new LeniaTracker(width, height);
                for (int i = 0; i <= frames; i++)
                {
                    double[] field = new double[width * height];
                    int x = i == frames && replaceLast ? distance + 4 : distance;
                    for (int j = 0; j < 4; j++) field[j * width] = field[j * width + x] = 1;
                    if (connected && i == 0) Array.Fill(field, 1.0, 0, distance + 1);
                    var sample = tracker.Measure(field, i, i);
                    split.Observe(sample, tracker.Labels);
                }
                return split.Verified;
            }
            Assert.True(Check(8, true, 3, false));
            Assert.False(Check(8, false, 3, false));
            Assert.False(Check(8, true, 2, false));
            Assert.False(Check(8, true, 4, true));
            Assert.False(Check(29, true, 3, false)); // Three cells apart across the seam.
        }
    }
}
