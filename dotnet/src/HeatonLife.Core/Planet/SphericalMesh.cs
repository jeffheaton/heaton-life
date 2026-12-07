using System;
using System.Collections.Concurrent;

namespace HeatonLife.Planet
{
    // Equal-area cells in longitude and sin(latitude). Rates use a unit planetary radius.
    internal sealed class SphericalMesh
    {
        private static readonly ConcurrentDictionary<(int, int), SphericalMesh> Meshes =
            new ConcurrentDictionary<(int, int), SphericalMesh>();
        private readonly int sectors, bands;
        private readonly double[] east, north;
        private readonly double maximum;

        public static SphericalMesh Get(int bands, int sectors) =>
            Meshes.GetOrAdd((bands, sectors), dims => new SphericalMesh(dims.Item1, dims.Item2));

        private SphericalMesh(int bands, int sectors)
        {
            this.bands = bands;
            this.sectors = sectors;
            east = new double[bands];
            north = new double[bands];
            double du = 2.0 / bands, dl = 2 * Math.PI / sectors, previous = 0;
            for (int row = 0; row < bands; row++)
            {
                double center = -1 + (row + 0.5) * du, face = -1 + (row + 1) * du;
                east[row] = 1 / ((1 - center * center) * dl * dl);
                north[row] = row + 1 < bands ? (1 - face * face) / (du * du) : 0;
                maximum = Math.Max(maximum, 2 * east[row] + previous + north[row]);
                previous = north[row];
            }
        }

        // Most migrants settle in suitable habitat. A small residual flux lets
        // populations reach neighboring shores and recolonize after a thaw.
        private static double Gradient(double[] before, int i, int j, double[]? habitat)
        {
            if (habitat == null) return before[i] - before[j];
            return before[i] * (.06 + .94 * habitat[j]) - before[j] * (.06 + .94 * habitat[i]);
        }

        public void Disperse(double[] density, double h, double mobility, double[]? habitat = null)
        {
            double diffusivity = (4 * Math.PI * 0.012 / 24) * mobility;
            int passes = Math.Max(1, (int)Math.Ceiling(2 * maximum * diffusivity * h));
            double scale = diffusivity * h / passes;
            var before = new double[density.Length];
            for (int pass = 0; pass < passes; pass++)
            {
                Array.Copy(density, before, density.Length);
                for (int row = 0; row < bands; row++)
                {
                    int offset = row * sectors;
                    double ew = scale * east[row], ns = scale * north[row];
                    for (int col = 0; col < sectors; col++)
                    {
                        int i = offset + col, j = col + 1 < sectors ? i + 1 : offset;
                        double moved = ew * Gradient(before, i, j, habitat);
                        density[i] -= moved;
                        density[j] += moved;
                        if (row + 1 == bands) continue;
                        j = i + sectors;
                        moved = ns * Gradient(before, i, j, habitat);
                        density[i] -= moved;
                        density[j] += moved;
                    }
                }
            }
        }
    }
}
