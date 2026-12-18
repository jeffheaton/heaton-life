using System;

namespace HeatonLife.Planet
{
    /// <summary>Masses actually removed from these two settlements and delivered to one another.</summary>
    public readonly partial struct PlanetsShipment
    {
        public readonly int Peer;
        public readonly double Food, Ore;
        public readonly bool SentFood;
        internal PlanetsShipment(int peer, double food, double ore, bool sentFood)
        { Peer = peer; Food = food; Ore = ore; SentFood = sentFood; }
    }

    /// <summary>Settlement workshop and market. Goods, work, plant and power are per unit of local
    /// population. Local operators, a separate power source, and a live two-way link are required to
    /// operate a computer network. Millwrights must teach and physically reproduce a working design.</summary>
    public sealed partial class PlanetsIndustry
    {
        private const double MinimumShipment = 1e-8;
        private double ore, food, instrument, generator, machine, circuits, computer;
        private double freight, labor, electricity, sitePopulation, marketPrice;
        private double measuredResistance, oreForSale, foodForSale;
        private bool measuredBefore, alternateLoad, needsCrew;
        private int confirmedPredictions, ledger, region;
        private double previousTrade;
        private PlanetsShipment[]? shipments;
        private PlanetsRecordkeeping? records;
        private PlanetsWorkshopSchool? school;
        private double localGrade;
        private long messageShiftYear = -1;
        private long? lastProductionYear;
        private long? previousProductionYear;

        // A service check can exchange a message without running a workshop.
        internal long PreviousRound(long at) => previousProductionYear ?? at - 1_000_000;
        internal long? LastMessageYear { get; private set; }
        public PlanetsWorkshopSchool? School => school;
        internal double Population => sitePopulation;
        internal double CohortBiomass { get; set; }
        internal double LearnedInquiryShare { get; set; }
        internal double FixedRigShare => CohortBiomass > 0 && sitePopulation > 0 ? CohortBiomass / sitePopulation : 1;
        internal bool PaySchoolCargo(double mass, int edges, double reserved)
        {
            if (sitePopulation <= 0 || mass <= 0 || edges < 1) return false;
            double units = mass / sitePopulation;
            double haul = units * edges;
            double held = PacketsReceived == 0 ? reserved : 0;
            if (freight - held < haul || !PayDesignWork(2 * haul, units)) return false;
            freight -= haul;
            return true;
        }
        internal void MoveWithCrust(int previous, int next, int[] destination, int[]? neighbors)
        {
            region = next;
            if (neighbors != null)
                LastPacketPeer = PlanetsDrift.LocalDestination(LastPacketPeer, next, destination, neighbors);
            else if (next != previous || (LastPacketPeer >= 0 && destination[LastPacketPeer] != LastPacketPeer))
                LastPacketPeer = -1;
            if (RegionalPort != null)
            {
                RegionalPort.RepairPeer = PortOperating ? LastPacketPeer : -1;
                if (RegionalPort.Supplier >= 0) RegionalPort.Supplier = destination[RegionalPort.Supplier];
                if (RegionalPort.LessonFrom >= 0) RegionalPort.LessonFrom = destination[RegionalPort.LessonFrom];
            }
            records?.MovePartners(destination);
        }

        public double ApprenticeRationsPaid { get; private set; }
        internal double PayApprenticeRations(double wantedMass, double maintenancePerMass)
        {
            // Stocks in the industrial ledger are in local maintenance rations.
            // Reserved export cargo belongs to the buyer and cannot fund this job.
            if (sitePopulation <= 0 || maintenancePerMass <= 0 || wantedMass <= 0) return 0;
            double ration = maintenancePerMass * sitePopulation;
            double payment = Math.Min(wantedMass, Math.Max(0, food - foodForSale) * ration);
            food -= payment / ration; ApprenticeRationsPaid += payment;
            return payment;
        }
        private PlanetsMachineDesign? design;
        private PlanetsWorkshopMaintenance? maintenance;
        private PlanetsPrecisionDesign? precision;
        public double SurfaceCollector { get; private set; }
        public double SolarInputGain { get; private set; }
        public PlanetsPrecisionDesign? Precision => precision;
        public PlanetsWorkshopMaintenance? Maintenance => maintenance;
        public PlanetsMachineDesign? Design => design;
        public PlanetsRecordkeeping? Records => records;
        public int PhysicalTrades => records?.PhysicalTrades ?? 0;
        public bool OperatingAccounts => RecordedTrades > 0 && TradeReceived > 0 && TradeSent > 0 ||
            records?.OperatingGranary == true;

