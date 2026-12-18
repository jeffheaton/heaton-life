using System;
using System.Collections.Generic;
using System.Globalization;

namespace HeatonLife
{
    /// <summary>
    /// An ordered Lenia rule. Scalar kernel and growth properties read the first interaction. The original T and
    /// band text retain the catalog values even when they include fractional weights.
    /// </summary>
    public sealed class LeniaRule
    {
        public const int MaxRings = 64;

        public const int MaxChannels = 8;
        public const int MaxInteractions = 64;
        public const long MaxBytes = 1L << 30;

        public int Radius { get; }
        public double Mu => Interactions[0].Mu;
        public double Sigma => Interactions[0].Sigma;
        public double T { get; }
        public double Dt { get; }
        /// <summary>Save Dt directly for rules created with FromDt, otherwise preserve Chan's original T.</summary>
        public bool HasExplicitDt { get; }
        public int KernelId => Interactions[0].KernelId;
        public int GrowthId => Interactions[0].GrowthId;
        public string WeightText => Interactions[0].WeightText;
        public IReadOnlyList<double> Weights => Interactions[0].Weights;
        public int Channels { get; }
        public IReadOnlyList<LeniaInteraction> Interactions { get; }
        public bool IsExpanded => Channels != 1 || Interactions.Count != 1 || Interactions[0].Strength != 1 ||
            Interactions[0].RadiusScale != 1 || KernelId == 4;
        public bool IsSupported => true;

        private readonly double[] _incoming;
        internal double Incoming(int channel) => _incoming[channel];

        /// <summary>Asymptotic and default Flow use the single exponential ring with Gaussian growth.</summary>
        public bool HasDefaultProfile => !IsExpanded && KernelId == 2 && GrowthId == 2 &&
            Weights.Count == 1 && Weights[0] == 1;

        /// <summary>Compare all effective physics, independent of T/dt and fraction spelling.</summary>
        public bool Matches(LeniaRule? other)
        {
            if (other == null || Dt != other.Dt || GrowthId != other.GrowthId || !MatchesKernel(other)) return false;
            for (int i = 0; i < Interactions.Count; i++)
            {
                var a = Interactions[i];
                var b = other.Interactions[i];
                if (a.Source != b.Source || a.Destination != b.Destination || a.Strength != b.Strength ||
                    a.Mu != b.Mu || a.Sigma != b.Sigma) return false;
            }
            return true;
        }

        internal bool MatchesKernel(LeniaRule other)
        {
            if (Channels != other.Channels || Radius != other.Radius || Interactions.Count != other.Interactions.Count)
                return false;
            for (int i = 0; i < Interactions.Count; i++)
                if (!Interactions[i].SameKernel(other.Interactions[i])) return false;
            return true;
        }

        public LeniaRule(int radius, double mu, double sigma, double t, string weights, int kernelId, int growthId)
            : this(radius, mu, sigma, t, false, ParseWeights(weights), weights, kernelId, growthId) { }

        /// <summary>Use a simulation time increment directly, without rounding through a reciprocal.</summary>
        public static LeniaRule FromDt(int radius, double mu, double sigma, double dt,
            string weights = "1", int kernelId = 2, int growthId = 2) =>
            new LeniaRule(radius, mu, sigma, dt, true, ParseWeights(weights), weights, kernelId, growthId);

        /// <summary>Copy a numeric vector of ring weights in order, including zero bands.</summary>
        public static LeniaRule FromDt(int radius, double mu, double sigma, double dt,
            ReadOnlySpan<double> weights, int kernelId, int growthId)
        {
            if (weights.Length < 1 || weights.Length > MaxRings)
                throw new ArgumentOutOfRangeException(nameof(weights));
            return new LeniaRule(radius, mu, sigma, dt, true, weights.ToArray(), null, kernelId, growthId);
        }

        private LeniaRule(int radius, double mu, double sigma, double time, bool hasExplicitDt,
            double[] weights, string? text, int kernelId, int growthId)
            : this(radius, time, hasExplicitDt, 1, new[] {
                new LeniaInteraction(0, 0, 1, mu, sigma, 1, weights, text, kernelId, growthId) })
        {
            if (kernelId > 3) throw new ArgumentOutOfRangeException(nameof(kernelId));
        }

        /// <summary>Build a network preserving Chan's time steps per simulated unit.</summary>
        public LeniaRule(int radius, double t, int channels, IReadOnlyList<LeniaInteraction> interactions)
            : this(radius, t, false, channels, interactions) { }

        public static LeniaRule FromDt(int radius, double dt, int channels, IReadOnlyList<LeniaInteraction> interactions) =>
            new LeniaRule(radius, dt, true, channels, interactions);

