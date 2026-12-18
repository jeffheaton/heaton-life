using System;
using System.Collections.Generic;
using System.Globalization;

namespace HeatonLife.Planet
{
    // Public field DTOs also let the host choose its own JSON implementation.
    public sealed class WorldEvent
    {
        public long year;
        public string kind = "", rule = "", subject = "";
        public int cell;
        public double? before, after;
        public double? fraction;
        public string? extinction_pressure, extinction_growth_limit, cause;
        public double? population_before, population_after;
        public double[]? impact_food_before;
        internal WorldEvent Copy()
        {
            var copy = (WorldEvent)MemberwiseClone();
            copy.impact_food_before = (double[]?)impact_food_before?.Clone();
            return copy;
        }
    }

    public sealed class Checkpoint
    {
        public string schema = "", model = "", variant = "";
        public int? lineage_cap;
        public string? spatial_policy;
        public PlanetConfig initial_config = new PlanetConfig(), config = new PlanetConfig();
        public long age_years, anchor_year, max_step_years, steps, last_dt;
        public Biosphere biosphere = new Biosphere();
        public long[] next_proposals = Array.Empty<long>(), episode_starts = Array.Empty<long>();
        public string[] rng_states = Array.Empty<string>();
        public bool[] episodes = Array.Empty<bool>();
        public long? consumer_since;
        public bool? consumers_established;
        public List<WorldEvent> events = new List<WorldEvent>();
    }

    internal sealed partial class Pcg32
    {
        internal ulong State;
        private readonly ulong increment;
        internal Pcg32(ulong seed, ulong sequence)
        {
            increment = (sequence << 1) | 1UL;
            NextWord();
            State = unchecked(State + seed);
            NextWord();
        }

        internal uint NextWord()
        {
            ulong old = State;
            State = unchecked(old * 6364136223846793005UL + increment);
            uint shifted = (uint)(((old >> 18) ^ old) >> 27);
            int rotation = (int)(old >> 59);
            return (shifted >> rotation) | (shifted << ((-rotation) & 31));
        }

        internal double Uniform() => (NextWord() + 0.5) / 4294967296.0;
        internal long Wait(long mean) => Math.Max(1L, (long)Math.Ceiling(-DetMath.Log(Uniform()) * mean));
    }

    public sealed partial class Engine
    {
        public const string Model = "0.13.0", PracticeModel = "0.12.0", EcologyModel = "0.11.0", CarbonModel = "0.10.0", NutritionModel = "0.9.0", SpeciesModel = "0.8.0", SphereModel = "0.7.0", DispersalModel = "0.6.0", TerrainModel = "0.5.0", FeedingModel = "0.4.0", CultureModel = "0.3.0", PreviousModel = "0.2.0", LegacyModel = "0.1.0", Schema = "heaton-planet/1";
        internal static bool HasCalibratedCarbon(string model) => model == Model;
        public static bool HasPractices(string model) => HasCalibratedCarbon(model) || model == PracticeModel;
        internal static bool HasEcology(string model) => HasPractices(model) || model == EcologyModel;
        internal static bool HasNativeCarbon(string model) => HasEcology(model) || model == CarbonModel;
        public static bool HasCityNutrition(string model) => HasNativeCarbon(model) || model == NutritionModel;
        public static bool HasSpecies(string model) => HasCityNutrition(model) || model == SpeciesModel;
        internal static bool HasSphere(string model) => HasSpecies(model) || model == SphereModel;
        internal static bool HasLinearDispersal(string model) => model == DispersalModel || HasSphere(model);
        internal static bool HasTerrainReference(string model) => model == TerrainModel || HasLinearDispersal(model);
        internal static bool HasFeeding(string model) => model == FeedingModel || HasTerrainReference(model);
        internal static bool HasCulture(string model) => model == CultureModel || HasFeeding(model);
        /// <summary>Common modeled atmospheric concentration at a new or upgraded world's opening climate.</summary>
        public const double ReferenceCo2Ppm = CarbonCycle.ReferencePpm;
        public const long MaxYear = 10_000_000_000L;
        private static readonly long[] Means = { 12000000, 1000000 };
        private static readonly long[] Durations = { 2000000, 5000000 };
        private static readonly string[] EpisodeNames = { "biosphere", "civilization" };
        private PlanetConfig initial, config;
        private Biosphere bio;
        private readonly List<(long year, string kind, string moon_id)> moons;
        private readonly Pcg32[] streams;
        private long[] next = new long[2], since = { -1, -1 };
        private bool[] episodes = new bool[2];
        private long consumerSince = -1;
        private bool consumersEstablished;
        private List<WorldEvent> events = new List<WorldEvent>();
        private long anchor, lastDt;
        /// <summary>Earliest replayable age of this world, in years since planetary formation.</summary>
        public long OpeningYear => initial.opening?.age_years ?? 0;
        public long AgeYears { get; private set; }
        public long Steps { get; private set; }
        public long MaxStepYears { get; }
        public string Variant { get; }
        public string ModelVersion { get; private set; }
        public int LineageCap { get; }
        public string SpatialPolicy { get; }
        public bool HasCarbonCycle => bio.atmospheric_co2_ppm.HasValue;
        public PlanetConfig Config => Physics.Copy(config);
        public Biosphere Biosphere => Dynamics.Copy(View());
        public Environment Environment => EnvironmentAt(View(), AgeYears);
        public IReadOnlyList<WorldEvent> Events => events.ConvertAll(e => e.Copy()).AsReadOnly();

