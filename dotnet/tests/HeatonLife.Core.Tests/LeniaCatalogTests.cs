using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text.Json;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaCatalogTests
    {
        public static IEnumerable<object[]> ChanCases()
        {
            foreach (string folder in Directory.GetDirectories(Path.Combine(TestPaths.VectorRoot(), "lenia-classic")))
            {
                using var doc = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(folder, "params.json")));
                if (doc.RootElement.TryGetProperty("catalog", out var entry))
                    yield return new object[] { Path.GetFileName(folder), entry.GetProperty("code").GetString()! };
            }
        }

        [Theory]
        [MemberData(nameof(ChanCases))]
        public void CatalogDecodesCentersStepsAndResetsToChansFields(string caseName, string code)
        {
            string folder = Path.Combine(TestPaths.VectorRoot(), "lenia-classic", caseName);
            byte[] Read(string file) => File.ReadAllBytes(Path.Combine(folder, file));
            using var doc = JsonDocument.Parse(Read("params.json"));
            var root = doc.RootElement;
            var entry = root.GetProperty("catalog");
            var record = LeniaCatalog.Get(entry.GetProperty("id").GetString()!);
            Assert.Equal(entry.GetProperty("revision").GetString(), LeniaCatalog.Revision);
            Assert.Equal(code, record.Code);
            Assert.Equal(entry.GetProperty("source_index").GetInt32(), record.SourceIndex);
            Assert.Equal(entry.GetProperty("width").GetInt32(), record.Width);
            Assert.Equal(entry.GetProperty("height").GetInt32(), record.Height);
            Assert.Equal(Read(entry.GetProperty("crop").GetString()!), record.Cells.ToArray());
            Assert.True(record.IsSupported);

            var sim = record.CreateWorld();
            Assert.Same(record.Rule, sim.Rule);
            var checkpoints = root.GetProperty("checkpoints");
            Assert.Equal(0, checkpoints[0].GetProperty("step").GetInt32());
            byte[] start = Read(checkpoints[0].GetProperty("file").GetString()!);
            Assert.Equal(start, StateCodec.Save(sim));
            foreach (var checkpoint in checkpoints.EnumerateArray().Skip(1))
            {
                int step = checkpoint.GetProperty("step").GetInt32();
                sim.Step(step - sim.Generation);
                double[] expected = StateCodec.BytesToDoubles(Read(checkpoint.GetProperty("file").GetString()!));
                Assert.Equal(expected.Length, sim.State.Length);
                int worst = 0;
                double max = 0.0;
                for (int i = 0; i < expected.Length; ++i)
                {
                    double diff = Math.Abs(expected[i] - sim.State[i]);
                    if (diff <= max) continue;
                    worst = i;
                    max = diff;
                    if (!double.IsFinite(diff)) break;
                }
                Assert.True(max <= root.GetProperty("epsilon").GetDouble(),
                    $"{code} at {step}, ({worst % sim.Width}, {worst / sim.Width}): " +
                    $"expected {expected[worst]}, got {sim.State[worst]}, max absolute error {max}.");
            }
            sim.Reset();
            Assert.Equal(0, sim.Generation);
            Assert.Equal(start, StateCodec.Save(sim));
        }

        [Fact]
        public void BuiltInsMatchEveryManifestCropAndKeepDuplicates()
        {
            string manifest = Path.Combine(TestPaths.VectorRoot(), "..", "python", "src", "heaton_life", "lenia", "data", "manifest.json");
            using var document = JsonDocument.Parse(File.ReadAllBytes(manifest));
            var root = document.RootElement;
            Assert.Equal(root.GetProperty("revision").GetString(), LeniaCatalog.Revision);
            Assert.Equal(root.GetProperty("sha256").GetString(), LeniaCatalog.Sha256);
            Assert.Contains("Copyright (c) 2018 Bert Chan", LeniaCatalog.LicenseText);
            var entries = LeniaCatalog.BuiltIn;
            Assert.Equal(530, entries.Count);
            Assert.Equal(439, entries.Select(e => e.Code).Distinct().Count());
            Assert.All(entries, item => Assert.True(item.IsSupported));
            int index = 0;
            foreach (var row in root.GetProperty("entries").EnumerateArray())
            {
                var specimen = entries[index++];
                Assert.Equal(row.GetProperty("source_index").GetInt32(), specimen.SourceIndex);
                Assert.Equal(row.GetProperty("id").GetString(), specimen.Id);
                Assert.Equal(row.GetProperty("cells_sha256").GetString(),
                    Convert.ToHexString(SHA256.HashData(specimen.Cells)).ToLowerInvariant());
                Assert.Equal(row.GetProperty("taxonomy").EnumerateArray().Select(item => item.GetString()), specimen.Taxonomy);
            }
            Assert.Equal(entries.Count, index);
            var matches = LeniaCatalog.Search("orbium virtualis");
            Assert.Equal(new[] { 320.0, 1280.0 }, matches.Select(item => item.Rule.T));
            Assert.NotEqual(matches[0].Id, matches[1].Id);
            Assert.Throws<System.Collections.Generic.KeyNotFoundException>(() => LeniaCatalog.Get("O2v"));
        }

        [Fact]
        public void WeightedCatalogRuleKeepsOriginalFractions()
        {
            var record = Assert.Single(LeniaCatalog.Search("3GH2s"));
            Assert.Equal("11/12,11/12,1", record.Rule.WeightText);
            Assert.Equal(new[] { 11.0 / 12, 11.0 / 12, 1 }, record.Rule.Weights);
            var sim = record.CreateWorld();
            Assert.False(sim.Rule.HasExplicitDt);
            Assert.Equal((1, 1), (sim.Rule.KernelId, sim.Rule.GrowthId));
            Assert.Equal(record.Rule.WeightText, sim.Rule.WeightText);
            Assert.Equal(1.0 / record.Rule.T, sim.Dt);
        }

        private const string Parameters = "{\"R\":2,\"T\":10,\"b\":\"1\",\"m\":0.15,\"s\":0.017,\"kn\":2,\"gn\":2}";
        private const string Document = "{\"params\":" + Parameters + ",\"cells\":\"BO.!\"}";

        [Fact]
        public void SingletonsAndChanTokensRetainNativeValues()
        {
            string p = Parameters.Replace("}", ",\"c\":[0,0],\"r\":1,\"h\":1}");
            var specimen = LeniaCatalog.Read("\uFEFF[{\"params\":[" + p + "],\"cells\":[\"BOb.o2$2XpAyO!\"],\"name\":\"Test\"}]");
            Assert.Equal((5, 3), (specimen.Width, specimen.Height));
            Assert.Equal(new byte[] { 2, 15, 0, 0, 255, 0, 0, 0, 0, 0, 24, 24, 25, 255, 0 }, specimen.Cells.ToArray());
            var field = specimen.CreateWorld(8, 8);
            Assert.Equal(2.0 / 255, field.State[2 * 8 + 1]);
            Assert.Equal(1, field.State[2 * 8 + 5]);
            Assert.Throws<ArgumentException>(() => specimen.CreateWorld(4, 8));
            Assert.Throws<ArgumentException>(() => specimen.CreateWorld(int.MaxValue, 256));
            Assert.Throws<ArgumentException>(() => specimen.CreateWorld(4096, 4096));
        }

        [Theory]
        [InlineData("!")]
        [InlineData("0A!")]
        [InlineData("yP!")]
        [InlineData("p!")]
        [InlineData("23!")]
        [InlineData("o!X")]
        [InlineData("o")]
        [InlineData("o%o!")]
        [InlineData("4097A!")]
        [InlineData("4096$o!")]
        [InlineData("4096A1024$b!")]
        [InlineData("9999999999999999999999o!")]
        public void RejectsMalformedOrOversizedCrops(string cells)
        {
            Assert.Throws<FormatException>(() => LeniaCatalog.Read(Document.Replace("BO.!", cells)));
        }

        [Theory]
        [InlineData("\"1\"", "\"1/0\"")]
        [InlineData("\"1\"", "\"1,-2\"")]
        [InlineData("\"1\"", "\"0,0\"")]
        [InlineData("\"1\"", "\"1,,2\"")]
        [InlineData("\"R\":2", "\"R\":2.0")]
        [InlineData("\"T\":10", "\"T\":0")]
        [InlineData("\"s\":0.017", "\"s\":-1")]
        [InlineData("\"m\":0.15", "\"m\":1e9999")]
        [InlineData("\"kn\":2", "\"kn\":2,\"kn\":2")]
        [InlineData("\"gn\":2", "\"gn\":4")]
        [InlineData("\"kn\":2", "\"kn\":2,\"c\":[1,0]")]
        [InlineData("\"kn\":2", "\"kn\":2,\"r\":0.5")]
        [InlineData("\"cells\"", "\"extra\":0,\"cells\"")]
        [InlineData("\"BO.!\"", "[\"X!\",\"o!\"]")]
        public void RefusesAmbiguousOrInvalidMetadata(string original, string invalid)
        {
            Assert.Throws<FormatException>(() => LeniaCatalog.Read(Document.Replace(original, invalid)));
        }

        [Fact]
        public void ImportLimitsAreCheckedBeforeExpansion()
        {
            Assert.Throws<FormatException>(() => LeniaCatalog.Read(new string(' ', LeniaCatalog.MaxInputBytes) + Document));
            Assert.Throws<FormatException>(() => LeniaCatalog.Read(new string('[', 1000) + Document + new string(']', 1000)));
            Assert.Throws<FormatException>(() => LeniaCatalog.Read(Document.Replace("\"1\"", "\"" + string.Concat(Enumerable.Repeat("1,", 64)) + "1\"")));
            Assert.Throws<FormatException>(() => LeniaCatalog.Read("[" + Document + "," + Document + "]"));
        }
    }
}
