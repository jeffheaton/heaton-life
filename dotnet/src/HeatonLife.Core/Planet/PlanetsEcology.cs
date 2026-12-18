using System;

namespace HeatonLife.Planet
{
    /// <summary>Global ecology from a hot, lifeless planet onward. Stocks are normalized to planetary area and ecology and civilization share one timeline.</summary>
    public sealed partial class PlanetsEcology
    {
        private const long MillionYears = 1_000_000;
        private const double FoundingStock = 0.0000001;
        private const double ViableStock = FoundingStock * .01;
        private const double FeedingShare = .6;
        // Median wait at whole-planet habitat coverage, in Myr.
        public const double DefaultOriginMedianMyr = 6;
        // Mean amount of parental biomass synthesized between body-plan innovations.
        public const double DefaultInnovationBiomass = 5;

        private readonly PlanetsHabitat habitat;
        private PlanetsMicrobialWeb? microbes;
        public PlanetsMicrobialWeb? Microbes => microbes;
        public void EnableMicrobialWeb()
        {
            if (FoodWeb == null) throw new InvalidOperationException("The microbial web requires an active food web.");
            microbes ??= new PlanetsMicrobialWeb(FoodWeb.EvolutionSeed);
        }
        private readonly Pcg32 originRandom, mutationRandom;
        private readonly double originMean, innovationBiomass;
        private double originWait, mutationWait;
        private double microbe, compartment, feeders, supports, oxidant;
        private const int Bands = 12;
        private readonly double[] previousArea = new double[Bands], previousQuality = new double[Bands];
        private readonly double[] activeArea = new double[Bands], activeFood = new double[Bands];
        private int occupiedBands, founderBand;
        public int FirstOriginBand { get; private set; } = -1;
        private double compartmentFounder, tissueFounder;
        private int tissueParentCohort;
        private bool tissueParentQualified;
        private bool microbialBranch, reproducingCompartments, reproducingTissue, qualifiedComplexCells;
        private int livingHabitatMyr, lastTick;

        /// <summary>Regional algae and grazers in histories started with WithFoodWeb.</summary>
        public PlanetsFoodWeb? FoodWeb { get; private set; }

        /// <summary>Start a lifeless formation history with regional producer and consumer populations enabled.</summary>
        public static PlanetsEcology WithFoodWeb(PlanetConfig config, int seed)
        {
            var world = new PlanetsEcology(config, seed);
            world.FoodWeb = new PlanetsFoodWeb(config, seed);
            return world;
        }

        /// <summary>Run the same food web with locally branching aquatic animal species enabled.</summary>
        public static PlanetsEcology WithAquaticSpecies(PlanetConfig config, int seed) => WithAquaticSpecies(config, seed, false);

        private static PlanetsEcology WithAquaticSpecies(PlanetConfig config, int seed, bool legacyCarbon)
        {
            var world = new PlanetsEcology(config, seed, DefaultOriginMedianMyr, DefaultInnovationBiomass, legacyCarbon);
            world.FoodWeb = new PlanetsFoodWeb(config, seed, true);
            return world;
        }

        /// <summary>Start at formation with shore plants and grazers, local wedge discovery and contact-based learning.</summary>
        public static PlanetsEcology WithCoastalCommunities(PlanetConfig config, int seed) => WithCoastalCommunities(config, seed, false);

        internal static PlanetsEcology WithCoastalCommunities(PlanetConfig config, int seed, bool legacyCarbon)
        {
            var world = WithAquaticSpecies(config, seed, legacyCarbon);
            var web = world.FoodWeb!;
            web.EnableShoreFoodWeb();
            web.SetStoneTrial(true);
            web.SetStoneTeaching(true);
            world.EnableMicrobialWeb();
            web.EnableDiversity();
            web.EnableSocieties();
            if (config.opening != null) world.OpenSurvey(config);
            return world;
        }

        /// <summary>Age at which this history began tracking volcanic carbon and weathering.</summary>
        public long CarbonHistoryStartYear => habitat.CarbonStartTick * MillionYears;

        /// <summary>Initialize the missing carbon account after a legacy checkpoint has been verified.</summary>
        public void RestoreLegacyCarbon(PlanetConfig config)
        {
            if (config == null) throw new ArgumentNullException(nameof(config));
            habitat.RestoreLegacyCarbon(config, lastTick);
        }

