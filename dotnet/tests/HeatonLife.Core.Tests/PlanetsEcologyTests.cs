using System.IO;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsEcologyTests
    {
        private static bool[] Outcomes(PlanetsEcology world) => new[] {
            world.Habitable, world.Microbial, world.Sustained, world.ComplexCells, world.ComplexMulticellularity
        };

        [Fact]
        public void DryRockCannotFoundABiosphere()
        {
            var config = new PlanetConfig { water_inventory = 0, formation_heat_k = 500 };
            var world = new PlanetsEcology(config, 15);
            world.AdvanceTo(6_000_000_000L);
            Assert.All(Outcomes(world), reached => Assert.False(reached));
        }

        [Theory]
        [InlineData("solar-earth", 17)]
        [InlineData("solar-mars", 91)]
        [InlineData("solar-ceres", 13)]
        public void RequestSizeDoesNotGrantExtraOpportunities(string id, int seed)
        {
            var config = PlanetStarters.All.Single(s => s.Id == id).Config;
            var direct = new PlanetsEcology(config, seed);
            var clicked = new PlanetsEcology(config, seed);
            Assert.All(Outcomes(direct), reached => Assert.False(reached));
            foreach (long year in new[] { 35_200_405L, 190_009_000L, 752_313_444L, 2_678_513_421L, 6_000_000_000L })
            {
                direct.AdvanceTo(year);
                clicked.AdvanceTo(year - 727_404);
                clicked.AdvanceTo(year);
                clicked.AdvanceTo(year);
                Assert.Equal(Outcomes(direct), Outcomes(clicked));
                Assert.Equal(direct.HabitableYear, clicked.HabitableYear);
                Assert.Equal(direct.MicrobialYear, clicked.MicrobialYear);
                Assert.Equal(direct.SustainedYear, clicked.SustainedYear);
                Assert.Equal(direct.ComplexCellsYear, clicked.ComplexCellsYear);
                Assert.Equal(direct.ComplexMulticellularityYear, clicked.ComplexMulticellularityYear);
                Assert.Equal(direct.FirstOriginBand, clicked.FirstOriginBand);
                Assert.Equal(direct.Origins, clicked.Origins);
                Assert.Equal(direct.CompartmentBuds, clicked.CompartmentBuds);
                Assert.Equal(direct.TissueBuds, clicked.TissueBuds);
                Assert.Equal(Outcomes(direct).OrderByDescending(flag => flag).ToArray(), Outcomes(direct));
            }
        }

        [Fact]
        public void ClimateSamplesDoNotDependOnPreviouslyInspectedAges()
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-mars").Config;
            var sampled = new PlanetsHabitat(config, 37, config.mass_earth);
            sampled.Update(75);
            var original = sampled.BandProductivity.ToArray();
            sampled.Update(6000);
            sampled.Update(75);
            Assert.Equal(original, sampled.BandProductivity.ToArray());
        }

        [Fact]
        public void DirectClimateInspectionIntegratesTheSameCarbonHistoryAsTheClock()
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            var clock = new PlanetsHabitat(config, 20007, config.mass_earth);
            var inspected = new PlanetsHabitat(config, 20007, config.mass_earth);
            for (int age = 0; age <= 4540; age++) clock.Update(age);
            inspected.Update(6000);
            inspected.Update(200);
            inspected.Update(4540);
            inspected.Update(4540);
            Assert.True(clock.HabitableArea > 0);
            Assert.Equal(clock.SampledTick, inspected.SampledTick);
            Assert.Equal(clock.CarbonStartTick, inspected.CarbonStartTick);
            Assert.Equal(clock.BandHabitat.ToArray(), inspected.BandHabitat.ToArray());
            Assert.Equal(clock.BandProductivity.ToArray(), inspected.BandProductivity.ToArray());
            Assert.Equal(clock.SurfaceWaterInventory, inspected.SurfaceWaterInventory);
        }

        [Fact]
        public void BrineRequiresWaterRemainingBeneathTheIce()
        {
            var dry = PlanetStarters.All.Single(s => s.Id == "solar-venus").Config;
            var hot = new PlanetsHabitat(dry, 2, dry.mass_earth);
            hot.Update(1400);
            Assert.Equal(0, hot.HabitableArea);

            var icy = PlanetStarters.All.Single(s => s.Id == "solar-ceres").Config;
            var cold = new PlanetsHabitat(icy, 1, icy.mass_earth);
            cold.Update(50);
            Assert.Equal(0, cold.SurfaceShare);
            Assert.True(cold.HabitableArea > 0);
            Assert.True(cold.Productivity > 0);
        }

        [Theory]
        [InlineData("solar-ceres", .0001571)]
        [InlineData("solar-earth", 1)]
        public void PhysicalMassRoundTripsInFormationConfigs(string id, double mass)
        {
            var reference = PlanetStarters.OpenResearch(id, atFormation: true);
            Assert.Equal(mass, reference.Config.mass_earth);
            using var bytes = new MemoryStream();
            PlanetPersistence.Save(reference, bytes);
            bytes.Position = 0;
            Assert.Equal(mass, PlanetPersistence.Load(bytes).Config.mass_earth);
        }
    }
}
