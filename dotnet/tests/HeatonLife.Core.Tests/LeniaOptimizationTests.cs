using System;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Conformance tests for spec/lenia-optimization.md.</summary>
    public class LeniaOptimizationTests
    {
        private static LeniaSearchRecipe Recipe(LeniaSearchOptions? options) =>
            new LeniaSearchRecipe(LeniaCatalog.Get("chan-d6475252fc81b1c0").CreateWorld(64, 64),
                options, size: 3, horizon: 12, warmup: 4, interval: 2, rounds: 6, batchSize: 4, mutateCells: true);

        [Theory]
        [InlineData(LeniaSearchMethod.MapElites, "map_elites", 12)]
        [InlineData(LeniaSearchMethod.CmaMe, "cma_me", 11)]
        public void ResumeAndMatchChanAndSearchVectors(LeniaSearchMethod method, string label, int bins)
        {
            var options = new LeniaSearchOptions(method, LeniaDescriptor.Speed, LeniaDescriptor.Mass, 5, true, 3, 2, 1);
            var search = new LeniaSearch(Recipe(options));
            Assert.Throws<ArgumentOutOfRangeException>(() => search.Lineage(0));
            while (search.NextId < 17) Assert.True(search.Advance(2));
            var checkpoint = LeniaSearchFile.Write(search);
            Assert.Equal("HSEARCH3", System.Text.Encoding.ASCII.GetString(checkpoint, 0, 8));
            var restored = LeniaSearchFile.Read(checkpoint);
            Assert.Equal(method, restored.Recipe.Options!.Method);
            Assert.True(checkpoint.SequenceEqual(LeniaSearchFile.Write(restored)));
            search.Run();
            Assert.True(LeniaSearchFile.Write(search).SequenceEqual(LeniaSearchFile.Write(restored.Run(3))));
            Assert.Equal(0, search.Best!.Id);
            Assert.Same(options, search.Best.Nearby().Options);
            Assert.Equal(bins, search.Elites.Count);
            Assert.Equal(search.Elites.Select(search.BinFor).Distinct().Order(), search.Elites.Select(search.BinFor));

            string root = Path.Combine(TestPaths.VectorRoot(), "lenia-optimization");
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
                    var world = seed == 0 ? c.CreateWorld() : c.CreateValidationWorld((uint)seed);
                    byte[] raw = new byte[world.State.Length * sizeof(double)];
                    Buffer.BlockCopy(world.State.ToArray(), 0, raw, 0, raw.Length);
                    Assert.Equal(row[seed == 0 ? 15 : 16], Convert.ToHexStringLower(SHA256.HashData(raw)));
                    world.Step(12);
                    string name = $"{label}/{c.Id}-{seed}.f64";
                    var entry = archive.GetEntry(name)!;
                    Assert.Equal(raw.Length, entry.Length);
                    using var reader = new BinaryReader(entry.Open());
                    double peak = 0;
                    foreach (double v in world.State) peak = Math.Max(peak, Math.Abs(v - reader.ReadDouble()));
                    Assert.True(peak <= 1e-6, $"{name} error {peak:R}");
                }
            }
            Assert.Equal(33, count);
        }

        [Fact]
        public void FixedDefaultGridPreservesLegacySchedule()
        {
            var legacy = new LeniaSearch(Recipe(null)).Run();
            var fixedGrid = new LeniaSearch(Recipe(new LeniaSearchOptions(adaptive: false))).Run();
            for (int i = 0; i < legacy.Results.Count; ++i)
            {
                var r = legacy.Results[i];
                var s = fixedGrid.Results[i];
                Assert.Equal(r.Bin, fixedGrid.BinFor(s));
                Assert.Equal(r.Score, s.Score);
                Assert.Equal(legacy.Lineage(i), fixedGrid.Lineage(i));
            }
        }

        [Fact]
        public void InvalidOptimizerOptionsAreRejected()
        {
            Assert.Throws<ArgumentException>(() => new LeniaSearchOptions(y: LeniaDescriptor.Speed));
            Assert.Throws<ArgumentException>(() => new LeniaSearchOptions(x: (LeniaDescriptor)8));
            Assert.Throws<ArgumentException>(() => new LeniaSearchOptions(oscillator: -1));
            Assert.Throws<ArgumentException>(() => new LeniaSearchOptions(mover: 1001));
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaSearchOptions(bins: 1));
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaSearchOptions(bins: 33));
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaSearchOptions((LeniaSearchMethod)2));
        }
    }
}
