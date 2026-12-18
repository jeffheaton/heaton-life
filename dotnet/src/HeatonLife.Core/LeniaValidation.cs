using System;
using System.Collections.Generic;
using System.Threading;

namespace HeatonLife
{
    /// <summary>Independent challenges using the ordinary simulations (spec/lenia-validation.md).</summary>
    public static class LeniaValidation
    {
        /// <summary>Measure mass beyond a vertical divider on a private copy of a wall-bounded world.</summary>
        public static FlowCrossing Crossing(FlowLenia source, int steps = 32, int? wallX = null,
            double threshold = 0.1, int sustain = 3, CancellationToken cancellationToken = default)
        {
            if (source == null || source.Transport.Boundary != "wall")
                throw new ArgumentException("Crossing requires wall boundaries.", nameof(source));
            int column = wallX ?? source.Width / 2;
            if (column < 0 || column >= source.Width - 1) throw new ArgumentOutOfRangeException(nameof(wallX));
            if (sustain < 1 || steps < sustain || steps > 100000 || steps > int.MaxValue - source.Generation ||
                !(threshold > 0 && threshold <= 1)) throw new ArgumentException("Invalid crossing window or threshold.");
            cancellationToken.ThrowIfCancellationRequested();
            var world = source.Fork();
            double Fraction()
            {
                double total = 0, across = 0;
                for (int i = 0; i < world.State.Length; i++)
                {
                    total += world.State[i];
                    if (i % world.Width > column) across += world.State[i];
                }
                return total == 0 ? 0 : Math.Min(1.0, across / total);
            }
            double initial = Fraction(), peak = initial, final = initial;
            bool below = initial < threshold;
            int streak = 0;
            int? first = null;
            for (int step = 1; step <= steps; step++)
            {
                cancellationToken.ThrowIfCancellationRequested();
                world.Step();
                final = Fraction();
                peak = Math.Max(peak, final);
                if (final < threshold)
                {
                    below = true;
                    streak = 0;
                }
                else if (below && ++streak == sustain && !first.HasValue)
                {
                    first = step - sustain + 1;
                }
            }
            return new FlowCrossing(initial, peak, final, first);
        }

        /// <summary>Challenge an archived result without changing its rank, archive or world.</summary>
        public static LeniaValidationReport Validate(LeniaResult result, int[]? horizons = null,
            uint[]? seeds = null, CancellationToken cancellationToken = default, int cadence = 4)
        {
            if (result == null) throw new ArgumentNullException(nameof(result));
            var recipe = result.Candidate.Recipe;
            if (cadence < 1 || (horizons != null && (horizons.Length < 1 || horizons.Length > 16)))
                throw new ArgumentException("Expected 1 to 16 increasing horizons and a positive cadence.");
            var windows = horizons == null ? new[] { 128, 512 } : (int[])horizons.Clone();
            int previous = 0;
            foreach (int offset in windows)
            {
                if (offset <= previous || offset > 100000 || offset > int.MaxValue - recipe.Generation || offset % cadence != 0)
                    throw new ArgumentException("Expected increasing horizons divisible by cadence.", nameof(horizons));
                previous = offset;
            }
            var used = new HashSet<uint>(recipe.ValidationSeeds) { recipe.Seed, recipe.WorldSeed };
            recipe.Environment?.ReserveNoiseSeeds(used);
            if (seeds != null && (seeds.Length < 1 || seeds.Length > 16))
                throw new ArgumentException("Expected 1 to 16 challenge seeds.", nameof(seeds));
            uint[] extra;
            if (seeds == null)
            {
                extra = new uint[2];
                uint seed = 731;
                for (int i = 0; i < extra.Length; i++)
                {
                    while (used.Contains(seed)) seed++;
                    extra[i] = seed++;
                }
            }
            else
            {
                extra = (uint[])seeds.Clone();
                foreach (uint seed in extra)
                    if (!used.Add(seed)) throw new ArgumentException("Challenge seeds must be distinct and unused.", nameof(seeds));
            }

            var reference = new (double[] Shape, int Area)[windows.Length];
            var rows = new List<LeniaChallenge>();
            void Run(string arm, uint? seed)
            {
                cancellationToken.ThrowIfCancellationRequested();
                if (recipe.IsVolume)
                {
                    LeniaVolumeEvaluation.Follow(result, arm, seed, windows, cadence, reference, rows, cancellationToken);
                    return;
                }
                var world = arm == "ancestor" ? recipe.CreateWorld() :
                    arm == "seed" ? result.Candidate.CreateValidationWorld(seed!.Value) : result.CreateWorld();
                if (arm == "damage" || arm == "noise")
                    Disturb(world, recipe.Channel, arm, seed!.Value, result.Id);
                Follow(world, recipe, arm, seed, windows, cadence, reference, rows, cancellationToken);
            }

            Run("control", null);
            Run("ancestor", null);
            Run("damage", extra[0]);
            Run("noise", extra[0]);
            Run("environment", null);
            foreach (uint seed in extra) Run("seed", seed);
            cancellationToken.ThrowIfCancellationRequested();
            return new LeniaValidationReport(result, cadence, rows, windows.Length);
        }

