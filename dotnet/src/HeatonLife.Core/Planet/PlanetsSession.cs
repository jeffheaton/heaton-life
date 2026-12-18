using System;
using System.Collections.Generic;
using System.IO;

namespace HeatonLife.Planet
{
    /// <summary>A complete Planets simulation, from a hot planet to any locally earned technology.</summary>
    /// <remarks>Use from one simulation thread. Saving is cheap. Loading repeats the history from its
    /// original conditions, including ordered interventions, up to the saved age. The caller owns all streams.</remarks>
    public sealed partial class PlanetsSession
    {
        // A change to the rules, order, default parameters, or numerical meaning of a replay
        // needs a new model ID and an explicit decision on support for older replay recipes.
        public const string Model = "planets-coastal/58";
        internal const string OriginalModel = "planets-coastal/58-original-weathering";
        private const string BeforeGridRenewalModel = "planets-coastal/57";
        private const string BeforeGridRenewalOriginalModel = "planets-coastal/57-original-weathering";
        private const string BeforeSatelliteAidModel = "planets-coastal/56";
        private const string BeforeSatelliteAidOriginalModel = "planets-coastal/56-original-weathering";
        private const string BeforeOrbitModel = "planets-coastal/55";
        private const string BeforeOrbitOriginalModel = "planets-coastal/55-original-weathering";
        private const string BeforeRemoteSeatsModel = "planets-coastal/54";
        private const string BeforeRemoteSeatsOriginalModel = "planets-coastal/54-original-weathering";
        private const string BeforeShoreSmeltingModel = "planets-coastal/53";
        private const string BeforeShoreSmeltingOriginalModel = "planets-coastal/53-original-weathering";
        private const string BeforeWaterRoutesModel = "planets-coastal/52";
        private const string BeforeWaterRoutesOriginalModel = "planets-coastal/52-original-weathering";
        private const string BeforeShoreKilnsModel = "planets-coastal/51";
        private const string BeforeShoreKilnsOriginalModel = "planets-coastal/51-original-weathering";
        private const string BeforeForageBalanceModel = "planets-coastal/50";
        private const string BeforeForageBalanceOriginalModel = "planets-coastal/50-original-weathering";
        private const string BeforeLocalReplantingModel = "planets-coastal/49";
        private const string BeforeLocalReplantingOriginalModel = "planets-coastal/49-original-weathering";
        private const string BeforeFarmExpansionModel = "planets-coastal/48";
        private const string BeforeFarmExpansionOriginalModel = "planets-coastal/48-original-weathering";
        private const string BeforeCoordinationModel = "planets-coastal/47";
        private const string BeforeCoordinationOriginalModel = "planets-coastal/47-original-weathering";
        private const string BeforeDemographicsModel = "planets-coastal/46";
        private const string BeforeDemographicsOriginalModel = "planets-coastal/46-original-weathering";
        private const string BeforeSharedHarvestModel = "planets-coastal/45";
        private const string BeforeSharedHarvestOriginalModel = "planets-coastal/45-original-weathering";
        private const string BeforeForageModel = "planets-coastal/44";
        private const string BeforeForageOriginalModel = "planets-coastal/44-original-weathering";
        private const string BeforeRangeModel = "planets-coastal/43";
        private const string BeforeRangeOriginalModel = "planets-coastal/43-original-weathering";
        private const string BeforeColonizationModel = "planets-coastal/42";
        private const string BeforeColonizationOriginalModel = "planets-coastal/42-original-weathering";
        private const string BeforeRenewalModel = "planets-coastal/41";
        private const string BeforeRenewalOriginalModel = "planets-coastal/41-original-weathering";
        private const string BeforeSuccessionModel = "planets-coastal/40";
        private const string BeforeSuccessionOriginalModel = "planets-coastal/40-original-weathering";
        private const string BeforeUpkeepModel = "planets-coastal/39";
        private const string BeforeUpkeepOriginalModel = "planets-coastal/39-original-weathering";
        private const string BeforeProspectingModel = "planets-coastal/38";
        private const string BeforeProspectingOriginalModel = "planets-coastal/38-original-weathering";
        private const string BeforeScienceInvestmentModel = "planets-coastal/37";
        private const string BeforeScienceInvestmentOriginalModel = "planets-coastal/37-original-weathering";
        private const string BeforeReceiptsModel = "planets-coastal/36";
        private const string BeforeReceiptsOriginalModel = "planets-coastal/36-original-weathering";
        private const string BeforeKnowledgeModel = "planets-coastal/35";
        private const string BeforeWorkshopTimingModel = "planets-coastal/34";
        private const string BeforeKnowledgeOriginalModel = "planets-coastal/35-original-weathering";
        private const string BeforeWorkshopTimingOriginalModel = "planets-coastal/34-original-weathering";
        private const string BeforeScientificExchangeModel = "planets-coastal/33";
        private const string BeforeScientificExchangeOriginalModel = "planets-coastal/33-original-weathering";
        private const string BeforeEducationModel = "planets-coastal/32";
        private const string BeforeEducationOriginalModel = "planets-coastal/32-original-weathering";
        private const string BeforeCivilizationClockModel = "planets-coastal/31";
        private const string BeforeCivilizationClockOriginalModel = "planets-coastal/31-original-weathering";
        private const string BeforePlantDispersalModel = "planets-coastal/30";
        private const string BeforePlantDispersalOriginalModel = "planets-coastal/30-original-weathering";
        private const string BeforeSurveyHabitatsModel = "planets-coastal/29";
        private const string BeforeSurveyHabitatsOriginalModel = "planets-coastal/29-original-weathering";
        private const string BeforeDeterministicMathModel = "planets-coastal/28";
        private const string BeforeDeterministicMathOriginalModel = "planets-coastal/28-original-weathering";
        private const string BeforeRegionalBudgetsModel = "planets-coastal/27";
        private const string BeforeRegionalBudgetsOriginalModel = "planets-coastal/27-original-weathering";
        private const string BeforeVegetationRecoveryModel = "planets-coastal/26";
        private const string BeforeVegetationRecoveryOriginalModel = "planets-coastal/26-original-weathering";
        private const string BeforeStormRepairModel = "planets-coastal/25";
        private const string BeforeStormRepairOriginalModel = "planets-coastal/25-original-weathering";
        private const string BeforeNeighborRecheckModel = "planets-coastal/24";
        private const string BeforeNeighborRecheckOriginalModel = "planets-coastal/24-original-weathering";
        private const string BeforeTerminalReserveModel = "planets-coastal/23";
        private const string BeforeTerminalReserveOriginalModel = "planets-coastal/23-original-weathering";
        private const string BeforeLongerContactTradeModel = "planets-coastal/22";
        private const string BeforeLongerContactTradeOriginalModel = "planets-coastal/22-original-weathering";
        private const string BeforeContactProductionModel = "planets-coastal/21";
        private const string BeforeContactProductionOriginalModel = "planets-coastal/21-original-weathering";
        private const string BeforeGridRecoveryModel = "planets-coastal/20";
        private const string BeforeGridRecoveryOriginalModel = "planets-coastal/20-original-weathering";
        private const string BeforeTsunamiModel = "planets-coastal/19";
        private const string BeforeTsunamiOriginalModel = "planets-coastal/19-original-weathering";
        private const string BeforeCalderaModel = "planets-coastal/18";
        private const string BeforeCalderaOriginalModel = "planets-coastal/18-original-weathering";
        private const string RoundCraterModel = "planets-coastal/17";
        private const string RoundCraterOriginalModel = "planets-coastal/17-original-weathering";
        private const string PreCraterModel = "planets-coastal/16";
        private const string PreCraterOriginalModel = "planets-coastal/16-original-weathering";
        private const string PreTerritoryModel = "planets-coastal/15";
        private const string PreTerritoryOriginalModel = "planets-coastal/15-original-weathering";
        private const string PreConflictModel = "planets-coastal/14";
        private const string PreConflictOriginalModel = "planets-coastal/14-original-weathering";
        private const string PreReserveModel = "planets-coastal/13";
        private const string PreReserveOriginalModel = "planets-coastal/13-original-weathering";
        private const string PreStandingWaterModel = "planets-coastal/12";
        private const string PreStandingWaterOriginalModel = "planets-coastal/12-original-weathering";
        private const string PreOutsideCanalModel = "planets-coastal/11";
        private const string PreOutsideCanalOriginalModel = "planets-coastal/11-original-weathering";
        private const string PreWaterRequestModel = "planets-coastal/10";
        private const string PreWaterRequestOriginalModel = "planets-coastal/10-original-weathering";
        private const string PreWaterDisputeModel = "planets-coastal/9";
        private const string PreWaterDisputeOriginalModel = "planets-coastal/9-original-weathering";
        private const string PreMigrationModel = "planets-coastal/8";
        private const string PreMigrationOriginalModel = "planets-coastal/8-original-weathering";
        private const string PreFreightModel = "planets-coastal/7";
        private const string PreFreightOriginalModel = "planets-coastal/7-original-weathering";
        private const string PreCivilWaterModel = "planets-coastal/6";
        private const string PreCivilWaterOriginalModel = "planets-coastal/6-original-weathering";
        private const string PreDroughtModel = "planets-coastal/5";
        private const string PreDroughtOriginalModel = "planets-coastal/5-original-weathering";
        private const string PreAffiliationModel = "planets-coastal/4";
        private const string PreAffiliationOriginalModel = "planets-coastal/4-original-weathering";
        private const string GeologicalModel = "planets-coastal/3";
        private const string GeologicalOriginalModel = "planets-coastal/3-original-weathering";
        private const string PreviousModel = "planets-coastal/2";
        private const string PreviousOriginalModel = "planets-coastal/1";
        /// <summary>The source model when a previous recipe is replayed under the current simulation rules.</summary>
        public string? UpgradedFromModel { get; private set; }
        /// <summary>Rules used by this history, including previously saved histories.</summary>
        public string ReplayModel { get; }
        /// <summary>Largest playable recipe in UTF-8 bytes after decompression, per spec/planets.md.</summary>
        public const int MaxReplayBytes = 16 * 1024 * 1024;
        /// <summary>Maximum open objects and arrays in a replay, including the root.</summary>
        public const int MaxReplayDepth = 64;
        internal const string ReplayTooLarge = "The planet replay exceeds 16 MiB after decompression.";

