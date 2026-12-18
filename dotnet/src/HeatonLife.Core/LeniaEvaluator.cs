using System;
using System.Threading;

namespace HeatonLife
{
    /// <summary>
    /// Evaluate private, ordinary worlds and their LeniaTracker samples. Only summaries
    /// need to survive a trial (spec/lenia-search.md).
    /// </summary>
    internal sealed class LeniaEvaluator
    {
        // One owner per logical worker. The public replay APIs still return independent
        // worlds. Evaluation reuses the same world, FFT plan, spectra and label arrays.
        private readonly LeniaBase _world;
        private readonly LeniaTracker _tracker;
        private readonly double[] _cells;

        internal LeniaEvaluator(LeniaCandidate first)
        {
            var recipe = first.Recipe;
            _world = recipe.Open(first.Rule, recipe.Initial);
            _tracker = new LeniaTracker(recipe.Width, recipe.Height, recipe.Interval, channel: recipe.Channel);
            _cells = recipe.MutateCells || recipe.ValidationSeeds.Count > 0
                ? new double[recipe.Initial.Length] : Array.Empty<double>();
        }

        internal LeniaResult Evaluate(LeniaCandidate candidate, CancellationToken token)
        {
            LeniaSearchRecipe recipe = candidate.Recipe;
            if (_world.Rule != candidate.Rule) _world.Reconfigure(candidate.Rule);
            var runs = new LeniaEvidence[1 + recipe.ValidationSeeds.Count];
            for (int i = 0; i < runs.Length; i++)
            {
                token.ThrowIfCancellationRequested();
                if (i == 0 && candidate.EditIndex < 0)
                    _world.Reset();
                else
                {
                    // Replace density against the original local strengths, walls and ledger.
                    if (recipe.IsExtendedFlow) _world.Reset();
                    candidate.PrepareTrial(_cells, i == 0 ? null : recipe.ValidationSeeds[i - 1]);
                    _world.SetState(_cells, recipe.Generation, keepStart: true);
                }
                _tracker.Reset();
                runs[i] = Measure(_world, _tracker, recipe, token);
            }
            return new LeniaResult(candidate, runs);
        }

        private static LeniaEvidence Measure(LeniaBase world, LeniaTracker tracker, LeniaSearchRecipe recipe, CancellationToken token)
        {
            var split = new SplitCheck(world.Width, world.Height, world.Radius);
            int count = 0;
            double localization = 0, totalArea = 0, path = 0;
            double minMass = double.PositiveInfinity, maxMass = double.NegativeInfinity;
            bool centered = true, extinct = false, runaway = false;
            LeniaSample? last = null;
            for (int i = 0; i <= recipe.Horizon; ++i)
            {
                token.ThrowIfCancellationRequested();
                if (i > 0) world.Step();
                if (i < recipe.Warmup || i % recipe.Interval != 0) continue;
                LeniaSample s = tracker.Observe(world)!;
                count++;
                totalArea += s.Area;
                minMass = Math.Min(minMass, s.Mass);
                maxMass = Math.Max(maxMass, s.Mass);
                centered &= s.X.HasValue && s.Y.HasValue;
                if (s.Speed.HasValue) path += s.Speed.Value * (s.Time - last!.Time);
                extinct |= s.Extinct;
                runaway |= s.Runaway;
                int largest = 0;
                foreach (var body in s.Components) largest = Math.Max(largest, body.Area);
                if (s.Area > 0) localization += (1 - (double)s.Area / (world.Width * world.Height)) * largest / s.Area;
                split.Observe(s, tracker.Labels);
                last = s;
            }
            LeniaSample final = last!;
            double dx = final.DisplacementX ?? 0, dy = final.DisplacementY ?? 0;
            double net = centered ? Math.Sqrt(dx * dx + dy * dy) : 0;
            double speed = net / ((recipe.Horizon - recipe.Warmup) * world.Dt);
            double direction = path > 0 ? Math.Min(1, net / path) : 0;
            double minimum = double.PositiveInfinity;
            foreach (double value in world.Plane(recipe.Channel)) minimum = Math.Min(minimum, value);
            bool uniform = final.Peak - minimum <= 1e-9;
            localization /= count;
            double confidence = final.Confidence ?? 0, period = final.Period ?? 0;
            int lag = (int)Math.Round(period / (recipe.Interval * world.Dt));
            if (!Repeats(tracker.History, lag)) period = confidence = 0;
            double score = LeniaEvidence.Fitness(recipe.Objective, speed, direction, confidence,
                period, minMass, maxMass, localization, extinct, runaway, uniform, split.Verified);
            return new LeniaEvidence(totalArea / count, speed, path, direction, final.Mass, final.Peak,
                final.Area, final.Components.Count, confidence, period, minMass,
                maxMass, localization, extinct, runaway, uniform, split.Verified, score);
        }

