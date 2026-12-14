using System;
using System.Collections.Generic;
using System.IO;

namespace HeatonLife.Planet
{
    /// <summary>Portable, UTF-8 JSON for the versioned heaton-planet/1 scientific checkpoint.</summary>
    /// <remarks>Streams belong to the caller. Wrap one in GZipStream for compressed saves.
    /// A save captures the accepted step and the displayed year, including scheduled random events.
    /// Call on the owning simulation thread. A detached checkpoint can be written on another thread.</remarks>
    public static class PlanetPersistence
    {
        internal static readonly PlanetJsonType<string> Text = new(r => r.String(), (w, v) => w.String(v));
        internal static readonly PlanetJsonType<long> Long = new(r => r.Integer(), (w, v) => w.Integer(v));
        internal static readonly PlanetJsonType<int> Int = new(r => checked((int)r.Integer()), (w, v) => w.Integer(v));
        private static readonly PlanetJsonType<bool> Bool = new(r => r.Boolean(), (w, v) => w.Token(v ? "true" : "false"));
        private static readonly PlanetJsonType<double> Real = new(r => r.Real(), (w, v) => w.Real(v));

        private static PlanetJsonType<T?> Optional<T>(PlanetJsonType<T> type) where T : struct =>
            new(r => r.Null() ? (T?)null : type.Read(r), (w, v) =>
            {
                if (v.HasValue) type.Write(w, v.Value);
                else w.Token("null");
            });

        private static PlanetJsonType<T?> OptionalReference<T>(PlanetJsonType<T> type) where T : class =>
            new(r => r.Null() ? null : type.Read(r), (w, v) =>
            {
                if (v == null) w.Token("null");
                else type.Write(w, v);
            });

        private static void WriteSequence<T>(PlanetJsonWriter output, IReadOnlyList<T> values, PlanetJsonType<T> type)
        {
            output.Character('[');
            for (int i = 0; i < values.Count; i++)
            {
                if (i != 0) output.Character(',');
                type.Write(output, values[i]);
            }
            output.Character(']');
        }

        private static PlanetJsonType<T[]> ArrayOf<T>(PlanetJsonType<T> type) =>
            new(reader => reader.List(type.Read).ToArray(), (writer, array) => WriteSequence(writer, array, type));

        private static PlanetJsonType<List<T>> ListOf<T>(PlanetJsonType<T> type) =>
            new(reader => reader.List(type.Read), (writer, list) => WriteSequence(writer, list, type));

        private static readonly PlanetJsonType<double[]> Reals = new(
            r => r.List(Real.Read).ToArray(),
            (writer, values) =>
            {
                writer.Character('[');
                for (int i = 0; i < values.Length; i++)
                {
                    if (i != 0) writer.Character(',');
                    writer.Real(values[i]);
                }
                writer.Character(']');
            });
        private static readonly PlanetJsonType<double[]?> MaybeReals = OptionalReference(Reals);
        private static readonly PlanetJsonType<string?> MaybeText = OptionalReference(Text);
        private static readonly PlanetJsonType<double?> MaybeReal = Optional(Real);
        private static readonly PlanetJsonType<int?> MaybeInt = Optional(Int);
        private static readonly PlanetJsonType<bool?> MaybeBool = Optional(Bool);
        private static readonly PlanetJsonType<long?> MaybeLong = Optional(Long);
        private static readonly PlanetJsonType<long[]> Longs = ArrayOf(Long);
        private static readonly PlanetJsonType<bool[]> Bools = ArrayOf(Bool);
        private static readonly PlanetJsonType<string[]> Strings = ArrayOf(Text);
        private static readonly PlanetJsonType<List<MoonConfig>> Moons = ListOf(BuildMoonConfig());
        private static readonly PlanetJsonType<int[]> Ints = ArrayOf(Int);
        private static readonly PlanetJsonType<SpeciesTemplate[]?> Templates = OptionalReference(ArrayOf(BuildSpeciesTemplate()));
        private static readonly PlanetJsonType<ForagingPractice?> Foraging = OptionalReference(BuildForagingPractice());
        private static readonly PlanetJsonType<SpeciesRecord?> Species = OptionalReference(BuildSpeciesRecord());
        private static readonly PlanetJsonType<List<Civilization>?> Societies = OptionalReference(ListOf(BuildCivilization()));
        internal static readonly PlanetJsonType<PlanetConfig> Config = BuildPlanetConfig();
        private static readonly PlanetJsonType<List<Lineage>> Lineages = ListOf(BuildLineage());
        private static readonly PlanetJsonType<Biosphere> Bio = BuildBiosphere();
        private static readonly PlanetJsonType<List<WorldEvent>> Events = ListOf(BuildWorldEvent());
        private static readonly PlanetJsonType<Checkpoint> Saved = BuildCheckpoint();

