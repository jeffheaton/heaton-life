using System;

namespace HeatonLife
{
    /// <summary>
    /// Two independent runs from a frozen input field (spec/lenia-behavior.md). Drive both
    /// through Step and Reset. The source world is never advanced, reconfigured or reseeded.
    /// </summary>
    public sealed class LeniaComparison
    {
        private readonly double[] _initial;
        private readonly int _generation;
        private readonly LeniaRule _ruleA, _ruleB;
        private readonly double? _thetaA, _thetaB;
        private readonly LeniaTracker _trackerA, _trackerB;
        private readonly string _specimenId;
        private readonly uint _seed;
        private readonly FlowEvent[]? _schedule;
        public int Channel => _trackerA.Channel;
        public LeniaBase A { get; }
        public LeniaBase B { get; }
        public LeniaSample SampleA { get; private set; }
        public LeniaSample SampleB { get; private set; }

        /// <summary>
        /// Change at most one physical setting. Passing the original rule creates an
        /// identical control. The start is the live field and generation at the time of capture.
        /// </summary>
        public LeniaComparison(LeniaBase source, LeniaRule alternative, double? theta = null, string specimenId = "",
            double threshold = 0.05, double runaway = 0.8, uint? seed = null, int channel = 0)
            : this(Pair(source, alternative, theta, seed), specimenId, threshold, runaway, channel) { }

        private static (LeniaBase, LeniaBase) Pair(LeniaBase source, LeniaRule alternative, double? theta, uint? seed)
        {
            if (source == null) throw new ArgumentNullException(nameof(source));
            if (alternative == null) throw new ArgumentNullException(nameof(alternative));
            LeniaRule rule = source.Rule;
            double? currentTheta = (source as FlowLenia)?.Theta;
            if (theta.HasValue && !currentTheta.HasValue)
                throw new ArgumentException("Only a Flow comparison accepts theta.", nameof(theta));
            if (rule.Channels != alternative.Channels || rule.Interactions.Count != alternative.Interactions.Count)
                throw new ArgumentException("Comparisons require matching channel and interaction counts.", nameof(alternative));
            int changes = 0;
            if (rule.Radius != alternative.Radius) changes++;
            if (rule.Dt != alternative.Dt) changes++;
            if (rule.GrowthId != alternative.GrowthId) changes++;
            if (theta.HasValue && theta != currentTheta) changes++;
            for (int i = 0; i < rule.Interactions.Count; i++)
            {
                var a = rule.Interactions[i];
                var b = alternative.Interactions[i];
                if (a.Source != b.Source) changes++;
                if (a.Destination != b.Destination) changes++;
                if (a.RadiusScale != b.RadiusScale) changes++;
                if (a.Strength != b.Strength) changes++;
                if (a.Mu != b.Mu) changes++;
                if (a.Sigma != b.Sigma) changes++;
                if (a.KernelId != b.KernelId) changes++;
                if (!a.SameBands(b)) changes++;
            }
            if (changes > 1) throw new ArgumentException("Change only one setting per comparison.", nameof(alternative));

            LeniaBase Copy(LeniaRule settings, double? transport)
            {
                int w = source.Width, h = source.Height, generation = source.Generation;
                uint origin = seed ?? source.Seed;
                return source switch
                {
                    ClassicLenia classic => new ClassicLenia(w, h, settings, source.State, generation, origin, classic.Source),
                    FlowLenia flow when flow.IsExtended => flow.ForkWithRule(settings, transport ?? flow.Theta, origin),
                    FlowLenia flow => new FlowLenia(w, h, settings, transport ?? flow.Theta, source.State, generation, origin),
                    _ => new AsymptoticLenia(w, h, settings, source.State, generation, origin)
                };
            }
            return (Copy(rule, currentTheta), Copy(alternative, theta));
        }

        /// <summary>
        /// Compare two variants on a declared numeric field in [0,1], with the same
        /// shared parameters. This route does not copy a specimen or a catalog identity.
        /// </summary>
        public static LeniaComparison FromField(int width, int height, ReadOnlySpan<double> field, string familyA, string familyB,
            LeniaRule? rule = null, double theta = 2, uint seed = 0, double threshold = 0.05, double runaway = 0.8,
            int channel = 0)
        {
            int channels = rule?.Channels ?? 1;
            if (width < 5 || height < 5 || field.Length % channels != 0 || (long)width * height != field.Length / channels)
                throw new ArgumentException("Expected a numeric test field at least 5 by 5.", nameof(field));
            foreach (double value in field)
                if (!(value >= 0 && value <= 1))
                    throw new ArgumentException("A common test field must contain values in [0,1].", nameof(field));
            rule ??= LeniaRule.FromDt(Math.Min(13, (Math.Min(width, height) - 1) / 2), 0.15, 0.017, 0.1);
            LeniaBase Make(string family, ReadOnlySpan<double> start) => family switch
            {
                "lenia-classic" => new ClassicLenia(width, height, rule, start, 0, seed),
                "lenia-asymptotic" => new AsymptoticLenia(width, height, rule, start, 0, seed),
                "lenia-flow" => new FlowLenia(width, height, rule, theta, start, 0, seed),
                _ => throw new ArgumentException("Unknown Lenia family.", nameof(family))
            };
            return new LeniaComparison((Make(familyA, field), Make(familyB, field)), "", threshold, runaway, channel);
        }