        // See spec/planets.md, Granary accounts and early towns. Train a successor
        // and seal a measured lot for the next workshop payroll.
        internal void StockGranary(PlanetsWorkshopCrew crew, double ration, double cargo, double issued)
        {
            if (records == null || records.StoredRations > 0 || ration <= 0 ||
                (previousTrade > 0 && records.HasReaders) || machine > .0001 || RegionalPort != null ||
                GridRepairWork > 0 || !crew.HasTools || crew.Learning <= 0 ||
                crew.Manipulation <= 0 || Math.Min(crew.Apprentices, crew.Helpers - crew.Apprentices) < .001)
                return;
            double lot = Math.Min(.25 * freight, .5 * cargo);
            if (lot < .0005) return;
            double work = .5 * lot + .003 / crew.Learning;
            if (food - foodForSale < lot + .25 * work || !PayDesignWork(work, .1 * lot)) return;
            food -= lot;
            freight -= lot;
            records.RecordGranary(lot * ration, issued);
        }

        public ReadOnlySpan<PlanetsShipment> Shipments() =>
            shipments == null ? ReadOnlySpan<PlanetsShipment>.Empty : shipments.AsSpan(0, RecordedTrades);

        public int Level { get; private set; }
        public double TradeReceived { get; private set; }
        public double TradeSent { get; private set; }
        public int RecordedTrades { get; private set; }
        public double PublicWorks { get; private set; }
        public int Experiments { get; private set; }
        /// <summary>Paid workshop labor spent testing an instrument this shift.</summary>
        public double ResearchLabor { get; private set; }
        public double TestLoad { get; private set; }
        public double PredictedOutput { get; private set; }
        public double MeasuredOutput { get; private set; }
        public int ConfirmedPredictions => confirmedPredictions;
        public double ExperimentError { get; private set; }
        public double MachineOutput { get; private set; }
        public double PowerGenerated { get; private set; }
        public bool HasMillPower => PowerGenerated > .00005;
        public double PowerConsumed { get; private set; }
        public double RefinedMaterial { get; private set; }
        public int ElectronicReadings { get; private set; }
        public int ComputerOperations { get; private set; }
        public int PacketsSent { get; private set; }
        private int packetsReceived;
        public int PacketsReceived
        {
            get => packetsReceived;
            private set
            {
                if (packetsReceived == 0 && value > 0) Services?.MarkTerminal(ServiceIndex);
                packetsReceived = value;
            }
        }
        public int LastPacketPeer { get; private set; } = -1;
        public int LastPacketValue { get; private set; }
        public int SentPacketValue { get; private set; }
        public double FoodInventory => food;
        public double OreInventory => ore;

        // One production account per ecology interval. Capital consists of working installations
        // maintained/replaced by successive generations, not individual million-year-old machines.
        public void Produce(double work, double foodSurplus, double mineralAccess, double powerPotential,
            int region = 0, double population = 1) =>
            Produce(work, foodSurplus, mineralAccess, powerPotential, region, population, -1);