        /// <summary>Write the complete state of the displayed planet, without closing the stream.</summary>
        public static void Save(Engine world, Stream output)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            WriteCheckpoint(world.Snapshot(), output);
        }

        /// <summary>Read a complete world and validate the checkpoint using the recorded model version.</summary>
        public static Engine Load(Stream input) => Engine.Restore(ReadCheckpoint(input));

        /// <summary>Write an already detached snapshot. Its caller controls compression and file publication.</summary>
        public static void WriteCheckpoint(Checkpoint checkpoint, Stream output)
        {
            if (checkpoint == null) throw new ArgumentNullException(nameof(checkpoint));
            using var writer = new PlanetJsonWriter(output);
            Saved.Write(writer, checkpoint);
        }

        /// <summary>Read structured checkpoint data. Engine.Restore additionally checks model invariants.</summary>
        public static Checkpoint ReadCheckpoint(Stream input)
        {
            var reader = new PlanetJsonReader(input);
            var result = Saved.Read(reader);
            reader.End();
            return result;
        }

        /// <summary>Read formation parameters; absent config fields take the published physical defaults.</summary>
        public static PlanetConfig ReadConfig(Stream input)
        {
            var reader = new PlanetJsonReader(input);
            var result = Config.Read(reader);
            reader.End();
            Physics.Validate(result);
            return result;
        }

        private static PlanetJsonType<MoonConfig> BuildMoonConfig()
        {
            var fields = new PlanetJsonRecord<MoonConfig>();
            fields.Field("moon_id", Text, x => x.moon_id, (x, v) => x.moon_id = v, requiredField: false);
            fields.Field("origin", Text, x => x.origin, (x, v) => x.origin = v, requiredField: false);
            fields.Field("arrival_year", Long, x => x.arrival_year, (x, v) => x.arrival_year = v, requiredField: false);
            fields.Field("mass_lunar", Real, x => x.mass_lunar, (x, v) => x.mass_lunar = v, requiredField: false);
            fields.Field("orbit_radii", Real, x => x.orbit_radii, (x, v) => x.orbit_radii = v, requiredField: false);
            fields.Field("drift_radii_per_myr", Real, x => x.drift_radii_per_myr, (x, v) => x.drift_radii_per_myr = v, requiredField: false);
            return fields.Type;
        }

        private static PlanetJsonType<SurveyedCivicPopulation> BuildCivicCount()
        {
            var fields = new PlanetJsonRecord<SurveyedCivicPopulation>();
            fields.Field("region", Int, x => x.region, (x, v) => x.region = v);
            fields.Field("society", Int, x => x.society, (x, v) => x.society = v);
            fields.Field("individuals", Long, x => x.individuals, (x, v) => x.individuals = v);
            return fields.Type;
        }

