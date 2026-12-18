using System;

namespace HeatonLife
{
    /// <summary>Informational provenance of a Classic Lenia experiment (spec/lenia-experiments.md).</summary>
    public sealed class LeniaSource
    {
        public string Id { get; }
        public string Code { get; }
        public string Name { get; }
        public string CName { get; }
        public int Width { get; }
        public int Height { get; }
        public string? Revision { get; }

        public LeniaSource(string id, string code, string name, string cname, int width, int height, string? revision = null)
        {
            if (width <= 0 || height <= 0 || width > LeniaSpecimen.MaxSide || height > LeniaSpecimen.MaxSide ||
                width * height > LeniaSpecimen.MaxCells)
                throw new ArgumentException("Invalid Lenia source dimensions.");
            Id = id ?? throw new ArgumentNullException(nameof(id));
            Code = code ?? throw new ArgumentNullException(nameof(code));
            Name = name ?? throw new ArgumentNullException(nameof(name));
            CName = cname ?? throw new ArgumentNullException(nameof(cname));
            Width = width;
            Height = height;
            Revision = revision;
        }
    }
}
