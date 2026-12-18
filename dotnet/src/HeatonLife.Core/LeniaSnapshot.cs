using System;

namespace HeatonLife
{
    /// <summary>An immutable Classic checkpoint. State and Start use StateCodec's little-endian doubles.</summary>
    public sealed class LeniaSnapshot
    {
        private readonly byte[] state;
        private readonly byte[] start;

        public int Width { get; }
        public int Channels => Rule.Channels;
        public int Height { get; }
        public int Generation { get; }
        public int StartGeneration { get; }
        public uint Seed { get; }
        public LeniaSource? Source { get; }
        public LeniaRule Rule { get; }
        public ReadOnlySpan<byte> State => state;
        public ReadOnlySpan<byte> Start => start;

        internal LeniaSnapshot(ClassicLenia world)
        {
            Width = world.Width;
            Height = world.Height;
            Generation = world.Generation;
            StartGeneration = world.StartGeneration;
            Seed = world.Seed;
            Source = world.Source;
            Rule = world.Rule;
            state = StateCodec.Save(world);
            start = StateCodec.DoubleBytes(world.CopyStart());
        }

        /// <summary>Load an existing native checkpoint. Validate both fields before creating the simulation.</summary>
        public LeniaSnapshot(int width, int height, int generation, LeniaRule rule,
            ReadOnlySpan<byte> state, ReadOnlySpan<byte> start)
            : this(width, height, generation, rule, state, start, 0) { }

        /// <summary>Restore a checkpoint with an explicit generation for Reset.</summary>
        public LeniaSnapshot(int width, int height, int generation, LeniaRule rule,
            ReadOnlySpan<byte> state, ReadOnlySpan<byte> start, int startGeneration, uint seed = 0, LeniaSource? source = null)
        {
            if (startGeneration < 0) throw new ArgumentOutOfRangeException(nameof(startGeneration));
            StartGeneration = startGeneration;
            Seed = seed;
            Source = source;
            Rule = rule ?? throw new ArgumentNullException(nameof(rule));
            if (generation < 0) throw new ArgumentOutOfRangeException(nameof(generation));
            rule.CheckGrid(width, height);
            if (state.Length != (long)width * height * rule.Channels * sizeof(double) || start.Length != state.Length)
                throw new ArgumentException("Invalid Lenia checkpoint dimensions or field lengths.");
            Width = width;
            Height = height;
            Generation = generation;
            this.state = state.ToArray();
            this.start = start.ToArray();
            Validate(this.state);
            Validate(this.start);
        }

        private static void Validate(byte[] bytes)
        {
            foreach (double value in StateCodec.BytesToDoubles(bytes))
                if (!(value >= 0 && value <= 1)) throw new ArgumentException("Invalid Lenia checkpoint sample.");
        }

        /// <summary>Resume the saved generation. Reset still restores the original start.</summary>
        public ClassicLenia Restore()
        {
            var world = new ClassicLenia(Width, Height, Rule, StateCodec.BytesToDoubles(start), StartGeneration, Seed, Source);
            StateCodec.Load(world, state, Generation, keepStart: true);
            return world;
        }
    }
}
