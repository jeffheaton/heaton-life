using System;
using System.Collections.Generic;
using System.Threading;

namespace HeatonLife
{
    /// <summary>
    /// Full-volume samples for the shared search and validation protocols
    /// (spec/lenia-volume-search.md). Each trajectory owns its working arrays.
    /// </summary>
    internal sealed class LeniaVolumeEvaluation
    {
        private readonly LeniaComponents _components;
        private readonly (double Mass, double Time)[] _history = new (double, double)[128];
        private readonly int _width, _height, _depth;
        private int _length, _count, _low = int.MaxValue, _high;
        private double _area, _localized, _path, _dx, _dy, _dz;
        private double _minimum = double.PositiveInfinity, _maximum, _floor;
        private bool _extinct, _runaway, _ambiguous;
        private (double X, double Y, double Z)? _last;
        private readonly (double Cos, double Sin)[] _xBasis, _yBasis, _zBasis;
        private readonly double[] _columns, _rows, _slices;

        internal LeniaVolumeEvaluation(int width, int height, int depth)
        {
            _width = width;
            _height = height;
            _depth = depth;
            _columns = new double[width];
            _rows = new double[height];
            _slices = new double[depth];
            _xBasis = LeniaTracker.Axis(width);
            _yBasis = LeniaTracker.Axis(height);
            _zBasis = LeniaTracker.Axis(depth);
            _components = new LeniaComponents(width, height, depth);
        }

        internal double Distance => _ambiguous ? 0 : Math.Sqrt(_dx * _dx + _dy * _dy + _dz * _dz);
        internal double Direction => _path > 0 ? Math.Min(1, Distance / _path) : 0;
        internal ReadOnlySpan<int> Labels => _components.Labels;

        private static double? Center(double[] weights, (double Cos, double Sin)[] basis, double mass)
        {
            double c = 0, s = 0;
            for (int i = 0; i < weights.Length; i++)
            {
                c += weights[i] * basis[i].Cos;
                s += weights[i] * basis[i].Sin;
            }
            if (Math.Sqrt(c * c + s * s) <= 1e-6 * mass) return null;
            return LeniaTracker.Position(c, s, weights.Length);
        }

        private void Track(double mass)
        {
            double? x = Center(_columns, _xBasis, mass);
            double? y = Center(_rows, _yBasis, mass);
            double? z = Center(_slices, _zBasis, mass);
            if (!x.HasValue || !y.HasValue || !z.HasValue)
            {
                _ambiguous = true;
                _last = null;
                return;
            }
            if (_last.HasValue)
            {
                double sx = LeniaTracker.MinImage(x.Value - _last.Value.X, _width);
                double sy = LeniaTracker.MinImage(y.Value - _last.Value.Y, _height);
                double sz = LeniaTracker.MinImage(z.Value - _last.Value.Z, _depth);
                _dx += sx;
                _dy += sy;
                _dz += sz;
                _path += Math.Sqrt(sx * sx + sy * sy + sz * sz);
            }
            _last = (x.Value, y.Value, z.Value);
        }

        internal LeniaSample Observe(ReadOnlySpan<double> field, double elapsed)
        {
            var sample = new LeniaSample { Threshold = 0.05, Time = elapsed };
            Array.Clear(_columns, 0, _width);
            Array.Clear(_rows, 0, _height);
            Array.Clear(_slices, 0, _depth);
            _floor = 1;
            int i = 0;
            for (int z = 0; z < _depth; z++)
                for (int y = 0; y < _height; y++)
                    for (int x = 0; x < _width; x++)
                    {
                        double v = field[i++];
                        _floor = Math.Min(_floor, v);
                        if (v == 0) continue;
                        _columns[x] += v;
                        _rows[y] += v;
                        _slices[z] += v;
                        sample.Mass += v;
                        sample.Peak = Math.Max(sample.Peak, v);
                        if (v > sample.Threshold) sample.Area++;
                    }
            if (!double.IsFinite(sample.Mass)) throw new ArgumentException("Nonfinite volume density.");
            Track(sample.Mass);
            _components.Measure(field, sample);
            if (_length == _history.Length)
                Array.Copy(_history, 1, _history, 0, --_length);
            _history[_length++] = (sample.Mass, elapsed);
            _minimum = Math.Min(_minimum, sample.Mass);
            _maximum = Math.Max(_maximum, sample.Mass);
            _low = Math.Min(_low, sample.Area);
            _high = Math.Max(_high, sample.Area);
            _area += sample.Area;
            _count++;
            sample.Runaway = sample.Area >= 0.8 * field.Length;
            _extinct |= sample.Extinct;
            _runaway |= sample.Runaway;
            if (sample.Area != 0)
            {
                int largest = 0;
                foreach (var body in sample.Components) largest = Math.Max(largest, body.Area);
                _localized += (1 - (double)sample.Area / field.Length) * largest / sample.Area;
            }
            return sample;
        }

        internal static LeniaResult Evaluate(LeniaCandidate candidate, CancellationToken token)
        {
            token.ThrowIfCancellationRequested();
            var recipe = candidate.Recipe;
            var world = candidate.CreateVolume();
            var runs = new LeniaEvidence[1 + recipe.ValidationSeeds.Count];
            double[] buffer = runs.Length == 1 ? Array.Empty<double>() : new double[world.State.Length];
            for (int i = 0; i < runs.Length; i++)
            {
                token.ThrowIfCancellationRequested();
                if (i > 0)
                {
                    candidate.PrepareTrial(buffer, recipe.ValidationSeeds[i - 1]);
                    world.SetState(buffer, recipe.Generation);
                }
                var trace = new LeniaVolumeEvaluation(world.Width, world.Height, world.Depth);
                runs[i] = trace.Measure(world, recipe, token);
            }
            return new LeniaResult(candidate, runs);
        }

