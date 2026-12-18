using System;

namespace HeatonLife
{
    /// <summary>Classic Lenia (Chan 2018): A &lt;- clip(A + dt * G(K ⊛ A), 0, 1).</summary>
    public sealed class ClassicLenia : LeniaBase
    {
        /// <summary>Original crop and identity, independent of the current cells and rule.</summary>
        public LeniaSource? Source { get; }
        private readonly double[] _delta;

        public ClassicLenia(
            int width,
            int height,
            int radius = 13,
            double mu = 0.15,
            double sigma = 0.017,
            double dt = 0.1)
            : this(width, height, LeniaRule.FromDt(radius, mu, sigma, dt)) { }

        /// <summary>Seed a world with the supplied Classic rule (spec/lenia.md).</summary>
        public ClassicLenia(int width, int height, LeniaRule rule)
            : base(width, height, rule)
        {
            _delta = new double[_state.Length];
            SeedBlobs(40, 0); // the Python constructor's default init
        }

        /// <summary>Start from a validated catalog rule and exact field (spec/lenia-catalog.md).</summary>
        public ClassicLenia(int width, int height, LeniaRule rule, ReadOnlySpan<double> initial)
            : this(width, height, rule, initial, 0) { }

        /// <summary>Start at a saved reset point with its own clock and seed metadata.</summary>
        public ClassicLenia(int width, int height, LeniaRule rule, ReadOnlySpan<double> initial,
            int startGeneration, uint seed = 0, LeniaSource? source = null)
            : base(width, height, rule)
        {
            _delta = new double[_state.Length];
            InitializeStart(initial, startGeneration, seed);
            Source = source;
        }

        /// <summary>Capture the current field and its independent reset point.</summary>
        public LeniaSnapshot Snapshot() => new LeniaSnapshot(this);

        /// <summary>Try another rule on the same field, preserving the generation and reset point.</summary>
        public ClassicLenia WithRule(LeniaRule rule)
        {
            var next = new ClassicLenia(Width, Height, rule, CopyStart(), StartGeneration, Seed, Source);
            next.SetState(State, Generation, keepStart: true);
            return next;
        }

        private protected override void StepOnce(LeniaDiagnostics? output, bool advance)
        {
            TransformSources();
            Array.Clear(_delta, 0, _delta.Length);
            int n = Width * Height;
            // All responses see the old fields. Accumulate in record order and apply once.
            for (int k = 0; k < Rule.Interactions.Count; k++)
            {
                var edge = Rule.Interactions[k];
                double[] potential = Potential(k);
                int offset = edge.Destination * n;
                double factor = Dt * edge.Strength;
                double total = Rule.Incoming(edge.Destination);
                bool selected = output != null && output.Interaction == k;
                if (selected) potential.CopyTo(output!.Potential, 0);
                for (int i = 0; i < n; i++)
                {
                    double growth = edge.Growth(potential[i]);
                    double change = factor * growth;
                    _delta[offset + i] += change;
                    if (output == null) continue;
                    output.Growth[offset + i] += edge.Strength * growth;
                    if (!selected) continue;
                    output.Response[i] = growth;
                    output.Contribution[i] = total > 0 ? change / total : 0;
                }
            }
            double[] destination = advance ? _state : output!.Next;
            for (int c = 0; c < Channels; c++)
            {
                double total = Rule.Incoming(c);
                for (int i = c * n; i < (c + 1) * n; i++)
                {
                    destination[i] = total > 0 ? Math.Clamp(_state[i] + _delta[i] / total, 0.0, 1.0) : _state[i];
                    if (output != null && total > 0) output.Growth[i] /= total;
                }
            }
        }
    }
}