        public Engine(PlanetConfig config, long? maxStepYears = null, string variant = "baseline",
                      string model = Model, int? lineageCap = null, string? spatialPolicy = null)
        {
            Physics.Validate(config);
            bool newVariant = variant == "no_exchange" || variant == "two_uses" || variant == "two_uses_no_exchange";
            if (variant != "baseline" && variant != "no_cover" && variant != "no_learning" &&
                !(HasFeeding(model) && newVariant) && !(HasPractices(model) && variant == "without_foraging"))
                throw new ArgumentException("Unknown model variant", nameof(variant));
            if (!HasCulture(model) && model != PreviousModel && model != LegacyModel)
                throw new ArgumentException("Unknown model version", nameof(model));
            if (config.opening != null && !HasSphere(model))
                throw new ArgumentException("Regional openings require the spherical model", nameof(model));
            ModelVersion = model;
            LineageCap = lineageCap ?? (model == LegacyModel ? 12 : HasSpecies(model) ? 128 : 0);
            SpatialPolicy = spatialPolicy ?? (model == LegacyModel ? "legacy" : "geographic");
            if (LineageCap < 0)
                throw new ArgumentOutOfRangeException(nameof(lineageCap));
            if (SpatialPolicy != "geographic" && SpatialPolicy != "legacy")
                throw new ArgumentException("Unknown spatial policy", nameof(spatialPolicy));
            if (model == LegacyModel && (LineageCap != 12 || SpatialPolicy != "legacy"))
                throw new ArgumentException("Model 0.1.0 uses lineage cap 12 and legacy spatial sampling");
            this.config = Physics.Copy(config);
            initial = Physics.Copy(config);
            if (!HasSpecies(model) && initial.opening != null)
            {
                initial.opening.species = null;
                this.config.opening!.species = null;
            }
            int cells = config.bands * config.sectors;
            MaxStepYears = maxStepYears ?? (model != LegacyModel && cells > 256 ? 64_000_000L / cells : 1_000_000L);
            if (MaxStepYears < 1 || MaxStepYears > MaxYear)
                throw new ArgumentOutOfRangeException(nameof(maxStepYears));
            Variant = variant;
            bio = Dynamics.Initial(this.config, model);
            streams = new[] { new Pcg32((ulong)config.seed, 31), new Pcg32((ulong)config.seed, 32) };
            anchor = AgeYears = OpeningYear;
            for (int i = 0; i < 2; i++) next[i] = anchor + streams[i].Wait(Means[i]);
            moons = new List<(long, string, string)>(Physics.MoonEvents(this.config));
            RecordMoons();
            if (initial.opening != null)
            {
                initial.opening.Populate(bio);
                if (HasSpecies(model)) SpeciesEcology.Populate(initial, bio, EnvironmentAt(bio, OpeningYear));
                if (LineageCap > 0 && bio.lineages.Count > LineageCap)
                    throw new ArgumentException("Opening communities exceed the lineage cap");
                Record("regional_survey", "INIT");
                since[0] = anchor - initial.opening.biosphere_duration_years;
                Observe();
            }
        }

