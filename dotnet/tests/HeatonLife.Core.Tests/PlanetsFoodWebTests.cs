using System.Collections.Generic;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsFoodWebTests
    {
        [Fact]
        public void WorkshopDelayAndTradeFollowCivilizationsOfTheSameSpecies()
        {
            var session = PlanetStarters.Open("earth-modern");
            var web = session.World.FoodWeb!;
            var culture = web.Societies!;
            var town = culture.Settlements.First(s => s.Region == 5665);
            var neighbor = culture.SiteInRegion(town, 5664);
            Assert.NotNull(neighbor);
            Assert.NotEqual(town.CivilizationId, neighbor.CivilizationId);

            // Only one side of the border funds another shift.
            town.PaidLabor = town.PaidCargo = .01 * town.Stock;
            Assert.Equal(1, web.WorkshopDelay(town.CivilizationId));
            Assert.Equal(int.MaxValue, web.WorkshopDelay(neighbor.CivilizationId));
            var partners = new List<PlanetsSettlement?>();
            culture.TradePracticeObserved += (_, site) =>
            {
                if (site == town) partners.Add(culture.SiteInRegion(town, neighbor.Region));
            };
            var working = culture.Settlements.Where(s => s.CivilizationId == town.CivilizationId).ToList();
            web.WorkBetweenHarvests(session.OpeningYear + 1, .2, working);
            Assert.Null(Assert.Single(partners));
            Assert.Equal(9, neighbor.CurrentLevel);
            Assert.Same(neighbor, culture.SiteInRegion(town, neighbor.Region));
        }

        [Fact]
        public void WorkshopSpendsAvailableSurplusOnceAndIgnoresRoundingDust()
        {
            var session = PlanetStarters.Open("earth-modern");
            var web = session.World.FoodWeb!;
            var sites = web.Societies!.Settlements;
            var site = sites.First(s => s.CurrentLevel >= 3 && web.RegionInhabitants(s) > 0);
            var animal = web.Diversity!.Animals.First(a => a.SpeciesId == site.SpeciesId);
            double ration = site.Stock * animal.Upkeep, floor = .12 * ration;
            // Isolate payroll from new farm income, retaining the previous harvest.
            foreach (var farm in sites) farm.Nursery = farm.TrainedHelpers = 0;
            site.PaidLabor = site.PaidCargo = .25 * ration;
            site.HouseholdFood = .60;
            site.Reserve = System.Math.BitIncrement(floor);
            Assert.Equal(int.MaxValue, web.WorkshopDelay(site.CivilizationId));

            // Two shifts share the .30 surplus without dipping below either reserve floor.
            Assert.Equal(9, site.CurrentLevel);
            site.HouseholdFood = .60 + .10 * animal.Upkeep;
            site.Reserve = floor + .20 * ration;
            Assert.Equal(1, web.WorkshopDelay(site.CivilizationId));
            web.WorkBetweenHarvests(session.OpeningYear + 1, .2, sites.ToList());
            Assert.Equal(.60, site.HouseholdFood, 12);
            Assert.Equal(.15, (site.Reserve - floor) / ration, 12);
            Assert.Equal(.075, site.Labor, 12);
            Assert.Equal(.075, site.FoodForTrade, 12);
            Assert.NotEqual(int.MaxValue, web.WorkshopDelay(site.CivilizationId));
            web.WorkBetweenHarvests(session.OpeningYear + 2, .2, sites.ToList());
            Assert.Equal(1, site.Reserve / floor, 12);
            Assert.Equal(.075, site.Labor, 12);
            Assert.Equal(.075, site.FoodForTrade, 12);
            Assert.Equal(int.MaxValue, web.WorkshopDelay(site.CivilizationId));
        }

        [Fact]
        public void HuntingAndWorkshopOrdersRespectTheRegionalFoodBudget()
        {
            var path = System.IO.Path.Combine(TestPaths.VectorRoot(), "planets", "mature-sheltered-prey", "params.json");
            using var document = System.Text.Json.JsonDocument.Parse(System.IO.File.ReadAllText(path));
            var example = document.RootElement;
            using var survey = System.IO.File.OpenRead(System.IO.Path.Combine(TestPaths.VectorRoot(),
                "planets", "mature-sheltered-prey", "pangaea-8x16.json"));
            var world = PlanetsSession.Create(PlanetPersistence.ReadConfig(survey), example.GetProperty("seed").GetInt32());
            int fish = example.GetProperty("fish_species_id").GetInt32();
            foreach (var row in example.GetProperty("checks").EnumerateArray())
            {
                world.AdvanceTo(world.OpeningYear + row.GetProperty("elapsed_myr").GetInt64() * 1_000_000);
                int region = row.GetProperty("region").GetInt32();
                var site = world.World.FoodWeb!.Societies!.Settlements.Single(s => s.Region == region && s.SpeciesId == fish);
                // A trained team cannot hunt the newly sheltered fraction twice.
                var pool = world.World.FoodWeb.CreviceStockAt(region);
                Assert.Equal("Fish", site.Group);
                Assert.True(site.WorkingToolUses >= 2 && site.TrainedHelpers > .002 * site.Stock);
                Assert.True(pool.TakenByTools > 0 && pool.NewSheltered > 0);
                Assert.Equal(0, pool.MatureSheltered);
                Assert.Equal(0, site.CooperativeCatch);
                Assert.Equal(0, site.CooperativeCost);
                Assert.Equal(row.GetProperty("intelligent_population").GetInt64(), world.Snapshot().IntelligentPopulation);
            }

            // These large maps exercise physical inventory, freight exhaustion and
            // the next censuses. Keep the longer histories on the standard grid.
            foreach (var cargo in example.GetProperty("pangaea_freight").EnumerateArray())
            {
                var freight = PlanetStarters.Open(example.GetProperty("starter").GetString()!,
                    evolutionSeed: cargo.GetProperty("seed").GetInt32());
                AssertFreightAndPopulation(freight, cargo);
            }
        }

        [Fact]
        public void SmallPangaeaMixedMealsPayForInputsAndExhaustFreight()
        {
            var folder = System.IO.Path.Combine(TestPaths.VectorRoot(), "planets", "mature-sheltered-prey");
            using var document = System.Text.Json.JsonDocument.Parse(System.IO.File.ReadAllText(
                System.IO.Path.Combine(folder, "params.json")));
            using var survey = System.IO.File.OpenRead(System.IO.Path.Combine(folder, "pangaea-8x16.json"));
            var mixed = document.RootElement.GetProperty("survey_workshops");
            var world = PlanetsSession.Create(PlanetPersistence.ReadConfig(survey), mixed.GetProperty("seed").GetInt32());
            AssertFoodOrders(world, mixed);
        }

        [Fact]
        public void ExtendedPangaeaMixedMealsPayForInputsAndExhaustFreight()
        {
            var path = System.IO.Path.Combine(TestPaths.VectorRoot(), "planets", "mature-sheltered-prey", "params.json");
            using var document = System.Text.Json.JsonDocument.Parse(System.IO.File.ReadAllText(path));
            var example = document.RootElement;
            var mixed = example.GetProperty("pangaea_mixed_meals");
            var world = PlanetStarters.Open(example.GetProperty("starter").GetString()!,
                evolutionSeed: mixed.GetProperty("seed").GetInt32());
            AssertFoodOrders(world, mixed);
        }

        [Theory]
        [InlineData("workshops")]
        [InlineData("extended_workshops")]
        public void MixedMealOrdersMatchTwoCensusesThroughFortyFiveMillionYearsAfterTrade(string key)
        {
            var path = System.IO.Path.Combine(TestPaths.VectorRoot(), "planets", "mature-sheltered-prey", "params.json");
            using var document = System.Text.Json.JsonDocument.Parse(System.IO.File.ReadAllText(path));
            var example = document.RootElement.GetProperty(key);
            var world = PlanetStarters.Open(example.GetProperty("starter").GetString()!,
                evolutionSeed: example.GetProperty("seed").GetInt32());
            AssertFoodOrders(world, example);
            long trade = example.GetProperty("exhausted_freight").GetProperty("elapsed_years").GetInt64();
            world.AdvanceTo(world.OpeningYear + trade + 45_000_000);
            Assert.Equal(example.GetProperty("population_45_myr_after_freight").GetInt64(), world.Snapshot().IntelligentPopulation);
        }

        private static void AssertFoodOrders(PlanetsSession world, System.Text.Json.JsonElement example)
        {
            var batch = example.GetProperty("food_press");
            world.AdvanceTo(world.OpeningYear + batch.GetProperty("elapsed_years").GetInt64());
            var workshop = world.World.FoodWeb!.Societies!.Settlements.Single(s =>
                s.Region == batch.GetProperty("region").GetInt32() && s.SpeciesId == batch.GetProperty("species_id").GetInt32()).FoodPress!;
            Assert.NotNull(workshop);
            Assert.True(workshop.PaidWork > 0 && workshop.PaidMaterial > 0 && workshop.PaidPower > 0);
            Assert.InRange(workshop.WorkingBatches, 1, workshop.Orders);
            Assert.True(workshop.LastPlantMeal > 0 && workshop.LastPreyMeal > 0);

            AssertFreightAndPopulation(world, example.GetProperty("exhausted_freight"));
        }

        private static void AssertFreightAndPopulation(PlanetsSession world, System.Text.Json.JsonElement cargo)
        {
            world.AdvanceTo(world.OpeningYear + cargo.GetProperty("elapsed_years").GetInt64());
            var buyer = world.World.FoodWeb!.Societies!.Settlements.Single(s =>
                s.Region == cargo.GetProperty("region").GetInt32() && s.SpeciesId == cargo.GetProperty("species_id").GetInt32());
            Assert.True(buyer.Industry.PhysicalTrades > 0);
            Assert.True(buyer.Industry.UnfilledConductorOrder > 0);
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
