using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>The grid's mean surface temperature and atmospheric carbon account at a climate update (spec/planets.md).</summary>
    public readonly partial struct PlanetsClimateSample
    {
        public long Year { get; }
        public double MeanTemperatureK { get; }
        public double CarbonDioxidePpm { get; }

        /// <summary>Gross stored volcanic CO2 released this update, in atmospheric ppm equivalent.</summary>
        public double VolcanicReleasePpm { get; }
        /// <summary>Surface warming due to this update's eruption after carbon removal, in kelvins.</summary>
        public double VolcanicWarmingK { get; }

        internal PlanetsClimateSample(long year, double meanTemperatureK, double carbonDioxidePpm,
            double volcanicReleasePpm, double volcanicWarmingK)
        {
            Year = year;
            MeanTemperatureK = meanTemperatureK;
            CarbonDioxidePpm = carbonDioxidePpm;
            VolcanicReleasePpm = volcanicReleasePpm;
            VolcanicWarmingK = volcanicWarmingK;
        }
    }

    /// <summary>The first major change in a run of rapid warming or cooling (spec/planets.md).</summary>
    public readonly partial struct PlanetsClimateEvent
    {
        public PlanetsClimateSample Before { get; }
        public PlanetsClimateSample After { get; }
        public string Kind { get; }
        /// <summary>Dominant measured forcing, or an empty string if no single supported cause was identified.</summary>
        public string Cause { get; }
        /// <summary>Some exposed liquid existed before the warming and all remaining water-filled basins now hold vapor.</summary>
        public bool AllBasinsVapor { get; }
        /// <summary>Total living biomass fell to zero in the same ecological update.</summary>
        public bool BiosphereLost { get; }

        internal PlanetsClimateEvent(PlanetsClimateSample before, PlanetsClimateSample after, string kind, string cause,
            bool allBasinsVapor, bool biosphereLost)
        {
            Before = before;
            After = after;
            Kind = kind;
            Cause = cause;
            AllBasinsVapor = allBasinsVapor;
            BiosphereLost = biosphereLost;
        }
    }

    public sealed partial class PlanetsEcology
    {
        private const double MajorClimateChangeK = 20;
        private readonly List<PlanetsClimateSample> climateSamples = new List<PlanetsClimateSample>();
        private readonly List<PlanetsClimateEvent> climateEvents = new List<PlanetsClimateEvent>();
        private int lastClimateDirection;
        private double gridTemperatureOffset;

        /// <summary>Opening and completed climate updates. Arbitrary player advances add no samples.</summary>
        public IReadOnlyList<PlanetsClimateSample> ClimateHistory { get; }
        /// <summary>Events are reconstructed deterministically when reopening or rewinding a history.</summary>
        public IReadOnlyList<PlanetsClimateEvent> ClimateEvents { get; }

        private PlanetsClimateSample SampleClimate(long year) =>
            new PlanetsClimateSample(year, habitat.SampleTemperature + gridTemperatureOffset, habitat.CarbonPpm,
                habitat.VolcanicReleasePpm, habitat.VolcanicWarmingK);

        private void StartClimateHistory(PlanetConfig config, bool survey)
        {
            // Regional offsets on a survey are deviations from its measured mean. On a generated
            // grid the latitude bands can have different numbers of rows (notably on coarse grids).
            gridTemperatureOffset = survey ? 0 : habitat.MeanGridOffset(config.bands);
            climateSamples.Clear();
            climateEvents.Clear();
            lastClimateDirection = 0;
            climateSamples.Add(SampleClimate(AgeYears));
        }

        private void ObserveClimateTick(int ageMyr, long year)
        {
            var before = climateSamples[climateSamples.Count - 1];
            double previousTemperature = habitat.SampleTemperature;
            double previousBoilingPoint = habitat.SampleBoilingPoint;
            habitat.Update(ageMyr);
            var after = SampleClimate(year);
            double change = after.MeanTemperatureK - before.MeanTemperatureK;
            int direction = change >= MajorClimateChangeK ? 1 : change <= -MajorClimateChangeK ? -1 : 0;
            bool publish = direction != 0 && direction != lastClimateDirection;
            lastClimateDirection = direction;

            bool hadLife = biosphereSamples[biosphereSamples.Count - 1].Biomass > 0;
            bool hadLiquid = publish && direction > 0 && FoodWeb != null &&
                FoodWeb.HadLiquidBasin(habitat, previousTemperature, previousBoilingPoint);
            Tick(ageMyr, year);
            var life = RecordBiosphere(year);
            if (before.Year == year) climateSamples[climateSamples.Count - 1] = after;
            else climateSamples.Add(after);
            if (publish)
            {
                climateEvents.Add(new PlanetsClimateEvent(before, after,
                    direction > 0 ? "major_warming" : "major_cooling", habitat.ClimateForcing(ageMyr, change),
                    hadLiquid && FoodWeb!.OnlyVaporInBasins(habitat), hadLife && life.Biomass == 0));
            }
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        internal bool HadLiquidBasin(PlanetsHabitat climate, double previousTemperature, double previousBoilingPoint)
        {
            for (int i = 0; i < RegionCount; i++)
            {
                if (DepthAt(i) <= 0) continue;
                double temperature = previousTemperature + climate.LocalTemperatureOffset(regionBand[i], i);
                if (temperature > 273.15 - 22 && temperature < previousBoilingPoint) return true;
            }
            return false;
        }

        internal bool OnlyVaporInBasins(PlanetsHabitat climate)
        {
            bool hasBasin = false;
            for (int i = 0; i < RegionCount; i++)
            {
                if (DepthAt(i) <= 0) continue;
                hasBasin = true;
                if (climate.LocalTemperature(regionBand[i], i) < climate.SampleBoilingPoint) return false;
            }
            return hasBasin;
        }
    }
}