        private LeniaEvidence Measure(LeniaVolume world, LeniaSearchRecipe recipe, CancellationToken token)
        {
            var split = new LeniaEvaluator.SplitCheck(_width, _height, world.Rule.Radius, _depth);
            LeniaSample? sample = null;
            for (int i = 0; i <= recipe.Horizon; i++)
            {
                token.ThrowIfCancellationRequested();
                if (i > 0) world.Step();
                if (i < recipe.Warmup || i % recipe.Interval != 0) continue;
                sample = Observe(world.State, (i - recipe.Warmup) * world.Rule.Dt);
                split.Observe(sample, Labels);
            }
            var final = sample!;
            var history = _history.AsSpan(0, _length);
            LeniaTracker.FindPeriod(final, history);
            double period = final.Period ?? 0, confidence = final.Confidence ?? 0;
            int lag = (int)Math.Round(period / (recipe.Interval * world.Rule.Dt));
            if (!LeniaEvaluator.Repeats(history, lag)) period = confidence = 0;
            bool uniform = final.Peak - _floor <= 1e-9;
            double speed = Distance / final.Time, localized = _localized / _count;
            double score = LeniaEvidence.Fitness(recipe.Objective, speed, Direction, confidence,
                period, _minimum, _maximum, localized, _extinct, _runaway, uniform, split.Verified);
            return new LeniaEvidence(_area / _count, speed, _path, Direction, final.Mass, final.Peak,
                final.Area, final.Components.Count, confidence, period, _minimum, _maximum, localized,
                _extinct, _runaway, uniform, split.Verified, score);
        }

        private static void Disturb(LeniaVolume world, string arm, uint seed, int id)
        {
            var rng = new Pcg32(((ulong)seed << 32) | (uint)id, arm == "damage" ? 5UL : 6UL);
            var field = world.State;
            int w = world.Width, h = world.Height, d = world.Depth;
            if (arm == "damage")
            {
                int count = 0;
                foreach (double v in field) if (v > 0.05) count++;
                if (count == 0) return;
                int rank = (int)(rng.NextU32() % (uint)count), p = 0;
                while (field[p] <= 0.05 || rank-- > 0) p++;
                int n = world.Rule.Radius / 3;
                for (int dz = -n; dz <= n; dz++)
                    for (int dy = -n; dy <= n; dy++)
                        for (int dx = -n; dx <= n; dx++)
                            world.Set((p % w + dx + w) % w, (p / w % h + dy + h) % h, (p / (w * h) + dz + d) % d, 0);
                return;
            }
            for (int i = 0; i < field.Length; i++)
            {
                if (field[i] <= 0.05) continue;
                double v = field[i] * (0.90 + 0.20 * (rng.NextU32() / 4294967296.0));
                world.Set(i % w, i / w % h, i / (w * h), Math.Min(1, v));
            }
        }

        internal static void Follow(LeniaResult result, string arm, uint? seed, int[] windows, int cadence,
            (double[] Shape, int Area)[] reference, List<LeniaChallenge> rows, CancellationToken token)
        {
            token.ThrowIfCancellationRequested();
            var recipe = result.Candidate.Recipe;
            var world = arm == "ancestor" ? recipe.CreateVolume() :
                arm == "seed" ? result.Candidate.CreateValidationVolume(seed!.Value) : result.CreateVolume();
            if (arm == "damage" || arm == "noise") Disturb(world, arm, seed!.Value, result.Id);
            var trace = new LeniaVolumeEvaluation(world.Width, world.Height, world.Depth);
            var shapes = new LeniaShapes(world.Width, world.Height, world.Depth);
            int next = 0;
            for (int step = 0; step <= windows[windows.Length - 1]; step++)
            {
                token.ThrowIfCancellationRequested();
                if (step > 0)
                {
                    world.Step();
                    if (arm == "environment")
                        for (int z = 0; z < world.Depth; z++)
                            for (int y = 0; y < world.Height; y++)
                                world.Set(world.Width / 2, y, z, 0);
                }
                if (step % cadence != 0) continue;
                var s = trace.Observe(world.State, step * world.Rule.Dt);
                shapes.Observe(s, trace.Labels);
                if (step != windows[next]) continue;
                if (arm == "control") reference[next] = ((double[])shapes.Current.Clone(), s.Area);
                var target = reference[next++];
                double recovery = LeniaShapes.Similarity(shapes.Current, target.Shape) *
                    Math.Min(s.Area, target.Area) / Math.Max(1, Math.Max(s.Area, target.Area));
                double stability = trace._high > 0 ? (double)trace._low / trace._high : 0;
                double localized = trace._localized / trace._count;
                double speed = trace.Distance / s.Time;
                int period = shapes.Period(cadence);
                bool replicated = shapes.Matched >= 3, survived = !(trace._extinct || trace._runaway);
                double trait = LeniaValidation.Trait(recipe, speed, trace.Direction, period, replicated);
                rows.Add(new LeniaChallenge
                {
                    Arm = arm,
                    Seed = seed,
                    Horizon = step,
                    Survived = survived,
                    Speed = speed,
                    Directionality = trace.Direction,
                    Localization = localized,
                    Stability = stability,
                    Recovery = recovery,
                    MeanArea = trace._area / trace._count,
                    FinalArea = s.Area,
                    Bodies = s.Components.Count,
                    ShapePeriod = period,
                    Replicated = replicated,
                    Score = survived ? localized * (stability + recovery + 2 * trait) / 4 : 0
                });
            }
        }
    }
}