        public const string SaveFormat = "heaton-planets-replay/1";
        public const string ActionSaveFormat = "heaton-planets-replay/2";
        public const string ConfiguredActionSaveFormat = "heaton-planets-replay/3";
        public const string AdjustmentSaveFormat = "heaton-planets-replay/4";
        private const string LegacyModel = "formation-coastal/1";
        private const string LegacySaveFormat = "heaton-formation-replay/1";
        private readonly PlanetConfig initialConditions;
        /// <summary>A detached copy of the starting conditions, including the terrain seed.</summary>
        public PlanetConfig InitialConditions => Physics.Copy(initialConditions);
        /// <summary>Observed climate in the equal-area cells, including ice, local depths, and impact cooling.</summary>
        public Environment ObserveSurface() => World.ObserveSurface(initialConditions);
        public double AtmosphericCarbonPpm => World.AtmosphericCarbonPpm;
        /// <summary>Catalog origin, empty for custom conditions, or null for an older replay with unknown origin.</summary>
        public string? StarterId { get; }
        public int Seed { get; }
        public long AgeYears => World.AgeYears;
        public long OpeningYear => initialConditions.opening?.age_years ?? 0;
        /// <summary>Access detailed observations and events. Change simulation state through the session;
        /// experimental modifications to the underlying rules are outside the replay format.</summary>
        public PlanetsEcology World { get; }