        public long AgeYears { get; private set; }
        public long HabitableYear { get; private set; } = -1;
        public long MicrobialYear { get; private set; } = -1;
        public long SustainedYear { get; private set; } = -1;
        public long ComplexCellsYear { get; private set; } = -1;
        public long ComplexMulticellularityYear { get; private set; } = -1;
        public bool Habitable => HabitableYear >= 0;
        public bool Microbial => MicrobialYear >= 0;
        public bool Sustained => SustainedYear >= 0;
        public bool ComplexCells => ComplexCellsYear >= 0;
        public bool ComplexMulticellularity => ComplexMulticellularityYear >= 0;
        public int Origins { get; private set; }
        public int CompartmentBuds { get; private set; }
        public int TissueBuds { get; private set; }

        public PlanetsEcology(PlanetConfig config, int seed)
            : this(config, seed, DefaultOriginMedianMyr, DefaultInnovationBiomass) { }

        public PlanetsEcology(PlanetConfig config, int seed, double originMedianMyr, double innovationBiomass)
            : this(config, seed, originMedianMyr, innovationBiomass, false) { }

        internal PlanetsEcology(PlanetConfig config, int seed, double originMedianMyr, double innovationBiomass, bool legacyCarbon)
        {
            if (config == null) throw new ArgumentNullException(nameof(config));
            Physics.Validate(config);
            waterReserveCapacity = config.water_reserve_years * BasicFreshwater;
            if (!(originMedianMyr > 0 && originMedianMyr < double.PositiveInfinity))
                throw new ArgumentOutOfRangeException(nameof(originMedianMyr));
            if (!(innovationBiomass > 0 && innovationBiomass < double.PositiveInfinity))
                throw new ArgumentOutOfRangeException(nameof(innovationBiomass));
            habitat = new PlanetsHabitat(config, seed, config.mass_earth, legacyCarbon);
            habitat.Update(0);
            ClimateHistory = climateSamples.AsReadOnly();
            ClimateEvents = climateEvents.AsReadOnly();
            StartClimateHistory(config, false);
            RecordBiosphere(AgeYears);
            for (int i = 0; i < Bands; i++)
            {
                previousArea[i] = habitat.BandHabitat[i];
                previousQuality[i] = habitat.BandProductivity[i];
            }
            originMean = originMedianMyr / DetMath.Log(2);
            this.innovationBiomass = innovationBiomass;
            originRandom = new Pcg32(unchecked((ulong)seed), 401);
            mutationRandom = new Pcg32(unchecked((ulong)seed), 402);
            conflictRandom = new Pcg32(unchecked((ulong)seed), 447);
            originWait = -DetMath.Log(originRandom.Uniform()) * originMean;
            mutationWait = -DetMath.Log(mutationRandom.Uniform()) * innovationBiomass;
        }

        public void AdvanceTo(long ageYears)
        {
            if (ageYears < AgeYears || ageYears > Engine.MaxYear) throw new ArgumentOutOfRangeException(nameof(ageYears));
            // External changes can arrive between advances. Refresh at the next
            // opening without disrupting the projection of a partial interval.
            FoodWeb?.InvalidateHouseholds();
            if (sunlightEndYear > 0 && sunlightEndYear <= ageYears)
            {
                AdvanceThrough(sunlightEndYear);
                RestoreSunlight();
            }
            AdvanceThrough(ageYears);
        }

        private void AdvanceThrough(long ageYears)
        {
            if (exchanges != null)
                for (long due = NextExchangeYear(ageYears); due <= ageYears; due = NextExchangeYear(ageYears))
                {
                    AdvanceThroughCheckpoints(due);
                    AdvanceShortExchanges(due);
                }
            AdvanceThroughCheckpoints(ageYears);
        }

        private void AdvanceThroughCheckpoints(long ageYears)
        {
            while (nextSettlementCheckpoint < SettlementCheckpoints.Length)
            {
                long checkpoint = settlementObservationYear + SettlementCheckpoints[nextSettlementCheckpoint];
                if (checkpoint > ageYears) break;
                AdvanceCore(checkpoint);
                bool delivered = AdvanceScheduledFoodRoutes(checkpoint);
                delivered |= FoodWeb?.DistributeRelief(checkpoint) == true;
                PlanCivilWater(checkpoint);
                delivered |= FoodWeb?.RelocateHouseholds(checkpoint, null, AvailableFreshwater) == true;
                if (delivered) ResetSettlementFood(checkpoint);
                else UpdateWaterReserves(checkpoint);
                DiscoverConflicts(checkpoint, null);
                transientCensus = false;
                nextSettlementCheckpoint++;
            }
            AdvanceCore(ageYears);
        }

        private long NextProductionBoundary()
        {
            long sample = (lastTick + 1L) * MillionYears;
            // A short disaster must finish before the next geological production update.
            if (impacts != null && sample < impacts.Start + ChicxulubForcing.ClearingYears && impacts.Transmission(sample) < 1)
                sample = impacts.Start + ChicxulubForcing.ClearingYears;
            return AfterDisasterClearing(sample);
        }