        public void Produce(double work, double foodSurplus, double mineralAccess, double powerPotential,
            int region, double population, long year, int historySeed = 0, int speciesId = 0,
            PlanetsWorkshopCrew crew = default, double surfaceInput = 0, double depthKm = 0, double? materialGrade = null)
        {
            // A production interval re-evaluates working installations from their crews and material stocks.
            stormLevel = -1;
            stormIndustryLevel = 0;
            messageShiftYear = year;
            previousProductionYear = lastProductionYear >= year - 1_000_000 ? lastProductionYear : null;
            lastProductionYear = year;
            // Preserve the preceding shift's actual mill use and absolute electrical load.
            double lastMill = MachineOutput;
            // Each shipped terminal carries and pays for its own generation.
            double previousLoad = Math.Max(0, PowerConsumed - (RegionalPort?.PaidPower ?? 0)) * sitePopulation;
            bool operatedLedger = OperatingAccounts;
            previousTrade = TradeReceived;
            int previousOrder = LastPacketValue;
            NewInterval();
            this.region = region;
            work = Unit(work);
            double mineral = Unit(mineralAccess), flow = Unit(powerPotential);
            localGrade = Unit(materialGrade ?? mineral);
            // Preserving total inventory across a sudden change in population avoids multiplying
            // capital and cargo when measurements switch back to per-capita units.
            if (population <= 0) { Idle(); return; }
            if (sitePopulation > 0 && sitePopulation != population)
                Rescale(sitePopulation / population);
            sitePopulation = population;
            design?.Begin(year);
            precision?.Begin(year);
            bool establishedWorks = PublicWorks >= .012;
            Wear();
            maintenance?.Begin(machine, design?.BuiltRatio ?? 1);
            food = Math.Min(1, food + Unit(foodSurplus));
            // Crews divide paid labor among extraction, transport, and workshops.
            ore = Math.Min(1, ore + .24 * work * mineral);
            // A port sets aside cargo before its own workshops consume materials.
            oreForSale = .25 * ore;
            foodForSale = .25 * food;
            freight = Math.Min(.15 * work, foodForSale + oreForSale);
            labor = .61 * work;
            if (GridRepairWork > 0)
            {
                double repair = Math.Min(GridRepairWork, Math.Min(AvailableFittingLabor, 4 * AvailableShopOre));
                if (PayDesignWork(repair, .25 * repair)) GridRepairWork -= repair;
                if (GridRepairWork <= 1e-12) GridRepairWork = 0;
                else
                {
                    records?.Idle();
                    return;
                }
            }
            // Every port needs meals and material. A previous computer message adjusts procurement
            // modestly toward its partner's requested stock. Relative local scarcity sets the rate.
            double orderAdjustment = previousOrder == 0 ? 1 : .9 + .2 * ((previousOrder & 1023) / 1023.0);
            marketPrice = (food + .02) / (ore + .02) * orderAdjustment;
            records ??= new PlanetsRecordkeeping(historySeed, speciesId, region);
            records.Begin(year, food, ore);
            if (needsCrew)
            {
                if (establishedWorks && (!crew.HasTools || crew.Learning <= 0 || crew.Manipulation <= 0 ||
                    !PayDesignWork(.003 / crew.Learning, .0003))) return;
                needsCrew = false;
            }
            // Accounting organizes the first works. A staffed town can then
            // maintain its facilities and pay for experiments from local stores.
            if (work <= 0 || food <= 0 || !(operatedLedger || establishedWorks)) return;
            double construction = Build(.13 * work, Math.Min(.5, .04 + 4 * previousTrade));
            PublicWorks = Math.Min(1, PublicWorks + construction);
            if (!establishedWorks || PublicWorks < .012 || !crew.HasTools ||
                crew.Learning <= 0 || crew.Manipulation <= 0) return;
            double surface = Unit(surfaceInput);
            // Mooring on a sunlit surface removes the depth penalty only on power actually
            // collected by installed equipment. Both cable and anchor cost increase with depth.
            if (depthKm > 0 && surface > flow)
            {
                double headroom = surface - flow;
                SolarInputGain = headroom * Unit(SurfaceCollector / .012);
                flow += SolarInputGain;
                if (SurfaceCollector < .012 && headroom > .08)
                    SurfaceCollector += Build(Math.Min(.05 * work, .012 - SurfaceCollector), .4 * (1 + depthKm / .05));
            }
            instrument = Math.Min(1, instrument + Build(.08 * work, .25));
            if (instrument < .004 || flow <= 0) return;
            double investment = .04 * labor;
            if (investment <= 0 || !PayDesignWork(investment, .00010)) return;
            ResearchLabor = investment;

            // Change the test load; predict the output at the new setting before reading the gauge.
            // An independently reproduced load curve lets operators select a useful converter load.
            double probe = alternateLoad ? .70 : .35;
            alternateLoad = !alternateLoad;
            double resistance = .40 + .43 * mineral;
            double available = flow * (.4 + .6 * Math.Min(1, PublicWorks / .08));
            TestLoad = probe;
            double reading = MeasuredOutput = available * probe * (1 - resistance * probe);
            if (measuredBefore)
            {
                double estimate = PredictedOutput = available * probe * (1 - measuredResistance * probe);
                ExperimentError = Math.Abs(estimate - reading) / Math.Max(.000001, reading);
                confirmedPredictions = ExperimentError <= .10 ? Math.Min(2, confirmedPredictions + 1) : 0;
            }
            measuredResistance = (1 - reading / (available * probe)) / probe;
            measuredBefore = true;
            Experiments = 1;
            if (confirmedPredictions < 2) return;
            school ??= new PlanetsWorkshopSchool();
            // An unfamiliar material experiment occupies actual people trained in
            // collecting observations, predicting a result and checking their error.
            double inquiryShift = .0015 * (1 + FixedRigShare) / crew.Learning;
            double assayGrade = localGrade;
            double shortage = inquiryShift - LearnedInquiryShare;
            double graduates = school.TrainResearchers(this, crew, year, shortage);
            if (school.HasOpenInquiry(assayGrade) && (graduates + 1e-15 < shortage ||
                !PayDesignWork(inquiryShift, .00010))) return;
            if (!school.Practice(this, crew, year, assayGrade)) return;
            if (design == null)
            {
                // Older snapshots may contain mills commissioned without a provable design.
                // Successors must physically recommission their own milling capacity.
                machine = 0;
                maintenance = null;
                design = new PlanetsMachineDesign();
                design.Begin(year);
            }
            // A larger drive coupling is needed to handle harder local mill feed. Each
            // installation has to position a whole coupling even when operators are tiny.
            double couplingLoad = .58 + .28 * mineral;
            if (!design.Practice(this, crew, couplingLoad)) return;

            // Equipment commissioned from this interval's production enters service on the next
            // production cycle. An unfinished machine cannot fabricate its own prerequisites.
            double installedGenerator = ServiceGenerator(generator);
            double operatingLoad = Math.Min(1, .5 / measuredResistance);
            PowerGenerated = installedGenerator * available * operatingLoad * (1 - resistance * operatingLoad);
            electricity = PowerGenerated;
            double order = .11 * work;
            double powerPerUnit = available * operatingLoad * (1 - resistance * operatingLoad);
            double optional = 0;
            // Last shift's real mill and full delivered load specify the capacity to
            // protect, including the next ordinary interval of wear. New capacity never
            // supplies this shift. Current wet capacity counts only after paid seal service.
            if (lastMill > .0001 && previousLoad > 0 && powerPerUnit > 0 && installedGenerator > 0)
            {
                double needed = previousLoad / (sitePopulation * powerPerUnit * .88);
                optional = Math.Max(0, order - Math.Max(0, needed - installedGenerator));
            }
            generator = Math.Min(1, generator + BuildGenerator(order - optional, year));
            RunMill(work, year, mineral, crew, operatingLoad, couplingLoad, design);
            if (optional > 0)
                generator = Math.Min(1, generator + BuildGenerator(optional, year));
        }

