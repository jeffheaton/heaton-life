using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsShoreReachTests
    {
        [Fact]
        public void ForagersReachOnlyPartOfTheMobileStockAcrossTheBank()
        {
            const double mobile = .2;
            double lowBank = PlanetsFoodWeb.ReachableShorePrey(.01, .02, mobile);
            Assert.InRange(lowBank, 0.000001, mobile);
            Assert.True(PlanetsFoodWeb.ReachableShorePrey(.6, .02, mobile) < lowBank);
            Assert.True(PlanetsFoodWeb.ReachableShorePrey(.01, 1, mobile) < lowBank);
            Assert.Equal(0, PlanetsFoodWeb.ReachableShorePrey(.01, 0, mobile));
            Assert.Equal(0, PlanetsFoodWeb.ReachableShorePrey(-.01, .02, mobile));
            Assert.Equal(0, PlanetsFoodWeb.ReachableShorePrey(.01, .02, 0));
        }
    }
}
