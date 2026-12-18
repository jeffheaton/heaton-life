using System;
using System.Linq;

namespace HeatonLife.Planet
{
    // Immutable opening geometry shared by climate initialization and the regional food web.
    internal sealed partial class SurfaceTerrain
    {
        private readonly int seed, bands, sectors;
        private readonly string? profile;
        private readonly bool surveyed;
        private readonly double[] elevations, ordered, light;

        internal static SurfaceTerrain For(PlanetConfig cfg)
        {
            var cached = cfg.cachedTerrain;
            if (cached != null && cached.seed == cfg.terrain_seed && cached.bands == cfg.bands
                && cached.sectors == cfg.sectors && cached.profile == cfg.terrain_profile
                && cached.surveyed == (cfg.opening != null)
                && (!cached.surveyed || cached.elevations.SequenceEqual(cfg.opening!.elevation_km)))
                return cached;
            var terrain = new SurfaceTerrain(cfg);
            cfg.cachedTerrain = terrain;
            return terrain;
        }

        internal void CopyTo(Environment env)
        {
            Array.Copy(elevations, env.elevation_km, elevations.Length);
            Array.Copy(light, env.light, light.Length);
        }

        private SurfaceTerrain(PlanetConfig cfg)
        {
            seed = cfg.terrain_seed;
            bands = cfg.bands;
            sectors = cfg.sectors;
            profile = cfg.terrain_profile;
            surveyed = cfg.opening != null;
            if (profile != null && profile != Physics.ContinentalTerrain && profile != PlanetsSeaway.TerrainProfile && !PlanetsDrift.IsDrift(profile))
                throw new ArgumentException("Unknown terrain profile: " + profile);
            uint hash = unchecked((uint)seed * 2654435761u);
            double phase = 2 * Math.PI * (hash / 4294967296.0);
            double meanP2 = -0.5 / (bands * bands);
            elevations = new double[bands * sectors];
            light = new double[elevations.Length];

            // Sample the common continental field only at scales resolved in both directions.
            double resolution = Math.Min(bands, sectors / 2.0);
            double strength = profile != null ? Band(resolution, 8, 16) : 0;
            double middle = Band(resolution, 10, 20), fine = Band(resolution, 18, 32);
            double[]? continental = strength > 0 ? new double[elevations.Length] : null;
            for (int row = 0; row < bands; row++)
            {
                double y = (2.0 * row + 1) / bands - 1;
                double ring = Math.Sqrt(1 - y * y);
                for (int col = 0; col < sectors; col++)
                {
                    int i = row * sectors + col;
                    if (cfg.opening != null)
                    {
                        elevations[i] = cfg.opening.elevation_km[i];
                        light[i] = 1 - 0.42 * ((3 * y * y - 1) / 2 - meanP2);
                        continue;
                    }
                    double lon = 2 * Math.PI * (col + 0.5) / sectors;
                    double classic = 1.6 * ring * DetMath.Cos(lon + phase)
                        + 0.9 * ring * ring * DetMath.Sin(2 * lon - phase)
                        + 1.1 * y * ring * DetMath.Cos(lon - 2 * phase) + 0.8 * (3 * y * y - 1);
                    elevations[i] = classic;
                    light[i] = 1 - 0.42 * ((3 * y * y - 1) / 2 - meanP2);
                    if (continental != null)
                        continental[i] = ContinentalHeight(ring * DetMath.Cos(lon), y, ring * DetMath.Sin(lon), classic, middle, fine);
                }
            }
            if (continental != null) BlendContinents(continental, strength);
            ordered = (double[])elevations.Clone();
            Array.Sort(ordered);
        }

        private static double Smooth(double t) => t * t * (3 - 2 * t);
        private static double Band(double value, double low, double high)
            => Smooth(Math.Max(0, Math.Min(1, (value - low) / (high - low))));

