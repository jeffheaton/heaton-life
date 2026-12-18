using System;
using System.Runtime.InteropServices;

namespace HeatonLife
{
    /// <summary>
    /// Raw simulation state to bytes and back, for every family — the C#
    /// counterpart of the Python reference's <c>CODECS</c> table
    /// (python/src/heaton_life/conformance.py). Byte-state families travel as-is;
    /// double-state families as explicit little-endian IEEE-754, written a byte at
    /// a time so a saved world is identical on any machine regardless of host
    /// endianness.
    ///
    /// This belongs to the library because it was otherwise written three times:
    /// once in the app's world catalog, once in the conformance runner, and once —
    /// correctly — in Python. A host that wants to save, load, or verify a world
    /// through <see cref="ISimulation"/> should call this rather than switch on the
    /// concrete family.
    ///
    /// The layout is the one already on disk in shipped saves; it is a storage
    /// contract, not merely an implementation detail. Do not change it. (Extended
    /// once, in 1.1.0 — 2026-08-22, after the 1.0.0 packages shipped: an elementary
    /// save carries the space-time diagram after the tape. Tape-only saves, which is
    /// what 1.0.0 writes, still load; 1.0.0 cannot read the extended ones.)
    ///
    /// A rule-table world (<see cref="RuleTableCA"/>, 1.2.0) saves its grid verbatim, as every
    /// byte family does, and not its rule: the host keeps the rule (its name, or the rule file
    /// for a rule outside the starter set) and makes the world of that rule to load into.
    /// </summary>
    public static class StateCodec
    {
        /// <summary>Serialize a world's raw state. Round-trips through <see cref="Load(ISimulation, byte[], int)"/>.</summary>
        public static byte[] Save(ISimulation sim)
        {
            switch (sim)
            {
                case LifeLike life: return life.State.ToArray();
                case Cyclic cyclic: return cyclic.State.ToArray();
                case Wireworld wire: return wire.State.ToArray();
                case Generations generations: return generations.State.ToArray();
                case MergeLife merge: return merge.State.ToArray();
                case Elementary elementary: return ElementaryBytes(elementary);
                case GrayScott gray: return DoubleBytes(gray.State);
                case LeniaBase lenia: return DoubleBytes(lenia.State);
                case LeniaVolume volume: return DoubleBytes(volume.State);
                case Boids boids: return DoubleBytes(boids.State);
                case LargerThanLife ltl: return ltl.State.ToArray();
                case RuleTableCA table: return table.State.ToArray();
                default:
                    throw new ArgumentException(
                        $"no state serializer for {sim.GetType().Name}", nameof(sim));
            }
        }

        /// <summary>
        /// Restore bytes produced by <see cref="Save"/> into a world of the same
        /// family and dimensions, at the given generation. The state also becomes the
        /// world's start, the one Reset returns to.
        /// </summary>
        public static void Load(ISimulation sim, byte[] bytes, int generation)
            => Load(sim, bytes, generation, keepStart: false);

        /// <summary>
        /// Restore bytes produced by <see cref="Save"/> into a world of the same family and
        /// dimensions, at the given generation (spec/README.md "A world's state and its
        /// start"). With <paramref name="keepStart"/> the world's start stays as it was and
        /// nothing is copied for it: how a host shows a timeline frame or puts back an undo
        /// point, Reset still going to the world's own start. On a little-endian host (every
        /// one .NET and Unity run on today) that path allocates nothing, the double families'
        /// bytes read in place.
        /// </summary>
        public static void Load(ISimulation sim, byte[] bytes, int generation, bool keepStart)
        {
            if (bytes == null)
                throw new ArgumentNullException(nameof(bytes));
            switch (sim)
            {
                case LifeLike life: life.SetState(bytes, generation, keepStart); break;
                case Cyclic cyclic: cyclic.SetState(bytes, generation, keepStart); break;
                case Wireworld wire: wire.SetState(bytes, generation, keepStart); break;
                case Generations generations: generations.SetState(bytes, generation, keepStart); break;
                case MergeLife merge: merge.SetState(bytes, generation, keepStart); break;
                case Elementary elementary: LoadElementary(elementary, bytes, generation, keepStart); break;
                case GrayScott gray: gray.SetState(Doubles(bytes), generation, keepStart); break;
                case LeniaBase lenia: lenia.SetState(Doubles(bytes), generation, keepStart); break;
                case LeniaVolume volume: volume.SetState(Doubles(bytes), generation, keepStart); break;
                case Boids boids: boids.SetState(Doubles(bytes), generation, keepStart); break;
                case LargerThanLife ltl: ltl.SetState(bytes, generation, keepStart); break;
                case RuleTableCA table: table.SetState(bytes, generation, keepStart); break;
                default:
                    throw new ArgumentException(
                        $"no state restorer for {sim.GetType().Name}", nameof(sim));
            }
        }

