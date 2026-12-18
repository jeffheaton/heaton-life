using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Live rule transactions and portable files (spec/lenia-experiments.md).</summary>
    public class LeniaExperimentTests
    {
        private static string Digest(byte[] bytes) => Convert.ToHexStringLower(SHA256.HashData(bytes));

        [Fact]
        public void EditOrbiumAt150AndContinueAgainstChan()
        {
            string dir = Path.Combine(TestPaths.VectorRoot(), "lenia-experiments", "orbium-256");
            using var doc = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(dir, "manifest.json")));
            var manifest = doc.RootElement;
            Assert.Equal(LeniaCatalog.Sha256, manifest.GetProperty("catalog_sha256").GetString());
            var world = LeniaCatalog.Get(manifest.GetProperty("id").GetString()!).CreateWorld();
            var start = StateCodec.Save(world);
            Assert.Equal(manifest.GetProperty("initial_sha256").GetString(), Digest(start));
            var original = world.Rule;
            Assert.Equal(320, original.T);
            double epsilon = manifest.GetProperty("epsilon").GetDouble();
            Assert.Equal(1e-6, epsilon);
            var checkpoints = manifest.GetProperty("checkpoints");
            Assert.Equal(new[] { 150, 151, 200 }, checkpoints.EnumerateArray().Select(c => c.GetProperty("generation").GetInt32()));
            foreach (var checkpoint in checkpoints.EnumerateArray())
            {
                int step = checkpoint.GetProperty("generation").GetInt32();
                world.Step(step - world.Generation);
                using var file = File.OpenRead(Path.Combine(dir, checkpoint.GetProperty("file").GetString()!));
                using var gzip = new GZipStream(file, CompressionMode.Decompress);
                var raw = new byte[start.Length];
                gzip.ReadExactly(raw);
                Assert.Equal(-1, gzip.ReadByte());
                Assert.Equal(checkpoint.GetProperty("sha256").GetString(), Digest(raw));
                double[] expected = StateCodec.BytesToDoubles(raw);
                for (int i = 0; i < expected.Length; ++i)
                    if (!(Math.Abs(world.State[i] - expected[i]) <= epsilon))
                        Assert.Fail($"Orbium generation {step}, cell {i}: expected {expected[i]}, got {world.State[i]}.");

                if (step != 150) continue;
                byte[] paused = StateCodec.Save(world);
                var saved = world.Snapshot();
                Assert.Equal(150, manifest.GetProperty("edit").GetProperty("after_generation").GetInt32());
                double sigma = manifest.GetProperty("edit").GetProperty("s").GetDouble();
                foreach (var candidate in new[]
                {
                    new LeniaRule(12, 0.05, 0.004, 320, "1", 1, 1),
                    new LeniaRule(13, 0.09, 0.004, 320, "1", 1, 1),
                    LeniaRule.FromDt(13, 0.05, 0.004, 0.13, "1", 1, 1),
                    new LeniaRule(13, 0.05, 0.004, 320, "1,0,1/2", 1, 1),
                    new LeniaRule(13, 0.05, 0.004, 320, "1", 2, 1),
                    new LeniaRule(13, 0.05, 0.004, 320, "1", 1, 3),
                    new LeniaRule(13, 0.05, sigma, 320, "1", 1, 1)
                })
                {
                    world.Reconfigure(candidate);
                    Assert.Same(candidate, world.Rule);
                    Assert.Equal(150, world.Generation);
                    Assert.Equal(paused, StateCodec.Save(world));
                    Assert.Equal(start, StateCodec.DoubleBytes(world.CopyStart()));
                    world.Reconfigure(original);
                }
                var undo = saved.Restore();
                Assert.Equal(paused, StateCodec.Save(undo));
                Assert.Same(original, undo.Rule);
                world.Reconfigure(new LeniaRule(13, 0.05, sigma, 320, "1", 1, 1));
            }
            world.Reset();
            Assert.Equal(0.005, world.Sigma);
            Assert.Equal(0, world.Generation);
            Assert.Equal(start, StateCodec.Save(world));
        }

        [Fact]
        public void FailedAndSupersededEditsNeverChangeLiveState()
        {
            var world = new ClassicLenia(32, 31, radius: 7);
            world.Step(4);
            var before = LeniaExperiment.Write(world);
            var proposed = LeniaRule.FromDt(5, 0.29, 0.011, 0.2);
            var stale = world.PrepareReconfigure(proposed);
            Assert.Throws<ArgumentException>(() => world.Reconfigure(new LeniaRule(2, 0.1, 0.1, 1, "1,0", 1, 1)));
            Assert.Throws<ArgumentException>(() => world.Reconfigure(LeniaRule.FromDt(16, 0.1, 0.1, 1)));
            Assert.Throws<ArgumentOutOfRangeException>(() => world.Reconfigure(proposed, theta: 2));
            Assert.Throws<ArgumentOutOfRangeException>(() => world.SetStart(world.State, -1));
            Assert.Throws<ArgumentException>(() => world.SetStart(world.State.Slice(1), 4));
            var current = world.PrepareReconfigure(LeniaRule.FromDt(9, 0.2, 0.01, 0.2));
            Assert.Throws<InvalidOperationException>(stale);
            Assert.Equal(before, LeniaExperiment.Write(world));
            var unchanged = LeniaExperiment.Read(before).World;
            unchanged.Step();
            world.Step();
            Assert.Equal(StateCodec.Save(unchanged), StateCodec.Save(world));
            current();
            Assert.Equal(9, world.Radius);
            Assert.Throws<InvalidOperationException>(current);
            var reference = new ClassicLenia(32, 31, world.Rule, world.State);
            reference.Step();
            world.Step();
            Assert.Equal(StateCodec.Save(reference), StateCodec.Save(world));
        }

        [Fact]
        public void ScalarAndSpellingChangesReuseTheSpectrumWithoutAllocation()
        {
            var world = new ClassicLenia(32, 32, new LeniaRule(8, 0.5, 0.03, 20, "1/2,1", 2, 1));
            var flow = new FlowLenia(32, 32, radius: 6);
            var initial = world.Rule;
            var edit = LeniaRule.FromDt(8, 0.15, 0.04, 0.2, "0.5,1", 2, 3);
            void Change()
            {
                world.Reconfigure(edit);
                flow.Reconfigure(flow.Rule, 0.28);
                world.Reconfigure(initial);
                flow.Reconfigure(flow.Rule, 0.2);
            }
            Change();
            Assert.Equal(0, Allocations.Least(Change));
            Assert.Equal(0.2, flow.Theta);
            Assert.Throws<ArgumentOutOfRangeException>(() => flow.Reconfigure(flow.Rule, double.NaN));
            Assert.Throws<ArgumentOutOfRangeException>(() => flow.Reconfigure(flow.Rule, 0));
            Assert.Throws<ArgumentOutOfRangeException>(() => new FlowLenia(32, 32, theta: -1));
            Assert.Equal(0.2, flow.Theta);
        }

        private static LeniaBase NewWorld(int variant, int radius = 5) => variant switch
        {
            0 => new ClassicLenia(33, 32, radius),
            1 => new AsymptoticLenia(33, 32, radius),
            _ => new FlowLenia(33, 32, radius)
        };

        [Theory]
        [InlineData(0)]
        [InlineData(1)]
        [InlineData(2)]
        public void BlobRadiusIsFrozenUntilReseedAndSetStartRestoresTheClock(int variant)
        {
            var world = NewWorld(variant);
            world.SeedBlobs(6, 98);
            var first = StateCodec.Save(world);
            world.Step(150);
            byte[] pause = StateCodec.Save(world);
            var next = LeniaRule.FromDt(7, 0.29, 0.033, 0.19);
            if (variant != 0)
                Assert.Throws<ArgumentException>(() => world.Reconfigure(new LeniaRule(7, 0.2, 0.03, 1, "1", 1, 1)));
            world.Reconfigure(next, variant == 2 ? 0.21 : null);
            Assert.Equal(pause, StateCodec.Save(world));
            Assert.Equal(150, world.Generation);
            Assert.Equal(98u, world.Seed);
            world.Reset();
            Assert.Equal(first, StateCodec.Save(world));
            world.Reset(seed: 49);
            var fresh = NewWorld(variant, 7);
            fresh.SeedBlobs(6, 49);
            Assert.Equal(StateCodec.Save(fresh), StateCodec.Save(world));
            world.Step(4);
            world.SetStart();
            byte[] pinned = StateCodec.Save(world);
            world.Step(3);
            world.Reconfigure(LeniaRule.FromDt(8, 0.2, 0.04, 0.11));
            if (world is ClassicLenia classic)
            {
                var copy = classic.Snapshot().Restore().WithRule(next);
                copy.Reset();
                Assert.Equal(4, copy.Generation);
                Assert.Equal(pinned, StateCodec.Save(copy));
            }
            world.Reset();
            Assert.Equal(4, world.Generation);
            Assert.Equal(pinned, StateCodec.Save(world));
            Assert.Equal(8, world.Radius);
        }

        [Fact]
        public void SpecimenAdoptionAndStampAreOneTransaction()
        {
            var world = new ClassicLenia(16, 15, 4);
            world.Step(2);
            var saved = LeniaExperiment.Write(world);
            var tooLarge = new LeniaSpecimen(LeniaRule.FromDt(8, 0.3, 0.2, 0.1), "o!");
            Assert.Throws<ArgumentException>(() => tooLarge.Stamp(world, 0, 0, adoptRule: true));
            var item = new LeniaSpecimen(new LeniaRule(5, 0.3, 0.2, 10, "1,1", 1, 1), "Ao!");
            Assert.Throws<ArgumentException>(() => item.Stamp(world, 0, 0, allowMismatch: true, adoptRule: true));
            Assert.Equal(saved, LeniaExperiment.Write(world));
            item.Stamp(world, -1, 0, adoptRule: true);
            Assert.Same(item.Rule, world.Rule);
            Assert.Equal(2, world.Generation);
            Assert.Equal(1.0 / 255, world.State[15]);
            Assert.Equal(1.0, world.State[0]);
            Assert.Equal(LeniaExperiment.Read(saved).World.CopyStart(), world.CopyStart());
        }

        [Theory]
        [InlineData(0)]
        [InlineData(1)]
        [InlineData(2)]
        public void PortableFilePreservesFieldsClockSeedAndContinuation(int variant)
        {
            var world = NewWorld(variant);
            world.SeedSoup(0.7, uint.MaxValue);
            world.Step(3);
            world.SetCell(0, 1, 0.3141592653589793);
            world.SetStart();
            world.Step(1);
            world.SetCell(4, 5, variant switch { 1 => -0.23, 2 => 1.27, _ => double.Epsilon });
            world.SetCell(7, 9, -0.0);
            var edited = LeniaRule.FromDt(7, 0.12345678912345678, 0.033, 0.11);
            world.Reconfigure(edited, variant == 2 ? 0.37 : null);
            var saved = LeniaExperiment.Write(world);
            var experiment = LeniaExperiment.Read(saved);
            Assert.True(LeniaExperiment.HasSignature(saved));
            Assert.Equal(saved, experiment.Write());
            Assert.Null(experiment.Source);
            Assert.Equal(uint.MaxValue, experiment.Seed);
            var loaded = experiment.World;
            Assert.Equal(world.GetType(), loaded.GetType());
            Assert.True(loaded.Rule.HasExplicitDt && edited.Matches(loaded.Rule));
            if (loaded is FlowLenia flow) Assert.Equal(0.37, flow.Theta);
            Assert.Equal(4, loaded.Generation);
            Assert.Equal(StateCodec.Save(world), StateCodec.Save(loaded));
            world.Step();
            loaded.Step();
            Assert.Equal(StateCodec.Save(world), StateCodec.Save(loaded));
            loaded.Reset();
            Assert.Equal(3, loaded.Generation);
            Assert.Equal(StateCodec.DoubleBytes(world.CopyStart()), StateCodec.Save(loaded));
        }

        [Fact]
        public void CatalogOriginSurvivesEditsOrAHostCanSupplyDetachedProvenance()
        {
            var item = LeniaCatalog.Search("3GH2s").Single();
            var world = item.CreateWorld();
            var original = StateCodec.Save(world);
            world.Step(4);
            world.Reconfigure(new LeniaRule(11, -0.0, 0.11, 23, "1/3,0,1", 2, 3));
            var copy = LeniaExperiment.Read(LeniaExperiment.Write(world));
            Assert.Equal(item.Id, copy.Source!["id"]);
            Assert.Equal(LeniaCatalog.Revision, copy.Source["revision"]);
            Assert.Equal(item.Name, ((ClassicLenia)copy.World).Snapshot().Restore().Source!.Name);
            Assert.Equal("1/3,0,1", copy.World.Rule.WeightText);
            Assert.False(copy.World.Rule.HasExplicitDt);
            Assert.Equal(23, copy.World.Rule.T);
            Assert.Equal(long.MinValue, BitConverter.DoubleToInt64Bits(copy.World.Mu));
            var source = new Dictionary<string, object>
            {
                ["id"] = "unavailable",
                ["name"] = "夜空 🌌",
                ["cname"] = "a\nb",
                ["code"] = "x",
                ["width"] = 31.0,
                ["height"] = 29
            };
            var saved = LeniaExperiment.Write(world, 99, original, 13, source);
            var detached = LeniaExperiment.Read(saved);
            Assert.Equal(99u, detached.Seed);
            Assert.Equal("unavailable", detached.Source!["id"]);
            Assert.Equal("夜空 🌌", detached.Source["name"]);
            Assert.False(detached.Source.ContainsKey("revision"));
            Assert.Equal(31, detached.Source["width"]);
            Assert.Equal(4, detached.World.Generation);
            detached.World.Reset();
            Assert.Equal(13, detached.World.Generation);
            Assert.Equal(original, StateCodec.Save(detached.World));
            source["width"] = 3.25;
            Assert.Throws<InvalidDataException>(() => LeniaExperiment.Write(world, 0, source));
        }

        private static byte[] Remix(byte[] saved, Func<string, string> edit)
        {
            int size = BinaryPrimitives.ReadInt32LittleEndian(saved.AsSpan(8));
            var manifest = Encoding.UTF8.GetString(saved, 12, size);
            string edited = edit(manifest);
            Assert.NotEqual(manifest, edited);
            var text = Encoding.UTF8.GetBytes(edited);
            byte[] file = [.. saved.AsSpan(0, 12), .. text, .. saved.AsSpan(12 + size)];
            BinaryPrimitives.WriteInt32LittleEndian(file.AsSpan(8), text.Length);
            return file;
        }

        [Fact]
        public void MalformedFilesAreRejectedBeforeAWorldIsReturned()
        {
            byte[] saved = LeniaExperiment.Write(NewWorld(0));
            void Reject(byte[] bytes) => Assert.Throws<InvalidDataException>(() => LeniaExperiment.Read(bytes));
            Reject(Array.Empty<byte>());
            Reject(saved[..^1]);
            Reject([.. saved, 1]);
            foreach (int index in new[] { 0, 11, 13, saved.Length - 1, saved.Length - 10000 })
            {
                var damaged = saved.ToArray();
                damaged[index] ^= 0xff;
                Reject(damaged);
            }
            Assert.Throws<InvalidDataException>(() => LeniaExperiment.Read(saved, maxCells: 1000));
            foreach (var (before, after) in new[]
            {
                ("\"version\":1", "\"version\":2"), ("\"version\":1", "\"version\":1,\"version\":1"),
                ("\"version\":1,", ""), ("\"rule\":{", "\"rule\":{\"unrecognized\":0,"),
                ("\"seed\":0", "\"seed\":-1"), ("\"seed\":0", "\"seed\":4294967296"),
                ("\"width\":33", "\"width\":33.0"), ("\"height\":32", "\"height\":2147483647"),
                ("\"start_generation\":0", "\"start_generation\":-1"), ("\"generation\":0", "\"generation\":2147483648"),
                ("\"state_length\":8448", "\"state_length\":0"), ("\"start_length\":8448", "\"start_length\":7"),
                ("\"radius\":5", "\"radius\":16"), ("\"weights\":\"1\"", "\"weights\":\"0\""),
                ("\"dt\":0.1", "\"T\":10,\"dt\":0.1"), ("\"sigma\":0.017", "\"sigma\":1e999"),
                ("lenia-classic", "lenia-flow"), ("lenia-classic", "life"),
                ("\"seed\":0", "\"theta\":0.3,\"seed\":0"), ("\"seed\":0", "\"source\":{},\"seed\":0")
            }) Reject(Remix(saved, text => text.Replace(before, after)));
            var flow = LeniaExperiment.Write(NewWorld(2));
            Reject(Remix(flow, s => s.Replace("\"theta\":2", "\"theta\":0")));
            Reject(Remix(flow, s => s.Replace("\"kernel_id\":2", "\"kernel_id\":1")));
        }

        [Theory]
        [InlineData(0, double.NaN)]
        [InlineData(0, 1.01)]
        [InlineData(1, double.NegativeInfinity)]
        [InlineData(2, -0.001)]
        public void InvalidCellsAreRejectedEvenWithMatchingHashes(int variant, double sample)
        {
            var world = NewWorld(variant);
            world.Step();
            var file = LeniaExperiment.Write(world);
            var start = StateCodec.DoubleBytes(world.CopyStart());
            string before = Digest(start);
            BinaryPrimitives.WriteDoubleLittleEndian(start, sample);
            start.CopyTo(file, file.Length - start.Length);
            var damaged = Remix(file, s => s.Replace(before, Digest(start)));
            Assert.Throws<InvalidDataException>(() => LeniaExperiment.Read(damaged));
            world.SetCell(0, 0, sample);
            Assert.Throws<InvalidDataException>(() => LeniaExperiment.Write(world));
        }
    }
}