        private Environment EnvironmentAt(Biosphere state, long year)
        {
            var cover = Variant == "no_cover" ? new double[config.bands * config.sectors] : Dynamics.Cover(state);
            double? formationWater = HasTerrainReference(ModelVersion) ? initial.water_inventory : (double?)null;
            double carbon = CarbonCycle.Warming(state.atmospheric_co2_ppm);
            if (!InImpactWinter(year)) return Physics.Forcing(config, year, cover, formationWater, carbon);
            ImpactForcing(year, out double light, out double cooling);
            var environment = Physics.Forcing(config, year, cover, formationWater, carbon - cooling);
            for (int i = 0; i < environment.light.Length; i++) environment.light[i] *= light;
            return environment;
        }

        private void Flow(Biosphere state, long start, long end, Dictionary<int, ExtinctionBudget>? extinctions = null,
                          bool recordPractice = true, HashSet<int>? impactCutoffs = null)
        {
            if (end <= start) return;
            var env = EnvironmentAt(state, start + (end - start) / 2);
            if (InImpactWinter(start)) ApplyImpactWinter(state, env, start, end, impactCutoffs);
            Dynamics.Evolve(config, state, env, end - start,
                                Variant, exactGeology: HasTerrainReference(ModelVersion), linearDispersal: HasLinearDispersal(ModelVersion),
                                sphericalDispersal: HasSphere(ModelVersion), extinctions: extinctions, ecology: HasEcology(ModelVersion),
                                practices: HasPractices(ModelVersion), endYear: end, recordPractice: recordPractice);
            if (state.prey_composition != null) CityFood.AccountInterval(state, end - start);
            if (state.atmospheric_co2_ppm.HasValue)
                state.atmospheric_co2_ppm = CarbonCycle.NextConcentration(config, env, state.atmospheric_co2_ppm.Value,
                    end - start, HasCalibratedCarbon(ModelVersion));
        }

        private Biosphere View()
        {
            if (AgeYears == anchor) return bio;
            var result = Dynamics.Copy(bio);
            Flow(result, anchor, AgeYears, recordPractice: false);
            return result;
        }

        private long NextBoundary()
        {
            long cap = Dynamics.Active(bio) ? 250000 : 1000000;
            long end = Math.Min(anchor + Math.Min(MaxStepYears, cap), Math.Min(next[0], next[1]));
            foreach (var moon in moons)
                if (moon.year > anchor && moon.year < end) end = moon.year;
            if (InImpactWinter(anchor)) end = Math.Min(end, anchor + 1);
            return bio.civilizations == null ? end : SpeciesSocieties.NextBoundary(config, bio, anchor, end);
        }

        private WorldEvent Record(string kind, string rule, int cell = -1, string subject = "",
                            double? before = null, double? after = null, double? fraction = null)
        {
            var entry = new WorldEvent
            {
                year = anchor,
                kind = kind,
                rule = rule,
                cell = cell,
                subject = subject,
                before = before,
                after = after,
                fraction = fraction
            };
            events.Add(entry);
            return entry;
        }

        private void RecordMoons()
        {
            foreach (var moon in moons)
                if (moon.year == anchor) Record(moon.kind, "R01", subject: moon.moon_id);
        }

        private void Observe()
        {
            var m = Dynamics.Metrics(bio);
            for (int i = 0; i < 2; i++)
            {
                bool condition = i == 0 ? m["biomass"] >= 0.002 && m["occupied_fraction"] >= 0.1
                                        : m["built_fraction"] >= 0.2;
                if (condition && since[i] < 0) since[i] = anchor;
                if (!condition) since[i] = -1;
                bool attained = condition && anchor - since[i] >= Durations[i];
                if (attained != episodes[i])
                    Record(EpisodeNames[i] + (attained ? "_established" : "_lost"), "OBS",
                           after: m[i == 0 ? "biomass" : "built_fraction"]);
                episodes[i] = attained;
            }
            if (HasFeeding(ModelVersion))
            {
                double share = RecentGrazingShare(bio);
                bool condition = share >= 0.20 && m["biomass"] >= 0.002;
                if (condition && consumerSince < 0) consumerSince = anchor;
                if (!condition) consumerSince = -1;
                bool attained = condition && anchor - consumerSince >= 2_000_000;
                if (attained != consumersEstablished)
                    Record(attained ? "consumers_established" : "consumers_lost", "OBS", after: share);
                consumersEstablished = attained;
            }
        }

