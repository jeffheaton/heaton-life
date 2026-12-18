using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaInterchangeTests
    {
        private const string Record = "{\"params\":{\"R\":2,\"T\":10,\"b\":\"1\",\"m\":0.15,\"s\":0.017,\"kn\":2,\"gn\":2},\"cells\":\"BO.!\"}";
        private const string Heading = "{\"code\":\">1\",\"name\":\"Group\",\"cname\":\"外核綱\"}";

        private static string ArrayOf(params string[] rows) => "[" + string.Join(",", rows) + "]";

        private static void SameSpecimen(LeniaSpecimen expected, LeniaSpecimen actual)
        {
            Assert.Equal((expected.Id, expected.Code, expected.Name, expected.CName),
                (actual.Id, actual.Code, actual.Name, actual.CName));
            Assert.Equal((expected.Width, expected.Height), (actual.Width, actual.Height));
            Assert.True(actual.Cells.SequenceEqual(expected.Cells), expected.Id);
            var a = expected.Rule;
            var b = actual.Rule;
            Assert.Equal((a.Radius, a.T, a.Mu, a.Sigma, a.WeightText, a.KernelId, a.GrowthId),
                (b.Radius, b.T, b.Mu, b.Sigma, b.WeightText, b.KernelId, b.GrowthId));
        }

        [Fact]
        public void CompleteChanFileRoundTripsByIdInBothFormats()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "..", "python", "src", "heaton_life", "lenia", "data", "animals.json");
            string source = File.ReadAllText(path);
            var imported = LeniaCatalog.ReadMany(source);
            Assert.Equal(530, imported.Entries.Count);
            Assert.Equal(18, imported.SkippedCount);
            var exported = LeniaCatalog.WriteMany(imported.Entries);
            var reread = LeniaCatalog.ReadMany(exported);
            Assert.Equal(0, reread.SkippedCount);
            Assert.Equal(530, reread.Entries.Count);
            using var original = JsonDocument.Parse(source);
            using var emitted = JsonDocument.Parse(exported);
            Assert.Equal(594, emitted.RootElement.GetArrayLength());
            for (int i = 0; i < 594; ++i)
            {
                var row = original.RootElement[i];
                if (!row.GetProperty("code").GetString()!.StartsWith(">")) continue;
                foreach (string key in new[] { "code", "name", "cname" })
                    Assert.Equal(row.GetProperty(key).GetString(), emitted.RootElement[i].GetProperty(key).GetString());
            }
            foreach (var item in LeniaCatalog.BuiltIn)
            {
                var record = imported.Get(item.Id);
                Assert.Equal(item.SourceIndex, record.SourceIndex);
                SameSpecimen(item, record);
                var copy = reread.Get(item.Id);
                SameSpecimen(item, copy);
                Assert.Equal(item.SourceIndex, copy.SourceIndex);
                Assert.Equal(item.Taxonomy, copy.Taxonomy);
                Assert.Equal(item.TaxonomyCNames, copy.TaxonomyCNames);
                SameSpecimen(item, LeniaCatalog.Read(LeniaCatalog.Write(record)));
            }
        }

        [Fact]
        public void MatchingUsesAllMetadataAndNumericRuleButNeverFilePosition()
        {
            var first = LeniaCatalog.BuiltIn[0];
            string source = LeniaCatalog.Write(first);
            Assert.Equal(first.Id, LeniaCatalog.Read(source.Replace("\"1\"", "\"2/2\"")).Id);
            Assert.Empty(LeniaCatalog.Read(source.Replace("O2u", "mine")).Id);
            Assert.Empty(LeniaCatalog.Read(source.Replace(first.CName, "")).Id);
            Assert.Empty(LeniaCatalog.Read(source.Replace("\"T\":10", "\"T\":20")).Id);
            Assert.Empty(LeniaCatalog.Read(source.Replace("\"1\"", "\"1,0\"")).Id);
            var pair = LeniaCatalog.Search("Orbium virtualis");
            var reordered = LeniaCatalog.ReadMany(LeniaCatalog.WriteMany(pair.Reverse()));
            Assert.Equal(pair[1].Id, reordered.Entries[0].Id);
            Assert.Equal(pair[0].Id, reordered.Entries[1].Id);
            Assert.Equal(2, reordered.Search("o2V").Count);
            Assert.Throws<KeyNotFoundException>(() => reordered.Get("O2v"));
            Assert.Throws<KeyNotFoundException>(() => reordered.Get(pair[0].Id.ToUpperInvariant()));
            var all = LeniaCatalog.ReadMany(ArrayOf(source, Record, source, Record));
            Assert.Equal(2, all.Get(first.Id + "-2").SourceIndex);
            Assert.Equal(1, all.Get("local-8122b638d4b0e94a").SourceIndex);
            Assert.Equal(3, all.Get("local-8122b638d4b0e94a-2").SourceIndex);
            Assert.Equal(all.Entries.Select(x => x.Id), LeniaCatalog.ReadMany(LeniaCatalog.WriteMany(all.Entries)).Entries.Select(x => x.Id));
            Assert.Equal("local-8122b638d4b0e94a", LeniaCatalog.ReadMany(Record).Entries[0].Id);
            Assert.Equal("", LeniaCatalog.Read(Record).Id);
        }

        [Fact]
        public void SubsetsCanReturnToAParentHeadingAndPreserveUnicode()
        {
            var rows = LeniaCatalog.ReadMany(ArrayOf(Heading, Record, Heading.Replace(">1", ">2"), Record));
            Assert.Equal(2, rows.Search("外核綱").Count);
            var reversed = LeniaCatalog.ReadMany(LeniaCatalog.WriteMany(rows.Entries.Reverse()));
            Assert.Equal(2, reversed.Entries[0].Taxonomy.Count);
            Assert.Single(reversed.Entries[1].Taxonomy);
            Assert.Throws<FormatException>(() => LeniaCatalog.WriteMany(new[] { rows.Entries[0], LeniaCatalog.Read(Record) }));
            var raw = new LeniaSpecimen(rows.Entries[0].Rule, "BOb.o2$2XpAyO$!", "🧪", "a\\\"\n\t", "\u0000測試");
            var copy = LeniaCatalog.Read(LeniaCatalog.Write(raw));
            SameSpecimen(raw, copy);
            Assert.Equal("BO2.yO$5.$2XpAyO.$5.!", copy.EncodeCells());
        }

        [Fact]
        public void WorldExportPreservesBoundsAll256SamplesAndRoundToEvenTies()
        {
            var world = new ClassicLenia(256, 8, 2);
            var state = new double[256 * 8];
            for (int value = 0; value < 256; ++value) state[value] = value / 255.0;
            for (int i = 0; i < 4; ++i) state[3 * 256 + 5 + i] = (i + 0.5) / 255.0;
            world.SetState(state);
            var full = LeniaCatalog.Read(LeniaCatalog.WriteWorld(world));
            Assert.Equal((256, 8), (full.Width, full.Height));
            Assert.Equal(Enumerable.Range(0, 256).Select(i => (byte)i), full.Cells.Slice(0, 256).ToArray());
            var selected = LeniaCatalog.Read(LeniaCatalog.WriteWorld(world, "test", "X", "球", (5, 3, 4, 1)));
            Assert.Equal(("test", "X", "球"), (selected.Code, selected.Name, selected.CName));
            Assert.Equal(new byte[] { 0, 2, 2, 4 }, selected.Cells.ToArray());
            Assert.True(world.State.SequenceEqual(state));
            Assert.Throws<ArgumentOutOfRangeException>(() => LeniaCatalog.WriteWorld(world, crop: (int.MaxValue, 0, 1, 1)));
            foreach (double invalid in new[] { double.NaN, double.PositiveInfinity, -0.01, 1.01 })
            {
                world.SetCell(1, 1, invalid);
                Assert.Throws<FormatException>(() => LeniaCatalog.WriteWorld(world));
            }
            Assert.Throws<FormatException>(() => LeniaCatalog.WriteWorld(new ClassicLenia(8, 8, 2, dt: 0.11)));
        }

        [Fact]
        public void NativeCropOfUneditedWorldRecoversItsIdAndRule()
        {
            var specimen = Assert.Single(LeniaCatalog.Search("3GH2s"));
            var world = specimen.CreateWorld();
            var crop = ((world.Width - specimen.Width) / 2, (world.Height - specimen.Height) / 2, specimen.Width, specimen.Height);
            string json = LeniaCatalog.WriteWorld(world, specimen.Code, specimen.Name, specimen.CName, crop);
            SameSpecimen(specimen, LeniaCatalog.Read(json));
        }

        [Fact]
        public void ErrorsReferToTheSourceRowIncludingHeadings()
        {
            var error = Assert.Throws<FormatException>(() => LeniaCatalog.ReadMany(ArrayOf(Heading, Record, Record.Replace("BO.!", "yP!"))));
            Assert.Contains("row 2", error.Message);
            Assert.Contains("cells", error.Message);
            foreach (string invalid in new[] {
                "[]", Heading, ArrayOf(Record, "{}"), ArrayOf(Heading.Replace(">1", ">01"), Record),
                ArrayOf(Heading.Replace(">1", ">2"), Record), ArrayOf(Heading.Replace("Group", "SmoothLife"), Record),
                Record.Replace("{\"params\"", "{\"code\":\">1\",\"params\""), Record.Replace("BO.!", "\\uD800")
            })
                Assert.Throws<FormatException>(() => LeniaCatalog.ReadMany(invalid));
            Assert.Equal(530, LeniaCatalog.BuiltInCollection.Entries.Count);
        }

        [Fact]
        public void BulkLimitsAndCancellationApplyBothWays()
        {
            string huge = Record.Replace("BO.!", "4096A1023$!");
            Assert.Throws<FormatException>(() => LeniaCatalog.ReadMany(ArrayOf(huge, huge, huge, huge, Record)));
            Assert.Throws<FormatException>(() => LeniaCatalog.ReadMany(ArrayOf(Enumerable.Repeat(Heading, 4096).Append(Record).ToArray())));
            Assert.Throws<FormatException>(() => LeniaCatalog.WriteMany(Enumerable.Repeat(LeniaCatalog.Read(huge), 5)));
            Assert.Throws<FormatException>(() => LeniaCatalog.WriteMany(Enumerable.Repeat(LeniaCatalog.Read(Record), 4097)));
            Assert.Throws<FormatException>(() => LeniaCatalog.WriteMany(Array.Empty<LeniaSpecimen>()));
            var oversized = new LeniaSpecimen(LeniaCatalog.BuiltIn[0].Rule, "A!", name: new string('球', 1500000));
            Assert.Throws<FormatException>(() => LeniaCatalog.Write(oversized));
            using var source = new CancellationTokenSource();
            source.Cancel();
            Assert.Throws<OperationCanceledException>(() => LeniaCatalog.ReadMany(Record, source.Token));
            Assert.Throws<OperationCanceledException>(() => LeniaCatalog.WriteMany(LeniaCatalog.BuiltIn, source.Token));
        }
    }
}
