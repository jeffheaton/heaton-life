using System.Collections.Generic;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Service order and farm crew expiration between workshop dates, spec/planets.md.</summary>
    public class PlanetsServiceIndexTests
    {
        [Fact]
        public void ServiceFollowsTheMovedSiteWhenAnotherSettlementIsRemoved()
        {
            var web = PlanetsSession.Create("solar-earth", 30048).World.FoodWeb!;
            var towns = web.Societies!;
            for (int region = 0; region < 67; region++)
                towns.Add(region, region, 1, "Birds");

            var home = towns.SiteByIndex(31);
            var peer = towns.SiteByIndex(66);
            foreach (var town in new[] { home, peer })
            {
                town.Stock = 1;
                town.TrainedHelpers = town.ManagedHarvest = .1;
                town.LocalLevel = 3;
                town.Industry.OpenSurvey(town, 9, 100);
                towns.Report(100, town, 9, "Open terminal");
            }
            PlanetsIndustry.OperateDistrictLink(home.Industry, peer.Industry);
            PlanetsIndustry.MaintainNetworks(web, 101);
            Assert.Equal(101, peer.Industry.LastMessageYear);

            // Swap the higher region's terminal into the first block. The lower
            // region still owns the exchange and is visited second this time.
            var removed = towns.SiteByIndex(0);
            towns.Remove(0);
            removed.CurrentLevel = 10;
            Assert.Same(peer, towns.SiteByIndex(0));
            Assert.Equal(9, towns.Service.HighestLevel());
            PlanetsIndustry.MaintainNetworks(web, 102);
            Assert.Equal(102, home.Industry.LastMessageYear);
            Assert.Equal(102, peer.Industry.LastMessageYear);

            // The crew changes its retirement date after the block's review.
            peer.RenewFarming(102);
            Assert.Equal(103, peer.FarmLapse);
            peer.RenewalSurplus = .02;
            var order = new List<int>();
            towns.Changed += e => order.Add(e.Region);
            PlanetsIndustry.MaintainNetworks(web, 103);
            Assert.Equal(new[] { home.Region, peer.Region, peer.Region }, order);
            Assert.Equal(102, peer.Industry.LastMessageYear);
            Assert.True(peer.CurrentLevel < 3);
            Assert.Equal(home.CurrentLevel, towns.CurrentLevel);
            towns.Remove(31);
            Assert.Equal(peer.CurrentLevel, towns.Service.HighestLevel());
        }
    }
}
