using System;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsAsteroidTests
    {
        private static PlanetsEcology Earth(int seed) => PlanetsEcology.WithCoastalCommunities(
            PlanetStarters.All.Single(s => s.Id == "solar-earth").Config, seed);

        [Fact]
        public void EmptyPlanetRecordsOneStrikeAndRestoresSunlight()
        {
            var world = Earth(20042);
            Assert.Throws<ArgumentOutOfRangeException>(() => world.TriggerAsteroidImpact(world.FoodWeb!.RegionCount));
            Assert.Equal(0, world.ImpactCount);
            var receipt = world.TriggerAsteroidImpact(0);
            Assert.Equal(0, receipt.Year);
            Assert.Equal(0, receipt.Region);
            Assert.Equal(0, receipt.LivingSpeciesBefore);
            Assert.Equal(0, receipt.BiomassAfter);
            Assert.InRange(receipt.SunlightFraction, 0, 1);
            Assert.Equal(ChicxulubForcing.Transmission(0, receipt.InitialOpticalDepth), receipt.SunlightFraction);
            world.AdvanceTo(2);
            Assert.True(world.ImpactCoolingKelvin > 0);
            Assert.True(world.ImpactSunlightFraction > receipt.SunlightFraction);
            world.AdvanceTo(ChicxulubForcing.ClearingYears);
            Assert.Equal(1, world.ImpactSunlightFraction);
            Assert.Equal(0, world.ImpactCoolingKelvin);
        }

        [Fact]
        public void InhabitedNetworkLosesARealEndpointAndTheRecoveredClockIsDeterministic()
        {
            const long start = 1_741_002_744;
            var first = SolarFixture.Create(20005, PlanetsSession.OriginalModel).World;
            var second = SolarFixture.Create(20005, PlanetsSession.OriginalModel).World;
            first.AdvanceTo(start);
            second.AdvanceTo(start);
            int endpoint = Assert.Single(first.FoodWeb!.WorkingDigitalPairs()).From;
            var receipt = first.TriggerAsteroidImpact(endpoint);
            var replay = second.TriggerAsteroidImpact(endpoint);
            Assert.True(receipt.WorkingLinksBefore > receipt.WorkingLinksAfter);
            Assert.True(receipt.BiomassAfter > 0 && receipt.BiomassAfter < receipt.BiomassBefore);
            Assert.True(receipt.ManagedFoodAfter < receipt.ManagedFoodBefore);
            Assert.Equal(receipt.Groups.Values.Sum(g => g.LivingSpeciesAfter), receipt.LivingSpeciesAfter);
            Assert.Equal(receipt.BiomassAfter, replay.BiomassAfter);
            first.AdvanceTo(start + 1);
            Assert.True(first.ImpactSunlightFraction < .1);
            for (int i = 2; i <= 22; i++) first.AdvanceTo(start + i);
            second.AdvanceTo(start + 22);
            var another = first.TriggerAsteroidImpact();
            var repeated = second.TriggerAsteroidImpact();
            Assert.Equal(another.Region, repeated.Region);
            Assert.Equal(another.BiomassBefore, repeated.BiomassBefore);
            Assert.Equal(another.ManagedFoodAfter, repeated.ManagedFoodAfter);
            Assert.Equal(another.WorkingLinksAfter, repeated.WorkingLinksAfter);
            Assert.Equal(2, first.ImpactHistory.Count);
            Assert.Equal(start, first.ImpactHistory[0].Year);
        }

        [Fact]
        public void ImpactWinterBlocksSettlementGrowthAtTheNextEcologyBoundary()
        {
            // The first network has already failed by the boundary. Check the same inhabited
            // area here separately from the direct loss of a working terminal above.
            const long start = 1_741_999_999;
            var world = SolarFixture.Create(20005, PlanetsSession.OriginalModel).World;
            world.AdvanceTo(start);
            var receipt = world.TriggerAsteroidImpact(769);
            Assert.True(receipt.SettlementsAfter > 0);
            world.AdvanceTo(start + 1);
            Assert.True(world.ImpactSunlightFraction < .1);
            Assert.True(world.FoodWeb!.Societies!.Settlements.Count <= receipt.SettlementsAfter);
        }

        [Fact]
        public void RepeatedImpactsAccumulateOnlyWhileTheirDustIsPresent()
        {
            var world = PlanetsSession.Create("solar-earth", 20002, PlanetsSession.OriginalModel).World;
            world.AdvanceTo(123);
            var a = world.TriggerAsteroidImpact();
            world.AdvanceTo(126);
            var b = world.TriggerAsteroidImpact();
            Assert.Equal(Math.Exp(-ChicxulubForcing.OpticalDepth(3, a.InitialOpticalDepth) - b.InitialOpticalDepth),
                b.SunlightFraction, 13);
            world.AdvanceTo(146);
            Assert.Equal(1, world.ImpactSunlightFraction);
            Assert.Equal(0, world.ImpactCoolingKelvin);
            Assert.True(world.TriggerAsteroidImpact().SunlightFraction > b.SunlightFraction);
        }
    }
}
