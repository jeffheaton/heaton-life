using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;

namespace HeatonLife.Planet
{
    /// <summary>A procedural or surveyed opening in the versioned starter catalog.</summary>
    public sealed class PlanetStarter
    {
        private readonly PlanetConfig conditions;
        public string Id { get; }
        public string Role { get; }
        public string Tier { get; }
        public string Title { get; }
        public string EpochLabel { get; }
        public long OpeningYear => conditions.opening?.age_years ?? 0;
        internal double OrbitAu => conditions.orbit_au;
        public string Lesson { get; }
        public int Seed { get; }
        public long AgeYears { get; }
        private readonly long speciesAgeYears, sphericalAgeYears;
        /// <summary>The measured opening date for this recipe under the specified model.</summary>
        public long SuggestedAge(string model) =>
            Engine.HasNativeCarbon(model) ? AgeYears : Engine.HasSpecies(model) ? speciesAgeYears : sphericalAgeYears;
        public int SelectionSupport { get; }
        public int ValidationSupport { get; }
        /// <summary>Return detached initial conditions suitable for a new engine.</summary>
        public PlanetConfig Config => Physics.Copy(conditions);

        internal PlanetStarter(string id, StarterRecipe recipe)
        {
            Id = id;
            Role = recipe.Role;
            Title = recipe.Title;
            EpochLabel = recipe.EpochLabel;
            Tier = recipe.Tier;
            Lesson = recipe.Lesson;
            Seed = recipe.Seed;
            speciesAgeYears = checked(recipe.AgeMyr * 1_000_000L);
            AgeYears = checked((recipe.CarbonAgeMyr ?? recipe.AgeMyr) * 1_000_000L);
            sphericalAgeYears = recipe.SphericalAgeMyr < 0 ? speciesAgeYears : checked(recipe.SphericalAgeMyr * 1_000_000L);
            SelectionSupport = recipe.SelectionSupport;
            ValidationSupport = recipe.ValidationSupport;
            conditions = recipe.Config;
            Physics.Validate(conditions);
            bool InvalidDate(long age) => age < OpeningYear || age > Engine.MaxYear;
            if (InvalidDate(AgeYears) || InvalidDate(speciesAgeYears) || InvalidDate(sphericalAgeYears))
                throw new InvalidDataException("Catalog date is outside the playable history");
            if (Seed != conditions.seed) throw new InvalidDataException("Catalog seed does not match formation.");
        }
    }

    internal sealed class StarterRecipe
    {
        internal long SphericalAgeMyr = -1;
        internal long? CarbonAgeMyr;
        internal string Role = "", Tier = "", Lesson = "", Title = "", EpochLabel = "";
        internal int Seed, SelectionSupport, ValidationSupport;
        internal long AgeMyr;
        internal PlanetConfig Config = new PlanetConfig();
    }

    internal sealed class RelicFile
    {
        internal string File = "", Hash = "";
    }

    /// <summary>Open procedural starters, dated regional surveys and archived Copper Basin worlds.</summary>
    public static class PlanetStarters
    {
        private static Stream Resource(string name) =>
            typeof(PlanetStarters).Assembly.GetManifestResourceStream("HeatonLife.Planet.Data." + name)
            ?? throw new InvalidDataException("Missing packaged planet resource: " + name);

        private static IReadOnlyList<PlanetStarter> ReadStarters()
        {
            var fields = new PlanetJsonRecord<StarterRecipe>();
            fields.Field("title", PlanetPersistence.Text, x => x.Title, (x, v) => x.Title = v, requiredField: false);
            fields.Field("epoch_label", PlanetPersistence.Text, x => x.EpochLabel, (x, v) => x.EpochLabel = v, requiredField: false);
            fields.Field("role", PlanetPersistence.Text, x => x.Role, (x, v) => x.Role = v);
            fields.Field("tier", PlanetPersistence.Text, x => x.Tier, (x, v) => x.Tier = v);
            fields.Field("lesson", PlanetPersistence.Text, x => x.Lesson, (x, v) => x.Lesson = v);
            fields.Field("spherical_age_myr", PlanetPersistence.Long, x => x.SphericalAgeMyr,
                (x, v) => x.SphericalAgeMyr = v, requiredField: false);
            fields.Field("carbon_age_myr", PlanetPersistence.Long, x => x.CarbonAgeMyr ?? x.AgeMyr,
                (x, v) => x.CarbonAgeMyr = v, requiredField: false);
            fields.Field("age_myr", PlanetPersistence.Long, x => x.AgeMyr, (x, v) => x.AgeMyr = v);
            fields.Field("seed", PlanetPersistence.Int, x => x.Seed, (x, v) => x.Seed = v);
            fields.Field("selection_support", PlanetPersistence.Int, x => x.SelectionSupport, (x, v) => x.SelectionSupport = v);
            fields.Field("validation_support", PlanetPersistence.Int, x => x.ValidationSupport, (x, v) => x.ValidationSupport = v);
            fields.Field("conditions", PlanetPersistence.Config, x => x.Config, (x, v) => x.Config = v);

            var starters = new List<PlanetStarter>();
            var ids = new HashSet<string>(StringComparer.Ordinal);
            foreach (string name in new[] { "starters.json", "earths.json", "solar-system.json" })
            {
                using var input = Resource(name);
                var reader = new PlanetJsonReader(input);
                reader.Object(id =>
                {
                    if (!ids.Add(id)) throw new InvalidDataException("Duplicate starter: " + id);
                    starters.Add(new PlanetStarter(id, fields.Read(reader)));
                });
                reader.End();
            }
            int TierRank(string tier) => tier switch
            {
                "Beginner" => 0,
                "Intermediate" => 1,
                "Advanced" => 2,
                "Earth history" => 3,
                "Solar System" => 4,
                _ => throw new InvalidDataException("Unknown starter difficulty: " + tier)
            };
            starters.Sort((a, b) =>
            {
                int order = TierRank(a.Tier).CompareTo(TierRank(b.Tier));
                if (order != 0) return order;
                if (a.OpeningYear != b.OpeningYear) return a.OpeningYear.CompareTo(b.OpeningYear);
                if (a.Tier == "Solar System" && a.OrbitAu != b.OrbitAu) return a.OrbitAu.CompareTo(b.OrbitAu);
                if (a.Id == "brackish-plain") return b.Id == a.Id ? 0 : -1;
                if (b.Id == "brackish-plain") return 1;
                return string.CompareOrdinal(a.Id, b.Id);
            });
            return new ReadOnlyCollection<PlanetStarter>(starters);
        }