        private static double RecentGrazingShare(Biosphere state)
        {
            double grazing = PlanetMath.Sum(state.grazing_flux!);
            double total = PlanetMath.Sum(state.primary_flux) + grazing;
            return total > 0 ? grazing / total : 0;
        }

        private void Accept(long end, bool scheduled = true)
        {
            var live = bio.lineages.FindAll(l => !l.extinct);
            lastDt = end - anchor;
            var extinctions = HasSphere(ModelVersion) ? new Dictionary<int, ExtinctionBudget>() : null;
            var impactCutoffs = InImpactWinter(anchor) ? new HashSet<int>() : null;
            Flow(bio, anchor, end, extinctions, impactCutoffs: impactCutoffs);
            anchor = AgeYears = end;
            Steps++;
            foreach (var lineage in live)
                if (lineage.extinct)
                {
                    var entry = Record("lineage_extinct", "R06", subject: lineage.id.ToString(CultureInfo.InvariantCulture));
                    if (extinctions != null && extinctions.TryGetValue(lineage.id, out var budget))
                        budget.Describe(entry);
                    if (impactCutoffs?.Contains(lineage.id) == true) entry.cause = "impact_winter";
                }
            if (scheduled)
            {
                RecordMoons();
                for (int i = 0; i < 2; i++)
                {
                    if (next[i] != end) continue;
                    var stream = streams[i];
                    int cell = SpatialPolicy == "legacy"
                        ? (int)(stream.Uniform() * (config.bands * config.sectors))
                        : Spatial.ProposalCell(stream.NextWord(), config.bands, config.sectors);
                    var draws = new double[4];
                    for (int j = 0; j < draws.Length; j++) draws[j] = stream.Uniform();
                    string result = Dynamics.Proposal(config, bio, EnvironmentAt(bio, end), cell,
                                                       i == 0 ? "origin" : "mutation", draws, end, LineageCap, ecology: HasEcology(ModelVersion));
                    if (!string.IsNullOrEmpty(result))
                    {
                        var lineage = bio.lineages[bio.lineages.Count - 1];
                        Record(result, i == 0 ? "R03" : "R06", cell, lineage.id.ToString(CultureInfo.InvariantCulture),
                               lineage.parent_id, lineage.biomass[cell]);
                        if (lineage.species != null && lineage.species.intelligent_year == end)
                            Record("species_intelligent", "SP", cell, lineage.id.ToString(CultureInfo.InvariantCulture));
                    }
                    next[i] += stream.Wait(Means[i]);
                }
            }
            if (bio.civilizations != null) SpeciesSocieties.Observe(config, bio, anchor, (kind, id, cell, cause) =>
                Record(kind, "SP", cell, id.ToString(CultureInfo.InvariantCulture)).cause = cause, ecology: HasEcology(ModelVersion));
            Observe();
        }

        public string AdvanceTo(long year, long maxSteps = long.MaxValue, Func<string?>? shouldStop = null,
                                Action<Engine>? onStep = null, string? stopEvent = null)
        {
            if (year < AgeYears || year > MaxYear || maxSteps < 0) throw new ArgumentOutOfRangeException();
            long initialSteps = Steps;
            while (AgeYears < year)
            {
                string? reason = shouldStop?.Invoke();
                if (!string.IsNullOrEmpty(reason)) return reason;
                long boundary = NextBoundary();
                if (boundary > year) { AgeYears = year; break; }
                if (Steps - initialSteps >= maxSteps) return "step_budget";
                int oldCount = events.Count;
                Accept(boundary);
                onStep?.Invoke(this);
                if (stopEvent != null && events.FindIndex(oldCount, e => e.kind == stopEvent) >= 0)
                    return "milestone";
            }
            return "horizon";
        }