        private PlanetsSession(PlanetConfig config, int seed, string model = Model, string? starterId = "")
        {
            if (config == null) throw new ArgumentNullException(nameof(config));
            if (model != Model && model != OriginalModel) throw new ArgumentException("Unsupported Planets model.", nameof(model));
            Physics.Validate(config);
            initialConditions = Physics.Copy(config);
            Seed = seed;
            ReplayModel = model;
            StarterId = starterId;
            World = PlanetsEcology.WithCoastalCommunities(initialConditions, seed, model == OriginalModel);
        }

        /// <summary>Start at age zero with the supplied planetary conditions and evolutionary seed.</summary>
        public static PlanetsSession Create(PlanetConfig config, int seed) => new PlanetsSession(config, seed);

        /// <summary>Reproduce an experiment with a specified version of the planetary rules.</summary>
        public static PlanetsSession Create(PlanetConfig config, int seed, string model) => new PlanetsSession(config, seed, model);

        /// <summary>Start an age-zero catalog planet, such as solar-earth, with a chosen evolutionary seed.</summary>
        public static PlanetsSession Create(string starterId, int seed) => Create(starterId, seed, Model);

        /// <summary>Reproduce a catalog experiment under the specified rules.</summary>
        public static PlanetsSession Create(string starterId, int seed, string model)
        {
            foreach (var starter in PlanetStarters.All)
                if (starter.Id == starterId) return new PlanetsSession(starter.Config, seed, model, starterId);
            throw new ArgumentException("Unknown planet starter: " + starterId, nameof(starterId));
        }

        /// <summary>Start the same history again, before any interventions, using its original rules.</summary>
        public PlanetsSession RestartFromFormation() => new PlanetsSession(initialConditions, Seed, ReplayModel, StarterId);

        public void AdvanceTo(long ageYears) => World.AdvanceTo(ageYears);

        /// <summary>Stop at the first new declaration of war or nuclear escalation during this advance.</summary>
        public PlanetsConflictEvent? AdvanceToNextWar(long ageYears) => World.AdvanceToNextWar(ageYears);

        /// <summary>Strike now, using the given region or an independently drawn impact site.</summary>
        public PlanetsImpactReport TriggerAsteroidImpact(int region = -1) => World.TriggerAsteroidImpact(region);

        /// <summary>Capture a detached view of the world for the current age.</summary>
        public PlanetsSnapshot Snapshot() => World.ObserveWorld();

