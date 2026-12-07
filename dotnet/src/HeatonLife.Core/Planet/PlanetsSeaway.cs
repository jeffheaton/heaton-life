using System;

namespace HeatonLife.Planet
{
    /// <summary>A controlled, two-step divergent-plate experiment on the existing equal-area grid.</summary>
    public static class PlanetsSeaway
    {
        public const string TerrainProfile = "rift-seaway-v1";
        public const long FirstShiftYear = 3_020_000_000L;
        public const long LastShiftYear = 3_040_000_000L;
        public static int RiftSector(int sectors) => sectors / 4;

        // A strip of continental crust advances one longitude cell into its adjacent basin.
        // A deep ocean cell at the far end exchanges places with fresh oceanic floor at the
        // ridge. The paired cells have the same elevation and area: no change to ocean volume.
        internal static int[] Destinations(double[] height, int sectors, double waterline)
        {
            var destination = new int[height.Length];
            for (int i = 0; i < height.Length; i++) destination[i] = i;
            for (int row = 0; row < height.Length; row += sectors)
            {
                ShiftFlank(row, RiftSector(sectors) - 1, -1);
                ShiftFlank(row, RiftSector(sectors), 1);
            }
            return destination;

            void ShiftFlank(int row, int start, int direction)
            {
                int Cell(int offset) => row + (start + direction * offset + sectors) % sectors;
                int deepest = Math.Max(2, sectors / 8);
                for (int offset = deepest + 1; offset < sectors / 2; offset++)
                    if (height[Cell(offset)] < height[Cell(deepest)]) deepest = offset;
                if (height[Cell(deepest)] >= waterline - .2) return;
                for (int offset = 0; offset < deepest; offset++)
                    destination[Cell(offset)] = Cell(offset + 1);
                destination[Cell(deepest)] = Cell(0);
            }
        }

        internal static void Transport<T>(T[] values, int[] destination)
        {
            var before = (T[])values.Clone();
            for (int i = 0; i < values.Length; i++) values[destination[i]] = before[i];
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private readonly bool openingSeaway, transportLocalRoutes;
        private int[]? crustOrigin;
        /// <summary>Number of completed one-sector plate displacements in the seaway experiment.</summary>
        public int SeawaySteps { get; private set; }
        /// <summary>One accepted terrestrial movement, with age, species, source, destination, and arriving biomass.</summary>
        public event Action<long, int, int, int, double>? LandDispersed;

        /// <summary>Current grid cell of a parcel of opening terrain. Recycled ocean floor shares its donor's index.</summary>
        public int RegionOfCrust(int originalRegion)
        {
            if ((uint)originalRegion >= (uint)RegionCount) throw new ArgumentOutOfRangeException(nameof(originalRegion));
            return crustOrigin == null ? originalRegion : Array.IndexOf(crustOrigin, originalRegion);
        }

        internal void CopyCurrentTerrain(Environment environment)
        {
            Array.Copy(elevation, environment.elevation_km, elevation.Length);
            Array.Copy(light, environment.light, light.Length);
        }

        private void AdvanceSeaway(int ageMyr)
        {
            int steps = ageMyr * 1_000_000L >= PlanetsSeaway.LastShiftYear ? 2 :
                ageMyr * 1_000_000L >= PlanetsSeaway.FirstShiftYear ? 1 : 0;
            while (SeawaySteps < steps)
            {
                if (earthworks != null) RestoreNaturalHeights();
                RemoveCraterMeans();
                var dest = PlanetsSeaway.Destinations(elevation, Sectors, waterline);
                PlanetsSeaway.Transport(elevation, dest);
                RestoreCratersAfterDrift(dest);
                if (earthworks != null) OverlayEarthworks();
                TransportCrust(dest);
                stoneTrial?.RefreshRelief(elevation, neighbors);
                SeawaySteps++;
            }
        }

        private void TransportCrust(int[] dest)
        {
            RefreshCrossings(dest);
            if (crustOrigin == null)
            {
                crustOrigin = new int[RegionCount];
                for (int i = 0; i < RegionCount; i++) crustOrigin[i] = i;
            }
            PlanetsSeaway.Transport(crustOrigin, dest);
            if (nativeMetalRemaining != null) PlanetsSeaway.Transport(nativeMetalRemaining, dest);

            // Terrestrial communities stay on their ground while open-water populations
            // stay in the water column. The usual habitat/food rules run on the new coast.
            foreach (var body in ImpactPopulations())
            {
                if (body.Aquatic) continue;
                var p = body.Population;
                TransportPopulationCounts(p, dest);
                PlanetsSeaway.Transport(p.Stock, dest);
                PlanetsSeaway.Transport(p.LocalGrowth, dest);
                PlanetsSeaway.Transport(p.Present, dest);
                PlanetsSeaway.Transport(p.Established, dest);
                PlanetsSeaway.Transport(p.Ever, dest);
                if (body.Animal != null) PlanetsSeaway.Transport(body.Animal.Reproduction, dest);
            }
            if (SeasonalFront != null)
            {
                PlanetsSeaway.Transport(SeasonalFront.Available[0], dest);
                PlanetsSeaway.Transport(SeasonalFront.Next[0], dest);
            }
            societies?.MoveWithCrust(dest, transportLocalRoutes ? neighbors : null);
        }
    }
}
