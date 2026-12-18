using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>
    /// Lenia kernel construction (spec/lenia-experiments.md): the selected radial profile,
    /// built directly in wrapped (torus) coordinates with the center at [0, 0],
    /// normalized to sum 1.
    /// </summary>
    public static class RingKernel
    {
        /// <summary>Steepness of the exponential core.</summary>
        public const double Alpha = 4.0;
        private static readonly double[] UnitWeight = { 1.0 };

        /// <summary>
        /// Normalized single-ring kernel on a torus, row-major, origin at [0, 0].
        /// Core: K(r) = exp(Alpha - Alpha / (4 r (1 - r))) for 0 &lt; r &lt; 1, else 0,
        /// where r = distance / radius.
        /// </summary>
        public static double[] Build(int width, int height, int radius) =>
            Build(width, height, radius, 2, UnitWeight);

        /// <summary>Build the kernel of a Classic rule with the FFT origin at index zero.</summary>
        public static double[] Build(int width, int height, LeniaRule rule)
        {
            if (rule == null) throw new ArgumentNullException(nameof(rule));
            return Build(width, height, rule, 0);
        }

        /// <summary>Normalized kernel for one ordered interaction.</summary>
        public static double[] Build(int width, int height, LeniaRule rule, int interaction)
        {
            if (rule == null) throw new ArgumentNullException(nameof(rule));
            var edge = rule.Interactions[interaction];
            return Build(width, height, rule.Radius, edge.KernelId, edge.Weights, edge.RadiusScale);
        }

        private static double[] Build(int width, int height, int radius, int kernelId,
            IReadOnlyList<double> weights, double scale = 1)
        {
            if (radius < 1 || 2L * radius + 1 > Math.Min(width, height) || 2.0 * radius * scale + 1 > Math.Min(width, height))
                throw new ArgumentException($"radius {radius} does not fit a {width}x{height} torus");
            var kernel = new double[checked(width * height)];
            Fill(width, height, radius, kernelId, weights, kernel, scale);
            return kernel;
        }

        /// <summary>Normalized 3D kernel with its FFT origin at (0,0,0). See spec/lenia-research.md.</summary>
        public static double[] BuildVolume(int width, int height, int depth, LeniaRule rule)
        {
            LeniaVolume.CheckGrid(width, height, depth, rule);
            var kernel = new double[width * height * depth];
            Fill(width, height, rule.Radius, rule.KernelId, rule.Weights, kernel, depth: depth);
            return kernel;
        }

        internal static void Fill(int width, int height, int radius, int kernelId,
            IReadOnlyList<double> weights, double[] kernel, double scale = 1, int depth = 1)
        {
            double total = 0.0;
            int bands = weights.Count;
            // The wrapped corners contain the entire sampled support. Include a one-cell
            // margin so rounding at a scaled edge is still decided by the radial test.
            int reach = (int)Math.Ceiling(radius * scale) + 1;
            Array.Clear(kernel, 0, kernel.Length);
            bool standardRing = depth == 1 && scale == 1 && kernelId == 2 && bands == 1 && weights[0] == 1.0;
            for (int row = 0; row < height * depth; row++)
            {
                int y = row % height, z = row / height;
                double dy = Math.Min(y, height - y), dz = Math.Min(z, depth - z);
                if (dy > reach || dz > reach) continue;
                for (int x = 0; x < width; x++)
                {
                    if (x > reach && x < width - reach) x = width - reach;
                    double dx = Math.Min(x, width - x);
                    // Keep the historical distance expression for the default 2D ring.
                    // Chan normalizes each axis before computing the Euclidean norm.
                    double r = standardRing ? Math.Sqrt(dx * dx + dy * dy) / radius
                        : Math.Sqrt((dx / radius) * (dx / radius) + (dy / radius) * (dy / radius) +
                            (dz / radius) * (dz / radius));
                    if (r >= scale)
                    {
                        kernel[row * width + x] = 0;
                        continue;
                    }
                    // Zero weights still occupy a band. Normalize the whole shell once.
                    double scaled = r * bands / scale;
                    int band = Math.Min((int)scaled, bands - 1);
                    double value = Core(scaled - (int)scaled, kernelId) * weights[band];
                    kernel[row * width + x] = value;
                    total += value;
                }
            }
            if (total <= 0.0 || !double.IsFinite(total))
                throw new ArgumentException($"degenerate kernel for radius {radius}");
            for (int row = 0; row < height * depth; row++)
            {
                int y = row % height, z = row / height;
                if (Math.Min(y, height - y) > reach || Math.Min(z, depth - z) > reach) continue;
                for (int x = 0; x < width; x++)
                {
                    if (x > reach && x < width - reach) x = width - reach;
                    kernel[row * width + x] /= total;
                }
            }
        }

        private static double Core(double x, int kernelId)
        {
            if (kernelId == 4 && x < 0.25) return 0.5;
            if (kernelId >= 3) return x >= 0.25 && x <= 0.75 ? 1.0 : 0.0;
            if (x <= 0.0 || x >= 1.0) return 0.0;
            if (kernelId == 1)
            {
                double t = 4.0 * x * (1.0 - x);
                double square = t * t;
                return square * square;
            }
            return Math.Exp(Alpha - Alpha / (4.0 * x * (1.0 - x)));
        }
    }

    /// <summary>
    /// Common Lenia machinery (spec/lenia-experiments.md): state, seeding, and the
    /// kernel/potential/growth pipeline. State is flat row-major float64.
    /// Subclasses implement one update rule each. ε tier (1e-6).
    /// </summary>
    public abstract class LeniaBase : IFloatFrameSource
    {
        private readonly Fft2Plan _plan;
        private (double[] Re, double[] Im)[] _spectra;
        private readonly (double[] Re, double[] Im)[] _sources;
        private readonly double[] _potential; // convolution result buffer
        private readonly double[] _potentialIm; // convolution scratch

        private protected double[] _state;

        public int Width { get; }
        public int Height { get; }
        /// <summary>The active rule. For Flow the transport threshold is available on FlowLenia.Theta.</summary>
        public LeniaRule Rule { get; private set; }
        public int Channels => Rule.Channels;
        public int Radius => Rule.Radius;
        public double Mu => Rule.Mu;
        public double Sigma => Rule.Sigma;
        public double Dt => Rule.Dt;
        public int Generation { get; private set; }
        public int StartGeneration { get; private set; }
        public uint Seed { get; private set; }

        /// <summary>All channels in planar order, then rows and columns within each channel.</summary>
        public ReadOnlySpan<double> State => _state;

        public ReadOnlySpan<double> Plane(int channel)
        {
            CheckChannel(channel);
            return State.Slice(channel * Width * Height, Width * Height);
        }

        private void CheckChannel(int channel)
        {
            if ((uint)channel >= Channels) throw new ArgumentOutOfRangeException(nameof(channel));
        }

        private protected FlowTransport? TransportProfile { get; set; }

        private protected LeniaBase(int width, int height, LeniaRule rule, FlowTransport? transport = null)
        {
            TransportProfile = transport;
            Width = width;
            Height = height;
            ValidateRule(rule);
            Rule = rule;
            rule.CheckGrid(width, height);
            int n = checked(width * height);
            _plan = new Fft2Plan(width, height);
            _spectra = Spectra(rule, null);
            _sources = new (double[], double[])[Channels];
            for (int i = 0; i < Channels; i++) _sources[i] = (new double[n], new double[n]);
            _state = new double[checked(n * Channels)];
            _potential = new double[n];
            _potentialIm = new double[n];
        }

        private (double[] Re, double[] Im)[] Spectra(LeniaRule rule, LeniaRule? previous)
        {
            if (previous != null && previous.MatchesKernel(rule)) return _spectra;
            var spectra = new (double[] Re, double[] Im)[rule.Interactions.Count];
            for (int i = 0; i < spectra.Length; i++)
            {
                var edge = rule.Interactions[i];
                if (previous != null && previous.Radius == rule.Radius)
                    for (int j = 0; j < previous.Interactions.Count; j++)
                        if (edge.SameKernel(previous.Interactions[j])) { spectra[i] = _spectra[j]; break; }
                if (spectra[i].Re != null) continue;
                for (int j = 0; j < i; j++)
                    if (edge.SameKernel(rule.Interactions[j])) { spectra[i] = spectra[j]; break; }
                if (spectra[i].Re == null)
                {
                    double[] samples = new double[checked(Width * Height)];
                    FillKernel(samples, rule, i);
                    var imaginary = new double[samples.Length];
                    _plan.Forward(samples, imaginary);
                    spectra[i] = (samples, imaginary);
                }
            }
            return spectra;
        }

        /// <summary>
        /// Change a rule between steps without touching the field, clock, or reset point
        /// (spec/lenia-experiments.md). Only Flow accepts a transport threshold. Radius, ring weights
        /// and kernel ID determine the spectrum. Construct a replacement before committing.
        /// </summary>
        public void Reconfigure(LeniaRule rule, double? theta = null) => Prepare(rule, theta).Commit();

        /// <summary>
        /// Prepare the same change before opening an undo transaction. Invoke the returned
        /// action once to commit. Preparing another change invalidates pending actions.
        /// Like Step, prepare and commit must both run under the host's exclusive world lock.
        /// </summary>
        public Action PrepareReconfigure(LeniaRule rule, double? theta = null) => Prepare(rule, theta).Commit;

        internal void FillKernel(double[] samples, LeniaRule rule, int index)
        {
            var edge = rule.Interactions[index];
            if (TransportProfile?.Profile == "plantec")
                FlowTransport.FillKernel(Width, Height, rule.Radius, edge, samples);
            else
                RingKernel.Fill(Width, Height, rule.Radius, edge.KernelId, edge.Weights, samples, edge.RadiusScale);
        }

        private long _revision;

        private void ValidateRule(LeniaRule rule)
        {
            if (rule == null) throw new ArgumentNullException(nameof(rule));
            if (TransportProfile != null)
                TransportProfile.Validate(Width, Height, rule);
            else if (!(this is ClassicLenia) && !rule.HasDefaultProfile)
                throw new ArgumentException("Custom kernels and growth functions require Classic Lenia.", nameof(rule));
        }

        private RuleEdit Prepare(LeniaRule rule, double? theta)
        {
            ValidateRule(rule);
            if (theta.HasValue && (!(this is FlowLenia) || !double.IsFinite(theta.Value) || theta.Value <= 0))
                throw new ArgumentOutOfRangeException(nameof(theta), "Only Flow accepts a positive, finite theta.");

            if (TransportProfile?.Embedded == true && Rule.Interactions.Count != rule.Interactions.Count)
                throw new ArgumentException("Changing Flow interactions requires a new world.");
            if (rule.Channels != Channels) throw new ArgumentException("Changing the channel layout requires a new world.");
            rule.CheckGrid(Width, Height);
            return new RuleEdit(this, rule, theta, Spectra(rule, Rule));
        }

        // Direct scalar edits allocate nothing. Only the optional deferred action escapes.
        private readonly struct RuleEdit
        {
            private readonly LeniaBase world;
            private readonly long revision;
            private readonly LeniaRule rule;
            private readonly double? theta;
            private readonly (double[] Re, double[] Im)[] spectra;

            internal RuleEdit(LeniaBase world, LeniaRule rule, double? theta, (double[], double[])[] spectra)
            {
                this.world = world;
                this.rule = rule;
                this.theta = theta;
                this.spectra = spectra;
                revision = ++world._revision;
            }

            internal void Commit()
            {
                if (world._revision != revision) throw new InvalidOperationException("Stale Lenia rule edit.");
                ++world._revision;
                world._spectra = spectra;
                world.Rule = rule;
                if (theta.HasValue) ((FlowLenia)world).Theta = theta.Value;
            }
        }

        /// <summary>
        /// Uniform random fill: one PCG32 draw per cell in row-major order,
        /// value = draw / 2^32 * density.
        /// </summary>
        public void SeedSoup(double density, uint seed)
        {
            if (this is FlowLenia { IsExtended: true } && (!double.IsFinite(density) || density < 0))
                throw new ArgumentOutOfRangeException(nameof(density));
            InitializeSoup(_state, density, seed);
            Generation = 0;
            _initial = null;
            _blobs = null;
            _density = density;
            StartGeneration = 0;
            Seed = seed;
            if (this is FlowLenia flow && flow.IsExtended) flow.Seeded();
        }

        private void InitializeSoup(double[] field, double density, uint seed)
        {
            var rng = new Pcg32(seed);
            for (int i = 0; i < Width * Height; i++)
                field[i] = rng.NextU32() / 4294967296.0 * density;
            RepeatFirstPlane(field);
        }

        /// <summary>
        /// Seeded gaussian bumps with wrapped distances; 3 draws per blob in order
        /// cx (% Width), cy (% Height), amplitude (0.5 + 0.5 * draw / 2^32); the
        /// accumulated field is clipped to [0, 1].
        /// </summary>
        public void SeedBlobs(int blobs, uint seed)
        {
            InitializeBlobs(_state, blobs, seed, Radius);
            Generation = 0;
            _initial = null;
            _blobs = blobs;
            _blobRadius = Radius;
            StartGeneration = 0;
            Seed = seed;
            if (this is FlowLenia flow && flow.IsExtended) flow.Seeded();
        }

        private void InitializeBlobs(double[] field, int blobs, uint seed, int radius)
        {
            var rng = new Pcg32(seed);
            var cx = new int[blobs];
            var cy = new int[blobs];
            var amp = new double[blobs];
            for (int b = 0; b < blobs; b++)
            {
                cx[b] = (int)(rng.NextU32() % (uint)Width);
                cy[b] = (int)(rng.NextU32() % (uint)Height);
                amp[b] = 0.5 + 0.5 * (rng.NextU32() / 4294967296.0);
            }
            Array.Clear(field, 0, field.Length);
            double rb = Math.Max(radius / 2.0, 1.0);
            for (int b = 0; b < blobs; b++) // blob-major, matching the reference's accumulation order
            {
                for (int y = 0; y < Height; y++)
                {
                    double ady = Math.Abs((double)y - cy[b]);
                    double dy = Math.Min(ady, Height - ady);
                    for (int x = 0; x < Width; x++)
                    {
                        double adx = Math.Abs((double)x - cx[b]);
                        double dx = Math.Min(adx, Width - adx);
                        field[y * Width + x] += amp[b] * Math.Exp(-(dx * dx + dy * dy) / (2.0 * rb * rb));
                    }
                }
            }
            for (int i = 0; i < Width * Height; i++)
                field[i] = Math.Clamp(field[i], 0.0, 1.0);
            RepeatFirstPlane(field);
        }

        private void RepeatFirstPlane(double[] field)
        {
            int n = Width * Height;
            for (int c = 1; c < Channels; c++) Array.Copy(field, 0, field, c * n, n);
        }

        // Keep the radius used by the original recipe. Hot edits must never change
        // the start even when no explicit array was stored.
        private double[]? _initial;
        private int? _blobs;
        private int _blobRadius;
        private double _density;

        private void Replay(double[] field)
        {
            if (_initial != null) Array.Copy(_initial, field, field.Length);
            else if (_blobs.HasValue) InitializeBlobs(field, _blobs.Value, Seed, _blobRadius);
            else InitializeSoup(field, _density, Seed);
            if (_initial == null && this is FlowLenia flow && flow.IsExtended)
                flow.ApplyStartWalls(field);
        }

        /// <summary>Restore the saved start. An explicit seed starts a new random recipe under the active rule.</summary>
        public void Reset(uint? seed = null)
        {
            // A seeded reset can change the occupied support, especially for narrow blobs.
            var previous = seed.HasValue && _initial == null && this is FlowLenia { Transport: { Embedded: true } }
                ? CopyStart() : null;
            if (seed.HasValue)
            {
                Seed = seed.Value;
                _blobRadius = Radius;
            }
            Replay(_state);
            Generation = StartGeneration;
            if (this is FlowLenia flow && flow.IsExtended) flow.ResetEnvironment(previous);
        }

        /// <summary>Copy the saved start without changing the live field or clock.</summary>
        public double[] CopyStart()
        {
            var field = new double[_state.Length];
            Replay(field);
            return field;
        }

        /// <summary>Make the current field and generation the new reset point.</summary>
        public void SetStart() => SetStart(_state, Generation);

        /// <summary>Load an independent reset field and clock, leaving the current state untouched.</summary>
        public void SetStart(ReadOnlySpan<double> state, int generation) => SaveStart(state, generation, false);

        private void SaveStart(ReadOnlySpan<double> state, int generation, bool initialized)
        {
            if (generation < 0) throw new ArgumentOutOfRangeException(nameof(generation));
            if (state.Length != _state.Length)
                throw new ArgumentException($"expected {_state.Length} values, got {state.Length}");
            if (this is FlowLenia flow && flow.IsExtended)
            {
                if (initialized) flow.CaptureStart();
                else flow.MatchDensity(state, start: true);
            }
            _initial = state.ToArray();
            _blobs = null;
            StartGeneration = generation;
        }

        private protected void InitializeStart(ReadOnlySpan<double> state, int generation, uint seed)
        {
            SaveStart(state, generation, true);
            Seed = seed;
            Reset();
        }

        /// <summary>Load an explicit (Height, Width) row-major state.</summary>
        public void SetState(ReadOnlySpan<double> state)
        {
            SetStart(state, 0);
            if (this is FlowLenia flow && flow.IsExtended) flow.ResetEnvironment();
            state.CopyTo(_state);
            Generation = 0;
        }

        /// <summary>Restore a saved state at a given generation (catalog loads).</summary>
        public void SetState(ReadOnlySpan<double> state, int generation)
        {
            if (generation < 0 && this is FlowLenia flow && flow.IsExtended)
                throw new ArgumentOutOfRangeException(nameof(generation));
            SetState(state);
            Generation = generation;
        }

        /// <summary>
        /// Load a (Height, Width) state at a given generation (spec/README.md "A world's state and
        /// its start"). Without <paramref name="keepStart"/> it is
        /// <see cref="SetState(ReadOnlySpan{double}, int)"/>: the state also becomes the start
        /// <see cref="Reset"/> returns to. With it the start stays as it was and nothing is copied
        /// for it, so showing a saved frame or putting back an undo point allocates nothing.
        /// </summary>
        public void SetState(ReadOnlySpan<double> state, int generation, bool keepStart)
        {
            if (!keepStart)
            {
                SetState(state, generation);
                return;
            }
            if (state.Length != _state.Length)
                throw new ArgumentException($"expected {_state.Length} values, got {state.Length}");
            if (this is FlowLenia flow && flow.IsExtended)
            {
                if (generation < 0) throw new ArgumentOutOfRangeException(nameof(generation));
                flow.MatchDensity(state, start: false);
            }
            state.CopyTo(_state);
            Generation = generation;
        }

        /// <summary>Paint one cell in place (Classic in [0, 1], Flow nonnegative with no upper bound); does not reset the generation.</summary>
        public void SetCell(int x, int y, double value) => SetCell(x, y, value, 0);

        public void SetCell(int x, int y, double value, int channel)
        {
            CheckChannel(channel);
            if (x < 0 || x >= Width || y < 0 || y >= Height)
                throw new ArgumentOutOfRangeException($"cell ({x}, {y}) outside {Width}x{Height}");
            if (this is FlowLenia flow && flow.IsExtended)
                flow.EditDensity(y * Width + x, channel, value);
            else
                _state[(channel * Height + y) * Width + x] = value;
        }

        /// <summary>Restore a rectangle (inclusive corners) to the family blank, 0.0 (spec/patterns.md "Clear").</summary>
        public void ClearRect(int x0, int y0, int x1, int y1)
        {
            for (int y = y0; y <= y1; y++)
                for (int x = x0; x <= x1; x++)
                    for (int c = 0; c < Channels; ++c) SetCell(x, y, 0.0, c);
        }

        public void Step(int n = 1)
        {
            if (this is FlowLenia && (n < 0 || Generation > int.MaxValue - n))
                throw new ArgumentOutOfRangeException(nameof(n));
            for (int s = 0; s < n; s++)
            {
                StepOnce();
                Generation++;
            }
        }

        /// <summary>
        /// Advance exactly one generation and write all observed fields into the caller's
        /// reusable buffers. Their generation label identifies the input field.
        /// </summary>
        public void StepObserved(LeniaDiagnostics output) => Observe(output, advance: true);

        /// <summary>
        /// Inspect the next update without changing the world, its clock or its reset point.
        /// Like Step, this uses the world's FFT scratch and requires exclusive access.
        /// </summary>
        public void Preview(LeniaDiagnostics output) => Observe(output, advance: false);

        private void Observe(LeniaDiagnostics output, bool advance)
        {
            if (output == null) throw new ArgumentNullException(nameof(output));
            if (advance && this is FlowLenia && Generation == int.MaxValue)
                throw new ArgumentOutOfRangeException(nameof(Generation));
            output.Begin(this);
            StepOnce(output, advance);
            if (advance)
            {
                State.CopyTo(output.Next);
                Generation++;
            }
            output.Finish();
            if (this is AsymptoticLenia || (this is FlowLenia flow && !flow.IsExtended))
            {
                output.Growth.CopyTo(output.Response, 0);
                output.Change.CopyTo(output.Contribution, 0);
            }
        }

        /// <summary>Write a solo plane. The one-plane frame API defaults to channel zero.</summary>
        public void WriteFrame(double[] frame) => WriteFrame(frame, 0);

        public void WriteFrame(double[] frame, int channel)
        {
            if (frame.Length != Width * Height)
                throw new ArgumentException($"expected {Width * Height} values, got {frame.Length}");
            if (this is FlowLenia) LeniaDiagnostics.Normalize(Plane(channel), frame);
            else Plane(channel).CopyTo(frame);
        }

        public double[] Frame() => Frame(0);

        public double[] Frame(int channel)
        {
            var frame = new double[Width * Height];
            WriteFrame(frame, channel);
            return frame;
        }

        public void WriteComposite(Span<byte> rgb, ReadOnlySpan<double> scales = default) =>
            WriteComposite(State, Channels, rgb, scales);

        /// <summary>Write interleaved RGB8, with additive colors and optional positive per-channel divisors.</summary>
        public static void WriteComposite(ReadOnlySpan<double> planes, int channels, Span<byte> rgb,
            ReadOnlySpan<double> scales = default)
        {
            if (channels < 1 || channels > LeniaRule.MaxChannels || planes.Length % channels != 0 ||
                3L * (planes.Length / channels) != rgb.Length)
                throw new ArgumentException("Incompatible composite dimensions.");
            if (!scales.IsEmpty && scales.Length != channels)
                throw new ArgumentException("Expected one scale per channel.");
            foreach (double scale in scales)
                if (!(scale > 0) || !double.IsFinite(scale)) throw new ArgumentOutOfRangeException(nameof(scales));
            static byte Encode(double v) => (byte)(Math.Min(1, v) * 255 + 0.5);
            int n = planes.Length / channels;
            for (int i = 0; i < n; i++)
            {
                double r = 0, g = 0, b = 0;
                for (int c = 0; c < channels; c++)
                {
                    double v = Math.Clamp(planes[c * n + i] / (scales.IsEmpty ? 1 : scales[c]), 0, 1);
                    switch (channels == 1 ? 6 : c)
                    {
                        case 0: r += v; break;
                        case 1: g += v; break;
                        case 2: b += v; break;
                        case 3: r += v; g += v; break;
                        case 4: r += v; b += v; break;
                        case 5: g += v; b += v; break;
                        case 6: r += v; g += v; b += v; break;
                        case 7: r += v; g += v * 0.5; break;
                    }
                }
                rgb[3 * i] = Encode(r);
                rgb[3 * i + 1] = Encode(g);
                rgb[3 * i + 2] = Encode(b);
            }
        }

        private protected abstract void StepOnce(LeniaDiagnostics? output = null, bool advance = true);

        private protected void TransformSources()
        {
            for (int c = 0; c < Channels; ++c)
            {
                var source = _sources[c];
                Plane(c).CopyTo(source.Re);
                Array.Clear(source.Im, 0, source.Im.Length);
                _plan.Forward(source.Re, source.Im);
            }
        }

        // A single potential for scalar updates.
        private protected double[] Potential()
        {
            TransformSources();
            return Potential(0);
        }

        private protected double[] Potential(int index)
        {
            var source = _sources[Rule.Interactions[index].Source];
            var kernel = _spectra[index];
            FftConv.ConvolveSpectrum(_plan, source.Re, source.Im, kernel.Re, kernel.Im, _potential, _potentialIm);
            return _potential;
        }

        public double Growth(double u) => Growth(u, 0);

        public double Growth(double u, int interaction) => Rule.Interactions[interaction].Growth(u);
    }
}
