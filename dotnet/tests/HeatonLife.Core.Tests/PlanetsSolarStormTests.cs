using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsSolarStormTests
    {
        [Fact]
        public void ModernSettlementPowerAndAurorasMatchSharedObservationsAndReplay()
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(
                TestPaths.VectorRoot(), "planets", "solar-storm-grid", "params.json")));
            var row = doc.RootElement;
            var session = PlanetsSession.Create(row.GetProperty("scenario").GetString()!, row.GetProperty("seed").GetInt32());
            var powered = session.Snapshot().Settlements.Where(s => s.PowerConsumed > 0)
                .ToDictionary(s => (s.Region, s.SpeciesId));
            var report = session.TriggerDisaster("solar_storm", setting: row.GetProperty("severity").GetInt32());
            var storm = report.SolarStorm!;
            Assert.Equal(row.GetProperty("year").GetInt64(), storm.Year);
            Assert.Equal(row.GetProperty("end_year").GetInt64(), storm.EndYear);
            Assert.Equal(row.GetProperty("affected_regions").GetInt32(), report.AffectedRegions);
            Assert.Equal(row.GetProperty("settlement_count").GetInt32(), storm.Settlements.Count);
            Assert.Equal(powered.Count, storm.Settlements.Count);
            Assert.Equal(storm.Settlements.Count, storm.Settlements.Select(s => (s.Region, s.SpeciesId)).Distinct().Count());
            foreach (var outage in storm.Settlements)
            {
                var site = powered[(outage.Region, outage.SpeciesId)];
                Assert.Equal(site.CivilizationId, outage.CivilizationId);
                Assert.Equal(site.PowerConsumed, outage.PowerBefore);
            }
            int offset = -1;
            foreach (var expected in row.GetProperty("aurora_strength").EnumerateArray())
            {
                long year = storm.Year + offset++;
                Assert.Equal(expected.GetDouble(), storm.AuroraStrengthAt(year), 12);
            }
            foreach (var expected in row.GetProperty("observations").EnumerateArray())
            {
                session.AdvanceTo(storm.Year + expected.GetProperty("offset").GetInt32());
                var census = session.Snapshot();
                Assert.Equal(expected.GetProperty("powered").GetInt32(), census.Settlements.Count(s => s.PowerConsumed > 0));
                Assert.Equal(expected.GetProperty("working_links").GetInt32(), census.WorkingDigitalLinks);
                Assert.Equal(census.WorkingDigitalLinks, census.RecoveryLinks.Count(s => s.Online));
                Assert.Equal(expected.GetProperty("repair_dispatches").GetInt64(),
                    session.SatelliteBenefits.Where(r => r.Kind == "repair").Sum(r => r.Count));
            }
            using var saved = new MemoryStream();
            session.Save(saved);
            saved.Position = 0;
            var reopened = PlanetsSession.Load(saved);
            var replay = Assert.Single(reopened.World.DisasterHistory).SolarStorm!;
            Assert.Equal(session.Snapshot().WorkingDigitalLinks, reopened.Snapshot().WorkingDigitalLinks);
            Assert.Equal(row.GetProperty("working_links").EnumerateArray().Select(v => v.GetInt32()),
                new[] { report.WorkingLinksBefore, report.WorkingLinksAfter, report.WorkingLinksAtEnd });
            Assert.Equal(storm.Settlements.Select(s => (s.Region, s.SpeciesId, s.CivilizationId, s.PowerBefore, s.RestoredYear)),
                replay.Settlements.Select(s => (s.Region, s.SpeciesId, s.CivilizationId, s.PowerBefore, s.RestoredYear)));
            foreach (var sample in row.GetProperty("sample_settlements").EnumerateArray())
            {
                var outage = Assert.Single(storm.Settlements, s => s.Region == sample.GetProperty("region").GetInt32() &&
                    s.SpeciesId == sample.GetProperty("species_id").GetInt32());
                Assert.Equal(sample.GetProperty("civilization_id").GetInt32(), outage.CivilizationId);
                Assert.Equal(sample.GetProperty("power_before").GetDouble(), outage.PowerBefore, 12);
                Assert.Equal(sample.GetProperty("restored_year").GetInt64(), outage.RestoredYear);
            }
            var before = reopened.ReplayTo(storm.Year, includeActionsAtYear: false);
            Assert.Empty(before.World.DisasterHistory);
            Assert.Equal(powered.Count, before.Snapshot().Settlements.Count(s => s.PowerConsumed > 0));
        }

        [Fact]
        public void GridRepairUsesSurplusAndRunsOnlyOncePerYear()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var storm = session.TriggerDisaster("solar_storm", setting: 2);
            var site = session.World.FoodWeb!.Societies!.Settlements.First(s => s.Industry.GridRepairWork > .01);
            var shop = site.Industry;
            double before = shop.GridRepairWork, ore = shop.OreInventory;
            site.HouseholdFood = 0;
            shop.OperateCivilianPower(site, .0003, 1, true, storm.Year + 1);
            Assert.Equal(before, shop.GridRepairWork);
            Assert.Equal(ore, shop.OreInventory);
            site.HouseholdFood = 1;
            shop.OperateCivilianPower(site, .0003, 1, true, storm.Year + 2);
            double work = before - shop.GridRepairWork;
            Assert.True(work > 0 && work <= .005 + 1e-15);
            Assert.Equal(.25 * work, 1 - site.HouseholdFood, 12);
            Assert.Equal(.25 * work, ore - shop.OreInventory, 12);
            shop.OperateCivilianPower(site, .0003, 1, true, storm.Year + 2);
            Assert.Equal(work, before - shop.GridRepairWork);
        }

        [Theory]
        [InlineData(0, .5, 0)]
        [InlineData(1, .75, 0)]
        [InlineData(2, 1, 0)]
        public void AWorldWithoutCitiesStillHasAnAuroralEnvelope(int setting, double first, double second)
        {
            var world = PlanetsSession.Create("solar-earth", 58104).World;
            var report = world.TriggerDisaster("solar_storm", -1, setting);
            var storm = report.SolarStorm!;
            Assert.Empty(storm.Settlements);
            Assert.True(report.AtmosphericRetention > 0);
            Assert.Equal(first * report.AtmosphericRetention, storm.AuroraStrengthAt(storm.Year));
            Assert.Equal(second * report.AtmosphericRetention, storm.AuroraStrengthAt(storm.Year + 1));
            Assert.Equal(0, storm.AuroraStrengthAt(storm.EndYear));
        }

        [Fact]
        public void AnIndependentImpactCanLeaveSomeOriginalCitiesWithoutPower()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var storm = session.TriggerDisaster("solar_storm", setting: 2).SolarStorm!;
            int target = storm.Settlements.First(s => !s.RestoredYear.HasValue).Region;
            session.TriggerAsteroidImpact(target);
            session.AdvanceTo(storm.EndYear + 3);
            var lit = session.Snapshot().Settlements.Where(s => s.PowerConsumed > 0)
                .Select(s => (s.Region, s.SpeciesId)).ToHashSet();
            Assert.Contains(storm.Settlements, s => s.Region == target && !s.RestoredYear.HasValue);
            Assert.Contains(storm.Settlements, s => s.RestoredYear > storm.Year);
            Assert.All(storm.Settlements, s => Assert.Equal(lit.Contains((s.Region, s.SpeciesId)), s.IsPoweredAt(storm.EndYear + 3)));
        }
    }
}
