using System;

namespace HeatonLife.Planet
{
    // A million-year interval accounts for the work of successive cohorts. Equipment, stores
    // and staffing are per unit of local population. Inter-port cargo is measured in absolute mass.
    public sealed partial class PlanetsWorkshopMaintenance
    {
        public double Specialists { get; private set; }
        public double Trainees { get; private set; }
        public double Graduates { get; private set; }
        public double SpecialistsRetired { get; private set; }
        public double TrainingLabor { get; private set; }
        public double SpareParts { get; internal set; }
        public double WornParts { get; private set; }
        public double PartsMade { get; private set; }
        public double PartsInstalled { get; private set; }
        public double MachiningPower { get; private set; }
        public double MillPartsRequired { get; private set; }
        public double SpecialistCapacity { get; private set; }
        public double PartsDispatched { get; private set; }
        public double PartsReceived { get; private set; }
        public double NetworkPartsRequired { get; private set; }
        public double NetworkPowerRequired { get; private set; }
        public double NetworkPower { get; private set; }
        public bool AttemptedNetworkSupply { get; private set; }
        public string? NetworkShortage { get; private set; }
        private double pupilsDue, availableSkill, fittingLabor;
        private double lastDispatchPerResident;

        internal void Begin(double survivingMill, int openingRatio)
        {
            // Repeated interruption loses both trained people and students who never qualify.
            SpecialistsRetired = .25 * Specialists;
            Specialists -= SpecialistsRetired;
            SpareParts *= .96;
            pupilsDue = Trainees;
            Trainees = Graduates = TrainingLabor = SpecialistCapacity = availableSkill = 0;
            double stages = DetMath.Log2(Math.Max(1, openingRatio));
            double bearingStock = (.10 + .03 * stages) * survivingMill;
            MillPartsRequired = WornParts = Math.Min(bearingStock, WornParts + .30 * bearingStock);
            PartsMade = PartsInstalled = MachiningPower = 0;
            PartsDispatched = PartsReceived = NetworkPower = NetworkPartsRequired = NetworkPowerRequired = 0;
            // The next allocation follows only a requirement quoted on the last exchange.
            // A canceled or missing route leaves its materials available for other work.
            if (!AttemptedNetworkSupply) lastDispatchPerResident = 0;
            AttemptedNetworkSupply = false;
            NetworkShortage = null;
        }

        internal double ReservedContacts(double installedComputer, double spares, double ownDemand)
        {
            if (installedComputer < .00035) return 0;
            double confirmedOrder = Math.Min(lastDispatchPerResident, spares);
            double unassigned = spares - confirmedOrder;
            return confirmedOrder + Math.Min(ownDemand, .25 * unassigned);
        }

        internal void Rescale(double ratio)
        {
            Specialists = Math.Min(1, Specialists * ratio);
            Trainees = Math.Min(1, Trainees * ratio);
            SpareParts = Math.Min(1, SpareParts * ratio);
            WornParts = Math.Min(1, WornParts * ratio);
            lastDispatchPerResident = Math.Min(1, lastDispatchPerResident * ratio);
        }