        private double ContinentalHeight(double x, double y, double z, double classic, double middle, double fine)
        {
            // Rotate and warp a unit sphere in 3D to keep the same geography across longitude zero and the poles.
            double u = (2 * x + 2 * y - z) / 3;
            double v = (-2 * x + y - 2 * z) / 3;
            double w = (-x + 2 * y + 2 * z) / 3;
            double a = 1.75 * u + 0.40 * Noise(2.1 * u, 2.1 * v, 2.1 * w, 773);
            double b = 1.75 * v + 0.40 * Noise(2.1 * u, 2.1 * v, 2.1 * w, 113);
            double c = 1.75 * w + 0.40 * Noise(2.1 * u, 2.1 * v, 2.1 * w, 883);
            double height = 3.3 * Noise(a, b, c, 937) + 0.32 * classic;
            if (middle > 0)
            {
                height += 0.75 * middle * Noise(2.25 * a, 2.25 * b, 2.25 * c, 2039);
                height += 0.50 * middle * (0.45 - Math.Abs(Noise(3.3 * a, 3.3 * b, 3.3 * c, 2837)));
            }
            if (fine > 0) height += 0.4 * fine * Noise(3.7 * a, 3.7 * b, 3.7 * c, 3467);
            return height;
        }

        private void BlendContinents(double[] continental, double strength)
        {
            // Equal-area cells give each seed comparable relief before the inventory fills its basins.
            double mean = 0, variance = 0;
            foreach (double h in continental) mean += h;
            mean /= continental.Length;
            foreach (double h in continental) variance += (h - mean) * (h - mean);
            double width = Math.Sqrt(variance / continental.Length);
            for (int i = 0; i < continental.Length; i++)
            {
                double relief = 3.95 * DetMath.Tanh((continental[i] - mean) / width * 1.8 / 3.95);
                elevations[i] += strength * (relief - elevations[i]);
            }
        }

        private double Lattice(int i, int j, int k, uint salt)
        {
            unchecked
            {
                uint h = (uint)seed ^ salt ^ (uint)i * 0x8da6b343u
                    ^ (uint)j * 0xd8163841u ^ (uint)k * 0xcb1ab31fu;
                h = (h ^ (h >> 16)) * 0x7feb352du;
                h = (h ^ (h >> 15)) * 0x846ca68bu;
                h ^= h >> 16;
                return h * (2.0 / uint.MaxValue) - 1;
            }
        }

        private static double Lerp(double a, double b, double t) => a + (b - a) * t;

        private double Noise(double x, double y, double z, uint salt)
        {
            int i = (int)Math.Floor(x), j = (int)Math.Floor(y), k = (int)Math.Floor(z);
            double u = Smooth(x - i), v = Smooth(y - j), w = Smooth(z - k);
            double Plane(int layer)
            {
                double low = Lerp(Lattice(i, j, layer, salt), Lattice(i + 1, j, layer, salt), u);
                double high = Lerp(Lattice(i, j + 1, layer, salt), Lattice(i + 1, j + 1, layer, salt), u);
                return Lerp(low, high, v);
            }
            return Lerp(Plane(k), Plane(k + 1), w);
        }

        // Exposed native-metal seams occupy mineralized belts. The terrain seed
        // fixes their geography independently of which species later occupies it.
        internal double NativeMetalExposure(int region)
        {
            double y = (2.0 * (region / sectors) + 1) / bands - 1;
            double ring = Math.Sqrt(1 - y * y);
            double lon = 2 * Math.PI * (region % sectors + .5) / sectors;
            double x = 3.2 * ring * DetMath.Cos(lon), z = 3.2 * ring * DetMath.Sin(lon);
            return Math.Max(0, Noise(x, 3.2 * y, z, 4493) - .30);
        }

        internal static double SurfaceFilmKm(double inventory) => Math.Min(0.005, 0.10 * inventory);

        internal double Waterline(double inventory) => Waterline(ordered, inventory);

        internal static double Waterline(double[] ordered, double inventory)
        {
            double film = SurfaceFilmKm(inventory);
            double remaining = (inventory - film) * ordered.Length;
            double level = ordered[0];
            for (int count = 1; count < ordered.Length; count++)
            {
                double needed = count * (ordered[count] - level);
                if (remaining <= needed)
                {
                    level += remaining / count;
                    remaining = 0;
                    break;
                }
                remaining -= needed;
                level = ordered[count];
            }
            return level + remaining / ordered.Length;
        }

    }
}