        private static PlanetJsonType<SpeciesTemplate> BuildSpeciesTemplate()
        {
            var fields = new PlanetJsonRecord<SpeciesTemplate>();
            fields.Field("name", Text, x => x.name, (x, v) => x.name = v);
            fields.Field("group", Text, x => x.group, (x, v) => x.group = v);
            fields.Field("stock", Text, x => x.stock, (x, v) => x.stock = v);
            fields.Field("weight", Real, x => x.weight, (x, v) => x.weight = v, requiredField: false);
            fields.Field("habit", Text, x => x.habit, (x, v) => x.habit = v, requiredField: false);
            fields.Field("individuals", MaybeReal, x => x.individuals, (x, v) => x.individuals = v, requiredField: false, omitNull: true);
            fields.Field("intelligent", Bool, x => x.intelligent, (x, v) => x.intelligent = v, requiredField: false);
            fields.Field("society_names", OptionalReference(Strings), x => x.society_names, (x, v) => x.society_names = v, requiredField: false, omitNull: true);
            fields.Field("regional_society_populations", OptionalReference(ArrayOf(BuildCivicCount())), x => x.regional_society_populations, (x, v) => x.regional_society_populations = v, requiredField: false, omitNull: true);
            fields.Field("regional_societies", OptionalReference(Ints), x => x.regional_societies, (x, v) => x.regional_societies = v, requiredField: false, omitNull: true);
            fields.Field("society_capabilities", OptionalReference(Strings), x => x.society_capabilities, (x, v) => x.society_capabilities = v, requiredField: false, omitNull: true);
            fields.Field("regional_individuals", MaybeReals, x => x.regional_individuals, (x, v) => x.regional_individuals = v, requiredField: false, omitNull: true);
            fields.Field("opening_distribution", MaybeText, x => x.opening_distribution, (x, v) => x.opening_distribution = v, requiredField: false, omitNull: true);
            fields.Field("society", MaybeText, x => x.society, (x, v) => x.society = v, requiredField: false, omitNull: true);
            return fields.Type;
        }

        private static PlanetJsonType<ForagingPractice> BuildForagingPractice()
        {
            var fields = new PlanetJsonRecord<ForagingPractice>();
            fields.Field("skill", Reals, x => x.skill, (x, v) => x.skill = v);
            fields.Field("learned_year", Longs, x => x.learned_year, (x, v) => x.learned_year = v);
            fields.Field("source_cell", Ints, x => x.source_cell, (x, v) => x.source_cell = v);
            fields.Field("shortage_year", Longs, x => x.shortage_year, (x, v) => x.shortage_year = v);
            fields.Field("unaided_ratio", Reals, x => x.unaided_ratio, (x, v) => x.unaided_ratio = v);
            fields.Field("aided_ratio", Reals, x => x.aided_ratio, (x, v) => x.aided_ratio = v);
            fields.Field("shortage_population_before", Reals, x => x.shortage_population_before, (x, v) => x.shortage_population_before = v);
            fields.Field("shortage_population_after", Reals, x => x.shortage_population_after, (x, v) => x.shortage_population_after = v);
            return fields.Type;
        }

        private static PlanetJsonType<SpeciesRecord> BuildSpeciesRecord()
        {
            var fields = new PlanetJsonRecord<SpeciesRecord>();
            fields.Field("name", Text, x => x.name, (x, v) => x.name = v);
            fields.Field("group", Text, x => x.group, (x, v) => x.group = v);
            fields.Field("habit", Text, x => x.habit, (x, v) => x.habit = v);
            fields.Field("population", MaybeReals, x => x.population, (x, v) => x.population = v, requiredField: false, omitNull: true);
            fields.Field("food_rates", MaybeReals, x => x.food_rates, (x, v) => x.food_rates = v, requiredField: false, omitNull: true);
            fields.Field("foraging", Foraging, x => x.foraging, (x, v) => x.foraging = v, requiredField: false, omitNull: true);
            fields.Field("food_partner", MaybeInt, x => x.food_partner, (x, v) => x.food_partner = v, requiredField: false, omitNull: true);
            fields.Field("regional_capacity_scale", MaybeReals, x => x.regional_capacity_scale, (x, v) => x.regional_capacity_scale = v, requiredField: false, omitNull: true);
            fields.Field("capacity_scale", Real, x => x.capacity_scale, (x, v) => x.capacity_scale = v);
            fields.Field("births", Real, x => x.births, (x, v) => x.births = v);
            fields.Field("deaths", Real, x => x.deaths, (x, v) => x.deaths = v);
            fields.Field("migrants", Real, x => x.migrants, (x, v) => x.migrants = v);
            fields.Field("divergence", Real, x => x.divergence, (x, v) => x.divergence = v);
            fields.Field("intelligent_year", Long, x => x.intelligent_year, (x, v) => x.intelligent_year = v);
            fields.Field("learning_since", Long, x => x.learning_since, (x, v) => x.learning_since = v);
            fields.Field("society_since", Long, x => x.society_since, (x, v) => x.society_since = v);
            fields.Field("intelligent_cell", Int, x => x.intelligent_cell, (x, v) => x.intelligent_cell = v);
            return fields.Type;
        }

