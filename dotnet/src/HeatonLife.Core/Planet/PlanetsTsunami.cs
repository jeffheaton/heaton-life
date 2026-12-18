using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;

namespace HeatonLife.Planet
{
    /// <summary>Coastal run-up and the local terrain when a tsunami arrives. Distances and elevations are in kilometers.</summary>
    public sealed partial class PlanetsTsunami
    {
        internal const double PeakRunupKm = .012;
        internal const double HeadLossPerKm = .001;
        public double SeaLevelKm { get; }
        public IReadOnlyDictionary<int, double> RunupKm { get; }
        public IReadOnlyDictionary<int, double> ExposedLandFraction { get; }
        public IReadOnlyDictionary<int, double> GroundKm { get; }
        public IReadOnlyDictionary<int, double> NaturalGroundKm { get; }
        public IReadOnlyDictionary<int, double> CraterMeanKm { get; }
        public IReadOnlyCollection<int> LiquidSeaRegions { get; }
        public IReadOnlyList<PlanetsImpactCrater> Craters { get; }

        internal PlanetsTsunami(double sea, Dictionary<int, double> runup, Dictionary<int, double> fractions,
            Dictionary<int, double> ground, Dictionary<int, double> natural, Dictionary<int, double> craterMean,
            List<int> liquid, List<PlanetsImpactCrater> craters)
        {
            SeaLevelKm = sea;
            RunupKm = new ReadOnlyDictionary<int, double>(runup);
            ExposedLandFraction = new ReadOnlyDictionary<int, double>(fractions);
            GroundKm = new ReadOnlyDictionary<int, double>(ground);
            NaturalGroundKm = new ReadOnlyDictionary<int, double>(natural);
            CraterMeanKm = new ReadOnlyDictionary<int, double>(craterMean);
            LiquidSeaRegions = liquid.AsReadOnly();
            Craters = craters.AsReadOnly();
        }

        /// <summary>Visible sediment and disturbed cover on inundated land after the pulse has receded.</summary>
        public static double ResidueFraction(long elapsedYears) => elapsedYears == 1 ? 1 : elapsedYears == 2 ? .5 : 0;

