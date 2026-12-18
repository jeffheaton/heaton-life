using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;

namespace HeatonLife.Planet
{
    /// <summary>Loss of green cover on surviving vegetation and loss of water level from an inland basin.</summary>
    public readonly partial struct PlanetsDroughtResponse
    {
        public double VegetationStress { get; }
        public double LakeDrawdownKm { get; }
        private const double MaximumDrawdownKm = .0125;

        internal PlanetsDroughtResponse(double vegetationStress, double lakeDrawdownKm)
        {
            VegetationStress = vegetationStress;
            LakeDrawdownKm = lakeDrawdownKm;
        }

        /// <summary>Overlapping rain shortfalls act on the portion of cover or lake level still unaffected.</summary>
        public PlanetsDroughtResponse Combine(PlanetsDroughtResponse other) => new PlanetsDroughtResponse(
            VegetationStress + other.VegetationStress * (1 - VegetationStress),
            LakeDrawdownKm + other.LakeDrawdownKm * (1 - LakeDrawdownKm / MaximumDrawdownKm));
    }

    /// <summary>Recoverable landscape responses to the same precipitation loss that affects local food and water.
    /// The regional annual forcing, reserves and population remain on their existing ledgers (spec/planets.md).</summary>
    public sealed partial class PlanetsMegadrought
    {
        private const double LeafRetention = .75;
        private const double BasinRetention = .92;
        private readonly PlanetsDroughtResponse[] response;
        public long Year { get; }
        public long EndYear { get; }
        public IReadOnlyDictionary<int, double> Exposure { get; }
        /// <summary>Living land-plant stock per affected region immediately before the drought.</summary>
        public IReadOnlyDictionary<int, double> OpeningPlantBiomass { get; }

        internal PlanetsMegadrought(long year, long endYear, Dictionary<int, double> footprint, FoodWebPopulation? plants)
        {
            Year = year;
            EndYear = endYear;
            Exposure = new ReadOnlyDictionary<int, double>(footprint);
            var opening = new Dictionary<int, double>(footprint.Count);
            foreach (int region in footprint.Keys) opening.Add(region, plants?.BiomassAt(region) ?? 0);
            OpeningPlantBiomass = new ReadOnlyDictionary<int, double>(opening);
            int duration = checked((int)(endYear - year));
            response = new PlanetsDroughtResponse[duration + 1];
            // Cache the unit-exposure curve once. Each active year represents the mean rain
            // shortfall during that year; descendants of the affected plants grow on the ordinary ecology clock.
            for (int i = 1; i <= duration; i++)
            {
                double rainShortfall = .8 * (1 - (i - .5) / duration);
                response[i] = new PlanetsDroughtResponse(
                    LeafRetention * response[i - 1].VegetationStress + (1 - LeafRetention) * rainShortfall,
                    BasinRetention * response[i - 1].LakeDrawdownKm + .001 * rainShortfall);
            }
        }

        /// <summary>Observe the regional response at the requested planet age without advancing time.</summary>
        public PlanetsDroughtResponse ResponseAt(int region, long year)
        {
            if (year <= Year || !Exposure.TryGetValue(region, out double weight)) return default;
            var current = response[(int)(Math.Min(year, EndYear) - Year)];
            double stress = weight * current.VegetationStress;
            double drawdown = weight * current.LakeDrawdownKm;
            if (year > EndYear)
            {
                long recovered = year - EndYear;
                stress *= DetMath.Pow(LeafRetention, recovered);
                drawdown *= DetMath.Pow(BasinRetention, recovered);
            }
            return new PlanetsDroughtResponse(stress < .0001 ? 0 : stress, drawdown < .00001 ? 0 : drawdown);
        }

        public double VegetationStressAt(int region, long year) => ResponseAt(region, year).VegetationStress;
        public double LakeDrawdownKmAt(int region, long year) => ResponseAt(region, year).LakeDrawdownKm;

        /// <summary>Find separate bodies of standing water on a global equal-area map. Zero marks dry land and
        /// the largest connected water body if it covers at least 1% of the planet (the main ocean). Smaller isolated
        /// ponds remain lakes even on arid worlds. An inland body's label is its first index plus one.
        /// Longitude wraps across the seam. Only shared sides join two wet samples.</summary>
        public static int[] LakeComponents(int width, int height, bool[] surfaceWater)
        {
            if (width <= 0 || height <= 0 || surfaceWater == null || surfaceWater.LongLength != (long)width * height)
                throw new ArgumentException("A positive grid and one wet/dry value per sample are required.");

            var labels = new int[surfaceWater.Length];
            var frontier = new Queue<int>();
            int ocean = 0, oceanSize = 0;
            for (int start = 0; start < labels.Length; start++)
            {
                if (!surfaceWater[start] || labels[start] != 0) continue;
                int label = start + 1, size = 0;
                void Visit(int index)
                {
                    if (surfaceWater[index] && labels[index] == 0)
                    {
                        labels[index] = label;
                        frontier.Enqueue(index);
                    }
                }

                Visit(start);
                while (frontier.Count != 0)
                {
                    int index = frontier.Dequeue();
                    int column = index % width;
                    size++;
                    Visit(column > 0 ? index - 1 : index + width - 1);
                    Visit(column < width - 1 ? index + 1 : index - width + 1);
                    if (index >= width) Visit(index - width);
                    if (index < labels.Length - width) Visit(index + width);
                }
                if (size > oceanSize)
                {
                    oceanSize = size;
                    ocean = label;
                }
            }
            if (100L * oceanSize >= labels.Length)
                for (int i = 0; i < labels.Length; i++)
                    if (labels[i] == ocean) labels[i] = 0;
            return labels;
        }
    }
}