        private void RunMill(double work, long year, double mineral, PlanetsWorkshopCrew crew,
            double operatingLoad, double couplingLoad, PlanetsMachineDesign design)
        {
            if (!HasMillPower) return;

            double installedMachine = design.HasOpeningInstallation ? machine : 0;
            int operatingRig = design.BuiltRatio;
            if (maintenance == null)
            {
                maintenance = new PlanetsWorkshopMaintenance();
                maintenance.Begin(installedMachine, operatingRig);
            }
            machine = Math.Min(1, machine + design.Assemble(this, crew, couplingLoad, .08 * work));
            double servicedMachine = maintenance.ServiceMill(this, crew, operatingRig, installedMachine, computer, work);
            // The mill makes structural feedstock. Conductive metal is recovered separately.
            double milled = Math.Min(Math.Min(servicedMachine, labor * .4), Math.Min(Math.Max(0, ore - oreForSale), .55 * electricity / .32));
            ore -= milled;
            labor -= milled;
            SpendPower(milled * .32);
            MachineOutput = milled;
            if (milled > 0) design.RecordOutput();
            RefinedMaterial = Math.Min(1, RefinedMaterial + .78 * milled);
            if (MachineOutput <= .0001 || design.OutputRatio == 0) return;

            // Precision fabrication draws from the finished material pool as well as the generator.
            if (precision == null)
            {
                precision = new PlanetsPrecisionDesign();
                precision.Begin(year);
            }
            double reference = .42 + .15 * mineral;
            // The control contact has to fit the load regulator. As more instrumentation
            // is fitted, its working travel changes. Raw stock contracts during finishing.
            double target = reference + .10 + .14 * operatingLoad + .04 * circuits / (.01 + circuits);
            double repairDemand = .00006 + .04 * circuits;
            double additionalOrders = QuotePrecisionContacts(crew, maintenance.Specialists, repairDemand, work);
            precision.Operate(this, crew, reference, target, .965 + .03 * mineral,
                repairDemand, maintenance.Specialists, additionalOrders);
            if (metalworking != null)
                metalworking.regulatorMetal = .15 * Math.Min(repairDemand, precision.PartsAccepted) * sitePopulation;
            if (precision.PartsAccepted < precision.PartsRequired) return;
            // Meter the running line before spending power on expansion. The port
            // still needs a partner, paid freight and parts to use its reserved power.
            RunInstalledElectronics();
            double reserved = ComputerOperations > 0 && electricity >= maintenance.NetworkPowerRequired
                ? maintenance.NetworkPowerRequired : 0;
            electricity -= reserved;
            ExpandElectronics(work, precision);
            electricity += reserved;
        }

