using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public enum FoodWebHabitat { Land, IceOrDry, Shelf, OpenWater }

    /// <summary>One change in the producer/grazer food web. Region -1 marks a worldwide loss.</summary>
    public readonly struct FoodWebEvent
    {
        public long Year { get; }
        public int Region { get; }
        public string Group { get; }
        public string Kind { get; }
        public string Cause { get; }
        public FoodWebHabitat Habitat { get; }
        public FoodWebHabitat PreviousHabitat { get; }
        public double DepthKm { get; }
        public double Biomass { get; }

        internal FoodWebEvent(long year, int region, string group, string kind, string cause,
            FoodWebHabitat habitat, FoodWebHabitat previousHabitat, double depth, double biomass)
        {
            Year = year; Region = region; Group = group; Kind = kind; Cause = cause;
            Habitat = habitat; PreviousHabitat = previousHabitat; DepthKm = depth; Biomass = biomass;
        }
    }

    /// <summary>Stocks are normalized to planetary area. Establishment requires growth in the region.</summary>
    public sealed partial class FoodWebPopulation
    {
        internal readonly string Group;
        internal readonly double[] Stock, LocalGrowth, Movement;

        // A workshop may harvest wild producers without a new ecology census.
        // Record those debits so we only sum the affected producer at the close.
        internal bool StockCensusDirty;
        internal void Harvest(int region, double amount)
        {
            Stock[region] -= amount;
            if (amount != 0) StockCensusDirty = true;
        }
        internal readonly bool[] Present, Established, Ever;
        internal readonly Pcg32 Random;
        internal double OpportunityLeft;
        internal bool HadParent, EstablishedThisOrigin;
        public int RawOccupied { get; internal set; }
        public int Count { get; internal set; }
        public int PeakCount { get; internal set; }
        public int Births { get; internal set; }
        public long EstablishedYear { get; internal set; } = -1;
        public int GlobalLosses { get; internal set; }
        public bool IsEstablished(int region) => Established[region];
        public bool EverEstablished(int region) => Ever[region];
        public double BiomassAt(int region) => Stock[region];

        internal FoodWebPopulation(int count, string group, int seed, ulong sequence)
        {
            Group = group;
            Stock = new double[count]; LocalGrowth = new double[count]; Movement = new double[count];
            Present = new bool[count]; Established = new bool[count]; Ever = new bool[count];
            Random = new Pcg32(unchecked((ulong)seed), sequence);
            ResetOpportunity();
        }

        internal void ResetOpportunity() => OpportunityLeft = -DetMath.Log(Random.Uniform());
    }

    /// <summary>Aquatic primary production and herbivory on the planet's equal-area terrain grid.</summary>
    public sealed partial class PlanetsFoodWeb
    {
        private const double ShelfDepthKm = .2, AlgalUpkeep = .06, GrazerUpkeep = .08, GrazingYield = .40;
        private const int BandCount = 12;
        private readonly SurfaceTerrain terrain;
        private readonly double[] elevation, light, capacity, algalRate, grazerRate, algalSites, grazerSites;
        private readonly double[] exposed = new double[BandCount], lastExposed = new double[BandCount];
        private readonly int[] regionsPerBand = new int[BandCount], regionBand;
        private readonly int[][] neighbors;
        private readonly string[] algalLoss, grazerLoss;
        private readonly double founderStock, viableStock, formationFlux, brightening;
        private double initialFlux;
        private double waterline, lastWaterline;
        private long year;

        public PlanetsFoodWeb(PlanetConfig config, int seed, bool aquaticSpecies = false)
        {
            if (config == null) throw new ArgumentNullException(nameof(config));
            Physics.Validate(config);
            historySeed = seed;
            planetMassEarth = config.mass_earth;
            double radius = 6371 * DetMath.Pow(planetMassEarth, 1.0 / 3);
            cellAreaKm2 = 4 * Math.PI * radius * radius / (config.bands * config.sectors);
            impactTerrainSeed = config.terrain_seed;
            Sectors = config.sectors;
            RegionCount = config.bands * Sectors;
            founderStock = .00010 / RegionCount;
            viableStock = founderStock * .01;
            formationFlux = initialFlux = PlanetsHabitat.FormationFlux(config);
            brightening = .000095 * config.stellar_mass_solar * config.stellar_mass_solar;
            openingSeaway = config.terrain_profile == PlanetsSeaway.TerrainProfile;
            transportLocalRoutes = config.terrain_profile == PlanetsDrift.TerrainProfile;
            terrain = SurfaceTerrain.For(config);
            var env = new Environment(RegionCount);
            terrain.CopyTo(env);
            elevation = env.elevation_km;
            light = env.light;
            if (PlanetsDrift.IsDrift(config.terrain_profile))
            {
                double reference = config.plate_reference_water_km ?? config.water_inventory;
                drift = new PlanetsDrift(config, elevation, terrain.Waterline(reference));
            }
            waterline = lastWaterline = terrain.Waterline(0);
            regionBand = new int[RegionCount];
            neighbors = new int[RegionCount][];
            for (int i = 0; i < RegionCount; i++)
            {
                double sineLatitude = (2.0 * (i / Sectors) + 1) / config.bands - 1;
                int band = Math.Min(BandCount - 1, (int)(BandCount * Math.Abs(sineLatitude)));
                regionBand[i] = band;
                regionsPerBand[band]++;
                neighbors[i] = Physics.Neighbors(config, i);
            }
            capacity = new double[RegionCount]; algalRate = new double[RegionCount]; grazerRate = new double[RegionCount];
            algalSites = new double[RegionCount]; grazerSites = new double[RegionCount];
            algalLoss = new string[RegionCount]; grazerLoss = new string[RegionCount];
            Algae = new FoodWebPopulation(RegionCount, "Algae", seed, 451);
            Grazers = new FoodWebPopulation(RegionCount, "Invertebrates", seed, 452);
            hunters = aquaticSpecies
                ? new[] { new AquaticHunter(RegionCount, seed, true), new AquaticHunter(RegionCount, seed, false) }
                : Array.Empty<AquaticHunter>();
            grazerOpening = aquaticSpecies ? new double[RegionCount] : Array.Empty<double>();
            grazerSurplus = aquaticSpecies ? new double[RegionCount] : Array.Empty<double>();
        }

        public int RegionCount { get; }
        public int Sectors { get; }
        public FoodWebPopulation Algae { get; }
        public FoodWebPopulation Grazers { get; }
        public IReadOnlyList<AquaticHunter> Hunters => hunters;
        public int GrazerSpeciesId
        {
            get
            {
                if (censusSlots.TryGetValue(Grazers, out var slot) && slot.Survey &&
                    slot.Origin == Grazers.Births && slot.Species.Count == 1)
                    return slot.Species[0].Id;
                return Grazers.Births == 0 ? 0 : 3 * (Grazers.Births - 1) + 1;
            }
        }
        public event Action<AquaticSpeciesEvent>? SpeciesChanged;
        public bool HasLivingStock => Algae.RawOccupied + Grazers.RawOccupied > 0 || Shore?.HasLivingStock == true || diversity?.HasLivingStock == true || inheritance?.HasLivingStock == true
            || (hunters.Length != 0 && (hunters[0].Population.RawOccupied > 0 || hunters[1].Population.RawOccupied > 0));
        public event Action<FoodWebEvent>? Changed;
        /// <summary>Use the experimental grazing rule that accounts for grazers seeking the same algae during an interval.</summary>
        public bool EncounterLimitedGrazing { get; set; }
        public double DepthAt(int region) => Math.Max(0, waterline - elevation[region]);
        public FoodWebHabitat HabitatAt(int region) => Classify(DepthAt(region), exposed[regionBand[region]]);
        private static FoodWebHabitat Classify(double depth, double surface)
            => depth <= 0 ? FoodWebHabitat.Land : surface <= 0 ? FoodWebHabitat.IceOrDry
            : depth <= ShelfDepthKm ? FoodWebHabitat.Shelf : FoodWebHabitat.OpenWater;

        internal void Tick(int ageMyr, PlanetsHabitat climate, ReadOnlySpan<double> bandFood, int parentBands,
            double complexProduction, double tissueProduction, double unconsumedSupplyFraction,
            out double algalFoundingMass, out double grazerFoundingMass, double atmosphericOxidant = 0, double surfaceLight = 1, long? observationYear = null)
        {
            year = observationYear ?? ageMyr * 1_000_000L;
            if (openingSeaway) AdvanceSeaway(ageMyr);
            SeasonalFront?.Open();
            BeginCreviceTick();
            Array.Copy(exposed, lastExposed, BandCount);
            climate.BandSurfaceShare.CopyTo(exposed);
            lastWaterline = waterline;
            waterline = drift == null ? WaterlineForInventory(climate.SurfaceWaterInventory) : AdvanceDrift(ageMyr, climate.SurfaceWaterInventory);
            RefreshCrossings();
            RefreshWaterDiversions?.Invoke(year);
            algalFoundingMass = grazerFoundingMass = 0;
            if (!HasLivingStock && complexProduction <= 0 && tissueProduction <= 0)
            {
                ResetAbsentParent(Algae, false);
                ResetAbsentParent(Grazers, false);
                return;
            }
            double flux = initialFlux * (1 + brightening * ageMyr) * surfaceLight;
            double algaeWeights = 0, grazerWeights = 0;
            for (int i = 0; i < RegionCount; i++)
            {
                int band = regionBand[i];
                bool parentHere = (parentBands & (1 << band)) != 0;
                double surface = Math.Min(lastExposed[band], exposed[band]);
                double depth = Math.Min(lastWaterline, waterline) - elevation[i];
                // Phytoplankton use sunlight near the water surface even above a deep basin.
                // Shallow shelves receive more nutrients from the seabed than offshore surface water.
                double nutrientReturn = depth > 0 ? .24 + .76 / (1 + depth / ShelfDepthKm) : 0;
                double sunlight = Math.Min(1, flux * light[i]);
                double share = parentHere ? unconsumedSupplyFraction : 1;
                capacity[i] = .18 * bandFood[band] / regionsPerBand[band] * surface * share * nutrientReturn * sunlight;
                algalRate[i] = depth > 0 && surface > 0
                    ? .65 * climate.BandProductivity[band] * nutrientReturn * sunlight : 0;
                double algae = Algae.Stock[i];
                grazerRate[i] = depth > 0 && surface > 0 ? .72 * algae / (algae + .003 / RegionCount) : 0;
                algalSites[i] = parentHere && capacity[i] >= founderStock && algalRate[i] > AlgalUpkeep
                    ? capacity[i] : 0;
                grazerSites[i] = parentHere && Algae.Established[i] && grazerRate[i] * GrazingYield > GrazerUpkeep
                    ? algae : 0;
                algaeWeights += algalSites[i];
                grazerWeights += grazerSites[i];
            }

            // Founder material comes from the living parent in the global ecology. A founder that arrives
            // at this boundary starts feeding in the next interval, just like an immigrant.
            int newAlgae = ChooseOrigin(Algae, complexProduction, algalSites, algaeWeights);
            int newGrazer = ChooseOrigin(Grazers, tissueProduction, grazerSites, grazerWeights);
            if (HasLivingStock)
            {
                Feed();
                if (hunters.Length != 0 && (Grazers.RawOccupied > 0 || hunters[0].Population.RawOccupied > 0
                    || hunters[1].Population.RawOccupied > 0 || inheritance?.HasLivingStock == true))
                    AdvanceHunters();
                Disperse(Algae);
                Disperse(Grazers);
            }
            algalFoundingMass = DepositFounder(Algae, newAlgae);
            grazerFoundingMass = DepositFounder(Grazers, newGrazer);
            if (newGrazer >= 0 && Grazers.Births > 1)
                foreach (var hunter in hunters) hunter.Population.ResetOpportunity();
            if (Shore != null) AdvanceShore(Shore, climate, bandFood, parentBands, unconsumedSupplyFraction, flux);
            Commit(Algae, algalLoss);
            Commit(Grazers, grazerLoss);
            if (societies != null) FinishSettlementSeason(societies, atmosphericOxidant);
            if (pendingSplits.Count > 0) FinishIsolations();
            UpdatePopulationCounts();
        }

        private static void ResetAbsentParent(FoodWebPopulation population, bool hasParent)
        {
            if (!hasParent && population.HadParent) population.ResetOpportunity();
            population.HadParent = hasParent;
        }

        private int ChooseOrigin(FoodWebPopulation population, double parentProduction, double[] sites, double weight)
        {
            ResetAbsentParent(population, parentProduction > 0);
            if (population.RawOccupied != 0 || parentProduction < founderStock || weight <= 0) return -1;
            // Paid parental reproduction accumulates opportunities only while a viable site exists.
            // One mean opportunity per unit of newly synthesized ancestral biomass for either food strategy.
            population.OpportunityLeft -= parentProduction;
            if (population.OpportunityLeft > 0) return -1;
            return ChooseWeightedSite(population, sites, weight);
        }

        private static int ChooseWeightedSite(FoodWebPopulation population, double[] sites, double weight)
            => ChooseWeightedSite(population, sites, weight, out _);

        private static int ChooseWeightedSite(FoodWebPopulation population, double[] sites, double weight,
            out double withinSite)
        {
            double pick = population.Random.Uniform() * weight;
            int last = -1;
            withinSite = 0;
            for (int i = 0; i < sites.Length; i++)
            {
                if (sites[i] <= 0) continue;
                last = i;
                withinSite = pick;
                pick -= sites[i];
                if (pick <= 0) break;
            }
            if (last >= 0) withinSite = Math.Min(withinSite, sites[last]);
            population.ResetOpportunity();
            return last;
        }

        private double DepositFounder(FoodWebPopulation population, int region)
        {
            if (region < 0) return 0;
            population.Stock[region] += founderStock;
            population.Births++;
            Emit(population, region, "founder", "A living parent produced a daughter in suitable water.");
            return founderStock;
        }

        // Each grazer requests a meal based on starting food density. In the experiment,
        // repeated searches for the same food reduce the amount the group actually finds.
        private static double GrazerIntake(double food, double demand, bool encounterLimited)
            => encounterLimited && demand > 0
                ? food * (demand / (food + demand)) : Math.Min(food, demand);

        private void Feed()
        {
            for (int i = 0; i < RegionCount; i++)
            {
                double a = Algae.Stock[i], g = Grazers.Stock[i];
                if (hunters.Length != 0)
                {
                    grazerOpening[i] = g;
                    grazerSurplus[i] = 0;
                }
                if (Shore != null) Shore.AlgalSurplus[i] = Shore.GrazerSurplus[i] = 0;
                if (a + g == 0) continue;
                if (algalRate[i] <= 0)
                {
                    algalLoss[i] = grazerLoss[i] = DepthAt(i) <= 0 ? "Water retreated from the region."
                        : "No usable sunlit liquid remained for the interval.";
                    if (crevices != null)
                    {
                        crevices[i].HabitatRelease = crevices[i].Sheltered;
                        crevices[i].MatureSheltered = crevices[i].NewSheltered = crevices[i].Access = 0;
                    }
                    Algae.Stock[i] = Grazers.Stock[i] = 0;
                    continue;
                }
                double grown = Math.Min(a * algalRate[i], capacity[i]);
                double eaten = GrazerIntake(a, g * grazerRate[i], EncounterLimitedGrazing);
                double grazerGrowth = GrazingYield * eaten;
                double algalCost = Math.Min(a - eaten, a * AlgalUpkeep);
                // Each feeding interval spans a million years. An active grazer population
                // cannot persist through an entire interval with no food intake.
                double grazerCost = eaten == 0 ? g : g * GrazerUpkeep;
                double closingGrazers = g + grazerGrowth - grazerCost;
                if (crevices != null)
                {
                    closingGrazers = FeedCreviceGrazers(i, grazerGrowth, closingGrazers, eaten > 0);
                    if (eaten == 0) grazerCost = g - closingGrazers;
                }
                if (hunters.Length != 0)
                {
                    grazerSurplus[i] = grazerGrowth - grazerCost;
                    if (crevices != null) grazerSurplus[i] -= crevices[i].NewSheltered;
                }
                if (Shore != null)
                {
                    Shore.AlgalSurplus[i] = Math.Max(0, grown - eaten - algalCost);
                    Shore.GrazerSurplus[i] = Math.Max(0, grazerGrowth - grazerCost);
                }
                Algae.Stock[i] = a + grown - eaten - algalCost;
                Grazers.Stock[i] = closingGrazers;
                Algae.LocalGrowth[i] = Math.Max(0, Algae.LocalGrowth[i] + grown - algalCost - eaten);
                Grazers.LocalGrowth[i] = Math.Max(0, Grazers.LocalGrowth[i] + grazerGrowth - grazerCost);
                if (hunters.Length > 0) FlowerOrSpawn(false, i, grazerSurplus[i], algalRate[i] / (.20 + algalRate[i]), Grazers);
                if (Algae.Stock[i] < viableStock && a > 0)
                {
                    // Report which actual debit crossed the floor. Both losses may have contributed.
                    bool wouldSurviveWithoutGrazing = a + grown - a * AlgalUpkeep >= viableStock;
                    algalLoss[i] = eaten > 0 && wouldSurviveWithoutGrazing
                        ? "Grazers removed algae faster than local growth replaced them."
                        : "Local algal production could no longer cover upkeep.";
                }
                if (Grazers.Stock[i] < viableStock && g > 0 && grazerGrowth < grazerCost)
                    grazerLoss[i] = eaten == 0 ? "Grazers had no algal food left in this region."
                        : "Algal food could no longer cover grazer upkeep.";
            }
        }

        private void Disperse(FoodWebPopulation population, AquaticHunter? hunter = null, ShoreSpecies? shoreSpecies = null)
        {
            if (population.Count == 0) return;
            bool algae = population == Algae;
            bool mobileGrazers = population == Grazers && crevices != null;
            Array.Clear(population.Movement, 0, RegionCount);
            for (int i = 0; i < RegionCount; i++)
            {
                double stock = mobileGrazers ? MobileGrazers(i) : population.Stock[i];
                if (!population.Established[i] || stock < viableStock) continue;
                foreach (int target in neighbors[i])
                {
                    bool suitable = shoreSpecies != null ? shoreSpecies.Suitable[target]
                        : hunter != null ? hunter.CatchRate[target] * GrazingYield > hunter.Upkeep
                        : algae ? algalRate[target] > AlgalUpkeep && capacity[target] >= founderStock
                        : grazerRate[target] * GrazingYield > GrazerUpkeep;
                    if (!suitable) continue;
                    double targetStock = mobileGrazers ? MobileGrazers(target) : population.Stock[target];
                    double transfer = (hunter?.MovementFraction ?? .04) / neighbors[i].Length * (stock - targetStock);
                    if (transfer < viableStock) continue;
                    population.Movement[i] -= transfer;
                    population.Movement[target] += transfer;
                    if (earthworks != null) ObservePassageTransfer(population, i, target);
                    if (hunter != null && ObserveWedgeContacts)
                        OfferWedgeLesson(hunter, i, target, WedgeContact.Migration, transfer);
                }
            }
            var causes = shoreSpecies?.Loss ?? hunter?.Loss ?? (algae ? algalLoss : grazerLoss);
            for (int i = 0; i < RegionCount; i++)
            {
                double before = population.Stock[i];
                population.Stock[i] += population.Movement[i];
                if (before >= viableStock && population.Stock[i] < viableStock && population.Movement[i] < 0)
                    causes[i] = "Net dispersal to neighboring regions left too little biomass here.";
            }
        }

        private void Commit(FoodWebPopulation population, string[] causes, bool trackFailedOrigin = false, PlanetsAnimal? landAnimal = null,
            Func<int, bool>? protectResidents = null, int onlyRegion = -1)
        {
            bool previouslyOccupied = population.RawOccupied > 0;
            int end = onlyRegion < 0 ? RegionCount : onlyRegion + 1;
            for (int i = Math.Max(0, onlyRegion); i < end; i++)
            {
                double stock = population.Stock[i];
                if (stock <= 0 && !population.Present[i]) continue;
                if (stock < viableStock && !(stock > 0 && protectResidents?.Invoke(i) == true))
                {
                    population.Stock[i] = population.LocalGrowth[i] = 0;
                    if (population == Grazers && crevices != null)
                    {
                        crevices[i].CutoffLoss = crevices[i].Sheltered;
                        crevices[i].MatureSheltered = crevices[i].NewSheltered = 0;
                    }
                    if (trackFailedOrigin)
                    {
                        int h = population == hunters[0].Population ? 0 : 1;
                        foraging?.Routes[h].Forget(i);
                        if (stoneTrial != null) stoneTrial.Practices[h][i].Clear();
                    }
                    if (!population.Present[i]) continue;
                    population.RawOccupied--;
                    population.Present[i] = false;
                    bool established = population.Established[i];
                    if (established) population.Count--;
                    population.Established[i] = false;
                    Emit(population, i, established ? "lost" : "failed", causes[i], landAnimal);
                    continue;
                }
                if (!population.Present[i])
                {
                    population.Present[i] = true;
                    population.RawOccupied++;
                }
                if (population.Established[i] || stock < 2 * founderStock || population.LocalGrowth[i] < founderStock)
                    continue;
                population.Established[i] = population.Ever[i] = population.EstablishedThisOrigin = true;
                population.Count++;
                if (population.EstablishedYear < 0) population.EstablishedYear = year;
                Emit(population, i, "established", "Local feeding and reproduction sustained a population.", landAnimal);
            }
            population.PeakCount = Math.Max(population.PeakCount, population.Count);
            if (population.RawOccupied == 0 && (population.EstablishedThisOrigin || ((trackFailedOrigin || landAnimal != null) && previouslyOccupied)))
            {
                population.EstablishedThisOrigin = false;
                population.GlobalLosses++;
                Emit(population, -1, "global_loss", "The last occupied region lost this population.", landAnimal);
            }
        }

        private void Emit(FoodWebPopulation population, int region, string kind, string cause, PlanetsAnimal? landAnimal = null)
        {
            if (landAnimal != null)
            {
                LandSpeciesChanged?.Invoke(new PlanetsLandEvent(year, region, landAnimal, kind));
                return;
            }
            bool isBase = population == Algae || population == Grazers
                || population == Shore?.Plants.Population || population == Shore?.Grazers.Population;
            if (isBase ? Changed == null : SpeciesChanged == null) return;
            double depth = region >= 0 ? DepthAt(region) : 0;
            var prior = region >= 0
                ? Classify(Math.Max(0, lastWaterline - elevation[region]), lastExposed[regionBand[region]]) : FoodWebHabitat.Land;
            var change = new FoodWebEvent(year, region, population.Group, kind, cause,
                region >= 0 ? HabitatAt(region) : FoodWebHabitat.Land, prior, depth,
                region >= 0 ? population.Stock[region] : 0);
            if (isBase) Changed?.Invoke(change);
            else
            {
                var hunter = hunters[0].Population == population ? hunters[0] : hunters[1];
                SpeciesChanged?.Invoke(new AquaticSpeciesEvent(change, hunter));
            }
        }
    }
}
