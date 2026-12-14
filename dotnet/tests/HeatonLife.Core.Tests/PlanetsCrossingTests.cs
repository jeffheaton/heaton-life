using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json.Nodes;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public sealed class PlanetsCrossingTests
    {
        [Theory]
        [InlineData("land_bridge")]
        [InlineData("sea_channel")]
        public void SurveyPreviewIsSideEffectFreeAndMatchesAppliedCoastline(string kind)
        {
            var planet = PlanetsSession.Create("earth-modern", 58104);
            var original = planet.ObserveSurface();
            int location = planet.FindCrossing(kind, 0);
            Assert.True(location >= 0);
            Assert.Equal(location, planet.FindCrossing(kind, location));
            var preview = planet.PreviewCrossing(kind, location);
            Assert.True(preview.Valid);
            Assert.Empty(planet.Actions);
            Assert.Empty(planet.Crossings);
            Assert.Equal(original.elevation_km, planet.ObserveSurface().elevation_km);
            Assert.False(planet.PreviewCrossing(kind, preview.BankA).Valid);
            Assert.Throws<InvalidOperationException>(() => planet.ApplyCrossing(kind, preview.BankA));
            Assert.Empty(planet.Actions);
            double inventory = planet.SurfaceWaterInventory;
            var action = planet.ApplyCrossing(kind, location);
            Assert.Equal(kind, action.Kind);
            Assert.Equal(location, action.Region);
            var after = planet.ObserveSurface();
            Assert.Equal(inventory, planet.SurfaceWaterInventory);
            Assert.Equal(original.water_depth_km.Sum(), after.water_depth_km.Sum(), 8);
            Assert.Equal(preview.ElevationAfterKm, after.elevation_km[location]);
            Assert.All(Enumerable.Range(0, after.water_depth_km.Length), i =>
            {
                if (i != location) Assert.Equal(original.elevation_km[i], after.elevation_km[i]);
                Assert.Equal(Math.Max(0, preview.WaterlineAfterKm - after.elevation_km[i]), after.water_depth_km[i], 12);
            });
            Assert.All(new[] { preview.BankA, preview.BankB, location }, i =>
                Assert.Equal(kind == "sea_channel", after.water_depth_km[i] > 0));
            Assert.False(planet.PreviewCrossing(kind, location).Valid);
            Assert.Empty(Assert.Single(planet.Crossings).Entries);
            Assert.Empty(planet.ReplayTo(planet.OpeningYear, includeActionsAtYear: false).Crossings);
        }

        [Theory]
        [InlineData("land_bridge", 874)]
        [InlineData("land_bridge", 511)]
        [InlineData("sea_channel", 325)]
        public void MovementAndLocalEstablishmentMatchSharedHistories(string kind, int center)
        {
            var fixture = JsonNode.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(),
                "planets", "coastal-crossings", "params.json")))!;
            var example = fixture["cases"]!.AsArray().Single(c => (int)c!["region"]! == center)!;
            Assert.Equal(kind, (string)example["kind"]!);
            var planet = SolarFixture.Create((int)fixture["seed"]!, starter: (string)fixture["starter"]!);
            long year = (long)example["year"]!, through = (long)example["through"]!;
            planet.AdvanceTo(year);
            var natural = planet.NaturalElevationKm(center);
            var preview = planet.PreviewCrossing(kind, center);
            Assert.Equal((int)example["bank_a"]!, preview.BankA);
            Assert.Equal((int)example["bank_b"]!, preview.BankB);
            planet.ApplyCrossing(kind, center);
            Assert.Equal(natural, planet.NaturalElevationKm(center));
            Assert.Empty(Assert.Single(planet.Crossings).Entries);
            var observations = example["arrivals"]!.AsArray();
            if (center == 511)
            {
                // Both banks already have plants. Building the bridge cannot earn first-arrival credit.
                var plants = planet.World.FoodWeb!.Shore!.Plants.Population;
                Assert.True(plants.BiomassAt(preview.BankA) > 0 && plants.BiomassAt(preview.BankB) > 0);
                Assert.Empty(observations);
            }
            else Assert.NotEmpty(observations);
            // Look just before, at, and after each crossing; reading the watch cannot advance it.
            var moments = observations.SelectMany(e => new[] { (long)e!["year"]! - 1, (long)e["year"]!,
                (long)e["established_year"]! - 1, (long)e["established_year"]! })
                .Where(t => t >= year).Append(through).Distinct().OrderBy(t => t);
            foreach (long moment in moments)
            {
                planet.AdvanceTo(moment);
                var rows = Assert.Single(planet.Crossings).Entries;
                Assert.Equal(observations.Count(e => (long)e!["year"]! <= moment), rows.Count);
                foreach (var expected in observations.Where(e => (long)e!["year"]! <= moment))
                {
                    var row = Assert.Single(rows, r => r.SpeciesId == (int)expected!["species_id"]! &&
                        r.Group == (string)expected["group"]!);
                    Assert.Equal((long)expected!["year"]!, row.Year);
                    Assert.Equal((int)expected["from_region"]!, row.FromRegion);
                    Assert.Equal((int)expected["to_region"]!, row.ToRegion);
                    long established = (long)expected["established_year"]!;
                    Assert.Equal(established <= moment ? established : -1, row.EstablishedYear);
                }
            }
            using var save = new MemoryStream();
            planet.Save(save);
            var restored = PlanetsSession.Load(new MemoryStream(save.ToArray()));
            var original = Assert.Single(planet.Crossings);
            var again = Assert.Single(restored.Crossings);
            Assert.Equal(original.Open, again.Open);
            Assert.Equal(original.Entries.Select(e => (e.Name, e.Year, e.EstablishedYear)),
                again.Entries.Select(e => (e.Name, e.Year, e.EstablishedYear)));
            Assert.Equal(planet.ObserveSurface().elevation_km, restored.ObserveSurface().elevation_km);
            var untouched = planet.ReplayTo(year, includeActionsAtYear: false);
            Assert.Empty(untouched.Crossings);
            Assert.Equal(natural, untouched.ObserveSurface().elevation_km[center]);
        }

        [Theory]
        [InlineData(true, 27, 28)]
        [InlineData(false, 25, 29)]
        public void AnArrivedPopulationCanEstablishAfterItsRouteCloses(bool replace, int closeAt, int establishAt)
        {
            const long start = 1_750_000_000, million = 1_000_000;
            var world = SolarFixture.Create(20005);
            world.AdvanceTo(start);
            world.ApplyCrossing("sea_channel", 325);
            world.AdvanceTo(start + closeAt * million);
            Assert.True(world.Crossings[0].Open);
            if (replace) world.ApplyCrossing("land_bridge", 325);
            else world.AdjustWater(-18);

            var original = world.Crossings[0];
            Assert.False(original.Open);
            var crossing = Assert.Single(original.Entries);
            Assert.Equal(start + 16 * million, crossing.Year);
            Assert.Equal(1, crossing.SpeciesId);
            Assert.Equal(-1, crossing.EstablishedYear);
            using var save = new MemoryStream();
            world.Save(save);
            var restored = PlanetsSession.Load(new MemoryStream(save.ToArray()));
            foreach (var replay in new[] { world, restored })
            {
                var route = replay.Crossings[0];
                var arrival = Assert.Single(route.Entries);
                replay.AdvanceTo(start + establishAt * million - 1);
                Assert.Equal(-1, arrival.EstablishedYear);
                replay.AdvanceTo(start + establishAt * million);
                Assert.False(route.Open);
                Assert.Equal(start + establishAt * million, arrival.EstablishedYear);
            }
        }

        [Theory]
        [InlineData(0)]
        [InlineData(1)]
        public void OverlappingImmigrationCannotBeCreditedToEitherRoute(int secondDelay)
        {
            const long start = 1_098_000_000, million = 1_000_000;
            var world = SolarFixture.Create(20005);
            world.AdvanceTo(start);
            world.ApplyCrossing("land_bridge", 675);
            world.AdvanceTo(start + secondDelay * million);
            world.ApplyCrossing("land_bridge", 722);
            world.AdvanceTo(start + 45 * million);
            var plants = world.Crossings.SelectMany(w => w.Entries).Where(e => e.Group == "Plants" &&
                e.ToRegion == 674).OrderBy(e => e.FromRegion).ToArray();
            // The colony succeeded, but immigrants from both routes contributed before establishment.
            Assert.True(world.World.FoodWeb!.Shore!.Plants.Population.IsEstablished(674));
            Assert.All(plants, e => Assert.Equal(-1, e.EstablishedYear));
            if (secondDelay == 1)
            {
                var first = Assert.Single(plants);
                Assert.Equal(676, first.FromRegion);
                Assert.Equal(start + 4 * million, first.Year);
            }
            else
            {
                Assert.Equal(new[] { 676, 770 }, plants.Select(e => e.FromRegion));
                Assert.All(plants, e => Assert.Equal(start + 4 * million, e.Year));
            }
        }

        [Fact]
        public void ReplacingAnEarthworkAtTheSameAgeClosesItsOldWatchAndPreservesBothReceipts()
        {
            var world = PlanetsSession.Create("earth-modern", 58104);
            const int center = 1460;
            double natural = world.NaturalElevationKm(center);
            world.ApplyCrossing("land_bridge", center);
            Assert.True(world.Crossings[0].Open);
            world.ApplyCrossing("sea_channel", center);
            var replay = world.ReplayTo(world.AgeYears);
            Assert.Equal(natural, replay.NaturalElevationKm(center));
            Assert.Collection(replay.Crossings,
                first => { Assert.Equal("land_bridge", first.Kind); Assert.False(first.Open); },
                second => { Assert.Equal("sea_channel", second.Kind); Assert.True(second.Open); });
            Assert.Equal(new[] { "land_bridge", "sea_channel" }, replay.Actions.Select(a => a.Kind));
            Assert.Equal(world.ObserveSurface().elevation_km, replay.ObserveSurface().elevation_km);
            world.AdjustWater(-100);
            Assert.False(world.Crossings[1].Open);
            Assert.Equal(-1, world.FindCrossing("sea_channel", center));
            Assert.Equal(-1, world.FindCrossing("land_bridge", center));
        }

        [Fact]
        public void ReplaysRejectMalformedCrossingsAndShareExistingActionOrdering()
        {
            var planet = PlanetsSession.Create("earth-modern", 58104);
            planet.AdjustWater(-25);
            int at = planet.FindCrossing("land_bridge", 0);
            planet.ApplyCrossing("land_bridge", at);
            planet.AdvanceTo(planet.OpeningYear + 1_000);
            using var stream = new MemoryStream();
            planet.Save(stream);
            var bytes = stream.ToArray();
            var loaded = PlanetsSession.Load(new MemoryStream(bytes));
            Assert.Equal(planet.ObserveSurface().water_depth_km, loaded.ObserveSurface().water_depth_km);
            Assert.Equal(planet.Actions.Select(a => a.Kind), loaded.Actions.Select(a => a.Kind));
            var json = JsonNode.Parse(bytes)!;
            var crossing = json["actions"]![1]!;
            crossing["percent"] = 25;
            Assert.Throws<InvalidDataException>(() => PlanetsSession.ReadReplayAge(
                new MemoryStream(Encoding.UTF8.GetBytes(json.ToJsonString()))));
            Assert.Throws<ArgumentOutOfRangeException>(() => planet.PreviewCrossing("sea_channel", -1));
        }
    }
}
