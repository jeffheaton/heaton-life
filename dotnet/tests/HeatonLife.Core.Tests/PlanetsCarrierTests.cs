using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsCarrierTests
    {
        [Fact]
        public void FreightAcrossAnOccupiedCorridorCannotBridgeTwoOperatingComputers()
        {
            var nearA = new PlanetsIndustry();
            var nearB = new PlanetsIndustry();
            var farA = new PlanetsIndustry();
            var farB = new PlanetsIndustry();
            for (int tick = 0; tick < 400; tick++)
            {
                PlanetsIndustryTests.ProduceChangingGoods(nearA, nearB, tick);
                PlanetsIndustryTests.ProduceChangingGoods(farA, farB, tick);
                PlanetsIndustry.Exchange(nearA, nearB);
                if (nearA.PacketsReceived > 0)
                {
                    Assert.True(farA.ComputerOperations > 0 && farB.ComputerOperations > 0);
                    PlanetsIndustry.ExchangeCargo(farA, farB, 4);
                    Assert.True(farA.TradeReceived > 0 && farB.TradeReceived > 0);
                    Assert.Equal(0, farA.PacketsReceived + farB.PacketsReceived);
                    return;
                }
                PlanetsIndustry.Exchange(farA, farB);
                nearA.Finish();
                nearB.Finish();
                farA.Finish();
                farB.Finish();
            }
            Assert.Fail("The reference pair never established a working connection.");
        }

        [Fact]
        public void LongHaulMovesLessCargoWithTheSameLaborAndBalancesBothInventories()
        {
            static (PlanetsIndustry food, PlanetsIndustry ore) Ports()
            {
                var food = new PlanetsIndustry();
                var ore = new PlanetsIndustry();
                food.Produce(.10, .065, .30, .5, 12, 1);
                ore.Produce(.10, .055, .55, .60, 16, 1.5);
                return (food, ore);
            }
            var direct = Ports();
            var distant = Ports();
            double foodBefore = distant.food.FoodInventory + 1.5 * distant.ore.FoodInventory;
            double oreBefore = distant.food.OreInventory + 1.5 * distant.ore.OreInventory;
            PlanetsIndustry.Exchange(direct.food, direct.ore);
            PlanetsIndustry.ExchangeCargo(distant.food, distant.ore, 4);
            Assert.Equal(1, distant.food.PhysicalTrades);
            Assert.Equal(1, distant.ore.PhysicalTrades);
            Assert.InRange(distant.food.TradeSent, double.Epsilon, direct.food.TradeSent);
            Assert.True(distant.food.TradeSent < direct.food.TradeSent);
            Assert.Equal(distant.food.TradeSent, 1.5 * distant.ore.TradeReceived, 12);
            Assert.Equal(distant.food.TradeReceived, 1.5 * distant.ore.TradeSent, 12);
            Assert.Equal(foodBefore, distant.food.FoodInventory + 1.5 * distant.ore.FoodInventory, 12);
            Assert.Equal(oreBefore, distant.food.OreInventory + 1.5 * distant.ore.OreInventory, 12);
            Assert.Equal(0, distant.food.PacketsSent + distant.ore.PacketsSent);

            var reserved = Ports();
            PlanetsIndustry.ExchangeCargo(reserved.food, reserved.ore, 4, 1, 1);
            Assert.Equal(0, reserved.food.TradeSent + reserved.ore.TradeSent);
            Assert.Equal(foodBefore, reserved.food.FoodInventory + 1.5 * reserved.ore.FoodInventory, 12);
            Assert.Equal(oreBefore, reserved.food.OreInventory + 1.5 * reserved.ore.OreInventory, 12);
        }
    }
}