        public string AdvanceBy(long years)
        {
            if (years < 0 || years > MaxYear - AgeYears) throw new ArgumentOutOfRangeException(nameof(years));
            return AdvanceTo(AgeYears + years);
        }

        // Replay external choices in their original order. Observations, proposals, and random
        // draws are regenerated from formation, including when the target is between boundaries.
        public Engine RewindTo(long year, bool beforeActions = false, Func<string?>? shouldStop = null)
        {
            if (year < OpeningYear || year > AgeYears) throw new ArgumentOutOfRangeException(nameof(year));
            return ReplayTo(year, beforeActions, shouldStop);
        }

        private Engine ReplayTo(long year, bool beforeActions, Func<string?>? shouldStop, WorldEvent? omit = null)
        {
            var originalModel = events.Exists(e => e.kind == "nutrition_upgrade" && e.rule == "MODEL") ? SpeciesModel : ModelVersion;
            var replay = new Engine(initial, MaxStepYears, Variant, originalModel, LineageCap, SpatialPolicy);
            void Advance(long target)
            {
                string reason = replay.AdvanceTo(target, shouldStop: shouldStop);
                if (reason != "horizon") throw new OperationCanceledException(reason);
            }
            foreach (var action in events)
            {
                if (action == omit) continue;
                if (action.kind == "carbon_cycle_enabled" && action.rule == "MODEL" && action.year <= year)
                {
                    Advance(action.year);
                    replay.EnableCarbonCycle();
                    continue;
                }
                if (action.kind == "nutrition_upgrade" && action.rule == "MODEL" && action.year <= year)
                {
                    Advance(action.year);
                    replay.EnableCityNutrition();
                    continue;
                }
                if (action.rule == "EXT" && action.kind != "intervention" &&
                    action.kind != "geological_pulse" && action.kind != "regional_pulse" && action.kind != "chicxulub_impact")
                    throw new ArgumentException("Unknown external action in replay history");
                if (action.rule != "EXT" || action.year > year || (beforeActions && action.year == year)) continue;
                Advance(action.year);
                switch (action.kind)
                {
                    case "intervention" when action.after.HasValue:
                        replay.Intervene(action.subject, action.after.Value);
                        break;
                    case "geological_pulse" when action.fraction.HasValue:
                        replay.GeologicalPulse(action.cell, action.fraction.Value);
                        break;
                    case "regional_pulse" when action.fraction.HasValue:
                        replay.RegionalPulse(action.cell, action.fraction.Value);
                        break;
                    case "chicxulub_impact":
                        replay.ChicxulubImpact(action.cell);
                        break;
                    default: throw new ArgumentException("Invalid external action in replay history");
                }
            }
            Advance(year);
            return replay;
        }

        /// <summary>Continue a species-model save with measured city food, keeping its earlier history replayable.</summary>
        public Engine WithCityNutrition()
        {
            var copy = Fork();
            if (!HasCityNutrition(copy.ModelVersion)) copy.EnableCityNutrition();
            return copy;
        }

        private void EnableCityNutrition()
        {
            if (ModelVersion != SpeciesModel) throw new InvalidOperationException("Food records require a species-model world.");
            if (AgeYears > anchor) Accept(AgeYears, false);
            ModelVersion = NutritionModel;
            CityNutrition.Initialize(bio);
            Record("nutrition_upgrade", "MODEL");
        }

        /// <summary>Start the carbon cycle at the displayed age while preserving the world's prior climate and rules.</summary>
        public Engine WithCarbonCycle()
        {
            var copy = Fork();
            if (!copy.HasCarbonCycle) copy.EnableCarbonCycle();
            return copy;
        }

        private void EnableCarbonCycle()
        {
            if (AgeYears > anchor) Accept(AgeYears, false);
            bio.atmospheric_co2_ppm = CarbonCycle.ReferencePpm;
            Record("carbon_cycle_enabled", "MODEL");
        }

