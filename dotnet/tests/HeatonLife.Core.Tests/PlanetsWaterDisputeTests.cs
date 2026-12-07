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
    public class PlanetsWaterDisputeTests
    {
        [Fact]
        public void SharedDroughtExperimentsMatchObservedDecisionsAndResidentAccounts()
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(
                TestPaths.VectorRoot(), "planets", "freshwater-disputes", "params.json")));
            var spec = doc.RootElement;
            int source = spec.GetProperty("source").GetInt32(), target = spec.GetProperty("target").GetInt32();
            foreach (var example in spec.GetProperty("cases").EnumerateArray())
            {
                var config = Physics.Copy(PlanetStarters.All.Single(s => s.Id == spec.GetProperty("starter").GetString()).Config);
                config.water_reserve_years = spec.GetProperty("water_reserve_years").GetDouble();
                var session = PlanetsSession.Create(config, spec.GetProperty("seed").GetInt32());
                var deaths = new List<PlanetsDroughtSurvival>();
                var moves = new List<PlanetsSettlementMigration>();
                var notices = new List<PlanetsWaterDisputeEvent>();
                var culture = session.World.FoodWeb!.Societies!;
                culture.DroughtSurvivalObserved += deaths.Add;
                culture.ResidentsMigrated += moves.Add;
                session.World.WaterDisputeObserved += notices.Add;
                session.ApplyExchange("divert_freshwater", source, target, percent: spec.GetProperty("diversion_percent").GetInt32());
                bool relief = example.GetProperty("relief").GetBoolean();
                session.SetWaterRelief(source, relief);
                session.SetWaterRelief(target, relief);
                foreach (var region in example.GetProperty("drought_centers").EnumerateArray())
                    session.TriggerDisaster("megadrought", region.GetInt32());
                var regionRows = example.GetProperty("regions").EnumerateArray().ToArray();
                foreach (var row in regionRows)
                    Assert.Equal(row.GetProperty("opening").GetInt64(), session.InspectRegion(row.GetProperty("region").GetInt32()).IntelligentPopulation);
                session.AdvanceTo(session.OpeningYear + spec.GetProperty("duration").GetInt32());
                foreach (var row in regionRows)
                {
                    int r = row.GetProperty("region").GetInt32();
                    Assert.Equal(row.GetProperty("closing").GetInt64(), session.InspectRegion(r).IntelligentPopulation);
                    Assert.Equal(row.GetProperty("food_deaths").GetInt64(), deaths.Where(d => d.Region == r).Sum(d => d.FoodDeaths));
                    Assert.Equal(row.GetProperty("water_deaths").GetInt64(), deaths.Where(d => d.Region == r).Sum(d => d.WaterDeaths));
                    Assert.Equal(row.GetProperty("moved_out").GetInt64(), moves.Where(m => m.FromRegion == r).Sum(m => m.Individuals));
                    Assert.Equal(row.GetProperty("moved_in").GetInt64(), moves.Where(m => m.ToRegion == r).Sum(m => m.Individuals));
                }
                var expected = example.GetProperty("decisions").EnumerateArray().ToArray();
                Assert.Equal(expected.Length, notices.Count);
                Assert.Equal(notices.ToArray(), session.World.WaterDisputeHistory.ToArray());
                for (int i = 0; i < expected.Length; i++)
                {
                    var reading = notices[i]; var row = expected[i];
                    Assert.Equal(row.GetProperty("year").GetInt64(), reading.Year - session.OpeningYear);
                    Assert.Equal(row.GetProperty("phase").GetString(), reading.Phase);
                    Assert.Equal(row.GetProperty("reason").GetString(), reading.Reason);
                    Assert.Equal(row.GetProperty("control").GetString(), reading.Control);
                    if (row.TryGetProperty("source_outside_region", out var outsideRegion))
                    {
                        Assert.Equal(outsideRegion.GetInt32(), reading.SourceOutsideRegion);
                        Assert.Equal(row.GetProperty("source_outside_water").GetDouble(), reading.SourceOutsideWater, 12);
                    }
                    Assert.Equal(source, reading.SourceRegion);
                    Assert.Equal(target, reading.TargetRegion);
                    bool InEpisode(long year) => year >= reading.StartedYear && year <= reading.Year;
                    Assert.Equal(deaths.Where(d => (d.Region == source || d.Region == target) && InEpisode(d.Year))
                        .Sum(d => d.FoodDeaths + d.WaterDeaths), reading.Deaths);
                    Assert.Equal(moves.Where(m => (m.FromRegion == source || m.FromRegion == target) && InEpisode(m.Year))
                        .Sum(m => m.Individuals), reading.MovedOut);
                    Assert.Equal(moves.Where(m => (m.ToRegion == source || m.ToRegion == target) && InEpisode(m.Year))
                        .Sum(m => m.Individuals), reading.MovedIn);
                }
                if (example.TryGetProperty("outside_requests", out var requestRows))
                {
                    var receipts = session.World.WaterRequestHistory.Where(e => e.RequesterRegion == source || e.RequesterRegion == target).ToArray();
                    Assert.Equal(requestRows.GetArrayLength(), receipts.Length);
                    int i = 0;
                    foreach (var row in requestRows.EnumerateArray())
                    {
                        var request = receipts[i++];
                        Assert.Equal(session.OpeningYear + row.GetProperty("year").GetInt64(), request.Year);
                        Assert.Equal(row.GetProperty("requester").GetInt32(), request.RequesterRegion);
                        Assert.Equal(row.GetProperty("neighbor").GetInt32(), request.NeighborRegion);
                        Assert.Equal(row.GetProperty("phase").GetString(), request.Phase);
                        Assert.Equal(row.GetProperty("reason").GetString(), request.Reason);
                        Assert.Equal(row.GetProperty("delivered").GetDouble(), request.Delivered, 12);
                    }
                }
            }
        }

        [Theory]
        [InlineData(false)]
        [InlineData(true)]
        public void CanalReviewUsesActualThirdPartyWaterAndCanRejectAnInadequateOffer(bool donorDry)
        {
            const int source = 5665, target = 5664, donor = 5793;
            var session = PlanetsSession.Create("earth-modern", 58104);
            session.ApplyExchange("divert_freshwater", source, target, percent: 50);
            foreach (int region in new[] { source, target })
            {
                session.SetWaterRelief(region, false);
                session.TriggerDisaster("megadrought", region);
            }
            if (donorDry) session.TriggerDisaster("megadrought", donor);
            session.AdvanceTo(session.OpeningYear + 2);
            var world = session.World;
            var political = world.WaterDisputeHistory.Last();
            var aid = world.WaterRequestHistory.Single(e => e.RequesterRegion == source && e.Phase == (donorDry ? "declined" : "agreement"));
            Assert.Equal(political.Year, aid.Year);
            Assert.Equal(donor, aid.NeighborRegion);
            Assert.Equal(donor, political.SourceOutsideRegion);
            Assert.Equal(aid.NeighborCivilizationId, political.SourceOutsideCivilizationId);
            Assert.Equal(aid.Delivered, political.SourceOutsideWater, 12);
            Assert.Equal(aid.RequesterBefore + aid.Delivered, political.SourceBeforeDecision, 12);
            Assert.Equal(0, political.SourceDomesticWater);
            Assert.Equal(0, political.TargetDomesticWater);
            Assert.Equal("conflict", political.Phase);
            Assert.True(political.SharedSourceAccess.HasValue);
            Assert.True(political.SharedTargetAccess < PlanetsEcology.BasicFreshwater);
            Assert.DoesNotContain(world.WaterRequestHistory, e =>
                (e.RequesterRegion == source && e.NeighborRegion == target) || (e.RequesterRegion == target && e.NeighborRegion == source));
            Assert.Equal(!donorDry, aid.Delivered > 0);
            if (!donorDry)
            {
                Assert.True(aid.NeighborAfter >= PlanetsEcology.BasicFreshwater);
                Assert.Equal(aid.Delivered, world.FoodWeb!.CivilDrinkingWaterAt(source), 12);
                Assert.Equal(-aid.Delivered, world.FoodWeb.CivilDrinkingWaterAt(donor), 12);
            }
        }

        [Fact]
        public void MidConflictSaveAndAnnualStepsReproduceOneCenturyAdvance()
        {
            const int source = 5665, target = 5664;
            var session = PlanetsSession.Create("earth-modern", 58104);
            session.ApplyExchange("divert_freshwater", source, target, percent: 50);
            session.SetWaterRelief(source, false);
            session.SetWaterRelief(target, false);
            session.TriggerDisaster("megadrought", source);
            session.TriggerDisaster("megadrought", target);
            session.AdvanceTo(session.OpeningYear + 2);
            Assert.Equal("conflict", session.World.WaterDisputeHistory.Last().Phase);
            using var stream = new MemoryStream();
            session.Save(stream);
            stream.Position = 0;
            var resumed = PlanetsSession.Load(stream);
            var previousRecipe = Encoding.UTF8.GetString(stream.ToArray()).Replace(PlanetsSession.Model, "planets-coastal/11");
            var previous = PlanetsSession.Load(new MemoryStream(Encoding.UTF8.GetBytes(previousRecipe)));
            Assert.Equal("planets-coastal/11", previous.UpgradedFromModel);
            var jumped = session.ReplayTo(session.OpeningYear);
            long until = session.OpeningYear + 100;
            jumped.AdvanceTo(until);
            for (long year = resumed.AgeYears + 1; year <= until; year++) resumed.AdvanceTo(year);
            previous.AdvanceTo(until);
            Assert.Equal(JsonSerializer.Serialize(jumped.World.WaterRequestHistory), JsonSerializer.Serialize(previous.World.WaterRequestHistory));
            Assert.Equal(JsonSerializer.Serialize(jumped.World.WaterRequestHistory), JsonSerializer.Serialize(resumed.World.WaterRequestHistory));
            Assert.Equal(JsonSerializer.Serialize(jumped.World.WaterDisputeHistory), JsonSerializer.Serialize(resumed.World.WaterDisputeHistory));
            foreach (int region in new[] { source, target })
                Assert.Equal(jumped.InspectRegion(region).IntelligentPopulation, resumed.InspectRegion(region).IntelligentPopulation);
            Assert.Equal(jumped.World.Exchanges.Single().Amount, resumed.World.Exchanges.Single().Amount);
        }

        [Fact]
        public void DomesticDiversionsDoNotOpenForeignClaimsAndVersionNineRecipesUpgrade()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            session.ApplyExchange("divert_freshwater", 5665, 5537, percent: 50);
            session.TriggerDisaster("megadrought", 5665);
            session.AdvanceTo(session.OpeningYear + 3);
            using var stream = new MemoryStream();
            session.Save(stream);
            var old = Encoding.UTF8.GetString(stream.ToArray()).Replace(PlanetsSession.Model, "planets-coastal/9");
            var restored = PlanetsSession.Load(new MemoryStream(Encoding.UTF8.GetBytes(old)));
            Assert.Equal("planets-coastal/9", restored.UpgradedFromModel);
            Assert.Empty(restored.World.WaterDisputeHistory);
            Assert.Equal(session.InspectRegion(5665).IntelligentPopulation, restored.InspectRegion(5665).IntelligentPopulation);
        }
    }
}
