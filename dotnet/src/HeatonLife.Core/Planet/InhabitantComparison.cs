using System;
using System.Collections.Generic;
using System.Linq;

namespace HeatonLife.Planet
{
    /// <summary>A species or society whose state differs between two versions of a world.</summary>
    public sealed class InhabitantComparison
    {
        public string kind = "", identity = "", label = "", played = "", alternative = "";
        public double? played_population, alternative_population, played_biomass, alternative_biomass;
        public long? played_intelligent_year, alternative_intelligent_year, played_advanced_year, alternative_advanced_year;
        public int[] played_regions = Array.Empty<int>(), alternative_regions = Array.Empty<int>();
    }

    public sealed partial class Engine
    {
        private sealed class Inhabitant
        {
            internal string kind = "", label = "", status = "";
            internal double? population, biomass;
            internal long? intelligentYear, advancedYear;
            internal int[] regions = Array.Empty<int>();
        }

        private static string Origin(string parent, long year, int cell, string group)
            => FormattableString.Invariant($"{parent.Length}:{parent}/{year}/{cell}/{group}");

        /// <summary>Stable keys for presentation labels and cross-history matching, indexed by the species ID minus one.</summary>
        public static string[] SpeciesIdentityKeys(Biosphere observed, long openingYear, bool hasSurvey)
        {
            if (observed == null) throw new ArgumentNullException(nameof(observed));
            if (observed.civilizations == null) return Array.Empty<string>();
            var identities = new string[observed.lineages.Count];
            foreach (var lineage in observed.lineages)
            {
                var species = lineage.species!;
                bool surveyed = hasSurvey && lineage.parent_id == 0 && lineage.birth_year == openingYear;
                string ancestor = surveyed ? "survey:" + species.name :
                    lineage.parent_id == 0 ? "origin" : identities[lineage.parent_id - 1];
                identities[lineage.id - 1] = Origin(ancestor, lineage.birth_year, surveyed ? -1 : lineage.birth_cell, species.group);
            }
            return identities;
        }

        private Dictionary<string, Inhabitant> Inhabitants()
        {
            var records = new Dictionary<string, Inhabitant>(StringComparer.Ordinal);
            var state = View();
            if (state.civilizations == null) return records;
            var identities = SpeciesIdentityKeys(state, OpeningYear, initial.opening != null);
            foreach (var lineage in state.lineages)
            {
                var species = lineage.species!;
                string identity = identities[lineage.id - 1];
                records.Add("species:" + identity, new Inhabitant
                {
                    kind = "species",
                    label = species.name,
                    status = lineage.extinct ? "extinct" : species.intelligent_year >= 0 ? "intelligent" : "living",
                    population = species.population == null ? (double?)null : PlanetMath.Sum(species.population),
                    biomass = PlanetMath.Sum(lineage.biomass) / state.resource.Length,
                    intelligentYear = species.intelligent_year >= 0 ? (long?)species.intelligent_year : null,
                    regions = Enumerable.Range(0, state.resource.Length).Where(i => species.population != null
                        ? species.population[i] >= .5 : lineage.biomass[i] >= 1e-8).ToArray()
                });
            }

            foreach (var society in state.civilizations)
            {
                bool surveyed = initial.opening != null && society.founding_year == OpeningYear;
                string identity = Origin(identities[society.founder_species - 1], society.founding_year,
                                         surveyed ? -1 : society.home_cell, surveyed ? society.name : "");
                double population = 0;
                if (society.collapse_year < 0)
                    foreach (int id in society.member_species)
                    {
                        var inhabitants = state.lineages[id - 1].species!.population!;
                        foreach (int region in society.territory)
                            population += inhabitants[region];
                    }
                records.Add("society:" + identity, new Inhabitant
                {
                    kind = "society",
                    label = society.name,
                    status = society.stage,
                    population = population,
                    advancedYear = society.advanced_year >= 0 ? (long?)society.advanced_year : null,
                    regions = society.territory
                });
            }
            return records;
        }

        private static bool SameInhabitants(Inhabitant a, Inhabitant b)
        {
            if (a.status != b.status || a.intelligentYear != b.intelligentYear || a.advancedYear != b.advancedYear
                || !a.regions.SequenceEqual(b.regions)) return false;
            if (a.population.HasValue && b.population.HasValue)
                return Math.Floor(a.population.Value + .5) == Math.Floor(b.population.Value + .5);
            if (a.population != b.population) return false;
            double x = a.biomass ?? 0, y = b.biomass ?? 0;
            return Math.Abs(x - y) <= 1e-12 * Math.Max(1, Math.Max(x, y));
        }

        /// <summary>Compare inhabitant identities, geographic ranges and populations between two histories.</summary>
        public InhabitantComparison[] CompareInhabitants(Engine alternative)
        {
            if (alternative == null) throw new ArgumentNullException(nameof(alternative));
            if (!HasSpecies(ModelVersion) || !HasSpecies(alternative.ModelVersion)) return Array.Empty<InhabitantComparison>();
            var played = Inhabitants();
            var other = alternative.Inhabitants();
            var differences = new List<InhabitantComparison>();
            foreach (string key in played.Keys.Concat(other.Keys).Distinct(StringComparer.Ordinal))
            {
                played.TryGetValue(key, out var a);
                other.TryGetValue(key, out var b);
                if (a != null && b != null && SameInhabitants(a, b)) continue;
                var entry = a ?? b!;
                differences.Add(new InhabitantComparison
                {
                    kind = entry.kind,
                    identity = key.Substring(entry.kind.Length + 1),
                    label = entry.label,
                    played = a?.status ?? "absent",
                    alternative = b?.status ?? "absent",
                    played_population = a?.population,
                    alternative_population = b?.population,
                    played_biomass = a?.biomass,
                    alternative_biomass = b?.biomass,
                    played_regions = (int[]?)a?.regions.Clone() ?? Array.Empty<int>(),
                    alternative_regions = (int[]?)b?.regions.Clone() ?? Array.Empty<int>(),
                    played_intelligent_year = a?.intelligentYear,
                    alternative_intelligent_year = b?.intelligentYear,
                    played_advanced_year = a?.advancedYear,
                    alternative_advanced_year = b?.advancedYear
                });
            }
            return differences.ToArray();
        }
    }
}
