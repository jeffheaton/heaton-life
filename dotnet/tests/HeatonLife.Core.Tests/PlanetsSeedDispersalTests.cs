using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsSeedDispersalTests
    {
        [Fact]
        public void ArrivalsAndLocalEstablishmentMatchAfterReopening()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "seed-dispersal", "params.json");
            using var document = JsonDocument.Parse(File.ReadAllText(path));
            var sample = document.RootElement;
            var session = PlanetsSession.Create(sample.GetProperty("starter").GetString()!, sample.GetProperty("seed").GetInt32());
            var flights = new List<(long Year, int Source, int Target, double Spent, double Received)>();
            session.World.FoodWeb!.PlantDispersed += (y, a, b, cost, mass) => flights.Add((y, a, b, cost, mass));
            session.AdvanceTo(sample.GetProperty("save_year").GetInt64());
            Assert.Single(flights);
            using var save = new MemoryStream();
            session.Save(save);
            save.Position = 0;
            var reopened = PlanetsSession.Load(save);
            var replay = flights.GetRange(0, flights.Count);
            reopened.World.FoodWeb!.PlantDispersed += (y, a, b, cost, mass) => replay.Add((y, a, b, cost, mass));

            long year = sample.GetProperty("established_year").GetInt64();
            int target = sample.GetProperty("target").GetInt32();
            foreach (var earth in new[] { session, reopened })
            {
                var plants = earth.World.FoodWeb!.Shore!.Plants.Population;
                earth.AdvanceTo(year - 1_000_000);
                Assert.True(plants.BiomassAt(target) > 0);
                Assert.False(plants.IsEstablished(target));
                earth.AdvanceTo(year);
                Assert.True(plants.IsEstablished(target));
            }
            Assert.Equal(flights, replay);
            var expected = sample.GetProperty("flights");
            Assert.Equal(expected.GetArrayLength(), flights.Count);
            int i = 0;
            foreach (var row in expected.EnumerateArray())
            {
                var flight = flights[i++];
                Assert.Equal(row.GetProperty("year").GetInt64(), flight.Year);
                Assert.Equal(row.GetProperty("source").GetInt32(), flight.Source);
                Assert.Equal(row.GetProperty("target").GetInt32(), flight.Target);
                Assert.Equal(1.0, flight.Spent / row.GetProperty("spent").GetDouble(), 12);
                Assert.Equal(1.0, flight.Received / row.GetProperty("received").GetDouble(), 12);
            }
        }

        [Theory]
        [InlineData("land")]
        [InlineData("unsuitable")]
        [InlineData("occupied")]
        [InlineData("neighbor")]
        [InlineData("reserve")]
        [InlineData("no_gain")]
        public void OnlyValidFlightsSpendSurplus(string mode)
        {
            // The first trial on this stream selects cell 195. Isolate one source.
            var web = PlanetsSession.Create("solar-earth", 13).World.FoodWeb!;
            var shore = web.Shore!;
            var pop = shore.Plants.Population;
            double unit = .00010 / web.RegionCount;
            int source = mode == "neighbor" ? 194 : 620;
            const int target = 195;
            shore.Plants.Suitable[source] = true;
            shore.Plants.Suitable[target] = mode != "unsuitable";
            pop.Count = pop.RawOccupied = 1;
            pop.Established[source] = pop.Present[source] = true;
            double start = pop.Stock[source] = mode == "reserve" ? unit : 4 * unit;
            double previous = pop.Stock[target] = mode == "occupied" ? unit : 0;
            pop.LocalGrowth[source] = unit;
            double growth = shore.PlantProduction[source] = mode == "no_gain" ? 0 : 10 * unit;
            web.DisperseSeeds(shore);
            double spent = mode == "land" ? .04 * growth : 0;
            Assert.Equal(start - spent, pop.Stock[source]);
            Assert.Equal(growth - spent, shore.PlantProduction[source]);
            Assert.Equal(unit - spent, pop.LocalGrowth[source]);
            if (spent > 0) Assert.True(.01 * unit <= pop.Stock[target] && pop.Stock[target] < spent);
            else Assert.Equal(previous, pop.Stock[target]);
            Assert.Equal(0, pop.LocalGrowth[target]);
            Assert.False(pop.Established[target]);
        }
    }
}