        // Called only by a workshop that independently reproduced its taught mill design
        // and has a live generator. New pupils spend this interval in the shop and qualify later.
        internal double ServiceMill(PlanetsIndustry site, PlanetsWorkshopCrew crew,
            int rigRatio, double installedMachine, double installedComputer, double work)
        {
            double rigStages = DetMath.Log2(Math.Max(1, rigRatio));
            fittingLabor = (1 + .20 * rigStages) / crew.Manipulation;
            // A shrinking community cannot deploy more specialists than trained helpers.
            SpecialistsRetired += Math.Max(0, Specialists - crew.Helpers);
            Specialists = Math.Min(Specialists, crew.Helpers);
            Graduates = Math.Min(pupilsDue, crew.Helpers - Specialists);
            Specialists += Graduates;
            // A demonstrated millwright can supervise a small bench cohort from scratch.
            // An established specialist school can train more. Both use actual current pupils.
            double pupils = Math.Min(crew.Apprentices, Math.Min(.12 * work,
                .003 * crew.Helpers + .70 * Specialists));
            double lesson = pupils * (.40 + .40 / crew.Learning) * fittingLabor;
            if (pupils > 0 && site.PayDesignWork(lesson, .08 * lesson))
            {
                Trainees = pupils;
                TrainingLabor = lesson;
            }

            SpecialistCapacity = availableSkill = Specialists * crew.Manipulation;
            NetworkPartsRequired = .00020 + .065 * installedComputer;
            NetworkPowerRequired = .00008 + .40 * NetworkPartsRequired;
            // Machine replacement pins from ore using the precision bench and generator.
            // The bench works with the main mill stopped. A past order guides the spare stock.
            double stockGoal = MillPartsRequired + 2 * Math.Max(NetworkPartsRequired, lastDispatchPerResident);
            double machiningLabor = .75 * fittingLabor;
            const double metalPerPart = 1.2;
            const double powerPerPart = .55;
            // Keep feedstock for the mill even when the spare bench has many orders.
            double metalBudget = .35 * site.AvailableShopOre / metalPerPart;
            double benchCapacity = Math.Min(.48 * availableSkill / machiningLabor,
                site.BuildableUnits(machiningLabor, metalPerPart));
            double order = Math.Min(Math.Max(0, stockGoal - SpareParts), Math.Min(benchCapacity, metalBudget));
            // A busy spare bench must leave power for the line it is servicing.
            double linePower = Math.Min(.5 * site.AvailablePower, .32 * installedMachine / .55);
            PartsMade = Math.Min(order, (site.AvailablePower - linePower) / powerPerPart);
            if (PartsMade > 0 && site.PayDesignWork(PartsMade * machiningLabor, PartsMade * metalPerPart))
            {
                MachiningPower = PartsMade * powerPerPart;
                site.SpendPower(MachiningPower);
                availableSkill -= PartsMade * machiningLabor;
                SpareParts += PartsMade;
            }
            else PartsMade = 0;

            double installLabor = .65 * fittingLabor;
            // An equipped computer port keeps part of its bench output for its partner's
            // contacts. A startup mill can use its entire stock to get its first line running.
            double plannedDispatch = Math.Max(NetworkPartsRequired, lastDispatchPerResident);
            double contacts = ReservedContacts(installedComputer, SpareParts, NetworkPartsRequired);
            lastDispatchPerResident = 0;
            double installed = Math.Min(WornParts, Math.Min(SpareParts - contacts,
                Math.Min(availableSkill, site.AvailableFittingLabor) / installLabor));
            if (installed > 0 && site.PayDesignWork(installLabor * installed, 0))
            {
                SpareParts -= installed;
                WornParts -= installed;
                availableSkill -= installLabor * installed;
                PartsInstalled = installed;
            }
            // Close the unserviceable lines. The serviced portion's output still depends
            // on ore, food, operators, and energy in the ordinary production account.
            return MillPartsRequired <= 0 ? 0 : installedMachine * PartsInstalled / MillPartsRequired;
        }

        // A receiver needs matched contacts made for the sender's equipment. Its own spare
        // stock supplies the far endpoint. Each candidate link checks both costs before either pays.
        internal bool CanSupply(PlanetsIndustry site, double outbound, double inbound, double freight)
        {
            // A signed exchange carries the requested replacement quantity, including
            // a back order when this port is too small to fill the first shipment.
            lastDispatchPerResident = Math.Max(lastDispatchPerResident, outbound);
            AttemptedNetworkSupply = true;
            NetworkShortage = SupplyShortage(site, outbound, inbound, freight, true);
            return NetworkShortage == null;
        }

        internal string? SupplyShortage(PlanetsIndustry site, double outbound, double inbound, double freight,
            bool recordOrder = false)
        {
            double labor = fittingLabor * (.55 * inbound + .20 * outbound);
            return SpareParts < outbound ? "spare parts"
                : freight < outbound + inbound ? "freight"
                : availableSkill < labor ? "specialist time"
                : site.AvailableFittingLabor < labor ? "workshop labor or food"
                : site.AvailablePower < NetworkPowerRequired ? "power"
                : outbound > 0 && site.ElectricalCapacity(ElectricalPart.Contact, outbound, labor / outbound, recordOrder) < outbound
                    ? "conductive facing or insulation for replacement contacts" : null;
        }

        internal void Supply(PlanetsIndustry site, double outboundMass, double inboundMass, double population)
        {
            double outbound = outboundMass / population, inbound = inboundMass / population;
            double labor = fittingLabor * (.55 * inbound + .20 * outbound);
            if (!site.PayDesignWork(labor, 0)) throw new InvalidOperationException("Confirmed fitting labor was unavailable.");
            // These spares were made as mechanical blanks. Fit their electrical faces
            // when dispatching, once only. The receiver installs the finished contact.
            site.FitElectrical(ElectricalPart.Contact, outbound);
            availableSkill -= labor;
            SpareParts -= outbound;
            lastDispatchPerResident = outbound;
            PartsDispatched = outboundMass;
            PartsReceived = inboundMass;
            NetworkPower = NetworkPowerRequired;
            site.SpendPower(NetworkPower);
        }
    }
}