        internal LeniaComparison((LeniaBase First, LeniaBase Second) pair, string specimenId, double threshold, double runaway, int channel = 0)
        {
            (A, B) = pair;
            _initial = A.State.ToArray();
            _generation = A.Generation;
            _seed = A.Seed;
            _specimenId = specimenId;
            _ruleA = A.Rule;
            _ruleB = B.Rule;
            _thetaA = (A as FlowLenia)?.Theta;
            _thetaB = (B as FlowLenia)?.Theta;
            if (A is FlowLenia flow && flow.IsExtended)
            {
                _schedule = new FlowEvent[flow.Events.Count];
                for (int i = 0; i < _schedule.Length; i++) _schedule[i] = flow.Events[i];
            }
            _trackerA = new LeniaTracker(A.Width, A.Height, 1, threshold, runaway, channel);
            _trackerB = new LeniaTracker(B.Width, B.Height, 1, threshold, runaway, channel);
            SampleA = _trackerA.Observe(A, specimenId, _seed)!;
            SampleB = _trackerB.Observe(B, specimenId, _seed)!;
        }

        /// <summary>Restore both fields, rules and clocks, and restart measurement from zero.</summary>
        public void Reset()
        {
            void Restore(LeniaBase world, LeniaRule rule, double? theta)
            {
                world.Reconfigure(rule, theta);
                // A Flow fork already owns the matching initial maps and density.
                // Recapturing the current maps here would mix two generations.
                if (world is FlowLenia flow && flow.IsExtended)
                {
                    flow.ClearEvents();
                    foreach (var item in _schedule!) flow.Schedule(item);
                }
                else world.SetStart(_initial, _generation);
                world.Reset(_seed);
            }
            Restore(A, _ruleA, _thetaA);
            Restore(B, _ruleB, _thetaB);
            _trackerA.Reset();
            _trackerB.Reset();
            SampleA = _trackerA.Observe(A, _specimenId, _seed)!;
            SampleB = _trackerB.Observe(B, _specimenId, _seed)!;
        }

        /// <summary>
        /// Advance A by count generations. By generation B advances the same count. By time
        /// B stops at its first reachable time at or beyond A, with no fractional steps.
        /// SampleA.Time and SampleB.Time give the actual elapsed times for each run.
        /// </summary>
        public void Step(int count = 1, bool byTime = false)
        {
            if (count < 0 || count > int.MaxValue - A.Generation) throw new ArgumentOutOfRangeException(nameof(count));
            if (count == 0) return;
            if (A.Generation != SampleA.Generation || B.Generation != SampleB.Generation ||
                !A.Rule.Matches(_ruleA) || !B.Rule.Matches(_ruleB) ||
                (A as FlowLenia)?.Theta != _thetaA || (B as FlowLenia)?.Theta != _thetaB)
                throw new InvalidOperationException("An arm changed outside the comparison. Reset both before stepping.");

            int stepsB = count;
            if (byTime)
            {
                double target = (A.Generation - _generation + count) * A.Dt;
                double tolerance = Math.Min(1e-12, B.Dt * 1e-6);
                double required = Math.Ceiling((target - tolerance) / B.Dt) - (B.Generation - _generation);
                if (!double.IsFinite(required) || required > 1000000)
                    throw new ArgumentException("Time alignment would require over one million steps.", nameof(count));
                stepsB = (int)Math.Max(0, required);
            }
            if (stepsB > int.MaxValue - B.Generation) throw new ArgumentOutOfRangeException(nameof(count));
            for (int i = 0; i < count; ++i)
            {
                A.Step();
                SampleA = _trackerA.Observe(A, _specimenId, _seed)!;
            }
            for (int i = 0; i < stepsB; ++i)
            {
                B.Step();
                SampleB = _trackerB.Observe(B, _specimenId, _seed)!;
            }
        }
    }
}
