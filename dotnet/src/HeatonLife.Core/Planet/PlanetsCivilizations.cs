using System;
using System.Collections.Generic;
using System.Globalization;

namespace HeatonLife.Planet
{
    /// <summary>Durable affiliation. The founding site is recorded once, even if the community moves or disappears.</summary>
    public sealed class PlanetsCivilization
    {
        public int Id { get; }
        public string Name { get; }
        public int FounderSpeciesId { get; }
        public int FoundingRegion { get; }
        public long FoundedYear { get; }

        internal PlanetsCivilization(int id, string name, PlanetsSettlement site, long year)
        {
            Id = id;
            Name = name;
            FounderSpeciesId = site.SpeciesId;
            FoundingRegion = site.Region;
            FoundedYear = year;
        }
    }

    public sealed partial class PlanetsSettlement
    {
        internal PlanetsCivilization Civilization { get; set; } = null!;
        public int CivilizationId => Civilization.Id;
        public string CivilizationName => Civilization.Name;
    }

    public sealed partial class PlanetsSocieties
    {
        private readonly int[][]? adjacentRegions;
        private readonly List<PlanetsCivilization> civilizations = new();
        private readonly HashSet<string> civilizationNames = new(StringComparer.Ordinal);
        private readonly Dictionary<string, PlanetsCivilization> surveyedCivilizations = new(StringComparer.Ordinal);
        public IReadOnlyList<PlanetsCivilization> Civilizations => civilizations;

        private PlanetsCivilization Affiliation(PlanetsSettlement site, long year, PlanetsSettlement? founder, string? surveyName)
        {
            if (surveyName != null)
            {
                if (surveyedCivilizations.TryGetValue(surveyName, out var recorded)) return recorded;
            }
            else
            {
                if (founder != null) return founder.Civilization;
                PlanetsSettlement? earliest = null;
                if (adjacentRegions != null)
                    foreach (int region in adjacentRegions[site.Region])
                    {
                        var neighbor = SiteInRegion(site, region);
                        if (neighbor != null && neighbor.Stock > 0 && neighbor.CurrentLevel > 0 &&
                            (earliest == null || region < earliest.Region)) earliest = neighbor;
                    }
                if (earliest != null) return earliest.Civilization;
            }

            string name = surveyName ?? (site.Group + " · region " + site.Region.ToString(CultureInfo.InvariantCulture));
            int id = civilizations.Count + 1;
            if (surveyName == null && civilizationNames.Contains(name))
                name += " (#" + id.ToString(CultureInfo.InvariantCulture) + ")";
            civilizationNames.Add(name);
            var civilization = new PlanetsCivilization(id, name, site, year);
            civilizations.Add(civilization);
            if (surveyName != null) surveyedCivilizations.Add(surveyName, civilization);
            return civilization;
        }
    }
}
