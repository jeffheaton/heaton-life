using System;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsDisasterEffectsTests
    {
        private static PlanetsSession Modern() => PlanetsSession.Create("earth-modern", 20005);

        [Fact]
        public void SolarOutageDropsAndRestoresServicesWithoutKillingPeople()
        {
            var session = Modern();
            var world = session.World;
            var report = world.TriggerDisaster("solar_storm");
            Assert.True(report.WorkingLinksBefore > 0);
            Assert.Equal(0, report.WorkingLinksAfter);
            Assert.True(report.AffectedRegions > 0);
            Assert.Equal(report.IntelligentPopulationBefore, report.IntelligentPopulationAfter);
            Assert.Contains(session.Snapshot().Settlements, s => s.PowerConsumed > 0);
            Assert.False(report.Completed);
            Assert.NotEmpty(world.DisasterBlockReason("solar_storm"));
            world.AdvanceTo(report.EndYear);
            Assert.True(report.Completed);
            Assert.InRange(report.WorkingLinksAtEnd, 1, report.WorkingLinksBefore);
            Assert.Equal(9, session.Snapshot().CurrentLevel);
        }

        [Fact]
        public void CivilianAftermathConsumesStoredFoodAndSmokeClears()
        {
            var session = Modern();
            var report = session.World.TriggerDisaster("nuclear_war");
            Assert.True(report.ManagedFoodBefore > 0);
            Assert.Equal(report.ManagedFoodBefore * .5, report.ManagedFoodAfter, 13);
            Assert.Equal(-1, report.Region);
            Assert.Equal(0, report.WorkingLinksAfter);
            Assert.True(session.World.DisasterSunlightFraction < 1);
            session.World.AdvanceTo(report.Year + 3);
            Assert.True(session.World.BiosphereHistory.Last().Biomass < report.BiomassBefore);
            session.World.AdvanceTo(report.EndYear);
            Assert.True(report.Completed);
            Assert.Equal(1, session.World.DisasterSunlightFraction);
            Assert.True(report.IntelligentPopulationAtEnd <= report.IntelligentPopulationBefore);
        }

        [Fact]
        public void LocalDroughtAndTsunamiRespectTheirFootprints()
        {
            var session = Modern();
            var world = session.World;
            int coast = world.DisasterSite("tsunami");
            Assert.True(coast >= 0);
            // The first liquid coast is barren. Use a populated lowland to measure losses.
            Assert.Equal(0, session.InspectRegion(coast).AnimalPopulation);
            var barren = world.TriggerDisaster("tsunami", coast);
            Assert.Equal(barren.BiomassBefore, barren.BiomassAfter);
            int region = world.DisasterSite("megadrought", 5600);
            var surface = session.ObserveSurface();
            var drought = world.TriggerDisaster("megadrought", region);
            var dry = session.ObserveSurface();
            Assert.True(surface.wet[region] > 0);
            Assert.Equal(.2 * surface.wet[region], dry.wet[region], 12);
            int changed = dry.wet.Where((w, i) => w < surface.wet[i]).Count();
            Assert.InRange(changed, 1, drought.AffectedRegions);
            Assert.True(changed < dry.wet.Length);
            int remote = Enumerable.Range(0, dry.wet.Length).First(i => dry.wet[i] == surface.wet[i] &&
                world.FoodWeb!.DepthAt(i) > 0);
            double[] offshore = session.InspectRegion(remote).Groups.Select(g => g.Biomass).ToArray();
            var wave = world.TriggerDisaster("tsunami", region);
            Assert.Equal(wave.Year, wave.EndYear);
            Assert.True(wave.Completed);
            Assert.True(wave.BiomassAfter < wave.BiomassBefore);
            Assert.Equal(offshore, session.InspectRegion(remote).Groups.Select(g => g.Biomass).ToArray());
            Assert.NotEmpty(world.DisasterBlockReason("tsunami", remote));
            world.AdvanceTo(drought.EndYear);
            Assert.True(drought.Completed);
            Assert.Equal(surface.wet[region], session.ObserveSurface().wet[region]);
            Assert.True(drought.BiomassAtEnd < wave.BiomassAfter);
        }

        [Fact]
        public void AshClearsWhileReleasedCarbonRemainsAndAdvanceSizeIsIrrelevant()
        {
            var a = PlanetsSession.Create("solar-earth", 20005);
            var b = PlanetsSession.Create("solar-earth", 20005);
            const long start = 31_999_998;
            a.World.AdvanceTo(start); b.World.AdvanceTo(start);
            double openingCarbon = a.World.ClimateHistory.Last().CarbonDioxidePpm;
            var eruption = a.World.TriggerDisaster("explosive_eruption");
            b.World.TriggerDisaster("explosive_eruption", eruption.Region);
            Assert.True(eruption.ReleasedCarbonPpm > 0);
            Assert.Equal(openingCarbon + eruption.ReleasedCarbonPpm, a.World.ClimateHistory.Last().CarbonDioxidePpm);
            Assert.True(a.World.DisasterCoolingKelvin > 0);
            a.World.AdvanceTo(start + 30);
            for (int i = 1; i <= 30; i++) b.World.AdvanceTo(start + i);
            Assert.True(eruption.Completed);
            Assert.Equal(a.World.ClimateHistory.ToArray(), b.World.ClimateHistory.ToArray());
            Assert.Equal(a.World.BiosphereHistory.ToArray(), b.World.BiosphereHistory.ToArray());
            Assert.Equal(0, a.World.DisasterCoolingKelvin);
            Assert.Equal(a.World.ClimateHistory.Count, a.World.ClimateHistory.Select(s => s.Year).Distinct().Count());
        }

        [Fact]
        public void IneligibleInputsLeaveNoEvent()
        {
            var world = PlanetsSession.Create("solar-earth", 20005).World;
            Assert.Throws<InvalidOperationException>(() => world.TriggerDisaster("nuclear_war"));
            Assert.Throws<InvalidOperationException>(() => world.TriggerDisaster("solar_storm", 0));
            Assert.Throws<InvalidOperationException>(() => world.TriggerDisaster("tsunami"));
            Assert.Throws<InvalidOperationException>(() => world.TriggerDisaster("unknown"));
            Assert.Empty(world.DisasterHistory);
        }
    }
}

