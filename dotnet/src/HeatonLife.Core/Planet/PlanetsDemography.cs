using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Individual animals of one species in the observed area. An intelligent species includes residents outside settlements.</summary>
    public sealed class PlanetsPopulationSnapshot
    {
        public int SpeciesId { get; }
        public string Name { get; }
        public string Group { get; }
        public bool Intelligent { get; }
        public long Individuals { get; }

        internal PlanetsPopulationSnapshot(int species, string name, string group, bool intelligent, long individuals) =>
            (SpeciesId, Name, Group, Intelligent, Individuals) = (species, name, group, intelligent, individuals);
    }

    public sealed partial class PlanetsFoodWeb
    {
        // Stock is normalized over the planet. One stock unit feeds a trillion
        // unit-sized animals. Relative adult mass scales with the volume of the
        // existing body plan. Surveyed headcounts calibrate the local capacity.
        private const double UnitSizedAdultsPerStock = 1e12;
        private readonly Dictionary<FoodWebPopulation, CensusSlot> censusSlots = new();
        private readonly HashSet<int> toolUsers = new();
        private long censusYear;

        private sealed partial class CensusSpecies
        {
            internal readonly int Id;
            internal readonly string Name, Group;
            internal readonly long[]? Residents;
            internal bool Intelligent;
            internal long Total;
            internal double TotalStock;
            internal double BaseScale, GlobalFraction = 1;
            internal double[]? LocalScale, Share, OpeningStock;
            internal SpeciesTemplate? Template;

            internal CensusSpecies(int id, string name, string group, int regions, bool animal)
            {
                Id = id; Name = name; Group = group;
                if (animal) Residents = new long[regions];
            }

            internal double Fraction(int i) => Share == null ? 1 : Share[i];
        }

        private sealed partial class CensusSlot
        {
            internal readonly int Origin;
            internal readonly List<CensusSpecies> Species = new();
            // A workshop tries many sites before a departure. Avoid allocating
            // a captured predicate for every candidate, including early exits.
            internal CensusSpecies? FindSpecies(int id)
            {
                foreach (var item in Species)
                    if (item.Id == id) return item;
                return null;
            }

            internal readonly double[] PreviousStock;
            internal int StockIndex = -1;
            internal bool Survey;
            internal CensusSlot(FoodWebPopulation pop)
            {
                Origin = pop.Births;
                PreviousStock = new double[pop.Stock.Length];
            }
        }

        private static long Whole(double individuals) => checked((long)Math.Floor(Math.Max(0, individuals) + .5));

        private static int GenerationYears(string group)
        {
            switch (group)
            {
                case "Invertebrates": return 1;
                case "Fish": return 4;
                case "Amphibians": return 3;
                case "Reptiles": return 9;
                case "Birds": return 4;
                case "Mammals": return 12;
                default: return 0;
            }
        }

        internal static bool CountsIndividuals(string group) => GenerationYears(group) != 0;

        // The same shore grazer supplies a census record and a parent ID for ground invertebrates.
        private static int ShoreGrazerId(FoodWebPopulation population) => 4_000_000 + population.Births;

        private int CensusId(ImpactPopulation body)
        {
            if (body.Hunter != null) return body.Hunter.SpeciesId;
            if (body.Animal != null) return body.Animal.SpeciesId;
            return body.Population == Grazers ? GrazerSpeciesId : ShoreGrazerId(body.Population);
        }

        // Invoked after feeding, reproduction, movement and loss have finished.
        // Counting consumes neither ecological resources nor random numbers.
        private void UpdatePopulationCounts(bool shock = false)
        {
            recentResidents = default;
            occupiedPopulationStocks.Clear();
            plantStockIndex = algaeStockIndex = -1;
            regionalLivingSpecies = 0;
            long elapsed = Math.Max(0, year - censusYear);
            censusYear = year;
            toolUsers.Clear();
            inhabitedSites.Clear();
            if (societies != null)
                foreach (var site in societies.Settlements)
                    if (site.PeakLevel >= 1 || site.CurrentLevel >= 1)
                    {
                        toolUsers.Add(site.SpeciesId);
                        inhabitedSites.Add((site.SpeciesId, site.Region));
                    }
            foreach (var body in ImpactPopulations())
            {
                var pop = body.Population;
                if (pop.RawOccupied == 0)
                {
                    censusSlots.Remove(pop);
                    continue;
                }
                if (!censusSlots.TryGetValue(pop, out var slot) || slot.Origin != pop.Births)
                {
                    if (body.Producer)
                    {
                        censusSlots.Remove(pop);
                        RecordPopulationStock(pop, null);
                        continue;
                    }
                    int id = CensusId(body);
                    slot = new CensusSlot(pop);
                    slot.Species.Add(new CensusSpecies(id, body.Group + " #" + id, body.Group, RegionCount, true)
                    {
                        BaseScale = UnitSizedAdultsPerStock / (body.Size * body.Size * body.Size)
                    });
                    censusSlots[pop] = slot;
                }
                foreach (var species in slot.Species)
                {
                    species.Intelligent |= toolUsers.Contains(species.Id);
                    var residents = species.Residents;
                    int generation = species.Intelligent ? 25 : GenerationYears(species.Group);
                    double memory = generation == 0 ? 0 : DetMath.Exp(-elapsed / (4.0 * generation));
                    long total = 0;
                    double totalStock = 0;
                    for (int i = 0; i < RegionCount; i++)
                    {
                        double stock = pop.Stock[i] * species.Fraction(i);
                        totalStock += stock;
                        if (residents == null) continue;
                        long before = residents[i];
                        if (stock <= 0) residents[i] = 0;
                        else if (shock)
                        {
                            double previous = slot.PreviousStock[i];
                            if (previous > 0 && pop.Stock[i] < previous)
                                residents[i] = Whole(before * (pop.Stock[i] / previous));
                        }
                        else if (before == 0 || !species.Intelligent || !inhabitedSites.Contains((species.Id, i)))
                        {
                            // Inhabited towns have already integrated births/deaths through this year.
                            // The new food-web capacity becomes their target for the coming interval.
                            double capacity = stock * (species.LocalScale?[i] ?? species.BaseScale);
                            // A living founder or migrant is represented by the ecology's deposit.
                            // The closed-form growth step also handles many generations at once.
                            residents[i] = capacity <= 0 ? 0 : Whole(before <= 0 || memory == 0 ? capacity :
                                before / (memory + (before / capacity) * (1 - memory)));
                        }
                        total = checked(total + residents[i]);
                    }
                    species.Total = total;
                    species.TotalStock = totalStock;
                }
                RecordPopulationStock(pop, slot);
                Array.Copy(pop.Stock, slot.PreviousStock, RegionCount);
            }
            FinishPassages();
        }

        /// <summary>Attach an observed animal or producer to its feeding population before opening the clock.</summary>
        internal void SeedSurveyPopulation(FoodWebPopulation stock, int speciesId, SpeciesTemplate template, double[] surveyStock)
        {
            if (surveyStock.Length != RegionCount) throw new ArgumentException("Survey stock must cover every region.");
            if (!censusSlots.TryGetValue(stock, out var slot)) censusSlots[stock] = slot = new CensusSlot(stock);
            slot.Survey = true;
            slot.Species.Add(new CensusSpecies(speciesId, template.name, template.group, RegionCount, CountsIndividuals(template.group))
            {
                Intelligent = template.intelligent,
                OpeningStock = (double[])surveyStock.Clone(),
                Template = template
            });
        }

        internal void FinishSurveyCensus(long openingYear)
        {
            censusYear = openingYear;
            ResetSettlementFood(openingYear);
            recentResidents = default;
            occupiedPopulationStocks.Clear();
            plantStockIndex = algaeStockIndex = -1;
            regionalLivingSpecies = 0;
            foreach (var body in ImpactPopulations())
            {
                var pop = body.Population;
                if (!censusSlots.TryGetValue(pop, out var slot) || !slot.Survey) continue;
                var initial = new double[RegionCount];
                foreach (var species in slot.Species)
                    for (int i = 0; i < RegionCount; i++) initial[i] += species.OpeningStock![i];
                double all = PlanetMath.Sum(initial);
                foreach (var species in slot.Species)
                {
                    var template = species.Template!;
                    var assigned = species.OpeningStock!;
                    species.GlobalFraction = all > 0 ? PlanetMath.Sum(assigned) / all : 0;
                    if (slot.Species.Count > 1)
                    {
                        species.Share = new double[RegionCount];
                        for (int i = 0; i < RegionCount; i++)
                            species.Share[i] = initial[i] > 0 ? assigned[i] / initial[i] : species.GlobalFraction;
                    }
                    double totalStock = 0;
                    for (int i = 0; i < RegionCount; i++) totalStock += pop.Stock[i] * species.Fraction(i);
                    species.TotalStock = totalStock;
                    if (species.Residents != null)
                    {
                        double defaultScale = UnitSizedAdultsPerStock / (body.Size * body.Size * body.Size);
                        species.BaseScale = template.individuals.HasValue && totalStock > 0
                            ? template.individuals.Value / totalStock : defaultScale;
                        if (template.regional_individuals != null)
                        {
                            species.LocalScale = new double[RegionCount];
                            for (int i = 0; i < RegionCount; i++)
                            {
                                long observed = Whole(template.regional_individuals[i]);
                                double local = pop.Stock[i] * species.Fraction(i);
                                species.Residents[i] = observed;
                                species.LocalScale[i] = observed > 0 && local > 0 ? observed / local : species.BaseScale;
                            }
                        }
                        else if (template.individuals.HasValue)
                            Apportion(Whole(template.individuals.Value), assigned, species.Residents);
                        else
                            for (int i = 0; i < RegionCount; i++)
                                species.Residents[i] = Whole(pop.Stock[i] * species.Fraction(i) * species.BaseScale);
                        foreach (long count in species.Residents) species.Total = checked(species.Total + count);
                    }
                    species.OpeningStock = null;
                    species.Template = null;
                }
                RecordPopulationStock(pop, slot);
                Array.Copy(pop.Stock, slot.PreviousStock, RegionCount);
            }
        }

        // Largest-remainder apportionment preserves a surveyed total exactly, including ties.
        private static void Apportion(long total, double[] weights, long[] residents)
        {
            double sum = PlanetMath.Sum(weights);
            if (total <= 0) return;
            if (sum <= 0) throw new ArgumentException("A surveyed population needs an occupied habitat.");
            long remaining = total;
            var order = new int[weights.Length];
            var fraction = new double[weights.Length];
            for (int i = 0; i < weights.Length; i++)
            {
                double share = total * (weights[i] / sum);
                residents[i] = (long)Math.Floor(share);
                remaining -= residents[i];
                fraction[i] = share - residents[i];
                order[i] = i;
            }
            Array.Sort(order, (a, b) => fraction[a] != fraction[b] ? fraction[b].CompareTo(fraction[a]) : a.CompareTo(b));
            for (long i = 0; i < remaining; i++) residents[order[i]]++;
        }

        private void TransportPopulationCounts(FoodWebPopulation population, int[] destinations)
        {
            if (!censusSlots.TryGetValue(population, out var slot)) return;
            PlanetsSeaway.Transport(slot.PreviousStock, destinations);
            foreach (var species in slot.Species)
            {
                if (species.Residents != null) PlanetsSeaway.Transport(species.Residents, destinations);
                if (species.Share != null) PlanetsSeaway.Transport(species.Share, destinations);
                if (species.LocalScale != null) PlanetsSeaway.Transport(species.LocalScale, destinations);
            }
        }

        internal List<PlanetsPopulationSnapshot> ObservePopulations(int? region)
        {
            var rows = new List<PlanetsPopulationSnapshot>();
            foreach (var slot in censusSlots.Values)
                foreach (var species in slot.Species)
                {
                    if (species.Residents == null) continue;
                    long count = region.HasValue ? species.Residents[region.Value] : species.Total;
                    if (count > 0) rows.Add(new PlanetsPopulationSnapshot(species.Id, species.Name, species.Group, species.Intelligent, count));
                }
            rows.Sort((left, right) => left.SpeciesId.CompareTo(right.SpeciesId));
            return rows;
        }

        internal void CountSurveySpecies(PlanetsImpactReport census, int? region)
        {
            foreach (var pair in censusSlots)
            {
                if (!pair.Value.Survey) continue;
                bool original = region.HasValue ? pair.Key.Stock[region.Value] > 0 : pair.Key.RawOccupied > 0;
                string nativeGroup = pair.Value.Species[0].Group;
                if (original && census.Groups.TryGetValue(nativeGroup, out var old)) old.LivingSpeciesBefore--;
                foreach (var species in pair.Value.Species)
                {
                    bool present = region.HasValue ? pair.Key.Stock[region.Value] * species.Fraction(region.Value) > 0 : species.TotalStock > 0;
                    if (present) census.Groups[species.Group].LivingSpeciesBefore++;
                }
            }
        }

        // Workshop appointments repeatedly ask for the same species. Keep a
        // reference to its live headcounts, never a copy of a region's total.
        private (int plan, int species, long[]? residents) recentResidents;

        internal long RegionInhabitants(PlanetsSettlement site)
        {
            int plan = site.Slot - site.Region;
            if (recentResidents.residents != null && recentResidents.plan == plan &&
                recentResidents.species == site.SpeciesId)
                return recentResidents.residents[site.Region];
            if (censusSlots.TryGetValue(SettlementPopulation(site), out var slot) &&
                slot.FindSpecies(site.SpeciesId)?.Residents is long[] residents)
            {
                recentResidents = (plan, site.SpeciesId, residents);
                return residents[site.Region];
            }
            return 0;
        }
    }
}