        private static PlanetJsonType<Civilization> BuildCivilization()
        {
            var fields = new PlanetJsonRecord<Civilization>();
            fields.Field("id", Int, x => x.id, (x, v) => x.id = v);
            fields.Field("founder_species", Int, x => x.founder_species, (x, v) => x.founder_species = v);
            fields.Field("home_cell", Int, x => x.home_cell, (x, v) => x.home_cell = v);
            fields.Field("name", Text, x => x.name, (x, v) => x.name = v);
            fields.Field("stage", Text, x => x.stage, (x, v) => x.stage = v);
            fields.Field("peak_stage", Text, x => x.peak_stage, (x, v) => x.peak_stage = v);
            fields.Field("founding_year", Long, x => x.founding_year, (x, v) => x.founding_year = v);
            fields.Field("advanced_year", Long, x => x.advanced_year, (x, v) => x.advanced_year = v);
            fields.Field("collapse_year", Long, x => x.collapse_year, (x, v) => x.collapse_year = v);
            fields.Field("stressed_since", Long, x => x.stressed_since, (x, v) => x.stressed_since = v);
            fields.Field("surveyed_capabilities", OptionalReference(Strings), x => x.surveyed_capabilities, (x, v) => x.surveyed_capabilities = v, requiredField: false, omitNull: true);
            fields.Field("food_observed_years", MaybeLong, x => x.food_observed_years, (x, v) => x.food_observed_years = v, requiredField: false, omitNull: true);
            fields.Field("food_surplus_years", OptionalReference(Longs), x => x.food_surplus_years, (x, v) => x.food_surplus_years = v, requiredField: false, omitNull: true);
            fields.Field("territory", Ints, x => x.territory, (x, v) => x.territory = v);
            fields.Field("member_species", Ints, x => x.member_species, (x, v) => x.member_species = v);
            fields.Field("standing", Reals, x => x.standing, (x, v) => x.standing = v);
            fields.Field("buried", Reals, x => x.buried, (x, v) => x.buried = v);
            return fields.Type;
        }

        private static PlanetJsonType<RegionalOpening> BuildOpening()
        {
            var fields = new PlanetJsonRecord<RegionalOpening>();
            fields.Field("calendar_year", MaybeInt, x => x.calendar_year, (x, v) => x.calendar_year = v, requiredField: false, omitNull: true);
            fields.Field("species", Templates, x => x.species, (x, v) => x.species = v, requiredField: false, omitNull: true);
            fields.Field("age_years", Long, x => x.age_years, (x, v) => x.age_years = v);
            fields.Field("biosphere_duration_years", Long, x => x.biosphere_duration_years, (x, v) => x.biosphere_duration_years = v, requiredField: false);
            fields.Field("greenhouse_k", Real, x => x.greenhouse_k, (x, v) => x.greenhouse_k = v, requiredField: false);
            fields.Field("elevation_km", Reals, x => x.elevation_km, (x, v) => x.elevation_km = v);
            fields.Field("atmospheric_co2_ppm", MaybeReal, x => x.atmospheric_co2_ppm, (x, v) => x.atmospheric_co2_ppm = v, requiredField: false, omitNull: true);
            fields.Field("regional_temperature_k", MaybeReals, x => x.regional_temperature_k, (x, v) => x.regional_temperature_k = v, requiredField: false, omitNull: true);
            fields.Field("producer_biomass", MaybeReals, x => x.producer_biomass, (x, v) => x.producer_biomass = v, requiredField: false, omitNull: true);
            fields.Field("consumer_biomass", MaybeReals, x => x.consumer_biomass, (x, v) => x.consumer_biomass = v, requiredField: false, omitNull: true);
            fields.Field("buried_works", MaybeReals, x => x.buried_works, (x, v) => x.buried_works = v, requiredField: false, omitNull: true);
            fields.Field("standing_ruins", MaybeReals, x => x.standing_ruins, (x, v) => x.standing_ruins = v, requiredField: false, omitNull: true);
            fields.Field("settlement_density", MaybeReals, x => x.settlement_density, (x, v) => x.settlement_density = v, requiredField: false, omitNull: true);
            return fields.Type;
        }

