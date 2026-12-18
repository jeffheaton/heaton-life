using System;

namespace HeatonLife.Planet
{
    /// <summary>Physical purchases and installation receipts in absolute regional quantities.</summary>
    public sealed partial class PlanetsElectricalLedger
    {
        public double GeneratorConductorMass { get; internal set; }
        public double ContactConductorMass { get; internal set; }
        public double CircuitConductorMass { get; internal set; }
        public double RackConductorMass { get; internal set; }
        public double InsulationMass { get; internal set; }
        public double InsulationWork { get; internal set; }
        public double ConductorBought { get; internal set; }
        public double ConductorSold { get; internal set; }
        public double InsulatorBought { get; internal set; }
        public double InsulatorSold { get; internal set; }
        public double FoodPaid { get; internal set; }
        public double FoodReceived { get; internal set; }
        public double FreightUsed { get; internal set; }
        public double UnfilledConductor { get; internal set; }
        public double UnfilledInsulator { get; internal set; }
        internal double PendingContactOrder, LastContactOrder;
        public long FirstGeneratorYear { get; internal set; } = -1;
        public double FirstGeneratorDepthKm { get; internal set; }
        public int GeneratorOrdersMissingConductor { get; internal set; }
        public int GeneratorOrdersMissingInsulation { get; internal set; }
    }

    internal enum ElectricalPart { Generator, Contact, Circuit, ExportRack, SealRepair }

    public sealed partial class PlanetsIndustry
    {
        private PlanetsElectricalLedger? electricalMaterials;
        public PlanetsElectricalLedger? ElectricalMaterials => electricalMaterials;
        internal double UnfilledConductorOrder => electricalMaterials?.UnfilledConductor ?? 0;
        internal double UnfilledInsulatorOrder => electricalMaterials?.UnfilledInsulator ?? 0;

        // Generators need windings, contacts need conductive faces, circuits need traces.
        // Export racks also contain two units of generator plant and replacement contacts.
        private static double MetalPerUnit(ElectricalPart part) => part switch
        {
            ElectricalPart.ExportRack => .45,
            ElectricalPart.SealRepair => 0,
            _ => .15
        };

        private double SleevePerUnit
        {
            get
            {
                double depth = metalworking?.WaterDepthKm ?? 0;
                // Deeper joints need a thicker pressure sleeve. The minimum sleeve keeps
                // liquid out even in shallow water. Dry equipment needs no immersion sleeve.
                return depth > 0 ? .04 + .08 * depth / (.10 + depth) : 0;
            }
        }

        private void ClearElectricalOrders()
        {
            if (electricalMaterials == null) return;
            electricalMaterials.LastContactOrder = electricalMaterials.PendingContactOrder;
            electricalMaterials.PendingContactOrder = 0;
            electricalMaterials.UnfilledConductor = electricalMaterials.UnfilledInsulator = 0;
        }

        // All amounts at the shop boundary are per local resident biomass. The shared
        // metallurgy, order and shipment ledgers are absolute and survive population changes.
        internal double ElectricalCapacity(ElectricalPart part, double quantity, double otherWork,
            bool recordOrder = true)
        {
            if (quantity <= 0 || sitePopulation <= 0) return 0;
            double sleeve = SleevePerUnit;
            double handling = otherWork + 1.5 * sleeve;
            double affordable = handling > 0 ? Math.Min(quantity, AvailableFittingLabor / handling) : quantity;
            if (affordable <= 0) return 0;
            double metal = MetalPerUnit(part);
            if (metal == 0 && sleeve == 0) return affordable;
            if (metalworking == null) return 0;
            double stock = metalworking.ConductorMass, insulator = metalworking.InsulatorMass;
            double absolute = affordable * sitePopulation;
            if (recordOrder && (metal * absolute > stock || sleeve * absolute > insulator))
            {
                var order = electricalMaterials ??= new PlanetsElectricalLedger();
                order.UnfilledConductor = Math.Max(order.UnfilledConductor, metal * absolute - stock);
                order.UnfilledInsulator = Math.Max(order.UnfilledInsulator, sleeve * absolute - insulator);
                if (part == ElectricalPart.Generator)
                {
                    if (metal * absolute > stock) order.GeneratorOrdersMissingConductor++;
                    if (sleeve * absolute > insulator) order.GeneratorOrdersMissingInsulation++;
                }
            }
            if (metal > 0) affordable = Math.Min(affordable, (stock / sitePopulation) / metal);
            if (sleeve > 0) affordable = Math.Min(affordable, (insulator / sitePopulation) / sleeve);
            return affordable;
        }

        internal void FitElectrical(ElectricalPart part, double installed)
        {
            if (installed <= 0) return;
            double metal = MetalPerUnit(part) * installed * sitePopulation;
            double sleeve = SleevePerUnit * installed;
            if (metal == 0 && sleeve == 0) return;
            double insulation = sleeve * sitePopulation;
            if (metalworking == null ||
                metal - metalworking.ConductorMass > 1e-12 * metal ||
                insulation - metalworking.InsulatorMass > 1e-12 * insulation ||
                !PayDesignWork(1.5 * sleeve, 0))
                throw new InvalidOperationException($"Unfunded {part}: metal {metal:R}/{metalworking?.ConductorMass:R}, sleeve {insulation:R}/{metalworking?.InsulatorMass:R}, work {1.5 * sleeve:R}/{labor:R}, meals {food - foodForSale:R}, order {installed:R}, population {sitePopulation:R}.");
            var ledger = electricalMaterials ??= new PlanetsElectricalLedger();
            metalworking.ConductorMass = Math.Max(0, metalworking.ConductorMass - metal);
            metalworking.InsulatorMass = Math.Max(0, metalworking.InsulatorMass - sleeve * sitePopulation);
            ledger.InsulationMass += sleeve * sitePopulation;
            ledger.InsulationWork += 1.5 * sleeve * sitePopulation;
            switch (part)
            {
                case ElectricalPart.Generator: ledger.GeneratorConductorMass += metal; break;
                case ElectricalPart.Contact: ledger.ContactConductorMass += metal; break;
                case ElectricalPart.Circuit: ledger.CircuitConductorMass += metal; break;
                case ElectricalPart.ExportRack: ledger.RackConductorMass += metal; break;
            }
        }