        /// <summary>Inspect the habitat, regional life and settlements of one zero-based grid cell.</summary>
        public PlanetsRegionSnapshot InspectRegion(int region) => World.FoodWeb!.ObserveRegion(region, AgeYears);

        /// <summary>Capture all regional observations at the current age in grid order.</summary>
        public PlanetsRegionSnapshot[] InspectRegions() => World.FoodWeb!.ObserveRegions(AgeYears);

        /// <summary>Whether regional drinking water falls short of basic needs, including water delivered by diversions.</summary>
        public bool IsDrinkingWaterShort(int region)
        {
            if (region < 0 || region >= World.FoodWeb!.RegionCount) throw new ArgumentOutOfRangeException(nameof(region));
            return PlanetsFoodWeb.ShortOfDrinkingWater(World.AvailableFreshwater(region, AgeYears));
        }

        public IReadOnlyList<PlanetsPlayerAction> Actions => World.PlayerActions.AsReadOnly();

        public PlanetsDisasterReport TriggerDisaster(string kind, int region) => World.TriggerDisaster(kind, region);
        public PlanetsDisasterReport TriggerDisaster(string kind, int region = -1, int setting = 0) =>
            World.TriggerDisaster(kind, region, setting);

        private sealed class Recipe
        {
            public string Format = SaveFormat;
            public string ModelId = Model;
            public string? StarterId;
            public PlanetConfig Config = null!;
            public int Seed;
            public long Year;
            public List<PlanetsPlayerAction>? Impacts;
            public List<PlanetsPlayerAction>? Actions;
            public List<PlanetsPlayerAction> Entries => (Actions ?? Impacts)!;
        }

        private static PlanetJsonType<List<PlanetsPlayerAction>> ActionListType(bool named)
        {
            var impact = new PlanetJsonRecord<PlanetsPlayerAction>();
            impact.Field("year", PlanetPersistence.Long, x => x.Year, (x, v) => x.Year = v);
            impact.Field("region", PlanetPersistence.Int, x => x.Region, (x, v) => x.Region = v);
            if (named)
            {
                impact.Field("kind", PlanetPersistence.Text, x => x.Kind, (x, v) => x.Kind = v);
                var optionalSetting = new PlanetJsonType<int?>(r => PlanetPersistence.Int.Read(r),
                    (w, value) => w.Integer(value!.Value));
                impact.Field("unavailable", PlanetPersistence.Text, x => x.UnavailableReason!, (x, v) => x.UnavailableReason = v,
                    requiredField: false, omitNull: true);
                impact.Field("setting", optionalSetting, x => x.Setting == 0 ? (int?)null : x.Setting,
                    (x, value) => x.RecordedSetting = value, requiredField: false, omitNull: true);
                impact.Field("percent", optionalSetting, x => x.RecordedPercent, (x, v) => x.RecordedPercent = v,
                    requiredField: false, omitNull: true);
                impact.Field("species_id", optionalSetting, x => x.RecordedSpecies, (x, v) => x.RecordedSpecies = v,
                    requiredField: false, omitNull: true);
                impact.Field("target_region", optionalSetting, x => x.RecordedTarget, (x, v) => x.RecordedTarget = v,
                    requiredField: false, omitNull: true);
                impact.Field("target_species_id", optionalSetting, x => x.RecordedTargetSpecies, (x, v) => x.RecordedTargetSpecies = v,
                    requiredField: false, omitNull: true);
                impact.Field("option", PlanetPersistence.Text, x => x.Option!, (x, v) => x.Option = v,
                    requiredField: false, omitNull: true);
                var optionalYears = new PlanetJsonType<long?>(r => PlanetPersistence.Long.Read(r),
                    (w, value) => w.Integer(value!.Value));
                impact.Field("duration_years", optionalYears, x => x.RecordedDuration, (x, v) => x.RecordedDuration = v,
                    requiredField: false, omitNull: true);
                impact.Field("recipient_name", PlanetPersistence.Text, x => x.RecipientName!, (x, v) => x.RecipientName = v,
                    requiredField: false, omitNull: true);
            }
            return new PlanetJsonType<List<PlanetsPlayerAction>>(reader => reader.List(impact.Read), (writer, values) =>
            {
                writer.Character('[');
                for (int i = 0; i < values.Count; i++)
                {
                    if (i > 0) writer.Character(',');
                    impact.Write(writer, values[i]);
                }
                writer.Character(']');
            });
        }