        private static PlanetJsonType<PlanetConfig> BuildPlanetConfig()
        {
            var fields = new PlanetJsonRecord<PlanetConfig>();
            fields.Field("seed", Int, x => x.seed, (x, v) => x.seed = v, requiredField: false);
            fields.Field("terrain_seed", Int, x => x.terrain_seed, (x, v) => x.terrain_seed = v, requiredField: false);
            fields.Field("opening", OptionalReference(BuildOpening()), x => x.opening, (x, v) => x.opening = v, requiredField: false, omitNull: true);
            fields.Field("terrain_profile", MaybeText, x => x.terrain_profile, (x, v) => x.terrain_profile = v, requiredField: false, omitNull: true);
            fields.Field("bands", Int, x => x.bands, (x, v) => x.bands = v, requiredField: false);
            fields.Field("sectors", Int, x => x.sectors, (x, v) => x.sectors = v, requiredField: false);
            fields.Field("mass_earth", MaybeReal, x => x.mass_earth == 1 ? (double?)null : x.mass_earth,
                (x, v) => x.mass_earth = v ?? throw new InvalidDataException("Missing planetary mass"),
                requiredField: false, omitNull: true);
            fields.Field("stellar_mass_solar", Real, x => x.stellar_mass_solar, (x, v) => x.stellar_mass_solar = v, requiredField: false);
            fields.Field("stellar_luminosity_solar", Real, x => x.stellar_luminosity_solar, (x, v) => x.stellar_luminosity_solar = v, requiredField: false);
            fields.Field("orbit_au", Real, x => x.orbit_au, (x, v) => x.orbit_au = v, requiredField: false);
            fields.Field("geological_activity", Real, x => x.geological_activity, (x, v) => x.geological_activity = v, requiredField: false);
            fields.Field("water_inventory", Real, x => x.water_inventory, (x, v) => x.water_inventory = v, requiredField: false);
            fields.Field("water_delivery_spread", MaybeReal, x => x.water_delivery_spread == 1.55 ? (double?)null : x.water_delivery_spread,
                (x, v) => x.water_delivery_spread = v ?? throw new InvalidDataException("Missing water delivery spread"), requiredField: false, omitNull: true);
            fields.Field("plate_reference_water_km", MaybeReal, x => x.plate_reference_water_km,
                (x, v) => x.plate_reference_water_km = v, requiredField: false, omitNull: true);
            fields.Field("water_reserve_years", MaybeReal, x => x.water_reserve_years == 3 ? (double?)null : x.water_reserve_years,
                (x, v) => x.water_reserve_years = v ?? throw new InvalidDataException("Missing water reserve capacity"), requiredField: false, omitNull: true);
            fields.Field("formation_heat_k", Real, x => x.formation_heat_k, (x, v) => x.formation_heat_k = v, requiredField: false);
            fields.Field("moons", Moons, x => x.moons, (x, v) => x.moons = v, requiredField: false);
            return fields.Type;
        }

