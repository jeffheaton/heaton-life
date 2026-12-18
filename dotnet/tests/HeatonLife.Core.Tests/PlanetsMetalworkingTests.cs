using System;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsMetalworkingTests
    {
        [Fact]
        public void ShoreCrewPaysForTheLiningDriesFuelAndShipsOnlyOrderedSeals()
        {
            const double stock = 2 * .0001 / 8;
            const long start = 4_001_000_000L;
            var web = PlanetsSession.Create(new PlanetConfig(7, bands: 2, sectors: 4), 7).World.FoodWeb!;
            var site = web.Societies!.Add(0, 0, 1, "Hunters");
            site.Stock = stock;
            var shop = site.Industry;
            shop.OpenSurvey(site, 6, start);
            var kiln = shop.ConfigureMetalworking(.09);
            Assert.Equal(0, shop.ElectricalCapacity(ElectricalPart.SealRepair, .05, .1));
            Assert.Equal(0, shop.UnfilledConductorOrder);
            double order = shop.UnfilledInsulatorOrder, ore = 0, lining = order / .4;
            double Shift(int n) => shop.WorkMinerals(start + n * 1_000_000L, 1, true, .1 * stock, ref ore, 1, 1);

            double gathered = Shift(0);
            Assert.True(kiln.HasShoreKiln);
            Assert.Equal(lining, kiln.ShoreFreightUsed);
            Assert.Equal(2.62 * lining / .65, gathered, 15);
            Assert.Equal(.5 - lining / stock, shop.OreInventory, 15);
            double labor = (1.2 * lining + .4 * gathered) / stock;
            Assert.Equal(.2 - labor, shop.AvailableFittingLabor, 15);
            Assert.Equal(1 - .25 * labor, shop.FoodInventory, 15);
            Assert.Null(kiln.FirstFiringYear);
            Assert.Equal(0, kiln.InsulatorMass);

            Shift(1);
            Assert.Equal(start + 1_000_000, kiln.FirstFiringYear);
            Assert.Equal(.96 * order, kiln.InsulatorMass, 15);
            Assert.Equal(.04 * order, shop.UnfilledInsulatorOrder, 15);
            Assert.Equal(2.62 * .96 * lining, kiln.FuelBurned, 15);
            Shift(2);
            Assert.Equal(0, shop.UnfilledInsulatorOrder);
            Assert.Equal(order, kiln.InsulatorMass, 15);
            Assert.Equal(order, kiln.FiredCeramic, 15);
            Assert.Equal((1.04 + 1.4) * lining, kiln.ShoreFreightUsed, 15);
            Assert.Equal(0, kiln.SmeltedMetal);
            Assert.Equal(0, shop.ElectricalMaterials!.InsulatorBought);
            Assert.Equal(0, Shift(3));
            Assert.Equal(order, kiln.FiredCeramic, 15);
        }

        [Theory]
        [InlineData(0)]
        [InlineData(.25)]
        [InlineData(1)]
        public void ShoreSmeltsOnlyTheShortfallAfterWorkingNativeMetal(double nativeShare)
        {
            const double stock = 2 * .0001 / 8;
            var site = PlanetsSession.Create(new PlanetConfig(7, bands: 2, sectors: 4), 7)
                .World.FoodWeb!.Societies!.Add(0, 0, 1, "Hunters");
            site.Stock = stock;
            var shop = site.Industry;
            shop.OpenSurvey(site, 6, 0);
            var kiln = shop.ConfigureMetalworking(.09);
            kiln.InsulatorMass = stock;
            Assert.Equal(0, shop.ElectricalCapacity(ElectricalPart.Generator, .02, .1));
            Assert.Equal(0, shop.UnfilledInsulatorOrder);
            double order = shop.UnfilledConductorOrder, native = nativeShare * order;
            double vein = native, charge = (order - native) / .16;
            void Shift(int n) => shop.WorkMinerals(n * 1_000_000L, 1, true, .1 * stock, ref vein, 1, 1);

            Shift(0);
            Assert.Equal(0, vein);
            Assert.Equal(native, kiln.NativeMetalRecovered);
            Assert.Equal(order - native, shop.UnfilledConductorOrder, 15);
            Assert.Equal(charge, kiln.hearthCapacity, 15);
            Assert.Null(kiln.FirstSmeltYear);
            Assert.Equal(native, kiln.ConductorMass);
            Assert.Equal(2.62 * charge / .65, kiln.FuelGathered, 15);

            Shift(1);
            Assert.Equal(charge > 0 ? 1_000_000L : (long?)null, kiln.FirstSmeltYear);
            Assert.Equal(2.62 * .96 * charge, kiln.FuelBurned, 15);
            Assert.Equal(.04 * (order - native), shop.UnfilledConductorOrder, 15);
            Shift(2);
            Assert.Equal(0, shop.UnfilledConductorOrder, 15);
            Assert.Equal(order - native, kiln.SmeltedMetal, 15);
            Assert.Equal(order, kiln.ConductorMass, 15);
            Assert.Equal(0, kiln.FiredCeramic);
            Assert.Equal((1.04 + 1.16) * charge, kiln.ShoreFreightUsed, 15);
            double ore = native / .10 + 2.04 * charge;
            Assert.Equal(.5 - ore / stock, shop.OreInventory, 14);
            double labor = .8 * native / .10 + (1.2 * 1.04 + .65) * charge + .4 * kiln.FuelGathered;
            Assert.Equal(.2 - labor / stock, shop.AvailableFittingLabor, 14);
            Assert.Equal(1 - .25 * labor / stock, shop.FoodInventory, 14);
        }

        [Theory]
        [InlineData(.5, 0)]
        [InlineData(1, .25)]
        public void LimitedShoreFreightReturnsSealsBeforeMetal(double clayShare, double oreShare)
        {
            const double stock = 2 * .0001 / 8;
            var site = PlanetsSession.Create(new PlanetConfig(7, bands: 2, sectors: 4), 7)
                .World.FoodWeb!.Societies!.Add(0, 0, 1, "Hunters");
            site.Stock = stock;
            var shop = site.Industry;
            shop.OpenSurvey(site, 6, 0);
            var kiln = shop.ConfigureMetalworking(.09);
            shop.ElectricalCapacity(ElectricalPart.Generator, .02, .1);
            double seals = shop.UnfilledInsulatorOrder, wire = shop.UnfilledConductorOrder, vein = 0;
            shop.WorkMinerals(0, 1, true, .1 * stock, ref vein, 1, 1);
            double lining = seals / .4 + wire / .16;
            Assert.Equal(lining, kiln.hearthCapacity, 15);
            double haul = 1.4 * clayShare * seals / .4 + 1.16 * oreShare * wire / .16;
            var freight = typeof(PlanetsIndustry).GetField("freight",
                System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance)!;
            freight.SetValue(shop, (.04 * lining + haul) / stock);
            shop.WorkMinerals(1_000_000, 1, true, .1 * stock, ref vein, 1, 1);
            Assert.Equal(0, (double)freight.GetValue(shop)!, 15);
            Assert.Equal(1.04 * lining + haul, kiln.ShoreFreightUsed, 15);
            Assert.Equal(clayShare * seals, kiln.FiredCeramic, 15);
            Assert.Equal(oreShare * wire, kiln.SmeltedMetal, 15);
            Assert.Equal((1 - clayShare) * seals, shop.UnfilledInsulatorOrder, 15);
            Assert.Equal((1 - oreShare) * wire, shop.UnfilledConductorOrder, 15);
        }

        [Theory]
        [InlineData(-1, -1)]
        [InlineData(1, 2)]
        [InlineData(3, 3)]
        public void FloodedOrRelocatedShoreCannotReuseHotWork(int nextRegion, int nextOrigin)
        {
            var site = PlanetsSession.Create(new PlanetConfig(7, bands: 2, sectors: 4), 7)
                .World.FoodWeb!.Societies!.Add(0, 0, 1, "Hunters");
            site.Stock = 1;
            var shop = site.Industry;
            shop.OpenSurvey(site, 6, 0);
            var kiln = shop.ConfigureMetalworking(.09);
            shop.ElectricalCapacity(ElectricalPart.Generator, .05, .1);
            double ore = 0;
            Assert.True(shop.WorkMinerals(0, 1, true, 1, ref ore, 1, 1) > 0);
            shop.WorkMinerals(1_000_000, 1, nextRegion >= 0, 1, ref ore, nextRegion, nextOrigin);
            Assert.Equal(nextRegion >= 0, kiln.HasShoreKiln);
            Assert.Equal(0, kiln.FiredCeramic);
            Assert.Equal(0, kiln.FuelBurned);
            Assert.Equal(0, kiln.SeasonedFuel);
        }

        [Fact]
        public void RecyclingRetainsAbsoluteScrapAndPaysWorkersBeforeCreditingConductor()
        {
            var site = PlanetsSession.Create(new PlanetConfig(7, bands: 2, sectors: 4), 7)
                .World.FoodWeb!.Societies!.Add(0, 0, 1, "Mammals");
            site.Stock = 1.5;
            var shop = site.Industry;
            shop.OpenSurvey(site, 9, 0);
            var metal = shop.ConfigureMetalworking(.09);
            double vein = 0;

            // Surveyed capacity is .2 generators, .02 circuits and .02 computers.
            shop.Idle();
            double scrap = .15 * 1.5 * (.12 * .2 + .16 * .04);
            shop.WorkMinerals(1, 0, false, 0, ref vein);
            Assert.Equal(scrap, metal.ScrapMetal, 14);
            Assert.Equal(0, metal.RecycledMetal);
            Assert.Equal(0, metal.ConductorMass);

            // Doubling the population cannot double recoverable wire. Labor is scarce.
            shop.Produce(.005, 0, 0, 0, 0, 3, 2);
            scrap += .15 * 1.5 * (.12 * .2 * .88 + .16 * .04 * .84);
            Assert.Equal(scrap, metal.ScrapMetal, 14);
            shop.ElectricalCapacity(ElectricalPart.Generator, .02, .1);
            double order = shop.UnfilledConductorOrder;
            double work = shop.AvailableFittingLabor, food = shop.FoodInventory;
            double sorted = .25 * work / .8 * 3;
            Assert.True(sorted < scrap && .5 * sorted < order);
            shop.WorkMinerals(2, 0, false, 0, ref vein);
            Assert.Equal(.75 * work, shop.AvailableFittingLabor, 14);
            Assert.Equal(food - .25 * .25 * work, shop.FoodInventory, 14);
            Assert.Equal(scrap - sorted, metal.ScrapMetal, 14);
            Assert.Equal(.5 * sorted, metal.RecycledMetal, 14);
            Assert.Equal(order - .5 * sorted, shop.UnfilledConductorOrder, 14);

            shop.Produce(.2, .3, 0, 0, 0, 1.5, 3);
            scrap += .15 * 1.5 * (.12 * .2 * .88 * .88 + .16 * .04 * .84 * .84);
            shop.WorkMinerals(3, 0, false, 0, ref vein);
            Assert.Equal(0, metal.ScrapMetal);
            Assert.Equal(.5 * scrap, metal.RecycledMetal, 14);
            Assert.Equal(metal.RecycledMetal, metal.ConductorMass);
            Assert.Equal(0, metal.NativeMetalRecovered + metal.SmeltedMetal);
        }

        [Fact]
        public void OnlyLocalRegulatorContactsRetireWithTheNextShift()
        {
            var food = new PlanetsIndustry();
            var ore = new PlanetsIndustry();
            for (int tick = 0; tick <= 65; tick++)
            {
                PlanetsIndustryTests.ProduceChangingGoods(food, ore, tick);
                PlanetsIndustry.Exchange(food, ore);
                food.Finish();
                ore.Finish();
            }
            Assert.True(ore.Maintenance!.PartsDispatched > 0);
            var bench = ore.Precision!;
            Assert.True(bench.PartsAccepted > bench.PartsRequired);
            var metal = ore.Metalworking!;
            double faces = .15 * bench.PartsRequired * 1.5;
            Assert.Equal(faces, metal.regulatorMetal, 14);

            // Switch off the shop. The retired hardware and local faces enter scrap once.
            double Hardware(string field) => (double)typeof(PlanetsIndustry).GetField(field,
                System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)!.GetValue(ore)!;
            double WindingsAndTraces() => .15 * 1.5 * (.12 * Hardware("generator") +
                .16 * (Hardware("circuits") + Hardware("computer")));
            double scrap = metal.ScrapMetal + WindingsAndTraces() + faces;
            ore.Idle();
            Assert.Equal(0, metal.regulatorMetal);
            Assert.Equal(scrap, metal.ScrapMetal, 14);
            scrap += WindingsAndTraces();
            ore.Idle();
            Assert.Equal(scrap, metal.ScrapMetal, 14);
            Assert.Equal(0, metal.RecycledMetal);
        }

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
            Assert.Equal(canFire ? .04508898330849687 : 0, shop.SmeltedMetal, 12);
            Assert.Equal(canFire ? .02130970268696241 : 0, shop.FiredCeramic, 12);
            var orders = a.ElectricalMaterials!;
            double supply = shop.NativeMetalRecovered + shop.SmeltedMetal + shop.RecycledMetal + orders.ConductorBought;
            double used = orders.GeneratorConductorMass + orders.CircuitConductorMass + orders.ContactConductorMass +
                orders.RackConductorMass + orders.ConductorSold + shop.ConductorMass;
            Assert.Equal(supply, used, 14);
            Assert.Equal(gathered, shop.FuelGathered, 12);
            Assert.InRange(shop.FuelBurned, 0, gathered);
            if (canFire) Assert.True(shop.FirstSmeltYear > shop.FirstColdWorkedYear);
        }
    }
}