        /// <summary>Peak inundation depth on previously dry terrain. Ocean samples seed shore-facing edges.
        /// Four-face paths lose one meter of head per kilometer inland and stop at barriers. Arrays are row-major.</summary>
        public static double[] FloodDepths(int width, int height, double seaLevelKm, double[] groundKm,
            bool[] ocean, double[] runupKm, double[] eastWestStepKm, double[] northSouthStepKm, bool wrapLongitude = false)
        {
            if (width <= 0 || height <= 0 || !double.IsFinite(seaLevelKm))
                throw new ArgumentException("A positive grid and a finite waterline are required.");
            int count = checked(width * height);
            if (groundKm == null || ocean == null || runupKm == null || eastWestStepKm == null || northSouthStepKm == null ||
                groundKm.Length != count || ocean.Length != count || runupKm.Length != count ||
                eastWestStepKm.Length != height || northSouthStepKm.Length != height - 1)
                throw new ArgumentException("The terrain, run-up and distance arrays must match the grid.");
            foreach (double step in eastWestStepKm)
                if (!double.IsFinite(step) || step <= 0) throw new ArgumentOutOfRangeException(nameof(eastWestStepKm));
            foreach (double step in northSouthStepKm)
                if (!double.IsFinite(step) || step <= 0) throw new ArgumentOutOfRangeException(nameof(northSouthStepKm));

            var heads = new double[count];
            Array.Fill(heads, double.NegativeInfinity);
            var frontier = new SortedSet<(double negativeHead, int site)>();
            void Reach(int site, double head)
            {
                if (head <= groundKm[site] || head <= heads[site]) return;
                if (!double.IsNegativeInfinity(heads[site])) frontier.Remove((-heads[site], site));
                heads[site] = head;
                frontier.Add((-head, site));
            }

            void VisitEdges(int site, bool seeding)
            {
                int row = site / width, col = site % width;
                void Visit(int neighbor, double distance)
                {
                    if (seeding)
                    {
                        if (ocean[neighbor]) Reach(site, seaLevelKm + runupKm[site] - .5 * HeadLossPerKm * distance);
                    }
                    else if (!ocean[neighbor] && runupKm[neighbor] > 0)
                        Reach(neighbor, Math.Min(seaLevelKm + runupKm[neighbor], heads[site] - HeadLossPerKm * distance));
                }
                if (col > 0) Visit(site - 1, eastWestStepKm[row]);
                else if (wrapLongitude && width > 1) Visit(site + width - 1, eastWestStepKm[row]);
                if (col + 1 < width) Visit(site + 1, eastWestStepKm[row]);
                else if (wrapLongitude && width > 1) Visit(site - width + 1, eastWestStepKm[row]);
                if (row > 0) Visit(site - width, northSouthStepKm[row - 1]);
                if (row + 1 < height) Visit(site + width, northSouthStepKm[row]);
            }

            for (int i = 0; i < count; i++)
            {
                if (!double.IsFinite(groundKm[i]) || !double.IsFinite(runupKm[i]) || runupKm[i] < 0)
                    throw new ArgumentException("Terrain and run-up must be finite, and run-up must be nonnegative.");
                if (!ocean[i] && runupKm[i] > 0) VisitEdges(i, true);
            }
            while (frontier.Count > 0)
            {
                var next = frontier.Min;
                frontier.Remove(next);
                VisitEdges(next.site, false);
            }
            for (int i = 0; i < count; i++)
                heads[i] = double.IsNegativeInfinity(heads[i]) ? 0 : heads[i] - groundKm[i];
            return heads;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        internal PlanetsTsunami InundateCoast(Dictionary<int, double> footprint, Func<int, bool> liquidSea)
        {
            var runup = new Dictionary<int, double>(footprint.Count);
            var exposed = new Dictionary<int, double>(footprint.Count);
            var sampled = new SortedSet<int>();
            int bands = RegionCount / Sectors;
            double radius = 6371 * DetMath.Pow(planetMassEarth, 1.0 / 3);
            double cellArea = 4 * Math.PI * radius * radius / RegionCount;
            foreach (var entry in footprint)
            {
                int region = entry.Key, row = region / Sectors, col = region % Sectors;
                double crest = PlanetsTsunami.PeakRunupKm * entry.Value;
                runup.Add(region, crest);
                for (int y = Math.Max(0, row - 1); y <= Math.Min(bands - 1, row + 1); y++)
                    for (int dx = -1; dx <= 1; dx++)
                        sampled.Add(y * Sectors + (col + Sectors + dx) % Sectors);
                int eastWest = 0, northSouth = 0;
                for (int j = 0; j < neighbors[region].Length; j++)
                {
                    if (!liquidSea(neighbors[region][j])) continue;
                    if (j < 2) eastWest++;
                    else northSouth++;
                }
                double northSouthKm = radius * (DetMath.Asin(2.0 * (row + 1) / bands - 1) - DetMath.Asin(2.0 * row / bands - 1));
                double eastWestKm = cellArea / northSouthKm;
                double relief = 2 * Math.Max(0, elevation[region] - waterline);
                // Approximate the unresolved coastal plain with linear slopes on its sea-facing edges.
                double x = Math.Min(1, eastWest * crest / (relief + PlanetsTsunami.HeadLossPerKm * eastWestKm));
                double yFraction = Math.Min(1, northSouth * crest / (relief + PlanetsTsunami.HeadLossPerKm * northSouthKm));
                exposed.Add(region, x + yFraction - x * yFraction);
            }

            var ground = new Dictionary<int, double>(sampled.Count);
            var natural = new Dictionary<int, double>(sampled.Count);
            var meanCrater = new Dictionary<int, double>(sampled.Count);
            var liquid = new List<int>();
            foreach (int region in sampled)
            {
                ground.Add(region, elevation[region]);
                natural.Add(region, NaturalElevationKm(region));
                meanCrater.Add(region, CraterMeanReliefKm(region));
                if (liquidSea(region)) liquid.Add(region);
            }
            foreach (var entry in exposed) footprint[entry.Key] *= entry.Value;
            return new PlanetsTsunami(waterline, runup, exposed, ground, natural, meanCrater, liquid, new List<PlanetsImpactCrater>(Craters));
        }
    }
}
