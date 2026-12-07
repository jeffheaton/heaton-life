using System;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsIndustry
    {
        // Reserve the regulator's own replacement faces first. Quote the additional
        // contacts the rack and circuit lines can pay to cut, fit and assemble.
        private double QuotePrecisionContacts(PlanetsWorkshopCrew crew, double specialists,
            double regulatorDemand, double work)
        {
            if (metalworking == null || crew.Manipulation <= 0 || specialists <= 0 || sitePopulation <= 0) return 0;
            double fitting = .55 / crew.Manipulation;
            double sleeve = SleevePerUnit;
            double faceWork = fitting + 1.5 * sleeve;
            double laborLeft = AvailableFittingLabor - faceWork * regulatorDemand;
            double specialistsLeft = specialists - fitting * regulatorDemand;
            double materialLeft = RefinedMaterial - 1.05 * regulatorDemand;
            double powerLeft = AvailablePower - .28 * regulatorDemand;
            double conductorLeft = metalworking.ConductorMass / sitePopulation - .15 * regulatorDemand;
            double sleevesLeft = metalworking.InsulatorMass / sitePopulation - sleeve * regulatorDemand;

            double Affordable(double order, double faces, double assemblyWork, double substrate, double assemblyPower, double wire)
            {
                double workPerUnit = faces * faceWork + assemblyWork + 1.5 * sleeve;
                double materialPerUnit = substrate + 1.05 * faces;
                double powerPerUnit = assemblyPower + .28 * faces;
                double wirePerUnit = wire + .15 * faces;
                double sleevesPerUnit = sleeve * (1 + faces);
                double quantity = Math.Min(order, Math.Min(laborLeft / workPerUnit, specialistsLeft / (fitting * faces)));
                quantity = Math.Min(quantity, Math.Min(materialLeft / materialPerUnit, powerLeft / powerPerUnit));
                quantity = Math.Min(quantity, conductorLeft / wirePerUnit);
                if (sleevesPerUnit > 0) quantity = Math.Min(quantity, sleevesLeft / sleevesPerUnit);
                quantity = Math.Max(0, quantity);
                laborLeft -= quantity * workPerUnit; specialistsLeft -= quantity * fitting * faces;
                materialLeft -= quantity * materialPerUnit; powerLeft -= quantity * powerPerUnit;
                conductorLeft -= quantity * wirePerUnit; sleevesLeft -= quantity * sleevesPerUnit;
                return quantity;
            }

            double racks = Affordable(demonstratedComputer ? Math.Max(0, requestedRacks - spareRacks) : 0,
                .25, 3, 4.05, 2.5, .45);
            // Local circuits and the circuit inventory sold as replacements use this same line.
            double computerOrder = Math.Max(0, Math.Min(1 - computer, Math.Min(.009 * work,
                Math.Min(laborLeft, Math.Min(materialLeft, powerLeft / 1.2)))));
            double target = .00035 + 4 * computerOrder + (electricalMaterials?.LastContactOrder ?? 0) / sitePopulation;
            double boardOrder = Math.Max(0, Math.Min(target - circuits, Math.Min(1 - circuits, .018 * work)));
            double boards = Affordable(boardOrder, 1.0 / 12, 1, .85, .8, .15);
            return .25 * racks + boards / 12;
        }
    }
}
