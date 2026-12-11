using System;
using System.Collections.Concurrent;

namespace HeatonLife.Planet
{
    internal static class KnowledgeFront
    {
        private sealed class Geometry
        {
            internal readonly int[] Neighbor;
            internal readonly double[] InverseDistance;

            internal Geometry(int bands, int sectors)
            {
                int n = bands * sectors;
                Neighbor = new int[4 * n];
                InverseDistance = new double[4 * n];
                var latitude = new double[bands];
                for (int row = 0; row < bands; row++)
                    latitude[row] = DetMath.Asin(-1 + (2.0 * row + 1) / bands);

                for (int row = 0; row < bands; row++)
                {
                    int start = row * sectors;
                    double east = 1 / (2 * DetMath.Asin(DetMath.Cos(latitude[row]) * DetMath.Sin(Math.PI / sectors)));
                    for (int col = 0; col < sectors; col++)
                    {
                        int i = start + col, slot = 4 * i;
                        Neighbor[slot] = start + (col + sectors - 1) % sectors;
                        Neighbor[slot + 1] = start + (col + 1) % sectors;
                        InverseDistance[slot] = InverseDistance[slot + 1] = east;
                        if (row > 0)
                        {
                            Neighbor[slot + 2] = i - sectors;
                            InverseDistance[slot + 2] = 1 / (latitude[row] - latitude[row - 1]);
                        }
                        if (row + 1 < bands)
                        {
                            Neighbor[slot + 3] = i + sectors;
                            InverseDistance[slot + 3] = 1 / (latitude[row + 1] - latitude[row]);
                        }
                    }
                }
            }
        }

        private static readonly ConcurrentDictionary<(int, int), Geometry> Maps =
            new ConcurrentDictionary<(int, int), Geometry>();

        private static readonly double Speed = 0.02 * Math.Sqrt(4 * Math.PI / 24);

        internal static void ValidateReceipts(PlanetConfig config, double[] ledger, double elapsed)
        {
            var geometry = Maps.GetOrAdd((config.bands, config.sectors), dims => new Geometry(dims.Item1, dims.Item2));
            for (int slot = 0; slot < ledger.Length; slot++)
            {
                double limit = Speed * geometry.InverseDistance[slot] * elapsed;
                double maximum = elapsed == 0 ? 0 : limit + 1e-9 * Math.Max(1.0, limit);
                if (ledger[slot] > maximum)
                    throw new ArgumentException("Checkpoint directional knowledge exceeds physical contact rate");
            }
        }

        internal static void Copy(PlanetConfig config, Biosphere bio, double[] contact, double h, double[]? communication)
        {
            int n = contact.Length;
            var geometry = Maps.GetOrAdd((config.bands, config.sectors), dims => new Geometry(dims.Item1, dims.Item2));
            var rates = new double[4 * n];
            double maximum = 0;
            for (int i = 0; i < n; i++)
            {
                double total = 0;
                for (int d = 0; d < 4; d++)
                {
                    int slot = 4 * i + d, j = geometry.Neighbor[slot];
                    double rate = Speed * geometry.InverseDistance[slot] * Math.Min(contact[i], contact[j]);
                    if (communication != null)
                    {
                        double a = communication[i], b = communication[j];
                        rate *= 1 + Math.Min(a / (0.08 + a), b / (0.08 + b));
                    }
                    rates[slot] = rate;
                    total += rate;
                }
                maximum = Math.Max(maximum, total);
            }
            int passes = Math.Max(1, (int)Math.Ceiling(2 * maximum * h));
            double dt = h / passes;
            var before = new double[n];
            for (int pass = 0; pass < passes; pass++)
            {
                Array.Copy(bio.knowledge, before, n);
                for (int i = 0; i < n; i++)
                    for (int slot = 4 * i; slot < 4 * i + 4; slot++)
                    {
                        double copied = dt * rates[slot] * Math.Max(0, before[geometry.Neighbor[slot]] - before[i]);
                        bio.knowledge[i] += copied;
                        bio.knowledge_received![slot] += copied;
                    }
            }
        }
    }
}