        /// <summary>The doubles <see cref="DoubleBytes"/> wrote: read in place on a little-endian
        /// host, where the explicit little-endian layout is the memory layout (span copies move
        /// bytes, so alignment never matters), and decoded into a new array elsewhere.</summary>
        private static ReadOnlySpan<double> Doubles(byte[] bytes)
        {
            if (!BitConverter.IsLittleEndian)
                return BytesToDoubles(bytes);
            if (bytes.Length % 8 != 0)
                throw new ArgumentException(
                    $"expected a multiple of 8 bytes, got {bytes.Length}", nameof(bytes));
            return MemoryMarshal.Cast<byte, double>(new ReadOnlySpan<byte>(bytes));
        }

        /// <summary>
        /// Elementary: the tape (Width bytes) followed by the space-time diagram
        /// (Height*Width bytes, row-major 0/1). The diagram is presentation by
        /// spec/elementary.md, but it is the record of the steps already taken and
        /// cannot be rebuilt from the tape — a world saved without it reopened as a
        /// blank canvas. The tape travels explicitly rather than being read back out
        /// of the diagram so that a world restored from a tape-only save (whose
        /// diagram is mostly blank) still saves its true tape.
        /// </summary>
        private static byte[] ElementaryBytes(Elementary sim)
        {
            var bytes = new byte[sim.Width + sim.Diagram.Length];
            sim.State.CopyTo(bytes);
            sim.Diagram.CopyTo(bytes.AsSpan(sim.Width));
            return bytes;
        }

        /// <summary>Accepts both layouts: tape only (what 1.0.0 writes) or tape + diagram (1.1.0 on).</summary>
        private static void LoadElementary(Elementary sim, byte[] bytes, int generation, bool keepStart)
        {
            int width = sim.Width;
            int full = width + sim.Diagram.Length;
            if (bytes.Length == width)
            {
                sim.SetState(bytes, generation, keepStart);
                return;
            }
            if (bytes.Length != full)
                throw new ArgumentException(
                    $"expected {width} (tape) or {full} (tape + diagram) bytes, got {bytes.Length}");
            sim.SetState(bytes.AsSpan(0, width), bytes.AsSpan(width), generation, keepStart);
        }

        /// <summary>IEEE-754 doubles as explicit little-endian bytes (8 per value).</summary>
        public static byte[] DoubleBytes(ReadOnlySpan<double> values)
        {
            var bytes = new byte[values.Length * 8];
            for (int i = 0; i < values.Length; i++)
            {
                long bits = BitConverter.DoubleToInt64Bits(values[i]);
                for (int b = 0; b < 8; b++)
                    bytes[i * 8 + b] = (byte)(bits >> (8 * b));
            }
            return bytes;
        }

        /// <summary>The inverse of <see cref="DoubleBytes"/>.</summary>
        public static double[] BytesToDoubles(byte[] bytes)
        {
            if (bytes == null)
                throw new ArgumentNullException(nameof(bytes));
            if (bytes.Length % 8 != 0)
                throw new ArgumentException(
                    $"expected a multiple of 8 bytes, got {bytes.Length}", nameof(bytes));
            var values = new double[bytes.Length / 8];
            for (int i = 0; i < values.Length; i++)
            {
                long bits = 0;
                for (int b = 0; b < 8; b++)
                    bits |= (long)bytes[i * 8 + b] << (8 * b);
                values[i] = BitConverter.Int64BitsToDouble(bits);
            }
            return values;
        }
    }
}
