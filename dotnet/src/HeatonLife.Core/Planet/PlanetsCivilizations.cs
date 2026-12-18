using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Numerics;

namespace HeatonLife.Planet
{
    /// <summary>Durable affiliation. The founding site is recorded once, even if the community moves or disappears.</summary>
    public sealed partial class PlanetsCivilization
    {
        public int Id { get; }
        public string Name { get; }
        public int FounderSpeciesId { get; }
        public int FoundingRegion { get; }
        public long FoundedYear { get; }

        /// <summary>The sponsoring government when a distant colony became independent.</summary>
        public int? ParentCivilizationId { get; }

        internal PlanetsCivilization(int id, string name, PlanetsSettlement site, long year, int? parentId = null)
        {
            Id = id;
            Name = name;
            FounderSpeciesId = site.SpeciesId;
            FoundingRegion = site.Region;
            FoundedYear = year;
            ParentCivilizationId = parentId;
        }
    }

    /// <summary>A count of residents who belong to one civilization, independent of the settlement's governor.</summary>
    public readonly partial struct PlanetsCivilizationResidents
    {
        public int CivilizationId { get; }
        public string CivilizationName { get; }
        public long Inhabitants { get; }
        internal PlanetsCivilizationResidents(int id, string name, long inhabitants) =>
            (CivilizationId, CivilizationName, Inhabitants) = (id, name, inhabitants);
        internal PlanetsCivilizationResidents WithCount(long count) => new(CivilizationId, CivilizationName, count);
    }

    public sealed partial class PlanetsSettlement
    {
        internal PlanetsCivilization Civilization { get; set; } = null!;
        internal bool DistantColony;
        public int CivilizationId => Civilization.Id;
        public string CivilizationName => Civilization.Name;

        // A sparse census taken at the opening or last migration. Between censuses,
        // births and deaths affect civic groups in proportion to their local numbers.
        internal PlanetsCivilizationResidents[]? CivicCensus;

        internal PlanetsCivilizationResidents[] CivicPopulationAt(long inhabitants)
        {
            if (inhabitants == 0) return Array.Empty<PlanetsCivilizationResidents>();
            if (CivicCensus == null)
                return new[] { new PlanetsCivilizationResidents(CivilizationId, CivilizationName, inhabitants) };
            return Apportion(CivicCensus, inhabitants);
        }

        // Exact largest remainders avoid losing or inventing people through rounding.
        // The census is ordered by stable ID, which also breaks ties.
        private static PlanetsCivilizationResidents[] Apportion(PlanetsCivilizationResidents[] census, long total)
        {
            long surveyed = census.Sum(r => r.Inhabitants);
            if (surveyed == total) return (PlanetsCivilizationResidents[])census.Clone();
            var counts = new long[census.Length];
            var remainder = new long[census.Length];
            long left = total;
            for (int i = 0; i < counts.Length; i++)
            {
                var whole = BigInteger.DivRem((BigInteger)census[i].Inhabitants * total, surveyed, out var rest);
                counts[i] = (long)whole;
                remainder[i] = (long)rest;
                left -= counts[i];
            }
            foreach (int i in Enumerable.Range(0, counts.Length).OrderByDescending(i => remainder[i]).Take((int)left))
                counts[i]++;
            return census.Select((row, i) => row.WithCount(counts[i])).Where(row => row.Inhabitants > 0).ToArray();
        }

        internal void MoveCivicResidents(PlanetsSettlement destination, long sourceBefore, long destinationBefore, long moving)
        {
            if (CivicCensus == null && destination.CivicCensus == null && CivilizationId == destination.CivilizationId)
                return;
            var source = CivicPopulationAt(sourceBefore);
            var migrants = Apportion(source, moving);
            var departed = migrants.ToDictionary(row => row.CivilizationId, row => row.Inhabitants);
            SetCivicCensus(source.Select(row => row.WithCount(row.Inhabitants -
                (departed.TryGetValue(row.CivilizationId, out long count) ? count : 0))));
            destination.SetCivicCensus(destination.CivicPopulationAt(destinationBefore).Concat(migrants)
                .GroupBy(r => r.CivilizationId).Select(g => g.First().WithCount(g.Sum(r => r.Inhabitants))));
        }

        internal void SetCivicCensus(IEnumerable<PlanetsCivilizationResidents> rows)
        {
            var census = rows.Where(r => r.Inhabitants > 0).OrderBy(r => r.CivilizationId).ToArray();
            CivicCensus = census.Length == 0 || census.Length == 1 && census[0].CivilizationId == CivilizationId ? null : census;
        }
    }

    public sealed partial class PlanetsSocieties
    {
        private readonly int[][]? adjacentRegions;
        private readonly List<PlanetsCivilization> civilizations = new();
        private readonly List<CivilizationHistory> histories = new();
        private readonly HashSet<string> civilizationNames = new(StringComparer.Ordinal);
        private readonly Dictionary<string, PlanetsCivilization> surveyedCivilizations = new(StringComparer.Ordinal);
        public IReadOnlyList<PlanetsCivilization> Civilizations => civilizations;

        internal void OpenCivicPopulation(PlanetsSettlement site, long year, SpeciesTemplate species,
            IEnumerable<SurveyedCivicPopulation> others)
        {
            var residents = new List<PlanetsCivilizationResidents>();
            long governing = (long)species.regional_individuals![site.Region];
            foreach (var entry in others.OrderBy(p => p.society))
            {
                var member = Affiliation(site, year, null, species.society_names![entry.society - 1]);
                residents.Add(new PlanetsCivilizationResidents(member.Id, member.Name, entry.individuals));
                governing -= entry.individuals;
            }
            residents.Add(new PlanetsCivilizationResidents(site.CivilizationId, site.CivilizationName, governing));
            site.SetCivicCensus(residents);
        }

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

            return RecordCivilization(site, year, surveyName);
        }

        private bool IsolatedColony(PlanetsSettlement site)
        {
            if (!site.DistantColony || !site.FoundedByMigrants || site.Stock <= 0 ||
                site.LocalLevel < 3 || site.ManagedHarvest <= 0) return false;

            bool Contact(int region)
            {
                var other = SiteInRegion(site, region);
                return other != null && other.CivilizationId == site.CivilizationId &&
                    other.Stock > 0 && other.CurrentLevel > 0;
            }

            foreach (int i in adjacentRegions![site.Region])
                if (Contact(i)) return false;
            foreach (var trade in site.Industry.Shipments())
                if (Contact(trade.Peer)) return false;
            return true;
        }

        private PlanetsCivilization RecordCivilization(PlanetsSettlement site, long year, string? surveyName,
            int? parentId = null)
        {
            string name = surveyName ?? (site.Group + " · region " + site.Region.ToString(CultureInfo.InvariantCulture));
            int id = civilizations.Count + 1;
            if (surveyName == null && civilizationNames.Contains(name))
                name += " (#" + id.ToString(CultureInfo.InvariantCulture) + ")";
            civilizationNames.Add(name);
            var civilization = new PlanetsCivilization(id, name, site, year, parentId);
            civilizations.Add(civilization);
            histories.Add(new CivilizationHistory());
            if (surveyName != null) surveyedCivilizations.Add(surveyName, civilization);
            return civilization;
        }
    }
}
