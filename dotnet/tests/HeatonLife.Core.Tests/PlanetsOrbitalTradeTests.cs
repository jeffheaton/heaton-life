using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsOrbitalTradeTests
    {
        private static (PlanetsFoodWeb, PlanetsSocieties) Convoy()
        {
            var config = new PlanetConfig { bands = 2, sectors = 48 };
            var web = new PlanetsFoodWeb(config, 1);
            var map = Enumerable.Range(0, 96).Select(i => Physics.Neighbors(config, i)).ToArray();
            var culture = new PlanetsSocieties(96, map, config.sectors);
            for (int region = 0; region < 6; region++)
            {
                var site = culture.Add(region, region, 1, "Birds", surveyName: "A");
                site.LocalLevel = 3;
                site.Stock = site.HouseholdFood = 1;
                site.TrainedHelpers = .15;
                site.Industry.OpenSurvey(site, 9, 100);
                culture.Report(100, site, 9, "Survey");
            }
            var sites = culture.Settlements;
            for (int i = 0; i < 6; i += 2)
                PlanetsIndustry.OperateDistrictLink(sites[i].Industry, sites[i + 1].Industry);
            culture.RefreshSatellites(100, culture.WorkshopRoster, survey: true);
            // Clear a district pair. Only the farthest supplier can spare
            // contacts without borrowing from its own next exchange.
            for (int i = 0; i < 2; i++) sites[i].Industry.ClearCivilianNetworkShift(101);
            for (int i = 2; i < 5; i++) sites[i].Industry.RegionalPort!.Contacts = .0002;
            sites[0].Industry.RegionalPort!.Contacts = 0;
            return (web, culture);
        }

        [Fact]
        public void PaidFiveEdgeContactOrderRestartsARealExchange()
        {
            var (web, culture) = Convoy();
            var sites = culture.Settlements;
            var buyer = sites[0].Industry;
            var seller = sites[5].Industry;
            using (new PlanetsIndustry.CivilianPortShift(sites[5]))
                web.SupplyRemoteContacts(culture, culture.WorkshopRoster);
            var receipt = Assert.Single(culture.CaptureSatelliteBenefits());
            Assert.Equal(("parts", 5, 0), (receipt.Kind, receipt.From, receipt.To));
            Assert.Equal((1, 1), (buyer.LastPacketPeer, buyer.PacketsReceived));
            Assert.Equal(0, sites[1].Industry.LastPacketPeer);
            Assert.Equal(.0002, buyer.RegionalPort!.SuppliedContacts, 12);
            Assert.Equal(0, buyer.RegionalPort.Contacts);
            Assert.Equal(.0002, seller.RegionalPort!.ContactsExported, 12);
            Assert.Equal(.0026, seller.RegionalPort.Contacts, 12);
            Assert.Equal(.0002, sites[2].Industry.RegionalPort!.Contacts, 12);
            Assert.Equal(.4998, buyer.OreInventory, 12);
            Assert.Equal(.5002, seller.OreInventory, 12);
            Assert.Equal(.25 * .0002 * 11, 1 - sites[5].HouseholdFood, 12);
        }

        [Theory]
        [InlineData("route")]
        [InlineData("fleet")]
        [InlineData("food")]
        public void NoShipmentWithoutRouteRelayAndPaidCrew(string cut)
        {
            var (web, culture) = Convoy();
            var sites = culture.Settlements;
            if (cut == "route") sites[3].Industry.TripStormGrid(9, .01, 101);
            else if (cut == "fleet") culture.AgeSatellites(140);
            else sites[5].HouseholdFood = 0;
            using (new PlanetsIndustry.CivilianPortShift(sites[5]))
                web.SupplyRemoteContacts(culture, culture.WorkshopRoster);
            Assert.Empty(culture.CaptureSatelliteBenefits());
            Assert.Equal(0, sites[0].Industry.PacketsReceived);
            Assert.Equal(0, sites[5].Industry.RegionalPort!.ContactsExported);
        }

        [Fact]
        public void GridDispatchBillsALiveStationWithoutTurningTheRecipientOn()
        {
            var (_, culture) = Convoy();
            var target = culture.Settlements[0].Industry;
            target.TripStormGrid(9, .01, 101);
            var donor = culture.Settlements[5];
            donor.TrainedHelpers = .0106;
            using (new PlanetsIndustry.CivilianPortShift(donor))
            {
                Assert.True(donor.Industry.SendGridCrew(target, 5));
                Assert.False(donor.Industry.SendGridCrew(target, 5));
            }
            // Freight caps the work at .005 / 5. Only the annual check restores power.
            Assert.Equal(.009, target.GridRepairWork, 12);
            Assert.Equal(0, target.PowerConsumed);
            Assert.Equal(.5 - .25 * .001, donor.Industry.OreInventory, 12);
            Assert.Equal(.25 * (.005 + .001), 1 - donor.HouseholdFood, 12);
        }
    }
}