        private static PlanetJsonType<Lineage> BuildLineage()
        {
            var fields = new PlanetJsonRecord<Lineage>();
            fields.Field("species", Species, x => x.species, (x, v) => x.species = v, requiredField: false, omitNull: true);
            fields.Field("id", Int, x => x.id, (x, v) => x.id = v);
            fields.Field("parent_id", Int, x => x.parent_id, (x, v) => x.parent_id = v);
            fields.Field("birth_cell", Int, x => x.birth_cell, (x, v) => x.birth_cell = v);
            fields.Field("birth_year", Long, x => x.birth_year, (x, v) => x.birth_year = v);
            fields.Field("optimum_k", Real, x => x.optimum_k, (x, v) => x.optimum_k = v);
            fields.Field("trophic", Real, x => x.trophic, (x, v) => x.trophic = v);
            fields.Field("skill", Real, x => x.skill, (x, v) => x.skill = v);
            fields.Field("biomass", Reals, x => x.biomass, (x, v) => x.biomass = v);
            fields.Field("extinct", Bool, x => x.extinct, (x, v) => x.extinct = v, requiredField: false);
            fields.Field("mobility", MaybeReal, x => x.mobility, (x, v) => x.mobility = v, requiredField: false, omitNull: true);
            fields.Field("learning", MaybeReal, x => x.learning, (x, v) => x.learning = v, requiredField: false, omitNull: true);
            fields.Field("standing_built", MaybeReals, x => x.standing_built, (x, v) => x.standing_built = v, requiredField: false, omitNull: true);
            fields.Field("buried_built", MaybeReals, x => x.buried_built, (x, v) => x.buried_built = v, requiredField: false, omitNull: true);
            fields.Field("primary_intake", MaybeReals, x => x.primary_intake, (x, v) => x.primary_intake = v, requiredField: false, omitNull: true);
            fields.Field("grazing_intake", MaybeReals, x => x.grazing_intake, (x, v) => x.grazing_intake = v, requiredField: false, omitNull: true);
            return fields.Type;
        }

        private static PlanetJsonType<Biosphere> BuildBiosphere()
        {
            var fields = new PlanetJsonRecord<Biosphere>();
            fields.Field("atmospheric_co2_ppm", MaybeReal, x => x.atmospheric_co2_ppm, (x, v) => x.atmospheric_co2_ppm = v, requiredField: false, omitNull: true);
            fields.Field("prey_composition", MaybeReals, x => x.prey_composition, (x, v) => x.prey_composition = v, requiredField: false, omitNull: true);
            fields.Field("civilizations", Societies, x => x.civilizations, (x, v) => x.civilizations = v, requiredField: false, omitNull: true);
            fields.Field("resource", Reals, x => x.resource, (x, v) => x.resource = v);
            fields.Field("rock", Reals, x => x.rock, (x, v) => x.rock = v);
            fields.Field("knowledge", Reals, x => x.knowledge, (x, v) => x.knowledge = v);
            fields.Field("infrastructure", Reals, x => x.infrastructure, (x, v) => x.infrastructure = v);
            fields.Field("trace", Reals, x => x.trace, (x, v) => x.trace = v);
            fields.Field("primary_flux", Reals, x => x.primary_flux, (x, v) => x.primary_flux = v);
            fields.Field("construction_flux", Reals, x => x.construction_flux, (x, v) => x.construction_flux = v);
            fields.Field("lineages", Lineages, x => x.lineages, (x, v) => x.lineages = v);
            fields.Field("capacity_refusals", Long, x => x.capacity_refusals, (x, v) => x.capacity_refusals = v, requiredField: false);
            fields.Field("knowledge_received", MaybeReals, x => x.knowledge_received, (x, v) => x.knowledge_received = v, requiredField: false, omitNull: true);
            fields.Field("communication_works", MaybeReals, x => x.communication_works, (x, v) => x.communication_works = v, requiredField: false, omitNull: true);
            fields.Field("grazing_flux", MaybeReals, x => x.grazing_flux, (x, v) => x.grazing_flux = v, requiredField: false, omitNull: true);
            return fields.Type;
        }