        private static PlanetJsonType<Recipe> RecipeType()
        {
            var record = new PlanetJsonRecord<Recipe>();
            record.Field("format", PlanetPersistence.Text, x => x.Format, (x, v) => x.Format = v);
            record.Field("model", PlanetPersistence.Text, x => x.ModelId, (x, v) => x.ModelId = v);
            record.Field("config", PlanetPersistence.Config, x => x.Config, (x, v) => x.Config = v);
            record.Field("seed", PlanetPersistence.Int, x => x.Seed, (x, v) => x.Seed = v);
            record.Field("age_years", PlanetPersistence.Long, x => x.Year, (x, v) => x.Year = v);
            record.Field("impacts", ActionListType(false), x => x.Impacts!, (x, v) => x.Impacts = v,
                         requiredField: false, omitNull: true);
            record.Field("actions", ActionListType(true), x => x.Actions!, (x, v) => x.Actions = v,
                         requiredField: false, omitNull: true);
            record.Field("starter_id", PlanetPersistence.Text, x => x.StarterId!, (x, v) => x.StarterId = v,
                         requiredField: false, omitNull: true);
            return record.Type;
        }
        private static readonly PlanetJsonType<Recipe> Codec = RecipeType();

        /// <summary>Write the versioned formation conditions, age and interventions as UTF-8 JSON.</summary>
        public void Save(Stream output)
        {
            var recipe = new Recipe { ModelId = ReplayModel, StarterId = StarterId, Config = initialConditions, Seed = Seed, Year = AgeYears };
            if (World.PlayerActions.Exists(a => a.Kind != PlanetsPlayerAction.Asteroid)) recipe.Actions = World.PlayerActions;
            else recipe.Impacts = World.PlayerActions;
            WriteRecipe(recipe, output);
        }

        /// <summary>Validate an existing replay and write it in the current format without running the simulation.</summary>
        public static void WriteCurrentReplay(Stream input, Stream output) => WriteRecipe(ReadRecipe(input), output);

        /// <summary>Export with catalog evidence for an older replay whose original starter was unrecorded.</summary>
        public static void WriteCurrentReplay(Stream input, Stream output, Func<PlanetConfig, string?> recoverStarter) =>
            WriteRecipe(ReadRecipe(input, recoverStarter), output);

        private static void WriteRecipe(Recipe recipe, Stream output)
        {
            recipe.Format = recipe.Actions == null ? SaveFormat :
                recipe.Actions.Exists(a => a.IsAdjustment || a.UnavailableReason != null) ? AdjustmentSaveFormat :
                recipe.Actions.Exists(a => a.Setting != 0) ? ConfiguredActionSaveFormat : ActionSaveFormat;
            if (recipe.ModelId == LegacyModel) recipe.ModelId = PreviousOriginalModel;
            using var writer = new PlanetJsonWriter(output, MaxReplayBytes);
            Codec.Write(writer, recipe);
        }

        /// <summary>Open a Planets session saved by this ruleset and restore it to the saved age.</summary>
        public static PlanetsSession Load(Stream input) => Load(input, null, null);

        /// <summary>Subscribe to events before replay begins. The optional progress observer runs on
        /// this caller's thread and may cancel replay by throwing an OperationCanceledException.</summary>
        public static PlanetsSession Load(Stream input, Action<PlanetsSession>? created, Action<long>? progress) =>
            Load(input, created, progress, null);

        /// <summary>Restore an older replay's missing origin from host catalog evidence when available.</summary>
        public static PlanetsSession Load(Stream input, Action<PlanetsSession>? created, Action<long>? progress,
                                          Func<PlanetConfig, string?>? recoverStarter)
        {
            var recipe = ReadRecipe(input, recoverStarter);
            // Both version 1 IDs use original weathering without the suffix.
            bool originalWeathering = recipe.ModelId == PreviousOriginalModel || recipe.ModelId == LegacyModel ||
                recipe.ModelId.EndsWith("-original-weathering", StringComparison.Ordinal);
            var model = originalWeathering ? OriginalModel : Model;
            var session = new PlanetsSession(recipe.Config, recipe.Seed, model, recipe.StarterId);
            if (recipe.ModelId != model) session.UpgradedFromModel = recipe.ModelId;
            created?.Invoke(session);
            return ReplayThrough(session, recipe.Entries, recipe.Year, progress, true);
        }

        /// <summary>Reconstruct a past age with the original intervention order and resolved regions.</summary>
        public PlanetsSession ReplayTo(long year, Action<PlanetsSession>? created = null, Action<long>? progress = null,
                                       bool includeActionsAtYear = true)
        {
            if (year < OpeningYear || year > AgeYears) throw new ArgumentOutOfRangeException(nameof(year));
            var session = RestartFromFormation();
            created?.Invoke(session);
            return ReplayThrough(session, World.PlayerActions, year, progress, includeActionsAtYear);
        }