        private bool GlobalSupplyCheck(long year) => year == NextProductionBoundary() ||
            nextSettlementCheckpoint < SettlementCheckpoints.Length &&
            year == settlementObservationYear + SettlementCheckpoints[nextSettlementCheckpoint];

        private void AdvanceCore(long ageYears)
        {
            if (ageYears == AgeYears) return;
            if (transientCensus)
            {
                biosphereSamples.RemoveLast();
                transientCensus = false;
            }
            FoodWeb?.Societies?.Service.Invalidate();
            int targetTick = (int)(ageYears / MillionYears);
            while (lastTick < targetTick || NextCivilizationYear <= ageYears || nextRangeYear <= ageYears)
            {
                long sample = NextProductionBoundary();
                if (nextRangeYear < sample && nextRangeYear < NextCivilizationYear && nextRangeYear <= ageYears)
                {
                    AdvanceRange(nextRangeYear);
                    continue;
                }
                if (NextCivilizationYear < sample && NextCivilizationYear <= ageYears)
                {
                    AdvanceWorkshops(NextCivilizationYear);
                    continue;
                }
                if (sample > ageYears) break;
                AdvanceDisturbances(sample, production: true);
                if (NextProductionBoundary() > sample) continue; // A war may have started a new multi-year disaster.
                FoodWeb?.EndPlantRecovery(); // The ecological step resumes ordinary growth and plate transport.
                EndServiceRecovery(); // Ordinary industrial production now operates every surviving settlement.
                ObserveClimateTick(++lastTick, sample);
                ProcessProductionExchanges(sample);
                AdvanceScheduledFoodRoutes(sample);
                FoodWeb?.DistributeRelief(sample);
                PlanCivilWater(sample);
                FoodWeb?.RelocateHouseholds(sample, null, AvailableFreshwater);
                ResetSettlementFood(sample);
                if (pendingGifts != null) ObserveGiftRecipients(sample);
                DiscoverConflicts(sample, null);
                ScheduleWorkshops(sample);
                ScheduleRange(sample);
            }
            AdvanceDisturbances(ageYears);
            AgeYears = ageYears;
            if ((rangeOrigin >= 0 || FoodWeb?.Societies?.Settlements.Count > 0 || FoodWeb?.PlantRecoverySinceTick == true) &&
                biosphereSamples[biosphereSamples.Count - 1].Year != ageYears)
            {
                RecordBiosphere(ageYears, transient: true);
                transientCensus = true;
            }
        }

