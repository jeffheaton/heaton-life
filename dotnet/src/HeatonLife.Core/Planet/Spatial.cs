using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    internal static class Spatial
    {
        // Rectangle in normalized sin(latitude) and longitude, with cell edges expressed
        // as integers. Slide inside the poles, wrap the longitude seam, and count partial cells.
        internal static IEnumerable<(int cell, double weight)> Footprint(PlanetConfig config, int center)
        {
            int bands = config.bands, sectors = config.sectors;
            if (center < 0 || center >= bands * sectors) throw new ArgumentOutOfRangeException(nameof(center));
            int south = Math.Max(0, Math.Min(6 * bands, 8 * (center / sectors) + 4 - bands));
            int circumference = 16 * sectors;
            int west = (16 * (center % sectors) + 8 - sectors + circumference) % circumference;
            int east = west + 2 * sectors;
            for (int row = 0; row < bands; row++)
            {
                int height = Math.Min(8 * (row + 1), south + 2 * bands) - Math.Max(8 * row, south);
                if (height <= 0) continue;
                for (int col = 0; col < sectors; col++)
                {
                    int left = 16 * col, right = left + 16;
                    int width = Math.Max(0, Math.Min(right, east) - Math.Max(left, west));
                    width += Math.Max(0, Math.Min(right, east - circumference) - left);
                    if (width > 0) yield return (row * sectors + col, height * width / 128.0);
                }
            }
        }

        // One PCG32 word locates a fixed point in sin(latitude) and longitude.
        // The top five bits preserve the original 4 × 8 catalog geography.
        internal static int ProposalCell(uint word, int bands, int sectors)
        {
            int latitudeRank = (int)(((word >> 30) << 14) | ((word >> 13) & 0x3FFF));
            int longitudeRank = (int)((((word >> 27) & 7) << 13) | (word & 0x1FFF));
            int row = ((2 * latitudeRank + 1) * bands) >> 17;
            int column = ((2 * longitudeRank + 1) * sectors) >> 17;
            return row * sectors + column;
        }
    }
}
