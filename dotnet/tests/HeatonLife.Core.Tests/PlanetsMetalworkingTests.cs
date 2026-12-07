using System;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsMetalworkingTests
    {
        [Theory]
        [InlineData(0, false, false)]
        [InlineData(0, true, true)]
        [InlineData(.05, true, false)]
        [InlineData(.7, true, false)]
        public void GeneratorsNeedMetalAndSubmergedInstallationsNeedSleeves(double depth, bool metal, bool shouldRun)
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            foreach (var port in new[] { a, b })
                port.ConfigureMetalworking(depth).ConductorMass = metal ? 10 : 0;
            for (int tick = 0; tick < 300; tick++)
            {
                PlanetsIndustryTests.ProduceChangingGoods(a, b, tick);
                PlanetsIndustry.Exchange(a, b); a.Finish(); b.Finish();
            }
            Assert.Equal(shouldRun, (a.ElectricalMaterials?.GeneratorConductorMass ?? 0) > 0 ||
                (b.ElectricalMaterials?.GeneratorConductorMass ?? 0) > 0);
            if (!shouldRun) Assert.Equal(0, a.PowerGenerated + b.PowerGenerated);
        }

        [Fact]
        public void ProperlyInsulatedWetShopCanPowerAnElectricalMachine()
        {
            var a = new PlanetsIndustry(); var b = new PlanetsIndustry();
            foreach (var port in new[] { a, b })
            {
                var supplies = port.ConfigureMetalworking(.08);
                supplies.ConductorMass = 10; supplies.InsulatorMass = 10;
            }
            bool ran = false;
            for (int tick = 0; tick < 300; tick++)
            {
                PlanetsIndustryTests.ProduceChangingGoods(a, b, tick);
                PlanetsIndustry.Exchange(a, b); a.Finish(); b.Finish();
                ran |= a.MachineOutput > 0 && a.PowerGenerated > 0;
            }
            Assert.True(ran);
            Assert.True(a.ElectricalMaterials!.InsulationMass > 0);
            Assert.True(a.ElectricalMaterials.InsulationWork > 0);
        }

        [Fact]
        public void WetBuyerPaysForInsulationAndBothMarketsPayFreight()
        {
            var source = new PlanetsIndustry();
            var buyer = new PlanetsIndustry();
            var stock = source.ConfigureMetalworking(0);
            stock.ConductorMass = 1; stock.InsulatorMass = 1;
            var destination = buyer.ConfigureMetalworking(.12);
            destination.ConductorMass = 1;
            for (int tick = 0; tick < 250; tick++)
            {
                PlanetsIndustryTests.ProduceChangingGoods(source, buyer, tick);
                PlanetsIndustry.Exchange(source, buyer);
                source.Finish(); buyer.Finish();
            }
            var purchase = buyer.ElectricalMaterials!;
            var sale = source.ElectricalMaterials!;
            Assert.True(purchase.InsulatorBought > 0 && purchase.InsulationMass > 0);
            Assert.Equal(sale.InsulatorSold, purchase.InsulatorBought, 12);
            Assert.Equal(purchase.InsulatorBought, purchase.FoodPaid, 12);
            Assert.Equal(purchase.FoodPaid, sale.FoodReceived, 12);
            Assert.Equal(2 * purchase.FoodPaid, purchase.FreightUsed, 12);
            Assert.Equal(purchase.FreightUsed, sale.FreightUsed, 12);
            Assert.Equal(purchase.InsulatorBought, destination.InsulatorMass + purchase.InsulationMass, 12);
        }

        [Theory]
        [InlineData(0, 1, true)]
        [InlineData(0, 0, false)]
        [InlineData(.5, 1, false)]
        public void NativeMetalNeedsNoFireButOxideAndInsulatorsNeedADryFueledHearth(
            double depth, double oxidant, bool canFire)
        {
            var a = new PlanetsIndustry(); var b = new PlanetsIndustry();
            var shop = a.ConfigureMetalworking(depth);
            b.ConfigureMetalworking(.1);
            double vein = .0001, gathered = 0;
            for (int tick = 0; tick < 300; tick++)
            {
                long age = (tick + 1) * 1_000_000L;
                PlanetsIndustryTests.ProduceChangingGoods(a, b, tick);
                gathered += a.WorkMinerals(age, oxidant, depth == 0, .01, ref vein);
                PlanetsIndustry.Exchange(a, b);
                PlanetsIndustry.QuoteShoreMaterials(a, b, age);
                a.Finish(); b.Finish();
            }
            Assert.True(shop.NativeMetalRecovered > 0);
            Assert.InRange(Math.Abs(shop.NativeMetalRecovered + vein - .0001), 0, 1e-13);
            Assert.Equal(canFire, shop.FirstSmeltYear.HasValue);
            Assert.Equal(canFire, shop.FiredCeramic > 0);
            Assert.Equal(gathered, shop.FuelGathered, 12);
            Assert.InRange(shop.FuelBurned, 0, gathered);
            if (canFire) Assert.True(shop.FirstSmeltYear > shop.FirstColdWorkedYear);
        }
    }
}