        /// <summary>All starter descriptions, ordered by difficulty with the default first.</summary>
        public static IReadOnlyList<PlanetStarter> All { get; } = ReadStarters();

        /// <summary>Open a playable starter, using its survey or replaying its formation to the selected age.</summary>
        public static PlanetsSession Open(string id = "brackish-plain", bool atFormation = false, int? evolutionSeed = null)
        {
            foreach (var starter in All)
            {
                if (starter.Id != id) continue;
                var player = PlanetsSession.Create(id, evolutionSeed ?? (id == "solar-earth" ? 20005 : starter.Seed));
                if (!atFormation && player.AgeYears < starter.AgeYears) player.AdvanceTo(starter.AgeYears);
                return player;
            }
            throw new ArgumentException("Unknown planet starter: " + id, nameof(id));
        }

        private static readonly Lazy<Dictionary<string, PlanetConfig>> RelicSurveys = new Lazy<Dictionary<string, PlanetConfig>>(() =>
        {
            var result = new Dictionary<string, PlanetConfig>(StringComparer.Ordinal);
            using var source = Resource("copper-surveys.json");
            var reader = new PlanetJsonReader(source);
            reader.Object(grid => result.Add(grid, PlanetPersistence.Config.Read(reader)));
            reader.End();
            return result;
        });

        public static PlanetConfig RelicConditions(string grid) =>
            RelicSurveys.Value.TryGetValue(grid, out var config) ? Physics.Copy(config) :
                throw new ArgumentException("Unknown Copper Basin grid: " + grid, nameof(grid));

        public static PlanetsSession OpenRelic(string grid = "24x48")
        {
            var conditions = RelicConditions(grid);
            return PlanetsSession.Create(conditions, conditions.seed);
        }

        /// <summary>Open at the advertised age. atFormation returns the earliest recorded state for this planet.</summary>
        public static Engine OpenResearch(string id = "brackish-plain", bool atFormation = false, Func<string?>? shouldStop = null)
            => OpenResearch(id, Engine.Model, atFormation, shouldStop);

        /// <summary>Replay a starter with the requested engine version, including its original opening stocks.</summary>
        public static Engine OpenResearch(string id, string model, bool atFormation = false, Func<string?>? shouldStop = null)
        {
            foreach (var starter in All)
            {
                if (!string.Equals(starter.Id, id, StringComparison.Ordinal)) continue;
                var world = new Engine(starter.Config, model: model);
                if (!atFormation)
                {
                    string reason = world.AdvanceTo(starter.SuggestedAge(model), shouldStop: shouldStop);
                    if (reason != "horizon") throw new OperationCanceledException(reason);
                }
                return world;
            }
            throw new ArgumentException("Unknown planet starter: " + id, nameof(id));
        }

        private static RelicFile FindRelic(string grid)
        {
            var fields = new PlanetJsonRecord<RelicFile>();
            fields.Field("file", PlanetPersistence.Text, x => x.File, (x, v) => x.File = v);
            fields.Field("sha256", PlanetPersistence.Text, x => x.Hash, (x, v) => x.Hash = v);
            using var manifest = Resource("relics.json");
            var reader = new PlanetJsonReader(manifest);
            RelicFile? match = null;
            reader.Object(id =>
            {
                var entry = fields.Read(reader);
                if (id == grid) match = entry;
            });
            reader.End();
            return match ?? throw new ArgumentException("Unknown Copper Basin grid: " + grid, nameof(grid));
        }

        /// <summary>Load the packaged post-collapse Copper Basin checkpoint on a named mesh.</summary>
        public static Engine OpenResearchRelic(string grid = "24x48")
        {
            RelicFile info = FindRelic(grid);
            using var input = File.OpenRead(Path.Combine(AppContext.BaseDirectory, "HeatonLife.Planet.Data", info.File));
            return LoadRelic(input, info);
        }

        /// <summary>Load a packaged gzip asset from a host-supplied stream and verify its catalog digest.</summary>
        public static Engine OpenResearchRelic(Stream compressed, string grid) => LoadRelic(compressed, FindRelic(grid));

        private static Engine LoadRelic(Stream compressed, RelicFile info)
        {
            // A streaming hash covers the original compressed bytes. Leave the host stream open.
            using var hash = SHA256.Create();
            using var checkedInput = new CryptoStream(compressed, hash, CryptoStreamMode.Read, true);
            Engine result;
            using (var gzip = new GZipStream(checkedInput, CompressionMode.Decompress, true))
                result = PlanetPersistence.Load(gzip);
            checkedInput.CopyTo(Stream.Null);
            string actual = BitConverter.ToString(hash.Hash!).Replace("-", "");
            if (!string.Equals(actual, info.Hash, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Copper Basin checkpoint digest mismatch.");
            return result;
        }
    }
}
