using System;

namespace HeatonLife
{
    /// <summary>
    /// Caller-owned observation buffers (spec/lenia-behavior.md). Allocate once and pass to
    /// LeniaBase.Preview or LeniaBase.StepObserved. Arrays are overwritten on each observation.
    /// All fields use the same row-major layout as State, with a wrapped kernel origin at (0, 0).
    /// </summary>
    public sealed class LeniaDiagnostics
    {
        public int Width { get; }
        public int Height { get; }
        public int Channels { get; }
        public int Interaction { get; }
        /// <summary>Selected response before weighting, one plane.</summary>
        public double[] Response { get; }
        /// <summary>Selected signed contribution to the destination before clipping, including dt.</summary>
        public double[] Contribution { get; }
        public int InputGeneration { get; private set; }
        public double[] Current { get; }
        public double[] Kernel { get; }
        public double[] Potential { get; }
        /// <summary>Aggregate proposed response by destination, before clipping, relaxation or transport.</summary>
        public double[] Growth { get; }
        /// <summary>Actual signed cell change, Next minus Current.</summary>
        public double[] Change { get; }
        public double[] Next { get; }
        /// <summary>Flow force before multiplying by dt and limiting the displacement.</summary>
        public double[] VelocityX { get; }
        public double[] VelocityY { get; }
        /// <summary>Incoming mass after transport, before any external transfers. Empty outside Flow.</summary>
        public double[] Transported { get; }

        public LeniaDiagnostics(int width, int height, bool flow = false, int channels = 1, int interaction = 0)
        {
            if (width <= 0 || height <= 0) throw new ArgumentException("Expected positive dimensions.");
            Width = width;
            Height = height;
            int n = checked(width * height);
            if (channels < 1 || channels > LeniaRule.MaxChannels)
                throw new ArgumentOutOfRangeException(nameof(channels));
            if ((uint)interaction >= LeniaRule.MaxInteractions) throw new ArgumentOutOfRangeException(nameof(interaction));
            Channels = channels;
            Interaction = interaction;
            Current = new double[checked(n * channels)];
            Response = new double[n];
            Contribution = new double[n];
            Kernel = new double[n];
            Potential = new double[n];
            Growth = new double[Current.Length];
            Change = new double[Current.Length];
            Next = new double[Current.Length];
            Transported = flow ? new double[Current.Length] : Array.Empty<double>();
            VelocityX = flow ? new double[Current.Length] : Array.Empty<double>();
            VelocityY = flow ? new double[Current.Length] : Array.Empty<double>();
        }

        internal void Begin(LeniaBase world)
        {
            if (world.Width != Width || world.Height != Height || world.Channels != Channels ||
                Interaction >= world.Rule.Interactions.Count || (world is FlowLenia) != (VelocityX.Length != 0))
                throw new ArgumentException("Observation buffers must match the world dimensions and Flow mode.");
            InputGeneration = world.Generation;
            world.State.CopyTo(Current);
            world.FillKernel(Kernel, world.Rule, Interaction);
            Array.Clear(Growth, 0, Growth.Length);
        }

        internal void Finish()
        {
            for (int i = 0; i < Change.Length; ++i)
                Change[i] = Next[i] - Current[i];
        }

        /// <summary>
        /// Map a display field to [0,1] and return the scale in raw units. Signed mode centers
        /// zero at 0.5. Fit mode stretches even small variations to the full range.
        /// </summary>
        public static double Normalize(ReadOnlySpan<double> data, Span<double> output, bool signed = false, bool fit = false)
        {
            if (output.Length != data.Length)
                throw new ArgumentException("Display buffer must match the input length.", nameof(output));
            double scale = fit ? 0 : 1;
            for (int i = 0; i < data.Length; ++i)
                scale = Math.Max(scale, Math.Abs(data[i]));
            if (scale == 0) scale = 1;
            for (int i = 0; i < data.Length; ++i)
            {
                double value = data[i] / scale;
                output[i] = signed ? 0.5 + 0.5 * value : Math.Max(0, value);
            }
            return scale;
        }
    }
}
