using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsPlayerAdjustmentTests
    {
        [Fact]
        public void CustomStarLightMatchesEveryRegionExactly()
        {
            using var file = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(), "planets", "surface-light", "params.json")));
            var data = file.RootElement;
            int seed = data.GetProperty("seed").GetInt32();
            var config = new PlanetConfig(seed: seed, stellarMassSolar: data.GetProperty("stellar_mass_solar").GetDouble());
            var session = PlanetsSession.Create(config, seed);
            session.AdvanceTo(data.GetProperty("year").GetInt64());
            Assert.Equal(data.GetProperty("clear_light").EnumerateArray().Select(x => x.GetDouble()), session.ObserveSurface().light);
            session.AdjustSunlight(data.GetProperty("adjust_percent").GetInt32());
            session.TriggerDisaster("explosive_eruption", data.GetProperty("eruption_region").GetInt32());
            session.TriggerAsteroidImpact(data.GetProperty("impact_region").GetInt32());
            Assert.Equal(data.GetProperty("obscured_light").EnumerateArray().Select(x => x.GetDouble()), session.ObserveSurface().light);
        }

        [Fact]
        public void ClimateAndGiftsMatchSharedReferenceAcrossReplayAndExpiry()
        {
            using var file = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(), "planets", "player-adjustments", "params.json")));
            var data = file.RootElement;
            int region = data.GetProperty("target_region").GetInt32();
            int species = data.GetProperty("target_species").GetInt32();
            var w = PlanetsSession.Create(data.GetProperty("starter").GetString()!, data.GetProperty("seed").GetInt32());
            void Check(PlanetsSession history, int step)
            {
                var expected = data.GetProperty("checkpoints")[step];
                var site = history.InspectRegion(region).Settlements.Single(x => x.SpeciesId == species);
                Assert.Equal(expected.GetProperty("year").GetInt64(), history.AgeYears);
                Assert.Equal(expected.GetProperty("sunlight").GetDouble(), history.SunlightMultiplier, 12);
                Assert.Equal(expected.GetProperty("water").GetDouble(), history.SurfaceWaterInventory, 12);
                Assert.Equal(expected.GetProperty("temperature").GetDouble(), history.World.ClimateHistory.Last().MeanTemperatureK, 9);
                Assert.Equal(expected.GetProperty("wet_regions").GetInt32(), history.ObserveSurface().water_depth_km.Count(v => v > 0));
                Assert.Equal(expected.GetProperty("food").GetDouble(), site.FoodInventory, 12);
                Assert.Equal(expected.GetProperty("ore").GetDouble(), site.OreInventory, 12);
                Assert.Equal(expected.GetProperty("spare_parts").GetDouble(), site.SpareParts, 12);
            }
            Check(w, 0);
            var neighbors = w.Snapshot().Settlements.Where(s => s.SpeciesId == species && s.Region != region).ToArray();
            var preview = w.PreviewWater(-20);
            Assert.Equal(data.GetProperty("checkpoints")[0].GetProperty("wet_regions").GetInt32()
                - data.GetProperty("checkpoints")[1].GetProperty("wet_regions").GetInt32(), preview.ExposedRegions);
            Assert.Equal(0, preview.FloodedRegions);
            foreach (var item in data.GetProperty("actions").EnumerateArray())
            {
                string kind = item.GetProperty("kind").GetString()!;
                int percent = item.GetProperty("percent").GetInt32();
                var receipt = kind switch
                {
                    "adjust_water" => w.AdjustWater(percent),
                    "adjust_sunlight" => w.AdjustSunlight(percent, item.TryGetProperty("duration_years", out var duration) ? duration.GetInt64() : 0),
                    _ => w.GiveSettlementSupplies(species, region, kind.Substring(5), percent, data.GetProperty("recipient_name").GetString())
                };
                Assert.Equal(item.GetProperty("before").GetDouble(), receipt.Before, 12);
                Assert.Equal(item.GetProperty("after").GetDouble(), receipt.After, 12);
            }
            Check(w, 1);
            var otherSites = w.Snapshot().Settlements.Where(s => s.SpeciesId == species && s.Region != region).ToArray();
            Assert.Equal(neighbors.Select(s => (s.Region, s.FoodInventory, s.OreInventory, s.SpareParts)),
                         otherSites.Select(s => (s.Region, s.FoodInventory, s.OreInventory, s.SpareParts)));
            using var save = new MemoryStream();
            w.Save(save);
            save.Position = 0;
            using var recipe = JsonDocument.Parse(save);
            Assert.Equal(PlanetsSession.AdjustmentSaveFormat, recipe.RootElement.GetProperty("format").GetString());
            save.Position = 0;
            var reopened = PlanetsSession.Load(save);
            Check(reopened, 1);
            Check(reopened.ReplayTo(w.OpeningYear, includeActionsAtYear: false), 0);
            w.AdvanceTo(w.OpeningYear + 5);
            while (reopened.AgeYears < w.AgeYears) reopened.AdvanceTo(reopened.AgeYears + 1);
            Check(w, 2);
            Check(reopened, 2);
            var restoration = Assert.Single(reopened.World.SunlightRestorations);
            Assert.Equal(w.OpeningYear + 5, restoration.Year);
            Assert.Equal(1.1, restoration.After);
            Assert.Empty(w.World.GiftFollowUps);
            w.AdvanceTo(w.OpeningYear + 1_000_000);
            reopened.AdvanceTo(w.AgeYears);
            Assert.Equal(3, w.World.GiftFollowUps.Count);
            for (int i = 0; i < 3; i++)
            {
                var follow = w.World.GiftFollowUps[i];
                var other = reopened.World.GiftFollowUps[i];
                Assert.Equal(reopened.AgeYears, follow.Year);
                Assert.Equal(w.Actions[i + 3], follow.Gift);
                Assert.Equal(follow.Gift.RecipientName, other.Gift.RecipientName);
                Assert.Equal((follow.Inhabited, follow.Region, follow.Remaining, follow.PowerConsumed),
                    (other.Inhabited, other.Region, other.Remaining, other.PowerConsumed));
            }
        }

        [Fact]
        public void CapValidationAndSupersessionLeaveTheLedgerConsistent()
        {
            var w = PlanetsSession.Create("earth-modern", 23);
            var site = w.Snapshot().Settlements.First(s => s.Inhabitants > 0 && s.OreInventory < 1);
            var fill = w.GiveSettlementSupplies(site.SpeciesId, site.Region, "ore", 100);
            Assert.Equal(1, fill.After);
            Assert.Throws<InvalidOperationException>(() => w.GiveSettlementSupplies(site.SpeciesId, site.Region, "ore", 1));
            Assert.Throws<InvalidOperationException>(() => w.GiveSettlementSupplies(int.MaxValue, site.Region, "food", 1));
            Assert.Throws<ArgumentOutOfRangeException>(() => w.AdjustSunlight(-100));
            Assert.Throws<ArgumentOutOfRangeException>(() => w.AdjustWater(0));
            Assert.Single(w.Actions);
            w.AdjustSunlight(10);
            w.AdjustSunlight(-50, 3);
            w.AdvanceTo(w.AgeYears + 1);
            double midway = w.SunlightMultiplier;
            w.AdjustSunlight(10, 5);
            w.AdvanceTo(w.AgeYears + 3);
            Assert.Empty(w.World.SunlightRestorations);
            Assert.Equal(midway * 1.1, w.SunlightMultiplier);
            w.AdvanceTo(w.AgeYears + 1_000_000);
            Assert.Equal(1.1, w.SunlightMultiplier);
            Assert.Equal(w.OpeningYear + 6, Assert.Single(w.World.SunlightRestorations).Year);
        }

        [Fact]
        public void WaterCanBeRemovedAndReturnedToDryLandWithoutChangingTheStarter()
        {
            var w = PlanetsSession.Create("solar-earth", 20005);
            w.AdvanceTo(120_000_000);
            w.AdjustWater(-100);
            Assert.All(w.ObserveSurface().water_depth_km, depth => Assert.Equal(0, depth));
            w.AdvanceTo(125_000_000);
            Assert.Equal(0, w.SurfaceWaterInventory);
            var preview = w.PreviewWater(50);
            Assert.Equal(.05, preview.InventoryAfter);
            Assert.True(preview.FloodedRegions > 0);
            w.AdjustWater(50);
            Assert.Equal(preview.FloodedRegions, w.ObserveSurface().water_depth_km.Count(d => d > 0));
            w.AdvanceTo(130_000_000);
            var split = w.ReplayTo(125_000_000);
            split.AdvanceTo(127_000_000);
            split.AdvanceTo(w.AgeYears);
            Assert.Equal(w.SurfaceWaterInventory, split.SurfaceWaterInventory);
            Assert.Equal(w.ObserveSurface().water_depth_km, split.ObserveSurface().water_depth_km);
            Assert.Empty(w.RestartFromFormation().Actions);
        }
    }
}