        public (long years, string reason) SuggestTurn()
        {
            var state = View();
            long years = 10000000;
            string reason = "geology";
            if (Dynamics.Active(state))
            {
                bool built = Dynamics.Metrics(state)["built_fraction"] > 0;
                years = built ? 10000 : 250000;
                reason = built ? "construction" : "ecology";
            }
            foreach (var moon in moons)
                if (moon.year > AgeYears && moon.year < AgeYears + years)
                { years = moon.year - AgeYears; reason = "moon_boundary"; }
            return (Math.Min(years, MaxYear - AgeYears), reason);
        }

        public void Intervene(string control, double value)
        {
            var candidate = Physics.Copy(config);
            double before;
            switch (control)
            {
                case "stellar_luminosity_solar": before = config.stellar_luminosity_solar; candidate.stellar_luminosity_solar = value; break;
                case "water_inventory": before = config.water_inventory; candidate.water_inventory = value; break;
                case "geological_activity": before = config.geological_activity; candidate.geological_activity = value; break;
                default: throw new ArgumentException("Unknown control", nameof(control));
            }
            Physics.Validate(candidate);
            if (ModelVersion != LegacyModel && before == value) return;
            if (AgeYears > anchor) Accept(AgeYears, false);
            config = candidate;
            Record("intervention", "EXT", subject: control, before: before, after: value);
        }

        public void GeologicalPulse(int cell, double fraction)
        {
            if (!HasCulture(ModelVersion))
                throw new ArgumentException("A regional geological pulse requires model 0.3.0 or later");
            if (cell < 0 || cell >= bio.rock.Length) throw new ArgumentOutOfRangeException(nameof(cell));
            if (!(fraction >= 0 && fraction <= 1)) throw new ArgumentOutOfRangeException(nameof(fraction));
            if (fraction == 0) return;
            double before = View().rock[cell], after = before - before * fraction;
            if (after >= before) return;
            if (AgeYears > anchor) Accept(AgeYears, false);
            bio.rock[cell] = after;
            bio.resource[cell] += before - after;
            Record("geological_pulse", "EXT", cell, "rock_to_resource", before, after, fraction);
        }

