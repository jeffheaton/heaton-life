using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsPlanetaryTests
    {
        [Fact]
        public void RecoveredContactsRequireAWorkingGridAndAreSpentOnlyOnce()
        {
            var culture = new PlanetsSocieties(6);
            for (int i = 0; i < 6; i++)
            {
                var site = culture.Add(i, i, 1, "Mammals", surveyName: i < 4 ? "A" : "B");
                site.LocalLevel = 3;
                site.Stock = 1;
                site.Industry.OpenSurvey(site, 9, 100);
                culture.Report(100, site, 9, "Commissioned terminal");
                Assert.Equal(0, site.PlanetaryReadiness);
            }

            var sites = culture.Settlements;
            var first = sites[0].Industry;
            for (int year = 101; year <= 111; year++)
            {
                foreach (var site in sites)
                {
                    var shop = site.Industry;
                    shop.Produce(.2, .15, .55, .8, site.Region, 1, year);
                    shop.OpenDistrict(1, 1, .2, .1, .79);
                }
                for (int i = 0; i < sites.Count; i += 2)
                    PlanetsIndustry.OperateDistrictLink(sites[i].Industry, sites[i + 1].Industry);
                // Enough energy for today's message, but insufficient spare generation.
                if (year == 111) first.RegionalPort!.Generation = .0005;
                double food = first.FoodInventory;
                double power = first.PowerConsumed;
                var ready = culture.PrepareGridReserves(year, sites);
                if (year < 110) Assert.Null(ready);
                else
                {
                    Assert.NotNull(ready);
                    Assert.Equal(2, ready.Count);
                    Assert.Equal(year == 110 ? 2 : 1, ready[1]);
                    Assert.Equal(1, ready[2]);
                }
                if (year == 111)
                {
                    Assert.False(sites[1].PlanetaryLinkReady);
                    Assert.Equal(0, sites[0].PlanetaryReadiness);
                    Assert.Equal(1, sites[1].PlanetaryReadiness);
                    Assert.Equal(food, first.FoodInventory);
                    Assert.Equal(power, first.PowerConsumed);
                }
                else
                {
                    Assert.Equal((year - 100) / 10.0, sites[0].PlanetaryReadiness, 13);
                    Assert.Equal(.00005, food - first.FoodInventory, 13);
                    Assert.Equal(.00005, first.PowerConsumed - power, 13);
                }
            }

            Assert.Equal(.003, sites[1].Industry.SpendGridParts(.007), 13);
            Assert.Equal(.007, sites[1].Industry.SpendGridParts(.007));
        }

        private static PlanetsSocieties Network(int[] regions, bool foreignPair = false)
        {
            var config = new PlanetConfig { bands = 2, sectors = 48 };
            var map = Enumerable.Range(0, 96).Select(i => Physics.Neighbors(config, i)).ToArray();
            var culture = new PlanetsSocieties(96, map, config.sectors);
            for (int i = 0; i < regions.Length; i++)
            {
                string name = foreignPair && i >= 4 ? "B" : "A";
                var site = culture.Add(regions[i], regions[i], 1, "Mammals", surveyName: name);
                site.LocalLevel = 3;
                site.Stock = 1;
                site.Industry.OpenSurvey(site, 9, 100);
                culture.Report(100, site, 9, "Commissioned terminal");
            }
            var sites = culture.Settlements;
            for (int year = 101; year <= 110; year++)
            {
                foreach (var site in sites)
                {
                    var shop = site.Industry;
                    shop.Produce(.2, .15, .55, .8, site.Region, 1, year);
                    shop.OpenDistrict(1, 1, .2, .1, .79);
                }
                for (int i = 0; i < sites.Count; i += 2)
                    PlanetsIndustry.OperateDistrictLink(sites[i].Industry, sites[i + 1].Industry);
                culture.PrepareGridReserves(year, sites);
            }
            Assert.All(sites, site => Assert.True(site.PlanetaryLinkReady));
            return culture;
        }

        [Fact]
        public void ReachWrapsLongitudeAndIsLostWhenTheMiddleLinkFails()
        {
            // Six sites around the seam in a 2 by 3 block span only three steps.
            var dense = Network(new[] { 47, 95, 0, 48, 1, 49 });
            Assert.All(dense.Settlements, site =>
            {
                Assert.Equal((3, 3), (site.CoordinatedLinks, site.CoordinatedReach));
                Assert.False(dense.HasCoordination(site));
            });
            var foreign = Network(new[] { 46, 47, 0, 1, 2, 3 }, foreignPair: true);
            Assert.Equal(new[] { 2, 2, 2, 2, 1, 1 }, foreign.Settlements.Select(s => s.CoordinatedLinks));
            var culture = Network(new[] { 46, 47, 0, 1, 2, 3 });
            foreach (var site in culture.Settlements)
            {
                Assert.True(culture.HasCoordination(site));
                Assert.Equal((3, 4), (site.CoordinatedLinks, site.CoordinatedReach));
                culture.Report(110, site, 10, "Coordinated");
            }
            culture.Report(111, culture.Settlements[2], 8, "Power lost");
            culture.ResolveGridLosses(111);
            Assert.Equal(new[] { 1, 1, 0, 0, 1, 1 }, culture.Settlements.Select(s => s.CoordinatedLinks));
            Assert.Equal(new[] { 9, 9, 8, 9, 9, 9 }, culture.Settlements.Select(s => s.CurrentLevel));
            Assert.Equal(10, culture.PeakLevel);
            Assert.Equal(9, culture.CurrentLevel);
            Assert.Equal(11, PlanetsSocieties.RequiredReach(128));
            Assert.Equal(3, PlanetsSocieties.RequiredReach(8));
        }
    }
}