        private LeniaRule(int radius, double time, bool hasExplicitDt, int channels, IReadOnlyList<LeniaInteraction> interactions)
        {
            if (radius < 2) throw new ArgumentOutOfRangeException(nameof(radius));
            if (!double.IsFinite(time) || time <= 0 || !double.IsFinite(1.0 / time))
                throw new ArgumentOutOfRangeException(hasExplicitDt ? "dt" : "t");
            if (channels < 1 || channels > MaxChannels) throw new ArgumentOutOfRangeException(nameof(channels));
            if (interactions == null || interactions.Count < 1 || interactions.Count > MaxInteractions)
                throw new ArgumentOutOfRangeException(nameof(interactions));
            Radius = radius;
            HasExplicitDt = hasExplicitDt;
            T = hasExplicitDt ? 1.0 / time : time;
            Dt = hasExplicitDt ? time : 1.0 / time;
            Channels = channels;
            _incoming = new double[channels];
            var edges = new LeniaInteraction[interactions.Count];
            for (int i = 0; i < edges.Length; i++)
            {
                var edge = interactions[i] ?? throw new ArgumentException("Missing interaction.");
                if (edge.Source >= channels || edge.Destination >= channels)
                    throw new ArgumentException("Interaction channel outside the rule.");
                if (i > 0 && edge.GrowthId != edges[0].GrowthId)
                    throw new ArgumentException("All interactions use the same growth function.");
                _incoming[edge.Destination] += edge.Strength;
                double total = _incoming[edge.Destination];
                if (!double.IsFinite(total) || !double.IsFinite(total * Dt))
                    throw new ArgumentException("Nonfinite incoming strength.");
                edges[i] = edge;
            }
            Interactions = Array.AsReadOnly(edges);
        }

        public LeniaRule WithInteraction(int index, LeniaInteraction interaction)
        {
            if ((uint)index >= Interactions.Count) throw new ArgumentOutOfRangeException(nameof(index));
            var edges = new LeniaInteraction[Interactions.Count];
            for (int i = 0; i < edges.Length; ++i) edges[i] = i == index ? interaction : Interactions[i];
            return new LeniaRule(Radius, HasExplicitDt ? Dt : T, HasExplicitDt, Channels, edges);
        }

        /// <summary>Estimated simulation buffers in bytes, optionally including one inspection.</summary>
        public long EstimateBytes(int width, int height, bool diagnostics = false)
        {
            if (width < 1 || height < 1) throw new ArgumentException("Expected positive world dimensions.");
            int planes = 2 * Interactions.Count + 6 * Channels + 8 + (diagnostics ? 4 * Channels + 4 : 0);
            return checked((long)width * height * sizeof(double) * planes);
        }

        internal void CheckGrid(int width, int height)
        {
            if (2L * Radius + 1 > Math.Min(width, height))
                throw new ArgumentException("The radius does not fit this world.");
            for (int i = 0; i < Interactions.Count; i++)
                if (2.0 * Radius * Interactions[i].RadiusScale + 1 > Math.Min(width, height))
                    throw new ArgumentException("A scaled kernel does not fit this world.");
            if ((long)width * height > int.MaxValue || (IsExpanded && EstimateBytes(width, height) > MaxBytes))
                throw new ArgumentException("The estimated Lenia workspace exceeds 1 GiB.");
        }

        internal static double[] ParseWeights(string weights)
        {
            if (weights == null) throw new ArgumentNullException(nameof(weights));
            // Bound the split itself, even on a comma-only document.
            string[] bands = weights.Split(new[] { ',' }, MaxRings + 1);
            if (bands.Length > MaxRings) throw new FormatException($"b exceeds {MaxRings} rings.");
            return Array.ConvertAll(bands, band => ParseBand(band.Trim()));
        }

        /// <summary>Parse a finite decimal identically on .NET, Unity Mono and IL2CPP (spec/lenia-experiments.md).</summary>
        public static double ParseNumber(string text)
        {
            double value;
            try { value = DecimalText.ToDouble(text); }
            catch (ArgumentException e) { throw new FormatException("Invalid Lenia number.", e); }
            if (!double.IsFinite(value)) throw new FormatException("Expected a finite Lenia number.");
            return value;
        }

        /// <summary>Round-trip a finite number, including on Mono where "R" can lose one bit.</summary>
        public static string FormatNumber(double value)
        {
            if (!double.IsFinite(value)) throw new ArgumentOutOfRangeException(nameof(value));
            if (value == 0 && BitConverter.DoubleToInt64Bits(value) < 0) return "-0.0";
            string text = value.ToString("R", CultureInfo.InvariantCulture);
            return DecimalText.ToDouble(text) == value ? text : value.ToString("G17", CultureInfo.InvariantCulture);
        }

        private static double ParseBand(string token)
        {
            var culture = CultureInfo.InvariantCulture;
            int slash = token.IndexOf('/');
            foreach (char ch in token)
                if ((ch < '0' || ch > '9') && ch != '.' && ch != '/')
                    throw new FormatException("Invalid band weight in b.");
            if (slash < 0)
                return ParseNumber(token);
            if (int.TryParse(token.AsSpan(0, slash), NumberStyles.None, culture, out int numerator)
                && int.TryParse(token.AsSpan(slash + 1), NumberStyles.None, culture, out int denominator)
                && denominator > 0)
                return (double)numerator / denominator;
            throw new FormatException("Invalid band weight in b.");
        }
    }
}
