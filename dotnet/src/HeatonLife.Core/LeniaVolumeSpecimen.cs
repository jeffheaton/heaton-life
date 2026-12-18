using System;

namespace HeatonLife
{
    /// <summary>One single-channel Chan volume, with '%' between XY slices (spec/lenia-research.md).</summary>
    public sealed class LeniaVolumeSpecimen
    {
        private readonly Lazy<byte[]> _cells;
        public LeniaRule Rule { get; }
        public string Code { get; }
        public string Name { get; }
        public string CName { get; }
        public string Id { get; }
        public int SourceIndex { get; }
        public int Width { get; }
        public int Height { get; }
        public int Depth { get; }
        public ReadOnlySpan<byte> Cells => _cells.Value;

        public LeniaVolumeSpecimen(LeniaRule rule, string body, string code = "", string name = "", string cname = "",
            string id = "", int sourceIndex = -1)
        {
            Rule = rule ?? throw new ArgumentNullException(nameof(rule));
            if (rule.IsExpanded) throw new ArgumentException("A volume requires single-channel Classic Lenia.");
            if (body == null) throw new ArgumentNullException(nameof(body));
            Code = code;
            Name = name;
            CName = cname;
            Id = id;
            SourceIndex = sourceIndex;
            (Width, Height, Depth) = LeniaSpecimen.ScanCells(body, 0, null, volume: true);
            if (Depth < 2 || (long)Width * Height * Depth > LeniaSpecimen.MaxCells)
                throw new FormatException("Expected a volume of at least two layers within the voxel limit.");
            _cells = new Lazy<byte[]>(() =>
            {
                var cells = new byte[Width * Height * Depth];
                LeniaSpecimen.ScanCells(body, Width, cells, volume: true, layerHeight: Height);
                return cells;
            });
        }

        public string EncodeCells() => LeniaSpecimen.EncodeCells(_cells.Value, Width, Height, depth: Depth);

        public static string EncodeSelection(LeniaVolume world, int x, int y, int z, int width, int height, int depth)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            if (depth < 2) throw new ArgumentException("Select at least two layers for a Chan volume.");
            double[] crop = world.Select(x, y, z, width, height, depth);
            var bytes = new byte[crop.Length];
            for (int i = 0; i < bytes.Length; ++i)
                bytes[i] = (byte)Math.Round(crop[i] * 255, MidpointRounding.ToEven);
            return LeniaSpecimen.EncodeCells(bytes, width, height, depth: depth);
        }

        public double[] DecodedCells()
        {
            var data = Cells;
            var values = new double[data.Length];
            for (int i = 0; i < values.Length; ++i) values[i] = data[i] / 255.0;
            return values;
        }

        public double[] Slice(VolumePlane plane, int index, bool projection = false) =>
            LeniaVolume.Render(DecodedCells(), Width, Height, Depth, plane, index, projection, null);

        /// <summary>Center at the original scale using floor offsets on each axis.</summary>
        public double[] InitialState(int width = 64, int height = 64, int depth = 64,
            long maxWorkspaceBytes = long.MaxValue)
        {
            LeniaVolume.CheckGrid(width, height, depth, Rule, maxWorkspaceBytes);
            if (width < Width || height < Height || depth < Depth)
                throw new ArgumentException("The selected volume cannot contain the complete specimen.");
            int left = (width - Width) / 2, top = (height - Height) / 2, front = (depth - Depth) / 2;
            var cells = Cells;
            var initial = new double[width * height * depth];
            int source = 0;
            for (int z = 0; z < Depth; ++z)
                for (int y = 0; y < Height; ++y)
                {
                    int dst = ((z + front) * height + y + top) * width + left;
                    for (int x = 0; x < Width; ++x) initial[dst + x] = cells[source++] / 255.0;
                }
            return initial;
        }

        public LeniaVolume CreateWorld(int width = 64, int height = 64, int depth = 64,
            long maxWorkspaceBytes = long.MaxValue) => new LeniaVolume(width, height, depth, Rule,
                InitialState(width, height, depth, maxWorkspaceBytes), sourceId: Id, maxWorkspaceBytes: maxWorkspaceBytes);
    }
}
