using System;

namespace HeatonLife.Planet
{
    /// <summary>Locally produced working materials in absolute planetary stock units.
    /// "Oxidant" is the ecology's dimensionless atmospheric supply index, not an oxygen percentage.</summary>
    public sealed partial class PlanetsMetalworking
    {
        public double WaterDepthKm { get; internal set; }
        /// <summary>Dry region used by a shelf crew, or -1 without a shore site.</summary>
        public int ShoreRegion { get; internal set; } = -1;
        public bool HasShoreKiln => ShoreRegion >= 0 && hearthCapacity > 0;
        internal int shoreOrigin = -1;
        public double ShoreFreightUsed { get; internal set; }
        public double ConductorMass { get; internal set; }
        public double InsulatorMass { get; internal set; }
        public double SeasonedFuel { get; internal set; }
        internal double greenFuel, hearthCapacity;
        internal long? lastWorkYear, requestedYear;
        internal double quotedMetal, quotedInsulation;
        /// <summary>Worn electrical metal awaiting paid sorting, in absolute units.</summary>
        public double ScrapMetal { get; internal set; }
        /// <summary>Cumulative conductor recovered from retired equipment.</summary>
        public double RecycledMetal { get; internal set; }
        internal double regulatorMetal;
        public double NativeMetalRecovered { get; internal set; }
        public double SmeltedMetal { get; internal set; }
        public double FiredCeramic { get; internal set; }
        public double FuelGathered { get; internal set; }
        public double FuelBurned { get; internal set; }
        public long? FirstColdWorkedYear { get; internal set; }
        public long? FirstFiringYear { get; internal set; }
        public long? FirstSmeltYear { get; internal set; }
    }

    public sealed partial class PlanetsIndustry
    {
        private PlanetsMetalworking? metalworking;
        public PlanetsMetalworking? Metalworking => metalworking;
        internal PlanetsMetalworking ConfigureMetalworking(double depthKm)
        {
            metalworking ??= new PlanetsMetalworking();
            metalworking.WaterDepthKm = depthKm;
            return metalworking;
        }

        // An enquiry is bounded by both markets' free freight and the buyer's
        // uncommitted food. Only a later delivery transfers a material or payment.
        internal static void QuoteShoreMaterials(PlanetsIndustry dry, PlanetsIndustry wet, long year)
        {
            var shop = dry.metalworking;
            if (shop == null || shop.WaterDepthKm > 0 || wet.metalworking == null ||
                wet.metalworking.WaterDepthKm <= 0 || dry.sitePopulation <= 0 || wet.sitePopulation <= 0) return;
            double freight = .5 * Math.Min(dry.freight * dry.sitePopulation, wet.freight * wet.sitePopulation);
            double budget = Math.Min(freight, Math.Min(Math.Max(0, wet.food - wet.foodForSale) * wet.sitePopulation,
                Math.Max(0, 1 - dry.food) * dry.sitePopulation));
            if (budget <= 0) return;
            if (shop.requestedYear != year) shop.quotedInsulation = shop.quotedMetal = 0;
            shop.requestedYear = year;
            double sleeve = Math.Min(budget, wet.UnfilledInsulatorOrder);
            shop.quotedInsulation = Math.Max(shop.quotedInsulation, sleeve);
            shop.quotedMetal = Math.Max(shop.quotedMetal, Math.Min(budget - sleeve, wet.UnfilledConductorOrder));
        }

