using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>
    /// Flow-Lenia (spec/lenia-flow.md). Each source moves a square parcel along the growth
    /// gradient with concentration-dependent diffusion. The original defaults give a unit
    /// square (bilinear scatter), central differences and a displacement cap of 0.9.
    /// </summary>
    public sealed partial class FlowLenia : LeniaBase
    {
        public const double MaxDisplacement = 0.9;
        public double Theta { get; internal set; }
        public bool IsExtended => TransportProfile != null;
        public FlowTransport Transport => TransportProfile ?? FlowTransport.Default;

        private readonly int _n;
        private readonly int[] _x0, _y0;
        private readonly double[] _growth, _density, _tx, _ty, _weight, _peak;
        private double[] _scratch, _parameters, _nextParameters;

        public FlowLenia(int width, int height, int radius = 13, double mu = 0.3, double sigma = 0.08,
            double dt = 2.0, double theta = 2.0)
            : this(width, height, LeniaRule.FromDt(radius, mu, sigma, dt), theta, null)
        {
            SeedSoup(0.5, 0);
        }

        /// <summary>Start at a saved reset point with its own clock and seed metadata.</summary>
        public FlowLenia(int width, int height, LeniaRule rule, double theta, ReadOnlySpan<double> initial,
            int startGeneration = 0, uint seed = 0)
            : this(width, height, rule, theta, null)
        {
            InitializeStart(initial, startGeneration, seed);
        }

        /// <summary>Open a transport experiment. Planes are contiguous in channel or interaction order.</summary>
        public FlowLenia(int width, int height, LeniaRule rule, double theta, ReadOnlySpan<double> initial,
            FlowTransport transport, ReadOnlySpan<double> parameters = default, int startGeneration = 0, uint seed = 0)
            : this(width, height, rule, theta, transport ?? throw new ArgumentNullException(nameof(transport)))
        {
            if (initial.Length != _state.Length) throw new ArgumentException("Expected all Flow density planes.", nameof(initial));
            foreach (double value in initial) Nonnegative(value);
            if (parameters.IsEmpty)
                InitializeParameters(initial);
            else
            {
                if (parameters.Length != _parameters.Length) throw new ArgumentException("Expected one parameter plane per kernel.");
                for (int i = 0; i < parameters.Length; i++)
                {
                    Nonnegative(parameters[i]);
                    if (parameters[i] != 0 && Density(initial, i % _n) == 0)
                        throw new ArgumentException("A vacuum cannot carry local parameters.");
                }
                parameters.CopyTo(_parameters);
            }
            InitializeStart(initial, startGeneration, seed);
        }

        private FlowLenia(int width, int height, LeniaRule rule, double theta, FlowTransport? transport)
            : base(width, height, rule, transport)
        {
            if (!double.IsFinite(theta) || theta <= 0) throw new ArgumentOutOfRangeException(nameof(theta));
            Theta = theta;
            _n = width * height;
            _density = new double[_n];
            _growth = new double[_state.Length];
            _scratch = new double[_state.Length];
            _x0 = new int[_state.Length];
            _y0 = new int[_state.Length];
            _tx = new double[_state.Length];
            _ty = new double[_state.Length];
            _parameters = Transport.Embedded ? new double[rule.Interactions.Count * _n] : Array.Empty<double>();
            _nextParameters = new double[_parameters.Length];
            _weight = Transport.Embedded ? new double[_n] : Array.Empty<double>();
            _peak = Transport.Mixing == "softmax" ? new double[_n] : Array.Empty<double>();
            _walls = IsExtended ? new double[_n] : Array.Empty<double>();
            _resources = IsExtended ? new double[_n] : Array.Empty<double>();
            _startEnvironment = IsExtended ? new double[_parameters.Length + 2 * _n + 2] : Array.Empty<double>();
            Events = _events.AsReadOnly();
        }

        /// <summary>
        /// Write one channel's force before time scaling, clipping and reintegration.
        /// Uses the same scratch as Step and Preview and requires exclusive world access.
        /// Both output spans must have Width × Height elements (spec/lenia-flow.md).
        /// </summary>
        public void PreviewVelocity(Span<double> x, Span<double> y, int channel = 0)
        {
            if ((uint)channel >= Channels) throw new ArgumentOutOfRangeException(nameof(channel));
            if (x.Length != _n || y.Length != _n || x.Overlaps(y))
                throw new ArgumentException("Expected two disjoint velocity planes.");
            ComputeGrowth(null, channel);
            Displace(null, x, y, channel);
        }

        private void ComputeGrowth(LeniaDiagnostics? output, int channel = -1)
        {
            TransformSources();
            bool embedded = Transport.Embedded;
            Array.Clear(_growth, 0, _growth.Length);
            for (int k = 0; k < Rule.Interactions.Count; k++)
            {
                var edge = Rule.Interactions[k];
                if (channel >= 0 && edge.Destination != channel) continue;
                int offset = edge.Destination * _n;
                var potential = Potential(k);
                bool observe = output != null && k == output.Interaction;
                for (int i = 0; i < _n; i++)
                {
                    double response = edge.Growth(potential[i]);
                    double contribution = response * (embedded ? _parameters[k * _n + i] : edge.Strength);
                    _growth[offset + i] += contribution;
                    if (!observe) continue;
                    output!.Potential[i] = potential[i];
                    output.Response[i] = response;
                    output.Contribution[i] = contribution;
                }
            }
            if (output != null) _growth.CopyTo(output.Growth, 0);
            if (Channels > 1)
                for (int i = 0; i < _n; ++i) _density[i] = Density(_state, i);
        }

        private protected override void StepOnce(LeniaDiagnostics? output, bool advance)
        {
            ComputeGrowth(output);
            Displace(output);
            Scatter();
            if (output != null) _scratch.CopyTo(output.Transported, 0);
            double injected = Injected, removed = Removed;
            if (IsExtended)
            {
                ApplyEnvironment(ref injected, ref removed);
                Nonnegative(injected);
                Nonnegative(removed);
                foreach (double mass in _scratch) Nonnegative(mass);
                foreach (double local in _nextParameters) Nonnegative(local);
            }
            if (advance)
            {
                (_state, _scratch) = (_scratch, _state);
                (_parameters, _nextParameters) = (_nextParameters, _parameters);
                Injected = injected;
                Removed = removed;
            }
            else
                _scratch.CopyTo(output!.Next, 0);
        }

        // Plantec uses zero padding and an unnormalized Sobel convolution (positive right/down).
        private double Value(double[] data, int offset, int x, int y) =>
            (uint)x < Width && (uint)y < Height ? data[offset + y * Width + x] : 0;

        private (double, double) Sobel(double[] data, int offset, int x, int y)
        {
            double nw = Value(data, offset, x - 1, y - 1), ne = Value(data, offset, x + 1, y - 1);
            double sw = Value(data, offset, x - 1, y + 1), se = Value(data, offset, x + 1, y + 1);
            return ((ne - nw) + 2 * (Value(data, offset, x + 1, y) - Value(data, offset, x - 1, y)) + (se - sw),
                (sw - nw) + 2 * (Value(data, offset, x, y + 1) - Value(data, offset, x, y - 1)) + (se - ne));
        }

        private void Displace(LeniaDiagnostics? output, Span<double> velocityX = default,
            Span<double> velocityY = default, int channel = -1)
        {
            var cfg = Transport;
            bool sobel = cfg.Profile == "plantec";
            bool clip = sobel && cfg.Embedded, wall = cfg.Boundary == "wall";
            bool observe = output != null || channel >= 0;
            int first = channel >= 0 ? channel : 0, end = channel >= 0 ? channel + 1 : Channels;
            double cap = cfg.Cap, shift = 0.5 - cfg.HalfWidth;
            double dt = Dt, theta = Theta;
            var density = Channels == 1 ? _state : _density;
            for (int y = 0; y < Height; y++)
                for (int x = 0; x < Width; x++)
                {
                    int index = y * Width + x;
                    int up = index + (y == 0 ? _n - Width : -Width);
                    int down = index + (y == Height - 1 ? Width - _n : Width);
                    int left = index + (x == 0 ? Width - 1 : -1);
                    int right = index + (x == Width - 1 ? 1 - Width : 1);
                    // Empty sources send no parcel. Diagnostics still expose velocity there.
                    if (!observe && density[index] == 0) continue;
                    var (ax, ay) = sobel ? Sobel(density, 0, x, y) :
                        ((density[right] - density[left]) * 0.5, (density[down] - density[up]) * 0.5);
                    for (int c = first; c < end; c++)
                    {
                        int offset = c * _n, i = offset + index;
                        var (gx, gy) = sobel ? Sobel(_growth, offset, x, y) :
                            ((_growth[offset + right] - _growth[offset + left]) * 0.5,
                            (_growth[offset + down] - _growth[offset + up]) * 0.5);
                        double ratio = _state[i] / theta;
                        double alpha = Math.Min(1, ratio * ratio);
                        double vx = (1 - alpha) * gx - cfg.Diffusion * alpha * ax;
                        double vy = (1 - alpha) * gy - cfg.Diffusion * alpha * ay;
                        if (output != null)
                        {
                            output.VelocityX[i] = vx;
                            output.VelocityY[i] = vy;
                        }
                        if (channel >= 0)
                        {
                            velocityX[index] = vx;
                            velocityY[index] = vy;
                            continue;
                        }
                        if (clip)
                        {
                            vx = Math.Clamp(vx, -cap, cap);
                            vy = Math.Clamp(vy, -cap, cap);
                        }
                        double tx = x + Math.Clamp(dt * vx, -cap, cap);
                        double ty = y + Math.Clamp(dt * vy, -cap, cap);
                        if (wall)
                        {
                            tx = Math.Clamp(tx, cfg.HalfWidth - 0.5, Width - 0.5 - cfg.HalfWidth);
                            ty = Math.Clamp(ty, cfg.HalfWidth - 0.5, Height - 0.5 - cfg.HalfWidth);
                        }
                        // Cache the first overlapping cell once for the whole footprint.
                        _x0[i] = (int)Math.Floor(tx + shift);
                        _y0[i] = (int)Math.Floor(ty + shift);
                        _tx[i] = tx - _x0[i];
                        _ty[i] = ty - _y0[i];
                    }
                }
        }

        private int Destination(int origin, int x, int y)
        {
            int row = y < 0 ? y + Height : y >= Height ? y - Height : y;
            int col = x < 0 ? x + Width : x >= Width ? x - Width : x;
            int target = row * Width + col;
            if (_wallCount == 0 || target == origin) return target;
            return Trace(origin, x, y, target);
        }

        private int Trace(int origin, int x, int y, int target)
        {
            int sx = origin % Width, sy = origin / Width;
            int dx = x - sx, dy = y - sy;
            if (_walls[target] != 0) return origin;
            int steps = Math.Max(Math.Abs(dx), Math.Abs(dy));
            for (int j = 1; j < steps; ++j)
            {
                int px = sx + (int)Math.Floor((double)dx * j / steps + 0.5);
                int py = sy + (int)Math.Floor((double)dy * j / steps + 0.5);
                if (_walls[(py + Height) % Height * Width + (px + Width) % Width] != 0) return origin;
            }
            return target;
        }

        private static double Overlap(double fraction, double half, int offset)
        {
            if (half == 0.5) return offset == 0 ? 1.0 - fraction : fraction;
            return Math.Clamp(0.5 - Math.Abs(offset - fraction) + half, 0, Math.Min(1, 2 * half)) / (2 * half);
        }

        private void Scatter()
        {
            double half = Transport.HalfWidth;
            int side = half <= 0.5 ? 2 : 3;
            bool soft = Transport.Mixing == "softmax", embedded = Transport.Embedded;
            Array.Clear(_scratch, 0, _scratch.Length);
            Array.Clear(_nextParameters, 0, _nextParameters.Length);
            Array.Clear(_weight, 0, _weight.Length);
            Array.Clear(_peak, 0, _peak.Length);

            // The default is corner-major to retain the original accumulation order.
            // Softmax combines all incoming channels from a source before exponentiation.
            Span<int> targets = stackalloc int[36];
            Span<double> parcels = stackalloc double[36];
            int corners = side * side;
            for (int outer = 0; outer < (soft ? _n : corners); outer++)
            {
                int count = 0;
                int cornerY = outer / side, cornerX = outer % side;
                for (int inner = 0; inner < (soft ? corners : _n); inner++)
                {
                    int ox = soft ? inner % side : cornerX;
                    int oy = soft ? inner / side : cornerY;
                    int cell = soft ? outer : inner;
                    for (int i = cell; i < _state.Length; i += _n)
                    {
                        if (_state[i] == 0) continue;
                        double wx = Overlap(_tx[i], half, ox);
                        double wy = Overlap(_ty[i], half, oy);
                        double mass = _state[i] * (wy * wx);
                        if (mass == 0) continue;
                        int target = Destination(cell, _x0[i] + ox, _y0[i] + oy);
                        _scratch[i - cell + target] += mass;
                        if (soft)
                        {
                            int t = 0;
                            while (t < count && targets[t] != target) t++;
                            if (t == count)
                            {
                                targets[t] = target;
                                parcels[t] = 0;
                                count++;
                            }
                            parcels[t] += mass;
                        }
                        else if (embedded)
                            Mix(cell, target, mass, false);
                    }
                }
                for (int t = 0; t < count; t++)
                    Mix(outer, targets[t], parcels[t], true);
            }
            for (int i = 0; i < _weight.Length; i++)
            {
                if (_weight[i] == 0) continue;
                double denominator = _weight[i] + (soft ? 1e-10 * Math.Exp(-_peak[i]) : 0);
                for (int k = i; k < _parameters.Length; k += _n)
                    _nextParameters[k] /= denominator;
            }
        }

        private void Mix(int source, int target, double mass, bool soft)
        {
            // Scale exp(mass)-1 and its running sum by the largest incoming exponential.
            double scale = 1, weight = mass;
            if (soft)
            {
                double peak = Math.Max(mass, _peak[target]);
                scale = Math.Exp(_peak[target] - peak);
                _peak[target] = peak;
                weight = mass < 1e-8 ? mass * (1 + mass * 0.5) * Math.Exp(-peak) :
                    Math.Exp(mass - peak) * (1 - Math.Exp(-mass));
            }
            _weight[target] = scale * _weight[target] + weight;
            for (int k = 0; k < _parameters.Length; k += _n)
                _nextParameters[k + target] = scale * _nextParameters[k + target] + weight * _parameters[k + source];
        }
    }
}