        public Dictionary<string, double> Metrics()
        {
            var state = View();
            var env = EnvironmentAt(state, AgeYears);
            var m = Dynamics.Metrics(state);
            if (HasCulture(ModelVersion))
            {
                double mass = 0, mobility = 0, learning = 0, built = 0, squaredBuilt = 0;
                foreach (var lin in state.lineages)
                {
                    double biomass = PlanetMath.Sum(lin.biomass);
                    mass += biomass;
                    mobility += biomass * lin.mobility!.Value;
                    learning += biomass * lin.learning!.Value;
                    double legacy = PlanetMath.Sum(lin.standing_built!) + PlanetMath.Sum(lin.buried_built!);
                    built += legacy;
                    squaredBuilt += legacy * legacy;
                }
                m["mobility_mean"] = mass > 0 ? mobility / mass : 0;
                m["learning_mean"] = mass > 0 ? learning / mass : 0;
                m["knowledge_copied"] = PlanetMath.Sum(state.knowledge_received!) / state.knowledge.Length;
                m["builder_effective_diversity"] = squaredBuilt > 0 ? built * built / squaredBuilt : 0;
            }
            if (HasFeeding(ModelVersion))
            {
                int n = state.resource.Length;
                double primary = 0, grazing = 0;
                foreach (var lineage in state.lineages)
                {
                    primary += PlanetMath.Sum(lineage.primary_intake!);
                    grazing += PlanetMath.Sum(lineage.grazing_intake!);
                }
                m["primary_intake"] = primary / n;
                m["grazing_intake"] = grazing / n;
                m["realized_grazing_share"] = primary + grazing > 0 ? grazing / (primary + grazing) : 0;
                m["recent_grazing_share"] = RecentGrazingShare(state);
                double processing = 0;
                var communication = state.communication_works!;
                for (int i = 0; i < n; i++) processing += state.infrastructure[i] - communication[i];
                m["communication_works"] = PlanetMath.Sum(communication) / n;
                m["processing_works"] = processing / n;
                m["consumers_established"] = consumersEstablished ? 1 : 0;
                if (HasTerrainReference(ModelVersion)) m["sustained_grazing"] = m["consumers_established"];
            }
            if (state.civilizations != null)
            {
                int intelligent = 0;
                double population = 0;
                foreach (var lin in state.lineages)
                    if (!lin.extinct && lin.species!.intelligent_year >= 0)
                    { intelligent++; population += PlanetMath.Sum(lin.species.population!); }
                m["intelligent_population"] = population;
                m["intelligent_species"] = intelligent;
                m["active_civilizations"] = state.civilizations.FindAll(c => c.collapse_year < 0).Count;
            }
            m["age_years"] = AgeYears;
            m["steps"] = Steps;
            m["last_dt_years"] = lastDt;
            double minimum = env.temperature_k[0], maximum = minimum;
            foreach (double temperature in env.temperature_k)
            {
                minimum = Math.Min(minimum, temperature);
                maximum = Math.Max(maximum, temperature);
            }
            m["temperature_min_k"] = minimum;
            m["temperature_max_k"] = maximum;
            m["temperature_mean_k"] = PlanetMath.Sum(env.temperature_k) / env.temperature_k.Length;
            m["mean_liquid_access"] = PlanetMath.Sum(env.wet) / env.wet.Length;
            if (state.atmospheric_co2_ppm.HasValue)
            {
                double ppm = state.atmospheric_co2_ppm.Value;
                m["atmospheric_co2_ppm"] = ppm;
                m["volcanic_co2_ppm_per_myr"] = CarbonCycle.Outgassing(config);
                m["weathering_co2_ppm_per_myr"] = CarbonCycle.Weathering(config, env, ppm, HasCalibratedCarbon(ModelVersion));
                m["co2_warming_k"] = CarbonCycle.Warming(ppm);
                m["mean_ice_fraction"] = PlanetMath.Sum(env.ice_fraction) / env.ice_fraction.Length;
                double landFilm = Math.Min(.005, .1 * config.water_inventory) + 1e-7;
                double oceanIce = 0;
                int oceanRegions = 0;
                for (int i = 0; i < env.ice_fraction.Length; i++)
                {
                    if (env.water_depth_km[i] <= landFilm) continue;
                    oceanIce += env.ice_fraction[i];
                    oceanRegions++;
                }
                if (oceanRegions > 0) m["mean_ocean_ice_fraction"] = oceanIce / oceanRegions;
            }
            m["biosphere_established"] = episodes[0] ? 1 : 0;
            m["civilization_established"] = episodes[1] ? 1 : 0;
            return m;
        }

        public Checkpoint Snapshot() => new Checkpoint
        {
            schema = Schema,
            model = ModelVersion,
            variant = Variant,
            initial_config = Physics.Copy(initial),
            lineage_cap = ModelVersion == LegacyModel ? (int?)null : LineageCap,
            spatial_policy = ModelVersion == LegacyModel ? null : SpatialPolicy,
            config = Config,
            age_years = AgeYears,
            anchor_year = anchor,
            max_step_years = MaxStepYears,
            steps = Steps,
            last_dt = lastDt,
            biosphere = Dynamics.Copy(bio),
            next_proposals = (long[])next.Clone(),
            episode_starts = (long[])since.Clone(),
            episodes = (bool[])episodes.Clone(),
            events = events.ConvertAll(item => item.Copy()),
            consumer_since = HasFeeding(ModelVersion) ? consumerSince : (long?)null,
            consumers_established = HasFeeding(ModelVersion) ? consumersEstablished : (bool?)null,
            rng_states = Array.ConvertAll(streams, s => s.State.ToString("x16", CultureInfo.InvariantCulture))
        };

        private static bool HexState(string value)
        {
            foreach (char c in value) if (!Uri.IsHexDigit(c)) return false;
            return true;
        }

