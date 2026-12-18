using System;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaTests
    {
        [Fact]
        public void RingKernelNormalizedAndCentered()
        {
            double[] kernel = RingKernel.Build(64, 64, 13);
            Assert.Equal(64 * 64, kernel.Length);
            Assert.Equal(0.0, kernel[0]); // r = 0 excluded
            double sum = 0.0;
            foreach (double v in kernel)
            {
                Assert.True(v >= 0.0);
                sum += v;
            }
            Assert.True(Math.Abs(sum - 1.0) < 1e-12);
            // wrapped symmetry: K(x) == K(-x) on the torus
            for (int y = 0; y < 64; y++)
                for (int x = 0; x < 64; x++)
                {
                    double mirrored = kernel[((64 - y) % 64) * 64 + (64 - x) % 64];
                    Assert.True(Math.Abs(kernel[y * 64 + x] - mirrored) < 1e-15);
                }
        }

        [Fact]
        public void RingKernelRejectsOversizedRadius()
        {
            Assert.Throws<ArgumentException>(() => RingKernel.Build(16, 16, 8));
        }

        [Theory]
        [InlineData(1)]
        [InlineData(2)]
        [InlineData(3)]
        public void WeightedRingsNormalizeTogetherOnAnOddRectangularGrid(int kernelId)
        {
            const int width = 31, height = 25;
            var rule = new LeniaRule(12, 0.15, 0.015, 10, "1/2,0,1", kernelId, 1);
            double[] kernel = RingKernel.Build(width, height, rule);
            Assert.True(kernel[2] > 0);
            Assert.Equal(2 * kernel[2], kernel[10], 14);
            foreach (int x in new[] { 0, 4, 6, 8, 12, 13 })
                Assert.Equal(0, kernel[x]);
            if (kernelId == 1)
                Assert.Equal(Math.Pow(0.75, 4), kernel[1] / kernel[2], 14);
            if (kernelId == 2)
                Assert.Equal(Math.Exp(4 - 1 / (0.25 * 0.75)), kernel[1] / kernel[2], 14);

            double sum = 0;
            for (int y = 0; y < height; y++)
                for (int x = 0; x < width; x++)
                {
                    double value = kernel[y * width + x];
                    Assert.Equal(value, kernel[((height - y) % height) * width + (width - x) % width]);
                    sum += value;
                }
            Assert.Equal(1.0, sum, 12);
        }

        [Fact]
        public void StepRingAndGrowthIncludeBothEndpoints()
        {
            var rule = new LeniaRule(8, 0.5, 0.125, 10, "1", 3, 3);
            double[] kernel = RingKernel.Build(17, 19, rule);
            Assert.True(kernel[4] > 0);
            for (int x = 0; x <= 8; ++x)
                Assert.Equal(x >= 2 && x <= 6 ? kernel[4] : 0.0, kernel[x]);
            var sim = new ClassicLenia(17, 19, rule);
            Assert.Equal(-1, sim.Growth(Math.BitDecrement(0.375)));
            Assert.Equal(1, sim.Growth(0.375));
            Assert.Equal(1, sim.Growth(0.5));
            Assert.Equal(1, sim.Growth(0.625));
            Assert.Equal(-1, sim.Growth(Math.BitIncrement(0.625)));
        }

        [Fact]
        public void GrowthIsIndependentOfTheKernel()
        {
            var poly = new ClassicLenia(32, 32, new LeniaRule(8, 0.5, 0.125, 10, "1", 2, 1));
            Assert.Equal(1, poly.Growth(0.5));
            Assert.Equal(-1, poly.Growth(0.125));
            Assert.Equal(-1, poly.Growth(0.875));
            Assert.Equal(-1, poly.Growth(1.0));
            Assert.Equal(2 * Math.Pow(0.75, 4) - 1, poly.Growth(0.6875));
            var gaussian = new ClassicLenia(32, 32, new LeniaRule(8, 0.5, 0.125, 10, "1", 1, 2));
            Assert.Equal(1, gaussian.Growth(0.5));
            Assert.Equal(2 * Math.Exp(-0.5) - 1, gaussian.Growth(0.625));
            foreach (int growthId in new[] { 1, 2 })
                foreach (double sigma in new[] { 1e-200, 1e200 })
                {
                    var sim = new ClassicLenia(32, 32, new LeniaRule(8, 0.5, sigma, 10, "1", 1, growthId));
                    Assert.Equal(1, sim.Growth(0.5));
                    Assert.True(double.IsFinite(sim.Growth(1.0)));
                }
        }

        [Fact]
        public void UnsampledAndOverflowingKernelsFailBeforeStepping()
        {
            var gap = new LeniaRule(2, 0.15, 0.015, 10, "1,0", 1, 1);
            Assert.Throws<ArgumentException>(() => new ClassicLenia(32, 32, gap));
            var huge = LeniaRule.FromDt(8, 0.15, 0.015, 0.1, new[] { double.MaxValue }, 3, 3);
            Assert.Throws<ArgumentException>(() => RingKernel.Build(32, 32, huge));
            Assert.Throws<ArgumentOutOfRangeException>(() =>
                LeniaRule.FromDt(8, 0.15, 0.015, 0.1, new[] { double.NaN }, 1, 1));
        }

        [Fact]
        public void ExplicitDtAndCopiedWeightsRoundTrip()
        {
            double[] bands = { 1.0, 0, 1e-12, 1.0 / 3 };
            var rule = LeniaRule.FromDt(12, 0.15, 0.015, 0.013, bands, 1, 1);
            bands[0] = 0;
            Assert.Equal(1.0, rule.Weights[0]);
            Assert.True(rule.HasExplicitDt);
            Assert.Equal(0.013, rule.Dt);
            var restored = LeniaRule.FromDt(rule.Radius, rule.Mu, rule.Sigma,
                rule.Dt, rule.WeightText, rule.KernelId, rule.GrowthId);
            Assert.Equal(rule.Weights, restored.Weights);
            var legacy = new ClassicLenia(35, 32, dt: 0.013);
            var typed = new ClassicLenia(35, 32, LeniaRule.FromDt(13, 0.15, 0.017, 0.013));
            Assert.Equal(0.013, legacy.Dt);
            Assert.Equal(RingKernel.Build(35, 32, 13), RingKernel.Build(35, 32, typed.Rule));
            legacy.Step(3);
            typed.Step(3);
            Assert.True(legacy.State.SequenceEqual(typed.State));
        }

        [Theory]
        [InlineData(1, 1)]
        [InlineData(2, 2)]
        [InlineData(3, 3)]
        [InlineData(1, 3)]
        public void WeightedUpdatesAndFramesAllocateNothingAfterWarmup(int kernelId, int growthId)
        {
            var rule = new LeniaRule(12, 0.28, 0.042, 10, "11/12,11/12,1", kernelId, growthId);
            var sim = new ClassicLenia(31, 32, rule);
            var frame = new double[sim.Width * sim.Height];
            void Run()
            {
                sim.Step(3);
                sim.WriteFrame(frame);
            }
            Run();
            Assert.Equal(0, Allocations.Least(Run));
        }

        [Fact]
        public void EmptyWorldStaysEssentiallyEmpty()
        {
            var zero = new double[32 * 32];
            var classic = new ClassicLenia(32, 32, radius: 8);
            classic.SetState(zero);
            classic.Step(10);
            foreach (double v in classic.State)
                Assert.True(v < 1e-12);

            var asymptotic = new AsymptoticLenia(32, 32, radius: 8);
            asymptotic.SetState(zero);
            asymptotic.Step(10);
            foreach (double v in asymptotic.State)
                Assert.True(v < 1e-12);

            var flow = new FlowLenia(32, 32, radius: 8);
            flow.SetState(zero);
            flow.Step(10);
            foreach (double v in flow.State)
                Assert.Equal(0.0, v);
        }

        [Fact]
        public void ClassicBoundedAndAliveWithDefaults()
        {
            var sim = new ClassicLenia(128, 128); // ctor seeds blobs(40, 0), the Python default
            sim.Step(300);
            var stats = Stats(sim.State);
            Assert.True(stats.Min >= 0.0 && stats.Max <= 1.0);
            Assert.True(stats.Mean > 0.01, "default params should sustain life");
            Assert.True(stats.Std > 0.05, "structure, not uniformity");
        }

        [Fact]
        public void AsymptoticBoundedWithoutClipping()
        {
            var sim = new AsymptoticLenia(96, 96); // 96 is not a power of two: Bluestein path
            sim.SeedBlobs(40, 1);
            sim.Step(200);
            var stats = Stats(sim.State);
            Assert.True(stats.Min >= 0.0 && stats.Max <= 1.0);
            Assert.True(stats.Std > 0.05);
        }

        [Fact]
        public void FlowConservesMassAndClumps()
        {
            var sim = new FlowLenia(128, 128); // ctor seeds soup(0.5, 0), the Python default
            var before = Stats(sim.State);
            sim.Step(100);
            var after = Stats(sim.State);
            Assert.True(
                Math.Abs(after.Sum - before.Sum) / before.Sum < 1e-9,
                "flow must conserve mass");
            Assert.True(after.Std > before.Std * 1.5, "soup should aggregate into clumps");
        }

        [Fact]
        public void Determinism()
        {
            var a = new ClassicLenia(64, 64);
            var b = new ClassicLenia(64, 64);
            a.SeedBlobs(40, 9);
            b.SeedBlobs(40, 9);
            a.Step(20);
            b.Step(20);
            Assert.Equal(a.State.ToArray(), b.State.ToArray());
        }

        private static (double Min, double Max, double Sum, double Mean, double Std) Stats(
            ReadOnlySpan<double> values)
        {
            double min = double.PositiveInfinity, max = double.NegativeInfinity, sum = 0, sumSq = 0;
            foreach (double v in values)
            {
                min = Math.Min(min, v);
                max = Math.Max(max, v);
                sum += v;
                sumSq += v * v;
            }
            double mean = sum / values.Length;
            return (min, max, sum, mean, Math.Sqrt(sumSq / values.Length - mean * mean));
        }
    }
}
