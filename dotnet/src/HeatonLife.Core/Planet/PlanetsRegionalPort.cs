using System;

namespace HeatonLife.Planet
{
    /// <summary>A workshop's exported instruments remain identifiable when technicians operate them abroad.</summary>
    public sealed partial class PlanetsRegionalPort
    {
        public int Supplier { get; internal set; } = -1;
        internal int RepairPeer { get; set; } = -1;
        public int LessonFrom { get; internal set; } = -1;
        public long? FirstTerminalYear { get; internal set; }
        public long? FirstOperatorYear { get; internal set; }
        internal bool Installed => Mounted >= .00035 && LessonFrom >= 0;
        public long SupplierFitYear { get; internal set; }
        public double SupplierFitError { get; internal set; }
        public double SupplierTolerance { get; internal set; }
        public double CommissionedMass { get; internal set; }
        public double Mounted { get; internal set; }
        public double Frames { get; internal set; }
        public double Contacts { get; internal set; }
        public double Technicians { get; internal set; }
        public double Students { get; internal set; }
        public double FittingTime { get; internal set; }
        public double PaidPower { get; internal set; }
        public double Freight { get; internal set; }
        public double Shipped { get; internal set; }
        public double Received { get; internal set; }
        public double Repaired { get; internal set; }
        public double SuppliedContacts { get; internal set; }
        /// <summary>Replacement contacts finished and physically exported in the latest shift, per unit of local population.</summary>
        public double ContactsMade { get; internal set; }
        public double ContactsExported { get; internal set; }
        public double LocalOutput { get; internal set; }
        public bool Operating => PaidPower > 0 && Shipped > 0 && Received > 0;
        public PlanetsRegionalPort Snapshot() => (PlanetsRegionalPort)MemberwiseClone();
        internal double Population, Generation;
        internal void ClearContactReceipts() => ContactsMade = ContactsExported = SuppliedContacts = 0;
    }

    public sealed partial class PlanetsIndustry
    {
        private double spareRacks, requestedRacks;
        private bool demonstratedComputer;
        private long lastPortFit;
        // Hold a signed order for a complete export rack. The industrial hub has to
        // manufacture its chassis, controls, generator and spare contacts on a paid shift.
        private void MakeOrderedEquipment()
        {
            if (!demonstratedComputer || requestedRacks <= spareRacks ||
                precision == null || precision.PartsAccepted < precision.PartsRequired ||
                precision.PartsAccepted <= 0) return;
            double shortage = requestedRacks - spareRacks;
            double assembled = Math.Min(shortage, Math.Min(precision.UnallocatedContacts * 4,
                Math.Min(AvailableFittingLabor / 3, Math.Min(RefinedMaterial / 4.05, AvailablePower / 2.5))));
            assembled = ElectricalCapacity(ElectricalPart.ExportRack, assembled, 3);
            if (assembled > 0 && PayPrecisionWork(3 * assembled, 4.05 * assembled, 2.5 * assembled))
            {
                FitElectrical(ElectricalPart.ExportRack, assembled);
                precision.AssignContacts(.25 * assembled);
                spareRacks += assembled;
            }
        }
        private double lastPortError, lastPortTolerance;
        internal bool HasPortStock => lastPortFit > 0 && maintenance?.Specialists > 0;

        public PlanetsRegionalPort? RegionalPort { get; private set; }
        public bool PortOperating => RegionalPort?.Operating == true;

        // A recent repair route is separate from the current shift's packet evidence.
        internal int DistrictServicePeer(long year)
        {
            if (PortOperating) return LastPacketPeer;
            if (RegionalPort?.Installed == true && LastMessageYear is long last && year > last && year - last <= 4)
                return RegionalPort.RepairPeer;
            return -1;
        }

        internal bool DistrictRetryDue => messageShiftYear >= 0 && DistrictServicePeer(messageShiftYear + 1) >= 0;

        internal void OpenDistrict(double population, double flow, double helpers, double pupils, double capability)
        {
            if (ComputerOperations > 0) demonstratedComputer = true;
            if (precision != null && precision.LastAdaptedYear > lastPortFit && precision.PartsAccepted >= precision.PartsRequired && precision.PartsAccepted > 0)
            {
                lastPortFit = precision.LastAdaptedYear; lastPortError = precision.FitError;
                lastPortTolerance = precision.FittingTolerance;
            }
            var port = RegionalPort;
            if (port == null) return;
            double scale = port.Population > 0 ? port.Population / population : 1;
            port.Frames *= .97 * scale;
            port.Mounted *= .84 * scale;
            port.ClearContactReceipts();
            port.Repaired = 0;
            port.Contacts *= .96 * scale;
            port.Technicians = Math.Min(helpers, .75 * scale * port.Technicians + scale * port.Students);
            port.Students = port.FittingTime = port.PaidPower = port.Freight = port.Shipped = port.Received = 0;
            port.Population = population;
            // Each exported rack includes a generator rated at two rack-units.
            port.Generation = 2 * port.Mounted * Unit(flow);
            port.LocalOutput = MachineOutput;
            if (port.Technicians <= 0 || port.Mounted <= 0 || pupils <= 0 || capability <= 0) return;
            double apprentices = Math.Min(Math.Min(pupils, port.Technicians), .0012);
            double tuition = apprentices / capability;
            if (PayDesignWork(tuition, 0)) port.Students = apprentices;
        }

