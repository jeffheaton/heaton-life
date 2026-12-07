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
    public class PlanetsStandingWaterTests
    {
        // The standing-water controls isolate diplomacy before either site invests in storage.
        private static PlanetsSession StartWithStorage(string starter, int seed, double years)
        {
            var config = Physics.Copy(PlanetStarters.All.Single(s => s.Id == starter).Config);
            config.water_reserve_years = years;
            return PlanetsSession.Create(config, seed);
        }

        private static PlanetsSession StartPair()
        {
            var session = StartWithStorage("earth-modern", 58104, 0);
            session.SetWaterRelief(5665, false);
            session.SetWaterRelief(5664, false);
            return session;
        }

        private static void Drought(PlanetsSession session, params int[] centers)
        {
            foreach (int r in centers) session.TriggerDisaster("megadrought", r);
        }

        [Fact]
        public void RepeatedDroughtsUseTheSharedAgreementAndCensusVectors()
        {
            using var file = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(),
                "planets", "standing-water", "params.json")));
            var spec = file.RootElement;
            foreach (var arm in spec.GetProperty("cases").EnumerateArray())
            {
                var session = StartWithStorage(spec.GetProperty("starter").GetString()!, spec.GetProperty("seed").GetInt32(),
                    spec.GetProperty("water_reserve_years").GetDouble());
                long opening = session.OpeningYear;
                foreach (var r in spec.GetProperty("domestic_relief_off").EnumerateArray()) session.SetWaterRelief(r.GetInt32(), false);
                var observed = new List<PlanetsWaterAgreementEvent>();
                session.World.WaterAgreementObserved += observed.Add;
                foreach (var drought in arm.GetProperty("droughts").EnumerateArray())
                {
                    long year = drought.GetProperty("year").GetInt64();
                    session.AdvanceTo(opening + year);
                    var routes = session.World.WaterAgreements;
                    if (year <= 50) Assert.Empty(routes);
                    else Assert.Contains(routes, r => r.RequesterRegion == 5665 && r.NeighborRegion == 5793 && r.Status == "available");
                    Drought(session, drought.GetProperty("regions").EnumerateArray().Select(r => r.GetInt32()).ToArray());
                }
                session.AdvanceTo(opening + arm.GetProperty("end_year").GetInt64());
                Assert.Empty(session.World.Exchanges);
                Assert.Empty(session.World.WaterDisputeHistory);
                Assert.Equal(observed.ToArray(), session.World.WaterAgreementHistory.ToArray());
                var events = observed.Where(e => e.RequesterRegion == 5665 && e.NeighborRegion == 5793).ToArray();
                var expected = arm.GetProperty("agreement_events").EnumerateArray().ToArray();
                Assert.Equal(expected.Length, events.Length);
                for (int i = 0; i < events.Length; i++)
                {
                    var e = events[i];
                    var v = expected[i];
                    Assert.Equal(v.GetProperty("requester").GetInt32(), e.RequesterRegion);
                    Assert.Equal(v.GetProperty("supplier").GetInt32(), e.NeighborRegion);
                    Assert.Equal(v.GetProperty("year").GetInt64(), e.Year - opening);
                    Assert.Equal(v.GetProperty("phase").GetString(), e.Phase);
                    Assert.Equal(v.GetProperty("reason").GetString(), e.Reason);
                    Assert.NotEqual(e.NeighborCivilizationId, e.RequesterCivilizationId);
                    Assert.True(e.Delivered <= e.Requested + 1e-12);
                    Assert.Equal(e.Delivered, e.RequesterAfter - e.RequesterBefore, 12);
                    Assert.Equal(e.Delivered, e.NeighborBefore - e.NeighborAfter, 12);
                    if (e.Delivered > 0) Assert.True(e.NeighborAfter >= PlanetsEcology.BasicFreshwater - 1e-12);
                    if (e.Phase == "formed" || e.Phase == "supplying") Assert.True(e.Delivered > 0);
                    if (e.Phase == "suspended") Assert.Equal(0, e.Delivered);
                }
                var populations = spec.GetProperty("regions").EnumerateArray()
                    .Select(r => session.InspectRegion(r.GetInt32()).IntelligentPopulation).ToArray();
                Assert.Equal(arm.GetProperty("local_populations").EnumerateArray().Select(r => r.GetInt64()).ToArray(), populations);
            }
        }

        [Fact]
        public void OverlappingDroughtsRemainOnePeriodAndACanalSupersedesAnAgreement()
        {
            var session = StartPair();
            long opening = session.OpeningYear;
            Drought(session, 5665);
            session.AdvanceTo(opening + 20);
            Drought(session, 5664);
            session.AdvanceTo(opening + 61);
            Assert.Empty(session.World.WaterAgreements);
            Drought(session, 5665, 5664);
            session.AdvanceTo(opening + 63);
            Assert.Contains(session.World.WaterAgreements, r => r.RequesterRegion == 5665 && r.NeighborRegion == 5793);
            session.ApplyExchange("divert_freshwater", 5793, 5665, percent: 50);
            Assert.DoesNotContain(session.World.WaterAgreements, r => r.RequesterRegion == 5665 && r.NeighborRegion == 5793);
            Assert.Contains(session.World.WaterAgreementHistory, e => e.Year == session.AgeYears && e.Phase == "ended" && e.Reason == "direct_canal");
        }

        [Fact]
        public void SavedSuspensionAndEarlierRecipesReproduceAnnualAndBatchedRecovery()
        {
            var session = StartPair();
            long opening = session.OpeningYear;
            Drought(session, 5665, 5664);
            session.AdvanceTo(opening + 50);
            Drought(session, 5665, 5664);
            session.AdvanceTo(opening + 100);
            Drought(session, 5665, 5664, 5793);
            session.AdvanceTo(opening + 101);
            Assert.Contains(session.World.WaterAgreements, r => r.RequesterRegion == 5665 && r.Status == "suspended");
            using var save = new MemoryStream();
            session.Save(save);
            string recipe = Encoding.UTF8.GetString(save.ToArray());
            session.AdvanceTo(opening + 140);
            foreach (string model in new[] { PlanetsSession.Model, "planets-coastal/12" })
            {
                using var otherSave = new MemoryStream(Encoding.UTF8.GetBytes(recipe.Replace(PlanetsSession.Model, model)));
                var other = PlanetsSession.Load(otherSave);
                for (int y = 102; y <= 140; y++) other.AdvanceTo(opening + y);
                Assert.Equal(JsonSerializer.Serialize(session.World.WaterAgreements), JsonSerializer.Serialize(other.World.WaterAgreements));
                Assert.Equal(JsonSerializer.Serialize(session.World.WaterAgreementHistory), JsonSerializer.Serialize(other.World.WaterAgreementHistory));
                Assert.Equal(session.InspectRegion(5665).IntelligentPopulation, other.InspectRegion(5665).IntelligentPopulation);
            }
        }
    }
}
