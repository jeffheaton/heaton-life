using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    [Serializable]
    public sealed partial class MoonConfig
    {
        public string moon_id = "Luna";
        public string origin = "formation";
        public long arrival_year;
        public double mass_lunar = 1;
        public double orbit_radii = 384400.0 / 6371.0;
        public double drift_radii_per_myr;
        public MoonConfig() { }

        /// <summary>Describe a single satellite episode. Orbit and drift use planetary radii.</summary>
        public MoonConfig(string moonId, string origin = "formation", long arrivalYear = 0, double massLunar = 1,
                          double orbitRadii = 384400.0 / 6371.0, double driftRadiiPerMyr = 0)
        {
            moon_id = moonId;
            this.origin = origin;
            arrival_year = arrivalYear;
            mass_lunar = massLunar;
            orbit_radii = orbitRadii;
            drift_radii_per_myr = driftRadiiPerMyr;
        }

        internal MoonConfig Clone() => (MoonConfig)MemberwiseClone();
    }

    [Serializable]
    public sealed partial class PlanetConfig
    {
        public int seed = 1;
        public int terrain_seed = 1;
        /// <summary>Terrain algorithm used at formation. Omitted for classic surfaces.</summary>
        public string? terrain_profile;
        /// <summary>Optional dated starting geography and communities supplied by a regional survey.</summary>
        public RegionalOpening? opening;
        [NonSerialized] internal SurfaceTerrain? cachedTerrain;
        public int bands = 3;
        public int sectors = 6;
        /// <summary>Rocky body mass in Earth masses, used for heat and volatile retention in formation ecology.</summary>
        public double mass_earth = 1;
        public double stellar_mass_solar = 1;
        public double stellar_luminosity_solar = 1;
        public double orbit_au = 1;
        public double geological_activity = 1;
        public double water_inventory = 1;
        /// <summary>Half-width of the log water delivery range at formation, per spec/planets.md.</summary>
        public double water_delivery_spread = 1.55;
        /// <summary>Equivalent water depth for plate travel limits. Defaults to water_inventory.</summary>
        public double? plate_reference_water_km;
        /// <summary>Maximum local household drinking-water storage in years of basic supply.</summary>
        public double water_reserve_years = 3;
        public double formation_heat_k;
        public List<MoonConfig> moons = new List<MoonConfig>();

        public PlanetConfig() { }

        /// <summary>Construct formation conditions using the units and physical defaults in spec/planet.md.</summary>
        public PlanetConfig(int seed, int terrainSeed = 1, int bands = 3, int sectors = 6,
                            double stellarMassSolar = 1, double stellarLuminositySolar = 1, double orbitAu = 1,
                            double geologicalActivity = 1, double waterInventory = 1, double formationHeatK = 0,
                            IReadOnlyList<MoonConfig>? moons = null)
        {
            this.seed = seed;
            terrain_seed = terrainSeed;
            this.bands = bands;
            this.sectors = sectors;
            stellar_mass_solar = stellarMassSolar;
            stellar_luminosity_solar = stellarLuminositySolar;
            orbit_au = orbitAu;
            geological_activity = geologicalActivity;
            water_inventory = waterInventory;
            formation_heat_k = formationHeatK;
            if (moons != null)
                foreach (var moon in moons) this.moons.Add(moon.Clone());
        }

        /// <summary>Construct a world with an explicit terrain algorithm.</summary>
        public PlanetConfig(int seed, string? terrainProfile, int terrainSeed = 1, int bands = 3, int sectors = 6,
                            double stellarMassSolar = 1, double stellarLuminositySolar = 1, double orbitAu = 1,
                            double geologicalActivity = 1, double waterInventory = 1, double formationHeatK = 0,
                            IReadOnlyList<MoonConfig>? moons = null)
            : this(seed, terrainSeed, bands, sectors, stellarMassSolar, stellarLuminositySolar, orbitAu,
                   geologicalActivity, waterInventory, formationHeatK, moons)
        {
            terrain_profile = terrainProfile;
        }

        internal PlanetConfig Clone()
        {
            var copy = (PlanetConfig)MemberwiseClone();
            copy.opening = opening?.Clone();
            copy.moons = moons.ConvertAll(m => m.Clone());
            return copy;
        }
    }

    [Serializable]
    public sealed class MoonState
    {
        public string moon_id = "";
        public double orbit_radii, sidereal_days, synodic_days, spring_neap_days, tide_lunar;
    }

    [Serializable]
    public sealed class Environment
    {
        public double[] temperature_k, wet, light, mixing, elevation_km, water_depth_km, ice_fraction, vapor_fraction;
        /// <summary>Water retained on exposed ground, in km, when basin depth is reported separately.</summary>
        public double land_water_film_km;
        public double planet_period_days;

        /// <summary>Water available to freeze at the surface. Oceans use their local water column.</summary>
        public double FreezableWaterDepthKm(int region)
        {
            double depth = water_depth_km[region];
            return depth > 0 ? depth : land_water_film_km;
        }
        public List<MoonState> moons = new List<MoonState>();

        public Environment(int count)
        {
            temperature_k = new double[count];
            wet = new double[count];
            light = new double[count];
            mixing = new double[count];
            elevation_km = new double[count];
            water_depth_km = new double[count];
            ice_fraction = new double[count];
            vapor_fraction = new double[count];
        }
    }

    public static class Physics
    {
        public const string ContinentalTerrain = "continental-v1";
        public const long MaxAge = 10000000000;
        private const double EarthRadiusKm = 6371, AuKm = 149597870.7;
        private const double GmEarth = 398600.435507, GmMoon = 4902.800118, GmSun = 132712440041.27942;
        private const double InnerRadius = 2.9;
        private const double Sigma = 5.670374419e-8;

        public static PlanetConfig Copy(PlanetConfig config) => config.Clone();

        private static void Bounded(string name, double value, double low, double high)
        {
            if (!(value >= low && value <= high))
                throw new ArgumentOutOfRangeException(name, $"Expected a value in [{low}, {high}].");
        }

        private static double OuterRadius(PlanetConfig cfg)
        {
            double hillKm = cfg.orbit_au * AuKm * DetMath.Pow(GmEarth / (3 * GmSun * cfg.stellar_mass_solar), 1.0 / 3);
            return 0.49 * hillKm / EarthRadiusKm;
        }

        public static void Validate(PlanetConfig cfg)
        {
            Bounded("seed", cfg.seed, 0, int.MaxValue);
            Bounded("terrain_seed", cfg.terrain_seed, 0, int.MaxValue);
            if (cfg.terrain_profile != null && cfg.terrain_profile != ContinentalTerrain && cfg.terrain_profile != PlanetsSeaway.TerrainProfile && !PlanetsDrift.IsDrift(cfg.terrain_profile))
                throw new ArgumentException("Unknown terrain profile: " + cfg.terrain_profile);
            Bounded("bands", cfg.bands, 2, cfg.opening == null ? 32 : 64);
            Bounded("sectors", cfg.sectors, 3, cfg.opening == null ? 64 : 128);
            if (PlanetsDrift.IsDrift(cfg.terrain_profile) && cfg.sectors < 8)
                throw new ArgumentException("Plate drift requires at least eight longitude sectors.");
            if (cfg.terrain_profile == PlanetsSeaway.TerrainProfile && (cfg.sectors < 8 || cfg.sectors % 2 != 0))
                throw new ArgumentException("Seaway terrain needs an even number of longitude sectors, at least eight.");
            if (cfg.opening != null && cfg.terrain_profile != null)
                throw new ArgumentException("Choose either surveyed elevations or procedural terrain");
            cfg.opening?.Validate(cfg.bands * cfg.sectors);
            Bounded("mass_earth", cfg.mass_earth, 0.00001, 10);
            Bounded("stellar_mass_solar", cfg.stellar_mass_solar, 0.1, 3);
            Bounded("stellar_luminosity_solar", cfg.stellar_luminosity_solar, 0.01, 8);
            Bounded("orbit_au", cfg.orbit_au, 0.2, 5);
            Bounded("geological_activity", cfg.geological_activity, 0, 4);
            Bounded("water_inventory", cfg.water_inventory, 0, 10);
            Bounded("water_delivery_spread", cfg.water_delivery_spread, 0, 1.55);
            if (cfg.plate_reference_water_km.HasValue)
                Bounded("plate_reference_water_km", cfg.plate_reference_water_km.Value, 0, 10);
            Bounded("water_reserve_years", cfg.water_reserve_years, 0, 10);
            Bounded("formation_heat_k", cfg.formation_heat_k, 0, 1000);
            if (cfg.moons == null) throw new ArgumentException("moons must be a list");
            var ids = new HashSet<string>(StringComparer.Ordinal);
            double outer = OuterRadius(cfg);
            foreach (var moon in cfg.moons)
            {
                if (moon == null || string.IsNullOrWhiteSpace(moon.moon_id) || !ids.Add(moon.moon_id))
                    throw new ArgumentException("moon_id must be nonempty and unique");
                if (moon.origin != "formation" && moon.origin != "capture")
                    throw new ArgumentException("moon origin must be formation or capture");
                Bounded("arrival_year", moon.arrival_year, 0, MaxAge);
                Bounded("mass_lunar", moon.mass_lunar, 0.000001, 5);
                Bounded("drift_radii_per_myr", moon.drift_radii_per_myr, -20, 20);
                if (!(moon.orbit_radii > InnerRadius && moon.orbit_radii < outer))
                    throw new ArgumentException("A moon must arrive inside the supported orbital interval.");
            }
        }

        public static int[] Neighbors(PlanetConfig cfg, int i)
        {
            int row = i / cfg.sectors, col = i % cfg.sectors, start = row * cfg.sectors;
            var sites = new int[2 + (row > 0 ? 1 : 0) + (row + 1 < cfg.bands ? 1 : 0)];
            sites[0] = start + (col + cfg.sectors - 1) % cfg.sectors;
            sites[1] = start + (col + 1) % cfg.sectors;
            int next = 2;
            if (row > 0) sites[next++] = i - cfg.sectors;
            if (row + 1 < cfg.bands) sites[next] = i + cfg.sectors;
            return sites;
        }

        private static long? LossYear(PlanetConfig cfg, MoonConfig moon)
        {
            double speed = moon.drift_radii_per_myr;
            if (speed == 0) return null;
            double bound = speed < 0 ? InnerRadius : OuterRadius(cfg);
            double travel = moon.orbit_radii * (DetMath.Pow(bound / moon.orbit_radii, 6.5) - 1) / 6.5;
            if (Math.Abs(travel) > Math.Abs(speed) * ((MaxAge - moon.arrival_year) / 1e6)) return null;
            return moon.arrival_year + Math.Max(1L, (long)Math.Ceiling(travel / speed * 1e6));
        }

        public static IEnumerable<(long year, string kind, string moon_id)> MoonEvents(PlanetConfig cfg)
        {
            var events = new List<(long year, string kind, string moon_id)>();
            foreach (var moon in cfg.moons)
            {
                string origin = moon.origin == "formation" ? "moon_formed" : "moon_captured";
                events.Add((moon.arrival_year, origin, moon.moon_id));
                long? loss = LossYear(cfg, moon);
                if (loss.HasValue)
                    events.Add((loss.Value, moon.drift_radii_per_myr < 0 ? "moon_disrupted" : "moon_escaped", moon.moon_id));
            }
            events.Sort((left, right) =>
            {
                int byYear = left.year.CompareTo(right.year);
                if (byYear != 0) return byYear;
                int byKind = string.CompareOrdinal(left.kind, right.kind);
                return byKind == 0 ? string.CompareOrdinal(left.moon_id, right.moon_id) : byKind;
            });
            return events;
        }

        private static double PeriodDays(double distanceKm, double gm)
            => 2 * Math.PI * Math.Sqrt(DetMath.Pow(distanceKm, 3) / gm) / 86400;

        private static void SampleMoons(PlanetConfig cfg, long age, Environment env)
        {
            foreach (var moon in cfg.moons)
            {
                if (age < moon.arrival_year || age >= LossYear(cfg, moon)) continue;
                double elapsedMyr = (age - moon.arrival_year) / 1e6;
                double ratio = 1 + 6.5 * moon.drift_radii_per_myr * elapsedMyr / moon.orbit_radii;
                double radius = moon.orbit_radii * DetMath.Pow(ratio, 1 / 6.5);
                double sidereal = PeriodDays(radius * EarthRadiusKm, GmEarth + moon.mass_lunar * GmMoon);
                double synodic = 1 / (1 / sidereal - 1 / env.planet_period_days);
                env.moons.Add(new MoonState
                {
                    moon_id = moon.moon_id,
                    orbit_radii = radius,
                    sidereal_days = sidereal,
                    synodic_days = synodic,
                    spring_neap_days = synodic / 2,
                    tide_lunar = moon.mass_lunar * DetMath.Pow((384400.0 / EarthRadiusKm) / radius, 3)
                });
            }
        }

        private static double Terrain(PlanetConfig cfg, Environment env, double? formationWaterInventory,
                                     out double thermalReference)
        {
            var terrain = SurfaceTerrain.For(cfg);
            terrain.CopyTo(env);
            double film = SurfaceTerrain.SurfaceFilmKm(cfg.water_inventory);
            double level = terrain.Waterline(cfg.water_inventory);
            thermalReference = formationWaterInventory.HasValue && formationWaterInventory.Value != cfg.water_inventory
                ? terrain.Waterline(formationWaterInventory.Value) : level;
            for (int i = 0; i < env.elevation_km.Length; i++)
                env.water_depth_km[i] = film + Math.Max(0, level - env.elevation_km[i]);
            return level;
        }

        public static Environment Forcing(PlanetConfig cfg, long absoluteAgeYears, double[] cover)
            => Forcing(cfg, absoluteAgeYears, cover, null);

        public static Environment Forcing(PlanetConfig cfg, long absoluteAgeYears, double[] cover,
                                          double? formationWaterInventory)
            => Forcing(cfg, absoluteAgeYears, cover, formationWaterInventory, 0);

        /// <summary>Regional climate including an additional temperature offset in kelvins from atmospheric CO2.</summary>
        public static Environment Forcing(PlanetConfig cfg, long absoluteAgeYears, double[] cover,
                                          double? formationWaterInventory, double carbonWarming)
        {
            Bounded("age", absoluteAgeYears, 0, MaxAge);
            if (double.IsNaN(carbonWarming) || double.IsInfinity(carbonWarming))
                throw new ArgumentOutOfRangeException(nameof(carbonWarming));
            int n = cfg.bands * cfg.sectors;
            if (cover.Length != n) throw new ArgumentException("cover requires one fraction per region");
            var env = new Environment(n);
            double sea = Terrain(cfg, env, formationWaterInventory, out double thermalReference);
            double tide = SampleOrbit(cfg, absoluteAgeYears, env);
            double stellar = cfg.stellar_luminosity_solar / (cfg.orbit_au * cfg.orbit_au);
            double meanQ = 0;
            var absorbed = new double[n];
            for (int i = 0; i < n; i++)
            {
                Bounded("cover", cover[i], 0, 1);
                env.light[i] *= stellar;
                absorbed[i] = (1361.0 / 4) * env.light[i] * (0.70 + 0.09 * cover[i]);
                meanQ += absorbed[i];
            }
            meanQ /= n;
            double heat = cfg.formation_heat_k * DetMath.Exp(-absoluteAgeYears / 8e6);
            for (int i = 0; i < n; i++)
            {
                double h = env.elevation_km[i], d = env.water_depth_km[i];
                double t = TemperatureAt(absorbed[i], meanQ, cfg.opening?.greenhouse_k ?? 33, carbonWarming, heat,
                    h, thermalReference);
                SetLiquid(env, i, t, d / (0.02 + d), tide / (1 + tide), 1 + Math.Abs(h - sea) / 0.65);
            }
            return env;
        }
        internal static double SampleOrbit(PlanetConfig cfg, long age, Environment env)
        {
            env.planet_period_days = PeriodDays(cfg.orbit_au * AuKm, GmSun * cfg.stellar_mass_solar + GmEarth);
            SampleMoons(cfg, age, env);
            double tide = GmSun / GmMoon * cfg.stellar_mass_solar * DetMath.Pow(384400 / (cfg.orbit_au * AuKm), 3);
            foreach (var moon in env.moons) tide += moon.tide_lunar;
            return tide;
        }

        // The Python reference's order of additions: greenhouse, then carbon, then formation heat.
        private static double TemperatureAt(double sunlight, double mean, double greenhouse, double carbon,
                                            double heat, double elevation, double reference) =>
            DetMath.Pow((.55 * sunlight + .45 * mean) / Sigma, .25) + greenhouse + carbon + heat
                - 5.5 * Math.Max(0, elevation - reference);

        private static void SetLiquid(Environment env, int i, double t, double depthAccess, double tideFraction,
                                      double reliefFactor)
        {
            double ice = Math.Min(1, Math.Max(0, (279 - t) / 12));
            double steam = Math.Min(1, Math.Max(0, (t - 367) / 12));
            double access = depthAccess * (1 - ice - steam);
            env.temperature_k[i] = t; env.ice_fraction[i] = ice; env.vapor_fraction[i] = steam;
            env.wet[i] = access; env.mixing[i] = 1 + access * tideFraction / reliefFactor;
        }

        // With fixed water, no orbiting moons and no residual formation heat, these P012 inputs
        // are time invariant. Cover and carbon still respond at every RP2 trial midpoint.
        internal sealed class FixedForcing
        {
            private readonly Environment opening;
            private readonly double[] access, relief, incident, absorbed;
            private readonly double tideFraction, sea, greenhouse;

            internal FixedForcing(PlanetConfig config, Environment opening)
            {
                this.opening = opening;
                sea = SurfaceTerrain.For(config).Waterline(config.water_inventory);
                greenhouse = config.opening?.greenhouse_k ?? 33;
                double tide = GmSun / GmMoon * config.stellar_mass_solar * DetMath.Pow(384400 / (config.orbit_au * AuKm), 3);
                tideFraction = tide / (1 + tide);
                int n = opening.temperature_k.Length;
                access = new double[n]; relief = new double[n]; incident = new double[n]; absorbed = new double[n];
                for (int i = 0; i < n; i++)
                {
                    double depth = opening.water_depth_km[i];
                    access[i] = depth / (.02 + depth); relief[i] = 1 + Math.Abs(opening.elevation_km[i] - sea) / .65;
                    incident[i] = (1361.0 / 4) * opening.light[i];
                }
            }

            internal void Sample(double[] cover, bool hasCover, double carbonWarming, Environment env)
            {
                int n = cover.Length;
                env.planet_period_days = opening.planet_period_days;
                Array.Copy(opening.elevation_km, env.elevation_km, n);
                Array.Copy(opening.water_depth_km, env.water_depth_km, n);
                Array.Copy(opening.light, env.light, n);
                double mean = 0;
                if (hasCover)
                {
                    for (int i = 0; i < n; i++)
                    {
                        absorbed[i] = incident[i] * (.70 + .09 * cover[i]);
                        mean += absorbed[i];
                    }
                    mean /= n;
                }
                for (int i = 0; i < n; i++)
                {
                    double t = hasCover ? TemperatureAt(absorbed[i], mean, greenhouse, carbonWarming, 0, opening.elevation_km[i], sea)
                        : opening.temperature_k[i] + carbonWarming;
                    SetLiquid(env, i, t, access[i], tideFraction, relief[i]);
                }
            }
        }

    }
}
