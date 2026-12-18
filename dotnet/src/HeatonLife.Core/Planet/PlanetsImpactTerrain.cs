using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Origin of a lasting terrain depression.</summary>
    public enum PlanetsCraterKind { Impact, VolcanicCaldera }

    /// <summary>A permanent impact or collapse basin anchored to a crust parcel. Longitudes increase from the grid's first edge.</summary>
    public sealed partial class PlanetsImpactCrater
    {
        public PlanetsCraterKind Kind { get; }
        public int Region { get; }
        public double LatitudeRadians { get; }
        public double LongitudeRadians { get; }
        /// <summary>Nominal angular radius of the raised rim.</summary>
        public double RadiusRadians { get; }
        private double OuterRadiusFactor => Kind == PlanetsCraterKind.VolcanicCaldera ? 1.22 : 1.3;
        public double OuterRadiusRadians => (Kind == PlanetsCraterKind.VolcanicCaldera ? 1.5616 : 1.625) * RadiusRadians;
        /// <summary>Geological pattern at the original crust parcel; retained during drift.</summary>
        public ulong ShapeKey { get; }
        private readonly double p0, p1, p2, p3;

        internal PlanetsImpactCrater(int region, int bands, int sectors, double radius, ulong shapeKey, PlanetsCraterKind kind)
        {
            Kind = kind;
            Region = region;
            LatitudeRadians = DetMath.Asin((2.0 * (region / sectors) + 1) / bands - 1);
            LongitudeRadians = 2 * Math.PI * (region % sectors + .5) / sectors;
            RadiusRadians = radius;
            ShapeKey = shapeKey;
            var rock = new Pcg32(shapeKey, kind == PlanetsCraterKind.VolcanicCaldera ? 784UL : 783UL);
            const double phaseStep = 2 * Math.PI / 4294967296.0;
            p0 = rock.NextWord() * phaseStep;
            p1 = rock.NextWord() * phaseStep;
            p2 = rock.NextWord() * phaseStep;
            p3 = rock.NextWord() * phaseStep;
        }

        /// <summary>Local change in rock elevation relative to the site's previous ground, in kilometers.</summary>
        public double ReliefKmAt(double latitudeRadians, double longitudeRadians)
        {
            // The Python reference's expression shapes, operation for operation.
            double deltaLon = longitudeRadians - LongitudeRadians;
            double cosLat = DetMath.Cos(latitudeRadians), cosCenter = DetMath.Cos(LatitudeRadians);
            double halfLat = DetMath.Sin((latitudeRadians - LatitudeRadians) / 2);
            double halfLon = DetMath.Sin(deltaLon / 2);
            double halfChordSquared = halfLat * halfLat + cosCenter * cosLat * (halfLon * halfLon);
            double distance = 2 * DetMath.Asin(Math.Sqrt(Math.Min(1.0, Math.Max(0.0, halfChordSquared))));
            if (distance >= OuterRadiusRadians) return 0;
            double east = cosLat * DetMath.Sin(deltaLon);
            double north = cosCenter * DetMath.Sin(latitudeRadians) - DetMath.Sin(LatitudeRadians) * cosLat * DetMath.Cos(deltaLon);
            return ReliefKmAtDistance(distance, DetMath.Atan2(north, east));
        }

        /// <summary>Angular distance to the local crest at a bearing measured east toward north.</summary>
        public double RimRadiusAtBearing(double bearingRadians)
        {
            double a = bearingRadians;
            if (Kind == PlanetsCraterKind.VolcanicCaldera)
                return RadiusRadians * (1 + .18 * DetMath.Cos(2 * a + p0) + .07 * DetMath.Sin(3 * a + p1) + .03 * DetMath.Cos(5 * a + p2));
            return RadiusRadians * (1 + .10 * DetMath.Cos(2 * a + p0) + .08 * DetMath.Sin(3 * a + p1)
                + .045 * DetMath.Cos(5 * a + p2) + .025 * DetMath.Sin(8 * a + p3));
        }

        // Slumped sectors can lie below the old ground; the local waterline determines flooding.
        private double CrestHeightKm(double a) => Kind == PlanetsCraterKind.VolcanicCaldera
            ? .06 + .09 * DetMath.Cos(2 * a + p2) + .05 * DetMath.Sin(3 * a + p3)
            : .18 + .31 * DetMath.Cos(2 * a + p2) + .18 * DetMath.Sin(3 * a + p3)
            + .12 * DetMath.Cos(5 * a + p1) + .06 * DetMath.Sin(9 * a + p0);

        /// <summary>Relief along the transect due east of the strike.</summary>
        public double ReliefKmAtDistance(double distanceRadians) => ReliefKmAtDistance(distanceRadians, 0);

        public double ReliefKmAtDistance(double distanceRadians, double bearingRadians) =>
            RadialReliefKm(distanceRadians / RimRadiusAtBearing(bearingRadians), CrestHeightKm(bearingRadians));

        private double RadialReliefKm(double x, double crest)
        {
            if (Kind == PlanetsCraterKind.VolcanicCaldera)
            {
                if (x <= .68) return -.90 + .08 * Smooth(x / .68);
                if (x <= 1) return -.82 + (crest + .82) * Smooth((x - .68) / .32);
                return x < 1.22 ? crest * (1 - Smooth((x - 1) / .22)) : 0;
            }
            if (x <= .72) return -2 + .8 * Smooth(x / .72);
            if (x <= 1) return -1.2 + (crest + 1.2) * Smooth((x - .72) / .28);
            return x < 1.3 ? crest * (1 - Smooth((x - 1) / .3)) : 0;
        }

        private static double Smooth(double t) => t * t * (3 - 2 * t);

        // Python's float %: an exact fmod whose nonzero remainder takes the divisor's sign.
        private static double FloorMod(double value, double divisor)
        {
            double mod = value % divisor;
            if (mod == 0) return 0.0;
            return (divisor < 0) != (mod < 0) ? mod + divisor : mod;
        }

        // Deposit equal solid-angle samples of each annulus onto the equal-area physical cells.
        // A narrow crater in a wide cell changes that cell only in proportion to the area covered.
        internal void AccumulateCellMeans(Dictionary<int, double> means, int bands, int sectors)
        {
            const int rings = 24, directions = 96;
            double sinLat = DetMath.Sin(LatitudeRadians), cosLat = DetMath.Cos(LatitudeRadians);
            var shape = new (double Radius, double Crest, double North, double East)[directions];
            for (int spoke = 0; spoke < directions; spoke++)
            {
                // The Python reference's expression shapes, operation for operation.
                double a = 2 * Math.PI * (spoke + .5) / directions;
                shape[spoke] = (RimRadiusAtBearing(a), CrestHeightKm(a), DetMath.Sin(a), DetMath.Cos(a));
            }
            for (int ring = 0; ring < rings; ring++)
            {
                foreach (var spoke in shape)
                {
                    double edge = spoke.Radius * OuterRadiusFactor;
                    double inner = edge * ring / rings, outer = edge * (ring + 1) / rings;
                    double angle = (inner + outer) / 2, cosAngle = DetMath.Cos(angle), sinAngle = DetMath.Sin(angle);
                    double share = (DetMath.Cos(inner) - DetMath.Cos(outer)) * (bands * sectors) / (2 * directions);
                    double contribution = share * RadialReliefKm(angle / spoke.Radius, spoke.Crest);
                    double y = sinLat * cosAngle + cosLat * sinAngle * spoke.North;
                    double lon = LongitudeRadians + DetMath.Atan2(sinAngle * spoke.East, cosLat * cosAngle - sinLat * sinAngle * spoke.North);
                    // Python's floor modulo: the remainder takes the divisor's sign.
                    lon = FloorMod(lon, 2 * Math.PI);
                    int row = Math.Min(bands - 1, Math.Max(0, (int)((y + 1) * bands / 2)));
                    int col = (int)(lon * sectors / (2 * Math.PI)) % sectors;
                    int at = row * sectors + col;
                    means.TryGetValue(at, out double previous);
                    means[at] = previous + contribution;
                }
            }
        }
    }

    public sealed partial class PlanetsSession
    {
        public IReadOnlyList<PlanetsImpactCrater> Craters => World.FoodWeb!.Craters;
        public double CraterMeanReliefKm(int region) => World.FoodWeb!.CraterMeanReliefKm(region);
    }

    public sealed partial class PlanetsFoodWeb
    {
        private readonly double planetMassEarth;
        private readonly int impactTerrainSeed;
        private List<PlanetsImpactCrater>? craters;
        private Dictionary<int, double>? craterMeans;
        public IReadOnlyList<PlanetsImpactCrater> Craters =>
            craters == null ? Array.Empty<PlanetsImpactCrater>() : craters.AsReadOnly();

        /// <summary>Area-averaged crater relief already included in the region's reported elevation.</summary>
        public double CraterMeanReliefKm(int region)
        {
            if ((uint)region >= (uint)RegionCount) throw new ArgumentOutOfRangeException(nameof(region));
            return craterMeans != null && craterMeans.TryGetValue(region, out var mean) ? mean : 0;
        }

        internal void ExcavateCrater(int region, double inventory, PlanetsCraterKind kind)
        {
            double nominalRadiusKm = kind == PlanetsCraterKind.VolcanicCaldera ? 18 : 90;
            double radius = Math.Min(Math.PI / 4, nominalRadiusKm / (6371 * DetMath.Pow(planetMassEarth, 1.0 / 3)));
            ulong key = ((ulong)(uint)impactTerrainSeed << 32) | (uint)region;
            var crater = new PlanetsImpactCrater(region, RegionCount / Sectors, Sectors, radius, key, kind);
            if (earthworks != null) RestoreNaturalHeights();
            RemoveCraterMeans();
            (craters ??= new List<PlanetsImpactCrater>()).Add(crater);
            craterMeans ??= new Dictionary<int, double>();
            crater.AccumulateCellMeans(craterMeans, RegionCount / Sectors, Sectors);
            ApplyCraterMeans();
            if (earthworks != null) OverlayEarthworks();
            else SortEditedHeights();
            waterline = WaterlineForInventory(inventory);
            stoneTrial?.RefreshRelief(elevation, neighbors);
            RefreshCrossings();
        }

        private void RemoveCraterMeans()
        {
            if (craterMeans != null)
                foreach (var pair in craterMeans) elevation[pair.Key] -= pair.Value;
        }

        private void ApplyCraterMeans()
        {
            foreach (var pair in craterMeans!) elevation[pair.Key] += pair.Value;
        }

        // The historical strike stays at its original location. The observable landform follows its parcel.
        private void RestoreCratersAfterDrift(int[]? destination)
        {
            if (craters == null) return;
            bool moved = false;
            if (destination != null)
                for (int i = 0; i < craters.Count; i++)
                {
                    var crater = craters[i];
                    if (destination[crater.Region] == crater.Region) continue;
                    craters[i] = new PlanetsImpactCrater(destination[crater.Region], RegionCount / Sectors, Sectors, crater.RadiusRadians, crater.ShapeKey, crater.Kind);
                    moved = true;
                }
            if (moved)
            {
                craterMeans!.Clear();
                foreach (var crater in craters) crater.AccumulateCellMeans(craterMeans, RegionCount / Sectors, Sectors);
            }
            ApplyCraterMeans();
            if (earthworks == null) SortEditedHeights();
        }
    }
}
