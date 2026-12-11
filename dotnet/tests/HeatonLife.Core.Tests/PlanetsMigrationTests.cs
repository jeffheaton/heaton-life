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
    public class PlanetsMigrationTests
    {
        [Theory]
        [InlineData(5665)]
        [InlineData(5516)]
        [InlineData(6959)] // A mixed settlement whose residents cross a civilization boundary.
        public void AfterAidDroughtMigrationsMatchNativePortsAndReplay(int region)
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(), "planets", "settlement-migration", "params.json")));
            var spec = doc.RootElement;
            var example = spec.GetProperty("scenarios").EnumerateArray().Single(s => s.GetProperty("region").GetInt32() == region);
            var session = PlanetsSession.Create(spec.GetProperty("starter").GetString()!, spec.GetProperty("seed").GetInt32());
            var moves = new List<PlanetsSettlementMigration>();
            var drought = new List<PlanetsDroughtSurvival>();
            session.World.FoodWeb!.Societies!.ResidentsMigrated += m => { if (m.FromRegion == region || m.ToRegion == region) moves.Add(m); };
            session.World.FoodWeb.Societies.DroughtSurvivalObserved += r => { if (r.Region == region) drought.Add(r); };
            long opening = session.OpeningYear;
            long start = session.InspectRegion(region).IntelligentPopulation;
            Assert.Equal(example.GetProperty("opening_population").GetInt64(), start);
            session.TriggerDisaster("megadrought", region);
            foreach (var row in example.GetProperty("observations").EnumerateArray())
            {
                session.AdvanceTo(opening + row.GetProperty("year").GetInt32());
                Assert.Equal(row.GetProperty("inhabitants").GetInt64(), session.InspectRegion(region).IntelligentPopulation);
            }
            long stop = session.InspectRegion(region).IntelligentPopulation;
            Assert.Equal(example.GetProperty("closing_population").GetInt64(), stop);
            long departed = moves.Where(m => m.FromRegion == region).Sum(m => m.Individuals);
            long arrived = moves.Where(m => m.ToRegion == region).Sum(m => m.Individuals);
            long hunger = drought.Sum(r => r.FoodDeaths), thirst = drought.Sum(r => r.WaterDeaths);
            Assert.Equal(example.GetProperty("departed").GetInt64(), departed);
            Assert.Equal(example.GetProperty("arrived").GetInt64(), arrived);
            Assert.Equal(example.GetProperty("food_deaths").GetInt64(), hunger);
            Assert.Equal(example.GetProperty("water_deaths").GetInt64(), thirst);
            Assert.Equal(example.GetProperty("background_net").GetInt64(), stop - start + departed - arrived + hunger + thirst);
            Assert.Equal(spec.GetProperty("duration").GetInt32(), drought.Count);
            var rows = example.GetProperty("receipts").EnumerateArray().ToArray();
            Assert.Equal(rows.Length, moves.Count);
            for (int i = 0; i < rows.Length; i++) ConfirmReceipt(rows[i], moves[i], opening);
            Assert.Equal("megadrought", Assert.Single(session.Actions).Kind);

            using var saved = new MemoryStream();
            session.ReplayTo(opening + 1).Save(saved); // The first low-water reading must survive loading.
            saved.Position = 0;
            var old = Encoding.UTF8.GetString(saved.ToArray()).Replace(PlanetsSession.Model, "planets-coastal/8");
            var upgraded = PlanetsSession.Load(new MemoryStream(Encoding.UTF8.GetBytes(old)));
            Assert.Equal("planets-coastal/8", upgraded.UpgradedFromModel);
            var reopened = PlanetsSession.Load(saved);
            for (long y = reopened.AgeYears + 1; y <= session.AgeYears; y++) reopened.AdvanceTo(y);
            foreach (var replay in new[] { reopened, upgraded, session.ReplayTo(opening + 2) })
            {
                replay.AdvanceTo(session.AgeYears);
                Assert.Equal(session.World.FoodWeb.Societies.Migrations.ToArray(), replay.World.FoodWeb!.Societies!.Migrations.ToArray());
                Assert.Equal(stop, replay.InspectRegion(region).IntelligentPopulation);
                Assert.Equal(session.Snapshot().IntelligentPopulation, replay.Snapshot().IntelligentPopulation);
            }
        }

        private static void ConfirmReceipt(JsonElement e, PlanetsSettlementMigration m, long opening)
        {
            Assert.Equal(opening + e.GetProperty("year").GetInt64(), m.Year);
            Assert.Equal(opening + e.GetProperty("first_need_year").GetInt64(), m.FirstNeedYear);
            Assert.Equal(e.GetProperty("from_region").GetInt32(), m.FromRegion);
            Assert.Equal(e.GetProperty("to_region").GetInt32(), m.ToRegion);
            Assert.Equal(e.GetProperty("from_civilization_id").GetInt32(), m.FromCivilizationId);
            Assert.Equal(e.GetProperty("to_civilization_id").GetInt32(), m.ToCivilizationId);
            Assert.Equal(e.GetProperty("species_id").GetInt32(), m.SpeciesId);
            Assert.Equal(e.GetProperty("individuals").GetInt64(), m.Individuals);
            Assert.Equal(e.GetProperty("food_short").GetBoolean(), m.FoodShort);
            Assert.Equal(e.GetProperty("water_short").GetBoolean(), m.WaterShort);
            Assert.Equal(e.GetProperty("source_before").GetInt64(), m.SourceBefore);
            Assert.Equal(e.GetProperty("source_after").GetInt64(), m.SourceAfter);
            Assert.Equal(e.GetProperty("target_before").GetInt64(), m.TargetBefore);
            Assert.Equal(e.GetProperty("target_after").GetInt64(), m.TargetAfter);
            Assert.Equal(e.GetProperty("source_food").GetDouble(), m.SourceFood, 12);
            Assert.Equal(e.GetProperty("source_water").GetDouble(), m.SourceWater, 12);
            Assert.Equal(e.GetProperty("target_food_before").GetDouble(), m.TargetFoodBefore, 12);
            Assert.Equal(e.GetProperty("target_food_after").GetDouble(), m.TargetFoodAfter, 12);
            Assert.Equal(e.GetProperty("target_water").GetDouble(), m.TargetWater, 12);
            Assert.Equal(e.GetProperty("host_capacity_before").GetInt64(), m.HostCapacityBefore);
            Assert.Equal(e.GetProperty("biomass_moved").GetDouble(), m.BiomassMoved, 15);
            Assert.Equal(e.GetProperty("food_carried").GetDouble(), m.FoodCarried, 15);
        }

        [Fact]
        public void OnlyRepeatedMeasurementsOfTheSameShortageMovePeopleAndTheirPossessions()
        {
            const int from = 5665, to = 5664;
            var session = PlanetStarters.Open("earth-modern");
            var web = session.World.FoodWeb!;
            var sites = web.Societies!.Settlements.ToDictionary(s => s.Region);
            foreach (var s in sites.Values) s.HouseholdFood = .30;
            var source = sites[from]; var host = sites[to]; host.HouseholdFood = .90;
            source.TrainedHelpers = .010; source.Apprentices = .003;
            double CombinedFood() => source.HouseholdFood * source.Stock + host.HouseholdFood * host.Stock;
            double water = .90;
            var footprint = new HashSet<int> { from };
            bool Check(int year) => web.RelocateHouseholds(session.OpeningYear + year, footprint, (i, t) => i == from ? water : .90);
            Assert.False(Check(1));
            source.HouseholdFood = .8; water = .1;
            Assert.False(Check(2)); // Water follows an isolated food shortage.
            water = .90; source.HouseholdFood = .30;
            Assert.False(Check(3));
            Assert.False(Check(35)); // Endpoints more than one generation apart do not establish continuity.
            Assert.False(Check(35));
            long fromBefore = web.RegionInhabitants(source), toBefore = web.RegionInhabitants(host);
            long globeBefore = session.Snapshot().IntelligentPopulation;
            long[] CivicTotals() => new[] { source, host }.SelectMany(s => s.CivicPopulationAt(web.RegionInhabitants(s)))
                .GroupBy(r => r.CivilizationId).OrderBy(g => g.Key).Select(g => g.Sum(r => r.Inhabitants)).ToArray();
            long SourceCitizensAtHost() => host.CivicPopulationAt(web.RegionInhabitants(host))
                .Where(r => r.CivilizationId == source.CivilizationId).Sum(r => r.Inhabitants);
            var civicBefore = CivicTotals();
            long immigrantsBefore = SourceCitizensAtHost();
            double ration = CombinedFood(), stock = source.Stock + host.Stock;
            double teachers = source.TrainedHelpers + host.TrainedHelpers, learners = source.Apprentices + host.Apprentices;
            Assert.True(Check(36));
            var m = Assert.Single(web.Societies.Migrations);
            Assert.Equal(from, m.FromRegion); Assert.Equal(to, m.ToRegion);
            Assert.NotEqual(m.FromCivilizationId, m.ToCivilizationId);
            Assert.Equal(session.OpeningYear + 35, m.FirstNeedYear);
            Assert.True(m.FoodShort); Assert.False(m.WaterShort);
            Assert.InRange(m.Individuals, 1L, m.HostCapacityBefore);
            Assert.Equal(fromBefore - m.Individuals, web.RegionInhabitants(source));
            Assert.Equal(toBefore + m.Individuals, web.RegionInhabitants(host));
            Assert.Equal(globeBefore, session.Snapshot().IntelligentPopulation);
            Assert.Equal(civicBefore, CivicTotals());
            Assert.True(SourceCitizensAtHost() > immigrantsBefore);
            Assert.Equal(ration, CombinedFood(), 15);
            Assert.Equal(stock, source.Stock + host.Stock, 15);
            Assert.Equal(teachers, source.TrainedHelpers + host.TrainedHelpers, 14);
            Assert.Equal(learners, source.Apprentices + host.Apprentices, 14);
            Assert.True(host.HouseholdFood >= .55);
            Assert.False(Check(36));
        }

        [Fact]
        public void TwoNeighborsCannotClaimTheSameHostWaterCapacity()
        {
            const int host = 5537;
            var world = PlanetStarters.Open("earth-modern"); var web = world.World.FoodWeb!;
            var sites = web.Societies!.Settlements.ToDictionary(s => s.Region);
            foreach (var site in sites.Values) site.HouseholdFood = .10;
            sites[host].HouseholdFood = .90;
            var origins = new HashSet<int> { 5665, 5538 };
            double Water(int region, long year) => region == host ? .4004 : .9;
            Assert.False(web.RelocateHouseholds(world.OpeningYear + 1, origins, Water));
            long initial = web.RegionInhabitants(sites[host]);
            Assert.True(web.RelocateHouseholds(world.OpeningYear + 2, origins, Water));
            var receipts = web.Societies.Migrations.ToList();
            Assert.All(receipts, r => { Assert.Contains(r.FromRegion, origins); Assert.Equal(host, r.ToRegion); });
            Assert.Equal(receipts[0].HostCapacityBefore, receipts.Sum(m => m.Individuals)); // The limiting water capacity is filled once.
            Assert.Equal(initial + receipts.Sum(r => r.Individuals), web.RegionInhabitants(sites[host]));
        }

        [Fact]
        public void DroughtAddsAnnualChecksInsideItsFootprint()
        {
            var session = PlanetStarters.Open("earth-modern");
            var sites = session.World.FoodWeb!.Societies!.Settlements.ToDictionary(s => s.Region);
            session.TriggerDisaster("megadrought", 5665);
            session.AdvanceTo(session.OpeningYear + 2);
            Assert.Equal(session.OpeningYear + 2, sites[5665].LastShortageCheck);
            Assert.Equal(session.OpeningYear + 1, sites[6186].LastShortageCheck);
            session.AdvanceTo(session.OpeningYear + 10);
            Assert.Equal(session.OpeningYear + 10, sites[5665].LastShortageCheck);
            Assert.Equal(session.OpeningYear + 10, sites[6186].LastShortageCheck);
        }
    }
}