        private static PlanetsSession ReplayThrough(PlanetsSession session, IReadOnlyList<PlanetsPlayerAction> actions,
                                                    long through, Action<long>? progress, bool includeActionsAtYear)
        {
            void Advance(long year)
            {
                while (progress != null && year - session.AgeYears > 25_000_000)
                {
                    session.AdvanceTo(session.AgeYears + 25_000_000);
                    progress(session.AgeYears);
                }
                session.AdvanceTo(year);
                progress?.Invoke(session.AgeYears);
            }
            foreach (var action in actions)
            {
                if (action.Year > through || (action.Year == through && !includeActionsAtYear)) break;
                Advance(action.Year);
                if (action.UnavailableReason != null)
                {
                    session.World.PlayerActions.Add(action);
                    continue;
                }
                try
                {
                    session.ReplayAction(action);
                }
                catch (InvalidOperationException failure) when (session.UpgradedFromModel != null &&
                    failure.Data.Contains(PlanetsPlayerAction.MigrationReason))
                {
                    action.UnavailableReason = PlanetsPlayerAction.MigrationReason;
                    session.World.PlayerActions.Add(action);
                }
            }
            Advance(through);
            return session;
        }

        private void ReplayAction(PlanetsPlayerAction action)
        {
            if (action.Kind == PlanetsPlayerAction.Asteroid) TriggerAsteroidImpact(action.Region);
            else if (action.Kind == "adjust_sunlight") AdjustSunlight(action.Percent, action.DurationYears);
            else if (action.Kind == "adjust_water") AdjustWater(action.Percent);
            else if (action.Kind == "set_water_relief") SetWaterRelief(action.Region, action.Percent == 100);
            else if (action.IsExchange) ApplyExchange(action.Kind, action.Region, action.TargetRegion, action.SpeciesId,
                action.TargetSpeciesId, action.Option ?? "", action.Percent);
            else if (action.IsCrossing) ApplyCrossing(action.Kind, action.Region);
            else if (action.IsGift)
                GiveSettlementSupplies(action.SpeciesId, action.Region, action.Kind.Substring(5), action.Percent, action.RecipientName);
            else TriggerDisaster(action.Kind, action.Region, action.Setting);
        }

        /// <summary>Recognize playable replay tags in a decoded UTF-8 JSON object, even when
        /// fields are reordered. Optionally identify retired research files so the app can
        /// explain why they cannot be opened. This reads the stream without closing it.
        /// Use Load or ReadReplayAge to validate the complete recipe.</summary>
        /// <exception cref="InvalidDataException">Invalid JSON object or replay limit exceeded.</exception>
        public static bool IsReplay(Stream decoded, bool includeRetired = false)
        {
            var reader = PlanetJsonReader.ForReplay(decoded);
            try { return reader.HasReplayTag(includeRetired); }
            catch (FormatException ex) { throw new InvalidDataException("The planet replay is not a valid JSON object.", ex); }
        }

        /// <summary>Validate a replay and read its age without running its history.</summary>
        public static long ReadReplayAge(Stream input) => ReadRecipe(input).Year;

