using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsFinishingTests
    {
        [Fact]
        public void AMeasuredNearMissCanBeShimmedWithAdditionalShopInputs()
        {
            var shim = PlanetsPrecisionChallenge.Run(.85, .5, .60, 3, .51352, .71829, .98370);
            var accurate = PlanetsPrecisionChallenge.Run(.85, .5, .60, 4, .51352, .71829, .98370);
            var largeError = PlanetsPrecisionChallenge.Run(.85, .5, .60, 2, .51352, .71829, .98370);
            Assert.True(shim.HandFinished);
            Assert.False(accurate.HandFinished);
            Assert.True(shim.AssembledWidth > shim.RoughWidth);
            Assert.True(shim.PartsAccepted >= shim.PartsRequired);
            Assert.True(shim.FitError <= shim.FittingTolerance);
            Assert.True(shim.TrialLabor > accurate.TrialLabor);
            Assert.True(shim.TrialPower > accurate.TrialPower);
            Assert.True(shim.TrialMaterial > accurate.TrialMaterial);
            Assert.False(largeError.HandFinished);
            Assert.Equal(0, largeError.PartsAccepted);
        }
    }
}
