using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Terrain-seeded kinematic plates, sampled on the fixed geographic grid. See spec/planets.md.</summary>
    public sealed partial class PlanetsDrift
    {
        public const string TerrainProfile = "plate-drift-v2";
        public const string LegacyTerrainProfile = "plate-drift-v1";
        public static bool IsDrift(string? profile) => profile == TerrainProfile || profile == LegacyTerrainProfile;

        // Local relationships follow their parcels while the destination remains reachable in one step.
        internal static int LocalDestination(int previous, int home, int[] destination, int[] neighbors)
        {
            if (previous < 0) return -1;
            int next = destination[previous];
            return next == home || Array.IndexOf(neighbors, next) >= 0 ? next : -1;
        }

        private readonly partial struct Strip
        {
            internal readonly int[] Cells;
            internal readonly int Plate, Excursion;
            internal Strip(int plate, int limit, int[] cells) => (Plate, Excursion, Cells) = (plate, limit, cells);
        }

        private readonly List<Strip> strips = new List<Strip>();
        private readonly int[] speeds, roundedOffsets, destination;
        private readonly double[] openingHeight, sorted;
        private readonly int sectors, activity;

        internal PlanetsDrift(PlanetConfig config, double[] height, double initialSea)
        {
            sectors = config.sectors;
            int bands = config.bands;
            activity = (int)Math.Floor(1024 * config.geological_activity + .5);
            openingHeight = (double[])height.Clone();
            sorted = (double[])height.Clone();
            Array.Sort(sorted);
            destination = new int[height.Length];
            int count = Math.Min(4, Math.Max(2, sectors / 6));
            int bend = sectors / count / 4;
            var random = new Pcg32(unchecked((ulong)config.terrain_seed), 781);
            int offset = (int)(random.Uniform() * sectors);
            int globalPhase = (int)(random.Uniform() * bands);
            var direction = new int[count];
            var phases = new int[count];
            speeds = new int[count];
            for (int p = 0; p < count; p++)
            {
                direction[p] = random.Uniform() < .5 ? -1 : 1;
                speeds[p] = 12 + (int)(21 * random.Uniform());
                phases[p] = (int)(bands * random.Uniform());
            }
            int Boundary(int row, int p)
            {
                int phase = (row + globalPhase + phases[p % count]) % bands;
                int bendCells = bend * (bands - Math.Abs(2 * phase - bands)) / bands;
                return offset + (p * sectors / count) + bendCells;
            }
            for (int row = 0; row < bands; row++)
            {
                for (int p = 0; p < count; p++)
                {
                    int start = Boundary(row, p), end = Boundary(row, p + 1);
                    int len = end - start;
                    if (len < 3) continue;
                    int Cell(int k) => row * sectors + (direction[p] > 0 ? start + k : end - 1 - k) % sectors;
                    int ocean = Math.Max(2, len / 2);
                    for (int j = ocean + 1; j < len; j++)
                        if (height[Cell(j)] < height[Cell(ocean)]) ocean = j;
                    int limit = 0, cap = Math.Min(ocean - 1, Math.Max(1, sectors / 8));
                    while (limit < cap && height[Cell(ocean - limit)] < initialSea - .2) limit++;
                    if (limit == 0) continue;
                    var cells = new int[ocean + 1];
                    for (int j = 0; j < cells.Length; j++) cells[j] = Cell(j);
                    strips.Add(new Strip(p, limit, cells));
                }
            }
            roundedOffsets = new int[strips.Count];
        }

        internal double Sea(double inventory) => SurfaceTerrain.Waterline(sorted, inventory);
        internal bool Mobile => activity > 0 && strips.Count != 0;

        // Interpolate original material heights each tick: repeated interpolation would wear the surface flat.
        internal int[]? Advance(int myr, double[] elevation)
        {
            bool moved = false;
            for (int i = 0; i < strips.Count; i++)
            {
                var strip = strips[i];
                double total = (long)myr * activity * speeds[strip.Plate] * sectors / (1024.0 * 48000);
                double phase = total % (2 * strip.Excursion);
                double offset = phase <= strip.Excursion ? phase : 2 * strip.Excursion - phase;
                int whole = (int)offset, nearest = (int)Math.Floor(offset + .5);
                double fraction = offset - whole;
                int n = strip.Cells.Length;
                int delta = nearest - roundedOffsets[i];
                if (delta != 0 && !moved)
                {
                    for (int r = 0; r < destination.Length; r++) destination[r] = r;
                    moved = true;
                }
                for (int j = 0; j < n; j++)
                {
                    int from = (j - whole + n) % n;
                    double a = openingHeight[strip.Cells[from]], b = openingHeight[strip.Cells[(from + n - 1) % n]];
                    elevation[strip.Cells[j]] = a + fraction * (b - a);
                    if (delta != 0) destination[strip.Cells[j]] = strip.Cells[(j + delta + n) % n];
                }
                roundedOffsets[i] = nearest;
            }
            Array.Copy(elevation, sorted, elevation.Length);
            Array.Sort(sorted);
            return moved ? destination : null;
        }
    }

    /// <summary>Two surviving populations separated by the loss of their last all-land route.</summary>
    public sealed partial class PlanetsIsolation
    {
        public long Year { get; }
        public int SpeciesId { get; }
        public string Group { get; }
        public int FirstRegion { get; }
        public int SecondRegion { get; }
        public int FirstCrust { get; }
        public int SecondCrust { get; }
        public int BridgeRegion { get; }
        internal PlanetsIsolation(long year, PlanetsAnimal animal, int a, int b, int ca, int cb, int bridge)
        {
            Year = year;
            SpeciesId = animal.SpeciesId;
            Group = animal.Group;
            FirstRegion = a;
            SecondRegion = b;
            FirstCrust = ca;
            SecondCrust = cb;
            BridgeRegion = bridge;
        }
    }
}