        private static PlanetJsonType<WorldEvent> BuildWorldEvent()
        {
            var fields = new PlanetJsonRecord<WorldEvent>();
            fields.Field("year", Long, x => x.year, (x, v) => x.year = v);
            fields.Field("kind", Text, x => x.kind, (x, v) => x.kind = v);
            fields.Field("rule", Text, x => x.rule, (x, v) => x.rule = v);
            fields.Field("subject", Text, x => x.subject, (x, v) => x.subject = v);
            fields.Field("cell", Int, x => x.cell, (x, v) => x.cell = v);
            fields.Field("before", MaybeReal, x => x.before, (x, v) => x.before = v);
            fields.Field("after", MaybeReal, x => x.after, (x, v) => x.after = v);
            fields.Field("fraction", MaybeReal, x => x.fraction, (x, v) => x.fraction = v, requiredField: false, omitNull: true);
            fields.Field("impact_food_before", MaybeReals, x => x.impact_food_before, (x, v) => x.impact_food_before = v, requiredField: false, omitNull: true);
            fields.Field("cause", MaybeText, x => x.cause, (x, v) => x.cause = v, requiredField: false, omitNull: true);
            fields.Field("population_before", MaybeReal, x => x.population_before, (x, v) => x.population_before = v, requiredField: false, omitNull: true);
            fields.Field("population_after", MaybeReal, x => x.population_after, (x, v) => x.population_after = v, requiredField: false, omitNull: true);
            fields.Field("extinction_pressure", MaybeText, x => x.extinction_pressure, (x, v) => x.extinction_pressure = v, requiredField: false, omitNull: true);
            fields.Field("extinction_growth_limit", MaybeText, x => x.extinction_growth_limit, (x, v) => x.extinction_growth_limit = v, requiredField: false, omitNull: true);
            return fields.Type;
        }

        private static PlanetJsonType<Checkpoint> BuildCheckpoint()
        {
            var fields = new PlanetJsonRecord<Checkpoint>();
            fields.Field("schema", Text, x => x.schema, (x, v) => x.schema = v);
            fields.Field("model", Text, x => x.model, (x, v) => x.model = v);
            fields.Field("variant", Text, x => x.variant, (x, v) => x.variant = v);
            fields.Field("lineage_cap", MaybeInt, x => x.lineage_cap, (x, v) => x.lineage_cap = v, requiredField: false, omitNull: true);
            fields.Field("spatial_policy", MaybeText, x => x.spatial_policy, (x, v) => x.spatial_policy = v, requiredField: false, omitNull: true);
            fields.Field("initial_config", Config, x => x.initial_config, (x, v) => x.initial_config = v);
            fields.Field("config", Config, x => x.config, (x, v) => x.config = v);
            fields.Field("age_years", Long, x => x.age_years, (x, v) => x.age_years = v);
            fields.Field("anchor_year", Long, x => x.anchor_year, (x, v) => x.anchor_year = v);
            fields.Field("max_step_years", Long, x => x.max_step_years, (x, v) => x.max_step_years = v);
            fields.Field("steps", Long, x => x.steps, (x, v) => x.steps = v);
            fields.Field("last_dt", Long, x => x.last_dt, (x, v) => x.last_dt = v);
            fields.Field("biosphere", Bio, x => x.biosphere, (x, v) => x.biosphere = v);
            fields.Field("next_proposals", Longs, x => x.next_proposals, (x, v) => x.next_proposals = v);
            fields.Field("episode_starts", Longs, x => x.episode_starts, (x, v) => x.episode_starts = v);
            fields.Field("rng_states", Strings, x => x.rng_states, (x, v) => x.rng_states = v);
            fields.Field("episodes", Bools, x => x.episodes, (x, v) => x.episodes = v);
            fields.Field("consumer_since", MaybeLong, x => x.consumer_since, (x, v) => x.consumer_since = v, requiredField: false, omitNull: true);
            fields.Field("consumers_established", MaybeBool, x => x.consumers_established, (x, v) => x.consumers_established = v, requiredField: false, omitNull: true);
            fields.Field("events", Events, x => x.events, (x, v) => x.events = v);
            return fields.Type;
        }
    }
}
