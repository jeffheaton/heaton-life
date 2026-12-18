using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>The planetary census of living biomass, species and intelligent individuals (spec/planets.md).</summary>
    public readonly partial struct PlanetsBiosphereSample
    {
        public long Year { get; }
        public double Biomass { get; }
        public int LivingSpecies { get; }
        /// <summary>Estimated metric tons of carbon in living bacteria, archaea and their unclassified primary stock.</summary>
        public double MicrobialCarbonMetricTons { get; }

        /// <summary>Living individuals of every intelligent species, including those outside settlements.</summary>
        public long IntelligentPopulation { get; }
        /// <summary>First group observed with living intelligent individuals. Empty before the first observation.</summary>
        public string FirstIntelligentGroup { get; }
        /// <summary>Age of that first observation, or -1 while the historical census has none.</summary>
        public long FirstIntelligentYear { get; }

        internal PlanetsBiosphereSample(long year, double biomass, int livingSpecies, double microbialCarbonMetricTons,
            long intelligentPopulation = 0, string firstIntelligentGroup = "", long firstIntelligentYear = -1)
        {
            Year = year;
            Biomass = biomass;
            LivingSpecies = livingSpecies;
            MicrobialCarbonMetricTons = microbialCarbonMetricTons;
            IntelligentPopulation = intelligentPopulation;
            FirstIntelligentGroup = firstIntelligentGroup;
            FirstIntelligentYear = firstIntelligentYear;
        }
    }

    public sealed partial class PlanetsEcology
    {
        // Bar-On et al. (2018, doi:10.1073/pnas.1711842115) estimate 70 + 7 Gt C in
        // bacteria and archaea. The corresponding surveyed stock in spec/planets.md is
        // already normalized across the entire grid, as are all other planetary stocks.
        private const double MicrobialCarbonMetricTonsPerStock = 77e9 / 0.026245996719751606;
        private readonly PlanetsBiosphereLog biosphereSamples = new();

        /// <summary>The opening, completed ecology updates, impacts and annual impact-winter losses.
        /// Multiple changes at the same age share one observation of the resulting state.</summary>
        public IReadOnlyList<PlanetsBiosphereSample> BiosphereHistory => biosphereSamples;

        /// <summary>Capture all observations for a display frame, including the current
        /// partial year. Later clock changes leave this view unchanged (spec/planets.md).</summary>
        public IReadOnlyList<PlanetsBiosphereSample> CaptureBiosphereHistory() => biosphereSamples.Capture();

        private bool transientCensus;
        private static readonly long[] SettlementCheckpoints = { 1, 10, 100, 1000 };
        private long settlementObservationYear;
        private int nextSettlementCheckpoint = SettlementCheckpoints.Length;

        private void BeginSettlementObservations(long year)
        {
            if (FoodWeb?.Societies?.Settlements.Count > 0)
            {
                settlementObservationYear = year;
                nextSettlementCheckpoint = 0;
                RecordBiosphere(year);
            }
        }

        /// <summary>Optional observation at completed censuses and repair shifts. After Digital has been
        /// reached, the site is one endpoint of a working link or null if every link is offline.</summary>
        public event Action<long, PlanetsSettlement?>? DigitalNetworkObserved;

        private void ObserveDigitalNetwork(long year, bool refreshSpaceflight = true)
        {
            if (refreshSpaceflight) FoodWeb?.Societies?.RefreshSatellites(year);
            if (DigitalNetworkObserved != null && FoodWeb?.Societies?.PeakLevel >= 9)
                DigitalNetworkObserved(year, FoodWeb.FirstWorkingDigitalSite());
        }

        private PlanetsBiosphereSample RecordBiosphere(long year, bool observeNetwork = true, bool transient = false)
        {
            if (observeNetwork) ObserveDigitalNetwork(year, refreshSpaceflight: !transient);
            transientCensus = false;
            var sample = CensusBasalLife(year);
            int last = biosphereSamples.Count - 1;
            if (FoodWeb != null) sample = FoodWeb.IncludeRegionalLife(sample, last >= 0 ? biosphereSamples[last] : null);
            if (last >= 0 && biosphereSamples[last].Year == year) biosphereSamples.ReplaceLast(sample);
            else biosphereSamples.Add(sample);
            return sample;
        }

        private PlanetsBiosphereSample CensusBasalLife(long year, PlanetsImpactReport? receipt = null, bool after = false)
        {
            double biomass = 0;
            double primaryStock = microbe;
            int species = 0;
            void Count(string group, double stock, bool named = true)
            {
                biomass += stock;
                if (stock > 0 && named) species++;
                receipt?.Observe(group, stock, after, named);
            }
            if (microbes == null) Count("Unclassified microbes", microbe, false);
            else
            {
                Count("Bacteria", microbes.Bacteria.Stock);
                Count("Archaea", microbes.Archaea.Stock);
                Count("Protists", microbes.Protists.Stock);
                Count("Fungi", microbes.Fungi.Stock);
                double unnamed = Math.Max(0, microbe - microbes.Bacteria.Stock - microbes.Archaea.Stock);
                primaryStock = microbes.Bacteria.Stock + microbes.Archaea.Stock;
                if (unnamed > ViableStock)
                {
                    Count("Unclassified microbes", unnamed, false);
                    primaryStock += unnamed;
                }
            }
            // These two nonoverlapping stocks represent unnamed ancestors in the core.
            Count("Unclassified complex cells", compartment, false);
            Count("Unclassified multicellular life", feeders + supports, false);
            return new PlanetsBiosphereSample(year, biomass, species, primaryStock * MicrobialCarbonMetricTonsPerStock);
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        // These totals are collected by the existing demographic census, after feeding, movement
        // and harvests. Retain the census order so snapshot and history sums agree bit for bit.
        private readonly List<double> occupiedPopulationStocks = new List<double>();
        private int regionalLivingSpecies;
        private int plantStockIndex = -1, algaeStockIndex = -1;

        private void RefreshHarvest(FoodWebPopulation producer)
        {
            if (!producer.StockCensusDirty) return;
            RefreshStockCensus(producer);
        }

        // Refresh biomass after a local harvest without advancing the population clock.
        private void RefreshStockCensus(FoodWebPopulation plants)
        {
            plants.StockCensusDirty = false;
            if (censusSlots.TryGetValue(plants, out var slot))
            {
                foreach (var species in slot.Species)
                {
                    double total = 0;
                    for (int i = 0; i < RegionCount; i++) total += plants.Stock[i] * species.Fraction(i);
                    species.TotalStock = total;
                }
            }
            int index = plants == Algae ? algaeStockIndex : plants == Shore?.Plants.Population ? plantStockIndex : slot?.StockIndex ?? -1;
            if (index >= 0)
                occupiedPopulationStocks[index] = slot != null && slot.Species.Count == 1
                    ? slot.Species[0].TotalStock : PlanetMath.Sum(plants.Stock);
        }

        private void RecordPopulationStock(FoodWebPopulation pop, CensusSlot? slot)
        {
            // A single census species already accounts for its population's entire stock.
            // Producers without a census and populations shared by surveyed species need a raw sum.
            double stock = slot != null && slot.Species.Count == 1
                ? slot.Species[0].TotalStock : PlanetMath.Sum(pop.Stock);
            if (stock <= 0) return;
            if (slot != null) slot.StockIndex = occupiedPopulationStocks.Count;
            if (pop == Algae) algaeStockIndex = occupiedPopulationStocks.Count;
            if (pop == Shore?.Plants.Population) plantStockIndex = occupiedPopulationStocks.Count;
            occupiedPopulationStocks.Add(stock);
            if (slot?.Survey == true)
            {
                foreach (var species in slot.Species)
                    if (species.TotalStock > 0) regionalLivingSpecies++;
            }
            else regionalLivingSpecies++;
        }

        internal PlanetsBiosphereSample IncludeRegionalLife(PlanetsBiosphereSample basal, PlanetsBiosphereSample? previous)
        {
            double biomass = basal.Biomass;
            foreach (double stock in occupiedPopulationStocks) biomass += stock;
            // Residents have already been totaled by the demographic update. This reads
            // one number per species and never scans the regions or constructs a snapshot.
            long intelligent = 0;
            CensusSpecies? earliest = null;
            long firstYear = previous?.FirstIntelligentYear ?? -1;
            string firstGroup = previous?.FirstIntelligentGroup ?? "";
            foreach (var slot in censusSlots.Values)
                foreach (var species in slot.Species)
                {
                    if (!species.Intelligent || species.Total <= 0) continue;
                    intelligent = checked(intelligent + species.Total);
                    if (firstYear < 0 && (earliest == null || species.Id < earliest.Id)) earliest = species;
                }
            if (earliest != null)
            {
                firstYear = basal.Year;
                firstGroup = earliest.Group;
            }
            return new PlanetsBiosphereSample(basal.Year, biomass, basal.LivingSpecies + regionalLivingSpecies,
                basal.MicrobialCarbonMetricTons, intelligent, firstGroup, firstYear);
        }
    }
}
