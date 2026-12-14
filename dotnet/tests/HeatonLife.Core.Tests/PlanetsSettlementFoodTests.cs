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
