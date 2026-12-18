using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>The trait rewarded after survival and localization (spec/lenia-search.md).</summary>
    public enum LeniaObjective { Mover, Oscillator, Replicator }

    /// <summary>Classification of the unperturbed trial, independent of its score.</summary>
    public enum LeniaOutcome { Extinct, Expanded, Stationary, Moving }

    /// <summary>
    /// Immutable recipe for a parameter sweep followed by optional MAP-Elites rounds.
    /// The exact field at capture becomes the reset point. See spec/lenia-search.md.
    /// </summary>
    public sealed class LeniaSearchRecipe
    {
        private readonly double[] _initial;
        public const int ScoringVersion = 1;
        /// <summary>Null preserves the original fixed map and proposal schedule.</summary>
        public LeniaSearchOptions? Options { get; }
        public string Family { get; }
        public int Width { get; }
        public int Height { get; }
        /// <summary>One for planar worlds. Each volume trial uses every depth slice.</summary>
        public int Depth { get; }
        public bool IsVolume => Depth > 1;
        public string VolumeSourceId { get; }
        internal int CellCount => Width * Height * Depth;
        public int Generation { get; }
        public uint WorldSeed { get; }
        public LeniaSource? Source { get; }
        public LeniaRule Rule { get; }
        public int Channel { get; }
        public int Interaction { get; }
        public LeniaInteraction Target => Rule.Interactions[Interaction];
        public double? Theta { get; }
        internal FlowSearchControl? Environment { get; }
        /// <summary>True for a complete environment with explicit Flow transport.</summary>
        public bool IsExtendedFlow => Environment != null;
        public ReadOnlySpan<double> Initial => _initial;
        public int Size { get; }
        public int Horizon { get; }
        public int Warmup { get; }
        public int Interval { get; }
        public LeniaObjective Objective { get; }
        public int Rounds { get; }
        public int BatchSize { get; }
        public uint Seed { get; }
        public bool MutateCells { get; }
        public double MuMin { get; }
        public double MuMax { get; }
        public double SigmaMin { get; }
        public double SigmaMax { get; }
        public IReadOnlyList<uint> ValidationSeeds { get; }

        public int GridCount => Size * Size;
        public int Total => GridCount + Rounds * BatchSize;
        public int Simulations => Total * (1 + ValidationSeeds.Count);
        /// <summary>Total number of simulation updates, including warm-up and validation.</summary>
        public long Work => (long)Simulations * Horizon;

        /// <summary>
        /// Estimated per-worker scratch, including one complete simulation, private FFT plan,
        /// candidate perturbations and component tracking. See spec/lenia-search.md.
        /// </summary>
        public long WorkerBytes => IsVolume
            ? 32L * sizeof(double) * CellCount + 512L * (Width + Height + Depth)
            : Environment != null
            ? Environment.Transport.EstimateBytes(Width, Height, Rule) + 8L * Width * Height * (24 + 2 * Rule.Channels)
            : 8L * Width * Height *
            (24 + 8 * Rule.Channels + 2 * Rule.Interactions.Count + (Family == "lenia-flow" ? 16 : 0));

        /// <summary>
        /// Bound concurrency without changing the proposal batch. The default reserves
        /// 512 MiB or one worker, whichever is larger. An explicit budget must fit one.
        /// </summary>
        public int WorkerLimit(int workers, long? memoryBytes = null)
        {
            if (workers < 1 || workers > 256) throw new ArgumentOutOfRangeException(nameof(workers));
            long budget = memoryBytes ?? Math.Max(512L << 20, WorkerBytes);
            if (budget < WorkerBytes)
                throw new ArgumentOutOfRangeException(nameof(memoryBytes), $"One search worker needs an estimated {WorkerBytes} bytes.");
            return (int)Math.Min(Math.Min(workers, BatchSize), budget / WorkerBytes);
        }

        public LeniaSearchRecipe(LeniaBase source, int size = 9, int horizon = 64, int warmup = 16,
            int interval = 4, LeniaObjective objective = LeniaObjective.Mover, int rounds = 0,
            int batchSize = 8, uint seed = 42, bool mutateCells = false,
            double? muMin = null, double? muMax = null, double? sigmaMin = null, double? sigmaMax = null,
            uint[]? validationSeeds = null, int channel = 0, int interaction = 0)
            : this(source, null, size, horizon, warmup, interval, objective, rounds, batchSize, seed,
                mutateCells, muMin, muMax, sigmaMin, sigmaMax, validationSeeds, channel, interaction)
        { }

        public LeniaSearchRecipe(LeniaBase source, LeniaSearchOptions? options,
            int size = 9, int horizon = 64, int warmup = 16,
            int interval = 4, LeniaObjective objective = LeniaObjective.Mover, int rounds = 0,
            int batchSize = 8, uint seed = 42, bool mutateCells = false,
            double? muMin = null, double? muMax = null, double? sigmaMin = null, double? sigmaMax = null,
            uint[]? validationSeeds = null, int channel = 0, int interaction = 0)
            : this(source, null, options, size, horizon, warmup, interval, objective, rounds, batchSize, seed,
                mutateCells, muMin, muMax, sigmaMin, sigmaMax, validationSeeds, channel, interaction)
        { }

        /// <summary>Search a detached copy of the current voxels with the ordinary batch scheduler.</summary>
        public LeniaSearchRecipe(LeniaVolume source, LeniaSearchOptions? options = null,
            int size = 9, int horizon = 64, int warmup = 16,
            int interval = 4, LeniaObjective objective = LeniaObjective.Mover, int rounds = 0,
            int batchSize = 8, uint seed = 42, bool mutateCells = false,
            double? muMin = null, double? muMax = null, double? sigmaMin = null, double? sigmaMax = null,
            uint[]? validationSeeds = null, int channel = 0, int interaction = 0)
            : this(null, source, options, size, horizon, warmup, interval, objective, rounds, batchSize, seed,
                mutateCells, muMin, muMax, sigmaMin, sigmaMax, validationSeeds, channel, interaction)
        { }

        private LeniaSearchRecipe(LeniaBase? source, LeniaVolume? volume, LeniaSearchOptions? options,
            int size = 9, int horizon = 64, int warmup = 16,
            int interval = 4, LeniaObjective objective = LeniaObjective.Mover, int rounds = 0,
            int batchSize = 8, uint seed = 42, bool mutateCells = false,
            double? muMin = null, double? muMax = null, double? sigmaMin = null, double? sigmaMax = null,
            uint[]? validationSeeds = null, int channel = 0, int interaction = 0)
        {
            if (source == null && volume == null) throw new ArgumentNullException(nameof(source));
            Generation = source?.Generation ?? volume!.Generation;
            Rule = source?.Rule ?? volume!.Rule;
            if (size < 1 || size > 41 || size % 2 == 0)
                throw new ArgumentOutOfRangeException(nameof(size), "Use an odd size from 1 through 41.");
            if (horizon < 1 || horizon > 1000000 || Generation < 0 || Generation > int.MaxValue - horizon)
                throw new ArgumentOutOfRangeException(nameof(horizon));
            if (warmup < 0 || warmup >= horizon) throw new ArgumentOutOfRangeException(nameof(warmup));
            if (interval < 1 || horizon % interval != 0 || warmup % interval != 0)
                throw new ArgumentException("The sample interval must divide the horizon and warm-up.", nameof(interval));
            if ((uint)objective > (uint)LeniaObjective.Replicator)
                throw new ArgumentOutOfRangeException(nameof(objective));
            if (batchSize < 1 || batchSize > 256) throw new ArgumentOutOfRangeException(nameof(batchSize));
            if (rounds < 0 || (long)rounds * batchSize + size * size > 100000)
                throw new ArgumentOutOfRangeException(nameof(rounds));
            validationSeeds ??= new uint[] { 17 };
            if (validationSeeds.Length > 32 || new HashSet<uint>(validationSeeds).Count != validationSeeds.Length)
                throw new ArgumentException("Use at most 32 distinct validation seeds.", nameof(validationSeeds));
            if ((size * size + rounds * batchSize) * (1 + validationSeeds.Length) > 1000000)
                throw new ArgumentException("A search can evaluate at most one million simulations.");

            if ((uint)channel >= Rule.Channels) throw new ArgumentOutOfRangeException(nameof(channel));
            if ((uint)interaction >= Rule.Interactions.Count) throw new ArgumentOutOfRangeException(nameof(interaction));
            Options = options;
            Channel = channel;
            Interaction = interaction;
            MuMin = muMin ?? Target.Mu - 0.01;
            MuMax = muMax ?? Target.Mu + 0.01;
            SigmaMin = sigmaMin ?? Target.Sigma * 0.75;
            SigmaMax = sigmaMax ?? Target.Sigma * 1.25;
            if (!double.IsFinite((MuMax - MuMin) * size) || MuMin > MuMax)
                throw new ArgumentException("Invalid mu range.");
            if (!double.IsFinite((SigmaMax - SigmaMin) * size) || SigmaMin <= 0 || SigmaMin > SigmaMax)
                throw new ArgumentException("Invalid sigma range.");

            var initial = source != null ? source.State : volume!.State;
            foreach (double value in initial)
                if (!double.IsFinite(value) || ((volume != null || source is ClassicLenia) && (value < 0 || value > 1)) ||
                    (source is FlowLenia && value < 0))
                    throw new ArgumentException("Invalid starting field for this Lenia family.", nameof(source));

            if (source is FlowLenia flow && flow.IsExtended) Environment = new FlowSearchControl(flow);
            _initial = initial.ToArray();
            Family = volume != null ? "lenia-classic-3d" :
                source is ClassicLenia ? "lenia-classic" : source is FlowLenia ? "lenia-flow" : "lenia-asymptotic";
            Width = source?.Width ?? volume!.Width;
            Height = source?.Height ?? volume!.Height;
            Depth = volume?.Depth ?? 1;
            VolumeSourceId = volume?.SourceId ?? "";
            WorldSeed = source?.Seed ?? 0;
            Source = (source as ClassicLenia)?.Source;
            Theta = (source as FlowLenia)?.Theta;
            Size = size;
            Horizon = horizon;
            Warmup = warmup;
            Interval = interval;
            Objective = objective;
            Rounds = rounds;
            BatchSize = batchSize;
            Seed = seed;
            MutateCells = mutateCells;
            ValidationSeeds = Array.AsReadOnly((uint[])validationSeeds.Clone());
        }

        /// <summary>Reopen the control without altering the recipe or a running search.</summary>
        public LeniaBase CreateWorld() => Open(Rule, Initial);

        public LeniaVolume CreateVolume() => OpenVolume(Rule, Initial);

        internal LeniaVolume OpenVolume(LeniaRule rule, ReadOnlySpan<double> cells)
        {
            if (!IsVolume) throw new InvalidOperationException("Use CreateWorld for a planar search.");
            return new LeniaVolume(Width, Height, Depth, rule, cells, Generation, VolumeSourceId);
        }

        internal LeniaBase Open(LeniaRule rule, ReadOnlySpan<double> cells) => Family switch
        {
            "lenia-classic-3d" => throw new InvalidOperationException("Use CreateVolume for a 3D search."),
            "lenia-classic" => new ClassicLenia(Width, Height, rule, cells, Generation, WorldSeed, Source),
            "lenia-flow" when Environment != null => Environment.Open(this, rule, cells),
            "lenia-flow" => new FlowLenia(Width, Height, rule, Theta!.Value, cells, Generation, WorldSeed),
            _ => new AsymptoticLenia(Width, Height, rule, cells, Generation, WorldSeed)
        };

        internal LeniaSearchRecipe Nearby(LeniaCandidate candidate)
        {
            double mu = candidate.Target.Mu, sigma = candidate.Target.Sigma;
            double dMu = (MuMax - MuMin) / 4, dSigma = (SigmaMax - SigmaMin) / 4;
            var seeds = new uint[ValidationSeeds.Count];
            for (int i = 0; i < seeds.Length; i++) seeds[i] = ValidationSeeds[i];
            return new LeniaSearchRecipe(IsVolume ? null : candidate.CreateWorld(), IsVolume ? candidate.CreateVolume() : null,
                Options, Size, Horizon, Warmup, Interval,
                Objective, Rounds, BatchSize, Seed, MutateCells, mu - dMu, mu + dMu,
                Math.Max(sigma * 0.001, sigma - dSigma), sigma + dSigma, seeds, Channel, Interaction);
        }
    }
}