        private static Recipe ReadRecipe(Stream input, Func<PlanetConfig, string?>? recoverStarter = null)
        {
            var reader = PlanetJsonReader.ForReplay(input);
            var recipe = Codec.Read(reader);
            reader.End();
            bool migrationMarkers = recipe.ModelId == Model || recipe.ModelId == OriginalModel ||
                recipe.ModelId == PreAffiliationModel || recipe.ModelId == PreAffiliationOriginalModel ||
                recipe.ModelId == PreDroughtModel || recipe.ModelId == PreDroughtOriginalModel ||
                recipe.ModelId == PreCivilWaterModel || recipe.ModelId == PreCivilWaterOriginalModel ||
                recipe.ModelId == PreFreightModel || recipe.ModelId == PreFreightOriginalModel ||
                recipe.ModelId == PreMigrationModel || recipe.ModelId == PreMigrationOriginalModel ||
                recipe.ModelId == PreWaterDisputeModel || recipe.ModelId == PreWaterDisputeOriginalModel ||
                recipe.ModelId == PreWaterRequestModel || recipe.ModelId == PreWaterRequestOriginalModel ||
                recipe.ModelId == PreOutsideCanalModel || recipe.ModelId == PreOutsideCanalOriginalModel ||
                recipe.ModelId == PreStandingWaterModel || recipe.ModelId == PreStandingWaterOriginalModel ||
                recipe.ModelId == PreReserveModel || recipe.ModelId == PreReserveOriginalModel ||
                recipe.ModelId == PreConflictModel || recipe.ModelId == PreConflictOriginalModel ||
                recipe.ModelId == PreTerritoryModel || recipe.ModelId == PreTerritoryOriginalModel ||
                recipe.ModelId == PreCraterModel || recipe.ModelId == PreCraterOriginalModel ||
                recipe.ModelId == RoundCraterModel || recipe.ModelId == RoundCraterOriginalModel ||
                recipe.ModelId == BeforeCalderaModel || recipe.ModelId == BeforeCalderaOriginalModel ||
                recipe.ModelId == BeforeTsunamiModel || recipe.ModelId == BeforeTsunamiOriginalModel ||
                recipe.ModelId == BeforeGridRecoveryModel || recipe.ModelId == BeforeGridRecoveryOriginalModel ||
                recipe.ModelId == BeforeContactProductionModel || recipe.ModelId == BeforeContactProductionOriginalModel ||
                recipe.ModelId == BeforeLongerContactTradeModel || recipe.ModelId == BeforeLongerContactTradeOriginalModel ||
                recipe.ModelId == BeforeTerminalReserveModel || recipe.ModelId == BeforeTerminalReserveOriginalModel ||
                recipe.ModelId == BeforeNeighborRecheckModel || recipe.ModelId == BeforeNeighborRecheckOriginalModel ||
                recipe.ModelId == BeforeStormRepairModel || recipe.ModelId == BeforeStormRepairOriginalModel ||
                recipe.ModelId == BeforeVegetationRecoveryModel || recipe.ModelId == BeforeVegetationRecoveryOriginalModel ||
                recipe.ModelId == BeforeRegionalBudgetsModel || recipe.ModelId == BeforeRegionalBudgetsOriginalModel ||
                recipe.ModelId == BeforeDeterministicMathModel || recipe.ModelId == BeforeDeterministicMathOriginalModel ||
                recipe.ModelId == BeforeSurveyHabitatsModel || recipe.ModelId == BeforeSurveyHabitatsOriginalModel ||
                recipe.ModelId == BeforePlantDispersalModel || recipe.ModelId == BeforePlantDispersalOriginalModel ||
                recipe.ModelId == BeforeCivilizationClockModel || recipe.ModelId == BeforeCivilizationClockOriginalModel ||
                recipe.ModelId == BeforeEducationModel || recipe.ModelId == BeforeEducationOriginalModel ||
                recipe.ModelId == BeforeScientificExchangeModel || recipe.ModelId == BeforeScientificExchangeOriginalModel ||
                recipe.ModelId == BeforeGridRenewalModel || recipe.ModelId == BeforeGridRenewalOriginalModel ||
                recipe.ModelId == BeforeSatelliteAidModel || recipe.ModelId == BeforeSatelliteAidOriginalModel ||
                recipe.ModelId == BeforeOrbitModel || recipe.ModelId == BeforeOrbitOriginalModel ||
                recipe.ModelId == BeforeRemoteSeatsModel || recipe.ModelId == BeforeRemoteSeatsOriginalModel ||
                recipe.ModelId == BeforeShoreSmeltingModel || recipe.ModelId == BeforeShoreSmeltingOriginalModel ||
                recipe.ModelId == BeforeWaterRoutesModel || recipe.ModelId == BeforeWaterRoutesOriginalModel ||
                recipe.ModelId == BeforeShoreKilnsModel || recipe.ModelId == BeforeShoreKilnsOriginalModel ||
                recipe.ModelId == BeforeForageBalanceModel || recipe.ModelId == BeforeForageBalanceOriginalModel ||
                recipe.ModelId == BeforeLocalReplantingModel || recipe.ModelId == BeforeLocalReplantingOriginalModel ||
                recipe.ModelId == BeforeFarmExpansionModel || recipe.ModelId == BeforeFarmExpansionOriginalModel ||
                recipe.ModelId == BeforeCoordinationModel || recipe.ModelId == BeforeCoordinationOriginalModel ||
                recipe.ModelId == BeforeDemographicsModel || recipe.ModelId == BeforeDemographicsOriginalModel ||
                recipe.ModelId == BeforeSharedHarvestModel || recipe.ModelId == BeforeSharedHarvestOriginalModel ||
                recipe.ModelId == BeforeForageModel || recipe.ModelId == BeforeForageOriginalModel ||
                recipe.ModelId == BeforeRangeModel || recipe.ModelId == BeforeRangeOriginalModel ||
                recipe.ModelId == BeforeColonizationModel || recipe.ModelId == BeforeColonizationOriginalModel ||
                recipe.ModelId == BeforeRenewalModel || recipe.ModelId == BeforeRenewalOriginalModel ||
                recipe.ModelId == BeforeSuccessionModel || recipe.ModelId == BeforeSuccessionOriginalModel ||
                recipe.ModelId == BeforeUpkeepModel || recipe.ModelId == BeforeUpkeepOriginalModel ||
                recipe.ModelId == BeforeProspectingModel || recipe.ModelId == BeforeProspectingOriginalModel ||
                recipe.ModelId == BeforeScienceInvestmentModel || recipe.ModelId == BeforeScienceInvestmentOriginalModel ||
                recipe.ModelId == BeforeReceiptsModel || recipe.ModelId == BeforeReceiptsOriginalModel ||
                recipe.ModelId == BeforeKnowledgeModel || recipe.ModelId == BeforeKnowledgeOriginalModel ||
                recipe.ModelId == BeforeWorkshopTimingModel || recipe.ModelId == BeforeWorkshopTimingOriginalModel;
            bool actionModel = migrationMarkers ||
                recipe.ModelId == GeologicalModel || recipe.ModelId == GeologicalOriginalModel;
            bool current = recipe.Format == SaveFormat && (actionModel || recipe.ModelId == PreviousModel ||
                recipe.ModelId == PreviousOriginalModel);
            bool legacy = recipe.Format == LegacySaveFormat && recipe.ModelId == LegacyModel;
            bool configured = recipe.Format == ConfiguredActionSaveFormat;
            bool adjusted = recipe.Format == AdjustmentSaveFormat;
            bool named = (recipe.Format == ActionSaveFormat || configured || adjusted) && actionModel;
            if ((!current && !legacy && !named) || named != (recipe.Actions != null) || named == (recipe.Impacts != null))
                throw new InvalidDataException("Unsupported Planets replay format or model.");
            if (recipe.Year < 0 || recipe.Year > Engine.MaxYear)
                throw new InvalidDataException("Planets replay age is outside the supported history.");
            Physics.Validate(recipe.Config);
            long previous = recipe.Config.opening?.age_years ?? 0;
            if (recipe.Year < previous) throw new InvalidDataException("A replay cannot precede its opening survey.");
            if (configured && !recipe.Entries.Exists(a => a.Setting != 0))
                throw new InvalidDataException("A configured replay must contain a nondefault intervention setting.");
            if (adjusted && !recipe.Entries.Exists(a => a.IsAdjustment || a.UnavailableReason != null))
                throw new InvalidDataException("An adjustment replay must contain a planetary adjustment or settlement gift.");
            foreach (var action in recipe.Entries)
            {
                bool asteroid = action.Kind == PlanetsPlayerAction.Asteroid;
                if (action.UnavailableReason != null && (asteroid || !adjusted || !migrationMarkers ||
                    action.UnavailableReason != PlanetsPlayerAction.MigrationReason))
                    throw new InvalidDataException("Invalid historical intervention marker.");
                bool regional = asteroid || action.Kind == "set_water_relief" || PlanetsEcology.IsRegionalDisaster(action.Kind) || action.IsGift || action.IsCrossing || action.IsExchange;
                bool validRegion = regional ? action.Region >= 0 && action.Region < recipe.Config.bands * recipe.Config.sectors
                                            : action.Region == -1;
                if (action.RecordedSetting.HasValue && ((!configured && !adjusted) || asteroid || action.IsAdjustment || action.Setting < 0 || action.Setting > 2))
                    throw new InvalidDataException("Invalid intervention setting in the Planets replay.");
                if (!action.ValidAdjustmentFields(adjusted) || !action.ExchangeFieldsValid(recipe.Config.bands * recipe.Config.sectors))
                    throw new InvalidDataException("Invalid planetary adjustment or gift parameters in replay.");
                if ((!asteroid && !action.IsAdjustment && !PlanetsEcology.IsKnownDisaster(action.Kind)) || !validRegion ||
                    action.Year < previous || action.Year > recipe.Year)
                    throw new InvalidDataException("Invalid intervention, date, order or region in the Planets replay.");
                previous = action.Year;
            }
            if (recipe.StarterId == null && recoverStarter != null)
                recipe.StarterId = recoverStarter(Physics.Copy(recipe.Config));
            return recipe;
        }
    }

    /// <summary>A player action with its resolved location and exact place in the replay sequence.</summary>
    public sealed partial class PlanetsPlayerAction
    {
        internal const string MigrationReason = "Recipient or intervention unavailable under updated rules.";
        public string? UnavailableReason { get; internal set; }
        internal static InvalidOperationException Unavailable(string reason)
        {
            var error = new InvalidOperationException(reason);
            error.Data[MigrationReason] = true;
            return error;
        }
        internal const string Asteroid = "chicxulub_impact";
        public long Year { get; internal set; }
        public int Region { get; internal set; }
        public string Kind { get; internal set; } = Asteroid;
        public int Setting => RecordedSetting ?? 0;
        internal int? RecordedSetting { get; set; }
    }

    public sealed partial class PlanetsEcology
    {
        internal List<PlanetsPlayerAction> PlayerActions { get; } = new List<PlanetsPlayerAction>();
        internal void RecordPlayerAction(string kind, int region, int setting = 0) =>
            PlayerActions.Add(new PlanetsPlayerAction
            {
                Kind = kind,
                Region = region,
                Year = AgeYears,
                RecordedSetting = setting == 0 ? (int?)null : setting
            });
    }
}