        /// <summary>Ship a commissioned computer, calibrated sensor, two units of generator plant,
        /// and a cartridge of real electronic contacts. A source also has to send a teacher.</summary>
        internal static void SupplyDistrict(PlanetsIndustry hub, PlanetsIndustry town, double apprentices)
        {
            if (hub.lastPortFit <= 0 || hub.Precision is not { AdaptedBatches: > 0 } fit || fit.LastAdaptedYear < 0 || hub.maintenance == null || hub.maintenance.Specialists <= 0 ||
                town.sitePopulation <= 0 || hub.sitePopulation <= 0 || apprentices <= 0) return;
            bool home = ReferenceEquals(hub, town);
            if (!home && (hub.freight <= 0 || town.freight <= 0)) return;
            var port = town.RegionalPort;
            double shortfall = .003 - (port?.Mounted ?? 0);
            if (shortfall <= 0) return;
            double mass = shortfall * town.sitePopulation;
            hub.requestedRacks = Math.Max(hub.requestedRacks, mass / hub.sitePopulation);
            double available = hub.spareRacks;
            mass = Math.Min(mass, available * hub.sitePopulation);
            // Finite freight in both directions includes the returned payment in ore.
            if (!home) mass = Math.Min(mass, Math.Min(hub.freight * hub.sitePopulation,
                town.freight * town.sitePopulation) / 5.5);
            mass = Math.Min(mass, Math.Min(hub.AvailableFittingLabor * hub.sitePopulation,
                Math.Min(town.AvailableFittingLabor, town.AvailableShopOre) * town.sitePopulation));
            // A rack made on dry ground still needs a pressure-sleeved hookup at a wet destination.
            double mount = town.ElectricalCapacity(ElectricalPart.SealRepair, mass / town.sitePopulation, home ? 2 : 1);
            mass = Math.Min(mass, mount * town.sitePopulation);
            if (mass <= 0) return;
            double send = mass / hub.sitePopulation, receive = mass / town.sitePopulation;
            if (home && hub.AvailableFittingLabor < 2 * send) return;
            if (!hub.PayDesignWork(send, 0) || !town.PayDesignWork(receive, home ? 0 : receive))
                throw new InvalidOperationException("A quoted port installation lacked its fitting budget.");
            town.FitElectrical(ElectricalPart.SealRepair, receive);
            hub.spareRacks -= send;
            if (!home) { hub.ore += send; hub.freight -= 5.5 * send; town.freight -= 5.5 * receive; }
            port ??= town.RegionalPort = new PlanetsRegionalPort { Population = town.sitePopulation };
            port.Supplier = hub.region;
            port.SupplierFitYear = hub.lastPortFit;
            port.SupplierFitError = hub.lastPortError;
            port.SupplierTolerance = hub.lastPortTolerance;
            port.CommissionedMass += mass;
            port.Mounted += receive;
            port.Frames += receive;
            port.Contacts += .5 * receive;
            // A demonstration uses the commissioned machine; students first work next season.
            port.LessonFrom = hub.region;
            port.Students += Math.Min(receive, Math.Min(apprentices, hub.maintenance.Specialists * hub.sitePopulation / town.sitePopulation));
        }

        // An ongoing repair contract can buy tested replacement contacts from a supplier's
        // stocked electronics. Cargo and labor are charged at both ends even without barter.
        internal static void SendReplacementOrder(PlanetsIndustry hub, PlanetsIndustry town, double? serviceTarget = null)
        {
            var port = town.RegionalPort;
            if (port == null || (serviceTarget == null && port.Supplier != hub.region) ||
                !hub.HasPortStock || hub.sitePopulation <= 0 || town.sitePopulation <= 0 ||
                port.Students + port.Technicians <= 0) return;
            bool home = ReferenceEquals(hub, town);
            double demand = Math.Max(0, (serviceTarget ?? .002) - port.Contacts);
            double mass = demand * town.sitePopulation;
            if (!home) mass = Math.Min(mass, .5 * Math.Min(hub.freight * hub.sitePopulation, town.freight * town.sitePopulation));
            mass = Math.Min(mass, Math.Min(hub.AvailableFittingLabor * hub.sitePopulation * .5, Math.Min(town.AvailableFittingLabor, town.AvailableShopOre) * town.sitePopulation * .5));
            if (mass <= 0) return;
            double shipped = Math.Min(mass, Math.Max(0, hub.circuits - .00035) * hub.sitePopulation);
            var ledger = hub.electricalMaterials ??= new PlanetsElectricalLedger();
            // Several endpoints may share the same carrier budget. Quote the largest
            // affordable shortfall rather than promising that crew to each customer.
            ledger.PendingContactOrder = Math.Max(ledger.PendingContactOrder, mass - shipped);
            mass = shipped;
            if (mass <= 0) return;
            double sent = mass / hub.sitePopulation, received = mass / town.sitePopulation;
            if (!hub.PayDesignWork(sent, 0) || !town.PayDesignWork(received, home ? 0 : received))
                throw new InvalidOperationException("Contact booking lost its resources.");
            hub.circuits -= sent; port.Contacts += received; port.SuppliedContacts += received;
            if (!home) { hub.freight -= 2 * sent; town.freight -= 2 * received; hub.ore += sent; }
        }

