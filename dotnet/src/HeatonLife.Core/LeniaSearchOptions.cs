using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>Proposal methods, in the wire order in spec/lenia-optimization.md.</summary>
    public enum LeniaSearchMethod { MapElites, CmaMe }

    /// <summary>Behavior grid coordinates measured on the primary trial.</summary>
    public enum LeniaDescriptor { Speed, Area, Mass, Directionality, Variation, Period, Bodies, Localization }

    /// <summary>
    /// Optional behavior grid and search settings (spec/lenia-optimization.md).
    /// All zero weights preserve the recipe objective. Positive weights blend
    /// the worst-trial scores for their respective objectives.
    /// </summary>
    public sealed class LeniaSearchOptions
    {
        public LeniaSearchMethod Method { get; }
        public LeniaDescriptor X { get; }
        public LeniaDescriptor Y { get; }
        public int Bins { get; }
        public bool Adaptive { get; }
        public int Mover { get; }
        public int Oscillator { get; }
        public int Replicator { get; }

        public LeniaSearchOptions(LeniaSearchMethod method = LeniaSearchMethod.MapElites,
            LeniaDescriptor x = LeniaDescriptor.Speed, LeniaDescriptor y = LeniaDescriptor.Area,
            int bins = 8, bool adaptive = true, int mover = 0, int oscillator = 0, int replicator = 0)
        {
            if ((uint)method > (uint)LeniaSearchMethod.CmaMe) throw new ArgumentOutOfRangeException(nameof(method));
            if ((uint)x > (uint)LeniaDescriptor.Localization || (uint)y > (uint)LeniaDescriptor.Localization || x == y)
                throw new ArgumentException("Choose two distinct Lenia descriptors.");
            if (bins < 2 || bins > 32) throw new ArgumentOutOfRangeException(nameof(bins));
            if ((uint)mover > 1000 || (uint)oscillator > 1000 || (uint)replicator > 1000)
                throw new ArgumentException("Use three integer weights in [0, 1000].");
            Method = method;
            X = x;
            Y = y;
            Bins = bins;
            Adaptive = adaptive;
            Mover = mover;
            Oscillator = oscillator;
            Replicator = replicator;
        }
    }

    /// <summary>Quantile grid with geometrically spaced rebuilds (spec/lenia-optimization.md).</summary>
    internal sealed class LeniaArchiveGrid
    {
        private static readonly double[] Units = { 1, 32, 16, 0.125, 0.125, 1, 1, 0.125 };
        private readonly LeniaSearchOptions _options;
        private double[] _x = Array.Empty<double>();
        private double[] _y = Array.Empty<double>();

        internal LeniaArchiveGrid(LeniaSearchOptions options) => _options = options;

        private static double Value(LeniaResult result, LeniaDescriptor axis)
        {
            var t = result.Primary;
            double v = axis switch
            {
                LeniaDescriptor.Speed => t.Speed,
                LeniaDescriptor.Area => t.MeanArea,
                LeniaDescriptor.Mass => t.FinalMass,
                LeniaDescriptor.Directionality => t.Directionality,
                LeniaDescriptor.Variation => t.Variation,
                LeniaDescriptor.Period => t.Period,
                LeniaDescriptor.Bodies => t.FinalBodies,
                _ => t.Localization
            };
            return Math.Floor(Math.Clamp(v, 0, 1e12) * 1e8 + 0.5) / 1e8;
        }

        internal void Fit(IReadOnlyList<LeniaResult> results)
        {
            double[] Cuts(LeniaDescriptor axis)
            {
                var values = new List<double>();
                foreach (var result in results)
                    if (result.Score > 0) values.Add(Value(result, axis));
                if (values.Count == 0) return Array.Empty<double>();
                values.Sort();
                int b = _options.Bins;
                var cuts = new double[b - 1];
                for (int k = 1; k < b; k++) cuts[k - 1] = values[(k * values.Count - 1) / b];
                return cuts;
            }
            _x = Cuts(_options.X);
            _y = Cuts(_options.Y);
        }

        internal int BinFor(LeniaResult result)
        {
            int Slot(LeniaDescriptor axis, double[] cuts)
            {
                double v = Value(result, axis);
                if (cuts.Length == 0) return (int)Math.Min(_options.Bins - 1, v / Units[(int)axis]);
                int i = 0;
                while (i < cuts.Length && v > cuts[i]) i++;
                return i;
            }
            return _options.Bins * Slot(_options.X, _x) + Slot(_options.Y, _y);
        }
    }
}