        private void RunInstalledElectronics()
        {
            if (circuits < .00035 || electricity < .00004) return;
            SpendPower(.00004);
            ElectronicReadings = 1;
            int sensor = (int)Math.Round(1023 * Unit(MachineOutput / (.04 + MachineOutput)));
            if (computer < .00035 || electricity < .00010) return;
            SpendPower(.00010);
            // The computer converts an electronic meter reading, reconciles physical stocks and
            // the ledger, and forms a procurement packet a neighboring port can actually receive.
            int shortage = (int)Math.Round(1023 * (1 - Unit(ore / (.04 + ore))));
            SentPacketValue = ((sensor + 1) << 20) | ((ledger & 1023) << 10) | shortage;
            ComputerOperations = 3;
        }

        private void ExpandElectronics(double work, PlanetsPrecisionDesign precision)
        {
            MakeOrderedEquipment();
            // A circuit consumes a fitted contact and pays for its separate conductive traces.
            double circuitOrder = Math.Min(1 - circuits, Math.Min(work * .018, 12 * precision.UnallocatedContacts));
            double newCircuits = FabricateCircuits(circuitOrder);
            precision.AssignContacts(newCircuits / 12);
            circuits += newCircuits;
            if (ElectronicReadings == 0) return;
            // The assembled computer retains the wiring of the circuits removed below.
            double assembled = Fabricate(Math.Min(1 - computer, Math.Min(work * .009, .25 * circuits)), 1.2);
            circuits -= assembled;
            computer = Math.Min(1, computer + assembled);
        }

        // A functioning workshop can book a share of its existing carriers for a real
        // reciprocal maintenance order. Both ports must be able to pay before either
        // reserves room. This stage moves no stock and does not open a network.
        internal static bool QuoteContactFreight(PlanetsIndustry a, PlanetsIndustry b,
            out double atA, out double atB)
        {
            atA = atB = 0;
            if (!a.CanLink() || !b.CanLink() || a.records?.HasReaders != true || b.records?.HasReaders != true ||
                !a.records.HasTradition && !b.records.HasTradition) return false;
            double toA = a.maintenance!.NetworkPartsRequired * a.sitePopulation;
            double toB = b.maintenance!.NetworkPartsRequired * b.sitePopulation;
            double needA = toA / a.sitePopulation, sendA = toB / a.sitePopulation;
            double needB = toB / b.sitePopulation, sendB = toA / b.sitePopulation;
            if (a.maintenance.SupplyShortage(a, sendA, needA, a.freight) != null ||
                b.maintenance.SupplyShortage(b, sendB, needB, b.freight) != null) return false;
            atA = sendA + needA;
            atB = sendB + needB;
            return true;
        }

        public static void Exchange(PlanetsIndustry a, PlanetsIndustry b)
        {
            a.InvalidateShift();
            b.InvalidateShift();
            Exchange(a, b, 0, 0);
        }

        internal static void Exchange(PlanetsIndustry a, PlanetsIndustry b, double reservedA, double reservedB)
            => ExchangeCargo(a, b, 1, reservedA, reservedB);

        internal static void ExchangeCargo(PlanetsIndustry a, PlanetsIndustry b, int haulEdges,
            double reservedA = 0, double reservedB = 0)
        {
            // A dedicated courier can travel even if there is no profitable barter.
            if (a.lastProductionYear is long year && year >= 0 && year == b.lastProductionYear && a.region != b.region)
            {
                b.school?.ReceiveSample(a, b, a.region, year, a.localGrade, haulEdges, reservedA);
                a.school?.ReceiveSample(b, a, b.region, year, b.localGrade, haulEdges, reservedB);
            }
            ExchangeFoodAndOre(a, b, haulEdges, reservedA, reservedB);
            // A foundry can sell wire even when both partners value ordinary ore
            // equally. Prior freight bookings and actual payment limit delivery.
            FillElectricalOrders(a, b, haulEdges, a.PacketsReceived == 0 ? reservedA : 0,
                b.PacketsReceived == 0 ? reservedB : 0);
        }

