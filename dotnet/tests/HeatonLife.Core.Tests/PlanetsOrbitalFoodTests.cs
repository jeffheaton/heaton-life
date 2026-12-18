using System.Collections.Generic;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsOrbitalFoodTests
    {
        private static (PlanetsSession, PlanetsFoodWeb, Dictionary<int, PlanetsSettlement>, long) Chain(bool storm = false)
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            if (storm) session.TriggerDisaster("solar_storm", setting: 2);
            var web = session.World.FoodWeb!;
            var sites = web.Societies!.Settlements.ToDictionary(s => s.Region);
            foreach (var s in sites.Values)
            {
                // Isolate the two freight branches sharing relay 5537.
                if (s.Region is not (5409 or 5537 or 5538 or 5665)) s.CurrentLevel = 3;
                s.HouseholdFood = .58;
            }
            sites[5409].HouseholdFood = .95;
            sites[5665].HouseholdFood = .10;
            return (session, web, sites, session.OpeningYear + 1);
        }

        [Fact]
        public void FirstCheckReleaseIsASingleRealShipment()
        {
            var (session, web, sites, year) = Chain();
            Assert.True(web.DistributeRelief(year));
            Assert.False(web.DistributeRelief(year));
            var receipt = Assert.Single(web.Societies!.DistantFoodRelief);
            Assert.Equal(new[] { 5409, 5537, 5665 }, receipt.Route.ToArray());
            Assert.Equal((year, year), (receipt.FirstNeedYear, receipt.FirstDeliveryYear));
            Assert.Equal(receipt.FoodSent, (.95 - sites[5409].HouseholdFood) * sites[5409].Stock, 15);
            Assert.Equal(receipt.FoodSent, (sites[5665].HouseholdFood - .10) * sites[5665].Stock, 15);
            Assert.True(receipt.SourceAfter >= .60 && !receipt.RationMet);
            web.DistributeRelief(year + 1);
            var use = Assert.Single(session.SatelliteBenefits);
            Assert.Equal(("food", 1L, year, 5409, 5665), (use.Kind, use.Count, use.Year, use.From, use.To));
        }

        [Theory]
        [InlineData("service")]
        [InlineData("electronics")]
        [InlineData("power")]
        [InlineData("surplus")]
        [InlineData("route")]
        public void NoCreditWhenAnEarlyRequestCannotDeliver(string missing)
        {
            var (session, web, sites, year) = Chain(missing == "service");
            Assert.Equal(missing != "service", web.Societies!.HasSatelliteService(sites[5665].CivilizationId));
            if (missing == "electronics") sites[5409].Industry.ClearCivilianNetworkShift(year);
            if (missing == "power") sites[5665].Industry.OperateCivilianPower(sites[5665], 0, 0, true);
            if (missing == "surplus") sites[5409].HouseholdFood = .60;
            if (missing == "route") sites[5537].CurrentLevel = 3;
            web.DistributeRelief(year);
            Assert.Empty(web.Societies.DistantFoodRelief);
            sites[5409].HouseholdFood = .95;
            sites[5537].CurrentLevel = 5;
            web.DistributeRelief(year + 1);
            var receipt = Assert.Single(web.Societies.DistantFoodRelief);
            Assert.Equal((year, year + 1), (receipt.FirstNeedYear, receipt.FirstDeliveryYear));
            Assert.Empty(session.SatelliteBenefits);
        }

        [Fact]
        public void NewWarningCannotDisplaceOlderOrders()
        {
            var (session, web, sites, year) = Chain();
            sites[5665].CurrentLevel = 7;
            sites[5537].Stock *= .5; // Its throughput can only serve one.
            web.DistributeRelief(year);
            Assert.Empty(web.Societies!.DistantFoodRelief);
            sites[5538].HouseholdFood = .10;
            web.DistributeRelief(year + 1);
            var receipt = Assert.Single(web.Societies.DistantFoodRelief);
            Assert.Equal(new[] { 5409, 5537, 5665 }, receipt.Route.ToArray());
            Assert.Empty(session.SatelliteBenefits);
        }
    }
}
