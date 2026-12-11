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
    public class PlanetsCivilWaterTests
    {
        [Theory]
        [InlineData(false)]
        [InlineData(true)]
        public void SameCivSuppliesMeasuredDrinkingWaterThenStopsWhenTheSourceIsNoLongerNeeded(bool orderedFood)
        {
            using var file = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(), "planets", "civil-water", "params.json")));
            var spec = file.RootElement;
            var world = PlanetsSession.Create(spec.GetProperty("starter").GetString()!, spec.GetProperty("seed").GetInt32());
            var web = world.World.FoodWeb!;
            var culture = web.Societies!;
            int region = spec.GetProperty("region").GetInt32(), species = spec.GetProperty("species_id").GetInt32();
            long opening = world.OpeningYear;
            world.TriggerDisaster("megadrought", region);
            if (orderedFood) world.ApplyExchange("open_trade_route", spec.GetProperty("food_supplier").GetInt32(), region, species, species, "food");
            var actions = world.Actions.ToArray();
            var trace = new List<PlanetsCivilWaterTransfer>();
            culture.CivilWaterTransferred += r => { if (r.ToRegion == region) trace.Add(r); };
            foreach (var row in spec.GetProperty("observations").EnumerateArray())
            {
                world.AdvanceTo(opening + row.GetProperty("year").GetInt32());
                Assert.Equal(row.GetProperty(orderedFood ? "food_route_residents" : "drought_residents").GetInt64(),
                    world.InspectRegion(region).IntelligentPopulation);
                int year = row.GetProperty("year").GetInt32();
                if (year == 1 || year == 2) Assert.Equal(year == 1, world.IsDrinkingWaterShort(region));
                var site = Assert.Single(world.InspectRegion(region).Settlements);
                Assert.Equal(site.FoodInventory < .55 - 1e-12, site.FoodShort);
                Assert.Equal(0, web.DivertedWaterAt(region)); // Drinking supplies do not irrigate fields.
            }
            var expected = spec.GetProperty("flows").EnumerateArray().ToArray();
            Assert.Equal(expected.Length, trace.Count);
            for (int i = 0; i < expected.Length; i++)
            {
                var e = expected[i]; var r = trace[i];
                Assert.Equal(opening + e.GetProperty("year").GetInt64(), r.Year);
                Assert.Equal(opening + spec.GetProperty("first_need").GetInt64(), r.FirstNeedYear);
                Assert.Equal(e.GetProperty("from_region").GetInt32(), r.FromRegion);
                Assert.Equal(region, r.ToRegion);
                Assert.Equal(e.GetProperty("civilization_id").GetInt32(), r.CivilizationId);
                Assert.Equal(species, r.FromSpeciesId);
                Assert.Equal(species, r.ToSpeciesId);
                Assert.Equal(e.GetProperty("amount").GetDouble(), r.Amount, 12);
                Assert.Equal(e.GetProperty("active").GetBoolean(), r.Active);
                Assert.Equal(e.GetProperty("source_before").GetDouble(), r.SourceBefore, 12);
                Assert.Equal(e.GetProperty("source_after").GetDouble(), r.SourceAfter, 12);
                Assert.Equal(e.GetProperty("target_before").GetDouble(), r.TargetBefore, 12);
                Assert.Equal(e.GetProperty("target_after").GetDouble(), r.TargetAfter, 12);
                Assert.Equal(r.SourceBefore - r.SourceAfter, r.TargetAfter - r.TargetBefore, 12);
                if (r.Active) Assert.True(r.SourceAfter >= .40 - 1e-12 && r.TargetAfter <= .40 + 1e-12);
            }
            Assert.Equal(actions, world.Actions.ToArray());
            var mid = world.ReplayTo(opening + 3);
            using var save = new MemoryStream();
            mid.Save(save);
            save.Position = 0;
            var reopened = PlanetsSession.Load(save);
            var migrated = PlanetsSession.Load(new MemoryStream(Encoding.UTF8.GetBytes(
                Encoding.UTF8.GetString(save.ToArray()).Replace(PlanetsSession.Model, "planets-coastal/6"))));
            Assert.Equal("planets-coastal/6", migrated.UpgradedFromModel);
            foreach (var other in new[] { reopened, migrated })
            {
                var next = new List<PlanetsCivilWaterTransfer>();
                other.World.FoodWeb!.Societies!.CivilWaterTransferred += r => { if (r.ToRegion == region) next.Add(r); };
                for (long y = other.AgeYears + 1; y <= world.AgeYears; y++) other.AdvanceTo(y);
                Assert.Equal(trace.Where(r => r.Year > opening + 3), next);
                Assert.Equal(world.Snapshot().IntelligentPopulation, other.Snapshot().IntelligentPopulation);
                Assert.Equal(culture.CivilWaterTransfers.ToArray(), other.World.FoodWeb.Societies.CivilWaterTransfers.ToArray());
            }
        }

        [Fact]
        public void WaterCanBeArrangedAtQuietCensusWithoutAPlayerActionOrIrrigatingCrops()
        {
            var world = PlanetStarters.Open("earth-modern");
            var web = world.World.FoodWeb!;
            var trace = new List<PlanetsCivilWaterTransfer>();
            web.Societies!.CivilWaterTransferred += trace.Add;
            world.AdvanceTo(world.OpeningYear + 1);
            Assert.Empty(trace);
            world.AdvanceTo(world.OpeningYear + 10);
            Assert.Contains(trace, d => d.Active && d.Year == world.OpeningYear + 10 && d.FirstNeedYear == world.OpeningYear + 1);
            Assert.Empty(world.Actions);
            Assert.Empty(world.World.DisasterHistory);
            foreach (var r in trace)
            {
                Assert.Equal(0, web.DivertedWaterAt(r.FromRegion));
                Assert.Equal(0, web.DivertedWaterAt(r.ToRegion));
            }
        }

        [Fact]
        public void ACapableForeignNeighborDoesNotOverrideIncapableDomesticNeighbors()
        {
            var world = PlanetStarters.Open("earth-modern");
            var culture = world.World.FoodWeb!.Societies!;
            foreach (var s in culture.Settlements)
                if (s.Region == 5537 || s.Region == 5666) s.CurrentLevel = 2;
            world.TriggerDisaster("megadrought", 5665);
            world.AdvanceTo(world.OpeningYear + 3);
            Assert.DoesNotContain(culture.CivilWaterTransfers, r => r.ToRegion == 5665);
            Assert.Contains(culture.DroughtSurvival, r => r.Region == 5665 && r.Year == world.OpeningYear + 3 && r.WaterDeaths > 0);
        }

        [Fact]
        public void ManualRightsArePaidFirstAndTwoCivilRequestsCannotSpendTheSameWater()
        {
            var starter = PlanetStarters.All.Single(s => s.Id == "earth-modern");
            var config = starter.Config;
            var people = config.opening!.species!.Single(s => s.name == "Humans");
            people.society_names = new[] { "Coastal farms" };
            people.regional_society_populations = null;
            people.regional_societies = people.regional_societies!.Select(i => i == 0 ? 0 : 1).ToArray();
            var world = PlanetsSession.Create(config, starter.Seed);
            var web = world.World.FoodWeb!;
            var culture = web.Societies!;
            foreach (var s in culture.Settlements)
                if (s.Region != 5664 && s.Region != 5665 && s.Region != 5666) s.CurrentLevel = 2;
            world.TriggerDisaster("megadrought", 5664);
            world.TriggerDisaster("megadrought", 5666);
            world.ApplyExchange("divert_freshwater", 5537, 5665, percent: 25);
            world.AdvanceTo(world.OpeningYear + 2);
            var flows = culture.CivilWaterTransfers.Where(r => r.Active && r.FromRegion == 5665).ToArray();
            Assert.Equal(new[] { 5664, 5666 }, flows.Select(r => r.ToRegion).ToArray());
            Assert.Equal(flows[0].SourceAfter, flows[1].SourceBefore, 12);
            Assert.Equal(.4, flows[1].SourceAfter, 12);
            Assert.Equal(flows[0].SourceBefore - .4, flows.Sum(r => r.Amount), 12);
            var manual = Assert.Single(world.World.Exchanges);
            Assert.Equal(manual.Amount, web.DivertedWaterAt(5665), 12);
            Assert.Equal(-manual.Amount, web.DivertedWaterAt(5537), 12);
            Assert.Equal(-flows.Sum(r => r.Amount), web.CivilDrinkingWaterAt(5665), 12);
            Assert.All(flows, flow => Assert.True(flow.FromRegion != flow.ToRegion && flow.TargetAfter <= .4 + 1e-12));
        }
    }
}
