using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsMegadroughtTests
    {
        private static JsonDocument Reference() => JsonDocument.Parse(File.ReadAllText(Path.Combine(
            TestPaths.VectorRoot(), "planets", "megadrought-landscape", "params.json")));

        [Fact]
        public void RegionalGreenCoverAndLakeStageFollowTheSharedHistory()
        {
            using var document = Reference();
            var row = document.RootElement;
            var session = PlanetsSession.Create(row.GetProperty("starter").GetString()!, row.GetProperty("seed").GetInt32());
            int origin = row.GetProperty("origin").GetInt32();
            int neighbor = row.GetProperty("neighbor").GetInt32();
            var plants = session.World.FoodWeb!.Shore!.Plants.Population;
            double openingStock = plants.BiomassAt(origin);
            var report = session.TriggerDisaster("megadrought", origin, row.GetProperty("setting").GetInt32());
            var drought = report.Drought!;
            Assert.Equal(session.OpeningYear, drought.Year);
            Assert.Equal(row.GetProperty("duration_years").GetInt32(), drought.EndYear - drought.Year);
            foreach (var entry in row.GetProperty("exposure").EnumerateObject())
                Assert.Equal(entry.Value.GetDouble(), drought.Exposure[int.Parse(entry.Name)]);
            foreach (var entry in row.GetProperty("opening_plant_biomass").EnumerateObject())
                Assert.Equal(entry.Value.GetDouble(), drought.OpeningPlantBiomass[int.Parse(entry.Name)], 14);

            foreach (var observation in row.GetProperty("observations").EnumerateArray())
            {
                long age = session.OpeningYear + observation.GetProperty("offset").GetInt32();
                session.AdvanceTo(age);
                foreach (var (place, region) in new[] { ("origin", origin), ("neighbor", neighbor) })
                {
                    double actual = session.InspectRegion(region).Groups.Single(g => g.Group == "Plants").Biomass;
                    Assert.Equal(observation.GetProperty(place + "_plant_biomass").GetDouble(), actual, 15);
                }
                Assert.Equal(observation.GetProperty("origin_stress").GetDouble(), drought.VegetationStressAt(origin, age), 12);
                Assert.Equal(observation.GetProperty("origin_drawdown_km").GetDouble(), drought.LakeDrawdownKmAt(origin, age), 12);
                Assert.Equal(observation.GetProperty("neighbor_stress").GetDouble(), drought.VegetationStressAt(neighbor, age), 12);
                Assert.Equal(observation.GetProperty("neighbor_drawdown_km").GetDouble(), drought.LakeDrawdownKmAt(neighbor, age), 12);
                Assert.Equal(default, drought.ResponseAt(row.GetProperty("outside").GetInt32(), age));
            }
            Assert.True(report.Completed);
            Assert.Equal(drought.Exposure.Keys, drought.OpeningPlantBiomass.Keys);
            Assert.Equal(openingStock, plants.BiomassAt(origin));
            Assert.Equal(openingStock, drought.OpeningPlantBiomass[origin]);
            Assert.Equal(default, drought.ResponseAt(origin, long.MinValue));
            Assert.Equal(default, drought.ResponseAt(origin, long.MaxValue));
        }

        [Theory]
        [InlineData(0)]
        [InlineData(1)]
        [InlineData(2)]
        public void OverlappingDroughtsRetainTheirFootprintsAndRecoverOnReplay(int setting)
        {
            using var document = Reference();
            var row = document.RootElement;
            var session = PlanetsSession.Create(row.GetProperty("starter").GetString()!, row.GetProperty("seed").GetInt32());
            int origin = row.GetProperty("origin").GetInt32();
            int neighbor = row.GetProperty("neighbor").GetInt32();
            long start = session.AgeYears;
            var first = session.TriggerDisaster("megadrought", origin, setting).Drought!;
            session.AdvanceTo(start + 3);
            var second = session.TriggerDisaster("megadrought", neighbor, setting).Drought!;
            Assert.NotEqual(first.Year, second.Year);
            long observation = start + 8;
            var a = first.ResponseAt(origin, observation);
            var b = second.ResponseAt(origin, observation);
            var overlap = a.Combine(b);
            Assert.Equal(a, default(PlanetsDroughtResponse).Combine(a));
            Assert.InRange(overlap.VegetationStress, Math.Max(a.VegetationStress, b.VegetationStress), a.VegetationStress + b.VegetationStress);
            Assert.InRange(overlap.LakeDrawdownKm, Math.Max(a.LakeDrawdownKm, b.LakeDrawdownKm), a.LakeDrawdownKm + b.LakeDrawdownKm);
            session.AdvanceTo(second.EndYear + 4);
            Assert.True(second.VegetationStressAt(neighbor, session.AgeYears) < second.VegetationStressAt(neighbor, second.EndYear));
            Assert.True(second.LakeDrawdownKmAt(neighbor, session.AgeYears) > 0);
            using var saved = new MemoryStream();
            session.Save(saved);
            saved.Position = 0;
            var reopened = PlanetsSession.Load(saved);
            Assert.Equal(second.OpeningPlantBiomass.OrderBy(v => v.Key),
                reopened.World.DisasterHistory.Last().Drought!.OpeningPlantBiomass.OrderBy(v => v.Key));
            var plants = session.World.FoodWeb!.Shore!.Plants.Population;
            var replayPlants = reopened.World.FoodWeb!.Shore!.Plants.Population;
            Assert.Equal(plants.BiomassAt(neighbor), replayPlants.BiomassAt(neighbor));
            long target = second.EndYear + 80;
            for (long year = reopened.AgeYears + 1; year <= target; year++) reopened.AdvanceTo(year);
            session.AdvanceTo(target);
            Assert.Equal(plants.BiomassAt(neighbor), replayPlants.BiomassAt(neighbor));
            Assert.Equal(second.ResponseAt(neighbor, session.AgeYears),
                reopened.World.DisasterHistory.Last().Drought!.ResponseAt(neighbor, reopened.AgeYears));
            var rewind = reopened.ReplayTo(observation);
            Assert.Equal(overlap, rewind.World.DisasterHistory.Select(r => r.Drought!.ResponseAt(origin, observation))
                .Aggregate(default(PlanetsDroughtResponse), (sum, drought) => sum.Combine(drought)));
            Assert.Empty(reopened.ReplayTo(start, includeActionsAtYear: false).World.DisasterHistory);
        }

        [Fact]
        public void LocalSurvivorsRegrowAfterImpactWhileLostPlantPopulationsStayAbsent()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var plants = session.World.FoodWeb!.Shore!.Plants.Population;
            var before = plants.Stock.ToArray();
            session.TriggerAsteroidImpact(1969);
            session.AdvanceTo(session.OpeningYear + 20);
            var atClearing = plants.Stock.ToArray();
            int births = plants.Births;
            session.AdvanceTo(session.OpeningYear + 80);
            var regions = Enumerable.Range(0, before.Length);
            var lost = regions.Where(i => before[i] > 0 && atClearing[i] == 0).ToArray();
            Assert.NotEmpty(lost);
            Assert.All(lost, i => Assert.Equal(0, plants.BiomassAt(i)));
            Assert.Contains(regions, i => atClearing[i] > 0 && plants.BiomassAt(i) > atClearing[i]);
            Assert.All(regions, i => Assert.True(plants.BiomassAt(i) <= before[i]));
            Assert.Equal(births, plants.Births);
        }

        [Fact]
        public void RemovingSurfaceWaterStopsPlantRecoveryAtItsCurrentStock()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            const int region = 1969;
            var drought = session.TriggerDisaster("megadrought", region);
            long change = drought.EndYear + 5;
            session.AdvanceTo(change);
            var dry = session.ReplayTo(change);
            double Stock(PlanetsSession s) => s.World.FoodWeb!.Shore!.Plants.Population.BiomassAt(region);
            double atChange = Stock(dry);
            dry.AdjustWater(-100);
            Assert.Equal(atChange, Stock(dry));
            dry.AdvanceTo(change + 20);
            session.AdvanceTo(change + 20);
            Assert.Equal(atChange, Stock(dry));
            Assert.True(Stock(session) > atChange);
            Assert.Equal(Stock(dry), Stock(dry.ReplayTo(change + 20)));
        }

        [Fact]
        public void InlandWaterBodiesMatchTheSharedMaps()
        {
            using var doc = Reference();
            foreach (var map in doc.RootElement.GetProperty("lakes").EnumerateArray())
            {
                var wet = map.GetProperty("surface_water").EnumerateArray().Select(v => v.GetBoolean()).ToArray();
                var expected = map.GetProperty("lake_components").EnumerateArray().Select(v => v.GetInt32()).ToArray();
                Assert.Equal(expected, PlanetsMegadrought.LakeComponents(map.GetProperty("width").GetInt32(),
                    map.GetProperty("height").GetInt32(), wet));
            }
        }

        [Fact]
        public void LakeTopologyProtectsTheOceanAndWrapsTheLongitudeSeam()
        {
            // Wrapped ocean on both edges, a three-sample lake at column 2, row 2, an island of dry
            // ground, and a second lake touching the first only at a corner.
            string[] lines = { "#...#..#", "##.#...#", "#.#.##.#", "#.##...#" };
            bool[] wet = string.Concat(lines).Select(c => c == '#').ToArray();
            int[] labels = PlanetsMegadrought.LakeComponents(8, 4, wet);
            Assert.Equal(0, labels[0]);
            Assert.Equal(0, labels[7]);
            Assert.Equal(5, labels[4]);
            Assert.Equal(12, labels[11]);
            Assert.Equal(19, labels[18]);
            Assert.Equal(19, labels[26]);
            Assert.Equal(19, labels[27]);
            Assert.Equal(21, labels[20]);
            Assert.Equal(21, labels[21]);
            Assert.Equal(0, labels[3]);
            Assert.Equal(new[] { 0, 0, 3, 0 }, PlanetsMegadrought.LakeComponents(4, 1, new[] { true, false, true, false }));
            Assert.Equal(new int[3], PlanetsMegadrought.LakeComponents(1, 3, new bool[3]));
            Assert.Equal(new int[3], PlanetsMegadrought.LakeComponents(1, 3, new[] { true, true, true }));
            var arid = new bool[400];
            arid[105] = true;
            Assert.Equal(106, PlanetsMegadrought.LakeComponents(20, 20, arid)[105]);
            arid[106] = arid[125] = arid[126] = true;
            Assert.Equal(0, PlanetsMegadrought.LakeComponents(20, 20, arid)[105]);
            Assert.Throws<ArgumentException>(() => PlanetsMegadrought.LakeComponents(1, 2, new bool[1]));
        }
    }
}
