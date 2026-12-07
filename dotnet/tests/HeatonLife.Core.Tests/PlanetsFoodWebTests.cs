using System.Collections.Generic;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsFoodWebTests
    {
        [Fact]
        public void HuntingAndWorkshopOrdersRespectTheRegionalFoodBudget()
        {
            var path = System.IO.Path.Combine(TestPaths.VectorRoot(), "planets", "mature-sheltered-prey", "params.json");
            using var document = System.Text.Json.JsonDocument.Parse(System.IO.File.ReadAllText(path));
            var example = document.RootElement;
            var world = PlanetStarters.Open(example.GetProperty("starter").GetString()!,
                evolutionSeed: example.GetProperty("seed").GetInt32());
            int fish = example.GetProperty("fish_species_id").GetInt32();
            foreach (var row in example.GetProperty("checks").EnumerateArray())
            {
                world.AdvanceTo(world.OpeningYear + row.GetProperty("elapsed_myr").GetInt64() * 1_000_000);
                int region = row.GetProperty("region").GetInt32();
                var site = world.World.FoodWeb!.Societies!.Settlements.Single(s => s.Region == region && s.SpeciesId == fish);
                Assert.Equal(0, site.CooperativeCatch);
                Assert.Equal(0, site.CooperativeCost);
                Assert.Equal(row.GetProperty("intelligent_population").GetInt64(), world.Snapshot().IntelligentPopulation);
            }

            var batch = example.GetProperty("food_press");
            world.AdvanceTo(world.OpeningYear + batch.GetProperty("elapsed_myr").GetInt64() * 1_000_000);
            var workshop = world.World.FoodWeb!.Societies!.Settlements.Single(s =>
                s.Region == batch.GetProperty("region").GetInt32() && s.SpeciesId == batch.GetProperty("species_id").GetInt32()).FoodPress!;
            Assert.True(workshop.LastPlantMeal > 0 && workshop.LastPreyMeal > 0);

            var cargo = example.GetProperty("exhausted_freight");
            world.AdvanceTo(world.OpeningYear + cargo.GetProperty("elapsed_myr").GetInt64() * 1_000_000);
            var buyer = world.World.FoodWeb.Societies.Settlements.Single(s =>
                s.Region == cargo.GetProperty("region").GetInt32() && s.SpeciesId == cargo.GetProperty("species_id").GetInt32());
            Assert.Equal(0, buyer.Industry.Metalworking!.ConductorMass);
            world.AdvanceTo(world.OpeningYear + cargo.GetProperty("later_myr").GetInt64() * 1_000_000);
            Assert.Equal(cargo.GetProperty("intelligent_population").GetInt64(), world.Snapshot().IntelligentPopulation);
        }

        [Fact]
        public void AWaterlessWorldCannotGrowOrImportAquaticPopulations()
        {
            var world = PlanetsEcology.WithFoodWeb(new PlanetConfig { water_inventory = 0 }, 12);
            var web = world.FoodWeb!;
            int events = 0;
            web.Changed += _ => events++;
            world.AdvanceTo(6_000_000_000L);
            Assert.False(web.HasLivingStock);
            Assert.Equal(0, events);
        }

        [Theory]
        [InlineData(false)]
        [InlineData(true)]
        public void GrazersSurviveOneFeedingIntervalOnlyWhenTheyEat(bool hasAlgae)
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            var climate = new PlanetsHabitat(config, 1, config.mass_earth);
            var web = new PlanetsFoodWeb(config, 1);
            var bandFood = new double[climate.BandHabitat.Length];
            climate.Update(1500);
            web.Tick(1500, climate, bandFood, 0, 0, 0, 1, out _, out _);
            int site = Enumerable.Range(0, web.RegionCount).First(i =>
                web.HabitatAt(i) == FoodWebHabitat.OpenWater && web.DepthAt(i) > 1);

            // An isolated colony with either no food or a ration small enough to consume in full.
            double grazers = .1 / web.RegionCount;
            double algae = hasAlgae ? .0001 / web.RegionCount : 0;
            web.Grazers.Stock[site] = grazers;
            web.Grazers.Present[site] = true;
            web.Grazers.RawOccupied = 1;
            if (hasAlgae)
            {
                web.Algae.Stock[site] = algae;
                web.Algae.Present[site] = true;
                web.Algae.RawOccupied = 1;
            }

            climate.Update(1501);
            web.Tick(1501, climate, bandFood, 0, 0, 0, 1, out _, out _);

            Assert.Equal(FoodWebHabitat.OpenWater, web.HabitatAt(site));
            Assert.Equal(hasAlgae ? grazers + .40 * algae - .08 * grazers : 0, web.Grazers.BiomassAt(site), 12);
            Assert.Equal(hasAlgae ? 1 : 0, web.Grazers.RawOccupied);
        }

        [Fact]
        public void IndependentClockClicksPreserveLocalEstablishmentAndExtinction()
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            var direct = PlanetsEcology.WithFoodWeb(config, 1);
            var clicked = PlanetsEcology.WithFoodWeb(config, 1);
            var a = new List<FoodWebEvent>();
            var b = new List<FoodWebEvent>();
            direct.FoodWeb!.Changed += a.Add;
            clicked.FoodWeb!.Changed += b.Add;
            direct.AdvanceTo(6_000_000_000L);
            for (long year = 57_654_321; year < 6_000_000_000L; year += 57_654_321)
                clicked.AdvanceTo(year);
            clicked.AdvanceTo(6_000_000_000L);
            Assert.Equal(a.ToArray(), b.ToArray());
            Assert.Contains(a, change => change.Kind == "established" && change.Group == "Algae");
            Assert.Equal(direct.FoodWeb.Algae.Count, clicked.FoodWeb.Algae.Count);
            Assert.Equal(direct.FoodWeb.Grazers.Count, clicked.FoodWeb.Grazers.Count);
            for (int cell = 0; cell < direct.FoodWeb.RegionCount; cell++)
            {
                Assert.Equal(direct.FoodWeb.Algae.BiomassAt(cell), clicked.FoodWeb.Algae.BiomassAt(cell));
                Assert.Equal(direct.FoodWeb.Grazers.BiomassAt(cell), clicked.FoodWeb.Grazers.BiomassAt(cell));
            }
        }

        [Fact]
        public void GrazerFoundersRequireLocalEstablishedPreyAndTissueAncestors()
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            var world = PlanetsEcology.WithFoodWeb(config, 1);
            var web = world.FoodWeb!;
            var establishedAlgae = new HashSet<int>();
            web.Changed += e =>
            {
                if (e.Group == "Algae" && e.Kind == "established") establishedAlgae.Add(e.Region);
                if (e.Group == "Algae" && e.Kind == "lost") establishedAlgae.Remove(e.Region);
                if (e.Group == "Invertebrates" && e.Kind == "founder")
                {
                    Assert.Contains(e.Region, establishedAlgae);
                    Assert.True(world.ComplexMulticellularity);
                }
                if (e.Kind == "established")
                {
                    Assert.True(e.Habitat == FoodWebHabitat.Shelf || e.Habitat == FoodWebHabitat.OpenWater);
                    Assert.True(e.Biomass > 0);
                }
            };
            world.AdvanceTo(6_000_000_000L);
            Assert.Equal(web.Algae.Count, establishedAlgae.Count);
        }
    }
}
