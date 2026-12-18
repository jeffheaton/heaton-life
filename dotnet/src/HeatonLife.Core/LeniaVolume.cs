using System;

namespace HeatonLife
{
    /// <summary>The two axes in a volume view, horizontal first (spec/lenia-research.md).</summary>
    public enum VolumePlane { XY, XZ, YZ }

    /// <summary>
    /// Single-channel Classic Lenia on a 3D torus (spec/lenia-research.md).
    /// Linear storage is X fastest, then Y, then Z. The default frame is a maximum projection onto XY.
    /// Each world owns its FFT buffers. Step and WriteFrame allocate no memory.
    /// </summary>
    public sealed class LeniaVolume : IFloatFrameSource
    {
        private readonly Fft3Plan _plan;
        private readonly double[] _kernelRe, _kernelIm, _potential, _scratch, _state, _start;
        public int Width { get; }
        public int Height { get; }
        public int Depth { get; }
        public int Generation { get; private set; }
        public int StartGeneration { get; private set; }
        public LeniaRule Rule { get; }
        public string SourceId { get; }
        public ReadOnlySpan<double> State => _state;

        /// <summary>Budget for fields, FFT, staging and temporary copies. Reserve UI history separately.</summary>
        public static long EstimateBytes(int width, int height, int depth)
        {
            const int side = LeniaSpecimen.MaxSide;
            if (width < 1 || height < 1 || depth < 1 || width > side || height > side || depth > side ||
                (long)width * height * depth > LeniaSpecimen.MaxCells)
                throw new ArgumentException("Invalid or oversized Lenia volume dimensions.");
            return 12L * sizeof(double) * width * height * depth + 512L * (width + height + depth);
        }

        internal static void CheckGrid(int width, int height, int depth, LeniaRule rule,
            long maxWorkspaceBytes = long.MaxValue)
        {
            if (rule == null) throw new ArgumentNullException(nameof(rule));
            if (EstimateBytes(width, height, depth) > Math.Min(maxWorkspaceBytes, LeniaRule.MaxBytes))
                throw new ArgumentException("The Lenia volume exceeds the memory budget.");
            if (rule.IsExpanded) throw new ArgumentException("A volume requires single-channel Classic Lenia.");
            rule.CheckGrid(width, height);
            if (2L * rule.Radius + 1 > depth) throw new ArgumentException("The radius does not fit this depth.");
        }

        public LeniaVolume(int width, int height, int depth, LeniaRule rule, ReadOnlySpan<double> initial,
            int startGeneration = 0, string sourceId = "", long maxWorkspaceBytes = long.MaxValue)
        {
            CheckGrid(width, height, depth, rule, maxWorkspaceBytes);
            if (startGeneration < 0) throw new ArgumentOutOfRangeException(nameof(startGeneration));
            if (sourceId == null || sourceId.Length > 128) throw new ArgumentException("Invalid volume source ID.");
            foreach (char c in sourceId)
                if (c < ' ' || c > '~') throw new ArgumentException("Expected a printable ASCII volume source ID.");
            int n = width * height * depth;
            CheckCells(initial, n);
            Width = width;
            Height = height;
            Depth = depth;
            Rule = rule;
            SourceId = sourceId;
            Generation = StartGeneration = startGeneration;
            _plan = new Fft3Plan(width, height, depth);
            _kernelRe = RingKernel.BuildVolume(width, height, depth, rule);
            _kernelIm = new double[n];
            _plan.Transform(_kernelRe, _kernelIm, false);
            _potential = new double[n];
            _scratch = new double[n];
            _state = initial.ToArray();
            _start = initial.ToArray();
        }

