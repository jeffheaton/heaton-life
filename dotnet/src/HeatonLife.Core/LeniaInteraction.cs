using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>One ordered source-to-destination response in a Classic Lenia rule.</summary>
    public sealed class LeniaInteraction
    {
        public int Source { get; }
        public int Destination { get; }
        public double RadiusScale { get; }
        public double Strength { get; }
        public double Mu { get; }
        public double Sigma { get; }
        public string WeightText { get; }
        public IReadOnlyList<double> Weights { get; }
        public int KernelId { get; }
        public int GrowthId { get; }
        private readonly double _denominator;

        public LeniaInteraction(int source, int destination, double radiusScale, double mu, double sigma,
            double strength, string weights = "1", int kernelId = 2, int growthId = 2)
            : this(source, destination, radiusScale, mu, sigma, strength,
                LeniaRule.ParseWeights(weights), weights, kernelId, growthId)
        { }

        internal LeniaInteraction(int source, int destination, double radiusScale, double mu, double sigma,
            double strength, double[] weights, string? text, int kernelId, int growthId)
        {
            if ((uint)source >= LeniaRule.MaxChannels) throw new ArgumentOutOfRangeException(nameof(source));
            if ((uint)destination >= LeniaRule.MaxChannels) throw new ArgumentOutOfRangeException(nameof(destination));
            if (!double.IsFinite(radiusScale) || radiusScale <= 0) throw new ArgumentOutOfRangeException(nameof(radiusScale));
            if (!double.IsFinite(strength) || strength < 0) throw new ArgumentOutOfRangeException(nameof(strength));
            if (!double.IsFinite(mu)) throw new ArgumentOutOfRangeException(nameof(mu));
            if (!double.IsFinite(sigma) || sigma <= 0) throw new ArgumentOutOfRangeException(nameof(sigma));
            if (kernelId < 1 || kernelId > 4) throw new ArgumentOutOfRangeException(nameof(kernelId));
            if (growthId < 1 || growthId > 3) throw new ArgumentOutOfRangeException(nameof(growthId));
            bool positive = false;
            foreach (double value in weights)
            {
                if (!double.IsFinite(value) || value < 0) throw new ArgumentOutOfRangeException(nameof(weights));
                positive |= value > 0;
            }
            if (!positive) throw new FormatException("b requires at least one positive weight.");
            Source = source;
            Destination = destination;
            RadiusScale = radiusScale;
            Strength = strength;
            Mu = mu;
            Sigma = sigma;
            KernelId = kernelId;
            GrowthId = growthId;
            Weights = Array.AsReadOnly(weights);
            WeightText = text ?? string.Join(",", Array.ConvertAll(weights,
                value => DecimalText.Positional(LeniaRule.FormatNumber(value))));
            _denominator = growthId == 1 ? 9.0 * (sigma * sigma) : 2.0 * sigma * sigma;
        }

        internal bool SameBands(LeniaInteraction other)
        {
            if (Weights.Count != other.Weights.Count) return false;
            for (int i = 0; i < Weights.Count; ++i)
                if (Weights[i] != other.Weights[i]) return false;
            return true;
        }

        internal bool SameKernel(LeniaInteraction other) =>
            RadiusScale == other.RadiusScale && KernelId == other.KernelId && SameBands(other);

        /// <summary>Change the two growth parameters, retaining the routing and kernel.</summary>
        public LeniaInteraction WithGrowth(double mu, double sigma) =>
            new LeniaInteraction(Source, Destination, RadiusScale, mu, sigma, Strength, WeightText, KernelId, GrowthId);

        /// <summary>Growth map before the time step, strength and destination normalization.</summary>
        public double Growth(double u)
        {
            double diff = u - Mu;
            if (GrowthId == 3) return Math.Abs(diff) <= Sigma ? 1.0 : -1.0;
            // Guard against overflow or underflow of the squared scale.
            double ratio;
            if (_denominator > 0.0 && double.IsFinite(_denominator)) ratio = diff * diff / _denominator;
            else
            {
                double z = diff / Sigma;
                ratio = z * z / (GrowthId == 1 ? 9.0 : 2.0);
            }
            if (GrowthId == 1)
            {
                double t = Math.Max(0.0, 1.0 - ratio);
                double square = t * t;
                return 2.0 * (square * square) - 1.0;
            }
            return 2.0 * Math.Exp(-ratio) - 1.0;
        }
    }
}