        // Existing submerged plant needs a small share of its packed joints renewed
        // under pressure. Only the fraction actually serviced supplies electricity.
        private double ServiceGenerator(double installed)
        {
            if (installed <= 0 || SleevePerUnit == 0) return installed;
            const double exposedFraction = .04;
            double renewed = ElectricalCapacity(ElectricalPart.SealRepair, installed * exposedFraction, 0);
            FitElectrical(ElectricalPart.SealRepair, renewed);
            return Math.Min(installed, renewed / exposedFraction);
        }

        private static double PortSealsDue(PlanetsRegionalPort port, double power) =>
            port.Generation > 0 ? .04 * port.Mounted * Math.Min(1, power / port.Generation) : 0;

        private bool CanServicePort(PlanetsRegionalPort port, double power, double handling, bool recordOrder)
        {
            double replacement = PortSealsDue(port, power);
            return SleevePerUnit == 0 || replacement > 0 &&
                ElectricalCapacity(ElectricalPart.SealRepair, replacement, handling / replacement, recordOrder) >= replacement;
        }

        private void ServicePort(PlanetsRegionalPort port, double power) =>
            FitElectrical(ElectricalPart.SealRepair, PortSealsDue(port, power));

        private double BuildGenerator(double requested, long year)
        {
            double units = Math.Min(Math.Max(0, 1 - generator), Math.Min(requested,
                Math.Min(AvailableFittingLabor, .25 * AvailableShopOre / .30)));
            units = ElectricalCapacity(ElectricalPart.Generator, units, 1);
            double built = Build(units, .30);
            FitElectrical(ElectricalPart.Generator, built);
            if (built > 0 && electricalMaterials!.FirstGeneratorYear < 0)
            {
                electricalMaterials.FirstGeneratorYear = year;
                electricalMaterials.FirstGeneratorDepthKm = metalworking!.WaterDepthKm;
            }
            return built;
        }

        internal static void FillElectricalOrders(PlanetsIndustry a, PlanetsIndustry b, int edges)
            => FillElectricalOrders(a, b, edges, 0, 0);

        private static void FillElectricalOrders(PlanetsIndustry a, PlanetsIndustry b, int edges,
            double reservedA, double reservedB)
        {
            if (a == b || a.region == b.region || edges < 1 || a.metalworking == null || b.metalworking == null ||
                a.sitePopulation <= 0 || b.sitePopulation <= 0 || a.freight <= reservedA || b.freight <= reservedB)
                return;
            Sell(a, b, edges, reservedA, reservedB, false);
            Sell(b, a, edges, reservedB, reservedA, false);
            Sell(a, b, edges, reservedA, reservedB, true);
            Sell(b, a, edges, reservedB, reservedA, true);
        }

        private static void Sell(PlanetsIndustry seller, PlanetsIndustry buyer, int edges,
            double sellerReservation, double buyerReservation, bool insulation)
        {
            double demand = insulation ? buyer.UnfilledInsulatorOrder : buyer.UnfilledConductorOrder;
            if (demand <= 0) return;
            var source = seller.metalworking!;
            var destination = buyer.metalworking!;
            double supply = insulation ? source.InsulatorMass : source.ConductorMass;
            // The seller cannot export an input it has just tried to buy for itself.
            if (supply <= 0 || (insulation ? seller.UnfilledInsulatorOrder : seller.UnfilledConductorOrder) > 0) return;
            double freight = Math.Min((seller.freight - sellerReservation) * seller.sitePopulation,
                (buyer.freight - buyerReservation) * buyer.sitePopulation);
            double payment = Math.Min(Math.Max(0, buyer.food - buyer.foodForSale) * buyer.sitePopulation,
                Math.Max(0, 1 - seller.food) * seller.sitePopulation);
            // One unit of unpromised food buys one unit of material. Carriers at both
            // ends move the material and the return payment over the entire route.
            double mass = Math.Min(demand, Math.Min(supply, Math.Min(payment, freight / (2 * edges))));
            if (mass <= 0) return;
            var sale = seller.electricalMaterials ??= new PlanetsElectricalLedger();
            var order = buyer.electricalMaterials!;
            if (insulation)
            {
                source.InsulatorMass -= mass; destination.InsulatorMass += mass;
                sale.InsulatorSold += mass; order.InsulatorBought += mass; order.UnfilledInsulator -= mass;
            }
            else
            {
                source.ConductorMass -= mass; destination.ConductorMass += mass;
                sale.ConductorSold += mass; order.ConductorBought += mass; order.UnfilledConductor -= mass;
            }
            double haul = 2 * edges * mass;
            buyer.food -= mass / buyer.sitePopulation; seller.food += mass / seller.sitePopulation;
            buyer.freight -= haul / buyer.sitePopulation; seller.freight -= haul / seller.sitePopulation;
            order.FoodPaid += mass; sale.FoodReceived += mass;
            order.FreightUsed += haul; sale.FreightUsed += haul;
        }
    }
}
