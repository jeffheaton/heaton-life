using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;

namespace HeatonLife.Lenia.IO
{
    /// <summary>An independent snapshot of a Flow experiment at the start of one course trial.</summary>
    public sealed class FlowCourseCase
    {
        private const long MaxWorkspace = 96L << 20;
        private readonly byte[] _experiment;
        private readonly int _fieldHash;

        public string Split { get; }
        public int TargetX { get; }
        public int TargetY { get; }
        public int Width { get; }
        public int Height { get; }
        public int Generation { get; }
        public LeniaRule Rule { get; }
        internal int ByteCount => _experiment.Length;

        /// <summary>Capture the current generation and all environmental fields as the reset point.</summary>
        public FlowCourseCase(FlowLenia world, string split, int targetX, int targetY)
            : this(world, split, targetX, targetY, null) { }

        private FlowCourseCase(FlowLenia world, string split, int targetX, int targetY, byte[]? experiment)
        {
            if (world == null || !world.IsExtended)
                throw new ArgumentException("An extended Flow world is required.", nameof(world));
            if (world.Transport.EstimateBytes(world.Width, world.Height, world.Rule) > MaxWorkspace)
                throw new ArgumentException("A course world requires more than 96 MiB of workspace.", nameof(world));
            if (split != "train" && split != "held out" && split != "stress")
                throw new ArgumentException("Choose train, held out or stress.", nameof(split));
            if ((uint)targetX >= world.Width || (uint)targetY >= world.Height)
                throw new ArgumentException("The course target must lie inside the world.");
            Split = split;
            TargetX = targetX;
            TargetY = targetY;
            Width = world.Width;
            Height = world.Height;
            Generation = world.Generation;
            Rule = world.Rule;
            _experiment = experiment ?? LeniaExperiment.Write(world.Fork());

            // Avoid constructing two FFT plans per pair when comparing distinct layouts.
            // This is only a filter. Confirm all possible duplicates using complete fields.
            int hash = 17;
            void Include(ReadOnlySpan<double> values)
            {
                foreach (double value in values)
                    hash = unchecked(hash * 31 + (value == 0 ? 0 : value.GetHashCode()));
            }
            Include(world.State);
            Include(world.Walls);
            Include(world.Parameters);
            Include(world.Resources);
            _fieldHash = hash;
        }

        internal bool SameStart(FlowCourseCase other)
        {
            if (_fieldHash != other._fieldHash || Width != other.Width || Height != other.Height ||
                Generation != other.Generation) return false;
            var a = Create();
            var b = other.Create();
            return a.SameEnvironment(b) && a.State.SequenceEqual(b.State);
        }

        private static FlowLenia Decode(byte[] experiment)
        {
            if (LeniaExperiment.Read(experiment, LeniaSpecimen.MaxCells, MaxWorkspace).World is not FlowLenia { IsExtended: true } world)
                throw new InvalidDataException("A course case requires a version 3 Flow experiment.");
            return world;
        }

        internal static FlowCourseCase Read(byte[] experiment, string split, int targetX, int targetY)
        {
            // Reject planar and volume formats before they can allocate a world.
            var manifest = LeniaExperiment.ReadManifest(experiment, out _, false);
            if (LeniaExperiment.Required<int>(manifest, "version") != 3)
                throw new InvalidDataException("A course case requires a version 3 Flow experiment.");
            var world = Decode(experiment);
            if (!world.MatchesStart) throw new InvalidDataException("The course start must match the captured state.");
            return new FlowCourseCase(world, split, targetX, targetY, experiment);
        }

        internal void Write(BinaryWriter writer) => writer.Write(_experiment);

        /// <summary>Open a fresh trial without modifying the original world or other trials.</summary>
        public FlowLenia Create() => Decode(_experiment);
    }

    /// <summary>
    /// Choose growth parameters on training layouts and check the selected rule on untouched cases
    /// (spec/lenia-custom-course.md). Every score uses the ordinary paired Flow scenario evaluator.
    /// </summary>
    public sealed partial class FlowCourse
    {
        private const int MaxCases = 32;
        private const int MaxCandidates = 256;
        private static readonly double[] DefaultMeans = { .08, .10, .12, .16, .20, .30 };
        private static readonly double[] DefaultWidths = { .04, .06, .08, .12 };
        private readonly int _trainCount;

        public IReadOnlyList<FlowCourseCase> Cases { get; }
        public int Steps { get; }
        public int Interaction { get; }
        public string Objective { get; }
        public IReadOnlyList<double> Means { get; }
        public IReadOnlyList<double> Widths { get; }
        public LeniaRule Rule => Cases[0].Rule;
        public int CandidateCount => Means.Count * Widths.Count;
        public int FirstHeldOut { get; }
        /// <summary>Selection trials followed by paired evaluations of the baseline and winner on every case.</summary>
        public int TrialCount => CandidateCount * _trainCount + 2 * Cases.Count;

