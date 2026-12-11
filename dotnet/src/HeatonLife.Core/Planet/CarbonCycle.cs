using System;

namespace HeatonLife.Planet
{
    /// <summary>A single atmospheric CO2 reservoir relative to the opening greenhouse climate.</summary>
    public static class CarbonCycle
    {
        public const double ReferencePpm = 280;
        public const double MinimumPpm = 1, MaximumPpm = 1_000_000;
        internal const double ReferenceFlux = 420; // effective atmospheric ppm per million years
        internal const double ReferenceWeathering = .2247650908452794; // temperate, wet rock area on modern Earth

        /// <summary>Temperature change in kelvins relative to the opening concentration. Legacy worlds use null.</summary>
        public static double Warming(double? ppm)
        {
            if (!ppm.HasValue) return 0;
            Validate(ppm.Value);
            return 4 * DetMath.Log(ppm.Value / ReferencePpm) / DetMath.Log(2);
        }

        internal static void Validate(double ppm)
        {
            if (!(ppm >= MinimumPpm && ppm <= MaximumPpm))
                throw new ArgumentOutOfRangeException(nameof(ppm), "Atmospheric CO2 must be between 1 and 1,000,000 ppm.");
        }

        /// <summary>Modeled atmospheric CO2 supplied by volcanism, in ppm per million years.</summary>
        public static double Outgassing(PlanetConfig config) => ReferenceFlux * config.geological_activity;

        // Integrate only where liquid water can circulate. The warm limit avoids an
        // exponential reaction rate above the range in which fresh rock is readily supplied.
        internal static double LiquidRunoff(double kelvin, double vaporFraction) =>
            Math.Min(1, Math.Max(0, (kelvin - 273.15) / 15)) * (1 - vaporFraction);

        internal static double RockReaction(double kelvin, double runoff) =>
            runoff * DetMath.Exp(Math.Max(-3, Math.Min(1.5, (kelvin - 288) / 20)));

        internal static double WetRockSink(double ppm, double landArea, double evaporatingOcean,
            double landReaction, double seaReaction, double waterKm)
        {
            // A unit of evaporating ocean supplies rain to at most half a unit of land.
            // Seawater also weathers submerged rock, less efficiently than rain on exposed rock.
            double rain = landArea > 0 ? Math.Min(1, .5 * evaporatingOcean / landArea) : 0;
            double reaction = (rain * landReaction + .06 * seaReaction) * Math.Min(1, waterKm / .1);
            const double referenceReaction = .27; // measured temperate reference grid at 280 ppm
            return ReferenceFlux * DetMath.Pow(ppm / ReferencePpm, .35) * reaction / referenceReaction;
        }

        internal static double Weathering(PlanetConfig config, Environment env, double ppm, bool calibrated = false)
        {
            double rainSupply = Math.Min(1, config.water_inventory / .1);
            if (rainSupply == 0) return 0;
            double landFilm = Math.Min(.005, .1 * config.water_inventory) + 1e-7;
            if (calibrated)
            {
                double land = 0, evaporating = 0, exposed = 0, submerged = 0;
                int count = env.temperature_k.Length;
                for (int i = 0; i < count; i++)
                {
                    double runoff = LiquidRunoff(env.temperature_k[i], env.vapor_fraction[i]);
                    double reaction = RockReaction(env.temperature_k[i], runoff);
                    if (env.water_depth_km[i] > landFilm)
                    {
                        evaporating += runoff;
                        submerged += reaction;
                    }
                    else
                    {
                        land++;
                        exposed += reaction;
                    }
                }
                return WetRockSink(ppm, land / count, evaporating / count, exposed / count,
                    submerged / count, config.water_inventory);
            }
            double activeRock = 0;
            for (int i = 0; i < env.temperature_k.Length; i++)
            {
                if (env.water_depth_km[i] > landFilm) continue;
                double liquidFraction = 1 - env.ice_fraction[i] - env.vapor_fraction[i];
                if (liquidFraction <= 0) continue;
                // Once rock is warm, wet land availability limits the removal rate.
                double thermal = Math.Max(-3, Math.Min(0, (env.temperature_k[i] - 288) / 20));
                activeRock += liquidFraction * DetMath.Exp(thermal);
            }
            double weatherable = activeRock / env.temperature_k.Length * rainSupply / ReferenceWeathering;
            return ReferenceFlux * DetMath.Pow(ppm / ReferencePpm, .35) * weatherable;
        }

        /// <summary>Integrate carbon over a fixed local climate and return the new concentration in modeled ppm.</summary>
        public static double NextConcentration(PlanetConfig config, Environment env, double ppm, long years) =>
            NextConcentration(config, env, ppm, years, false);

        /// <summary>Integrate the calibrated wet-rock sink or the original continental sink.</summary>
        public static double NextConcentration(PlanetConfig config, Environment env, double ppm, long years, bool calibrated)
        {
            Validate(ppm);
            if (years < 0) throw new ArgumentOutOfRangeException(nameof(years));
            double dt = years / 1e6;
            double sink = Weathering(config, env, ppm, calibrated);
            // Treat the removal per unit carbon implicitly so a large dry-to-wet turn
            // cannot remove more gas than is present, even on a small coarse grid.
            double next = (ppm + dt * Outgassing(config)) / (1 + dt * sink / ppm);
            return Math.Max(MinimumPpm, Math.Min(MaximumPpm, next));
        }
    }
}