        // A drift can have a high short-lag correlation. Require three nontrivial
        // cycles whose pointwise differences stay small relative to their amplitude.
        internal static bool Repeats(ReadOnlySpan<(double Mass, double Time)> history, int lag)
        {
            if (lag < 2 || lag > history.Length / 3) return false;
            int start = history.Length - 3 * lag;
            double minAmplitude = double.PositiveInfinity, scale = 1e-12;
            for (int cycle = start; cycle < history.Length; cycle += lag)
            {
                double low = double.PositiveInfinity, high = double.NegativeInfinity;
                for (int i = cycle; i < cycle + lag; i++)
                {
                    double value = history[i].Mass;
                    low = Math.Min(low, value);
                    high = Math.Max(high, value);
                    scale = Math.Max(scale, Math.Abs(value));
                }
                minAmplitude = Math.Min(minAmplitude, high - low);
            }
            if (minAmplitude <= 1e-5 * scale) return false;
            for (int i = start + lag; i < history.Length; i++)
                if (Math.Abs(history[i].Mass - history[i - lag].Mass) > 0.25 * minAmplitude)
                    return false;
            return true;
        }

        /// <summary>
        /// Reject brief fragments and unrelated bodies. An eligible pair must begin
        /// with a single-parent split and satisfy every check through the final sample.
        /// </summary>
        internal sealed class SplitCheck
        {
            private readonly int _width, _height, _depth;
            private readonly double _separation;
            private int _previousCount, _a, _b, _length;

            internal SplitCheck(int width, int height, int radius, int depth = 1)
            {
                _width = width;
                _height = height;
                _depth = depth;
                _separation = Math.Max(3, radius / 2.0);
            }

            internal bool Verified => _length >= 3;

            internal void Observe(LeniaSample sample, ReadOnlySpan<int> labels)
            {
                bool start = _previousCount == 1 && sample.Splits.Count == 1;
                var bodies = sample.Components;
                _previousCount = bodies.Count;
                if ((start || _length != 0) && bodies.Count == 2 && bodies[0].Area >= 4 && bodies[1].Area >= 4)
                {
                    int a = Math.Min(bodies[0].Id, bodies[1].Id);
                    int b = Math.Max(bodies[0].Id, bodies[1].Id);
                    if (a != b && (start || (_a == a && _b == b)) &&
                        Separate(labels.IndexOf(a), labels.IndexOf(b), sample.Topology == "wall"))
                    {
                        _a = a;
                        _b = b;
                        _length = start ? 1 : _length + 1;
                        return;
                    }
                }
                _length = 0;
            }

            private bool Separate(int first, int second, bool wall)
            {
                int dx = Math.Abs(first % _width - second % _width);
                int dy = Math.Abs(first / _width % _height - second / _width % _height);
                int dz = Math.Abs(first / (_width * _height) - second / (_width * _height));
                if (!wall)
                {
                    dx = Math.Min(dx, _width - dx);
                    dy = Math.Min(dy, _height - dy);
                    dz = Math.Min(dz, _depth - dz);
                }
                return dx * dx + dy * dy + dz * dz >= _separation * _separation;
            }
        }
    }
}
