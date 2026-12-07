using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsReservePayrollTests
    {
        [Fact]
        public void AnEstablishedFarmPaysForRetainedJobsOutOfItsOpeningStore()
        {
            var site = new PlanetsSettlement(0, 0, 1, "test")
            {
                CurrentLevel = 3,
                LocalLevel = 2,
                Reserve = 1,
                ManagedHarvest = .5,
                ProductiveHarvests = 2,
                PaidLabor = .38,
                PaidCargo = .23
            };
            PlanetsFoodWeb.ProvisionSettlement(site, 1, 0);
            Assert.Equal(3, site.LocalLevel);
            Assert.Equal(.38, site.PaidLabor, 12);
            Assert.Equal(.23, site.PaidCargo, 12);
            Assert.Equal(.80, site.Reserve + site.PaidLabor + site.PaidCargo, 12);
            Assert.True(site.Reserve >= .12);
        }

        [Fact]
        public void PriorJobsCannotUseEmergencyMealsOrThisSeasonsDeposit()
        {
            var farm = new PlanetsSettlement(0, 0, 1, "test")
            {
                CurrentLevel = 3,
                LocalLevel = 2,
                Reserve = .3,
                ManagedHarvest = .5,
                ProductiveHarvests = 2,
                PaidLabor = .38,
                PaidCargo = .23
            };
            double gain = PlanetsFoodWeb.ProvisionSettlement(farm, 1, -.20);
            Assert.Equal(0, gain, 12);
            Assert.Equal(.20, farm.ReserveWithdrawal, 12);
            Assert.Equal(.04, farm.Reserve, 12);
            Assert.Equal(0, farm.PaidLabor + farm.PaidCargo);

            farm.Reserve = .15;
            farm.PaidCargo = farm.PaidLabor = .5;
            farm.LocalLevel = 2;
            gain = PlanetsFoodWeb.ProvisionSettlement(farm, 1, .20);
            Assert.Equal(.168, farm.Reserve, 12);
            Assert.Equal(.20 - .048, farm.PaidLabor + farm.PaidCargo + gain, 12);
        }
    }
}
