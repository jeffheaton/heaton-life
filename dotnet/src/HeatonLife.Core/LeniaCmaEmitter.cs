using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>
    /// CMA-ME improvement emitter over normalized mu and sigma with full covariance.
    /// Reconstructed entirely from the ordered search commits (spec/lenia-optimization.md).
    /// </summary>
    internal sealed class LeniaCmaEmitter
    {
        internal LeniaCandidate Parent { get; private set; }
        private double _mx, _my, _scale = 0.25;
        private double _xx = 1, _xy, _yy = 1;
        private double _px, _py, _sx, _sy;

        internal LeniaCmaEmitter(LeniaCandidate parent)
        {
            Parent = parent;
            (_mx, _my) = Point(parent);
        }

        // Keep terminal math library bits out of proposals and subsequent updates.
        private static double Freeze(double value) => Math.Floor(value * 16777216.0 + 0.5) / 16777216.0;

        private static (double, double) Point(LeniaCandidate candidate)
        {
            static double Unit(double value, double lo, double hi) => hi == lo ? 0.5 : Freeze((value - lo) / (hi - lo));
            var t = candidate.Target;
            var r = candidate.Recipe;
            return (Unit(t.Mu, r.MuMin, r.MuMax), Unit(t.Sigma, r.SigmaMin, r.SigmaMax));
        }

        private static double Absolute(double value, double lo, double hi)
        {
            double v = Freeze(value);
            return v <= 0 ? lo : v >= 1 ? hi : lo + v * (hi - lo);
        }

        // Marsaglia polar method, two independent standard normal variates.
        private static (double, double) NormalPair(Pcg32 rng)
        {
            while (true)
            {
                double a = rng.NextU32() / 2147483648.0 - 1;
                double b = rng.NextU32() / 2147483648.0 - 1;
                double radius = a * a + b * b;
                if (radius <= 0 || radius >= 1) continue;
                double scale = Math.Sqrt(-2 * Math.Log(radius) / radius);
                return (Freeze(a * scale), Freeze(b * scale));
            }
        }

        private (double, double, double) Cholesky()
        {
            double a = Math.Sqrt(_xx);
            double b = _xy / a;
            return (a, b, Math.Sqrt(Math.Max(1e-6, _yy - b * b)));
        }

        internal (double, double) Sample(Pcg32 rng)
        {
            var (zx, zy) = NormalPair(rng);
            var (a, b, c) = Cholesky();
            var r = Parent.Recipe;
            return (Absolute(_mx + _scale * (a * zx), r.MuMin, r.MuMax),
                Absolute(_my + _scale * (b * zx + c * zy), r.SigmaMin, r.SigmaMax));
        }

        internal void Update(IReadOnlyList<LeniaResult> winners)
        {
            int count = Math.Min(winners.Count, (Parent.Recipe.BatchSize + 1) / 2);
            double total = count * (count + 1) / 2.0;
            double dx = 0, dy = 0, xx = 0, xy = 0, yy = 0, norm = 0;
            for (int i = 0; i < count; i++)
            {
                double w = (count - i) / total;
                var (x, y) = Point(winners[i].Candidate);
                x = (x - _mx) / _scale;
                y = (y - _my) / _scale;
                dx += w * x;
                dy += w * y;
                xx += w * x * x;
                xy += w * x * y;
                yy += w * y * y;
                norm += w * w;
            }
            Parent = winners[0].Candidate;
            _mx = Freeze(_mx + _scale * dx);
            _my = Freeze(_my + _scale * dy);
            // Whiten the mean displacement for cumulative step-size adaptation.
            var (a, b, c) = Cholesky();
            double zx = dx / a, zy = (dy - b * zx) / c;
            double gain = Math.Sqrt(0.75 / norm);
            _sx = Freeze(0.5 * _sx + gain * zx);
            _sy = Freeze(0.5 * _sy + gain * zy);
            double length = Math.Sqrt(_sx * _sx + _sy * _sy);
            double factor = Math.Exp(Math.Min(1.0, (length / 1.2533141373155001 - 1) / 3));
            _scale = Freeze(Math.Clamp(_scale * factor, 1.0 / 1024, 0.5));
            // Combine retained covariance, rank-one path and rank-mu samples.
            _px = Freeze(0.5 * _px + gain * dx);
            _py = Freeze(0.5 * _py + gain * dy);
            _xx = Freeze(0.6 * _xx + 0.2 * _px * _px + 0.2 * xx + 1e-6);
            _xy = Freeze(0.6 * _xy + 0.2 * _px * _py + 0.2 * xy);
            _yy = Freeze(0.6 * _yy + 0.2 * _py * _py + 0.2 * yy + 1e-6);
        }
    }
}
