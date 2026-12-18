using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaExpandedCoreTests
    {
        private const int W = 17, H = 15, N = W * H;

        private static LeniaRule Coupled() => new LeniaRule(6, 10, 2, new[]
        {
            new LeniaInteraction(1, 0, 1, 0.21, 0.06, 2, "1/2,1", 1),
            new LeniaInteraction(0, 1, 0.8, 0.3, 0.04, 1, "1", 4),
            new LeniaInteraction(1, 0, 0.75, 0.17, 0.01, 3)
        });

        [Fact]
        public void ExpandedImportsRespectWorkspaceBudget()
        {
            var world = LeniaExpanded.Example(3);
            var budget = world.Rule.EstimateBytes(world.Width, world.Height);
            var data = LeniaExperiment.Write(world);
            Assert.Throws<InvalidDataException>(() => LeniaExperiment.Read(data, world.State.Length, budget - 1));
            Assert.Throws<InvalidDataException>(() => LeniaExperiment.Read(data, world.State.Length - 1, budget));
            Assert.Equal(3, LeniaExperiment.Read(data, world.State.Length, budget).World.Rule.Channels);
            var search = new LeniaSearch(new LeniaSearchRecipe(world, 1, 2, 0, 1, channel: 2));
            var archive = LeniaSearchFile.Write(search);
            Assert.Throws<InvalidDataException>(() => LeniaSearchFile.Read(archive, budget - 1));
            Assert.Equal(2, LeniaSearchFile.Read(archive, budget).Recipe.Channel);
        }

        [Theory]
        [InlineData("212-000", 1, 2)]
        [InlineData("221-000", 2, 4)]
        [InlineData("231-000", 3, 9)]
        [InlineData("233p-000", 3, 15)]
        public void ExpandedFieldsAndResetMatchChan(string id, int channels, int interactions)
        {
            using var archive = ZipFile.OpenRead(Path.Combine(TestPaths.VectorRoot(), "lenia-expanded", "chan.zip"));
            byte[] Read(string entryName)
            {
                var entry = archive.GetEntry(entryName) ?? throw new InvalidDataException(entryName);
                using var stream = entry.Open();
                var data = new byte[entry.Length];
                stream.ReadExactly(data);
                return data;
            }
            var world = LeniaExpanded.Read(Encoding.UTF8.GetString(Read(id + ".json")), 128, 128);
            Assert.Equal((channels, interactions), (world.Channels, world.Rule.Interactions.Count));
            var start = Read(id + "-0.f64");
            Assert.Equal(start, StateCodec.Save(world));
            foreach (int step in new[] { 1, 10 })
            {
                world.Step(step - world.Generation);
                var expected = StateCodec.BytesToDoubles(Read($"{id}-{step}.f64"));
                Assert.Equal(world.State.Length, expected.Length);
                for (int i = 0; i < expected.Length; i++)
                    if (!(Math.Abs(world.State[i] - expected[i]) <= 1e-6))
                        Assert.Fail($"{id} generation {step}, planar index {i}: {world.State[i]} vs {expected[i]}");
                var restored = LeniaExperiment.Read(LeniaExperiment.Write(world)).World;
                Assert.Equal(step, restored.Generation);
                Assert.True(world.Rule.Matches(restored.Rule));
                Assert.True(world.State.SequenceEqual(restored.State));
                restored.Reset();
                Assert.Equal(0, restored.Generation);
                Assert.Equal(start, StateCodec.Save(restored));
            }
            world.Reset();
            Assert.Equal(start, StateCodec.Save(world));
        }

        [Fact]
        public void OneFieldMultipleKernelsUsesTheWholeIncomingWeight()
        {
            var rule = new LeniaRule(5, 4, 1, new[]
            {
                new LeniaInteraction(0, 0, 1, 0.3, 0.01, 3, "1", 2, 3),
                new LeniaInteraction(0, 0, 0.8, 0.8, 0.01, 1, "1", 4, 3)
            });
            var world = new ClassicLenia(W, H, rule, Enumerable.Repeat(0.3, N).ToArray());
            var output = new LeniaDiagnostics(W, H, interaction: 1);
            world.Preview(output);
            Assert.True(rule.IsExpanded);
            Assert.Equal(0.3, output.Potential[0], 11);
            Assert.Equal(-1, output.Response[0]);
            Assert.Equal(-0.0625, output.Contribution[0]);
            Assert.Equal(0.5, output.Growth[0]);
            Assert.Equal(0.425, output.Next[0], 13);
            Assert.Equal(0.3, world.State[0]);
            // Staircase R=5, r=0.8. Half height at 0, full at both inclusive endpoints.
            Assert.Equal(2 * output.Kernel[0], output.Kernel[1]);
            Assert.Equal(output.Kernel[1], output.Kernel[3]);
            Assert.Equal(0, output.Kernel[4]);
            world.Step();
            Assert.True(world.State.SequenceEqual(output.Next));
        }

        [Fact]
        public void RecurrentDestinationsAllReadTheUnmodifiedSourcePlanes()
        {
            var rule = Coupled();
            var init = Enumerable.Range(0, 2 * N).Select(i => i % 23 / 47.0).ToArray();
            var sim = new ClassicLenia(W, H, rule, init);
            var expected = new double[2 * N];
            var totals = new double[2];
            double[]? preview = null;
            for (int k = 0; k < rule.Interactions.Count; k++)
            {
                var edge = rule.Interactions[k];
                var diag = new LeniaDiagnostics(W, H, channels: 2, interaction: k);
                sim.Preview(diag);
                Assert.Equal(0, sim.Generation);
                Assert.True(sim.State.SequenceEqual(init));
                Assert.Equal(RingKernel.Build(W, H, rule, k), diag.Kernel);
                Assert.Equal(1, diag.Kernel.Sum(), 12);
                if (preview == null) preview = diag.Next;
                else Assert.Equal(preview, diag.Next);
                totals[edge.Destination] += edge.Strength;
                // Evaluate the spatial convolution directly on an odd rectangular torus.
                for (int i = 0; i < N; i++)
                {
                    double u = 0;
                    for (int j = 0; j < N; j++)
                    {
                        int x = (W + i % W - j % W) % W;
                        int y = (H + i / W - j / W) % H;
                        u += diag.Kernel[j] * init[edge.Source * N + W * y + x];
                    }
                    Assert.Equal(u, diag.Potential[i], 11);
                    double response = sim.Growth(u, k);
                    Assert.Equal(response, diag.Response[i], 10);
                    expected[edge.Destination * N + i] += rule.Dt * edge.Strength * response;
                }
            }
            sim.Step();
            Assert.True(sim.State.SequenceEqual(preview));
            for (int i = 0; i < expected.Length; i++)
                Assert.Equal(Math.Clamp(init[i] + expected[i] / totals[i / N], 0, 1), sim.State[i], 10);
        }

        [Fact]
        public void UnconnectedAndZeroStrengthChannelsArePreserved()
        {
            var rule = new LeniaRule(3, 1, 3, new[]
            {
                new LeniaInteraction(1, 0, 1, 0.25, 0.02, 1),
                new LeniaInteraction(0, 1, 1, 0.01, 0.02, 0)
            });
            var world = new ClassicLenia(W, H, rule, Enumerable.Repeat(0.25, N * 3).ToArray());
            var diag = new LeniaDiagnostics(W, H, channels: 3, interaction: 1);
            world.StepObserved(diag);
            Assert.Equal(1, world.Plane(0)[0]);
            Assert.Equal(0.75, diag.Change[0]);
            Assert.Equal(0.25, world.Plane(1)[0]);
            Assert.Equal(0.25, world.Plane(2)[0]);
            Assert.Equal(0, diag.Contribution[0]);
            Assert.Equal(0, diag.Growth[N]);
            Assert.Equal(0, diag.Change[2 * N]);
        }

        [Fact]
        public void TransactionsSnapshotsAndReusableBuffersCoverEveryPlane()
        {
            var rule = Coupled();
            var world = new ClassicLenia(W, H, rule);
            world.SeedSoup(0.6, 897);
            Assert.True(world.Plane(0).SequenceEqual(world.Plane(1)));
            world.Step(2);
            world.SetCell(2, 3, 0.375, 1);
            world.SetStart();
            var original = world.State.ToArray();
            world.Step();
            var snapshot = world.Snapshot();
            var copy = new LeniaSnapshot(W, H, 3, rule, snapshot.State, snapshot.Start, 2, snapshot.Seed).Restore();
            Assert.True(copy.State.SequenceEqual(world.State));
            Assert.Equal(2 * N * sizeof(double), StateCodec.Save(copy).Length);
            copy.Reset();
            Assert.True(copy.State.SequenceEqual(original));
            Assert.Equal(2, copy.Generation);
            Assert.Equal(0.375, copy.Frame(1)[3 * W + 2]);

            var edited = rule.WithInteraction(2, rule.Interactions[2].WithGrowth(0.18, 0.01));
            var diag = new LeniaDiagnostics(W, H, channels: 2, interaction: 2);
            var rgb = new byte[3 * N];
            void Exercise()
            {
                copy.Reconfigure(edited);
                copy.Preview(diag);
                copy.StepObserved(diag);
                copy.WriteComposite(rgb);
                copy.Reconfigure(rule);
            }
            Assert.Equal(0, Allocations.Least(Exercise));
            copy.Reset();
            Assert.True(copy.State.SequenceEqual(original));
            var invalid = rule.WithInteraction(1, new LeniaInteraction(1, 0, 0.01, 0.2, 0.02, 1));
            Assert.Throws<ArgumentException>(() => copy.Reconfigure(invalid));
            Assert.Same(rule, copy.Rule);
            copy.Step();
            Assert.True(copy.State.SequenceEqual(world.State));
        }

        [Fact]
        public void CompositeAndTransparentPasteRespectWholeCells()
        {
            var colors = new byte[3];
            LeniaBase.WriteComposite(new[] { 0.25, 0.5, 1 }, 3, colors, new[] { 0.5, 2.0, 1 });
            Assert.Equal(new byte[] { 128, 64, 255 }, colors);
            LeniaBase.WriteComposite(new[] { 0.5 }, 1, colors);
            Assert.Equal(new byte[] { 128, 128, 128 }, colors);
            LeniaBase.WriteComposite(new double[] { 0, 0, 0, 0, 1, 0, 0, 0.5 }, 8, colors);
            Assert.Equal(new byte[] { 255, 64, 255 }, colors);
            Assert.Throws<ArgumentOutOfRangeException>(() => LeniaBase.WriteComposite(new[] { 0.5 }, 1, colors, new[] { 0.0 }));
            var specimen = new LeniaSpecimen(Coupled(), new[] { "o.!", "2.!" });
            var world = specimen.CreateWorld(W, H);
            Assert.Equal("yO.!", specimen.EncodePlane(0));
            Assert.Equal("2.!", LeniaSpecimen.EncodePlane(world, 1, (7, 7, 2, 1)));
            Assert.Equal(1, world.Plane(0)[7 * W + 7]);
            var field = Enumerable.Repeat(0.5, 4).ToArray();
            Patterns.StampPlanes(field, 2, 1, 2, specimen.DecodedCells(), 2, 1, 1, 0, true, true);
            Assert.Equal(new[] { 0.5, 1, 0.5, 0 }, field);
            Assert.Throws<ArgumentException>(() => specimen.Stamp(new ClassicLenia(W, H, 3), 0, 0, allowMismatch: true));
            Assert.Throws<FormatException>(() => new LeniaSpecimen(Coupled(), new[] { "o!", "2.!" }));
            Assert.Throws<FormatException>(() => new LeniaSpecimen(Coupled(), new[] { "o.!", "2.!" }, maxCells: 3));
        }

        [Fact]
        public void MeasurementsComparisonsAndSearchFollowTheSelectedInteractionAndPlane()
        {
            var rule = Coupled();
            var world = new ClassicLenia(W, H, rule, new double[2 * N]);
            world.SetCell(0, 0, 0.3, 1);
            var tracker = new LeniaTracker(W, H, channel: 1);
            var sample = tracker.Observe(world)!;
            Assert.Equal((2, 1, 0.3), (sample.Channels, sample.Channel, sample.Mass));
            var trace = new LeniaTracker(W, H, channel: 1);
            var traceSample = trace.Measure(world.State, 0, 0);
            Assert.Equal((2, 1, 0.3), (traceSample.Channels, traceSample.Channel, traceSample.Mass));
            Assert.Throws<ArgumentException>(() => trace.Measure(new double[3 * N], 1, 0.1));
            var first = new LeniaTracker(W, H);
            first.Observe(world);
            var single = new ClassicLenia(W, H, 4);
            single.Step();
            Assert.Throws<ArgumentException>(() => first.Observe(single));
            var field = LeniaComparison.FromField(W, H, world.State, "lenia-classic", "lenia-classic", rule, channel: 1);
            Assert.Equal(sample.Mass, field.SampleB.Mass);
            var csv = LeniaTracker.ToCsv(new[] { sample }, "B");
            Assert.Contains("units,channels,channel,arm", csv);
            Assert.EndsWith(",2,1,\"B\"\n", csv);
            var edited = rule.WithInteraction(1, rule.Interactions[1].WithGrowth(0.31, 0.04));
            var pair = new LeniaComparison(world, edited, channel: 1);
            Assert.Equal(sample.Mass, pair.SampleA.Mass);
            Assert.False(edited.Matches(rule));
            Assert.Throws<ArgumentException>(() => new LeniaComparison(world,
                edited.WithInteraction(0, rule.Interactions[0].WithGrowth(0.2, 0.06))));
            var recipe = new LeniaSearchRecipe(world, 3, 2, 0, 1, batchSize: 3, rounds: 2,
                mutateCells: true, channel: 1, interaction: 1);
            var search = new LeniaSearch(recipe).Run(2);
            Assert.True(search.At(1, 1).Rule.Matches(rule));
            foreach (var result in search.Results)
            {
                Assert.Same(rule.Interactions[0], result.Rule.Interactions[0]);
                Assert.Same(rule.Interactions[2], result.Rule.Interactions[2]);
                Assert.Equal(rule.Dt, result.Rule.Dt);
                Assert.Equal(rule.Radius, result.Rule.Radius);
                if (result.Id >= 9) Assert.Equal(N, result.Candidate.EditIndex);
                var validation = result.Candidate.CreateValidationWorld(17);
                Assert.True(validation.Plane(0).SequenceEqual(world.Plane(0)));
                var replay = result.CreateWorld();
                replay.Step(2);
                Assert.Equal(replay.Plane(1).ToArray().Sum(), result.Primary.FinalMass, 10);
            }
            var last = search.Results[^1];
            Assert.Equal((1, 1), (last.Nearby().Channel, last.Nearby().Interaction));
            Assert.Equal(1, last.Compare().SampleB.Channel);
            Assert.Equal(0, world.Generation);
        }

        [Fact]
        public void InvalidNetworksFailBeforeChangingTheLiveLayout()
        {
            var rule = Coupled();
            Assert.Equal(26L * N * 8, rule.EstimateBytes(W, H));
            Assert.Equal(38L * N * 8, rule.EstimateBytes(W, H, diagnostics: true));
            Assert.Throws<ArgumentException>(() => new ClassicLenia(4096, 4096, rule));
            Assert.Throws<ArgumentException>(() => new ClassicLenia(W, H,
                rule.WithInteraction(0, new LeniaInteraction(1, 0, 2, 0.1, 0.02, 1))));
            Assert.Throws<ArgumentException>(() => new LeniaRule(3, 1, 1, rule.Interactions));
            Assert.Throws<ArgumentException>(() => rule.WithInteraction(0, new LeniaInteraction(0, 1, 1, 0.1, 0.03, 1, growthId: 1)));
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaRule(3, 1, 2, Enumerable.Repeat(rule.Interactions[0], 65).ToArray()));
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaInteraction(0, 1, 1, 0.1, 0.03, -1));
            var world = new ClassicLenia(W, H, rule);
            Assert.Throws<ArgumentException>(() => world.Reconfigure(LeniaRule.FromDt(3, 0.15, 0.02, 0.1)));
            Assert.Throws<ArgumentException>(() => new AsymptoticLenia(W, H, 3).Reconfigure(rule));
            Assert.Throws<ArgumentException>(() => new FlowLenia(W, H, 3).Reconfigure(rule));
            Assert.Throws<ArgumentException>(() => world.Preview(new LeniaDiagnostics(W, H)));
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaSearchRecipe(world, interaction: 3));
            Assert.Throws<ArgumentOutOfRangeException>(() => new LeniaSearchRecipe(world, channel: 2));
            Assert.Same(rule, world.Rule);
        }
    }
}
