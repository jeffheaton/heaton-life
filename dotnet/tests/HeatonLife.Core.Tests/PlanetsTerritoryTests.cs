using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsTerritoryTests
    {

        private static PlanetsSettlement Settlement(int id, int region, double food)
        {
            var site = new PlanetsSettlement(id, region, 100 + id, "Birds")
            {
                CurrentLevel = 5,
                PeakLevel = 5,
                Stock = 1,
                ManagedHarvest = .15,
                HouseholdFood = food
            };
            site.Civilization = new PlanetsCivilization(id, "Council " + id, site, 0);
            return site;
        }

        private static PlanetsLandRight AwardTitle(PlanetsEcology world, PlanetsSettlement governor,
            PlanetsSettlement residents, long year)
        {
            var right = new PlanetsLandRight(residents.Region, governor, residents, year)
            {
                Term = "contested",
                Claimant = governor.CivilizationId
            };
            var episode = new PlanetsConflict(year - 6, governor, residents, null, right)
            {
                WarYears = 2,
                Withdrawal = residents.CivilizationId
            };
            Assert.True(world.SettleTerritory(episode, year, "provisions_exhausted"));
            Assert.Equal(governor.CivilizationId, right.Controller);
            return right;
        }


        [Fact]
        public void GeneratedTerritorialHistoryMatchesTheSharedRecordThroughJointControl()
        {
            using var document = JsonDocument.Parse(File.ReadAllText(Path.Combine(
                TestPaths.VectorRoot(), "planets", "territorial-politics", "params.json")));
            var sample = document.RootElement.GetProperty("generated");
            var config = SolarFixture.Config(sample.GetProperty("starter").GetString()!);
            config.bands = sample.GetProperty("bands").GetInt32();
            config.sectors = sample.GetProperty("sectors").GetInt32();
            var session = PlanetsSession.Create(config, sample.GetProperty("seed").GetInt32());
            int region = sample.GetProperty("region").GetInt32();
            int first = sample.GetProperty("first").GetInt32();
            int second = sample.GetProperty("second").GetInt32();
            var shift = sample.GetProperty("harvest_shift");
            long year = shift.GetProperty("year").GetInt64();
            session.AdvanceTo(year);
            // Both settlements and their charter arose unaided. For one dim year, give the
            // community with depleted stores a greater share of the same total harvest.
            var original = Assert.Single(session.World.Territories, right => right.Region == region);
            Assert.Equal("charter", original.Term);
            Assert.Equal(0, original.ControllerCivilizationId);
            var sites = session.World.FoodWeb!.Societies!.Settlements;
            var a = Assert.Single(sites, s => s.Region == region && s.CivilizationId == first);
            var b = Assert.Single(sites, s => s.Region == region && s.CivilizationId == second);
            double firstHarvest = a.ManagedHarvest, secondHarvest = b.ManagedHarvest;
            Assert.True(firstHarvest > 0 && secondHarvest > 0);
            a.HouseholdFood = shift.GetProperty("first_food").GetDouble();
            double moved = secondHarvest * shift.GetProperty("second_to_first").GetDouble();
            a.ManagedHarvest += moved;
            b.ManagedHarvest -= moved;
            session.AdjustSunlight(shift.GetProperty("sunlight_percent").GetInt32(), 1);
            session.AdvanceTo(year + 1);
            a.ManagedHarvest = firstHarvest;
            b.ManagedHarvest = secondHarvest;
            session.AdvanceTo(sample.GetProperty("end").GetInt64());

            var actual = session.World.ConflictHistory
                .Where(e => e.Cause == "territory" && e.TerritoryRegion == region &&
                    e.FirstCivilizationId == first && e.SecondCivilizationId == second)
                .Select(e => (e.Year, e.Phase, e.Reason, e.TerritoryTerm, e.ClaimantCivilizationId, e.ControllerCivilizationId))
                .ToArray();
            var expected = sample.GetProperty("events").EnumerateArray()
                .Select(e => (e.GetProperty("year").GetInt64(), e.GetProperty("phase").GetString()!,
                    e.GetProperty("reason").GetString()!, e.GetProperty("term").GetString()!,
                    e.GetProperty("claimant").GetInt32(), e.GetProperty("controller").GetInt32()))
                .ToArray();
            Assert.Equal(expected, actual);
            Assert.Contains(actual, e => e.Reason == "charter_breached");
            Assert.Contains(actual, e => e.Phase == "war");
            Assert.Contains(actual, e => e.TerritoryTerm == "exclusive");
            PlanetsConflictEvent Notice(string reason) => session.World.ConflictHistory.First(e =>
                e.TerritoryRegion == region && e.FirstCivilizationId == first && e.SecondCivilizationId == second &&
                e.Year >= actual[0].Year && e.Reason == reason);
            var title = Notice("jurisdiction_conceded");
            var challenge = Notice("levy_challenged");
            var hearing = Notice("joint_control_restored");
            Assert.Equal(20, challenge.Year - title.Year);
            Assert.Equal(5, hearing.Year - challenge.Year);
            Assert.Equal("sustained_levy", challenge.PublicSignal);
            Assert.True(hearing.Tribute > title.Tribute);
            Assert.True(hearing.AdministrationCost > title.AdministrationCost && title.AdministrationCost > 0);
            Assert.Equal("sustained_levy", hearing.PublicSignal);
            var current = Assert.Single(session.World.Territories, right => right.Region == region);
            Assert.Equal("charter", current.Term);
            Assert.Equal(0, current.ControllerCivilizationId);
        }

        [Fact]
        public void SolventCommunityCanRecoverJointControlUnderAPaidThirdPartyGuarantee()
        {
            var world = PlanetsSession.Create("earth-modern", 1).World;
            var governor = Settlement(11, 100, .70);
            var residents = Settlement(12, 100, .85);
            var witness = Settlement(13, 100, .80);
            var right = AwardTitle(world, governor, residents, 100);

            Assert.Equal(.075, right.Tribute, 12);
            Assert.Equal(.028, right.Cost, 12);
            Assert.Equal(.747, governor.HouseholdFood, 12);
            Assert.Equal(.775, residents.HouseholdFood, 12);
            world.ReviewExclusiveRight(right, 100, null);
            Assert.Equal(1, right.MaterialLevies);
            world.ReviewExclusiveRight(right, 101, null);
            Assert.Equal(2, right.MaterialLevies);
            Assert.Equal(.15, right.Tribute, 12);
            Assert.True(residents.HouseholdFood >= .55 && governor.HouseholdFood >= .55);
            var paid = residents.HouseholdFood;

            Assert.True(world.ReviewExclusiveRight(right, 102, new() { witness }));
            var delivery = Assert.Single(world.FoodWeb!.Societies!.FoodRelief, d => d.Year == 102);
            Assert.Equal(witness.CivilizationId, delivery.FromCivilizationId);
            Assert.Equal(residents.CivilizationId, delivery.ToCivilizationId);
            Assert.Equal(delivery.FoodSent, residents.HouseholdFood - paid, 12);
            Assert.Equal(delivery.FoodSent, .80 - witness.HouseholdFood, 12);
            Assert.Equal("charter", right.Term);
            Assert.Equal(0, right.Controller);
            Assert.Equal(residents.CivilizationId, right.Claimant);
            Assert.Equal("joint_control_restored", world.ConflictHistory.Last().Reason);
            Assert.Equal(12, residents.CivilizationId);
        }

        [Theory]
        [InlineData(true)]
        [InlineData(false)]
        public void FailedSovereigntyTalksCanLeaveTheIncumbentInPlaceOrRestorePublicUse(bool residentsWithdraw)
        {
            // Small independent councils vary in their appetite to retain a profitable concession.
            // Find one that insists on retaining the fees, without manufacturing an aggressor trait.
            for (int id = 1; id <= 16; id++)
            {
                var world = PlanetsSession.Create("earth-modern", 1).World;
                var governor = Settlement(id, 100, .70);
                var residents = Settlement(100, 100, .85);
                var right = AwardTitle(world, governor, residents, 100);
                world.ReviewExclusiveRight(right, 101, null);
                world.ReviewExclusiveRight(right, 102, null);
                if (right.Term == "charter") continue;
                Assert.Equal("contested", right.Term);
                Assert.Equal(governor.CivilizationId, right.Controller);
                Assert.Equal("levy_challenged", world.ConflictHistory.Last().Reason);
                Assert.Equal("sustained_levy", right.Signal);
                var contest = new PlanetsConflict(102, governor, residents, null, right)
                {
                    WarYears = 2,
                    Withdrawal = residentsWithdraw ? residents.CivilizationId : governor.CivilizationId
                };
                world.SettleTerritory(contest, 110, "provisions_exhausted");
                Assert.Equal(residentsWithdraw ? "exclusive" : "charter", right.Term);
                Assert.Equal(residentsWithdraw ? governor.CivilizationId : 0, right.Controller);
                Assert.Equal(residentsWithdraw ? "jurisdiction_retained" : "joint_control_restored",
                    world.ConflictHistory.Last().Reason);
                return;
            }
            Assert.Fail("No solvent incumbent chose to retain its concession.");
        }

        [Fact]
        public void AdditionalHoldingsConsumeCapacityAndIntegrationCoversADeeperShortage()
        {
            var world = PlanetsSession.Create("earth-modern", 1).World;
            var governor = Settlement(11, 100, .70);
            var first = AwardTitle(world, governor, Settlement(12, 100, .85), 100);
            var second = AwardTitle(world, governor, Settlement(13, 101, .85), 101);
            Assert.Equal(.028, first.Cost, 12);
            Assert.Equal(.042, second.Cost, 12);
            governor.HouseholdFood = .47;
            world.ReviewExclusiveRight(second, 102, null);
            Assert.Equal("restored", second.Term);
            Assert.Equal(0, second.Controller);
            Assert.Equal(.46, governor.HouseholdFood, 12);
            Assert.Equal("administration_failed", world.ConflictHistory.Last().Reason);
            governor.HouseholdFood = .80;
            world.ReviewExclusiveRight(first, 102, null);
            Assert.Equal(.056, first.Cost, 12);

            var receiver = Settlement(21, 101, .30);
            var donor = Settlement(22, 101, .80);
            var agreement = new PlanetsLandRight(101, receiver, donor, 103) { Term = "charter" };
            world.CharterDelivery(agreement, 103);
            Assert.Equal(.33, receiver.HouseholdFood, 12);
            receiver.HouseholdFood = .30;
            donor.HouseholdFood = .80;
            agreement.Term = "integration";
            world.CharterDelivery(agreement, 104);
            Assert.Equal(.42, receiver.HouseholdFood, 12);
            Assert.Equal(.68, donor.HouseholdFood, 12);
        }

        [Fact]
        public void CrossBorderTradeAndTerritorialDecisionsMatchPortableBenchmarks()
        {
            using var document = JsonDocument.Parse(File.ReadAllText(Path.Combine(
                TestPaths.VectorRoot(), "planets", "territorial-politics", "params.json")));
            var spec = document.RootElement;
            int source = spec.GetProperty("source").GetInt32(), target = spec.GetProperty("target").GetInt32(),
                outside = spec.GetProperty("outside").GetInt32();
            foreach (var row in spec.GetProperty("cases").EnumerateArray())
            {
                var session = PlanetsSession.Create(spec.GetProperty("starter").GetString()!, spec.GetProperty("seed").GetInt32());
                long start = session.OpeningYear, end = start + spec.GetProperty("duration").GetInt64();
                if (row.GetProperty("drought").GetBoolean())
                {
                    session.SetWaterRelief(source, false);
                    session.SetWaterRelief(target, false);
                    session.ApplyExchange("divert_freshwater", source, target, percent: 50);
                }
                if (row.GetProperty("trade").GetBoolean())
                    session.ApplyExchange("open_trade_route", target, source, 3000021, 3000021, "food");
                if (row.GetProperty("drought").GetBoolean())
                    foreach (int region in new[] { source, target, outside }) session.TriggerDisaster("megadrought", region);
                using var copy = new MemoryStream();
                session.Save(copy); copy.Position = 0;
                var manual = PlanetsSession.Load(copy);
                session.AdvanceTo(end);
                for (long year = start + 1; year <= end; year++) manual.AdvanceTo(year);
                Assert.Equal(JsonSerializer.Serialize(session.World.ConflictHistory), JsonSerializer.Serialize(manual.World.ConflictHistory));
                Assert.Equal(JsonSerializer.Serialize(session.World.Territories), JsonSerializer.Serialize(manual.World.Territories));
                var history = session.World.ConflictHistory.Where(e => e.Cause == "territory").ToArray();
                var expectedEvents = row.GetProperty("events").EnumerateArray().ToArray();
                Assert.Equal(expectedEvents.Length, history.Length);
                for (int i = 0; i < history.Length; i++)
                {
                    var e = history[i]; var expected = expectedEvents[i];
                    Assert.Equal(expected.GetProperty("year").GetInt64(), e.Year - start);
                    Assert.Equal(expected.GetProperty("phase").GetString(), e.Phase);
                    Assert.Equal(expected.GetProperty("reason").GetString(), e.Reason);
                    Assert.Equal(expected.GetProperty("region").GetInt32(), e.TerritoryRegion);
                    Assert.Equal(expected.GetProperty("term").GetString(), e.TerritoryTerm);
                    Assert.Equal(expected.GetProperty("claimant").GetInt32(), e.ClaimantCivilizationId);
                    Assert.Equal(expected.GetProperty("controller").GetInt32(), e.ControllerCivilizationId);
                    Assert.Equal(expected.GetProperty("guarantor").GetInt32(), e.GuarantorCivilizationId);
                }
                var rights = session.World.Territories;
                var expectedRights = row.GetProperty("rights").EnumerateArray().ToArray();
                Assert.Equal(expectedRights.Length, rights.Count);
                for (int i = 0; i < rights.Count; i++)
                {
                    var e = rights[i]; var expected = expectedRights[i];
                    Assert.Equal(expected.GetProperty("region").GetInt32(), e.Region);
                    Assert.Equal(expected.GetProperty("term").GetString(), e.Term);
                    Assert.Equal(expected.GetProperty("claimant").GetInt32(), e.ClaimantCivilizationId);
                    Assert.Equal(expected.GetProperty("controller").GetInt32(), e.ControllerCivilizationId);
                    Assert.Equal(expected.GetProperty("guarantor").GetInt32(), e.GuarantorCivilizationId);
                    Assert.Equal(expected.GetProperty("trust").GetInt32(), e.Trust);
                    Assert.Equal(expected.GetProperty("grievance").GetInt32(), e.Grievance);
                }
                Assert.Equal(row.GetProperty("populations").EnumerateArray().Select(n => n.GetInt64()),
                    new[] { source, target, outside }.Select(r => session.InspectRegion(r).IntelligentPopulation));
            }
        }
    }
}
