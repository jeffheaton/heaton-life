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
    public class PlanetsWaterReserveTests
    {
        private static PlanetsSession Start(double years, string starter = "earth-modern", int seed = 58104)
        {
            var config = PlanetStarters.All.Single(s => s.Id == starter).Config;
            config = Physics.Copy(config);
            config.water_reserve_years = years;
            return PlanetsSession.Create(config, seed);
        }

        [Fact]
        public void StoragesStartEmptyFillOnlyFromLocalSurplusAndCapEvenOnALargeClockAdvance()
        {
            var annual = Start(3);
            var jump = Start(3);
            int region = 5665;
            long start = annual.OpeningYear;
            Assert.Equal(0, annual.World.WaterReserveAt(region).Remaining);
            for (int i = 1; i <= 50; i++)
            {
                annual.AdvanceTo(start + i);
                var receipt = annual.World.WaterReserveAt(region);
                Assert.Equal(receipt.Opening + receipt.Stored - receipt.Withdrawn, receipt.Remaining, 12);
                Assert.InRange(receipt.Stored, 0, .25 * Math.Max(0, receipt.LocalSupply - PlanetsEcology.BasicFreshwater) + 1e-12);
                Assert.InRange(receipt.Remaining, 0, receipt.Capacity + 1e-12);
                // Repeated observation and redundant clock advances do not bank additional water.
                annual.AdvanceTo(start + i);
                Assert.Equal(receipt.Remaining, annual.World.WaterReserveAt(region).Remaining);
            }
            jump.AdvanceTo(start + 50);
            Assert.Equal(3 * PlanetsEcology.BasicFreshwater, jump.World.WaterReserveAt(region).Remaining);
            Assert.Equal(annual.World.WaterReserveAt(region).Remaining, jump.World.WaterReserveAt(region).Remaining);
            var zero = Start(0);
            zero.AdvanceTo(start + 50);
            Assert.Equal(0, zero.World.WaterReserveAt(region).Remaining);
            Assert.Empty(zero.World.WaterReserveHistory);
            Assert.Throws<ArgumentOutOfRangeException>(() => Start(-1));
        }

        [Fact]
        public void EmergencyImportsCannotFillTheStoreAndOverlappingAssessmentsReportOneDraw()
        {
            var world = Start(3);
            const int region = 5665;
            long opening = world.OpeningYear;
            world.SetWaterRelief(region, false);
            world.TriggerDisaster("megadrought", region);
            world.TriggerDisaster("megadrought", 5664);
            world.AdvanceTo(opening + 2);
            Assert.Contains(world.World.WaterRequestHistory, e => e.RequesterRegion == region && e.Delivered > 0);
            var importing = world.World.WaterReserveAt(region);
            Assert.True(importing.LocalSupply < PlanetsEcology.BasicFreshwater);
            Assert.Equal(0, importing.Stored);
            Assert.Equal(0, importing.Remaining);

            world.AdvanceTo(opening + 50);
            Assert.Equal(3 * PlanetsEcology.BasicFreshwater, world.World.WaterReserveAt(region).Remaining);
            world.TriggerAsteroidImpact(0);
            world.TriggerDisaster("megadrought", region);
            world.TriggerDisaster("megadrought", 5664);
            world.AdvanceTo(opening + 53);
            var notices = world.World.WaterReserveHistory.Where(e => e.Year > opening + 50 && e.Region == region && e.Phase == "drawing").ToArray();
            Assert.Single(notices);
        }

        [Fact]
        public void NativeStorageAndEmptyReservoirControlMatchSharedDroughtHistories()
        {
            using var fixture = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(),
                "planets", "water-reserves", "params.json")));
            var spec = fixture.RootElement;
            int[] regions = spec.GetProperty("regions").EnumerateArray().Select(x => x.GetInt32()).ToArray();
            foreach (var arm in spec.GetProperty("cases").EnumerateArray())
            {
                double years = arm.GetProperty("capacity_years").GetDouble();
                var session = Start(years, spec.GetProperty("starter").GetString()!, spec.GetProperty("seed").GetInt32());
                long start = session.OpeningYear;
                var observed = new List<PlanetsWaterReserveReading>();
                session.World.WaterReserveObserved += observed.Add;
                foreach (var v in spec.GetProperty("domestic_relief_off").EnumerateArray()) session.SetWaterRelief(v.GetInt32(), false);
                long[] Pop(PlanetsSession world) => regions.Select(r => world.InspectRegion(r).IntelligentPopulation).ToArray();
                foreach (var step in spec.GetProperty("droughts").EnumerateArray())
                {
                    int year = step.GetProperty("year").GetInt32();
                    session.AdvanceTo(start + year);
                    if (year == 100)
                    {
                        Assert.Equal(arm.GetProperty("year100_populations").EnumerateArray().Select(v => v.GetInt64()).ToArray(), Pop(session));
                        Assert.Equal(years * PlanetsEcology.BasicFreshwater, session.World.WaterReserveAt(regions[0]).Remaining, 12);
                    }
                    foreach (var r in step.GetProperty("regions").EnumerateArray()) session.TriggerDisaster("megadrought", r.GetInt32());
                }
                session.AdvanceTo(start + 102);
                using var stream = new MemoryStream();
                session.Save(stream);
                string json = Encoding.UTF8.GetString(stream.ToArray());
                if (years == 0) Assert.Contains("water_reserve_years", json);
                else Assert.DoesNotContain("water_reserve_years", json);
                using var migrated = new MemoryStream(Encoding.UTF8.GetBytes(json.Replace(PlanetsSession.Model, "planets-coastal/13")));
                var replay = PlanetsSession.Load(migrated);
                Assert.Equal("planets-coastal/13", replay.UpgradedFromModel);
                int end = spec.GetProperty("end_year").GetInt32();
                session.AdvanceTo(start + end);
                for (int year = 103; year <= end; year++) replay.AdvanceTo(start + year);
                Assert.Equal(Pop(session), Pop(replay));
                Assert.Equal(arm.GetProperty("final_populations").EnumerateArray().Select(v => v.GetInt64()).ToArray(), Pop(session));
                Assert.Equal(observed, session.World.WaterReserveHistory);
                Assert.Equal(JsonSerializer.Serialize(observed), JsonSerializer.Serialize(replay.World.WaterReserveHistory));
                int r0 = regions[0], donor = regions[2];
                long? depleted = observed.Where(e => e.Region == r0 && e.Year > start + 100 && e.Phase == "depleted")
                    .Select(e => (long?)(e.Year - start)).FirstOrDefault();
                var arrivals = session.World.WaterAgreementHistory.Where(e => e.RequesterRegion == r0 && e.NeighborRegion == donor && e.Delivered > 0)
                    .Select(e => e.Year).Concat(session.World.WaterRequestHistory.Where(e => e.RequesterRegion == r0 && e.NeighborRegion == donor && e.Delivered > 0)
                    .Select(e => e.Year));
                long? first = arrivals.Where(y => y > start + 100).Select(y => (long?)(y - start)).Min();
                long? Expected(string key) => arm.GetProperty(key).ValueKind == JsonValueKind.Null ? null : arm.GetProperty(key).GetInt64();
                Assert.Equal(Expected("reserve_empty_year"), depleted);
                Assert.Equal(Expected("first_delivery_from_5793"), first);
            }
        }
    }
}
