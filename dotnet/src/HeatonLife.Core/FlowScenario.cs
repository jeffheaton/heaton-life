using System;
using System.Threading;

namespace HeatonLife
{
    /// <summary>Paired disturbance results and external mass ledger (spec/lenia-flow.md).</summary>
    public readonly struct FlowScore
    {
        public double Robustness { get; }
        public double Recovery { get; }
        public double Progress { get; }
        public double Mass { get; }
        public double Injected { get; }
        public double Removed { get; }
        public double Residual { get; }

        internal FlowScore(double robustness, double recovery, double progress, FlowLenia original, FlowLenia result)
        {
            Robustness = robustness;
            Recovery = recovery;
            Progress = progress;
            Mass = result.Mass;
            Injected = result.Injected - original.Injected;
            Removed = result.Removed - original.Removed;
            Residual = Mass - original.Mass - Injected + Removed;
        }
    }

    /// <summary>Selected transport setting, validation scores and replayable winner.</summary>
    public sealed class FlowSearchResult
    {
        public double Diffusion => World.Transport.Diffusion;
        public double Training { get; }
        public double HeldOut { get; }
        public FlowLenia World { get; }

        internal FlowSearchResult(double training, double heldOut, FlowLenia world)
        {
            Training = training;
            HeldOut = heldOut;
            World = world;
        }
    }

    /// <summary>Control, perturbation and held-out obstacle comparisons, per spec/lenia-flow.md.</summary>
    public static class FlowScenario
    {
        private static double Distance(FlowLenia world, int targetX, int targetY)
        {
            int w = world.Width, h = world.Height;
            double maximum = Math.Sqrt((double)w * w + (double)h * h);
            double weighted = 0, mass = 0;
            for (int i = 0; i < world.State.Length; i++)
            {
                double value = world.State[i];
                if (value == 0) continue;
                int x = Math.Abs(i % w - targetX), y = Math.Abs(i / w % h - targetY);
                if (world.Transport.Boundary == "torus")
                {
                    x = Math.Min(x, w - x);
                    y = Math.Min(y, h - y);
                }
                weighted += value * Math.Sqrt((double)x * x + (double)y * y);
                mass += value;
            }
            return mass == 0 ? 1 : weighted / mass / maximum;
        }

        private static double Similarity(ReadOnlySpan<double> a, ReadOnlySpan<double> b)
        {
            double total = 0, difference = 0;
            for (int i = 0; i < a.Length; i++)
            {
                total += a[i] + b[i];
                difference += Math.Abs(a[i] - b[i]);
            }
            return total == 0 ? 0 : 1 - difference / total;
        }

        public static FlowScore Run(FlowLenia source, int steps, int targetX, int targetY, string layout = "open",
            CancellationToken cancellationToken = default) =>
            Evaluate(source, steps, targetX, targetY, layout, null, null, cancellationToken).First;

        private static FlowLenia Treatment(FlowLenia source, string layout, double? diffusion)
        {
            int h = source.Height;
            int center = layout switch
            {
                "open" => -1,
                "upper" => h / 4,
                "lower" => 3 * h / 4,
                "center" => h / 2,
                _ => throw new ArgumentException("Unknown obstacle layout.", nameof(layout))
            };
            var test = source.Fork(diffusion);
            if (center >= 0)
                for (int y = 0; y < h; ++y)
                    if (Math.Abs(y - center) > h / 8)
                        test.SetWall(source.Width / 2, y);
            return test;
        }

        // Both treatments see exactly the same event-free control. Direct forks avoid a
        // separate copy of the candidate and leave one FFT plan per advancing world.
        private static (FlowScore First, FlowScore Second) Evaluate(FlowLenia source, int steps, int targetX,
            int targetY, string first, string? second, double? diffusion, CancellationToken token)
        {
            token.ThrowIfCancellationRequested();
            if (source == null) throw new ArgumentNullException(nameof(source));
            if (steps < 1 || steps > 100000 || source.Generation > int.MaxValue - steps)
                throw new ArgumentOutOfRangeException(nameof(steps));
            if ((uint)targetX >= source.Width || (uint)targetY >= source.Height)
                throw new ArgumentException("Target outside the Flow world.");
            var a = Treatment(source, first, diffusion);
            token.ThrowIfCancellationRequested();
            var b = second == null ? null : Treatment(source, second, diffusion);
            token.ThrowIfCancellationRequested();
            var control = source.Fork(diffusion);
            control.ClearEvents();
            double sumA = 0, finalA = 0, sumB = 0, finalB = 0;
            for (int i = 0; i < steps; i++)
            {
                token.ThrowIfCancellationRequested();
                control.Step();
                token.ThrowIfCancellationRequested();
                a.Step();
                finalA = Similarity(control.State, a.State);
                sumA += finalA;
                if (b == null) continue;
                token.ThrowIfCancellationRequested();
                b.Step();
                finalB = Similarity(control.State, b.State);
                sumB += finalB;
            }
            double initial = Distance(source, targetX, targetY);
            return (new FlowScore(sumA / steps, finalA, initial - Distance(a, targetX, targetY), source, a),
                b == null ? default : new FlowScore(sumB / steps, finalB, initial - Distance(b, targetX, targetY), source, b));
        }

        public static FlowSearchResult Search(FlowLenia source, int steps, int targetX, int targetY, string objective,
            CancellationToken cancellationToken = default)
        {
            cancellationToken.ThrowIfCancellationRequested();
            if (source == null) throw new ArgumentNullException(nameof(source));
            if (objective != "robustness" && objective != "recovery" && objective != "progress")
                throw new ArgumentException("Unknown Flow objective.", nameof(objective));
            double Value(FlowScore score) => objective == "robustness" ? score.Robustness :
                objective == "recovery" ? score.Recovery : score.Progress;
            double Average(double diffusion, string first, string second)
            {
                var scores = Evaluate(source, steps, targetX, targetY, first, second, diffusion, cancellationToken);
                return (Value(scores.First) + Value(scores.Second)) / 2;
            }
            double best = double.NegativeInfinity, winner = 0.5;
            for (double diffusion = 0.5; diffusion <= 1.5; diffusion += 0.5)
            {
                double training = Average(diffusion, "open", "upper");
                if (training <= best + 1e-12) continue;
                best = training;
                winner = diffusion;
            }
            double heldOut = Average(winner, "lower", "center");
            cancellationToken.ThrowIfCancellationRequested();
            return new FlowSearchResult(best, heldOut, source.Fork(winner));
        }
    }
}