        // This work is done after today's electrical workshop orders. Its products
        // are available for trade now or for local installation on the next update.
        internal double WorkMinerals(long year, double oxidant, bool exposedDryGround,
            double plantGrowthAvailable, ref double nativeMetalInGround,
            int shoreRegion = -1, int shoreOrigin = -1)
        {
            var shop = metalworking;
            if (shop == null || sitePopulation <= 0) return 0;
            if (shop.ShoreRegion != shoreRegion || shop.shoreOrigin != shoreOrigin)
            {
                // A flooded or relocated hearth cannot bring its fuel pile with it.
                shop.hearthCapacity = shop.greenFuel = shop.SeasonedFuel = 0;
                shop.ShoreRegion = shoreRegion;
                shop.shoreOrigin = shoreOrigin;
            }
            long elapsed = shop.lastWorkYear.HasValue && shop.lastWorkYear.Value != PreviousRound(year)
                ? Math.Max(2, (year - shop.lastWorkYear.Value) / 1_000_000) : 1;
            shop.lastWorkYear = year;
            shop.hearthCapacity *= DetMath.Pow(.96, elapsed);
            shop.SeasonedFuel *= DetMath.Pow(.9, elapsed);
            if (exposedDryGround && elapsed == 1) shop.SeasonedFuel += .65 * shop.greenFuel;
            shop.greenFuel = 0;
            if (PhysicalTrades == 0 && previousTrade <= 0 && confirmedPredictions < 2) return 0;

            // Reclaim worn parts after the shift, before ordering new metal.
            if (shop.ScrapMetal > 0)
            {
                double scrap = Math.Min(shop.ScrapMetal, .25 * AvailableFittingLabor / .80 * sitePopulation);
                if (scrap > 0 && PayDesignWork(.80 * scrap / sitePopulation, 0))
                {
                    double recovered = .5 * scrap;
                    shop.ScrapMetal -= scrap;
                    shop.RecycledMetal += recovered;
                    shop.ConductorMass += recovered;
                    if (electricalMaterials != null)
                        electricalMaterials.UnfilledConductor = Math.Max(0, UnfilledConductorOrder - recovered);
                }
            }

            // A funded workshop can prospect ahead of a tested generator design.
            // Grow inventory for real unfilled installations, wear on existing plant
            // and recent customers with both payment and transport. An idle farming
            // community has no reason to divert its food or crew into electrical supplies.
            bool recent = shop.requestedYear == PreviousRound(year);
            double metalTarget = shop.ConductorMass + UnfilledConductorOrder +
                (recent ? shop.quotedMetal : 0);
            double insulatorTarget = shop.InsulatorMass + UnfilledInsulatorOrder +
                (recent ? shop.quotedInsulation : 0);
            if (confirmedPredictions >= 2 && school != null)
            {
                metalTarget = Math.Max(metalTarget, (.002 + .036 * generator) * sitePopulation);
                if (shop.WaterDepthKm > 0)
                    insulatorTarget = Math.Max(insulatorTarget, .02 * generator * sitePopulation);
            }
            // A trading workshop replenishes inputs against its actual turnover. Hold up to
            // two recent freight loads of durable working metal and one of fired ceramic.
            // Food, crew, ore and fuel are still paid when it makes each batch.
            double turnover = Math.Min(previousTrade, .03) * sitePopulation;
            metalTarget = Math.Max(metalTarget, 2 * turnover);
            insulatorTarget = Math.Max(insulatorTarget, turnover);
            double wantedMetal = Math.Max(0, metalTarget - shop.ConductorMass);
            const double nativeYield = .10; // a selected sample of already mineralized rock
            double selected = Math.Min(Math.Min(nativeMetalInGround, wantedMetal) / nativeYield,
                Math.Min(.30 * AvailableShopOre, .25 * AvailableFittingLabor / .80) * sitePopulation);
            if (selected > 0 && PayDesignWork(.80 * selected / sitePopulation, selected / sitePopulation))
            {
                double copper = Math.Min(nativeMetalInGround, selected * nativeYield);
                nativeMetalInGround -= copper;
                shop.ConductorMass += copper;
                shop.NativeMetalRecovered += copper;
                shop.FirstColdWorkedYear ??= year;
                wantedMetal = Math.Max(0, wantedMetal - copper);
                if (shoreRegion >= 0 && electricalMaterials != null)
                    electricalMaterials.UnfilledConductor = Math.Max(0, UnfilledConductorOrder - copper);
            }

            // An open hearth requires air and dry ground on both sides of the
            // climate interval. A rich mineral deposit or a hot ocean cannot light it.
            bool outpost = shoreRegion >= 0;
            if (!exposedDryGround || (shop.WaterDepthKm > 0 && !outpost) || oxidant <= .15) return 0;
            double air = Math.Min(1, (oxidant - .15) / .45);
            const double oreToCopper = .16, clayToSleeve = .40;
            double wantedCeramic = outpost ? UnfilledInsulatorOrder : Math.Max(0, insulatorTarget - shop.InsulatorMass);
            double metalBatch = (outpost ? UnfilledConductorOrder : wantedMetal) / oreToCopper;
            double ceramicBatch = wantedCeramic / clayToSleeve;
            double wantedBatch = metalBatch + ceramicBatch;
            if (wantedBatch <= 0) return 0;
            double openingHearth = shop.hearthCapacity;
            double lining = Math.Min(Math.Max(0, Math.Min(wantedBatch, .035 * sitePopulation) - openingHearth),
                sitePopulation * Math.Min(.18 * AvailableFittingLabor / 1.2, .22 * AvailableShopOre));
            if (outpost) lining = Math.Min(lining, freight * sitePopulation);
            if (lining > 0 && PayDesignWork(1.2 * lining / sitePopulation, lining / sitePopulation))
            {
                shop.hearthCapacity += lining;
                if (outpost)
                {
                    freight = Math.Max(0, freight - lining / sitePopulation);
                    shop.ShoreFreightUsed += lining;
                }
            }

            // Dried carbonaceous fuel supplies both heat and the reducing material.
            // Raw ore and clay enter separate batches. Opening fuel and previously
            // built kiln capacity bound output even when this shift builds more.
            double fuelPerBatch = 2.5 / air;
            double ignitionFuel = .12 * openingHearth / air;
            double hotFuel = Math.Max(0, shop.SeasonedFuel - ignitionFuel);
            double charge = Math.Min(wantedBatch, Math.Min(openingHearth, hotFuel / fuelPerBatch));
            charge = Math.Min(charge, sitePopulation * Math.Min(.5 * AvailableShopOre, .4 * AvailableFittingLabor / .65));
            // At a shoreline furnace, ship clay first. Outbound ore and the
            // returning metal then share what remains of the same freight budget.
            double clay, oreCharge;
            if (outpost)
            {
                double capacity = freight * sitePopulation;
                clay = Math.Min(Math.Min(charge, ceramicBatch), capacity / (1 + clayToSleeve));
                double remaining = Math.Max(0, capacity - (1 + clayToSleeve) * clay);
                oreCharge = Math.Min(Math.Min(charge - clay, metalBatch), remaining / (1 + oreToCopper));
                charge = clay + oreCharge;
            }
            else
            {
                oreCharge = charge * (metalBatch / wantedBatch);
                clay = charge - oreCharge;
            }
            if (charge > 0 && PayDesignWork(.65 * charge / sitePopulation, charge / sitePopulation))
            {
                double fuel = Math.Min(shop.SeasonedFuel, ignitionFuel + charge * fuelPerBatch);
                shop.SeasonedFuel -= fuel;
                shop.FuelBurned += fuel;
                double copper = oreToCopper * oreCharge;
                double ceramic = clayToSleeve * clay;
                shop.SmeltedMetal += copper;
                shop.ConductorMass += copper;
                shop.FiredCeramic += ceramic;
                shop.InsulatorMass += ceramic;
                if (outpost)
                {
                    double haul = (1 + clayToSleeve) * clay + (1 + oreToCopper) * oreCharge;
                    freight = Math.Max(0, freight - haul / sitePopulation);
                    shop.ShoreFreightUsed += haul;
                    electricalMaterials!.UnfilledConductor = Math.Max(0, UnfilledConductorOrder - copper);
                    electricalMaterials.UnfilledInsulator = Math.Max(0, UnfilledInsulatorOrder - ceramic);
                }
                shop.FirstFiringYear ??= year;
                if (copper > 0) shop.FirstSmeltYear ??= year;
            }

            double plannedFuel = .12 * shop.hearthCapacity / air + fuelPerBatch * Math.Min(shop.hearthCapacity, wantedBatch);
            double gather = Math.Min(Math.Max(0, (plannedFuel - shop.SeasonedFuel) / .65),
                Math.Min(plantGrowthAvailable, .25 * AvailableFittingLabor * sitePopulation / .40));
            if (gather <= 0 || !PayDesignWork(.40 * gather / sitePopulation, 0)) return 0;
            shop.greenFuel = gather;
            shop.FuelGathered += gather;
            return gather;
        }
    }
}
