using System;
using System.IO;
using System.IO.Compression;
using System.Threading;
using System.Threading.Tasks;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Optimization invariants of spec/lenia-search.md and spec/lenia-flow.md.</summary>
    public class LeniaThroughputTests
    {
        [Fact]
        public void BudgetLimitsConcurrentScratchWithoutChangingTheBatch()
        {
            var world = new ClassicLenia(41, 34);
            world.Step(4);
            var recipe = new LeniaSearchRecipe(world, 3, 8, 4, 2, rounds: 2, batchSize: 7,
                mutateCells: true, validationSeeds: new uint[] { 17, 45 });
            long each = recipe.WorkerBytes;
            Assert.Equal(8L * 41 * 34 * 34, each);
            Assert.Equal(2, recipe.WorkerLimit(256, 3 * each - 1));
            Assert.Equal(1, recipe.WorkerLimit(1, long.MaxValue));
            Assert.Equal(7, recipe.WorkerLimit(256, long.MaxValue));
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaSearch(recipe, each - 1));
            Assert.Throws<ArgumentOutOfRangeException>(() => recipe.WorkerLimit(0));
            Assert.Throws<ArgumentOutOfRangeException>(() => recipe.WorkerLimit(257));

            var one = new LeniaSearch(recipe, each).Run(256);
            var partial = new LeniaSearch(recipe, each * 2);
            Assert.True(partial.Advance(32));
            Assert.Equal(recipe.BatchSize, partial.NextId);
            using var cancel = new CancellationTokenSource();
            cancel.Cancel();
            Assert.False(partial.Advance(32, cancel.Token));
            var resumed = LeniaSearchFile.Read(LeniaSearchFile.Write(partial));
            resumed.Run(recipe.WorkerLimit(128, 2 * each));
            Assert.Equal(LeniaSearchFile.Write(one), LeniaSearchFile.Write(resumed));
            Assert.True(recipe.Initial.SequenceEqual(world.State));
            foreach (var result in one.Results)
            {
                var replay = result.CreateWorld();
                replay.Step(recipe.Horizon);
                double sum = 0;
                foreach (double v in replay.State) sum += v;
                Assert.Equal(result.Primary.FinalMass, sum);
            }
        }

        [Fact]
        public void DefaultLimitAccountsForPlanesAndFlowScratch()
        {
            var expanded = LeniaExpanded.Example(3);
            var search = new LeniaSearchRecipe(expanded, batchSize: 256);
            Assert.Equal(8L * expanded.Width * expanded.Height * (24 + 8 * 3 + 2 * 9), search.WorkerBytes);
            Assert.Equal((512L << 20) / search.WorkerBytes, search.WorkerLimit(256));
            Assert.Equal(8L * 64 * 64 * 50, new LeniaSearchRecipe(new FlowLenia(64, 64)).WorkerBytes);
        }

        [Fact]
        public void VelocityPreviewUsesTheSameFieldsWithoutAllocatingOrAdvancing()
        {
            using var archive = ZipFile.OpenRead(Path.Combine(TestPaths.VectorRoot(),
                "lenia-flow-environments", "plantec-fields.zip"));
            var entry = archive.GetEntry("embedded.hlenia")!;
            using var reader = new BinaryReader(entry.Open());
            var coupled = (FlowLenia)LeniaExperiment.Read(reader.ReadBytes(checked((int)entry.Length))).World;
            foreach (var w in new[] { new FlowLenia(61, 53), FlowLenia.Example(), coupled })
            {
                w.Step();
                int n = w.Width * w.Height;
                var x = new double[n];
                var y = new double[n];
                var before = LeniaExperiment.Write(w);
                var expected = new LeniaDiagnostics(w.Width, w.Height, flow: true, channels: w.Channels);
                w.Preview(expected);
                for (int c = 0; c < w.Channels; c++)
                {
                    w.PreviewVelocity(x, y, c);
                    Assert.True(expected.VelocityX.AsSpan(c * n, n).SequenceEqual(x));
                    Assert.True(expected.VelocityY.AsSpan(c * n, n).SequenceEqual(y));
                }
                Assert.Equal(0, Allocations.Least(() => w.PreviewVelocity(x, y)));
                Assert.Throws<ArgumentException>(() => w.PreviewVelocity(x, x));
                Assert.Throws<ArgumentOutOfRangeException>(() => w.PreviewVelocity(x, y, w.Channels));
                Assert.Equal(before, LeniaExperiment.Write(w));
                w.Step();
                Assert.True(w.State.SequenceEqual(expected.Next));
            }
        }

        [Fact]
        public void ConcurrentFirstPlacementSharesOnlyTheImmutableCrop()
        {
            var source = new LeniaSpecimen(LeniaRule.FromDt(3, 0.15, 0.02, 0.1), "3o$2.o!");
            var results = new byte[8][];
            Parallel.For(0, results.Length, i =>
            {
                var world = source.CreateWorld(17, 16);
                world.SetCell(0, 0, 0.125 * i);
                world.Step();
                results[i] = source.Cells.ToArray();
            });
            byte[] expected = { 255, 255, 255, 0, 0, 255 };
            Assert.All(results, cells => Assert.Equal(expected, cells));
            Assert.Throws<FormatException>(() => new LeniaSpecimen(source.Rule, "3o$0o!"));
        }
    }
}
