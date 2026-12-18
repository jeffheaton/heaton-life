using System;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsEarlyClockTests
    {
        [Fact]
        public void LongerInheritedSequenceImprovesCopyingUntilAllFourStepsFit()
        {
            var animal = new PlanetsDiversity(1, 7).Animals[0];
            animal.inheritanceTrait = new PlanetsInheritanceTrait { Capacity = 2 };
            double original = PlanetsFoodWeb.InventionReadiness(animal);
            animal.inheritanceTrait.Capacity = 4;
            double trained = PlanetsFoodWeb.InventionReadiness(animal);
            Assert.True(original > 0 && trained < 1);
            Assert.Equal(16 * original, trained);
            animal.inheritanceTrait.Capacity = 5;
            Assert.Equal(trained, PlanetsFoodWeb.InventionReadiness(animal));
        }

        [Theory]
        [InlineData(20001, 946_000_000, 706, 10_345_214)]
        [InlineData(20003, 1_151_000_000, 757, 5_679_070)]
        public void SecondTrialDrawsDownFoodThenPaysForApprentices(int seed, long year, int region, long residents)
        {
            var session = PlanetsSession.Create("solar-earth", seed);
            session.AdvanceTo(year);
            var web = session.World.FoodWeb!;
            var site = Assert.Single(web.Societies!.Settlements);
            Assert.Equal(region, site.Region);
            Assert.Equal(year + 1000, session.World.NextCivilizationYear);
            session.AdvanceTo(year + 999);
            Assert.Equal(1, site.WorkingToolUses);
            Assert.Equal(0, site.CurrentLevel);
            Assert.Equal(0, site.TrainedHelpers);
            Assert.Equal(0, session.Snapshot().IntelligentPopulation);
            var food = web.DepthAt(region) > 0 ? web.Grazers : web.Shore!.Plants.Population;
            double before = food.Stock[region];
            session.AdvanceTo(year + 1000);
            Assert.True(Math.Abs(before - food.Stock[region] - site.ToolHarvest) < 1e-10 * site.ToolHarvest);
            Assert.Equal(year + 1000, web.FirstToolUseYear);
            Assert.Equal(2, site.WorkingToolUses);
            Assert.Equal(1, site.CurrentLevel);
            Assert.True(site.TeachingEffort > 0);
            Assert.Equal(.04 * site.TrainedHelpers, site.TeachingEffort);
            Assert.Equal(residents, session.Snapshot().IntelligentPopulation);
            if (food == web.Grazers)
            {
                Assert.True(web.HasProfitableStonePractice(site.SpeciesId, region));
                Assert.Equal(year + 1000, web.FirstProfitablePracticeYear);
                // Living prey pay for two coordinated hunts. No algae remain for a pen.
                session.AdvanceTo(year + 2000);
                Assert.Equal(1, site.SuccessfulTeams);
                Assert.Equal(1, site.CurrentLevel);
                before = food.Stock[region];
                session.AdvanceTo(year + 3000);
                Assert.Equal(2, site.SuccessfulTeams);
                Assert.Equal(2, site.CurrentLevel);
                Assert.True(.4 * site.CooperativeCatch > site.CooperativeCost);
                Assert.Equal(before - site.CooperativeCatch, food.Stock[region]);
                Assert.Equal(0, site.Nursery);
            }
            else
            {
                double profit = .4 * site.ToolHarvest - .035 * site.ToolEffort;
                Assert.True(Math.Abs(site.Reserve + site.TeachingEffort - profit) < 1e-10 * profit);
                session.AdvanceTo(year + 3000);
                Assert.Equal(2, site.CurrentLevel);
            }
        }

        [Fact]
        public void EdibleNearshorePreyCanSupportToolUseWithoutLocalPlants()
        {
            var session = PlanetsSession.Create("solar-earth", 20024);
            // This coastal trial precedes the first Digital network on this world.
            session.AdvanceTo(1_583_000_000);
            var web = session.World.FoodWeb!;
            var site = Assert.Single(web.Societies!.Settlements, s => s.Region == 501 && s.Group == "Amphibians");
            Assert.True(web.DepthAt(501) <= 0 && web.DepthAt(502) > 0);
            Assert.False(web.Shore!.Plants.Population.IsEstablished(501));
            double before = web.Grazers.Stock[502];
            session.AdvanceTo(1_583_001_000);
            Assert.Equal(1, site.CurrentLevel);
            Assert.True(site.ToolHarvest > 0);
            Assert.Equal(before - site.ToolHarvest, web.Grazers.Stock[502]);
            session.AdvanceTo(1_583_003_000);
            Assert.Equal(2, site.CurrentLevel);
            Assert.Equal(0, site.ManagedHarvest);
        }

        [Fact]
        public void LocalSuccessionUsesOnlyFundedCohortsAndChargesThemOnce()
        {
            var town = new PlanetsSettlement(0, 0, 1, "Birds")
            {
                Stock = 1,
                TrainedHelpers = .1,
                CurrentLevel = 4,
                PeakLevel = 4,
                Nursery = .1,
                ManagedHarvest = .1,
                Labor = .1,
                Reserve = .2,
                Apprentices = .01,
                TeachingEffort = .0004
            };
            town.RenewFarming(500);
            Assert.Equal((0, 0.0), town.FarmEndowment());
            Assert.Equal(2, town.LoseFarming(town.FarmLapse!.Value));
            town.CurrentLevel = 4;
            town.Labor = .1;
            town.RenewFarming(10000);
            var (years, cost) = town.FarmEndowment();
            Assert.True(years > 0 && cost > 0 && cost <= .04 * town.Apprentices);
            long due = town.FarmLapse!.Value;
            town.Labor = 0;
            town.RenewFarming(due - 1);
            Assert.Equal(due, town.FarmLapse);
            Assert.Equal(3, town.LoseFarming(due));
            Assert.Equal(.2 - cost, town.Reserve);
            Assert.Equal(due + years, town.FarmLapse);
            town.CurrentLevel = 3;
            Assert.Equal(2, town.LoseFarming(due + years));
            Assert.Equal(.2 - cost, town.Reserve);
            Assert.Null(town.FarmLapse);
        }

        [Fact]
        public void ReviewsStopAtTheFarmLapseThenTheRebuildingAttempt()
        {
            var session = SolarFixture.Create(20043, PlanetsSession.OriginalModel);
            var world = session.World;
            const long digital = 1_312_009_989;
            Assert.Null(world.NextCivilizationReviewYear);
            session.AdvanceTo(digital - 1);
            Assert.Null(world.NextCivilizationReviewYear); // Active research.
            Assert.Equal(0, session.Snapshot().WorkingDigitalLinks);
            session.AdvanceTo(digital);
            Assert.Equal((694, 695), Assert.Single(world.FoodWeb!.WorkingDigitalPairs()));
            // Five pairs carry messages, two have both backups.
            session.AdvanceTo(digital + 31);
            var snapshot = session.Snapshot();
            Assert.Equal(9, snapshot.CurrentLevel);
            Assert.Equal(5, snapshot.WorkingDigitalLinks);
            Assert.Equal(4, snapshot.Settlements.Count(site => site.PlanetaryLinkReady));
            session.AdvanceTo(digital + 33);
            Assert.Equal(6, session.Snapshot().Settlements.Count(site => site.CurrentLevel == 10));

            // Three pairs survive. Two can maintain backups but can no longer coordinate.
            session.AdvanceTo(digital + 241);
            Assert.Equal(3, session.Snapshot().WorkingDigitalLinks);
            Assert.Equal(new[] { 649, 691, 697, 739 }, session.Snapshot().Settlements
                .Where(site => site.CoordinatedLinks == 1 && site.CoordinatedReach == 1 && site.CurrentLevel == 9)
                .Select(site => site.Region).OrderBy(region => region));
            session.AdvanceTo(digital + 454);
            Assert.Equal(2, session.Snapshot().WorkingDigitalLinks);
            Assert.Equal(9, session.Snapshot().CurrentLevel);
            session.AdvanceTo(digital + 455);
            Assert.Equal(9, session.Snapshot().CurrentLevel);
            Assert.Equal((449, 450), Assert.Single(world.FoodWeb!.WorkingDigitalPairs()));
            session.AdvanceTo(digital + 670);
            Assert.Null(world.NextCivilizationReviewYear); // The last pair is still working.
            session.AdvanceTo(digital + 671);
            Assert.Equal(digital + 3_085, world.NextCivilizationReviewYear);
            session.AdvanceTo(digital + 3_085);
            Assert.Equal(digital + 5_940, world.NextCivilizationReviewYear);
            Assert.Equal(digital + 6_040, world.NextCivilizationYear);
            session.AdvanceTo(digital + 5_940);
            Assert.Equal(2, session.Snapshot().CurrentLevel);
            Assert.Equal(digital + 6_040, world.NextCivilizationReviewYear);
            session.AdvanceTo(digital + 6_040);
            Assert.Null(world.NextCivilizationReviewYear);
            Assert.Equal(digital + 6_140, world.NextCivilizationYear);

            // Replanting restores a real, staffed network under a new administration.
            session.AdvanceTo(digital + 6_711);
            Assert.Equal(4, session.Snapshot().WorkingDigitalLinks);
            session.AdvanceTo(digital + 7_711);
            Assert.Equal(4, session.Snapshot().WorkingDigitalLinks);
            Assert.Contains(world.FoodWeb!.Societies!.Settlements, site =>
                site.RenewalSurplus > 0 && site.FarmLapse > session.AgeYears &&
                site.Industry.LastMessageYear == session.AgeYears);
        }

        [Fact]
        public void ALostCropPreventsTheDemonstrationAndClosesTheAttempt()
        {
            var session = PlanetsSession.Create("solar-earth", 20003);
            session.AdvanceTo(1_151_000_000);
            var web = session.World.FoodWeb!;
            var site = Assert.Single(web.Societies!.Settlements);
            web.Shore!.Plants.Population.Stock[site.Region] = 0;
            session.AdvanceTo(1_151_001_000);
            Assert.False(site.RepeatToolDue);
            Assert.Equal(0, site.TrainedHelpers);
            Assert.Equal(1, site.WorkingToolUses);
            Assert.Equal(0, site.CurrentLevel);
            Assert.Equal(-1, web.FirstToolUseYear);
            Assert.Equal(long.MaxValue, session.World.NextCivilizationYear);
        }
    }
}
