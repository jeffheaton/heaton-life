using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsGenerationOrderTests
    {
        [Theory]
        [InlineData(.001, true, 6, false)]
        [InlineData(.01, true, 7, false)]
        [InlineData(.03, true, 8, false)]
        [InlineData(.05, true, 8, true)]
        [InlineData(.13, true, 9, true)]
        [InlineData(.23, true, 9, true)]
        [InlineData(.60, false, 7, false)]
        public void OperatingEquipmentGetsPowerBeforeExpansion(double power, bool wire, int level, bool computing)
        {
            var food = new PlanetsIndustry();
            var ore = new PlanetsIndustry();
            for (int tick = 0; tick < 65; tick++)
            {
                PlanetsIndustryTests.ProduceChangingGoods(food, ore, tick);
                PlanetsIndustry.Exchange(food, ore);
                food.Finish();
                ore.Finish();
            }

            // Only this shift's energy input changes. A second control removes
            // conductive metal to check that reserving power cannot replace a part.
            Assert.True(ore.ComputerOperations > 0);
            if (!wire) ore.Metalworking!.ConductorMass = 0;
            PlanetsIndustryTests.ProduceChangingGoods(food, ore, 65, orePower: power);
            var crew = ore.Maintenance!;
            Assert.Equal(level >= 7, ore.MachineOutput > .0001);
            Assert.Equal(level >= 8, ore.ElectronicReadings > 0);
            Assert.Equal(computing, ore.ComputerOperations > 0);
            if (power <= .13) Assert.True(crew.MachiningPower <= .5 * ore.PowerGenerated + 1e-14);
            if (level >= 7)
            {
                Assert.True(crew.PartsInstalled > 0);
                Assert.True(ore.PowerConsumed >= crew.MachiningPower + .32 * ore.MachineOutput - 1e-14);
            }
            if (!wire) Assert.Equal(0, ore.Precision!.PartsAccepted);
            if (level == 9)
            {
                Assert.True(ore.Precision!.PartsAccepted >= ore.Precision.PartsRequired);
                Assert.True(ore.AvailablePower >= crew.NetworkPowerRequired);
            }
            Assert.Equal(0, ore.PacketsReceived);
            double before = ore.PowerConsumed;
            PlanetsIndustry.Exchange(food, ore);
            Assert.Equal(level, ore.Finish());
            if (computing && level == 8) Assert.Equal("power", crew.NetworkShortage);
            Assert.Equal(level == 9, ore.PacketsReceived > 0 && food.PacketsReceived > 0);
            Assert.Equal(level == 9 ? crew.NetworkPowerRequired : 0, ore.PowerConsumed - before, 14);
            Assert.InRange(ore.PowerConsumed, 0, ore.PowerGenerated + 1e-14);
        }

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
