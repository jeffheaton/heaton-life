using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsNeighborWaterTests
    {
        [Fact]
        public void SharedNoCanalExperimentsMatchTheDecisionsAndBothCensuses()
        {
            using var file = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(),
                "planets", "neighbor-water", "params.json")));
            var spec = file.RootElement;
            int source = spec.GetProperty("source").GetInt32(), target = spec.GetProperty("target").GetInt32();
            foreach (var arm in spec.GetProperty("cases").EnumerateArray())
            {
                var session = PlanetsSession.Create(spec.GetProperty("starter").GetString()!, spec.GetProperty("seed").GetInt32());
                long opening = session.OpeningYear;
                var deaths = new List<PlanetsDroughtSurvival>();
                var migrations = new List<PlanetsSettlementMigration>();
                var decisions = new List<PlanetsWaterRequestEvent>();
                var culture = session.World.FoodWeb!.Societies!;
                culture.DroughtSurvivalObserved += deaths.Add;
                culture.ResidentsMigrated += migrations.Add;
                session.World.WaterRequestObserved += decisions.Add;
                bool relief = arm.GetProperty("relief").GetBoolean();
                session.SetWaterRelief(source, relief);
                session.SetWaterRelief(target, relief);
                foreach (var r in arm.GetProperty("drought_centers").EnumerateArray()) session.TriggerDisaster("megadrought", r.GetInt32());
                var observedRegions = arm.GetProperty("regions").EnumerateArray().ToArray();
                foreach (var row in observedRegions)
                    Assert.Equal(row.GetProperty("opening").GetInt64(), session.InspectRegion(row.GetProperty("region").GetInt32()).IntelligentPopulation);
                var initialActions = session.Actions.ToArray();
                session.AdvanceTo(opening + spec.GetProperty("duration").GetInt32());
                Assert.Equal(initialActions, session.Actions.ToArray());
                Assert.Empty(session.World.Exchanges);
                Assert.Empty(session.World.WaterDisputeHistory);
                Assert.Equal(decisions.ToArray(), session.World.WaterRequestHistory.ToArray());
                var expected = arm.GetProperty("decisions").EnumerateArray().ToArray();
                var actual = decisions.Where(x => x.RequesterRegion == source).ToArray();
                Assert.Equal(expected.Length, actual.Length);
                for (int i = 0; i < actual.Length; i++)
                {
                    var notice = actual[i]; var row = expected[i];
                    Assert.Equal(row.GetProperty("year").GetInt64(), notice.Year - opening);
                    Assert.Equal(row.GetProperty("phase").GetString(), notice.Phase);
                    Assert.Equal(row.GetProperty("reason").GetString(), notice.Reason);
                    Assert.Equal(row.GetProperty("requester").GetInt32(), notice.RequesterRegion);
                    Assert.Equal(row.GetProperty("neighbor").GetInt32(), notice.NeighborRegion);
                    if (notice.Phase == "local")
                    {
                        Assert.NotEmpty(notice.DomesticDonorRegions);
                        Assert.True(notice.DomesticWater > 0 && notice.RequesterAfter >= PlanetsEcology.BasicFreshwater - 1e-12);
                    }
                    if (notice.Phase != "agreement") continue;
                    Assert.True(notice.Delivered > 0 && notice.Delivered <= notice.Requested + 1e-12);
                    Assert.Equal(notice.Delivered, notice.RequesterAfter - notice.RequesterBefore, 12);
                    Assert.Equal(notice.Delivered, notice.NeighborBefore - notice.NeighborAfter, 12);
                    Assert.True(notice.NeighborAfter >= PlanetsEcology.BasicFreshwater - 1e-12);
                    Assert.NotEqual(notice.NeighborCivilizationId, notice.RequesterCivilizationId);
                }
                foreach (var row in observedRegions)
                {
                    int r = row.GetProperty("region").GetInt32();
                    Assert.Equal(row.GetProperty("closing").GetInt64(), session.InspectRegion(r).IntelligentPopulation);
                    Assert.Equal(row.GetProperty("food_deaths").GetInt64(), deaths.Where(d => d.Region == r).Sum(d => d.FoodDeaths));
                    Assert.Equal(row.GetProperty("water_deaths").GetInt64(), deaths.Where(d => d.Region == r).Sum(d => d.WaterDeaths));
                    Assert.Equal(row.GetProperty("moved_out").GetInt64(), migrations.Where(m => m.FromRegion == r).Sum(m => m.Individuals));
                    Assert.Equal(row.GetProperty("moved_in").GetInt64(), migrations.Where(m => m.ToRegion == r).Sum(m => m.Individuals));
                }
            }
        }

        [Fact]
        public void AForeignNeighborCanDeclineAndKeepItsOwnDrinkingWater()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            foreach (int region in new[] { 5665, 5664, 5793 })
            {
                session.SetWaterRelief(region, false);
                session.TriggerDisaster("megadrought", region);
            }
            session.AdvanceTo(session.OpeningYear + 2);
            var decision = Assert.Single(session.World.WaterRequestHistory, x => x.RequesterRegion == 5665 && x.Phase == "declined");
            Assert.Equal("no_surplus", decision.Reason);
            Assert.True(decision.NeighborBefore < PlanetsEcology.BasicFreshwater);
            Assert.Equal(0, decision.Delivered);
            Assert.Equal(decision.NeighborBefore, decision.NeighborAfter);
            Assert.Empty(session.World.WaterDisputeHistory);
        }

        [Fact]
        public void WhenAPartnerRunsShortAnotherAdjacentSupplierCanTakeOver()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            session.SetWaterRelief(5665, false);
            session.SetWaterRelief(5664, false);
            session.TriggerDisaster("megadrought", 5665);
            session.AdvanceTo(session.OpeningYear + 2);
            Assert.Contains(session.World.WaterRequestHistory, x => x.RequesterRegion == 5665 && x.NeighborRegion == 5664 && x.Phase == "agreement");
            session.TriggerDisaster("megadrought", 5664);
            session.AdvanceTo(session.OpeningYear + 3);
            var events = session.World.WaterRequestHistory.Where(x => x.RequesterRegion == 5665 && x.Year == session.AgeYears).ToArray();
            Assert.Equal(new[] { "closed", "request", "agreement" }, events.Select(x => x.Phase).ToArray());
            Assert.Equal("alternate_supplier", events[0].Reason);
            Assert.Equal(5664, events[0].NeighborRegion);
            Assert.Equal(5793, events[2].NeighborRegion);
            Assert.True(events[2].Delivered > 0 && events[2].NeighborAfter >= PlanetsEcology.BasicFreshwater - 1e-12);
        }

        [Fact]
        public void ReloadDuringAnAgreementAndOlderRecipesMatchOneFortyYearAdvance()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            session.SetWaterRelief(5665, false);
            session.SetWaterRelief(5664, false);
            session.TriggerDisaster("megadrought", 5665);
            long opening = session.OpeningYear;
            session.AdvanceTo(opening + 2);
            Assert.Contains(session.World.WaterRequestHistory, r => r.RequesterRegion == 5665 && r.Phase == "agreement");
            using var save = new MemoryStream();
            session.Save(save);
            var recipe = Encoding.UTF8.GetString(save.ToArray());
            var atFormation = session.ReplayTo(opening);
            atFormation.AdvanceTo(opening + 40);
            foreach (var model in new[] { PlanetsSession.Model, "planets-coastal/10" })
            {
                using var old = new MemoryStream(Encoding.UTF8.GetBytes(recipe.Replace(PlanetsSession.Model, model)));
                var other = PlanetsSession.Load(old);
                for (long y = opening + 3; y <= opening + 40; y++) other.AdvanceTo(y);
                Assert.Equal(JsonSerializer.Serialize(atFormation.World.WaterRequestHistory), JsonSerializer.Serialize(other.World.WaterRequestHistory));
                foreach (int r in new[] { 5665, 5664 })
                    Assert.Equal(atFormation.InspectRegion(r).IntelligentPopulation, other.InspectRegion(r).IntelligentPopulation);
            }
        }
    }
}