        public void Step(int n = 1)
        {
            if (n < 0 || n > int.MaxValue - Generation) throw new ArgumentOutOfRangeException(nameof(n));
            var edge = Rule.Interactions[0];
            for (int k = 0; k < n; k++)
            {
                _state.CopyTo(_potential, 0);
                Array.Clear(_scratch, 0, _scratch.Length);
                _plan.Transform(_potential, _scratch, false);
                FftConv.Multiply(_potential, _scratch, _kernelRe, _kernelIm, _potential, _scratch);
                _plan.Transform(_potential, _scratch, true);
                for (int i = 0; i < _state.Length; ++i)
                    _state[i] = Math.Clamp(_state[i] + Rule.Dt * edge.Growth(_potential[i]), 0.0, 1.0);
                ++Generation;
            }
        }

        public double[] CopyStart() => (double[])_start.Clone();

        public void SetStart() => SetStart(_state, Generation);

        public void SetStart(ReadOnlySpan<double> state, int generation)
        {
            if (generation < 0) throw new ArgumentOutOfRangeException(nameof(generation));
            CheckCells(state, _start.Length);
            state.CopyTo(_start);
            StartGeneration = generation;
        }

        public void Reset(uint? seed = null)
        {
            _start.CopyTo(_state, 0);
            Generation = StartGeneration;
        }

        public void SetState(ReadOnlySpan<double> state, int generation, bool keepStart = true)
        {
            if (generation < 0) throw new ArgumentOutOfRangeException(nameof(generation));
            CheckCells(state, _state.Length);
            state.CopyTo(_state);
            Generation = generation;
            if (!keepStart) SetStart();
        }

        private static void CheckCells(ReadOnlySpan<double> cells, int count)
        {
            if (cells.Length != count) throw new ArgumentException("The voxel count does not match the volume.");
            foreach (double value in cells)
                if (!(value >= 0 && value <= 1))
                    throw new ArgumentException("A Lenia voxel must be finite and in [0,1].");
        }

        private int Offset(int x, int y, int z, int width = 1, int height = 1, int depth = 1)
        {
            if (x < 0 || y < 0 || z < 0 || width < 1 || height < 1 || depth < 1 ||
                x > Width - width || y > Height - height || z > Depth - depth)
                throw new ArgumentException("Selection is outside the Lenia volume.");
            return (z * Height + y) * Width + x;
        }

        public double Get(int x, int y, int z) => _state[Offset(x, y, z)];

        public void Set(int x, int y, int z, double value)
        {
            if (!(value >= 0 && value <= 1)) throw new ArgumentOutOfRangeException(nameof(value));
            _state[Offset(x, y, z)] = value;
        }

        /// <summary>Copy a bounded, rectangular selection in X-fastest order.</summary>
        public double[] Select(int x, int y, int z, int width, int height, int depth)
        {
            int first = Offset(x, y, z, width, height, depth);
            var result = new double[width * height * depth];
            for (int layer = 0; layer < depth; ++layer)
                for (int row = 0; row < height; ++row)
                    Array.Copy(_state, first + (layer * Height + row) * Width, result,
                        (layer * height + row) * width, width);
            return result;
        }

        /// <summary>Replace an entire cuboid after checking its bounds and all voxels.</summary>
        public void Paste(int x, int y, int z, int width, int height, int depth, ReadOnlySpan<double> cells)
        {
            int first = Offset(x, y, z, width, height, depth);
            CheckCells(cells, width * height * depth);
            if (cells.Overlaps(_state)) cells = cells.ToArray();
            for (int layer = 0; layer < depth; ++layer)
                for (int row = 0; row < height; ++row)
                    cells.Slice((layer * height + row) * width, width)
                        .CopyTo(_state.AsSpan(first + (layer * Height + row) * Width, width));
        }

        public void WriteFrame(double[] frame) => WriteSlice(VolumePlane.XY, 0, frame, true);

        public double[] Slice(VolumePlane plane, int index, bool projection = false) =>
            Render(_state, Width, Height, Depth, plane, index, projection, null);

