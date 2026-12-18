using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Coarse, equal-area latitude samples of physically usable formation habitat.</summary>
    internal sealed partial class PlanetsHabitat
    {
        private const int Bands = 12;
        private const int MaxAgeMyr = (int)(Engine.MaxYear / 1_000_000);
        private readonly List<int> eruptionYears = new List<int> { 0 };
        private readonly double[] bandHabitat = new double[Bands], bandProductivity = new double[Bands], bandSurface = new double[Bands];
        internal ReadOnlySpan<double> BandProductivity => bandProductivity;
        internal ReadOnlySpan<double> BandSurfaceShare => bandSurface;
        internal ReadOnlySpan<double> BandHabitat => bandHabitat;
        private readonly bool legacyCarbon;
        private readonly double[] temperatureOffset = new double[Bands];
        private readonly double fluxAtFormation, cloudAlbedo, initialPressure, atmosphereLifetime;
        private readonly double initialWater, protectedWater, initialHeat, coolingTime, rockHeat, iceThickness;
        private double atmosphericCarbonPpm = CarbonCycle.ReferencePpm;
        private double openingCarbonPpm = CarbonCycle.ReferencePpm;
        private const double EruptiveFraction = .20;
        private double volcanicSupply, openingLandFraction, storedVolcanicCarbon, weatheringSink;
        internal double VolcanicReleasePpm { get; private set; }
        internal double VolcanicWarmingK { get; private set; }
        private double surveyTemperatureOffset, surveyWaterOffset;
        internal double SunlightMultiplier { get; private set; } = 1;
        private int waterAnchorTick = -1;
        private double waterAtAnchor;

        internal void SetSurfaceForcing(double sunlight, double inventory)
        {
            SunlightMultiplier = sunlight;
            waterAtAnchor = inventory;
            waterAnchorTick = SampledTick;
            // Resample current conditions without running a second carbon or ecology tick.
            SampleYear(SampledTick, false, true);
        }
        private double[]? measuredTerrainTemperature;
        internal double LocalTemperature(int band, int region) =>
            TemperatureAtBand(band) + (measuredTerrainTemperature?[region] ?? 0);

        internal double LocalTemperatureOffset(int band, int region) =>
            temperatureOffset[band] + (measuredTerrainTemperature?[region] ?? 0);

        internal double MeanGridOffset(int rows)
        {
            double total = 0;
            for (int row = 0; row < rows; row++)
            {
                double latitude = (2.0 * row + 1) / rows - 1;
                total += temperatureOffset[Math.Min(Bands - 1, (int)(Bands * Math.Abs(latitude)))];
            }
            return total / rows;
        }

        // Only report a cause when its measured contribution explains at least half the recorded change.
        internal string ClimateForcing(int tick, double change)
        {
            if (change > 0 && VolcanicWarmingK >= .5 * change) return "volcanic_pulse";
            if (change < 0 && initialHeat * (DetMath.Exp(-(tick - 1) / coolingTime) - DetMath.Exp(-tick / coolingTime)) >= -.5 * change)
                return "formation_cooling";
            return "";
        }

        // Surveyed solar luminosity and water are the inventories at the observed
        // date. Convert luminosity to the same reference used by all later ticks.
        internal static double FormationFlux(PlanetConfig config)
        {
            double flux = config.stellar_luminosity_solar / (config.orbit_au * config.orbit_au);
            if (config.opening == null) return flux;
            return flux / (1 + .000095 * config.stellar_mass_solar * config.stellar_mass_solar
                * (config.opening.age_years / 1_000_000L));
        }

        internal void AnchorSurvey(PlanetConfig config, Environment measured, int tick)
        {
            CarbonStartTick = SampledTick = tick;
            openingCarbonPpm = config.opening!.atmospheric_co2_ppm ?? CarbonCycle.ReferencePpm;
            atmosphericCarbonPpm = openingCarbonPpm;
            SampleYear(tick, false);
            surveyWaterOffset = config.water_inventory - SurfaceWaterInventory;
            double total = 0, surveyedTotal = 0;
            var surveyed = config.opening!.regional_temperature_k;
            var sums = new double[Bands];
            var counts = new int[Bands];
            var bandAt = new int[measured.temperature_k.Length];
            for (int i = 0; i < bandAt.Length; i++)
            {
                double latitude = (2.0 * (i / config.sectors) + 1) / config.bands - 1;
                int band = bandAt[i] = Math.Min(Bands - 1, (int)(Bands * Math.Abs(latitude)));
                sums[band] += measured.temperature_k[i];
                counts[band]++;
                total += measured.temperature_k[i];
                if (surveyed != null) surveyedTotal += surveyed[i];
            }
            double mean = total / bandAt.Length;
            // Apply the measured water correction before anchoring temperature.
            SampleYear(tick, false);
            surveyTemperatureOffset = mean - SampleTemperature;
            for (int i = 0; i < Bands; i++)
                if (counts[i] > 0) temperatureOffset[i] = sums[i] / counts[i] - mean;
            measuredTerrainTemperature = new double[bandAt.Length];
            // A regional climatology describes departures from the opening's global mean.
            // Remove the modeled latitude term here; LocalTemperature adds it back once.
            double surveyedMean = surveyedTotal / bandAt.Length;
            for (int i = 0; i < bandAt.Length; i++)
                measuredTerrainTemperature[i] = surveyed == null
                    ? measured.temperature_k[i] - (mean + temperatureOffset[bandAt[i]])
                    : (surveyed[i] - surveyedMean) - temperatureOffset[bandAt[i]];
            var terrain = SurfaceTerrain.For(config);
            double level = terrain.Waterline(config.water_inventory);
            openingLandFraction = (double)Array.FindAll(measured.elevation_km, height => height >= level).Length / bandAt.Length;
            SampleYear(tick, false);
        }
        // Last sampled climate for detached observations. The simulation never reads these values.
        internal double SampleTemperature { get; private set; }
        internal double SampleBoilingPoint { get; private set; }
        internal double TemperatureAtBand(int band) => SampleTemperature + temperatureOffset[band];
        internal double CarbonPpm => atmosphericCarbonPpm;
        internal bool HasVolcanism => volcanicSupply > 0;
        internal double LastPlayerVolcanicWarming { get; private set; }

        internal double ReleaseStoredCarbon(long year)
        {
            double before = atmosphericCarbonPpm;
            double ceiling = Math.Max(CarbonCycle.MinimumPpm, Math.Min(CarbonCycle.MaximumPpm,
                PressureAt(year / 1_000_000.0) * 1_000_000));
            // Debit only the gas that reaches the atmospheric account. A second eruption
            // before the next geological update cannot release the same supply twice.
            double retained = Math.Min(storedVolcanicCarbon, Math.Max(0, ceiling - before));
            storedVolcanicCarbon -= retained;
            atmosphericCarbonPpm += retained;
            LastPlayerVolcanicWarming = CarbonCycle.Warming(atmosphericCarbonPpm) - CarbonCycle.Warming(before);
            SampleTemperature += LastPlayerVolcanicWarming;
            return retained;
        }
        internal int CarbonStartTick { get; private set; }
        internal int SampledTick { get; private set; } = -1;
        private readonly double blanketLifetime, blanketHeat, escapeFactor;
        private readonly double meltPoint, rockNutrients, geothermalLifetime, stellarBrightening;
        // Retained exposed-water inventory, in km global equivalent. Local phase still depends on climate.
        internal double SurfaceWaterInventory { get; private set; }
        internal double HabitableArea { get; private set; }
        internal double Productivity { get; private set; }
        internal int SuitableBands { get; private set; }
        internal double SurfaceShare { get; private set; }

        internal PlanetsHabitat(PlanetConfig config, int seed, double massEarth, bool legacyCarbon = false)
        {
            this.legacyCarbon = legacyCarbon;
            if (!(massEarth > 0) || double.IsInfinity(massEarth)) throw new ArgumentOutOfRangeException(nameof(massEarth));
            var rng = new Pcg32(unchecked((ulong)seed), 83);
            // Each mark describes an uncertain physical property, in the same order on every world.
            double volatileDelivery = DetMath.Exp(config.water_delivery_spread * (2 * rng.Uniform() - 1));
            double gasDelivery = DetMath.Exp(2.40 * (2 * rng.Uniform() - 1));
            double heatSupply = DetMath.Exp(1.30 * (2 * rng.Uniform() - 1));
            cloudAlbedo = .18 + .36 * rng.Uniform();
            meltPoint = 245 + 20 * rng.Uniform(); // salinity sets the basal melting point
            double basinRelief = .8 + .4 * rng.Uniform();

            fluxAtFormation = FormationFlux(config);
            stellarBrightening = .000095 * DetMath.Pow(config.stellar_mass_solar, 2);
            initialHeat = Math.Max(500, config.formation_heat_k);
            coolingTime = 8 * DetMath.Pow(massEarth, .1);
            double accretionTemperature = 278 * DetMath.Pow(fluxAtFormation, .25);
            double iceRich = Clamp((185 - accretionTemperature) / 36);
            // A late accretion impact can strip exposed volatiles. Ejecting the same column
            // costs more energy on a massive body. Ice buried during accretion is sheltered.
            double impactSpeed = -DetMath.Log(rng.Uniform());
            double lostWater = .05 * impactSpeed * impactSpeed / DetMath.Pow(massEarth, .25);
            double deliveredWater = config.water_inventory * volatileDelivery;
            protectedWater = iceRich * deliveredWater;
            double exposedWater = deliveredWater - protectedWater;
            initialWater = deliveredWater - Math.Min(lostWater, exposedWater);
            SetCarbonInputs(config);
            // Small bodies retain less gas; high stellar irradiation hastens escape.
            escapeFactor = fluxAtFormation / DetMath.Pow(massEarth, .72);
            // Internal outgassing follows bulk mass. Impact-delivered gas per unit area is weighted by surface gravity.
            initialPressure = gasDelivery * (DetMath.Pow(massEarth, .95) * config.geological_activity
                + DetMath.Pow(massEarth, .46) * .3);
            atmosphereLifetime = 15000 * DetMath.Pow(massEarth, 1.4) / Math.Sqrt(fluxAtFormation);
            // A steam- and gas-rich early atmosphere delays cooling. Thin or escaping envelopes lose it sooner.
            blanketLifetime = 310 * Math.Sqrt(initialPressure / (.2 + initialPressure));
            double retainedExposed = initialWater - protectedWater;
            blanketHeat = 170 * Math.Sqrt(retainedExposed / (.20 + retainedExposed)) * Math.Sqrt(initialPressure / (.12 + initialPressure));
            geothermalLifetime = 4300 * DetMath.Pow(massEarth, .13);
            rockHeat = .080 * config.geological_activity * heatSupply * DetMath.Pow(massEarth, .08); // W/m²
            rockNutrients = config.geological_activity / (.18 + config.geological_activity);
            // Beyond the water frost line more of the accreted water can reside in a thick ice shell.
            iceThickness = Math.Min(140, 2.7 * initialWater * (1 + 50 * iceRich) * basinRelief); // km
            // Eruptions release stored carbon and reopen sealed water-rock pathways.
            // Age zero is the vent model's origin, not an eruption.
            if (config.geological_activity > 0)
            {
                var eruptionRandom = new Pcg32(unchecked((ulong)seed), 81);
                double interval = 75 / Math.Sqrt(.15 + config.geological_activity);
                int next = 0;
                while (true)
                {
                    next += 1 + (int)(interval * (.6 + .8 * eruptionRandom.Uniform()));
                    if (next > MaxAgeMyr) break;
                    eruptionYears.Add(next);
                }
            }
            // The equal-area samples mirror across the equator; increasing indices approach both poles.
            for (int i = 0; i < Bands; i++)
            {
                double sineLatitude = (i + .5) / Bands;
                temperatureOffset[i] = 21 * basinRelief * (1 - 3 * sineLatitude * sineLatitude);
            }
        }

        private void SetCarbonInputs(PlanetConfig config)
        {
            volcanicSupply = CarbonCycle.Outgassing(config);
            var terrain = SurfaceTerrain.For(config);
            var ground = new Environment(config.bands * config.sectors);
            terrain.CopyTo(ground);
            double openingWaterline = terrain.Waterline(Math.Max(0, initialWater - protectedWater));
            int dryRegions = 0;
            foreach (double height in ground.elevation_km)
                if (height >= openingWaterline) dryRegions++;
            openingLandFraction = (double)dryRegions / ground.elevation_km.Length;
        }

        // Old checkpoints modeled the greenhouse effect at a fixed reference concentration.
        // Begin the carbon ledger at their saved age, keeping the last measured habitat intact.
        internal void RestoreLegacyCarbon(PlanetConfig config, int tick)
        {
            if (atmosphericCarbonPpm != 0)
                throw new InvalidOperationException("The climate already has a carbon history.");
            SetCarbonInputs(config);
            atmosphericCarbonPpm = CarbonCycle.ReferencePpm;
            CarbonStartTick = SampledTick = tick;
        }

        // Vents along an ocean floor also receive water and rock. Assign part of
        // the nonsolar share of existing production to hydrothermal circulation;
        // this reallocates the habitat's budget without increasing total food.
        internal double SurfaceMineralShare(int ageMyr)
        {
            if (rockHeat <= 0) return 0;
            double heat = rockHeat * DetMath.Exp(-ageMyr / geothermalLifetime);
            double circulation = Math.Sqrt(heat / (.045 + heat));
            int eruption = eruptionYears.BinarySearch(ageMyr);
            if (eruption < 0) eruption = ~eruption - 1;
            double ventPulse = DetMath.Exp(-(ageMyr - eruptionYears[eruption]) / 23.0);
            return .22 * Clamp(circulation * (.16 + 2.4 * ventPulse));
        }

        private static double Clamp(double value) => Math.Max(0, Math.Min(1, value));

        // The integral of a clipped linear ramp, in equivalent Myr of full exposure.
        private static double Exposure(double initial, double rise, double low, double high, int age)
        {
            double start = Math.Max(0, (low - initial) / rise);
            double end = Math.Max(0, (high - initial) / rise);
            double duration = Math.Max(0, Math.Min(age, end) - start);
            return duration * (Clamp((initial - low) / (high - low))
                + Clamp((initial + rise * Math.Min(age, end) - low) / (high - low))) / 2
                + Math.Max(0, age - end);
        }

        internal void Update(int ageMyr)
        {
            if (ageMyr < 0 || ageMyr > MaxAgeMyr) throw new ArgumentOutOfRangeException(nameof(ageMyr));
            if (ageMyr == SampledTick) return;
            if (ageMyr < CarbonStartTick)
            {
                atmosphericCarbonPpm = CarbonCycle.ReferencePpm;
                SampleYear(ageMyr, false);
                SampledTick = ageMyr;
                return;
            }
            if (ageMyr < SampledTick || SampledTick < CarbonStartTick)
            {
                atmosphericCarbonPpm = openingCarbonPpm;
                SampleYear(CarbonStartTick, false);
                SampledTick = CarbonStartTick;
            }
            while (SampledTick < ageMyr) SampleYear(++SampledTick, true);
        }

        internal double PressureAt(double ageMyr)
        {
            double earlyEscape = .13 * escapeFactor * (1 - DetMath.Exp(-ageMyr / 70.0));
            return initialPressure * DetMath.Exp(-ageMyr / atmosphereLifetime - earlyEscape);
        }

        private void SampleCarbon(int ageMyr, bool advance, double pressure, bool erupting)
        {
            VolcanicReleasePpm = VolcanicWarmingK = 0;
            if (!advance)
            {
                storedVolcanicCarbon = 0;
                return;
            }
            if (legacyCarbon && volcanicSupply == 0) return;

            double supply = volcanicSupply;
            if (legacyCarbon) supply *= DetMath.Exp(-ageMyr / geothermalLifetime);
            double deferred = EruptiveFraction * supply;
            storedVolcanicCarbon += deferred;
            if (erupting)
            {
                VolcanicReleasePpm = storedVolcanicCarbon;
                storedVolcanicCarbon = 0;
            }
            // Integrate this tick's sources against the last measured wet-rock sink.
            // The same retained concentration warms the surface and appears in the journal.
            double denominator = 1 + weatheringSink / atmosphericCarbonPpm + 1 / atmosphereLifetime;
            double ceiling = Math.Max(CarbonCycle.MinimumPpm, Math.Min(CarbonCycle.MaximumPpm, pressure * 1_000_000));
            double background = atmosphericCarbonPpm + (supply - deferred);
            atmosphericCarbonPpm = Math.Max(CarbonCycle.MinimumPpm, Math.Min(ceiling, (background + VolcanicReleasePpm) / denominator));
            if (VolcanicReleasePpm > 0)
            {
                double withoutEruption = Math.Max(CarbonCycle.MinimumPpm, Math.Min(ceiling, background / denominator));
                VolcanicWarmingK = CarbonCycle.Warming(atmosphericCarbonPpm) - CarbonCycle.Warming(withoutEruption);
            }
        }

        private void SampleYear(int ageMyr, bool advanceCarbon, bool resample = false)
        {
            double residual = initialHeat * DetMath.Exp(-ageMyr / coolingTime);
            double flux = fluxAtFormation * (1 + stellarBrightening * ageMyr) * SunlightMultiplier;
            double earlyEscape = .13 * escapeFactor * (1 - DetMath.Exp(-ageMyr / 70.0));
            double pressure = PressureAt(ageMyr);
            double heating = rockHeat * DetMath.Exp(-ageMyr / geothermalLifetime);
            double absorbed = flux * (1 - cloudAlbedo);
            // Above the outgoing-radiation limit a wet rocky surface stays in a steam greenhouse.
            double initialRadiation = fluxAtFormation * (1 - cloudAlbedo) * 340 * SunlightMultiplier;
            double radiationRise = initialRadiation * stellarBrightening;
            double steam = Clamp((absorbed * 340 - 280) / 30);
            // A moist upper atmosphere can lose hydrogen before the surface enters a steam greenhouse.
            // The star bounds the escaping flux; sufficiently long exposure can exhaust the surface reservoir.
            double moistExposure = Exposure(initialRadiation, radiationRise, 230, 280, ageMyr);
            double steamExposure = Exposure(initialRadiation, radiationRise, 280, 310, ageMyr);
            double water = Math.Max(0, (initialWater - protectedWater) * DetMath.Exp(-earlyEscape)
                - escapeFactor * (moistExposure / 650 + steamExposure / 150));
            if (surveyWaterOffset != 0)
                water = Math.Max(0, water + surveyWaterOffset * DetMath.Exp(-(ageMyr - CarbonStartTick) / atmosphereLifetime));
            if (waterAnchorTick >= 0)
            {
                // Count escape under this star only since the intervention. Earlier light cannot
                // evaporate newly delivered water or retroactively refill a dry basin.
                int at = waterAnchorTick;
                double startEscape = .13 * escapeFactor * (1 - DetMath.Exp(-at / 70.0));
                double lostMoist = moistExposure - Exposure(initialRadiation, radiationRise, 230, 280, at);
                double lostSteam = steamExposure - Exposure(initialRadiation, radiationRise, 280, 310, at);
                double surveyChange = surveyWaterOffset * (DetMath.Exp(-(ageMyr - CarbonStartTick) / atmosphereLifetime)
                    - DetMath.Exp(-(at - CarbonStartTick) / atmosphereLifetime));
                water = Math.Max(0, waterAtAnchor * DetMath.Exp(startEscape - earlyEscape)
                    - escapeFactor * (lostMoist / 650 + lostSteam / 150) + surveyChange);
            }
            SurfaceWaterInventory = water;
            double waterCover = water / (.18 + water);
            int eruption = eruptionYears.BinarySearch(ageMyr);
            if (!resample) SampleCarbon(ageMyr, advanceCarbon, pressure, eruption > 0);
            if (eruption < 0) eruption = ~eruption - 1;
            // The hot formation atmosphere dissipates once. Eruptions change the gas ledger above.
            double formationEnvelope = DetMath.Exp(-ageMyr / 23.0);
            double temperature = 255 * DetMath.Pow(absorbed / .7, .25) + 50 * pressure / (.45 + pressure)
                + 130 * steam * Clamp(water / .12) * Clamp(pressure / .15)
                + blanketHeat * DetMath.Exp(-ageMyr / blanketLifetime) * (.40 + 2.6 * formationEnvelope) + residual;
            // Wet, exposed silicates remove atmospheric carbon. Frozen or dry ground
            // accepts less rain, allowing volcanic carbon to accumulate over successive intervals.
            double effectiveCarbon = atmosphericCarbonPpm;
            temperature += CarbonCycle.Warming(effectiveCarbon) + surveyTemperatureOffset;
            // Low surface pressure favors sublimation; sealed brines have their own overburden.
            double pressureAccess = Clamp((pressure - .006) / .04);
            // A thin atmosphere substantially lowers the boiling point of exposed liquid.
            double boilingPoint = 1 / (1 / 373.15 - .0002045 * DetMath.Log(Math.Max(.006, pressure)));
            SampleTemperature = temperature;
            SampleBoilingPoint = boilingPoint;
            // The basal gradient is heat flux times ice depth divided by bulk conductivity (2.5 W/m/K).
            // Only retained water can insulate a brine pocket. Buried accretion ice is shielded from
            // atmospheric loss; the remaining surface inventory can also freeze locally.
            double remainingIceThickness = initialWater > 0 ? iceThickness * ((protectedWater + water) / initialWater) : 0;
            double basalWarming = heating * remainingIceThickness * 1000 / 2.5;
            // Circulating brines expose fresh rock. A saturating redox supply lets thin, slow refuges feed microbes.
            double circulation = Math.Sqrt(heating / (.045 + heating));
            double crustAccess = Clamp(1 - residual / 6);
            double area = 0, exposed = 0, production = 0, weathering = 0, runoffSum = 0;
            SuitableBands = 0;
            for (int i = 0; i < Bands; i++)
            {
                double t = temperature + temperatureOffset[i];
                double temperate = Clamp((t - 271) / 13) * Clamp((360 - t) / 35) * Clamp((boilingPoint - t) / 5);
                double surface = waterCover * pressureAccess * temperate;
                if (legacyCarbon) weathering += surface * DetMath.Exp(Math.Max(-3, Math.Min(1.5, (t - 288) / 20)));
                else
                {
                    double vapor = Clamp((t - boilingPoint + 5) / 5);
                    double runoff = pressureAccess * CarbonCycle.LiquidRunoff(t, vapor);
                    runoffSum += runoff;
                    weathering += CarbonCycle.RockReaction(t, runoff);
                }
                // A partially frozen band can retain brine below its ice while exposed water returns.
                double frozen = Clamp((273.15 - t) / 22);
                double basal = Clamp((t + basalWarming - meltPoint) / 22);
                double buried = .045 * crustAccess * frozen * basal * Clamp(remainingIceThickness / 5);
                double sunlight = Clamp(flux * (1 - .65 * (i + .5) / Bands));
                // The disturbance reaches successive belts over several climate intervals.
                int localAge = Math.Max(0, ageMyr - i);
                while (eruptionYears[eruption] > localAge) eruption--;
                double ventPulse = DetMath.Exp(-(localAge - eruptionYears[eruption]) / 23.0);
                double chemicalFood = Clamp(circulation * (.16 + 2.4 * ventPulse));
                double food = rockNutrients * (surface * (.22 + .78 * sunlight)
                            + buried * chemicalFood);
                // A region needs enough energy and nutrients to maintain a founder patch for a full climate tick.
                if (food < .0001)
                {
                    bandHabitat[i] = bandProductivity[i] = bandSurface[i] = 0;
                    continue;
                }
                bandHabitat[i] = surface + buried;
                bandProductivity[i] = food / bandHabitat[i];
                bandSurface[i] = surface / bandHabitat[i];
                SuitableBands |= 1 << i;
                area += bandHabitat[i];
                exposed += surface;
                production += food;
            }
            double exposedLand = measuredTerrainTemperature != null ? openingLandFraction :
                1 - (1 - openingLandFraction) * Math.Min(1, water / Math.Max(.0001, initialWater - protectedWater));
            if (legacyCarbon)
                weatheringSink = CarbonCycle.ReferenceFlux * exposedLand * weathering / (Bands * CarbonCycle.ReferenceWeathering)
                    * DetMath.Pow(effectiveCarbon / CarbonCycle.ReferencePpm, .35);
            else
            {
                double ocean = 1 - exposedLand;
                weatheringSink = CarbonCycle.WetRockSink(effectiveCarbon, exposedLand, ocean * runoffSum / Bands,
                    exposedLand * weathering / Bands, ocean * weathering / Bands, water);
            }
            HabitableArea = area / Bands;
            SurfaceShare = area > 0 ? exposed / area : 0;
            Productivity = area > 0 ? production / area : 0;
        }
    }
}
