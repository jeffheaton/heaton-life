using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace HeatonLife
{
    /// <summary>
    /// A Chan specimen with its decoded, right-padded crop (spec/lenia-catalog.md).
    /// The original samples are bytes. Conversion to the simulation field happens only on placement.
    /// </summary>
    public sealed class LeniaSpecimen
    {
        public const int MaxSide = 4096;
        public const int MaxCells = 4 * 1024 * 1024;
        // Validate every encoded body immediately. Expand it once, on first use, even if
        // a preview worker and a world opener request the same catalog entry together.
        private readonly Lazy<byte[]> cells;

        public string Id { get; }
        public string Code { get; }
        public string Name { get; }
        public string CName { get; }
        public string? Revision { get; }
        public int SourceIndex { get; }
        public IReadOnlyList<string> Taxonomy { get; }
        /// <summary>Original Unicode heading names in the same order as Taxonomy.</summary>
        public IReadOnlyList<string> TaxonomyCNames { get; }
        public LeniaRule Rule { get; }
        public bool IsSupported => Rule.IsSupported;
        public int Channels => Rule.Channels;
        public int Width { get; }
        public int Height { get; }
        public ReadOnlySpan<byte> Cells => cells.Value;

        /// <summary>Decode a bounded 2D Chan RLE body. The optional budget limits cumulative catalog expansion.</summary>
        public LeniaSpecimen(LeniaRule rule, string body, string code = "", string name = "", string cname = "",
            string id = "", int sourceIndex = -1, string[]? taxonomy = null, int maxCells = MaxCells)
            : this(rule, new[] { body }, code, name, cname, id, sourceIndex, taxonomy, maxCells) { }

        /// <summary>Decode equally sized Chan crops into a single planar specimen.</summary>
        public LeniaSpecimen(LeniaRule rule, IReadOnlyList<string> bodies, string code = "", string name = "", string cname = "",
            string id = "", int sourceIndex = -1, string[]? taxonomy = null, int maxCells = MaxCells)
        {
            Rule = rule ?? throw new ArgumentNullException(nameof(rule));
            if (bodies == null || bodies.Count != Channels)
                throw new ArgumentException("Expected one RLE body per channel.", nameof(bodies));
            Code = code;
            Name = name;
            CName = cname;
            Id = id;
            SourceIndex = sourceIndex;
            Taxonomy = Array.AsReadOnly(taxonomy == null ? Array.Empty<string>() : (string[])taxonomy.Clone());
            TaxonomyCNames = Array.AsReadOnly(Array.ConvertAll(taxonomy ?? Array.Empty<string>(), _ => ""));
            // The same scanner measures and fills. No expansion or per-token storage until all sizes fit.
            var planes = new string[Channels];
            for (int c = 0; c < Channels; c++)
            {
                planes[c] = bodies[c] ?? throw new ArgumentNullException(nameof(bodies));
                var dimensions = Scan(planes[c], 0, null);
                if (c == 0) (Width, Height) = dimensions;
                else if (dimensions != (Width, Height)) throw new FormatException("Channel crops differ in shape.");
            }
            if (Width * Height * Channels > Math.Min(MaxCells, maxCells))
                throw new FormatException("Lenia cells exceed the decoded cell limit.");
            int width = Width, area = Width * Height;
            cells = new Lazy<byte[]>(() =>
            {
                var decoded = new byte[area * planes.Length];
                for (int c = 0; c < planes.Length; c++) Scan(planes[c], width, decoded, c * area);
                return decoded;
            });
        }

        /// <summary>Attach catalog identity after decoding, sharing the immutable crop.</summary>
        public LeniaSpecimen(LeniaSpecimen source, string id, int sourceIndex, string[] taxonomy, string[] taxonomyCNames)
            : this(source, id, sourceIndex, taxonomy, taxonomyCNames, source?.Revision) { }

        public LeniaSpecimen(LeniaSpecimen source, string id, int sourceIndex, string[] taxonomy,
            string[] taxonomyCNames, string? revision)
        {
            if (source == null) throw new ArgumentNullException(nameof(source));
            Revision = revision;
            if (id == null) throw new ArgumentNullException(nameof(id));
            if (taxonomy == null) throw new ArgumentNullException(nameof(taxonomy));
            if (taxonomyCNames == null) throw new ArgumentNullException(nameof(taxonomyCNames));
            if (taxonomy.Length != taxonomyCNames.Length)
                throw new ArgumentException("Expected one cname per taxonomy heading.");
            Id = id;
            SourceIndex = sourceIndex;
            Taxonomy = Array.AsReadOnly((string[])taxonomy.Clone());
            TaxonomyCNames = Array.AsReadOnly((string[])taxonomyCNames.Clone());
            Code = source.Code;
            Name = source.Name;
            CName = source.CName;
            Rule = source.Rule;
            Width = source.Width;
            Height = source.Height;
            cells = source.cells;
        }

        private static (int Width, int Height) Scan(string body, int stride, byte[]? output, int offset = 0)
        {
            var shape = ScanCells(body, stride, output, offset);
            return (shape.Width, shape.Height);
        }

        // The 2D reader never enables '%'. The 3D reader measures the maximum row
        // width and layer height first, so short rows and layers are padded with zeros.
        internal static (int Width, int Height, int Depth) ScanCells(string body, int stride,
            byte[]? output, int offset = 0, bool volume = false, int layerHeight = 0)
        {
            if (body.Length < 2 || body[body.Length - 1] != '!')
                throw new FormatException("Lenia cells must end in '!'.");
            int width = 0, height = 0, x = 0, y = 0, z = 0;
            for (int i = 0; i < body.Length - 1; ++i)
            {
                char token = body[i];
                int run = 0;
                if (token == '0') throw new FormatException("A Lenia run cannot start with zero.");
                while (token >= '0' && token <= '9')
                {
                    run = 10 * run + (token - '0');
                    if (run > MaxSide) throw new FormatException("Lenia run exceeds the dimension limit.");
                    token = body[++i];
                }
                if (volume && token == '%')
                {
                    if (run != 0) throw new FormatException("A layer delimiter cannot have a count.");
                    if (++z >= MaxSide) throw new FormatException("Lenia crop too deep.");
                    height = Math.Max(height, y + 1);
                    x = y = 0;
                    continue;
                }
                if (run == 0) run = 1;
                if (token == '$')
                {
                    y += run;
                    if (y >= MaxSide) throw new FormatException("Lenia crop too tall.");
                    x = 0;
                    continue;
                }
                // Chan's dialect never uses the Life binary B/O heuristic, and 'o' means 255.
                int value;
                if (token == '.' || token == 'b') value = 0;
                else if (token == 'o') value = 255;
                else if (token >= 'A' && token <= 'X') value = token - 'A' + 1;
                else if (token < 'p' || token > 'y' || !Patterns.TryTwoLetterState(token, body[++i], out value))
                    throw new FormatException($"Invalid Lenia cell tag at character {i}.");
                if (x + run > MaxSide) throw new FormatException("Lenia crop too wide.");
                if (output != null) output.AsSpan(offset + (z * layerHeight + y) * stride + x, run).Fill((byte)value);
                x += run;
                width = Math.Max(width, x);
            }
            if (width == 0) throw new FormatException("Empty Lenia crop.");
            return (width, Math.Max(height, y + 1), z + 1);
        }

        /// <summary>Encode the full rectangular crop, including blank leading and trailing rows and columns.</summary>
        public string EncodeCells() => Channels == 1 ? EncodePlane(0) :
            throw new InvalidOperationException("Encode each channel separately.");

        public string EncodePlane(int channel)
        {
            if ((uint)channel >= Channels) throw new ArgumentOutOfRangeException(nameof(channel));
            return EncodeCells(cells.Value, Width, Height, channel * Width * Height);
        }

        /// <summary>Encode a Classic field or a top-left based rectangle at Chan's eight-bit precision.</summary>
        public static string EncodeWorld(ClassicLenia world, (int X, int Y, int Width, int Height)? crop = null)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            if (world.Channels != 1) throw new InvalidOperationException("Encode each channel separately.");
            return EncodePlane(world, 0, crop);
        }

        public static string EncodePlane(ClassicLenia world, int channel, (int X, int Y, int Width, int Height)? crop = null)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            var (left, top, width, height) = crop ?? (0, 0, world.Width, world.Height);
            if (width <= 0 || height <= 0 || width > MaxSide || height > MaxSide || width * height > MaxCells ||
                left < 0 || top < 0 || left > world.Width - width || top > world.Height - height)
                throw new ArgumentOutOfRangeException(nameof(crop), "Invalid or oversized Lenia crop.");
            return EncodeRegion(world.Plane(channel), world.Width, left, top, width, height);
        }

        /// <summary>Quantize an exact native capture using the same encoding as a live world.</summary>
        public static string EncodeCells(ReadOnlySpan<double> cells, int width, int height)
        {
            CheckCrop(cells, width, height);
            return EncodeRegion(cells, width, 0, 0, width, height);
        }

        private static void CheckCrop(ReadOnlySpan<double> cells, int width, int height, int channels = 1)
        {
            if (width <= 0 || height <= 0 || width > MaxSide || height > MaxSide ||
                width * height * channels > MaxCells || cells.Length != width * height * channels)
                throw new ArgumentException("Invalid Lenia capture dimensions or cell count.");
        }

        private static string EncodeRegion(ReadOnlySpan<double> state, int stride, int left, int top, int width, int height)
        {
            var bytes = new byte[width * height];
            for (int y = 0; y < height; ++y)
            {
                for (int x = 0; x < width; ++x)
                {
                    double value = state[(top + y) * stride + left + x];
                    if (!double.IsFinite(value) || value < 0 || value > 1)
                        throw new FormatException($"Lenia cell ({left + x}, {top + y}) must be finite and in [0, 1].");
                    bytes[y * width + x] = (byte)Math.Round(255 * value, MidpointRounding.ToEven);
                }
            }
            return EncodeCells(bytes, width, height);
        }

        private static readonly string[] Tags = CreateTags();

        private static string[] CreateTags()
        {
            var tags = new string[256];
            for (int value = 0; value < tags.Length; ++value)
                tags[value] = Patterns.StateTag(value);
            return tags;
        }

        internal static string EncodeCells(byte[] bytes, int width, int height, int offset = 0, int depth = 1)
        {
            var body = new StringBuilder();
            for (int row = 0; row < height * depth; ++row)
            {
                int start = offset + row * width, end = start + width;
                while (start < end)
                {
                    byte value = bytes[start];
                    int next = start + 1;
                    while (next < end && bytes[next] == value) ++next;
                    if (next - start > 1) body.Append((next - start).ToString(CultureInfo.InvariantCulture));
                    body.Append(Tags[value]);
                    start = next;
                }
                body.Append(row + 1 == height * depth ? '!' : (row + 1) % height == 0 ? '%' : '$');
            }
            return body.ToString();
        }

        /// <summary>Independent normalized samples, in native crop order, for clipboard and paste tools.</summary>
        public double[] DecodedCells()
        {
            var cells = Cells;
            var values = new double[cells.Length];
            for (int i = 0; i < values.Length; ++i) values[i] = cells[i] / 255.0;
            return values;
        }

        /// <summary>Place a full-precision native capture without going through Chan's 8-bit format.</summary>
        public static double[] Place(LeniaRule rule, ReadOnlySpan<double> cells, int cropWidth, int cropHeight,
            int width = 256, int height = 256)
        {
            if (rule == null) throw new ArgumentNullException(nameof(rule));
            CheckCrop(cells, cropWidth, cropHeight, rule.Channels);
            rule.CheckGrid(width, height);
            if (width < cropWidth || height < cropHeight || width > MaxSide || height > MaxSide ||
                (long)width * height * rule.Channels > MaxCells)
                throw new ArgumentException($"Invalid world {width}×{height} for {cropWidth}×{cropHeight} crop, R={rule.Radius}.");
            foreach (double sample in cells)
                if (!(sample >= 0 && sample <= 1)) throw new ArgumentException("Lenia samples must be finite and in [0, 1].");
            int left = (width - cropWidth) / 2, top = (height - cropHeight) / 2;
            var state = new double[width * height * rule.Channels];
            Patterns.StampPlanes(state, width, height, rule.Channels, cells, cropWidth, cropHeight, left, top, false);
            return state;
        }

        /// <summary>Native-scale placement on a blank field with floor-centered offsets.</summary>
        public double[] InitialState(int width = 256, int height = 256) =>
            Place(Rule, DecodedCells(), Width, Height, width, height);

        /// <summary>Compatibility overload. A mismatched stamp never changes the rule by default.</summary>
        public void Stamp(ClassicLenia world, int x, int y, bool allowMismatch) =>
            Stamp(world, x, y, allowMismatch, adoptRule: false);

        /// <summary>Stamp on a torus. Keep the rule with allowMismatch, or change it with adoptRule.
        /// Either option preserves the reset point and clock (spec/lenia-experiments.md).</summary>
        public void Stamp(ClassicLenia world, int x, int y, bool allowMismatch = false, bool adoptRule = false)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            if (world.Channels != Channels) throw new ArgumentException("The channel layout must match.");
            if (allowMismatch && adoptRule) throw new ArgumentException("Choose one paste rule policy.");
            if (!allowMismatch && !adoptRule && !Rule.Matches(world.Rule))
                throw new ArgumentException("The specimen has a different rule. Set allowMismatch to keep the target rule.");
            var next = world.State.ToArray();
            Patterns.StampPlanes(next, world.Width, world.Height, Channels, DecodedCells(), Width, Height,
                x % world.Width, y % world.Height, torus: true);
            if (adoptRule) world.Reconfigure(Rule);
            world.SetState(next, world.Generation, keepStart: true);
        }

        /// <summary>Open with the record's own rule and a reset point at generation zero.</summary>
        public ClassicLenia CreateWorld(int width = 256, int height = 256) =>
            new ClassicLenia(width, height, Rule, InitialState(width, height), 0,
                source: new LeniaSource(Id, Code, Name, CName, Width, Height, Revision));
    }
}
