using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsNetworkOrderTests
    {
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
