using System;
using System.Globalization;
using System.IO;
using System.Linq;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Behavior, observation and controlled pairs (spec/lenia-behavior.md).</summary>
    public class LeniaBehaviorTests
    {
        [Fact]
        public void ObservingAll530CatalogWorldsLeavesEveryBitOfTheUpdateIntact()
        {
            var diagnostics = new LeniaDiagnostics(256, 256);
            var tracker = new LeniaTracker(256, 256);
            Assert.Equal(530, LeniaCatalog.BuiltIn.Count);
            foreach (var item in LeniaCatalog.BuiltIn)
            {
                tracker.Reset();
                var world = item.CreateWorld();
                var control = item.CreateWorld();
                var before = tracker.Observe(world)!;
                Assert.Equal(item.Id, before.SpecimenId);
                world.Preview(diagnostics);
                Assert.True(world.State.SequenceEqual(control.State), item.Id);
                Assert.True(world.State.SequenceEqual(diagnostics.Current), item.Id);
                Assert.Equal(0, world.Generation);
                Assert.Equal(1, diagnostics.Kernel.Sum(), 11);
                control.Step();
                Assert.True(control.State.SequenceEqual(diagnostics.Next), item.Id);
                world.StepObserved(diagnostics);
                var after = tracker.Observe(world)!;
                Assert.Equal(0, diagnostics.InputGeneration);
                Assert.Equal(1, after.Generation);
                Assert.Equal(item.Rule.Dt, after.Time);
                Assert.True(world.State.SequenceEqual(control.State), item.Id);
                Assert.True(world.State.SequenceEqual(diagnostics.Next), item.Id);
                Assert.True(world.CopyStart().AsSpan().SequenceEqual(diagnostics.Current), item.Id);
            }
        }

        [Theory]
        [InlineData("classic")]
        [InlineData("asymptotic")]
        [InlineData("flow")]
        public void DiagnosticsCaptureTheActualUpdateWithoutChangingOrAllocating(string family)
        {
            const int w = 19, h = 16;
            LeniaBase Create() => family switch
            {
                "flow" => new FlowLenia(w, h, radius: 5),
                "asymptotic" => new AsymptoticLenia(w, h, radius: 5),
                _ => new ClassicLenia(w, h, radius: 5)
            };
            var world = Create();
            var control = Create();
            bool flow = world is FlowLenia;
            var output = new LeniaDiagnostics(w, h, flow);
            Assert.Throws<ArgumentException>(() => world.StepObserved(new LeniaDiagnostics(h, w, flow)));
            Assert.Throws<ArgumentException>(() => world.StepObserved(new LeniaDiagnostics(w, h, !flow)));
            Assert.Equal(0, world.Generation);
            world.Step(3);
            control.Step(3);
            world.Preview(output);
            Assert.Equal(3, output.InputGeneration);
            Assert.True(world.State.SequenceEqual(control.State));
            Assert.Equal(RingKernel.Build(w, h, world.Rule), output.Kernel);
            // Directly evaluate one wrapped potential independently of the FFT.
            double direct = 0;
            for (int y = 0; y < h; ++y)
                for (int x = 0; x < w; ++x)
                    direct += output.Kernel[y * w + x] * output.Current[((h - y) % h) * w + (w - x) % w];
            Assert.Equal(direct, output.Potential[0], 11);
            control.Step();
            Assert.True(control.State.SequenceEqual(output.Next));
            world.StepObserved(output);
            Assert.True(control.State.SequenceEqual(world.State));
            for (int i = 0; i < output.Change.Length; ++i)
            {
                Assert.Equal(world.Growth(output.Potential[i]), output.Growth[i]);
                Assert.Equal(world.State[i] - output.Current[i], output.Change[i]);
            }
            if (flow)
            {
                double alpha = Math.Min(1, Math.Pow(output.Current[0] / ((FlowLenia)world).Theta, 2));
                double Force(int left, int right) =>
                    (1 - alpha) * (output.Growth[right] - output.Growth[left]) * 0.5 -
                    alpha * (output.Current[right] - output.Current[left]) * 0.5;
                Assert.Equal(Force(w - 1, 1), output.VelocityX[0], 12);
                Assert.Equal(Force(w * (h - 1), w), output.VelocityY[0], 12);
                Assert.Equal(output.Current.Sum(), output.Transported.Sum(), 10);
                Assert.True(control.State.SequenceEqual(output.Transported));
            }
            else Assert.Empty(output.Transported);

            var frame = new double[w * h];
            void Exercise()
            {
                world.Step();
                world.Preview(output);
                world.StepObserved(output);
                world.WriteFrame(frame);
            }
            Exercise();
            Assert.Equal(0, Allocations.Least(Exercise));
        }

        [Fact]
        public void FlowDensityAboveOneSurvivesBrushFileMeasurementsAndDisplay()
        {
            var world = new FlowLenia(16, 16, radius: 4);
            world.SetState(new double[256]);
            world.SetCell(0, 0, 2.75);
            world.SetCell(1, 0, 0.55);
            var restored = LeniaExperiment.Read(LeniaExperiment.Write(world)).World;
            Assert.Equal(2.75, restored.State[0]);
            var frame = restored.Frame();
            Assert.Equal(1, frame[0]);
            Assert.Equal(0.2, frame[1], 14);
            var sample = new LeniaTracker(16, 16).Observe(restored)!;
            Assert.Equal(2.75, sample.Peak);
            Assert.Equal(3.30, sample.Mass, 14);
            Assert.Equal(2, sample.Area);
            var output = new double[3];
            Assert.Equal(0.25, LeniaDiagnostics.Normalize(new[] { -0.25, 0, 0.25 }, output, signed: true, fit: true));
            Assert.Equal(new[] { 0, 0.5, 1 }, output);
            Assert.Equal(1, LeniaDiagnostics.Normalize(new double[3], output, signed: true, fit: true));
            Assert.All(output, v => Assert.Equal(0.5, v));
        }

        [Fact]
        public void SharedMovingTraceUnwrapsAcrossTheSeamAndRecoversTheMassPeriod()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "lenia-behavior", "trace.csv");
            var tracker = new LeniaTracker(16, 16);
            foreach (var line in File.ReadLines(path).Skip(1))
            {
                var fields = line.Split(',');
                double Read(int i) => double.Parse(fields[i], CultureInfo.InvariantCulture);
                int g = (int)Read(0);
                var frame = new double[256];
                frame[16 * (int)Read(3) + (int)Read(2)] = Read(4);
                var sample = tracker.Measure(frame, g, Read(1));
                Assert.Equal(Read(2), sample.X!.Value, 12);
                Assert.Equal(Read(3), sample.Y!.Value, 12);
                Assert.Equal(Read(4), sample.Mass);
                Assert.Equal(g, sample.DisplacementX!.Value, 12);
                Assert.Equal(0, sample.DisplacementY!.Value);
                if (fields[5].Length == 0) Assert.Null(sample.Speed);
                else Assert.Equal(Read(5), sample.Speed!.Value, 12);
                if (fields[6].Length == 0) Assert.Null(sample.Period);
                else
                {
                    Assert.Equal(Read(6), sample.Period);
                    Assert.Equal(1, sample.Confidence);
                }
                Assert.Null(sample.Orientation);
            }
            Assert.Equal(8, tracker.Last!.Generation);
            Assert.Null(tracker.Measure(new double[256], 9, 2.25, revision: 1).Period);
        }

        [Fact]
        public void AmbiguityAndEmptyWorldsBreakTheTrajectory()
        {
            var tracker = new LeniaTracker(8, 8, threshold: 0.25);
            var field = new double[64];
            var empty = tracker.Measure(field, 0, 0);
            Assert.True(empty.Extinct);
            Assert.Null(empty.X);
            Assert.Null(empty.Speed);
            Assert.Empty(empty.Components);
            Array.Fill(field, 0.25);
            Assert.True(tracker.Measure(field, 1, 1).Extinct);
            Array.Fill(field, 1.0);
            var full = tracker.Measure(field, 2, 2);
            Assert.True(full.Runaway);
            Assert.Null(full.X);
            Assert.Null(full.Y);
            Assert.Null(full.Orientation);
            Array.Clear(field);
            field[0] = 1;
            field[4] = 1;
            Assert.Null(tracker.Measure(field, 3, 3).X);
            field[0] = 0;
            var localized = tracker.Measure(field, 4, 4);
            Assert.Equal(0, localized.DisplacementX);
            Assert.Null(localized.Speed);
            field[4] = 123456.1;
            for (int g = 5; g < 210; ++g)
            {
                var still = tracker.Measure(field, g, g, revision: 1);
                Assert.Equal(0, still.Speed);
                Assert.Null(still.Heading);
                Assert.Null(still.Period);
                Assert.Null(still.Confidence);
            }
            field[0] = double.NaN;
            Assert.Throws<ArgumentException>(() => tracker.Measure(field, 210, 210));
            Assert.Equal(209, tracker.Last!.Generation);
        }

        [Fact]
        public void SmoothGrowthAndDecayNeverQualifyAsPeriodic()
        {
            var tracker = new LeniaTracker(1, 1);
            for (int g = 0; g < 200; ++g)
            {
                double mass = g < 100 ? g * 0.01 : (200 - g) * 0.01;
                var sample = tracker.Measure(new[] { mass }, g, g * 0.25);
                Assert.Null(sample.Period);
                Assert.Null(sample.Confidence);
            }
        }

        [Fact]
        public void WrappedComponentIdsSplitMergeAndTrackOrientation()
        {
            var tracker = new LeniaTracker(8, 8);
            var field = new double[64];
            field[7] = field[0] = field[1] = 1;
            var initial = tracker.Measure(field, 0, 0);
            Assert.Equal(0, initial.Orientation);
            Assert.Equal(3, Assert.Single(initial.Components).Area);
            field[0] = 0;
            var split = tracker.Measure(field, 1, 1);
            Assert.Equal(new[] { 1 }, split.Splits);
            Assert.Equal(new[] { 1, 2 }, split.Components.Select(c => c.Id));
            Assert.Equal(2, tracker.Labels[7]);
            field[0] = 1;
            var merged = tracker.Measure(field, 2, 2);
            Assert.Equal(new[] { 1 }, merged.Merges);
            Assert.Equal(1, Assert.Single(merged.Components).Id);
            Assert.Equal(2, split.Components.Count);
            field[7] = field[1] = 0;
            field[63] = field[9] = 1;
            var rotated = tracker.Measure(field, 3, 2.5);
            Assert.Equal(Math.PI / 4, rotated.Orientation!.Value, 12);
            Assert.Equal(Math.PI / 2, rotated.AngularSpeed!.Value, 12);
            Assert.Equal(1, Assert.Single(rotated.Components).Id);
            field[57] = field[15] = 1;
            Assert.Null(tracker.Measure(field, 4, 3).Orientation);
            tracker.Reset();
            Assert.True(tracker.Labels.IsEmpty);
            Assert.Null(tracker.Last);
        }

        [Fact]
        public void GenerationCadenceIntegratesRuleChangesAndExportsTheirMetadata()
        {
            var source = new FlowLenia(16, 16, radius: 3, dt: 0.25);
            var tracker = new LeniaTracker(16, 16, cadence: 3);
            Assert.Equal(0, tracker.Observe(source)!.Revision);
            source.Step();
            Assert.Null(tracker.Observe(source));
            source.Reconfigure(LeniaRule.FromDt(3, 0.3, 0.08, 0.1), theta: 0.7);
            source.Step(2);
            var sample = tracker.Observe(source, " =1,\"test\"", uint.MaxValue)!;
            Assert.Equal(0.45, sample.Time, 14);
            Assert.Equal(1, sample.Revision);
            Assert.Equal(3, sample.Cadence);
            string csv = LeniaTracker.ToCsv(new[] { sample }, "A");
            Assert.Contains("units,arm\n", csv);
            Assert.Contains("\"' =1,\"\"test\"\"\"", csv);
            Assert.Contains(",4294967295,1,0.05,0.8,", csv);
            Assert.EndsWith("cell|sim_time|rad,\"A\"\n", csv);
            source.Step(4);
            Assert.Throws<ArgumentException>(() => tracker.Observe(source));
            Assert.Same(sample, tracker.Last);
        }

        [Fact]
        public void OrbiumControlAndEditedMeasurementsMatchChanAtEveryGeneration()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "lenia-behavior", "orbium.csv");
            string[] rows = File.ReadAllLines(path);
            Assert.Equal("arm,generation,elapsed,sigma,mass,area,peak,sha256", rows[0]);
            Assert.Equal(103, rows.Length);
            var source = LeniaCatalog.Get("chan-5eee3cb8e158551d").CreateWorld();
            source.Step(150);
            var rule = source.Rule;
            Assert.Equal(320, rule.T);
            Assert.Equal(0.004, rule.Sigma);
            var variant = new LeniaRule(rule.Radius, rule.Mu, 0.005, rule.T, rule.WeightText, rule.KernelId, rule.GrowthId);
            var pair = new LeniaComparison(source, variant, threshold: 0.05);

            void Check(int row, string arm, LeniaBase world, LeniaSample sample)
            {
                string[] fields = rows[row].Split(',');
                double Read(int i) => double.Parse(fields[i], CultureInfo.InvariantCulture);
                Assert.Equal(arm, fields[0]);
                Assert.Equal(int.Parse(fields[1], CultureInfo.InvariantCulture), sample.Generation);
                Assert.Equal(Read(2), sample.Time, 12);
                Assert.Equal(Read(3), world.Sigma);
                Assert.InRange(Math.Abs(Read(4) - sample.Mass), 0, 1e-6);
                Assert.Equal(int.Parse(fields[5], CultureInfo.InvariantCulture), sample.Area);
                Assert.InRange(Math.Abs(Read(6) - sample.Peak), 0, 1e-6);
            }

            for (int step = 0; step <= 50; ++step)
            {
                if (step > 0) pair.Step();
                Check(1 + step, "A", pair.A, pair.SampleA);
                Check(52 + step, "B", pair.B, pair.SampleB);
            }
        }

        [Fact]
        public void ControlledComparisonKeepsOneVariableAndRestoresItsImmutableAnchor()
        {
            var source = LeniaCatalog.Get("chan-5eee3cb8e158551d").CreateWorld();
            source.Step(3);
            double[] anchor = source.State.ToArray();
            var pair = new LeniaComparison(source, source.Rule);
            source.SetCell(0, 0, 1);
            for (int step = 1; step <= 6; ++step)
            {
                pair.Step();
                Assert.True(pair.A.State.SequenceEqual(pair.B.State));
                Assert.Equal(pair.SampleA.Mass, pair.SampleB.Mass);
                Assert.Equal(step + 3, pair.SampleA.Generation);
                Assert.Equal("chan-5eee3cb8e158551d", pair.SampleB.SpecimenId);
            }
            pair.A.SetCell(0, 0, 0.123456);
            Assert.NotEqual(pair.A.State[0], pair.B.State[0]);
            pair.B.SetStart();
            pair.Reset();
            Assert.True(pair.A.State.SequenceEqual(anchor));
            Assert.True(pair.B.State.SequenceEqual(anchor));
            Assert.Equal(3, pair.A.Generation);
            Assert.Equal(0, pair.SampleB.Time);
            Assert.Equal(1, source.State[0]);
            var twoChanges = new LeniaRule(13, 0.04, 0.005, 320, "1", 1, 1);
            Assert.Throws<ArgumentException>(() => new LeniaComparison(source, twoChanges));
        }

        [Fact]
        public void TimeAlignmentReportsActualTimesAndNeverInterpolates()
        {
            var source = new ClassicLenia(16, 16, radius: 3);
            var pair = new LeniaComparison(source, LeniaRule.FromDt(3, 0.15, 0.017, 0.15));
            pair.Step(3, byTime: true);
            Assert.Equal(3, pair.A.Generation);
            Assert.Equal(2, pair.B.Generation);
            Assert.Equal(pair.SampleA.Time, pair.SampleB.Time, 12);
            pair.Step(byTime: true);
            Assert.Equal(0.4, pair.SampleA.Time, 12);
            Assert.Equal(0.45, pair.SampleB.Time, 12);
            pair.Reset();
            pair.Step(3);
            Assert.Equal(3, pair.B.Generation);
            var fast = new LeniaComparison(source, LeniaRule.FromDt(3, 0.15, 0.017, 1e-10));
            Assert.Throws<ArgumentException>(() => fast.Step(byTime: true));
            Assert.Equal(0, fast.A.Generation);
            Assert.Equal(0, fast.B.Generation);
        }

        [Theory]
        [InlineData("lenia-classic", "lenia-asymptotic")]
        [InlineData("lenia-flow", "lenia-classic")]
        [InlineData("lenia-asymptotic", "lenia-flow")]
        public void CrossVariantExperimentsUseOneDeclaredFieldWithNoZooIdentity(string a, string b)
        {
            var field = new double[16 * 19];
            field[0] = 0.4;
            var pair = LeniaComparison.FromField(16, 19, field, a, b);
            Assert.True(pair.A.State.SequenceEqual(pair.B.State));
            Assert.True(pair.A.Rule.Matches(pair.B.Rule));
            Assert.Equal("", pair.SampleA.SpecimenId);
            Assert.Equal(a, pair.SampleA.Family);
            Assert.Equal(b, pair.SampleB.Family);
            field[0] = 1.1;
            Assert.Throws<ArgumentException>(() => LeniaComparison.FromField(16, 19, field, a, b));
            pair.Step(3);
            Assert.False(pair.A.State.SequenceEqual(pair.B.State));
            pair.Reset();
            Assert.Equal(0.4, pair.A.State[0]);
            Assert.Equal(0.4, pair.B.State[0]);
        }
    }
}