        private void Tick(int ageMyr, long year)
        {
            double surfaceLight = CloseImpactLightBudget();
            // Sampling both climate boundaries prevents a short-lived opening from receiving a full interval's credit.
            int suitableBands = 0;
            double originArea = 0, oldOccupied = 0, retainedOccupied = 0;
            for (int i = 0; i < Bands; i++)
            {
                double area = Math.Min(previousArea[i], habitat.BandHabitat[i]) / Bands;
                double quality = Math.Min(previousQuality[i], habitat.BandProductivity[i]);
                activeArea[i] = area;
                activeFood[i] = area * quality;
                if (surfaceLight < 1)
                    activeFood[i] *= 1 - (1 - surfaceLight) * habitat.BandSurfaceShare[i] * (1 - habitat.SurfaceMineralShare(ageMyr));
                int bit = 1 << i;
                // A founder needs enough energy to replace upkeep and enough local supply to pay its startup cost.
                if (.55 * quality > .04 && .18 * activeFood[i] >= FoundingStock)
                {
                    suitableBands |= bit;
                    originArea += activeArea[i];
                }
                if ((occupiedBands & bit) != 0)
                {
                    oldOccupied += previousArea[i];
                    if ((suitableBands & bit) != 0) retainedOccupied += previousArea[i];
                }
                previousArea[i] = habitat.BandHabitat[i];
                previousQuality[i] = habitat.BandProductivity[i];
            }
            if (suitableBands != 0 && !Habitable) HabitableYear = year;
            if ((occupiedBands & suitableBands) != occupiedBands)
            {
                double retained = oldOccupied > 0 ? retainedOccupied / oldOccupied : 0;
                microbes?.RetainHabitat(retained, year);
                microbe *= retained; compartment *= retained; feeders *= retained; supports *= retained;
                occupiedBands &= suitableBands;
                if (occupiedBands == 0) EndBiosphere();
            }
            // Existing colonies can occupy an adjacent wet band in a Myr. Disconnected refuges require a new origin.
            if (microbialBranch)
                occupiedBands |= ((occupiedBands << 1) | (occupiedBands >> 1)) & suitableBands;
            double startup = 0;
            if (occupiedBands == 0 && originArea > 0 && FoodWeb?.HasLivingStock != true)
            {
                originWait -= originArea;
                if (originWait <= 0)
                {
                    double choice = originRandom.Uniform() * originArea;
                    for (int i = 0; i < Bands; i++)
                    {
                        int bit = 1 << i;
                        if ((suitableBands & bit) == 0) continue;
                        choice -= activeArea[i];
                        if (choice > 0) continue;
                        occupiedBands = bit;
                        founderBand = i;
                        break;
                    }
                    startup = microbe = FoundingStock;
                    microbes?.Start(year, habitat.BandSurfaceShare[founderBand]);
                    Origins++;
                    originWait = -DetMath.Log(originRandom.Uniform()) * originMean;
                }
            }

            int livingBands = 0;
            double localArea = 0, localFood = 0, surfaceFood = 0;
            for (int i = 0; i < Bands; i++)
            {
                if ((occupiedBands & (1 << i)) == 0) continue;
                livingBands++;
                localArea += activeArea[i];
                localFood += activeFood[i];
                surfaceFood += activeFood[i] * habitat.BandSurfaceShare[i];
            }
            // Only the light-fed share of exposed-water food contributes to oxygen.
            // Rock-fed communities can occupy the seafloor beneath a temperate ocean.
            surfaceFood *= 1 - habitat.SurfaceMineralShare(ageMyr);
            double qualityHere = localArea > 0 ? localFood / localArea : 0;
            // Nutrient and energy flux into occupied habitats bounds new biomass.
            double supply = Math.Max(0, .18 * localFood - startup);
            // Complex cells gain from aerobic energy capture. A tissue's feeding cells collect food
            // and its supporting cells transport it. Without both, tissue capture ceases.
            double functionalTissue = Math.Min(feeders / FeedingShare, supports / (1 - FeedingShare));
            // Mineral electron acceptors at the rock-water boundary can support respiration in a dark refuge.
            // Their return saturates with local chemical productivity and draws on the same finite food flux.
            double chemicalFraction = localFood > 0 ? Math.Max(0, 1 - surfaceFood / localFood) : 0;
            double mineralRedox = chemicalFraction * qualityHere / (.12 + qualityHere);
            double redox = oxidant + (1 - oxidant) * mineralRedox;
            double cellEfficiency = 1 + 2.2 * redox;
            double basicDemand = microbe * .55 * qualityHere;
            double complexDemand = compartment * .55 * qualityHere * cellEfficiency;
            double tissueDemand = functionalTissue * .55 * qualityHere * cellEfficiency * (1 + redox * qualityHere);
            double demand = basicDemand + complexDemand + tissueDemand;
            // Small cells can collect dissolved nutrients in fine pores that a large cell or
            // multicellular body cannot enter. Debit that intake before open-water competition.
            double poreFood = microbes != null && complexDemand + tissueDemand > 0
                ? Math.Min(.20 * basicDemand, .08 * supply) : 0;
            double sharedSupply = supply - poreFood;
            double sharedDemand = demand - poreFood;
            double available = sharedDemand > 0 ? sharedSupply / (sharedSupply + sharedDemand) : 0;
            double basicFood = poreFood + (basicDemand - poreFood) * available;
            double complexFood = complexDemand * available;
            double tissueFood = tissueDemand * available;
            // Only the share of primary production supplied by surface light builds this oxidant reservoir.
            double sunlitFood = localFood > 0 ? (basicFood + complexFood + tissueFood) * (surfaceFood / localFood) : 0;
            oxidant += .005 * (sunlitFood / (.004 + sunlitFood) - oxidant);

            microbe = microbes == null ? LivePrimary(microbe, basicFood)
                : microbes.Feed(year, microbe, basicFood, complexFood, 1 - chemicalFraction,
                    reproducingCompartments, ref compartment, feeders + supports);
            compartment = Live(compartment, complexFood, .075);
            feeders = Live(feeders, tissueFood * FeedingShare, .09);
            supports = Live(supports, tissueFood * (1 - FeedingShare), .105);
            // A failed tissue loses the partner function too. Residual stocks below viability are recycled.
            if (feeders == 0 || supports == 0) feeders = supports = 0;

            if (!microbialBranch && microbe >= 2 * FoundingStock)
            {
                microbialBranch = true;
                if (!Microbial)
                {
                    MicrobialYear = year;
                    FirstOriginBand = founderBand;
                }
            }
            if (compartment > 0 && compartment >= 2 * compartmentFounder) reproducingCompartments = true;
            if (feeders > 0 && feeders >= 2 * FeedingShare * tissueFounder &&
                supports >= 2 * (1 - FeedingShare) * tissueFounder) reproducingTissue = true;

            livingHabitatMyr = microbialBranch && occupiedBands != 0 ? livingHabitatMyr + 1 : 0;
            if (livingHabitatMyr > 100)
            {
                if (!Sustained) SustainedYear = year;
                if (compartment > 0 && reproducingCompartments)
                {
                    qualifiedComplexCells = true;
                    if (tissueParentCohort == CompartmentBuds) tissueParentQualified = true;
                    if (!ComplexCells) ComplexCellsYear = year;
                }
                if (tissueParentQualified && feeders > 0 && reproducingTissue && !ComplexMulticellularity)
                    ComplexMulticellularityYear = year;
            }

            if (FoodWeb != null)
            {
                // Pay founders from their living parents. Only unused primary production in
                // occupied bands is available to the algae. Grazers must eat regional algae.
                double budget = .18 * localFood;
                double remaining = Math.Max(0, supply - basicFood - complexFood - tissueFood);
                double unused = budget > 0 ? Math.Min(1, remaining / budget) : 0;
                double algalParent = qualifiedComplexCells && reproducingCompartments
                    ? Math.Min(complexFood, .25 * compartment) : 0;
                double grazerParent = tissueParentQualified && reproducingTissue
                    ? Math.Min(tissueFood, .25 * Math.Min(feeders / FeedingShare, supports / (1 - FeedingShare))) : 0;
                FoodWeb.Tick(ageMyr, habitat, activeFood, occupiedBands, algalParent, grazerParent,
                    unused, out double algalFounder, out double grazerFounder, oxidant, surfaceLight, year);
                compartment -= algalFounder;
                feeders -= FeedingShare * grazerFounder;
                supports -= (1 - FeedingShare) * grazerFounder;
            }

            // Divisions in a well-fed parental population expose inherited changes. Both body plans
            // use the same innovation rate per unit of newly synthesized parental biomass.
            double basicDivisions = microbialBranch && compartment == 0 && microbe >= 4 * FoundingStock ? basicFood : 0;
            double complexDivisions = reproducingCompartments && feeders == 0 && compartment >= 4 * FoundingStock ? complexFood : 0;
            double opportunities = basicDivisions + complexDivisions;
            mutationWait -= opportunities;
            if (opportunities > 0 && mutationWait <= 0)
            {
                if (mutationRandom.Uniform() * opportunities < basicDivisions)
                {
                    // A new trait arises in one patch. During a million-year interval,
                    // descendants of the first changed cell can use a share of that
                    // patch's actual parental divisions. Charge them to their parent.
                    compartmentFounder = FoundingCohort(microbe, basicDivisions, livingBands);
                    microbe -= compartmentFounder;
                    compartment = compartmentFounder;
                    reproducingCompartments = qualifiedComplexCells = false;
                    CompartmentBuds++;
                }
                else
                {
                    tissueFounder = FoundingCohort(compartment, complexDivisions, livingBands);
                    compartment -= tissueFounder;
                    feeders = tissueFounder * FeedingShare;
                    supports = tissueFounder * (1 - FeedingShare);
                    tissueParentCohort = CompartmentBuds;
                    tissueParentQualified = qualifiedComplexCells;
                    reproducingTissue = false;
                    TissueBuds++;
                }
                mutationWait = -DetMath.Log(mutationRandom.Uniform()) * innovationBiomass;
            }

            microbes?.PartitionPrimary(microbe);
            if (occupiedBands != 0 && microbe + compartment + feeders + supports == 0) EndBiosphere();
        }

        private static double FoundingCohort(double parent, double synthesis, int patches) =>
            Math.Min(.05 * parent, Math.Max(FoundingStock, .05 * synthesis / patches));

        private void EndBiosphere()
        {
            microbes?.RetainHabitat(0, AgeYears);
            occupiedBands = 0;
            microbe = compartment = feeders = supports = 0;
            microbialBranch = reproducingCompartments = reproducingTissue = false;
            qualifiedComplexCells = tissueParentQualified = false;
            livingHabitatMyr = 0;
            mutationWait = -DetMath.Log(mutationRandom.Uniform()) * innovationBiomass;
        }

        internal static double LivePrimary(double stock, double food) => Live(stock, food, .04);

        private static double Live(double stock, double assimilated, double maintenance)
        {
            double next = stock * (1 - maintenance) + assimilated;
            return next >= ViableStock ? next : 0;
        }
    }
}
