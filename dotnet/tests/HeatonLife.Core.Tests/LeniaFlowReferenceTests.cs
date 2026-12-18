using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaFlowReferenceTests
    {
        [Fact]
        public void LeniaFlowScenarioReplaysNoiseAndHoldsBackTwoLayouts()
        {
            var world = FlowLenia.Example();
            world.SetResource(26, 32, 0.027);
            world.SetResource(38, 32, -0.019);
            world.Schedule(new FlowEvent(3, "inject", 29, 32, 1.25));
            world.Schedule(new FlowEvent(6, "drain", 39, 32, 1.8));
            world.Schedule(new FlowEvent(9, "noise", 0, 0, 0.00025, 153));
            world.Schedule(new FlowEvent(12, "drain", 29, 32, 2));
            world.Schedule(new FlowEvent(12, "inject", 29, 32, 0.625));
            world.SetStart();
            byte[] original = LeniaExperiment.Write(world);
            var treatment = FlowScenario.Run(world, 16, 49, 32, "upper");
            Assert.True(Math.Abs(treatment.Residual) < 1e-9 * world.Mass);
            Assert.True(Math.Abs(treatment.Injected - 2.813071922353411) < 1e-6);
            Assert.True(Math.Abs(treatment.Removed - 1.022617154292945) < 1e-6);
            Assert.True(Math.Abs(treatment.Mass - 98.99045476806042) < 1e-6);

            void Check(string objective, double diffusion, double train, double heldOut)
            {
                var result = FlowScenario.Search(world, 16, 49, 32, objective);
                Assert.True(result.Diffusion == diffusion);
                Assert.True(Math.Abs(result.Training - train) < 1e-6);
                Assert.True(Math.Abs(result.HeldOut - heldOut) < 1e-6);
                Assert.True(LeniaExperiment.Write(world).SequenceEqual(original));
                Console.WriteLine($"Flow benchmark {objective} {result.Diffusion:R} {result.Training:R} {result.HeldOut:R}");
            }
            Check("robustness", 1.0, 0.8700656196164513, 0.870063844797498);
            Check("recovery", 0.5, 0.7241308320519424, 0.724205543319832);
            Check("progress", 0.5, -0.010009449713810263, -0.010008579645505056);
        }

        [Theory]
        [InlineData("single")]
        [InlineData("coupled")]
        [InlineData("embedded")]
        [InlineData("boundary")]
        public void LeniaFlowMatchesPlantecCpu(string name)
        {
            using var archive = ZipFile.OpenRead(Path.Combine(TestPaths.VectorRoot(),
                "lenia-flow-environments", "plantec-fields.zip"));
            byte[] Read(string file)
            {
                var entry = archive.GetEntry(file) ?? throw new InvalidDataException(file);
                using var reader = new BinaryReader(entry.Open());
                return reader.ReadBytes(checked((int)entry.Length));
            }

            double maxError = 0, maxDrift = 0;
            void Compare(string file, ReadOnlySpan<double> values, int generation)
            {
                var expected = StateCodec.BytesToDoubles(Read(file));
                Assert.True(expected.Length == values.Length);
                for (int i = 0; i < values.Length; i++)
                {
                    double delta = Math.Abs(values[i] - expected[i]);
                    if (!(delta <= (generation == 0 ? 0 : 1e-6)) || values[i] < 0)
                        Assert.Fail($"{file}, offset {i}, expected {expected[i]:R}, found {values[i]:R}");
                    maxError = Math.Max(maxError, delta);
                }
            }

            var world = (FlowLenia)LeniaExperiment.Read(Read(name + ".hlenia")).World;
            Assert.True(world.IsExtended);
            double[] initial = world.State.ToArray();
            var masses = new double[world.Channels];
            for (int c = 0; c < masses.Length; c++) masses[c] = world.Plane(c).ToArray().Sum();

            foreach (int g in new[] { 0, 1, 5, 10 })
            {
                if (world.Generation < g) world.Step(g - world.Generation);
                Compare($"{name}-{g}.f64", world.State, g);
                if (name == "embedded") Compare($"{name}-{g}-p.f64", world.Parameters, g);
                else Assert.True(world.Parameters.IsEmpty);
                for (int c = 0; c < masses.Length; c++)
                {
                    double drift = Math.Abs(world.Plane(c).ToArray().Sum() / masses[c] - 1);
                    Assert.True(drift <= 1e-9);
                    maxDrift = Math.Max(maxDrift, drift);
                }
                if (g == 5)
                {
                    var restored = (FlowLenia)LeniaExperiment.Read(LeniaExperiment.Write(world)).World;
                    restored.Step();
                    world.Step();
                    Assert.True(world.State.SequenceEqual(restored.State));
                    Assert.True(world.Parameters.SequenceEqual(restored.Parameters));
                    world = restored;
                }
            }
            world.Reset();
            Assert.True(world.Generation == 0 && world.State.SequenceEqual(initial));
            if (name == "embedded") Compare("embedded-0-p.f64", world.Parameters, 0);
            Console.WriteLine($"{name} maximum field error {maxError:R}, relative mass drift {maxDrift:R}");
        }
    }
}