        private static void ExchangeFoodAndOre(PlanetsIndustry a, PlanetsIndustry b, int haulEdges,
            double reservedA, double reservedB)
        {
            if (ReferenceEquals(a, b) || a.region == b.region || a.freight <= 0 || b.freight <= 0 ||
                a.sitePopulation <= 0 || b.sitePopulation <= 0) return;
            PlanetsIndustry exporter = a.marketPrice > b.marketPrice ? a : b;
            PlanetsIndustry miner = ReferenceEquals(exporter, a) ? b : a;
            double advantage = 1 - miner.marketPrice / exporter.marketPrice;
            if (advantage <= .002) return;
            // Price is food per ore. Quote between each side's own valuations, so both benefit.
            double price = Math.Sqrt(exporter.marketPrice * miner.marketPrice);
            double cargoLimit = Math.Min(miner.oreForSale * miner.sitePopulation,
                exporter.foodForSale * exporter.sitePopulation / price);
            // A booking expires when this port has delivered its one order for the season.
            double unbookedA = a.freight - (a.PacketsReceived == 0 ? reservedA : 0);
            double unbookedB = b.freight - (b.PacketsReceived == 0 ? reservedB : 0);
            double freightMass = Math.Max(0, Math.Min(unbookedA * a.sitePopulation, unbookedB * b.sitePopulation)) / haulEdges;
            double ordinaryOre = Math.Min(cargoLimit, freightMass * advantage / (1 + price));
            double minimum = MinimumShipment * Math.Min(a.sitePopulation, b.sitePopulation);
            if (ordinaryOre < minimum) return;
            double ordinaryFood = price * ordinaryOre;

            // A successor can requisition extra cargo from a supplier whose earlier delivery
            // is on a readable tally. The same prices, stock and paid freight bound both offers.
            // A strictly larger delivered load is required to credit the practice.
            var oreBuyer = exporter.records!;
            var foodBuyer = miner.records!;
            double requestOre = oreBuyer.Request(miner.region, false, exporter.ore, ordinaryOre,
                exporter.sitePopulation, out int oreNote, out double oreGap);
            double requestFood = foodBuyer.Request(exporter.region, true, miner.food, ordinaryFood,
                miner.sitePopulation, out int foodNote, out double foodGap);
            bool orderOre = requestOre >= requestFood / price;
            double requested = orderOre ? requestOre : requestFood / price;
            double headroom = Math.Min(cargoLimit, freightMass / (1 + price)) - ordinaryOre;
            double additional = Math.Min(requested, headroom);
            double mineralMass = ordinaryOre + (additional >= minimum ? additional : 0);
            double foodMass = price * mineralMass;
            if (mineralMass > ordinaryOre && foodMass > ordinaryFood)
            {
                if (orderOre) oreBuyer.Use(oreNote, oreGap, exporter.sitePopulation, exporter.ore,
                    ordinaryOre, ordinaryFood, mineralMass, foodMass);
                else foodBuyer.Use(foodNote, foodGap, miner.sitePopulation, miner.food,
                    ordinaryOre, ordinaryFood, mineralMass, foodMass);
            }
            double forExporter = mineralMass / exporter.sitePopulation, fromExporter = foodMass / exporter.sitePopulation;
            double fromMiner = mineralMass / miner.sitePopulation, forMiner = foodMass / miner.sitePopulation;
            exporter.foodForSale = Math.Max(0, exporter.foodForSale - fromExporter);
            miner.oreForSale = Math.Max(0, miner.oreForSale - fromMiner);
            exporter.ore += forExporter;
            exporter.food = Math.Max(0, exporter.food - fromExporter);
            miner.ore = Math.Max(0, miner.ore - fromMiner);
            miner.food += forMiner;
            exporter.PayFreight(fromExporter, forExporter, ReferenceEquals(exporter, a) ? reservedA : reservedB, haulEdges);
            miner.PayFreight(fromMiner, forMiner, ReferenceEquals(miner, a) ? reservedA : reservedB, haulEdges);
            bool established = oreBuyer.HasTradition || foodBuyer.HasTradition;
            bool repeat = false;
            if (!established)
            {
                long earlier = oreBuyer.EarlierDelivery(miner.region, false, forExporter);
                repeat = earlier >= 0 && earlier == foodBuyer.EarlierDelivery(exporter.region, true, forMiner);
            }
            bool signedExporter = oreBuyer.ObserveTrade(miner.region, false, forExporter, ref exporter.labor);
            bool signedMiner = foodBuyer.ObserveTrade(exporter.region, true, forMiner, ref miner.labor);
            // Both clerks must read and sign even when a shortage order already proved the practice.
            if (!signedExporter || !signedMiner || !oreBuyer.HasReaders || !foodBuyer.HasReaders) return;
            if (!established && (!repeat || !oreBuyer.Reconcile(foodBuyer, ref exporter.labor, ref miner.labor))) return;
            exporter.LogShipment(fromExporter, forExporter, new PlanetsShipment(miner.region, foodMass, mineralMass, true));
            miner.LogShipment(fromMiner, forMiner, new PlanetsShipment(exporter.region, foodMass, mineralMass, false));

            // Porters carry consignments. Occupied ground between two markets
            // provides no powered cable, computers or data relay.
            if (haulEdges > 1) return;

            // The first operating bidirectional link uses physical transport works, two distinct
            // powered computers and paid transceivers. A partition immediately removes its traffic.
            if (!a.CanLink() || !b.CanLink()) return;
            var portA = a.maintenance!;
            var portB = b.maintenance!;
            double toA = portA.NetworkPartsRequired * a.sitePopulation;
            double toB = portB.NetworkPartsRequired * b.sitePopulation;
            bool suppliedA = portA.CanSupply(a, toB / a.sitePopulation, toA / a.sitePopulation, a.freight);
            bool suppliedB = portB.CanSupply(b, toA / b.sitePopulation, toB / b.sitePopulation, b.freight);
            if (!suppliedA || !suppliedB) return;
            portA.Supply(a, toB, toA, a.sitePopulation);
            portB.Supply(b, toA, toB, b.sitePopulation);
            a.freight = Math.Max(0, a.freight - (toA + toB) / a.sitePopulation);
            b.freight = Math.Max(0, b.freight - (toA + toB) / b.sitePopulation);
            a.Receive(b);
            b.Receive(a);
        }

