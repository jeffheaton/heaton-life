using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public sealed class PlanetsSettlementFoodTests
    {
        [Fact]
        public void IndustryAcceleratesGrowthAndCrowdingStabilizesIt()
        {
            static double Grow(int level) => PlanetsFoodWeb.ProjectResidents(100_000, 10_000_000, level, 100);
            Assert.True(Grow(2) < Grow(3) && Grow(3) < Grow(6) && Grow(6) < Grow(7));
            Assert.True(Grow(7) > Grow(8) && Grow(8) > Grow(9));
            Assert.Equal(Grow(9), Grow(10));
            Assert.Equal(10_000_000, PlanetsFoodWeb.ProjectResidents(100_000, 10_000_000, 9, 1_000_000), 6);
            Assert.Equal(22_180.17549129514, PlanetsFoodWeb.ProjectResidents(100_000, 10_000, 9, 100), 6);
            Assert.Equal(10_000, PlanetsFoodWeb.ProjectResidents(10_000, 10_000, 9, 100));
        }

        [Fact]
        public void ProductiveAreaDependsOnSharedSurplusAndPower()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var web = session.World.FoodWeb!;
            var site = web.Societies!.Settlements.First(t => t.CurrentLevel == 9 && web.DepthAt(t.Region) == 0);
            double baseline = web.RegionInhabitants(site);
            var totals = new System.Collections.Generic.Dictionary<int, double>();
            web.SumFarmOutputs(totals);
            Assert.Equal(baseline, web.LocalCapacity(site, baseline, totals));
            // A surveyed settlement can use its local growing conditions immediately.
            Assert.InRange(web.Diversity!.Moisture[site.Region], double.Epsilon, 1);
            Assert.InRange(web.Diversity.Warmth[site.Region], double.Epsilon, 1);
            double founder = .0001 / web.RegionCount;
            site.ManagedHarvest = .15 * site.Stock;
            web.SumFarmOutputs(totals);
            Assert.Equal(0, web.LocalCapacity(site, 0, totals));
            // A surplus of 0.10 founder stock works half the suitable land. A second
            // identical farm brings the total to two thirds, leaving each one third.
            site.ManagedHarvest = .15 * site.Stock + .10 * founder;
            web.SumFarmOutputs(totals);
            double single = web.LocalCapacity(site, 0, totals);
            Assert.True(single > 0);
            totals[site.Region] *= 2;
            Assert.Equal(single * 2 / 3, web.LocalCapacity(site, 0, totals), 6);
            // Nine times the surplus works 90% of the land, with the same yield per acre.
            site.ManagedHarvest = .15 * site.Stock + .90 * founder;
            web.SumFarmOutputs(totals);
            Assert.Equal(single * 1.8, web.LocalCapacity(site, 0, totals), 6);
            site.ManagedHarvest = .15 * site.Stock + .10 * founder;
            site.Industry.TripStormGrid(site.CurrentLevel, .05, session.OpeningYear);
            web.SumFarmOutputs(totals);
            Assert.Equal(single * 140 / 450, web.LocalCapacity(site, 0, totals), 6);
            site.TrainedHelpers = 0;
            web.SumFarmOutputs(totals);
            Assert.Equal(baseline, web.LocalCapacity(site, baseline, totals));
        }

        [Fact]
        public void AquaticFarmsKeepTheirYieldWithoutLandPlants()
        {
            var web = PlanetsSession.Create("earth-modern", 58104).World.FoodWeb!;
            int i = Enumerable.Range(0, web.RegionCount).First(i => web.DepthAt(i) > 0);
            var site = web.Societies!.Add(web.RegionCount + i, i, 12345, "Fish");
            site.CurrentLevel = 3;
            site.Stock = site.TrainedHelpers = .0001 / web.RegionCount;
            site.ProductiveHarvests = 2;
            site.ManagedHarvest = site.Stock;
            var totals = new System.Collections.Generic.Dictionary<int, double>();
            web.SumFarmOutputs(totals);
            double full = web.LocalCapacity(site, 0, totals);
            Assert.True(full > 0);
            // Surplus of 0.05 founder stock works half the aquatic farm.
            site.ManagedHarvest = .20 * site.Stock;
            web.SumFarmOutputs(totals);
            Assert.Equal(full / 2, web.LocalCapacity(site, 0, totals), 6);
        }

        [Fact]
        public void LandFarmsNeedLightMoistureAndLivingPlants()
        {
            var web = PlanetsSession.Create("earth-modern", 58104).World.FoodWeb!;
            var site = web.Societies!.Settlements.First(t => t.CurrentLevel == 9 && web.DepthAt(t.Region) == 0);
            int i = site.Region;
            double founder = .0001 / web.RegionCount;
            web.Diversity!.Moisture[i] = web.Diversity.Warmth[i] = 1;
            web.Shore!.Plants.Population.Stock[i] = founder;
            site.ManagedHarvest = .15 * site.Stock + founder;
            var totals = new System.Collections.Generic.Dictionary<int, double>();
            web.SumFarmOutputs(totals);
            double prime = web.LocalCapacity(site, 0, totals);
            Assert.True(prime > 0);
            web.Diversity.Moisture[i] = .5;
            web.Diversity.Warmth[i] = .75;
            Assert.Equal(prime * .375, web.LocalCapacity(site, 0, totals), 6);
            web.Shore.Plants.Population.Stock[i] = 0;
            site.Nursery = .5 * founder;
            site.ManagedCrop = true;
            Assert.Equal(prime * .1875, web.LocalCapacity(site, 0, totals), 6);
            site.ManagedCrop = false;
            Assert.Equal(123, web.LocalCapacity(site, 123, totals));
            web.Shore.Plants.Population.Stock[i] = founder;
            web.Diversity.Moisture[i] = 0;
            Assert.Equal(123, web.LocalCapacity(site, 123, totals));
        }

        [Theory]
        [InlineData(false)]
        [InlineData(true)]
        public void ResidentCountsAndFoodAtFourTimeScalesMatchTheSharedVector(bool removeWater)
        {
            using var fixture = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(),
                "planets", "settlement-livelihood", "params.json")));
            var data = fixture.RootElement;
            var world = PlanetsSession.Create(data.GetProperty("starter").GetString()!, data.GetProperty("seed").GetInt32());
            long start = data.GetProperty("opening_year").GetInt64();
            int region = data.GetProperty("region").GetInt32(), species = data.GetProperty("species_id").GetInt32();
            string prefix = removeWater ? "changed_" : "control_";
            if (removeWater) world.AdjustWater(data.GetProperty("water_change_percent").GetInt32());
            foreach (var expected in data.GetProperty("observations").EnumerateArray())
            {
                world.AdvanceTo(start + expected.GetProperty("elapsed_years").GetInt64());
                var snapshot = world.Snapshot();
                var settlement = world.InspectRegion(region).Settlements.Single(s => s.SpeciesId == species);
                Assert.Equal(expected.GetProperty(prefix + "residents").GetInt64(), settlement.Inhabitants);
                Assert.Equal(expected.GetProperty(prefix + "food").GetDouble(), settlement.FoodInventory, 12);
                Assert.Equal(expected.GetProperty(prefix + "population").GetInt64(), snapshot.IntelligentPopulation);
                Assert.Equal(snapshot.IntelligentPopulation, snapshot.Populations.Where(p => p.Intelligent).Sum(p => p.Individuals));
                Assert.Equal(snapshot.IntelligentPopulation, world.World.BiosphereHistory.Last().IntelligentPopulation);
            }
        }

        [Fact]
        public void ThousandAnnualAdvancesAndOneJumpAgreeIncludingTheReopenedHistory()
        {
            var direct = PlanetStarters.Open("earth-modern");
            var stepped = PlanetStarters.Open("earth-modern");
            long start = direct.OpeningYear;
            direct.AdjustWater(-25);
            stepped.AdjustWater(-25);
            direct.AdvanceTo(start + 1000);
            for (long elapsed = 1; elapsed <= 1000; elapsed++)
                stepped.AdvanceTo(start + elapsed);
            using var save = new MemoryStream();
            stepped.Save(save);
            save.Position = 0;
            var restored = PlanetsSession.Load(save);
            void Compare(PlanetsSession other)
            {
                var left = direct.Snapshot();
                var right = other.Snapshot();
                Assert.Equal(left.IntelligentPopulation, right.IntelligentPopulation);
                Assert.Equal(left.Settlements.Select(s => (s.Region, s.SpeciesId, s.FoodInventory, s.Inhabitants)),
                             right.Settlements.Select(s => (s.Region, s.SpeciesId, s.FoodInventory, s.Inhabitants)));
                Assert.Equal(direct.World.BiosphereHistory.ToArray(), other.World.BiosphereHistory.ToArray());
            }
            Compare(stepped);
            Compare(restored);
            Assert.Equal(new long[] { 0, 1, 10, 100, 1000 }, restored.World.BiosphereHistory.Select(s => s.Year - start));
            direct.AdvanceTo(start + 1_000_000);
            restored.AdvanceTo(start + 23_456);
            restored.AdvanceTo(start + 1_000_000);
            Compare(restored);
        }

        [Fact]
        public void FoodGiftReachesResidentsAndRetainsTheWorkshopTradingStock()
        {
            var gift = PlanetStarters.Open("earth-modern");
            var control = PlanetStarters.Open("earth-modern");
            long start = gift.OpeningYear;
            gift.AdvanceTo(start + 10);
            control.AdvanceTo(start + 10);
            var original = gift.Snapshot().Settlements.First(s => s.FoodInventory < .95 && s.Inhabitants > 1000);
            var recipient = gift.World.FoodWeb!.Societies!.Settlements.Single(s => s.Region == original.Region && s.SpeciesId == original.SpeciesId);
            double warehouse = recipient.Industry.FoodInventory;
            var receipt = gift.GiveSettlementSupplies(original.SpeciesId, original.Region, "food", 40);
            Assert.Equal(original.FoodInventory, receipt.Before);
            Assert.True(receipt.After > receipt.Before);
            Assert.Equal(warehouse, recipient.Industry.FoodInventory);
            gift.AdvanceTo(start + 11);
            control.AdvanceTo(start + 11);
            PlanetsSettlementSnapshot Observe(PlanetsSession session) =>
                session.InspectRegion(original.Region).Settlements.Single(s => s.SpeciesId == original.SpeciesId);
            Assert.True(Observe(gift).FoodInventory > Observe(control).FoodInventory);
            Assert.True(Observe(gift).Inhabitants > Observe(control).Inhabitants);
            var comparison = control.World.FoodWeb!.Societies!.Settlements.Single(s =>
                s.Region == original.Region && s.SpeciesId == original.SpeciesId);
            Assert.Equal(comparison.Industry.FoodInventory, recipient.Industry.FoodInventory);
            Assert.True(recipient.Industry.FoodInventory <= warehouse);
            using var save = new MemoryStream();
            gift.Save(save);
            save.Position = 0;
            Assert.Equal(Observe(gift).Inhabitants, Observe(PlanetsSession.Load(save)).Inhabitants);
        }

        [Fact]
        public void MigratedUnavailableRecipientsAreExplicitAndInvalidGiftAmountsAreRejected()
        {
            var world = PlanetStarters.Open("earth-modern");
            var site = world.Snapshot().Settlements.First(s => s.Inhabitants > 0 && s.FoodInventory < 1);
            world.GiveSettlementSupplies(site.SpeciesId, site.Region, "food", 1);
            using var save = new MemoryStream();
            world.Save(save);
            var recipe = JsonNode.Parse(save.ToArray())!;
            var action = recipe["actions"]![0]!;
            action["species_id"] = int.MaxValue;
            PlanetsSession Load() => PlanetsSession.Load(new MemoryStream(Encoding.UTF8.GetBytes(recipe.ToJsonString())));
            Assert.Throws<InvalidOperationException>(() => Load());
            recipe["model"] = "planets-coastal/3";
            var loaded = Load();
            Assert.Equal("planets-coastal/3", loaded.UpgradedFromModel);
            Assert.NotNull(Assert.Single(loaded.Actions).UnavailableReason);
            Assert.NotNull(Assert.Single(loaded.ReplayTo(loaded.AgeYears).Actions).UnavailableReason);
            using var migrated = new MemoryStream();
            loaded.Save(migrated);
            migrated.Position = 0;
            var reopened = PlanetsSession.Load(migrated);
            Assert.Equal(loaded.Actions[0].UnavailableReason, Assert.Single(reopened.Actions).UnavailableReason);
            action["percent"] = -1;
            Assert.Throws<InvalidDataException>(() => Load());
        }
    }
}