        private static void Disturb(LeniaBase world, int channel, string arm, uint seed, int id)
        {
            var field = world.Plane(channel);
            int width = world.Width;
            var rng = new Pcg32(((ulong)seed << 32) | (uint)id, arm == "damage" ? 5UL : 6UL);
            if (arm == "damage")
            {
                int count = 0;
                foreach (double value in field)
                    if (value > 0.05) count++;
                if (count == 0) return;
                int index = (int)(rng.NextU32() % (uint)count), at = 0;
                while (field[at] <= 0.05 || index-- > 0) at++;
                int n = world.Radius / 3;
                for (int dy = -n; dy <= n; dy++)
                    for (int dx = -n; dx <= n; dx++)
                    {
                        int x = at % width + dx, y = at / width + dy;
                        if (world is FlowLenia flow && flow.Transport.Boundary == "wall" &&
                            ((uint)x >= width || (uint)y >= world.Height)) continue;
                        world.SetCell((x + width) % width, (y + world.Height) % world.Height, 0, channel);
                    }
            }
            else
            {
                for (int i = 0; i < field.Length; i++)
                {
                    if (field[i] <= 0.05) continue;
                    double value = field[i] * (0.90 + 0.20 * (rng.NextU32() / 4294967296.0));
                    world.SetCell(i % width, i / width, world is FlowLenia ? value : Math.Min(1.0, value), channel);
                }
            }
        }

        internal static double Trait(LeniaSearchRecipe recipe, double speed, double direction, int period, bool replicated)
        {
            double mover = speed / (5 + speed) * direction, oscillator = period > 0 ? 1 : 0, replicator = replicated ? 1 : 0;
            var o = recipe.Options;
            if (o != null && o.Mover + o.Oscillator + o.Replicator > 0)
                return (mover * o.Mover + oscillator * o.Oscillator + replicator * o.Replicator)
                    / (o.Mover + o.Oscillator + o.Replicator);
            return recipe.Objective == LeniaObjective.Mover ? mover :
                recipe.Objective == LeniaObjective.Oscillator ? oscillator : replicator;
        }

        private static void Follow(LeniaBase world, LeniaSearchRecipe recipe, string arm, uint? seed, int[] windows, int cadence,
            (double[] Shape, int Area)[] reference, List<LeniaChallenge> rows, CancellationToken token)
        {
            int width = recipe.Width, height = recipe.Height;
            var tracker = new LeniaTracker(width, height, cadence, channel: recipe.Channel);
            var shapes = new LeniaShapes(width, height, bounded: world is FlowLenia flow && flow.Transport.Boundary == "wall");
            int cells = width * height, low = cells, high = 0, checkpoint = 0;
            double area = 0, localized = 0, path = 0, lastTime = 0;
            bool failed = false, ambiguous = false;
            for (int step = 0; step <= windows[windows.Length - 1]; step += cadence)
            {
                if (step > 0)
                {
                    for (int i = 0; i < cadence; i++)
                    {
                        token.ThrowIfCancellationRequested();
                        world.Step();
                        if (arm == "environment")
                            for (int y = 0; y < height; y++)
                                world.SetCell(width / 2, y, 0, recipe.Channel);
                    }
                }
                var sample = tracker.Observe(world)!;
                shapes.Observe(sample, tracker.Labels);
                area += sample.Area;
                low = Math.Min(low, sample.Area);
                high = Math.Max(high, sample.Area);
                failed |= sample.Extinct || sample.Runaway;
                ambiguous |= !sample.X.HasValue;
                if (sample.Area != 0)
                {
                    int largest = 0;
                    foreach (var body in sample.Components) largest = Math.Max(largest, body.Area);
                    localized += (1 - (double)sample.Area / cells) * largest / sample.Area;
                }
                path += (sample.Speed ?? 0.0) * (sample.Time - lastTime);
                lastTime = sample.Time;
                if (step != windows[checkpoint]) continue;
                if (arm == "control") reference[checkpoint] = ((double[])shapes.Current.Clone(), sample.Area);
                var target = reference[checkpoint++];
                double recovery = LeniaShapes.Similarity(shapes.Current, target.Shape) *
                    Math.Min(sample.Area, target.Area) / Math.Max(1, Math.Max(sample.Area, target.Area));
                double dx = sample.DisplacementX ?? 0, dy = sample.DisplacementY ?? 0;
                double distance = ambiguous ? 0 : Math.Sqrt(dx * dx + dy * dy);
                double speed = distance / sample.Time;
                double direction = path > 0 ? Math.Min(1.0, distance / path) : 0;
                int count = 1 + step / cadence;
                double stability = high > 0 ? (double)low / high : 0;
                int period = shapes.Period(cadence);
                bool replicated = shapes.Matched >= 3;
                double trait = Trait(recipe, speed, direction, period, replicated);
                rows.Add(new LeniaChallenge
                {
                    Arm = arm,
                    Seed = seed,
                    Horizon = step,
                    Survived = !failed,
                    Speed = speed,
                    Directionality = direction,
                    Localization = localized / count,
                    Stability = stability,
                    Recovery = recovery,
                    MeanArea = area / count,
                    FinalArea = sample.Area,
                    Bodies = sample.Components.Count,
                    ShapePeriod = period,
                    Replicated = replicated,
                    Score = failed ? 0 : (localized / count) * (stability + recovery + 2 * trait) / 4
                });
            }
        }
    }
}