        public static Engine Restore(Checkpoint data)
        {
            if (data == null) throw new ArgumentNullException(nameof(data));
            if ((!HasCulture(data.model) && data.model != PreviousModel && data.model != LegacyModel) || data.schema != Schema)
                throw new ArgumentException("Unsupported model or checkpoint schema");
            if (data.model != LegacyModel && (!data.lineage_cap.HasValue || data.spatial_policy == null))
                throw new ArgumentException("Checkpoint requires an explicit lineage cap and spatial policy");
            if (data.initial_config.terrain_profile != data.config.terrain_profile)
                throw new ArgumentException("Terrain profile must match the formation configuration");
            if (!RegionalOpening.Same(data.initial_config.opening, data.config.opening)
                || (data.initial_config.opening != null && (data.initial_config.bands != data.config.bands
                    || data.initial_config.sectors != data.config.sectors)))
                throw new ArgumentException("The initial regional survey must match in both configurations");
            Physics.Validate(data.config);
            var e = new Engine(data.initial_config, data.max_step_years, data.variant, data.model, data.lineage_cap, data.spatial_policy);
            if (data.anchor_year < e.OpeningYear || data.age_years < data.anchor_year || data.age_years > MaxYear
                || data.steps < 0 || data.last_dt < 0 || data.last_dt > data.anchor_year
                || data.next_proposals.Length != 2 || data.episode_starts.Length != 2
                || data.episodes.Length != 2 || data.rng_states.Length != 2)
                throw new ArgumentException("Invalid checkpoint clock");
            e.config = Physics.Copy(data.config);
            e.anchor = data.anchor_year;
            e.AgeYears = data.age_years;
            e.Steps = data.steps;
            e.lastDt = data.last_dt;
            if (HasFeeding(data.model))
            {
                if (!data.consumer_since.HasValue || !data.consumers_established.HasValue ||
                    data.consumer_since < -1 || data.consumer_since > e.anchor ||
                    data.consumers_established.Value != (data.consumer_since >= 0 &&
                        e.anchor - data.consumer_since.Value >= 2_000_000))
                    throw new ArgumentException("Invalid consumer observation in checkpoint");
                e.consumerSince = data.consumer_since.Value;
                e.consumersEstablished = data.consumers_established.Value;
            }
            else if (data.consumer_since.HasValue || data.consumers_established.HasValue)
                throw new ArgumentException("Consumer observations require model 0.4.0");
            CheckpointValidation.Validate(data.config, data.biosphere, data.anchor_year, e.LineageCap, data.model, data.variant);
            e.bio = Dynamics.Copy(data.biosphere);
            e.next = (long[])data.next_proposals.Clone();
            e.since = (long[])data.episode_starts.Clone();
            e.episodes = (bool[])data.episodes.Clone();
            if (data.events == null) throw new ArgumentException("Checkpoint requires an event history.");
            long previousEventYear = e.OpeningYear;
            bool upgraded = false, carbonEnabled = false;
            foreach (var item in data.events)
            {
                if (item == null || item.year < previousEventYear || item.year > data.age_years)
                    throw new ArgumentException("Event years must be ordered between formation and the displayed date.");
                if (item.kind == "nutrition_upgrade" || item.kind == "carbon_cycle_enabled" || item.rule == "MODEL")
                {
                    if (item.rule != "MODEL" || item.year > e.anchor)
                        throw new ArgumentException("Invalid model transition.");
                    if (item.kind == "nutrition_upgrade" && !upgraded && e.ModelVersion == NutritionModel)
                        upgraded = true;
                    else if (item.kind == "carbon_cycle_enabled" && !carbonEnabled && !HasNativeCarbon(e.ModelVersion))
                        carbonEnabled = true;
                    else throw new ArgumentException("Invalid or duplicate model transition.");
                }
                previousEventYear = item.year;
            }
            if (e.HasCarbonCycle != (carbonEnabled || HasNativeCarbon(e.ModelVersion)))
                throw new ArgumentException("Atmospheric carbon state must match this world's model history.");
            e.events = data.events.ConvertAll(item => item.Copy());
            e.RestoreImpacts();
            for (int i = 0; i < 2; i++)
            {
                string word = data.rng_states[i];
                if (word == null || word.Length != 16 || !HexState(word))
                    throw new ArgumentException("Invalid PCG32 state");
                if (e.since[i] < -1 || e.since[i] > e.anchor || (e.episodes[i] && e.since[i] < 0))
                    throw new ArgumentException("Invalid episode state");
                e.streams[i].State = ulong.Parse(data.rng_states[i], NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            }
            if (Math.Min(e.next[0], e.next[1]) <= e.anchor || e.AgeYears >= e.NextBoundary())
                throw new ArgumentException("Checkpoint crosses a pending boundary");
            return e;
        }
    }
}
