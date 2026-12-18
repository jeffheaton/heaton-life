using System;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Threading;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Conformance tests for spec/lenia-volume-search.md.</summary>
    public class LeniaVolumeEvaluationTests
    {
        private static LeniaSearchRecipe Recipe(LeniaSearchOptions? options) =>
            new LeniaSearchRecipe(LeniaVolumeCatalog.Get("chan3d-003").CreateWorld(32, 32, 32),
                options, size: 3, horizon: 6, warmup: 0, interval: 1, rounds: 2, batchSize: 3, mutateCells: true);

        [Theory]
        [InlineData(LeniaSearchMethod.MapElites, "map_elites", 3, 10)]
        [InlineData(LeniaSearchMethod.CmaMe, "cma_me", 14, 14)]
        public void ResumeAndMatchChanAndSearchVectors(LeniaSearchMethod method, string label, int winner, int bins)
        {
            var options = new LeniaSearchOptions(method, LeniaDescriptor.Speed, LeniaDescriptor.Mass, 5, true, 3, 2, 1);
            var search = new LeniaSearch(Recipe(options));
            Assert.Throws<ArgumentOutOfRangeException>(() => search.Lineage(0));
            while (search.NextId < 12) Assert.True(search.Advance(2));
            var checkpoint = LeniaSearchFile.Write(search);
            Assert.Equal("HSEARCH4", System.Text.Encoding.ASCII.GetString(checkpoint, 0, 8));
            var restored = LeniaSearchFile.Read(checkpoint);
            Assert.Equal(method, restored.Recipe.Options!.Method);
            Assert.True(checkpoint.SequenceEqual(LeniaSearchFile.Write(restored)));
            search.Run();
            Assert.True(LeniaSearchFile.Write(search).SequenceEqual(LeniaSearchFile.Write(restored.Run(3))));
            Assert.Equal(winner, search.Best!.Id);
            Assert.Same(options, search.Best.Nearby().Options);
            Assert.Equal(bins, search.Elites.Count);
            Assert.Equal(search.Elites.Select(search.BinFor).Distinct().Order(), search.Elites.Select(search.BinFor));

            string root = Path.Combine(TestPaths.VectorRoot(), "lenia-volume-search");
            using var archive = ZipFile.OpenRead(Path.Combine(root, "chan.zip"));
            int count = 0;
            foreach (string line in File.ReadLines(Path.Combine(root, "search.csv")).Skip(1))
            {
                var row = line.Split(',');
                if (row[0] != label) continue;
                int I(int index) => int.Parse(row[index], CultureInfo.InvariantCulture);
                double Real(int index) => double.Parse(row[index], CultureInfo.InvariantCulture);
                var r = search.Results[count++];
                var c = r.Candidate;
                Assert.Equal(I(1), r.Id);
                Assert.Equal(I(2), c.ParentId);
                Assert.Equal(I(3), c.EditIndex);
                Assert.Equal(Real(4), c.EditValue);
                Assert.Equal(I(5), c.Rule.Radius);
                Assert.Equal(Real(6), c.Rule.Mu);
                Assert.Equal(Real(7), c.Rule.Sigma);
                Assert.Equal(Real(8), c.Rule.Dt);
                Assert.Equal(I(9), search.BinFor(r));
                Assert.Equal(I(10) != 0, search.Elites.Contains(r));
                var parent = c.ParentId < 0 ? Array.Empty<int>() : search.Lineage(c.ParentId);
                Assert.Equal(parent.Append(c.Id), search.Lineage(c.Id));
                var (m, o, p) = r.ObjectiveScores;
                Assert.InRange(Math.Abs(m - Real(11)), 0, 1e-6);
                Assert.InRange(Math.Abs(o - Real(12)), 0, 1e-6);
                Assert.InRange(Math.Abs(p - Real(13)), 0, 1e-6);
                Assert.InRange(Math.Abs(r.Score - Real(14)), 0, 1e-6);
                Assert.Equal((3 * m + 2 * o + p) / 6, r.Score);

                foreach (int seed in new[] { 0, 17 })
                {
                    var world = seed == 0 ? c.CreateVolume() : c.CreateValidationVolume((uint)seed);
                    byte[] raw = new byte[world.State.Length * sizeof(double)];
                    Buffer.BlockCopy(world.State.ToArray(), 0, raw, 0, raw.Length);
                    Assert.Equal(row[seed == 0 ? 15 : 16], Convert.ToHexStringLower(SHA256.HashData(raw)));
                    world.Step(6);
                    string name = $"{label}/{c.Id}-{seed}.f64";
                    var entry = archive.GetEntry(name)!;
                    Assert.Equal(raw.Length, entry.Length);
                    using var reader = new BinaryReader(entry.Open());
                    double peak = 0;
                    foreach (double v in world.State) peak = Math.Max(peak, Math.Abs(v - reader.ReadDouble()));
                    Assert.True(peak <= 1e-6, $"{name} error {peak:R}");
                }
            }
            Assert.Equal(15, count);
            if (method == LeniaSearchMethod.MapElites) CheckChallenges(search);
        }

        private static void CheckChallenges(LeniaSearch search)
        {
            var saved = LeniaSearchFile.Write(search);
            var candidate = search.Results[4];
            var report = LeniaValidation.Validate(candidate, new[] { 4, 8 }, cadence: 1);
            var expected = File.ReadAllLines(Path.Combine(TestPaths.VectorRoot(), "lenia-volume-search", "challenge.csv"));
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
            Assert.Throws<OperationCanceledException>(() => LeniaValidation.Validate(candidate, cancellationToken: new CancellationToken(true)));
            Assert.Equal(saved, LeniaSearchFile.Write(search));
        }

        [Fact]
        public void VolumeSeamsConnectAndUnwrapThroughAllThreeAxes()
        {
            var trace = new LeniaVolumeEvaluation(8, 10, 12);
            var field = new double[960];
            field[0] = field[^1] = 1;
            var first = trace.Observe(field, 0);
            Assert.Equal(2, first.Area);
            Assert.Single(first.Components);
            Array.Clear(field);
            field[(1 * 10 + 2) * 8] = field[(2 * 10 + 3) * 8 + 1] = 1;
            trace.Observe(field, 1);
            Assert.Equal(Math.Sqrt(14), trace.Distance, 9);
            Assert.Equal(1.0, trace.Direction, 9);
            Array.Clear(field);
            field[(1 * 10 + 5) * 8 + 3] = field[(7 * 10 + 5) * 8 + 3] = 1;
            Assert.Equal(2, trace.Observe(field, 2).Components.Count);
            Assert.Equal(0, trace.Distance);
        }

        [Fact]
        public void ShapePeriodAndSplitsResolveOverlappingProjections()
        {
            var trace = new LeniaVolumeEvaluation(8, 10, 16);
            var shapes = new LeniaShapes(8, 10, 16);
            var field = new double[16 * 10 * 8];
            void Slice(int z)
            {
                for (int y = 3; y < 5; y++)
                    for (int x = 3; x < 5; x++)
                        field[(z % 16 * 10 + y) * 8 + x] = 1;
            }
            for (int t = 0; t < 12; t++)
            {
                Array.Clear(field);
                Slice(t + 2);
                Slice(t + 3 + t % 2);
                shapes.Observe(trace.Observe(field, t), trace.Labels);
            }
            Assert.Equal(2, shapes.Period(1));
            trace = new LeniaVolumeEvaluation(8, 10, 16);
            shapes = new LeniaShapes(8, 10, 16);
            var split = new LeniaEvaluator.SplitCheck(8, 10, 4, 16);
            for (int t = 0; t < 5; t++)
            {
                Array.Clear(field);
                Slice(1);
                Slice(2);
                if (t > 0)
                {
                    Slice(9);
                    Slice(10);
                }
                if (t == 1)
                    for (int z = 3; z < 9; z++) field[(z * 10 + 3) * 8 + 3] = 1;
                var sample = trace.Observe(field, t);
                shapes.Observe(sample, trace.Labels);
                split.Observe(sample, trace.Labels);
            }
            Assert.True(split.Verified);
            Assert.Equal(3, shapes.Matched);
        }
    }
}