        public FlowCourse(IReadOnlyList<FlowCourseCase> cases, int steps = 32, int interaction = 0,
            string objective = "progress", IReadOnlyList<double>? means = null, IReadOnlyList<double>? widths = null)
        {
            if (cases == null || cases.Count < 2 || cases.Count > MaxCases)
                throw new ArgumentException("Provide 2 to 32 course cases.", nameof(cases));
            if (steps < 1 || steps > 4096) throw new ArgumentOutOfRangeException(nameof(steps));
            if (objective != "progress" && objective != "robustness" && objective != "recovery")
                throw new ArgumentException("Choose progress, robustness or recovery.", nameof(objective));
            Steps = steps;
            Objective = objective;
            Interaction = interaction;
            Means = CopyGrid(means ?? DefaultMeans, false);
            Widths = CopyGrid(widths ?? DefaultWidths, true);
            if (CandidateCount > MaxCandidates)
                throw new ArgumentException("Use at most 256 growth parameter pairs.");

            var snapshots = new FlowCourseCase[cases.Count];
            FirstHeldOut = -1;
            for (int i = 0; i < snapshots.Length; i++)
            {
                var item = cases[i] ?? throw new ArgumentException("Missing course case.", nameof(cases));
                if (item.Generation > int.MaxValue - steps)
                    throw new ArgumentException("A trial would overflow its generation counter.", nameof(steps));
                if (i > 0 && !item.Rule.Matches(snapshots[0].Rule))
                    throw new ArgumentException("All cases must use the same baseline rule.", nameof(cases));
                if (item.Split == "train") _trainCount++;
                if (item.Split == "held out" && FirstHeldOut < 0) FirstHeldOut = i;
                for (int j = 0; j < i; j++)
                    if (item.SameStart(snapshots[j]))
                        throw new ArgumentException("Each course case must have a distinct starting world.", nameof(cases));
                snapshots[i] = item;
            }
            if (_trainCount == 0 || FirstHeldOut < 0)
                throw new ArgumentException("Include both training and held-out cases.", nameof(cases));
            Cases = Array.AsReadOnly(snapshots);
            if ((uint)interaction >= Rule.Interactions.Count)
                throw new ArgumentOutOfRangeException(nameof(interaction));
            if (ArchiveSize > MaxInputBytes)
                throw new ArgumentException("The course exceeds 64 MiB.", nameof(cases));
        }

        private static IReadOnlyList<double> CopyGrid(IReadOnlyList<double> source, bool positive)
        {
            if (source.Count < 1 || source.Count > MaxCandidates)
                throw new ArgumentException("Use 1 to 256 growth parameter values.");
            var values = new double[source.Count];
            for (int i = 0; i < values.Length; i++)
            {
                double value = source[i];
                if (!double.IsFinite(value) || (positive && value <= 0))
                    throw new ArgumentException("Growth values must be finite with positive widths.");
                values[i] = value;
            }
            return Array.AsReadOnly(values);
        }

        /// <summary>Recreate all seven published course layouts in their original order.</summary>
        public static FlowCourse Standard()
        {
            var layouts = new FlowCourseCase[LeniaCourse.Cases.Count];
            var baseline = LeniaCourse.Rule();
            for (int i = 0; i < layouts.Length; i++)
                layouts[i] = new FlowCourseCase(LeniaCourse.Create(baseline, i), LeniaCourse.Cases[i].Split,
                    LeniaCourse.TargetX, LeniaCourse.TargetY);
            return new FlowCourse(layouts, LeniaCourse.Steps);
        }

        internal LeniaRule Candidate(int index)
        {
            var edge = Rule.Interactions[Interaction];
            return Rule.WithInteraction(Interaction, edge.WithGrowth(Means[index / Widths.Count], Widths[index % Widths.Count]));
        }

        internal double Score(FlowScore row) => Objective == "progress" ? row.Progress :
            Objective == "robustness" ? row.Robustness : row.Recovery;

        internal FlowLenia Open(int index, LeniaRule rule)
        {
            if ((uint)index >= Cases.Count) throw new ArgumentOutOfRangeException(nameof(index));
            var world = Cases[index].Create();
            world.Reconfigure(rule);
            return world;
        }

        private FlowScore Evaluate(int index, LeniaRule rule, CancellationToken token)
        {
            token.ThrowIfCancellationRequested();
            var layout = Cases[index];
            var row = FlowScenario.Run(Open(index, rule), Steps, layout.TargetX, layout.TargetY, cancellationToken: token);
            if (!double.IsFinite(row.Progress) || !double.IsFinite(row.Robustness) || !double.IsFinite(row.Recovery) ||
                !double.IsFinite(row.Mass) || !double.IsFinite(row.Injected) || !double.IsFinite(row.Removed) ||
                !double.IsFinite(row.Residual))
                throw new InvalidOperationException("A course trial produced nonfinite measurements.");
            return row;
        }

        /// <summary>Evaluate in mean-major order. Progress counts completed selection candidates.</summary>
        public FlowCourseResult Train(CancellationToken cancellationToken = default, Action<int, int>? progress = null)
        {
            cancellationToken.ThrowIfCancellationRequested();
            var training = new double[CandidateCount];
            var trials = new FlowScore[CandidateCount * _trainCount];
            int winner = 0, next = 0;
            for (int candidate = 0; candidate < training.Length; candidate++)
            {
                var rule = Candidate(candidate);
                double sum = 0;
                for (int i = 0; i < Cases.Count; i++)
                {
                    if (Cases[i].Split != "train") continue;
                    var row = Evaluate(i, rule, cancellationToken);
                    trials[next++] = row;
                    sum += Score(row);
                }
                training[candidate] = sum / _trainCount;
                if (training[candidate] > training[winner] + 1e-12) winner = candidate;
                progress?.Invoke(candidate + 1, CandidateCount);
            }

            // Freeze selection before scoring any held-out or stress layout.
            var chosen = Candidate(winner);
            var baseline = new FlowScore[Cases.Count];
            var fitted = new FlowScore[Cases.Count];
            for (int i = 0; i < Cases.Count; i++)
            {
                baseline[i] = Evaluate(i, Rule, cancellationToken);
                fitted[i] = Evaluate(i, chosen, cancellationToken);
            }
            cancellationToken.ThrowIfCancellationRequested();
            return new FlowCourseResult(this, chosen, winner, training, trials, baseline, fitted);
        }
    }
}