        private void PayFreight(double sent, double received, double reserved, int haulEdges)
        {
            TradeSent += sent;
            TradeReceived += received;
            // The cargo was priced against unbooked capacity. Keep the booking exact
            // through the conversions from absolute mass back into per-capita work.
            double held = PacketsReceived == 0 ? reserved : 0;
            double cost = haulEdges * (sent + received);
            freight = CoversOrder(cost, freight - held) ? held : freight - cost;
        }

        private void LogShipment(double sent, double received, PlanetsShipment shipment)
        {
            if (shipments == null) shipments = new PlanetsShipment[4];
            else if (RecordedTrades == shipments.Length) Array.Resize(ref shipments, 2 * shipments.Length);
            shipments[RecordedTrades++] = shipment;
            ledger = unchecked(31 * ledger + (int)Math.Round(100000 * received) - (int)Math.Round(100000 * sent));
        }

        private bool CanLink() => ComputerOperations > 0 && PacketsReceived == 0 && maintenance != null;
        private void Receive(PlanetsIndustry sender)
        {
            ClearServiceBudget();
            LastMessageYear = messageShiftYear >= 0 ? messageShiftYear : null;
            LastPacketPeer = sender.region;
            if (RegionalPort != null) RegionalPort.RepairPeer = PortOperating ? sender.region : -1;
            LastPacketValue = sender.SentPacketValue;
            PacketsReceived = PacketsSent = 1;
        }

        // Independent of equipment delivered by a supplier. A staffed regional terminal can operate
        // while its host cannot run a local mill or supply the terminal's replacement parts.
        public int LocalProductionLevel
        {
            get
            {
                if (!OperatingAccounts && Experiments == 0) return 3;
                if (PublicWorks < .012) return 4;
                if (Experiments == 0 || confirmedPredictions < 2) return 5;
                if (MachineOutput <= .0001 || design == null || design.OutputRatio == 0) return 6;
                if (ElectronicReadings == 0) return 7;
                return ComputerOperations > 0 && PacketsReceived > 0 && PacketsSent > 0 ? 9 : 8;
            }
        }

        public int Finish() => Level = PortOperating ? 9 : LocalProductionLevel;

        internal void CloseAdministration(long year)
        {
            ClearCivilianNetworkShift(year);
            needsCrew = PublicWorks >= .012;
            if (RegionalPort != null) RegionalPort.Technicians = RegionalPort.Students = 0;
            Idle();
            measuredBefore = false;
            confirmedPredictions = 0;
        }

        public void Idle()
        {
            school?.Close();
            records?.Idle();
            design?.Idle();
            precision?.Begin(-1);
            NewInterval();
            Wear();
            maintenance?.Begin(machine, design?.BuiltRatio ?? 1);
            previousTrade = 0;
            Level = 0;
        }

        private void NewInterval()
        {
            ClearServiceBudget();
            ClearElectricalOrders();
            RegionalPort?.ClearContactReceipts();
            TradeReceived = TradeSent = freight = labor = electricity = oreForSale = foodForSale = 0;
            PowerGenerated = PowerConsumed = MachineOutput = 0;
            ExperimentError = TestLoad = PredictedOutput = MeasuredOutput = 0;
            ResearchLabor = 0;
            RecordedTrades = Experiments = ElectronicReadings = ComputerOperations = 0;
            PacketsReceived = PacketsSent = LastPacketValue = SentPacketValue = 0;
            LastPacketPeer = -1;
        }

