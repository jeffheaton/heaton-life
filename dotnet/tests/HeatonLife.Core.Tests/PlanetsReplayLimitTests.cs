using System;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsReplayLimitTests
    {
        private static JsonElement Case()
        {
            var path = Path.Combine(TestPaths.VectorRoot(), "planets", "replay-limits", "params.json");
            using var file = JsonDocument.Parse(File.ReadAllBytes(path));
            return file.RootElement.Clone();
        }

        private static string Recipe()
        {
            var spec = Case();
            var session = PlanetsSession.Create(spec.GetProperty("starter").GetString()!, spec.GetProperty("seed").GetInt32());
            session.AdvanceTo(spec.GetProperty("age_years").GetInt64());
            using var output = new MemoryStream();
            session.Save(output);
            return Encoding.UTF8.GetString(output.ToArray());
        }

        private sealed class ShortReads : MemoryStream
        {
            internal ShortReads(string text) : base(Encoding.UTF8.GetBytes(text)) { }
            public override bool CanSeek => false;
            public override int Read(byte[] buffer, int offset, int count) =>
                base.Read(buffer, offset, Math.Min(count, 3));
        }

        [Theory]
        [InlineData("{\"extra\":[true,false,null,2.5e-2,{}],\"format\":\"heaton-planets-replay/1\"}", false, true)]
        [InlineData("{\"for\\u006Dat\":\"heaton-formation-replay/1\"}", false, true)]
        [InlineData("{\"schema\":\"heaton-planet/1\"}", true, true)]
        [InlineData("{\"schema\":\"heaton-planet/1\"}", false, false)]
        [InlineData("{\"nested\":{\"schema\":\"heaton-planet/1\",\"format\":\"heaton-planets-replay/1\"}}", true, false)]
        [InlineData("{\"format\":\"unrelated\"}", true, false)]
        public void OnlyTopLevelTagsIdentifyReplays(string json, bool includeRetired, bool expected)
        {
            using var input = new ShortReads("\uFEFF" + json);
            Assert.Equal(expected, PlanetsSession.IsReplay(input, includeRetired));
            Assert.True(input.CanRead);
        }

        [Theory]
        [InlineData("{\"format\":\"heaton-planets-replay/1\",\"truncated\":[")]
        [InlineData("{\"invalid\":true,}")]
        [InlineData("{\"field\":123} {}")]
        [InlineData("[]")]
        public void RecognitionRejectsMalformedObjects(string json)
        {
            using var input = new ShortReads(json);
            Assert.Throws<InvalidDataException>(() => PlanetsSession.IsReplay(input));
        }

        [Fact]
        public void BoundsUseDecodedBytesAndCheckBeforeReplaying()
        {
            var spec = Case();
            int limit = spec.GetProperty("max_decoded_bytes").GetInt32();
            Assert.Equal(PlanetsSession.MaxReplayBytes, limit);
            var bytes = new byte[limit + 8];
            Array.Fill(bytes, (byte)' ');
            Encoding.UTF8.GetBytes(Recipe().Replace("solar-earth", "café")).CopyTo(bytes, 0);
            using var full = new MemoryStream(bytes, 0, limit);
            Assert.Equal(spec.GetProperty("age_years").GetInt64(), PlanetsSession.ReadReplayAge(full));
            using var oversized = new MemoryStream(bytes);
            bool created = false;
            var error = Assert.Throws<InvalidDataException>(() => PlanetsSession.Load(oversized, _ => created = true, null));
            Assert.Contains("16 MiB", error.Message);
            Assert.False(created);
            Assert.Equal(limit + 1, oversized.Position);

            using var compressed = new MemoryStream();
            using (var output = new GZipStream(compressed, CompressionLevel.Fastest, leaveOpen: true))
                output.Write(bytes, 0, limit + 1);
            compressed.Position = 0;
            using var data = new GZipStream(compressed, CompressionMode.Decompress);
            Assert.Throws<InvalidDataException>(() => PlanetsSession.IsReplay(data));
            Assert.True(data.CanRead);
        }

        [Fact]
        public void NestingCountsObjectsAndArraysButIgnoresEscapedStrings()
        {
            int depth = Case().GetProperty("max_container_depth").GetInt32();
            Assert.Equal(PlanetsSession.MaxReplayDepth, depth);
            string boundary = "{\"data\":" + new string('[', depth - 1) + new string(']', depth - 1) + "}";
            using var valid = new ShortReads(boundary);
            Assert.False(PlanetsSession.IsReplay(valid));
            string excess = "{\"nested\":" + boundary + "}";
            using var detect = new ShortReads(excess);
            Assert.Contains("64 levels", Assert.Throws<InvalidDataException>(() => PlanetsSession.IsReplay(detect)).Message);
            using var load = new ShortReads(excess);
            Assert.Throws<InvalidDataException>(() => PlanetsSession.ReadReplayAge(load));
            using var export = new ShortReads(excess);
            Assert.Throws<InvalidDataException>(() => PlanetsSession.WriteCurrentReplay(export, Stream.Null));
            string name = "a\\\"" + new string('[', depth + 1);
            string json = Recipe().Replace("\"solar-earth\"", JsonSerializer.Serialize(name));
            using var escaped = new ShortReads(json);
            Assert.Equal(name, PlanetsSession.Load(escaped).StarterId);
        }

        [Fact]
        public void WritingChecksTheTotalAcrossBufferFlushes()
        {
            using var sink = new MemoryStream();
            const int capacity = 32 * 1024;
            Assert.Throws<InvalidDataException>(() =>
            {
                using var writer = new PlanetJsonWriter(sink, capacity);
                writer.Token(new string('x', capacity + 1));
            });
            Assert.Equal(capacity, sink.Length);
            Assert.True(sink.CanWrite);
        }
    }
}
