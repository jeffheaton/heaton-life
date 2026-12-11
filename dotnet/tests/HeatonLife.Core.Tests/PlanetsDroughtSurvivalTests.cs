using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsDroughtSurvivalTests
    {
        private static JsonDocument OpenVector() => JsonDocument.Parse(File.ReadAllText(Path.Combine(
            TestPaths.VectorRoot(), "planets", "drought-survival", "params.json")));

        [Theory]
        [InlineData(0)]
        [InlineData(1)]
        [InlineData(2)]
        public void RealSettlementsUseDeliveredFoodAndWaterBeforeDeathsAndReplayFromADroughtYear(int index)
        {
            using var vector = OpenVector();
            var spec = vector.RootElement;
            var expected = spec.GetProperty("scenarios")[index];
            var session = PlanetsSession.Create(spec.GetProperty("starter").GetString()!, spec.GetProperty("seed").GetInt32());
            var culture = session.World.FoodWeb!.Societies!;
            long opening = session.OpeningYear;
            int region = spec.GetProperty("target").GetInt32(), supplier = spec.GetProperty("supplier").GetInt32();
            int species = session.InspectRegion(region).Settlements.Single().SpeciesId;
            session.TriggerDisaster("megadrought", region);
            if (expected.GetProperty("food_route").GetBoolean())
                session.ApplyExchange("open_trade_route", supplier, region, species, species, "food");
            if (expected.GetProperty("freshwater_diversion").GetBoolean())
                session.ApplyExchange("divert_freshwater", spec.GetProperty("water_source").GetInt32(), region,
                    percent: spec.GetProperty("water_diversion_percent").GetInt32());
            var trace = new List<PlanetsDroughtSurvival>();
            culture.DroughtSurvivalObserved += reading => { if (reading.Region == region) trace.Add(reading); };
            session.AdvanceTo(opening + 10);
            using var copy = new MemoryStream();
            session.Save(copy);
            copy.Position = 0;
            var reopened = PlanetsSession.Load(copy);
            long end = opening + spec.GetProperty("famine_years").GetInt32();
            for (long year = reopened.AgeYears + 1; year <= end; year++) reopened.AdvanceTo(year);
            session.AdvanceTo(end);
            Assert.Equal(40, trace.Count);
            Assert.Equal(expected.GetProperty("total_food_deaths").GetInt64(), trace.Sum(r => r.FoodDeaths));
            Assert.Equal(expected.GetProperty("total_water_deaths").GetInt64(), trace.Sum(r => r.WaterDeaths));
            foreach (var check in expected.GetProperty("observations").EnumerateArray())
            {
                var r = trace.Single(c => c.Year == opening + check.GetProperty("year").GetInt32());
                Assert.Equal(check.GetProperty("population_before").GetInt64(), r.PopulationBefore);
                Assert.Equal(check.GetProperty("population_after").GetInt64(), r.PopulationAfter);
                Assert.Equal(check.GetProperty("food_deaths").GetInt64(), r.FoodDeaths);
                Assert.Equal(check.GetProperty("water_deaths").GetInt64(), r.WaterDeaths);
                Assert.Equal(check.GetProperty("reserve_at_survival").GetDouble(), r.FoodReserve, 12);
                Assert.Equal(check.GetProperty("drinkable_water_access").GetDouble(), r.FreshwaterAccess, 12);
                Assert.Equal(check.GetProperty("food_sufficiency").GetDouble(), r.FoodSufficiency, 12);
                Assert.Equal(check.GetProperty("water_sufficiency").GetDouble(), r.WaterSufficiency, 12);
            }
            Assert.Equal(culture.DroughtSurvival.ToArray(), reopened.World.FoodWeb!.Societies!.DroughtSurvival.ToArray());
            Assert.Equal(session.Snapshot().IntelligentPopulation, reopened.Snapshot().IntelligentPopulation);
            Assert.Equal(trace, session.ReplayTo(end).World.FoodWeb!.Societies!.DroughtSurvival.Where(r => r.Region == region));
            string old = Encoding.UTF8.GetString(copy.ToArray()).Replace(PlanetsSession.Model, "planets-coastal/5");
            var migrated = PlanetsSession.Load(new MemoryStream(Encoding.UTF8.GetBytes(old)));
            Assert.Equal("planets-coastal/5", migrated.UpgradedFromModel);
            migrated.AdvanceTo(end);
            Assert.Equal(trace.Last().PopulationAfter, migrated.InspectRegion(region).IntelligentPopulation);
        }

        [Fact]
        public void AvailableFoodAndWaterIndependentlyDetermineDeathsAndSufficientStoresProtectPeople()
        {
            using var vector = OpenVector();
            foreach (var sample in vector.RootElement.GetProperty("controlled_needs").EnumerateArray())
            {
                var starter = PlanetStarters.All.Single(s => s.Id == "earth-modern");
                var config = starter.Config;
                var humans = config.opening!.species!.Single(s => s.name == "Humans");
                int region = 5665;
                var counts = humans.regional_individuals!;
                humans.regional_society_populations = humans.regional_society_populations!.Where(p => p.region != region).ToArray();
                var residents = sample.GetProperty("residents").GetInt64();
                humans.individuals += residents - counts[region];
                counts[region] = residents;
                var world = PlanetsSession.Create(config, starter.Seed);
                var web = world.World.FoodWeb!;
                var societies = web.Societies!;
                var site = societies.Settlements.Single(s => s.Region == region);
                site.HouseholdFood = sample.GetProperty("pantry").GetDouble();
                web.AssessDroughtSurvival(world.AgeYears, new HashSet<int> { region }, (_, _) => sample.GetProperty("freshwater").GetDouble());
                var r = Assert.Single(societies.DroughtSurvival);
                Assert.Equal(residents, r.PopulationBefore);
                Assert.Equal(sample.GetProperty("food_deaths").GetInt64(), r.FoodDeaths);
                Assert.Equal(sample.GetProperty("water_deaths").GetInt64(), r.WaterDeaths);
                Assert.Equal(r.PopulationAfter, web.RegionInhabitants(site));
            }
        }

        [Fact]
        public void ASmallStarvingSettlementCanLoseAllItsResidentsWithoutSpontaneouslyReappearing()
        {
            const int region = 5665;
            var starter = PlanetStarters.All.Single(s => s.Id == "earth-modern");
            var config = starter.Config;
            var humans = config.opening!.species!.Single(s => s.name == "Humans");
            var counts = humans.regional_individuals!;
            humans.regional_society_populations = humans.regional_society_populations!.Where(p => p.region != region).ToArray();
            humans.individuals += 1 - counts[region];
            counts[region] = 1;
            var session = PlanetsSession.Create(config, starter.Seed);
            var web = session.World.FoodWeb!;
            var culture = web.Societies!;
            var site = culture.Settlements.Single(s => s.Region == region);
            site.HouseholdFood = 0;
            for (int y = 1; y <= 3; y++)
                web.AssessDroughtSurvival(session.OpeningYear + y, new HashSet<int> { region }, (_, _) => 0);
            Assert.Contains(culture.DroughtSurvival, r => r.Region == region && r.PopulationAfter == 0);
            Assert.DoesNotContain(culture.Settlements, s => s.Region == region);
            session.AdvanceTo(session.OpeningYear + 10);
            Assert.Equal(0, session.InspectRegion(region).IntelligentPopulation);
        }

        [Fact]
        public void OverlappingDroughtFootprintsAssessEachOccupiedSettlementOnce()
        {
            const int region = 5665;
            var world = PlanetStarters.Open("earth-modern");
            world.TriggerDisaster("megadrought", 5664);
            world.TriggerDisaster("megadrought", region);
            world.AdvanceTo(world.OpeningYear + 1);
            var reading = Assert.Single(world.World.FoodWeb!.Societies!.DroughtSurvival, d => d.Region == region);
            Assert.Equal(world.InspectRegion(region).IntelligentPopulation, reading.PopulationAfter);
            Assert.Equal(reading.PopulationBefore - reading.PopulationAfter, reading.FoodDeaths + reading.WaterDeaths);
        }
    }
}