        private void Wear()
        {
            if (metalworking != null)
            {
                double worn = .12 * generator + .16 * (circuits + computer);
                metalworking.ScrapMetal += .15 * worn * sitePopulation + metalworking.regulatorMetal;
                metalworking.regulatorMetal = 0;
            }
            SurfaceCollector *= .93; SolarInputGain = 0;
            spareRacks *= .96; requestedRacks *= .8;
            food *= .65; ore *= .82; RefinedMaterial *= .86;
            PublicWorks *= .93; instrument *= .86; generator *= .88;
            machine *= .90; circuits *= .84; computer *= .84;
        }

        private void Rescale(double scale)
        {
            SurfaceCollector *= scale;
            spareRacks *= scale; requestedRacks *= scale;
            maintenance?.Rescale(scale);
            food = Unit(food * scale); ore = Unit(ore * scale); RefinedMaterial = Unit(RefinedMaterial * scale);
            PublicWorks = Unit(PublicWorks * scale); instrument = Unit(instrument * scale);
            generator = Unit(generator * scale); machine = Unit(machine * scale);
            circuits = Unit(circuits * scale); computer = Unit(computer * scale);
        }

        // Identical bench allocations for the controlled ancestor/descendant experiment.
        // The gauge, apprentice, fit and payment paths are shared with an inhabited shop.
        internal static PlanetsIndustry ProvisionPrecisionBench()
        {
            var bench = new PlanetsIndustry { sitePopulation = 1, labor = .04, RefinedMaterial = .035, food = .06, electricity = .015 };
            bench.ConfigureMetalworking(0).ConductorMass = .005;
            return bench;
        }

        internal bool PayPrecisionWork(double work, double material, double power)
        {
            if (RefinedMaterial < material || electricity < power || !PayDesignWork(work, 0)) return false;
            RefinedMaterial -= material;
            SpendPower(power);
            return true;
        }

        internal double AvailableShopOre => Math.Max(0, ore - oreForSale);
        internal double AvailablePower => electricity;
        internal double AvailableFittingLabor => Math.Min(labor, 4 * Math.Max(0, food - foodForSale));

        internal double BuildableUnits(double workPerUnit, double orePerUnit)
        {
            return Math.Min(labor / workPerUnit, Math.Min(Math.Max(0, food - foodForSale) * 4 / workPerUnit,
                Math.Max(0, ore - oreForSale) / orePerUnit));
        }

        // This is a complete, indivisible prototype, lesson or batch: a material shortage
        // cancels the work order and no receipt is created. Cargo promised to traders is reserved.
        internal bool PayDesignWork(double work, double material)
        {
            double meals = .25 * work;
            if (work > labor + 1e-15 || material > ore - oreForSale + 1e-15 ||
                meals > food - foodForSale + 1e-15) return false;
            labor = Math.Max(0, labor - work);
            ore = Math.Max(0, ore - material);
            food = Math.Max(0, food - meals);
            return true;
        }

        private double Build(double requested, double materialIntensity)
        {
            double built = Math.Min(Math.Min(labor, requested), Math.Min(Math.Max(0, food - foodForSale) * 4,
                .25 * Math.Max(0, ore - oreForSale) / materialIntensity));
            labor -= built;
            ore = Math.Max(0, ore - materialIntensity * built);
            food = Math.Max(0, food - .25 * built);
            return built;
        }

        private double FabricateCircuits(double requested)
        {
            const double substrate = .85, power = .8;
            double units = Math.Min(requested, Math.Min(labor, Math.Min(RefinedMaterial / substrate, electricity / power)));
            units = ElectricalCapacity(ElectricalPart.Circuit, units, 1);
            FitElectrical(ElectricalPart.Circuit, units);
            RefinedMaterial = Math.Max(0, RefinedMaterial - substrate * units);
            labor = Math.Max(0, labor - units);
            SpendPower(units * power);
            return units;
        }

        private double Fabricate(double requested, double energyCost)
        {
            double built = Math.Min(Math.Min(requested, labor), Math.Min(RefinedMaterial, electricity / energyCost));
            RefinedMaterial = Math.Max(0, RefinedMaterial - built);
            labor -= built;
            SpendPower(built * energyCost);
            return built;
        }

        internal void SpendPower(double amount)
        {
            electricity = Math.Max(0, electricity - amount);
            PowerConsumed += amount;
        }

        private static double Unit(double value) => Math.Max(0, Math.Min(1, value));
    }
}
