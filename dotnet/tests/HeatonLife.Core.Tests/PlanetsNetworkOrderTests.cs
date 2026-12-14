using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsNetworkOrderTests
    {
        [Fact]
        public void RepairsAndReplacementCrewsDoNotEarnTheSameClockMilestoneAgain()
        {
            var town = new PlanetsSettlement(0, 0, 1, "Mammals") { Stock = 1 };
            var shop = town.Industry;
            shop.OpenSurvey(town, 9, 100);
            var port = shop.RegionalPort!;
            Assert.Equal(100L, port.FirstTerminalYear);
            Assert.Equal(100L, port.FirstOperatorYear);
            port.Technicians = port.Mounted = 0;
            shop.RecordTerminalProgress(101);
            port.Mounted = .003;
            port.Technicians = .001;
            shop.RecordTerminalProgress(102);
            Assert.Equal(100L, port.FirstTerminalYear);
            Assert.Equal(100L, port.FirstOperatorYear);
            Assert.False(port.Operating);
        }

        [Fact]
        public void PaidContactOrderPreservesEquipmentContractAndOperatorMeals()
        {
            var hub = new PlanetsIndustry();
            var partner = new PlanetsIndustry();
            for (int tick = 0; tick < 54; tick++)
            {
                PlanetsIndustryTests.ProduceChangingGoods(hub, partner, tick);
                hub.OpenDistrict(1, 1, .2, .1, .79);
                if (tick == 53) break;
                PlanetsIndustry.Exchange(hub, partner);
                hub.Finish();
                partner.Finish();
            }
            Assert.True(hub.HasPortStock);
            var town = new PlanetsSettlement(0, 0, 1, "Mammals") { Stock = 1 };
            var buyer = town.Industry;
            buyer.OpenSurvey(town, 9, 100);
            var port = buyer.RegionalPort!;
            port.Contacts = 0;
            PlanetsIndustry.SendReplacementOrder(hub, buyer);
            Assert.Equal(0, port.Contacts);
            double ore = hub.OreInventory, food = hub.FoodInventory;
            using (var hold = buyer.ReserveRenewal(.0002))
            {
                Assert.True(hold.HasValue);
                Assert.Equal(.2 - .00055, buyer.AvailableFittingLabor, 12);
                PlanetsIndustry.SendReplacementOrder(hub, buyer, .0002);
            }
            Assert.Equal(.0002, port.Contacts, 12);
            Assert.Equal(.0002, port.SuppliedContacts, 12);
            Assert.Equal(0, port.Supplier);
            Assert.Equal(.0002, hub.OreInventory - ore, 12);
            Assert.Equal(.0002, .5 - buyer.OreInventory, 12);
            Assert.Equal(.00005, food - hub.FoodInventory, 12);
            Assert.Equal(.00005, 1 - buyer.FoodInventory, 12);
            Assert.Equal(.2 - .0002, buyer.AvailableFittingLabor, 12);
            Assert.Equal(0, buyer.PacketsReceived);
        }

        [Fact]
        public void OfflineRouteCanRetryButCannotClaimAFreshPacket()
        {
            var first = new PlanetsSettlement(0, 0, 1, "Mammals") { Stock = 1 };
            var second = new PlanetsSettlement(1, 1, 1, "Mammals") { Stock = 1 };
            var a = first.Industry;
            var b = second.Industry;
            a.OpenSurvey(first, 9, 100);
            b.OpenSurvey(second, 9, 100);
            PlanetsIndustry.OperateDistrictLink(a, b);
            Assert.True(a.PortOperating);
            Assert.Equal(1, a.LastPacketPeer);
            foreach (var shop in new[] { a, b })
            {
                shop.Idle();
                shop.OpenDistrict(1, 1, .2, .1, .79);
            }
            PlanetsIndustry.OperateDistrictLink(a, b);
            Assert.Equal(1, a.DistrictServicePeer(104));
            Assert.Equal(0, b.DistrictServicePeer(104));
            Assert.Equal(-1, a.DistrictServicePeer(105));
            Assert.False(a.PortOperating);
            Assert.Equal(0, a.PacketsReceived);
            Assert.Equal(-1, a.LastPacketPeer);
            Assert.Equal(100L, a.LastMessageYear);
            Assert.Null(a.ReserveRenewal(.0002));
        }

        [Fact]
        public void AConfirmedBackOrderReservesFiniteStockAndExpiresWithTheRoute()
        {
            var shop = PlanetsIndustry.ProvisionPrecisionBench();
            var service = new PlanetsWorkshopMaintenance();
            service.Begin(0, 1);
            Assert.Equal(.0002, service.ReservedContacts(.001, .0012, .0002), 12);
            Assert.False(service.CanSupply(shop, .0004, .0002, .01));
            Assert.Equal(0, service.PartsDispatched);
            Assert.Equal(0, shop.PowerConsumed);

            service.Begin(0, 1);
            Assert.Equal(.0006, service.ReservedContacts(.001, .0012, .0002), 12);
            Assert.Equal(.0001, service.ReservedContacts(.001, .0001, .0002), 12);
            Assert.Equal(0, service.ReservedContacts(0, .0012, .0002), 12);

            // A whole accounting interval passed with no confirmed partner demand.
            service.Begin(0, 1);
            Assert.Equal(.0002, service.ReservedContacts(.001, .0012, .0002), 12);
        }
    }
}