        private const double DistrictTerminalPower = .00014 + .00016; // Computer and transceiver.
        // Subtracting reservations and converting between absolute mass and local stocks
        // can leave a few binary64 rounding steps below the quoted requirement.
        internal static bool CoversOrder(double available, double required) =>
            available >= required || (available > 0 && required - available <= required * 1.7763568394002505e-15);

        private static double TerminalFreight(double delivery) => delivery + .00020;
        private static double TerminalHandling(double delivery) => TerminalFreight(delivery) * .75 + .00025;

        internal void RecordTerminalProgress(long year)
        {
            var port = RegionalPort;
            if (port == null || !port.Installed) return;
            port.FirstTerminalYear ??= year;
            // Count trained operators once. The actual shipment still needs its full crew.
            if (port.Technicians >= TerminalHandling(0)) port.FirstOperatorYear ??= year;
        }

        private bool CanServeDistrict(PlanetsRegionalPort port, double delivery, bool requireContacts)
        {
            double handling = TerminalHandling(delivery);
            return GridRepairWork <= 0 && port.Installed &&
                port.Technicians >= handling && (!requireContacts || CoversOrder(port.Contacts, delivery)) &&
                port.Generation >= DistrictTerminalPower &&
                freight >= TerminalFreight(delivery) && AvailableFittingLabor >= handling &&
                CanServicePort(port, DistrictTerminalPower, handling, recordOrder: requireContacts);
        }

        internal CivilianTerminalReserve? ReserveRenewal(double send)
        {
            if (sitePopulation <= 0 || PacketsReceived != 0 || RegionalPort == null ||
                !CanServeDistrict(RegionalPort, send, false)) return null;
            double crew = TerminalCrew(send);
            if (AvailableFittingLabor < crew) return null;
            return new CivilianTerminalReserve(this, crew, TerminalFreight(send));
        }

        // The buyer reads the low ten bits as stock on both detailed and recurring shifts.
        private void SendInventory()
        {
            int reading = (int)Math.Round(1023 * Unit(food));
            int inventory = (int)Math.Round(1023 * Unit(ore));
            SentPacketValue = ((reading + 1) << 20) | ((region & 1023) << 10) | inventory;
        }

        internal static void OperateDistrictLink(PlanetsIndustry a, PlanetsIndustry b)
        {
            if (a.PacketsReceived != 0 || b.PacketsReceived != 0 ||
                a.RegionalPort == null || b.RegionalPort == null) return;
            var x = a.RegionalPort; var y = b.RegionalPort;
            double ca = .00020 * a.sitePopulation, cb = .00020 * b.sitePopulation;
            if (!a.CanServeDistrict(x, cb / a.sitePopulation, true) ||
                !b.CanServeDistrict(y, ca / b.sitePopulation, true)) return;
            void Run(PlanetsIndustry site, PlanetsRegionalPort port, double sent, double received)
            {
                double send = sent / site.sitePopulation, handling = TerminalHandling(send);
                if (!site.PayDesignWork(handling, 0)) throw new InvalidOperationException("Port lost its paid technicians.");
                site.ServicePort(port, DistrictTerminalPower);
                port.FittingTime = handling;
                port.Contacts = Math.Max(0, port.Contacts - send);
                port.Freight = TerminalFreight(send); site.freight -= port.Freight;
                port.Shipped = sent; port.Received = received;
                port.Repaired = Math.Min(Math.Max(0, port.Frames - port.Mounted), received / site.sitePopulation);
                port.Mounted += port.Repaired;
                port.PaidPower = DistrictTerminalPower;
                site.PowerGenerated += port.Generation; site.PowerConsumed += port.PaidPower;
                site.ElectronicReadings++;
                // Sense local stores and stocks and issue a distinct procurement message at each endpoint.
                site.SendInventory();
                site.ComputerOperations += 3;
            }
            // A near-equal inventory can operate, but only material actually present ships.
            double fromA = x.Contacts >= cb / a.sitePopulation ? cb : x.Contacts * a.sitePopulation;
            double fromB = y.Contacts >= ca / b.sitePopulation ? ca : y.Contacts * b.sitePopulation;
            Run(a, x, fromA, fromB); Run(b, y, fromB, fromA);
            a.Receive(b); b.Receive(a);
        }
    }
}
