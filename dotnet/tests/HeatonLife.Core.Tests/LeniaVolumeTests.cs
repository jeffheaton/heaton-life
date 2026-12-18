using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaVolumeTests
    {
        private static LeniaRule Rule => new LeniaRule(3, .15, .09, 10, "1,1/2", 1, 1);
        private static string Sha(byte[] bytes) => Convert.ToHexStringLower(SHA256.HashData(bytes));

        [Fact]
        public void AllChanVolumesRoundTripAndMatchIndependentCpuFields()
        {
            using var archive = ZipFile.OpenRead(Path.Combine(TestPaths.VectorRoot(), "lenia-volume", "chan.zip"));
            byte[] Read(string file)
            {
                var entry = archive.GetEntry(file) ?? throw new InvalidDataException(file);
                using var reader = new BinaryReader(entry.Open());
                return reader.ReadBytes(checked((int)entry.Length));
            }
            var rows = Encoding.UTF8.GetString(Read("index.csv")).TrimEnd().Split('\n');
            var records = LeniaVolumeCatalog.BuiltIn;
            Assert.Equal(36, records.Count);
            Assert.Equal(37, rows.Length);
            var ids = new HashSet<string>();
            double maxError = 0;
            for (int i = 0; i < records.Count; ++i)
            {
                var reference = rows[i + 1].Trim().Split(',');
                var record = records[i];
                Assert.Equal(int.Parse(reference[0]), record.SourceIndex);
                Assert.True(ids.Add(record.Id));
                Assert.Same(record, LeniaVolumeCatalog.Get(record.Id));
                string json = LeniaVolumeCatalog.Write(record);
                Assert.True(LeniaVolumeCatalog.IsVolume(json));
                Assert.Throws<FormatException>(() => LeniaCatalog.Read(json));
                var loaded = LeniaVolumeCatalog.Read(json);
                Assert.True(loaded.Cells.SequenceEqual(record.Cells));
                Assert.Equal(record.Id, loaded.Id);
                var world = loaded.CreateWorld(maxWorkspaceBytes: 96L << 20);
                Assert.Equal(record.Id, world.SourceId);
                Assert.Equal(reference[4], Sha(StateCodec.Save(world)));
                var recipe = new LeniaSearchRecipe(world, size: 1, horizon: 1, warmup: 0, interval: 1,
                    validationSeeds: Array.Empty<uint>());
                var search = LeniaSearchFile.Read(LeniaSearchFile.Write(new LeniaSearch(recipe).Run()));
                var match = search.Results[0].CreateVolume();
                Assert.Equal(world.SourceId, match.SourceId);
                Assert.True(world.Rule.Matches(match.Rule) && world.State.SequenceEqual(match.State));
                match.Step();
                byte[] raw = Read(reference[0] + ".f64");
                for (int j = 0; j < match.State.Length; j++)
                    Assert.True(Math.Abs(match.State[j] - BitConverter.ToDouble(raw, j * 8)) <= 1e-6);
                Assert.Equal(reference[5], Sha(raw));
                var expected = StateCodec.BytesToDoubles(raw);
                Assert.Equal(expected.Length, world.State.Length);
                world.Step();
                for (int j = 0; j < expected.Length; ++j)
                {
                    double delta = Math.Abs(expected[j] - world.State[j]);
                    if (!(delta <= 1e-6)) Assert.Fail($"{record.Id} [{j}] field error {delta:R}");
                    maxError = Math.Max(delta, maxError);
                }
                world.Reset();
                Assert.Equal(reference[4], Sha(StateCodec.Save(world)));
            }
            Console.WriteLine($"36 Classic volumes, 36 first updates, maximum error {maxError:R}");
        }

        [Fact]
        public void VolumeSelectionSlicesProjectionAndBudgetIncludeDepth()
        {
            var data = Enumerable.Range(0, 9 * 8 * 7).Select(i => i / 512.0).ToArray();
            var world = new LeniaVolume(9, 8, 7, Rule, data);
            Assert.Equal(world.Get(4, 3, 2), world.Slice(VolumePlane.XY, 2)[3 * 9 + 4]);
            Assert.Equal(world.Get(4, 3, 2), world.Slice(VolumePlane.XZ, 3)[2 * 9 + 4]);
            Assert.Equal(world.Get(4, 3, 2), world.Slice(VolumePlane.YZ, 4)[2 * 8 + 3]);
            var frame = new double[72];
            world.WriteFrame(frame);
            Assert.Equal(data.Skip(6 * 72), frame);
            Assert.Equal(world.Get(4, 7, 2), world.Slice(VolumePlane.XZ, 3, true)[2 * 9 + 4]);
            Assert.Equal(world.Get(8, 3, 2), world.Slice(VolumePlane.YZ, 4, true)[2 * 8 + 3]);
            Assert.Throws<ArgumentOutOfRangeException>(() => world.Slice(VolumePlane.XZ, 8));
            Assert.Throws<ArgumentException>(() => world.SetState(new double[72], 1));
            var crop = world.Select(2, 4, 5, 3, 4, 2);
            world.Paste(1, 1, 1, 3, 4, 2, crop);
            Assert.Equal(world.Get(4, 7, 6), world.Get(3, 4, 2));
            var json = LeniaVolumeCatalog.Write(world, 1, 1, 1, 3, 4, 2);
            var selection = LeniaVolumeCatalog.Read(json);
            Assert.Equal((3, 4, 2), (selection.Width, selection.Height, selection.Depth));
            Assert.True(selection.Cells.SequenceEqual(crop.Select(x => (byte)Math.Round(x * 255)).ToArray()));
            Assert.Throws<ArgumentException>(() => LeniaVolumeCatalog.Write(world, 0, 0, 0, 9, 8, 1));
            byte[] saved = StateCodec.Save(world);
            Assert.Throws<ArgumentException>(() => world.Paste(7, 2, 2, 3, 4, 2, crop));
            crop[0] = 1;
            crop[^1] = double.NaN;
            Assert.Throws<ArgumentException>(() => world.Paste(1, 1, 1, 3, 4, 2, crop));
            Assert.True(saved.AsSpan().SequenceEqual(StateCodec.Save(world)));
            Assert.True(LeniaVolume.EstimateBytes(64, 64, 64) < (96L << 20));
            Assert.True(LeniaVolume.EstimateBytes(128, 128, 128) > (96L << 20));
            var sample = LeniaVolumeCatalog.BuiltIn[0];
            Assert.Throws<ArgumentException>(() => sample.CreateWorld(128, 128, 128, 96L << 20));
            Assert.Throws<ArgumentException>(() => sample.CreateWorld(64, 64, 20));
            Assert.Throws<ArgumentException>(() => LeniaVolume.EstimateBytes(int.MaxValue, 4096, int.MaxValue));
        }

        [Theory]
        [InlineData(1, 1)]
        [InlineData(2, 2)]
        [InlineData(3, 3)]
        public void ThreeAxisFftMatchesDirectTorusIncludingOddDimensions(int kernelId, int growthId)
        {
            const int w = 7, h = 8, d = 9;
            int Offset(int x, int y, int z) => ((z * h) + y) * w + x;
            var rule = new LeniaRule(3, .25, .13, 8, "1,1/2", kernelId, growthId);
            var start = Enumerable.Range(0, w * h * d).Select(i => (i * 127 % 47) / 73.0).ToArray();
            var world = new LeniaVolume(w, h, d, rule, start);
            var kernel = RingKernel.BuildVolume(w, h, d, rule);
            Assert.InRange(Math.Abs(kernel.Sum() - 1), 0, 1e-12);
            world.Step();
            // Direct circular convolution is deliberately confined to this small test.
            for (int z = 0; z < d; ++z)
                for (int y = 0; y < h; ++y)
                    for (int x = 0; x < w; ++x)
                    {
                        double u = 0;
                        for (int k = 0; k < d; ++k)
                            for (int j = 0; j < h; ++j)
                                for (int i = 0; i < w; ++i)
                                    u += kernel[Offset(i, j, k)] *
                                        start[Offset((x + w - i) % w, (y + h - j) % h, (z + d - k) % d)];
                        double expected = Math.Clamp(start[Offset(x, y, z)] + rule.Dt * rule.Interactions[0].Growth(u), 0, 1);
                        Assert.InRange(Math.Abs(expected - world.Get(x, y, z)), 0, 1e-11);
                    }
            long before = GC.GetAllocatedBytesForCurrentThread();
            world.Step(3);
            long bytes = GC.GetAllocatedBytesForCurrentThread() - before;
            Assert.Equal(0, bytes);
        }

        [Fact]
        public void VolumeRenderingCompositesEveryAxisFromLowToHighWithoutChangingState()
        {
            var world = new LeniaVolume(7, 8, 9, Rule, new double[504]);
            world.Set(2, 3, 4, .25);
            world.Set(2, 3, 7, .5);
            world.Set(2, 6, 4, .75);
            world.Set(5, 3, 4, 1);
            byte[] saved = StateCodec.Save(world);
            Assert.Equal(.25 * .25 + .75 * .5 * .5, world.RenderVolume()[3 * 7 + 2]);
            Assert.Equal(.25 * .25 + .75 * .75 * .75, world.RenderVolume(VolumePlane.XZ)[4 * 7 + 2]);
            var image = new double[8 * 9];
            world.WriteVolume(VolumePlane.YZ, image);
            Assert.Equal(.25 * .25 + .75, image[4 * 8 + 3]);
            Assert.Equal(0, image[0]);
            Assert.Throws<ArgumentException>(() => world.WriteVolume(VolumePlane.XY, image));
            Assert.True(saved.AsSpan().SequenceEqual(StateCodec.Save(world)));
            Assert.Equal(0, world.Generation);
        }

        [Fact]
        public void RejectPlanarDataAndMalformedCropsBeforeExpansion()
        {
            var record = new LeniaVolumeSpecimen(Rule, "A$2C%yO!");
            Assert.Equal((2, 2, 2), (record.Width, record.Height, record.Depth));
            Assert.True(new byte[] { 1, 0, 3, 3, 255, 0, 0, 0 }.AsSpan().SequenceEqual(record.Cells));
            var start = record.InitialState(9, 8, 7);
            Assert.Equal(1 / 255.0, start[(2 * 8 + 3) * 9 + 3]);
            Assert.Equal(1, start[(3 * 8 + 3) * 9 + 3]);
            Assert.Equal(1, record.Slice(VolumePlane.YZ, 0)[2]);
            string json = LeniaCatalog.Write(new LeniaSpecimen(Rule, "A$2C!", name: "75%"));
            Assert.False(LeniaVolumeCatalog.IsVolume(json));
            Assert.Throws<FormatException>(() => LeniaVolumeCatalog.Read(json));
            Assert.False(LeniaVolumeCatalog.IsVolume(LeniaExpanded.Write(LeniaExpanded.Example())));
            foreach (string body in new[] { "A!", "A2%B!", "A1%B!", "yX%B!", "A%2", "A#B!", "4096.4095$%B!", "A%0B!" })
                Assert.Throws<FormatException>(() => new LeniaVolumeSpecimen(Rule, body));
        }

        [Fact]
        public void ExactStateAndResetClockSurviveNativeExchange()
        {
            var world = new LeniaVolume(7, 8, 9, Rule, new double[504], 22, "test-001");
            world.Set(6, 7, 8, Math.PI / 8);
            world.SetStart();
            world.Step();
            world.Set(0, 2, 1, .625);
            var bytes = LeniaVolumeFile.Write(world);
            Assert.True(LeniaVolumeFile.IsVolume(bytes));
            Assert.False(LeniaVolumeFile.IsVolume(LeniaExperiment.Write(new ClassicLenia(32, 32))));
            Assert.Throws<InvalidDataException>(() => LeniaExperiment.Read(bytes));
            Assert.Throws<InvalidDataException>(() => LeniaVolumeFile.Read(bytes, LeniaVolume.EstimateBytes(7, 8, 9) - 1));
            var copy = LeniaVolumeFile.Read(bytes);
            Assert.Equal(world.SourceId, copy.SourceId);
            Assert.True(copy.Rule.Matches(Rule));
            Assert.True(bytes.AsSpan().SequenceEqual(LeniaVolumeFile.Write(copy)));
            Assert.True(world.State.SequenceEqual(copy.State));
            copy.Reset();
            Assert.Equal(22, copy.Generation);
            Assert.Equal(Math.PI / 8, copy.Get(6, 7, 8));
            StateCodec.Load(copy, StateCodec.Save(world), 23, true);
            copy.Step();
            world.Step();
            Assert.True(world.State.SequenceEqual(copy.State));
            bytes[^1] ^= 1;
            Assert.Throws<InvalidDataException>(() => LeniaVolumeFile.Read(bytes));
        }
    }
}
