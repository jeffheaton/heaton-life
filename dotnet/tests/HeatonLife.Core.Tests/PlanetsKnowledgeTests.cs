using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsKnowledgeTests
    {
        private static JsonElement Case()
        {
            using var file = JsonDocument.Parse(File.ReadAllText(Path.Combine(
                TestPaths.VectorRoot(), "planets", "retained-knowledge", "params.json")));
            return file.RootElement.Clone();
        }

        [Fact]
        public void StormReplayPreservesKnowledgeWithoutPoweringTheNetwork()
        {
            var data = Case();
            var session = PlanetsSession.Create(data.GetProperty("scenario").GetString()!, data.GetProperty("seed").GetInt32());
            var opening = session.Snapshot();
            var storm = session.TriggerDisaster("solar_storm", setting: data.GetProperty("storm_setting").GetInt32());
            var outage = session.Snapshot();
            Assert.Equal(0, outage.WorkingDigitalLinks);
            Assert.Contains(outage.Settlements, s => s.CurrentLevel < s.KnowledgeLevel && s.KnowledgeLevel == 9);
            foreach (var row in data.GetProperty("operating_by_civilization").EnumerateArray())
            {
                session.AdvanceTo(storm.Year + row.GetProperty("years_after_storm").GetInt32());
                var snapshot = session.Snapshot();
                Assert.Equal(data.GetProperty("peak_and_knowledge").GetInt32(), snapshot.KnowledgeLevel);
                Assert.Equal(snapshot.PeakLevel, snapshot.KnowledgeLevel);
                Assert.Equal(snapshot.Civilizations.Select(c => c.Id), snapshot.CivilizationLevels.Select(c => c.CivilizationId));
                Assert.All(snapshot.CivilizationLevels, c =>
                {
                    Assert.Equal((9, 9), (c.PeakLevel, c.KnowledgeLevel));
                    Assert.Equal(session.OpeningYear, c.AdministrationSinceYear);
                    Assert.Equal((1, 9, 0), (c.AdministrationNumber, c.AdministrationPeak, c.PreviousPeak));
                    Assert.Null(c.PreviousEndYear);
                    Assert.Equal(session.OpeningYear, c.UrbanSinceYear);
                    Assert.Equal((1, 9, 0), (c.UrbanPeriodNumber, c.UrbanPeak, c.PreviousUrbanPeak));
                    Assert.Null(c.PreviousUrbanEndYear);
                });
                Assert.Equal(row.GetProperty("levels").EnumerateArray().Select(z => z.GetInt32()),
                    snapshot.CivilizationLevels.Select(c => c.CurrentLevel));
            }
            Assert.Equal(9, opening.CurrentLevel);
            Assert.Equal(8, outage.CurrentLevel);
            using var stream = new MemoryStream();
            session.Save(stream);
            stream.Position = 0;
            var replay = PlanetsSession.Load(stream);
            Assert.Equal(opening.CivilizationLevels, replay.Snapshot().CivilizationLevels);
            Assert.Equal(outage.CivilizationLevels, replay.ReplayTo(storm.Year).Snapshot().CivilizationLevels);
        }

        [Fact]
        public void ElapsedLossIgnoresStaleStudentsAndKeepsTheExtinctCivilizationsPeak()
        {
            var data = Case().GetProperty("unsupported");
            var culture = new PlanetsSocieties(2);
            var town = culture.Add(0, 0, 1, "Birds");
            town.Stock = 1;
            town.Industry.OpenSurvey(town, 9, 1);
            culture.Report(1, town, 9, "Survey");
            culture.Report(2, town, data.GetProperty("operating").GetInt32(), "Loss of service");
            var colony = culture.Add(1, 1, 1, "Birds", founder: town);
            culture.Report(2, colony, 1, "Local tools");
            Assert.Equal(1, colony.KnowledgeLevel);
            int index = 0;
            foreach (var elapsed in data.GetProperty("elapsed_years").EnumerateArray())
            {
                int prior = town.KnowledgeLevel;
                var reading = new PlanetsSettlementSnapshot(town, 1, 2 + elapsed.GetInt32());
                Assert.Equal(data.GetProperty("knowledge")[index].GetInt32(), reading.KnowledgeLevel);
                Assert.Equal(prior, town.KnowledgeLevel);
                town.AgeKnowledge(2 + elapsed.GetInt32());
                town.MaintainKnowledge(2 + elapsed.GetInt32());
                Assert.Equal(data.GetProperty("knowledge")[index++].GetInt32(), town.KnowledgeLevel);
                Assert.Equal(data.GetProperty("operating").GetInt32(), town.CurrentLevel);
            }
            culture.Report(1_000_003, town, 0, "Lost settlement");
            culture.Remove(0);
            Assert.Equal(0, town.KnowledgeLevel);
            PlanetsCivilizationLevels Expected(int level, long? activeSince = null) =>
                new(1, 9, level, level, activeSince, previousEnd: 1_000_003, administrationNumber: 1, previousPeak: 9,
                    previousUrbanEnd: 2, urbanPeriodNumber: 1, previousUrbanPeak: 9);
            Assert.Equal(Expected(1, 1),
                Assert.Single(culture.ObserveLevels(new[] { new PlanetsSettlementSnapshot(colony, 1, 1_000_003) })));
            Assert.Equal(Expected(0),
                Assert.Single(culture.ObserveLevels(new[] { new PlanetsSettlementSnapshot(colony, 0, 1_000_003) })));
            culture.Report(1_000_004, colony, 0, "Last town lost");
            culture.Report(1_004_004, colony, 1, "New practice");
            var revived = new PlanetsSettlementSnapshot(colony, 1, 1_004_004);
            Assert.Equal(Expected(1, 1_004_004),
                Assert.Single(culture.ObserveLevels(new[] { revived })));
            culture.Remove(0);
            Assert.Equal(Expected(0),
                Assert.Single(culture.ObserveLevels(System.Array.Empty<PlanetsSettlementSnapshot>())));
        }

        [Fact]
        public void AdministrationSuccessionUsesTheWholeAffiliationAndFinalYearlyLevels()
        {
            using var file = JsonDocument.Parse(File.ReadAllText(Path.Combine(
                TestPaths.VectorRoot(), "planets", "administrations", "params.json")));
            foreach (var order in new[] { new[] { 0, 1 }, new[] { 1, 0 } })
            {
                var culture = new PlanetsSocieties(2);
                var town = culture.Add(0, 0, 1, "Birds");
                var sites = new[] { town, culture.Add(1, 1, 1, "Birds", founder: town) };
                PlanetsCivilizationLevels Observe(long year) =>
                    Assert.Single(culture.ObserveLevels(sites.Select(s => new PlanetsSettlementSnapshot(s, 1, year)).ToArray()));
                PlanetsCivilizationLevels row = default;
                var urban = file.RootElement.GetProperty("urban_periods");
                int reading = 0;
                foreach (var data in file.RootElement.GetProperty("changes").EnumerateArray())
                {
                    long year = data[0].GetInt64();
                    foreach (int index in order)
                    {
                        culture.Report(year, sites[index], data[1][index].GetInt32(), "Change");
                        Observe(year); // A partial view must not commit a midyear collapse.
                    }
                    row = Observe(year);
                    // Year 2 replaces the only active town without a year-long gap.
                    Assert.Equal(row.CurrentLevel > 0 ? 1L : (long?)null, row.ActiveSinceYear);
                    Assert.Equal(data[2].GetInt32(), row.AdministrationNumber);
                    Assert.Equal(data[3].Deserialize<long?>(), row.AdministrationSinceYear);
                    Assert.Equal(data[4].GetInt32(), row.AdministrationPeak);
                    Assert.Equal(data[5].Deserialize<long?>(), row.PreviousEndYear);
                    Assert.Equal(data[6].GetInt32(), row.PreviousPeak);
                    var cities = urban[reading++];
                    Assert.Equal(year, cities[0].GetInt64());
                    Assert.Equal(cities[1].GetInt32(), row.UrbanPeriodNumber);
                    Assert.Equal(cities[2].Deserialize<long?>(), row.UrbanSinceYear);
                    Assert.Equal(cities[3].GetInt32(), row.UrbanPeak);
                    Assert.Equal(cities[4].Deserialize<long?>(), row.PreviousUrbanEndYear);
                    Assert.Equal(cities[5].GetInt32(), row.PreviousUrbanPeak);
                }
                Assert.Equal(urban.GetArrayLength(), reading);
                culture.Remove(1);
                culture.Remove(0);
                Assert.Equal(row, Assert.Single(culture.ObserveLevels(System.Array.Empty<PlanetsSettlementSnapshot>())));
                Assert.Equal(9, row.PeakLevel);
                Assert.Single(culture.Civilizations);
            }
        }

        [Fact]
        public void TransientCityDoesNotSplitOrRaiseTheGovernmentPeak()
        {
            var culture = new PlanetsSocieties(1);
            var town = culture.Add(0, 0, 1, "Birds");
            culture.Report(1, town, 3, "Farm");
            culture.Report(2, town, 4, "Trial city");
            culture.Report(2, town, 3, "Lost funding");
            var row = Assert.Single(culture.ObserveLevels(new[] { new PlanetsSettlementSnapshot(town, 1, 2) }));
            Assert.Equal(1, row.AdministrationNumber);
            Assert.Equal(1, row.AdministrationSinceYear);
            Assert.Equal(3, row.AdministrationPeak);
            Assert.Equal(4, row.PeakLevel);
            Assert.Equal(0, row.UrbanPeriodNumber);
        }

        [Fact]
        public void TransientFarmDoesNotStartAnAdministration()
        {
            var culture = new PlanetsSocieties(1);
            var town = culture.Add(0, 0, 1, "Birds");
            culture.Report(2, town, 3, "First harvest");
            culture.Report(2, town, 0, "Lost farm");
            culture.Remove(0);
            Assert.Equal(new PlanetsCivilizationLevels(1, 3, 0, 0),
                Assert.Single(culture.ObserveLevels(System.Array.Empty<PlanetsSettlementSnapshot>())));
        }

        [Fact]
        public void PaidTerminalTeachingRenewsPracticeOnlyOnTheLessonDate()
        {
            var culture = new PlanetsSocieties(1);
            var town = culture.Add(0, 0, 1, "Birds");
            town.Stock = 1;
            var shop = town.Industry;
            shop.OpenSurvey(town, 9, 1);
            culture.Report(1, town, 9, "Survey");
            culture.Report(2, town, 3, "Loss of service");
            shop.Produce(.2, .15, .55, .8, 0, 1, 65);
            double before = shop.FoodInventory;
            shop.OpenDistrict(1, 1, .1, .02, .8);
            Assert.True(shop.FoodInventory < before && shop.TaughtPractice(65));
            town.MaintainKnowledge(65);
            Assert.False(shop.TaughtPractice(66));
            town.MaintainKnowledge(66);
            town.AgeKnowledge(140);
            Assert.Equal(9, town.KnowledgeLevel);
            town.AgeKnowledge(141);
            Assert.Equal(8, town.KnowledgeLevel);
        }

        [Fact]
        public void RememberedMillSavesTrialsButStillNeedsPaidProofAndTeaching()
        {
            var data = Case().GetProperty("mill");
            var crew = new PlanetsWorkshopCrew(.1, .80, .79, .22, .02, true);
            foreach (var row in data.GetProperty("recovery").EnumerateArray())
            {
                var culture = new PlanetsSocieties(14);
                var town = culture.Add(12, 12, 1, "Birds");
                var food = town.Industry;
                var ore = culture.Add(13, 13, 1, "Birds").Industry;
                long year = 0;
                for (int tick = 0; tick < 200 && town.CurrentLevel < 7; tick++)
                {
                    year = (tick + 1) * 1_000_000L;
                    town.AgeKnowledge(year);
                    PlanetsIndustryTests.ProduceChangingGoods(food, ore, tick, crew: crew);
                    PlanetsIndustry.Exchange(food, ore);
                    ore.Finish();
                    culture.Report(year, town, food.Finish(), "Mill");
                    town.MaintainKnowledge(year);
                }
                var design = food.Design!;
                Assert.Equal(data.GetProperty("proven_ratio").GetInt32(), design.RetainedRatio);
                food.Idle();
                culture.Report(year + 1, town, 2, "Closed");
                long reopened = year + 1 + row.GetProperty("closed_years").GetInt32();
                town.AgeKnowledge(reopened);
                town.MaintainKnowledge(reopened);
                int retained = row.GetProperty("retained_ratio").GetInt32();
                Assert.Equal(retained, design.RetainedRatio);
                Assert.Equal(2, town.CurrentLevel);
                Assert.Equal(0, food.MachineOutput);
                design.Begin(reopened);
                Assert.False(design.Practice(new PlanetsIndustry(), crew, .734));
                Assert.False(design.HasBuilders);
                int shifts = row.GetProperty("paid_shifts_to_rebuild").GetInt32();
                for (int shift = 1; shift <= shifts; shift++)
                {
                    var bench = new PlanetsIndustry();
                    bench.Produce(.2, .15, .55, .8, 12, 1, reopened + shift, crew: crew);
                    design.Begin(reopened + shift);
                    double balance = bench.OreInventory;
                    Assert.Equal(shift == shifts, design.Practice(bench, crew, .734));
                    Assert.True(bench.OreInventory < balance);
                    if (shift == shifts) Assert.True(design.Assemble(bench, crew, .734, .012) > 0);
                }
                // Assembly alone cannot restore a forgotten milling pattern.
                town.MaintainKnowledge(reopened + shifts);
                Assert.Equal(retained, design.RetainedRatio);
                Assert.True(reopened < design.LastAssemblyLearnedYear && design.LastAssemblyLearnedYear < design.LastAssemblyTaughtYear);
                Assert.True(design.LastAssemblyTaughtYear < design.LastAssemblyReproducedYear);
                Assert.Equal(2, town.CurrentLevel);
                Assert.Equal(0, food.MachineOutput);
            }
        }
    }
}
