using System;
using System.Buffers.Binary;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Text.Json;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaReferenceTests
    {
        private const string ManifestSha256 = "9718faec3ed33da95535ad85fc5072f139bee048106025a34f2c584bff2f59aa";

        private static string Digest(byte[] bytes) => Convert.ToHexStringLower(SHA256.HashData(bytes));

        private static byte[] Read(ZipArchive archive, string name, string digest)
        {
            // The manifest and individual 256 × 256 fields each fit in 1 MiB.
            var entry = archive.GetEntry(name) ?? throw new InvalidDataException($"Missing {name}");
            Assert.True(entry.Length <= 1024 * 1024, name);
            byte[] bytes = new byte[entry.Length];
            using var input = entry.Open();
            input.ReadExactly(bytes);
            Assert.True(input.ReadByte() == -1 && Digest(bytes) == digest, name);
            return bytes;
        }

        [Fact]
        public void ClassicFirstStepFieldsMatchChan()
        {
            var entries = LeniaCatalog.BuiltIn;
            Assert.Equal(530, entries.Count);
            // The regular behavior tests compare the observed update with an untouched
            // control. Optionally verify each field against Chan's CPU calculation too.
            string? path = Environment.GetEnvironmentVariable("HEATON_LIFE_LENIA_OBSERVATIONS");
            if (string.IsNullOrEmpty(path)) return;

            using var archive = ZipFile.OpenRead(path);
            var output = new LeniaDiagnostics(256, 256);
            var fields = new[] { output.Current, output.Kernel, output.Potential, output.Growth, output.Change, output.Next };
            string[] names = { "current", "kernel", "potential", "growth", "change", "next" };
            var bytes = new byte[sizeof(double) * output.Current.Length];
            int checkedFields = 0;
            foreach (var item in entries)
            {
                var world = item.CreateWorld();
                var control = item.CreateWorld();
                world.StepObserved(output);
                control.Step();
                Assert.Equal(0, output.InputGeneration);
                Assert.Equal(1, world.Generation);
                Assert.True(world.State.SequenceEqual(control.State), item.Id);
                Assert.True(world.State.SequenceEqual(output.Next), item.Id);

                for (int plane = 0; plane < fields.Length; ++plane)
                {
                    string name = $"{item.SourceIndex}/{names[plane]}.f64";
                    var entry = archive.GetEntry(name) ?? throw new InvalidDataException($"Missing {name}");
                    Assert.True(entry.Length == bytes.Length, name);
                    using var input = entry.Open();
                    input.ReadExactly(bytes);
                    Assert.True(input.ReadByte() == -1, name);
                    var actual = fields[plane];
                    for (int i = 0; i < actual.Length; ++i)
                    {
                        double expected = BinaryPrimitives.ReadDoubleLittleEndian(bytes.AsSpan(i * sizeof(double)));
                        double error = Math.Abs(actual[i] - expected);
                        if (!double.IsFinite(error) || error > 1e-6)
                            Assert.Fail($"{item.Id} {name} at ({i % world.Width}, {i / world.Width}) " +
                                $"expected {expected}, got {actual[i]}, absolute error {error}.");
                    }
                    checkedFields++;
                }
            }
            Assert.Equal(3180, checkedFields);
        }

        [Fact]
        public void ClassicCatalogCompatibility()
        {
            var entries = LeniaCatalog.BuiltIn;
            Assert.Equal(530, entries.Count);
            Assert.Equal(439, entries.Select(e => e.Code).Distinct().Count());
            Assert.Equal(402, entries.Count(e => e.Rule.Weights.Count > 1));
            var profiles = entries.Select(e => (e.Rule.KernelId, e.Rule.GrowthId)).ToArray();
            Assert.Equal(523, profiles.Count(p => p == (1, 1)));
            Assert.Equal(5, profiles.Count(p => p == (2, 2)));
            Assert.Equal(2, profiles.Count(p => p == (3, 3)));

            // The regular suite checks the manual's counts. Optionally replay Chan's full CPU reference ZIP.
            string? path = Environment.GetEnvironmentVariable("HEATON_LIFE_LENIA_REFERENCE");
            if (string.IsNullOrEmpty(path)) return;
            using var archive = ZipFile.OpenRead(path);
            using var manifest = JsonDocument.Parse(Read(archive, "manifest.json", ManifestSha256));
            Assert.Equal(LeniaCatalog.Sha256, manifest.RootElement.GetProperty("catalog_sha256").GetString());
            var cases = manifest.RootElement.GetProperty("cases");
            Assert.Equal(entries.Count, cases.GetArrayLength());
            int first = 0, tenth = 0, index = 0;
            foreach (var record in cases.EnumerateArray())
            {
                var item = entries[index++];
                string label = $"{item.Id} ({item.Code}, row {item.SourceIndex})";
                Assert.True(item.SourceIndex == record.GetProperty("source_index").GetInt32() &&
                    item.Code == record.GetProperty("code").GetString(), label);
                var world = item.CreateWorld();
                byte[] start = StateCodec.Save(world);
                Assert.True(Digest(start) == record.GetProperty("initial_f64_sha256").GetString(), label);
                foreach (var checkpoint in record.GetProperty("checkpoints").EnumerateArray())
                {
                    int step = checkpoint.GetProperty("step").GetInt32();
                    var expected = StateCodec.BytesToDoubles(Read(archive,
                        checkpoint.GetProperty("file").GetString()!, checkpoint.GetProperty("sha256").GetString()!));
                    world.Step(step - world.Generation);
                    Assert.True(world.Generation == step && world.State.Length == expected.Length, label);
                    for (int i = 0; i < expected.Length; i++)
                    {
                        double error = Math.Abs(world.State[i] - expected[i]);
                        if (!double.IsFinite(error) || error > 1e-6)
                            Assert.Fail($"{label} at generation {step}, ({i % world.Width}, {i / world.Width}) " +
                                $"expected {expected[i]}, got {world.State[i]}, absolute error {error}.");
                    }
                    if (step == 1) first++;
                    if (step == 10) tenth++;
                }

                // Resume without looking up the source creature. Both planes must be lossless.
                var saved = world.Snapshot();
                var rule = LeniaRuleStorage.Read(LeniaRuleStorage.Write(saved.Rule));
                var restored = new LeniaSnapshot(saved.Width, saved.Height, saved.Generation,
                    rule, saved.State, saved.Start).Restore();
                Assert.True(restored.Generation == world.Generation && restored.Rule.Matches(item.Rule), label);
                Assert.True(StateCodec.Save(restored).AsSpan().SequenceEqual(StateCodec.Save(world)), label);
                // Every catalog profile also survives an in-place edit, portable exchange,
                // restoration of the original rule and a fresh update under that rule.
                var edited = new LeniaRule(item.Rule.Radius, item.Rule.Mu, item.Rule.Sigma * 1.25,
                    item.Rule.T, item.Rule.WeightText, item.Rule.KernelId, item.Rule.GrowthId);
                world.Reconfigure(edited);
                var portable = LeniaExperiment.Read(LeniaExperiment.Write(world));
                Assert.Equal(item.Id, portable.Source!["id"]);
                var resumed = portable.World;
                Assert.True(resumed.Rule.Matches(edited) && resumed.Generation == saved.Generation, label);
                Assert.True(StateCodec.Save(resumed).AsSpan().SequenceEqual(saved.State), label);
                resumed.Reconfigure(item.Rule);
                resumed.Step();
                restored.Step();
                Assert.True(StateCodec.Save(resumed).AsSpan().SequenceEqual(StateCodec.Save(restored)), label);
                resumed.Reset();
                Assert.True(resumed.Generation == 0 && start.AsSpan().SequenceEqual(StateCodec.Save(resumed)), label);

                restored.Reset();
                Assert.True(restored.Generation == 0 && start.AsSpan().SequenceEqual(StateCodec.Save(restored)), label);
            }
            Assert.Equal((530, 13), (first, tenth));
        }
    }
}
