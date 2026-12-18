using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsConflictTests
    {
        [Fact]
        public void ReceiptsKeepOriginalEpisodeValuesAfterThePartiesChange()
        {
            var a = new PlanetsSettlement(0, 0, 1, "Birds");
            var b = new PlanetsSettlement(1, 1, 1, "Birds");
            a.Civilization = new PlanetsCivilization(1, "A", a, 0);
            b.Civilization = new PlanetsCivilization(2, "B", b, 0);
            var episode = new PlanetsConflict(10, a, b, null);
            var peaceful = new PlanetsConflictEvent(10, episode, "agreement", "test");
            episode.First.Food = -0.0;
            var signed = new PlanetsConflictEvent(10, episode, "agreement", "test");
            episode.First.Food = 5;
            episode.Second.Deaths = 8;
            episode.PressureYears = 3;
            episode.WaterTerm = "shared";
            var later = new PlanetsConflictEvent(12, episode, "ceasefire", "test");
            episode.First.Food = 0;
            episode.Second.Deaths = 9;
            episode.WaterTerm = "";

            Assert.Equal(10, peaceful.StartedYear);
            Assert.Equal(1, peaceful.PressureYears);
            Assert.Equal(0, peaceful.SecondDeaths);
            Assert.Equal("", peaceful.WaterTerm);
            Assert.Equal(0, BitConverter.DoubleToInt64Bits(peaceful.FirstFoodLost));
            Assert.Equal(long.MinValue, BitConverter.DoubleToInt64Bits(signed.FirstFoodLost));
            Assert.Equal(10, later.StartedYear);
            Assert.Equal(3, later.PressureYears);
            Assert.Equal(5, later.FirstFoodLost);
            Assert.Equal(8, later.SecondDeaths);
            Assert.Equal("shared", later.WaterTerm);
        }

        [Fact]
        public void SharedWarVectorsMatchJournalPopulationsAndExactPlayerClockStops()
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(),
                "planets", "civilization-conflict", "params.json")));
            var spec = doc.RootElement;
            int source = spec.GetProperty("source").GetInt32(), target = spec.GetProperty("target").GetInt32();
            int[] regions = { source, target, spec.GetProperty("outside").GetInt32() };
            foreach (var row in spec.GetProperty("cases").EnumerateArray())
            {
                var world = PlanetsSession.Create(spec.GetProperty("starter").GetString()!, row.GetProperty("seed").GetInt32());
                if (row.GetProperty("canal").GetBoolean()) world.ApplyExchange("divert_freshwater", source, target, percent: 50);
                foreach (int region in new[] { source, target }) world.SetWaterRelief(region, row.GetProperty("domestic_relief").GetBoolean());
                foreach (var region in row.GetProperty("drought_centers").EnumerateArray()) world.TriggerDisaster("megadrought", region.GetInt32());
                long end = world.OpeningYear + spec.GetProperty("end_year").GetInt64();
                var large = world.ReplayTo(world.OpeningYear);
                large.AdvanceTo(end);
                var stops = new List<long>();
                while (world.AgeYears < end)
                {
                    var political = world.AdvanceToNextWar(end);
                    if (political == null) { Assert.Equal(end, world.AgeYears); break; }
                    Assert.True(political.Phase == "war" || political.Phase == "nuclear");
                    Assert.Equal(political.Year, world.AgeYears);
                    stops.Add(political.Year - world.OpeningYear);
                    // A saved game replays the same outbreak once and continues from that exact year.
                    using var save = new MemoryStream();
                    world.Save(save);
                    save.Position = 0;
                    world = PlanetsSession.Load(save);
                    Assert.Null(world.AdvanceToNextWar(world.AgeYears));
                }

                var history = world.World.ConflictHistory;
                Assert.Equal(JsonSerializer.Serialize(large.World.ConflictHistory), JsonSerializer.Serialize(history));
                Assert.Equal(row.GetProperty("clock_stops").EnumerateArray().Select(t => t.GetInt64()), stops);
                Assert.Equal(row.GetProperty("events").GetArrayLength(), history.Count);
                int i = 0;
                foreach (var expected in row.GetProperty("events").EnumerateArray())
                {
                    var receipt = history[i++];
                    Assert.Equal(expected.GetProperty("year").GetInt64() + world.OpeningYear, receipt.Year);
                    Assert.Equal(expected.GetProperty("phase").GetString(), receipt.Phase);
                    Assert.Equal(expected.GetProperty("reason").GetString(), receipt.Reason);
                    Assert.Equal(expected.GetProperty("first_deaths").GetInt64(), receipt.FirstDeaths);
                    Assert.Equal(expected.GetProperty("second_deaths").GetInt64(), receipt.SecondDeaths);
                    Assert.True(receipt.FirstCivilizationId < receipt.SecondCivilizationId);
                    Assert.InRange(receipt.FirstSupportFood, 0, receipt.FirstFoodLost);
                    Assert.InRange(receipt.SecondSupportFood, 0, receipt.SecondFoodLost);
                    if (receipt.Reason == "provisions_exhausted")
                    {
                        Assert.Contains(receipt.WithdrawingCivilizationId, new[] { receipt.FirstCivilizationId, receipt.SecondCivilizationId });
                        if (receipt.Cause == "canal")
                        {
                            var armistice = Assert.Single(world.World.WaterDisputeHistory, e => e.Year == receipt.Year && e.Phase == "armistice");
                            bool upstream = receipt.WithdrawingCivilizationId == armistice.SourceCivilizationId;
                            Assert.Equal(upstream ? "original_diversion" : "upstream_drinking_first", receipt.WaterTerm);
                            Assert.Equal(upstream ? "existing_diversion" : "shared", armistice.Control);
                        }
                    }
                }
                Assert.Equal(row.GetProperty("populations").EnumerateArray().Select(p => p.GetInt64()),
                    regions.Select(region => world.InspectRegion(region).IntelligentPopulation));
                var withdrawals = history.Where(e => e.Phase == "ceasefire" && e.WithdrawingCivilizationId != 0)
                    .Select(e => (e.Year - world.OpeningYear, e.WithdrawingCivilizationId, e.WaterTerm)).ToList();
                Assert.Equal(row.GetProperty("withdrawals").EnumerateArray().Select(e =>
                    (e.GetProperty("year").GetInt64(), e.GetProperty("civ").GetInt32(), e.GetProperty("water_term").GetString()!)), withdrawals);
                if (withdrawals.Count > 0)
                {
                    var claim = world.World.WaterDisputeHistory.Last(e => e.Phase == "armistice");
                    var ended = world.World.WaterDisputeHistory.Last(e => e.Phase == "closed");
                    Assert.Equal("existing_diversion", ended.Control);
                    // An upstream drinking reserve can leave nothing to divert during the dry year.
                    if (claim.Control == "shared") Assert.True(claim.SourceAccess >= PlanetsEcology.BasicFreshwater || claim.Flow == 0);
                }
                var nuclear = world.World.DisasterHistory.Where(e => e.Kind == "nuclear_war").ToArray();
                Assert.Equal(row.GetProperty("nuclear_disasters").GetInt32(), nuclear.Length);
                Assert.All(nuclear, d => { Assert.True(d.Automatic); Assert.True(d.Completed); });
                Assert.DoesNotContain(world.Actions, a => a.Kind == "nuclear_war");
            }
        }

        [Fact]
        public void IndependentlyEvolvedSettlementsCanFightOverAccessToTheSameHarvest()
        {
            const int seed = 29924;
            var config = PlanetsSession.Create("solar-earth", seed).InitialConditions;
            config.bands = 8;
            config.sectors = 16;
            var session = PlanetsSession.Create(config, seed);
            var outbreak = session.AdvanceToNextWar(4_540_000_000L);
            Assert.NotNull(outbreak);
            Assert.Equal("territory", outbreak.Cause);
            Assert.Equal("unequal_access", outbreak.PublicSignal);
            Assert.Equal("war", outbreak.Phase);
            Assert.Equal(2_692_000_005L, session.AgeYears);
            Assert.Equal(24, outbreak.FirstRegion);
            Assert.Equal(outbreak.FirstRegion, outbreak.SecondRegion);
            var sites = session.World.FoodWeb!.Societies!.Settlements.Where(s => s.Region == outbreak.FirstRegion).ToArray();
            var first = sites.Single(s => s.CivilizationId == outbreak.FirstCivilizationId);
            var second = sites.Single(s => s.CivilizationId == outbreak.SecondCivilizationId);
            Assert.Equal((3, 3), (first.CurrentLevel, second.CurrentLevel));
            Assert.Equal(first.ManagedCrop, second.ManagedCrop);
            Assert.Equal((5, 8), (first.CivilizationId, second.CivilizationId));
            double a = (first.ManagedHarvest + first.CooperativeCatch) / first.Stock;
            double b = (second.ManagedHarvest + second.CooperativeCatch) / second.Stock;
            Assert.True(Math.Min(a, b) > 0 && Math.Max(a, b) > 2 * Math.Min(a, b));
            session.AdvanceTo(session.AgeYears + 20);
            var end = Assert.Single(session.World.ConflictHistory, e => e.StartedYear == outbreak.StartedYear
                && e.FirstCivilizationId == outbreak.FirstCivilizationId && e.SecondCivilizationId == outbreak.SecondCivilizationId
                && e.Phase == "ceasefire");
            Assert.Equal(outbreak.Year + 4, end.Year);
            Assert.Equal(("provisions_exhausted", "charter"), (end.Reason, end.TerritoryTerm));
            Assert.Equal(first.CivilizationId, end.WithdrawingCivilizationId);
            Assert.Equal((66612L, 16653L), (end.FirstDeaths, end.SecondDeaths));
            Assert.Contains(session.World.ConflictHistory, e => e.Year == end.Year + 3 &&
                e.StartedYear == outbreak.StartedYear && e.FirstCivilizationId == first.CivilizationId &&
                e.SecondCivilizationId == second.CivilizationId && e.Phase == "peace" &&
                e.Reason == "truce_held" && e.TerritoryTerm == "charter");
            Assert.True(end.FirstFoodLost > 0 && end.SecondFoodLost > 0 && end.FirstDeaths > 0 && end.SecondDeaths > 0);
            Assert.Empty(session.Actions);
        }

        [Fact]
        public void PlayerNuclearInterventionRemainsSeparateFromAnAutonomousWar()
        {
            var s = PlanetsSession.Create("earth-modern", 1);
            s.TriggerDisaster("nuclear_war", -1);
            var disaster = Assert.Single(s.World.DisasterHistory);
            Assert.False(disaster.Automatic);
            Assert.Equal("nuclear_war", Assert.Single(s.Actions).Kind);
            Assert.Null(s.AdvanceToNextWar(s.AgeYears + 10));
            Assert.True(disaster.Completed);
            Assert.Empty(s.World.ConflictHistory);
        }
    }
}