        public void WriteSlice(VolumePlane plane, int index, double[] target, bool projection = false) =>
            Render(_state, Width, Height, Depth, plane, index, projection,
                target ?? throw new ArgumentNullException(nameof(target)));

        /// <summary>
        /// Composite toward increasing depth on the hidden axis. Each voxel supplies
        /// its density as both opacity and emitted intensity (spec/lenia-research.md).
        /// </summary>
        public double[] RenderVolume(VolumePlane plane = VolumePlane.XY) => Composite(plane, null);

        /// <summary>Write an opacity rendering into a caller-owned buffer without allocation.</summary>
        public void WriteVolume(VolumePlane plane, double[] target) =>
            Composite(plane, target ?? throw new ArgumentNullException(nameof(target)));

        private double[] Composite(VolumePlane plane, double[]? target)
        {
            var (cols, rows, layers, dx, dy, dz) = View(Width, Height, Depth, plane);
            target ??= new double[cols * rows];
            if (target.Length != cols * rows) throw new ArgumentException("Incorrect volume image size.");
            for (int row = 0; row < rows; ++row)
                for (int col = 0; col < cols; ++col)
                {
                    double value = 0, opacity = 0;
                    int src = row * dy + col * dx;
                    for (int layer = 0; layer < layers && opacity < 1; ++layer)
                    {
                        double density = _state[src + layer * dz];
                        double weight = (1 - opacity) * density;
                        value += weight * density;
                        opacity += weight;
                    }
                    target[row * cols + col] = value;
                }
            return target;
        }

        // Horizontal and vertical axes increase rightward and downward. Use a
        // single stride map for slices, projections, rendering and catalog crops.
        private static (int, int, int, int, int, int) View(int width, int height, int depth, VolumePlane plane)
        {
            int area = width * height;
            return plane switch
            {
                VolumePlane.XY => (width, height, depth, 1, width, area),
                VolumePlane.XZ => (width, depth, height, 1, area, width),
                VolumePlane.YZ => (height, depth, width, width, area, 1),
                _ => throw new ArgumentOutOfRangeException(nameof(plane))
            };
        }

        internal static double[] Render(ReadOnlySpan<double> data, int width, int height, int depth,
            VolumePlane plane, int index, bool projection, double[]? target)
        {
            var (cols, rows, layers, dx, dy, dz) = View(width, height, depth, plane);
            if ((uint)index >= layers) throw new ArgumentOutOfRangeException(nameof(index));
            target ??= new double[cols * rows];
            if (target.Length != cols * rows) throw new ArgumentException("Incorrect slice buffer size.");
            int first = projection ? 0 : index, end = projection ? layers : index + 1;
            for (int layer = first; layer < end; ++layer)
                for (int row = 0; row < rows; ++row)
                {
                    int src = layer * dz + row * dy, dst = row * cols;
                    for (int col = 0; col < cols; ++col)
                    {
                        double value = data[src + col * dx];
                        if (layer == first || value > target[dst + col]) target[dst + col] = value;
                    }
                }
            return target;
        }
    }

    /// <summary>Reuse the 2D plan on each XY plane and the same tiled transform along Z.</summary>
    internal sealed class Fft3Plan
    {
        private readonly Fft2Plan _plane;
        private readonly Dft1d _z;
        private readonly int _area, _depth;
        private readonly double[] _real, _imaginary;

        internal Fft3Plan(int width, int height, int depth)
        {
            _plane = new Fft2Plan(width, height);
            _z = new Dft1d(depth);
            _area = width * height;
            _depth = depth;
            _real = new double[Fft2Plan.Tile * depth];
            _imaginary = new double[_real.Length];
        }

        internal void Transform(double[] re, double[] im, bool inverse)
        {
            for (int z = 0; z < _depth; ++z) _plane.TransformPlane(re, im, z * _area, inverse);
            Fft2Plan.TransformAxis(re, im, 0, _area, _depth, inverse, _z, _real, _imaginary);
        }
    }
}
