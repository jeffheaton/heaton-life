using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsGranaryTests
    {
        [Fact]
        public void LocalGranaryNeedsTwoSuccessorPayrollsThenCanFundScience()
        {
            var shop = new PlanetsIndustry();
            var crew = new PlanetsWorkshopCrew(1.5, .8, .75, .22, .02, true);
            double lot = .25 * .15 * .2, work = .5 * lot + .003 / crew.Learning;
            int[] levels = { 3, 3, 4, 5, 5, 5, 6 };
            for (int year = 1; year <= levels.Length; year++)
            {
                double issued = shop.Records?.IssueRations(1) ?? 0;
                if (shop.Records != null)
                {
                    Assert.Equal(.8 * lot * 2, issued, 12);
                    Assert.Equal(0, shop.Records.IssueRations(1));
                }
                shop.Produce(.2, .15, .55, .8, 12, 1, year, crew: crew);
                double food = shop.FoodInventory, ore = shop.OreInventory, labor = shop.AvailableFittingLabor;
                shop.StockGranary(crew, 2, .15, issued);
                var records = Assert.IsType<PlanetsRecordkeeping>(shop.Records);
                Assert.Equal(year, records.GranaryLessons);
                Assert.Equal(lot * 2, records.StoredRations, 12);
                Assert.Equal(lot + .25 * work, food - shop.FoodInventory, 12);
                Assert.Equal(.1 * lot, ore - shop.OreInventory, 12);
                Assert.Equal(work, labor - shop.AvailableFittingLabor, 12);
                Assert.False(records.HasReaders);
                Assert.Equal(0, records.Lessons);
                Assert.Equal(issued, records.IssuedRations);
                Assert.Equal(year >= 3, records.OperatingGranary);
                Assert.Equal(levels[year - 1], shop.Finish());
                Assert.False(records.HasTradition);
                Assert.Equal(0, shop.RecordedTrades);
                Assert.Equal(0, shop.PhysicalTrades);
                Assert.Equal(year >= 5 ? 1 : 0, shop.Experiments);
                Assert.Equal(year <= 5 ? 0 : year - 5, shop.ConfirmedPredictions);
            }
            Assert.Equal(.001, shop.Records!.IssueRations(.001));
            Assert.Equal(0, shop.Records.IssueRations(1));
            shop.Idle();
            Assert.False(shop.Records.HasReaders);
            Assert.False(shop.Records.OperatingGranary);
            Assert.Equal(0, shop.Records.StoredRations);
            Assert.Equal(0, shop.ResearchLabor);
        }

        private static PlanetsIndustry ClassicalTown(double lastWork = .2)
        {
            var shop = new PlanetsIndustry();
            var crew = new PlanetsWorkshopCrew(1.5, .8, .75, .22, .02, true);
            for (int year = 1; year <= 4; year++)
            {
                double issued = shop.Records?.IssueRations(1) ?? 0;
                shop.Produce(year < 4 ? .2 : lastWork, .15, .55, .8, 12, 1, year, crew: crew);
                shop.StockGranary(crew, 2, .15, issued);
            }
            Assert.Equal(5, shop.Finish());
            Assert.True(shop.PublicWorks >= .012);
            Assert.Equal(0, shop.Experiments);
            Assert.Equal(0, shop.ResearchLabor);
            return shop;
        }

        [Fact]
        public void ThresholdIsCheckedBeforeWearAndTwoPredictionsMustBeAccurate()
        {
            // Exactly 13% of the prior shift went into the first public works.
            var shop = ClassicalTown(.012 / .13);
            Assert.Equal(.012, shop.PublicWorks);
            var crew = new PlanetsWorkshopCrew(1.5, .8, .75, .22, .02, true);
            int[] correct = { 0, 1, 0, 1, 2 };
            for (int year = 5; year <= 9; year++)
            {
                // A different material spoils the second prediction despite a fully paid test.
                shop.Produce(.2, .15, year < 7 ? .1 : .9, .8, 12, 1, year, crew: crew);
                Assert.Equal(1, shop.Experiments);
                Assert.True(shop.ResearchLabor > 0);
                Assert.Equal(year == 7, shop.ExperimentError > .10);
                Assert.Equal(correct[year - 5], shop.ConfirmedPredictions);
                Assert.Equal(year == 9 ? 6 : 5, shop.Finish());
            }
        }

        [Fact]
        public void LocalResearchSurvivesLapsedAccountsAndPaysForEveryReading()
        {
            var shop = ClassicalTown();
            var unpowered = ClassicalTown();
            var crew = new PlanetsWorkshopCrew(1.5, .8, .75, .22, .02, true);
            // Both shops build the same instrument. Only one can pay to run it.
            unpowered.Produce(.2, .15, .55, 0, 12, 1, 5, crew: crew);
            Assert.Equal(0, unpowered.ResearchLabor);
            Assert.Equal(0, unpowered.Experiments);
            double labor = .04 * unpowered.AvailableFittingLabor;
            for (int year = 5; year <= 8; year++)
            {
                shop.Produce(.2, .15, .55, .8, 12, 1, year, crew: crew);
                Assert.False(shop.OperatingAccounts);
                Assert.Equal(0, shop.PhysicalTrades);
                Assert.Equal(labor, shop.ResearchLabor, 12);
                if (year == 5)
                {
                    Assert.Equal(labor, unpowered.AvailableFittingLabor - shop.AvailableFittingLabor, 12);
                    Assert.Equal(.25 * labor, unpowered.FoodInventory - shop.FoodInventory, 12);
                    Assert.Equal(.0001, unpowered.OreInventory - shop.OreInventory, 12);
                }
                Assert.Equal(year % 2 == 0 ? .70 : .35, shop.TestLoad);
                Assert.True(shop.MeasuredOutput > 0);
                Assert.Equal(System.Math.Min(2, year - 5), shop.ConfirmedPredictions);
                Assert.Equal(year < 7 ? 5 : 6, shop.Finish());
            }
            shop.Produce(.2, .15, .55, 0, 12, 1, 9, crew: crew);
            Assert.True(shop.Finish() < 6);
            Assert.Equal(0, shop.Experiments);
            Assert.Equal(0, shop.MeasuredOutput);
            Assert.Equal(0, shop.ResearchLabor);
        }

        [Theory]
        [InlineData(.02, .8, .75, true)]
        [InlineData(.2, 0, .75, true)]
        [InlineData(.2, .8, 0, true)]
        [InlineData(.2, .8, .75, false)]
        public void ResearchNeedsAWorkingInstrumentAndACapableCrew(
            double work, double manipulation, double learning, bool tools)
        {
            var shop = ClassicalTown();
            var crew = new PlanetsWorkshopCrew(1.5, manipulation, learning, .22, .02, tools);
            shop.Produce(work, .15, .55, .8, 12, 1, 5, crew: crew);
            Assert.True(shop.PublicWorks >= .012);
            Assert.Equal(0, shop.Experiments);
            Assert.Equal(0, shop.MeasuredOutput);
            Assert.Equal(0, shop.ResearchLabor);
            Assert.Equal(0, shop.ConfirmedPredictions);
        }

        [Theory]
        [InlineData("meals")]
        [InlineData("ore")]
        public void ResearchCannotSpendExportsWhenLocalStoresRunOut(string missing)
        {
            var shop = ClassicalTown();
            var crew = new PlanetsWorkshopCrew(1.5, .8, .75, .22, .02, true);
            for (int year = 5; year < 25; year++)
            {
                var (food, ore) = missing == "meals" ? (0d, .55) : (.15, 0d);
                shop.Produce(.2, food, ore, .8, 12, 1, year, crew: crew);
                if (shop.Experiments == 0) break;
            }
            Assert.True(shop.PublicWorks >= .012);
            Assert.Equal(2, shop.ConfirmedPredictions);
            Assert.True(shop.Finish() < 6);
            Assert.Equal(0, shop.Experiments);
            Assert.Equal(0, shop.MeasuredOutput);
            Assert.Equal(0, shop.ResearchLabor);
            if (missing == "meals")
            {
                Assert.True(shop.FoodInventory > 0);
                Assert.Equal(0, shop.AvailableFittingLabor);
            }
            else Assert.True(shop.AvailableShopOre < .0001 && shop.OreInventory >= .0001);
        }

        [Theory]
        [InlineData(.22, 0, true, .2, .15, .55)]
        [InlineData(.02, .02, true, .2, .15, .55)]
        [InlineData(.22, .02, false, .2, .15, .55)]
        [InlineData(.22, .02, true, 0, .15, .55)]
        [InlineData(.22, .02, true, .2, 0, .55)]
        [InlineData(.22, .02, true, .2, .15, 0)]
        public void UnfundedOrUnstaffedGranaryHasNoTally(double helpers, double pupils, bool tools,
            double labor, double cargo, double ore)
        {
            var shop = new PlanetsIndustry();
            var crew = new PlanetsWorkshopCrew(1.5, .8, .75, helpers, pupils, tools);
            shop.Produce(labor, cargo, ore, .8, 12, 1, 1, crew: crew);
            var opening = (shop.FoodInventory, shop.OreInventory, shop.AvailableFittingLabor);
            shop.StockGranary(crew, 2, cargo, 0);
            Assert.Equal(opening, (shop.FoodInventory, shop.OreInventory, shop.AvailableFittingLabor));
            Assert.False(shop.Records!.HasNotation);
            Assert.Equal(0, shop.Records.StoredRations);
            Assert.Equal(0, shop.Records.GranaryLessons);
            Assert.Equal(3, shop.Finish());
        }
    }
}
