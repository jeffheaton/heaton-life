using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsGenerationOrderTests
    {
        [Theory]
        [InlineData(0)]
        [InlineData(.12)]
        public void WorkingMillsCanBuyCircuitMaterialsDuringLimitedWireDeliveries(double depth)
        {
            var foodPort = new PlanetsIndustry();
            var orePort = new PlanetsIndustry();
            var ports = new[] { foodPort, orePort };
            foreach (var port in ports)
            {
                var warehouse = port.ConfigureMetalworking(depth);
                warehouse.ConductorMass = 10;
                warehouse.InsulatorMass = 10;
            }

            void RunShift(int shift)
            {
                PlanetsIndustryTests.ProduceChangingGoods(foodPort, orePort, shift);
                PlanetsIndustry.Exchange(foodPort, orePort);
                foodPort.Finish();
                orePort.Finish();
            }
            for (int shift = 0; shift < 120; shift++) RunShift(shift);

            // Retain the actual paid capital. Leave these two ports enough new wire to
            // make some boards or generators, but too little for both full order books.
            foreach (var port in ports) port.Metalworking!.ConductorMass = 0;
            double InstalledWire() => ports.Sum(port =>
            {
                var e = port.ElectricalMaterials!;
                return e.GeneratorConductorMass + e.ContactConductorMass + e.CircuitConductorMass + e.RackConductorMass;
            });
            double startWire = InstalledWire();
            double CircuitWire() => foodPort.ElectricalMaterials!.CircuitConductorMass + orePort.ElectricalMaterials!.CircuitConductorMass;
            double startBoards = CircuitWire();
            double SleeveBalance(PlanetsIndustry p) => p.Metalworking!.InsulatorMass + p.ElectricalMaterials!.InsulationMass;
            double startSleeves = SleeveBalance(foodPort) + SleeveBalance(orePort);
            const double delivery = .000125;
            int paidReadings = 0;
            for (int shift = 120; shift < 220; shift++)
            {
                foodPort.Metalworking!.ConductorMass += delivery;
                orePort.Metalworking!.ConductorMass += 1.5 * delivery;
                RunShift(shift);
                foreach (var port in ports)
                {
                    Assert.True(port.PowerConsumed <= port.PowerGenerated + 1e-12);
                    if (port.MachineOutput > .0001 && port.ElectronicReadings > 0)
                    {
                        Assert.True(port.PowerConsumed >= .00004);
                        paidReadings++;
                    }
                }
            }
            Assert.True(CircuitWire() > startBoards);
            Assert.True(paidReadings > 0);
            double remaining = foodPort.Metalworking!.ConductorMass + orePort.Metalworking!.ConductorMass;
            Assert.Equal(100 * 2.5 * delivery, InstalledWire() - startWire + remaining, 12);
            Assert.Equal(startSleeves, SleeveBalance(foodPort) + SleeveBalance(orePort), 12);
        }
    }
}
