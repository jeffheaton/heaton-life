using System.IO;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Shared delivery record checks from spec/planets.md.</summary>
    public class PlanetsTradeLedgerTests
    {
        private static JsonElement Case()
        {
            using var file = JsonDocument.Parse(File.ReadAllText(Path.Combine(
                TestPaths.VectorRoot(), "planets", "trade-ledgers", "params.json")));
            return file.RootElement.Clone();
        }

        private static void Prepare(PlanetsIndustry shop, int region, double food, double ore, int year, int seed)
        {
            var crew = new PlanetsWorkshopCrew(1.5, .8, .75, .22, .02, true);
            double issued = shop.Records?.IssueRations(1) ?? 0;
            shop.Produce(.32, food, ore, .8, region, 1, year, seed, 1, crew);
            shop.StockGranary(crew, 1, food, issued);
        }

        [Fact]
        public void GranaryClerksReconcileRealDeliveriesSeparatelyFromResearch()
        {
            var data = Case();
            int seed = data.GetProperty("seed").GetInt32();
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            for (int i = 0; i < data.GetProperty("levels").GetArrayLength(); i++)
            {
                int year = i + 1;
                Prepare(a, 12, .15, .25, year, seed);
                Prepare(b, 13, .13, .90, year, seed);
                double food = a.FoodInventory + b.FoodInventory, ore = a.OreInventory + b.OreInventory;
                double laborA = a.AvailableFittingLabor, laborB = b.AvailableFittingLabor;
                if (year >= data.GetProperty("first_barter").GetInt32()) PlanetsIndustry.Exchange(a, b);
                Assert.Equal(food, a.FoodInventory + b.FoodInventory, 12);
                Assert.Equal(ore, a.OreInventory + b.OreInventory, 12);
                foreach (var (shop, before) in new[] { (a, laborA), (b, laborB) })
                {
                    Assert.Equal(data.GetProperty("levels")[i].GetInt32(), shop.Finish());
                    Assert.Equal(data.GetProperty("physical")[i].GetInt32(), shop.PhysicalTrades);
                    Assert.Equal(data.GetProperty("recorded")[i].GetInt32(), shop.RecordedTrades);
                    Assert.Equal(data.GetProperty("experiments")[i].GetInt32(), shop.Experiments);
                    Assert.Equal(data.GetProperty("research_labor")[i].GetDouble(), shop.ResearchLabor, 12);
                    Assert.Equal(data.GetProperty("predictions")[i].GetInt32(), shop.ConfirmedPredictions);
                    Assert.Equal(data.GetProperty("clerk_labor")[i].GetDouble(), before - shop.AvailableFittingLabor, 12);
                    Assert.Equal(0, shop.Records!.ShortageUses);
                    Assert.Equal(shop.RecordedTrades > 0, shop.Records.HasTradition);
                }
            }
        }

        [Theory]
        [InlineData("earlier date")]
        [InlineData("matching dates")]
        [InlineData("same partner")]
        [InlineData("same goods")]
        [InlineData("first lot")]
        [InlineData("second lot")]
        [InlineData("lesson")]
        [InlineData("labor")]
        public void BarterCanContinueWithoutAVerifiedTrade(string missing)
        {
            var data = Case();
            int seed = data.GetProperty("seed").GetInt32(), first = data.GetProperty("first_barter").GetInt32();
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            // Offset one ledger so both receipts predate the next trade, but disagree.
            int offset = missing == "matching dates" ? 1 : 0;
            for (int year = 1; year <= first; year++)
            {
                Prepare(a, 12, .15, .25, year, seed);
                Prepare(b, 13, .13, .90, year + offset, seed);
            }
            // A freight reservation shrinks one side of a lot without blocking barter.
            PlanetsIndustry.Exchange(a, b, 0, missing == "first lot" ? .026 : 0);
            int next = missing == "earlier date" ? first : first + offset + 1;
            if (missing == "same goods")
            {
                // A bumper crop reverses the direction of both deliveries.
                Prepare(a, 12, .13, .90, next, seed);
                Prepare(b, 13, .45, .25, next, seed);
            }
            else
            {
                Prepare(a, 12, .15, .25, next, seed);
                Prepare(b, missing == "same partner" ? 14 : 13, .13, .90, next, seed);
            }
            if (missing == "lesson" || missing == "labor")
            {
                double remaining = missing == "lesson" ? .0015 : .0045;
                Assert.True(b.PayDesignWork(b.AvailableFittingLabor - remaining, 0));
            }
            double beforeA = a.AvailableFittingLabor, beforeB = b.AvailableFittingLabor;
            PlanetsIndustry.Exchange(a, b, 0, missing == "second lot" ? .040 : 0);
            Assert.Equal(.004, beforeA - a.AvailableFittingLabor, 12);
            Assert.Equal(missing == "lesson" ? .001 : .004, beforeB - b.AvailableFittingLabor, 12);
            foreach (var shop in new[] { a, b })
            {
                Assert.True(shop.Records!.HasReaders);
                Assert.Equal(1, shop.PhysicalTrades);
                Assert.Equal(1, shop.Records.RecordMarks);
                Assert.Equal(0, shop.RecordedTrades);
                Assert.Equal(0, shop.Records.ShortageUses);
                Assert.False(shop.Records.HasTradition);
            }
        }
    }
}
