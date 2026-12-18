using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public sealed class PlanetsOrbitalGridTests
    {
        // Each pair really earns its reserve over ten paid exchanges. Only a
        // commissioning survey distinguishes the connected and control runs.
        private static PlanetsSocieties Network(int[] regions, bool relay, bool foreign = false)
        {
            var config = new PlanetConfig { bands = 2, sectors = 48 };
            var map = Enumerable.Range(0, 96).Select(i => Physics.Neighbors(config, i)).ToArray();
            var culture = new PlanetsSocieties(96, map, config.sectors);
            foreach (int region in regions)
            {
                var site = culture.Add(region, region, 1, "Birds", surveyName: foreign && region >= 20 ? "B" : "A");
                site.LocalLevel = 3;
                site.Stock = 1;
                site.TrainedHelpers = .15;
                site.Industry.OpenSurvey(site, 9, 100);
                culture.Report(100, site, 9, "Survey");
            }
            for (int year = 101; year <= 110; year++)
            {
                Shift(culture, year);
                if (relay && year == 101)
                    culture.RefreshSatellites(year, culture.WorkshopRoster, survey: true);
                if (year < 110)
                    Assert.All(culture.Settlements, s => Assert.False(culture.HasCoordination(s)));
            }
            return culture;
        }

        private static void Shift(PlanetsSocieties culture, int year)
        {
            var sites = culture.Settlements;
            foreach (var site in sites)
            {
                site.Industry.Produce(.2, .15, .55, .8, site.Region, 1, year);
                site.Industry.OpenDistrict(1, 1, .2, .1, .79);
            }
            for (int i = 0; i < sites.Count; i += 2)
                PlanetsIndustry.OperateDistrictLink(sites[i].Industry, sites[i + 1].Industry);
            culture.PrepareGridReserves(year, sites);
        }

        [Fact]
        public void PaidPairsCanSharePlansAcrossGapsUntilTheFleetRetires()
        {
            int[] islands = { 0, 1, 10, 11, 20, 21 };
            var local = Network(islands, false);
            var orbital = Network(islands, true);
            Assert.All(local.Settlements, s => Assert.Equal((1, 1), (s.CoordinatedLinks, s.CoordinatedReach)));
            Assert.All(orbital.Settlements, s =>
            {
                Assert.Equal((3, 4), (s.CoordinatedLinks, s.CoordinatedReach));
                Assert.True(orbital.HasCoordination(s));
                Assert.Equal(local.SiteInRegion(s, s.Region)!.Industry.GridParts, s.Industry.GridParts);
            });
            Assert.Empty(local.CaptureSatelliteBenefits());
            var plan = Assert.Single(orbital.CaptureSatelliteBenefits());
            Assert.Equal(("grid", 2L, 110L, 0, 10, 20),
                (plan.Kind, plan.Count, plan.FirstYear, plan.FirstFrom, plan.FirstTo, plan.To));
            orbital.AgeSatellites(140);
            Assert.False(orbital.HasSatelliteService(1));
            Shift(orbital, 140);
            Assert.Equal(2, Assert.Single(orbital.CaptureSatelliteBenefits()).Count);
            Assert.All(orbital.Settlements, s => Assert.Equal((1, 1), (s.CoordinatedLinks, s.CoordinatedReach)));
        }

        [Theory]
        [InlineData(111)] // The first government can still broadcast.
        [InlineData(140)] // Its relay is expired, but its existing agreement stands.
        public void ForeignOutagesCannotReopenADomesticPlan(int year)
        {
            var culture = Network(new[] { 0, 1, 5, 6, 10, 11, 20, 21 }, true, true);
            var sites = culture.Settlements;
            foreach (var site in sites.Take(6)) culture.Report(110, site, 10, "Joint plan");
            var initial = Assert.Single(culture.CaptureSatelliteBenefits());
            Assert.Equal((1, 2L, 110L), (initial.CivilizationId, initial.Count, initial.Year));

            culture.Report(year, sites[6], 8, "Foreign outage");
            culture.ResolveGridLosses(year);
            Assert.Equal(initial, Assert.Single(culture.CaptureSatelliteBenefits()));
            Assert.All(sites.Take(6), site => Assert.Equal((10, 3, 4),
                (site.CurrentLevel, site.CoordinatedLinks, site.CoordinatedReach)));
            Assert.All(sites.Skip(6), site => Assert.Equal(0, site.CoordinatedLinks));
            Assert.Equal(10, culture.CurrentLevel);

            culture.Report(year + 1, sites[0], 8, "Domestic outage");
            culture.ResolveGridLosses(year + 1);
            Assert.Equal(9, culture.CurrentLevel);
            Assert.Equal(year == 111 ? 3L : 2L, Assert.Single(culture.CaptureSatelliteBenefits()).Count);
        }

        [Fact]
        public void ARelayCannotSupplyAThirdPairReachOrForeignCrews()
        {
            var islands = Network(new[] { 0, 1, 10, 11, 20, 21 }, true);
            foreach (var site in islands.Settlements) islands.Report(110, site, 10, "Joint plan");
            islands.Report(111, islands.Settlements[0], 8, "Power loss");
            islands.ResolveGridLosses(111);
            Assert.Equal(new[] { 0, 0, 2, 2, 2, 2 }, islands.Settlements.Select(s => s.CoordinatedLinks));
            Assert.Equal(new[] { 8, 9, 9, 9, 9, 9 }, islands.Settlements.Select(s => s.CurrentLevel));

            var dense = Network(new[] { 47, 95, 0, 48, 1, 49 }, true);
            Assert.All(dense.Settlements, s => Assert.False(dense.HasCoordination(s)));
            var foreign = Network(new[] { 0, 1, 10, 11, 20, 21 }, true, true);
            Assert.Equal(new[] { 2, 2, 2, 2, 1, 1 }, foreign.Settlements.Select(s => s.CoordinatedLinks));
        }
    }
}
