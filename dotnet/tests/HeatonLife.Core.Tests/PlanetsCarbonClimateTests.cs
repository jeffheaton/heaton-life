using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsCarbonClimateTests
    {
        [Theory]
        [InlineData(true, "original")]
        [InlineData(false, "calibrated")]
        public void ClimateLedgerReplaysThePortableReference(bool legacy, string key)
        {
            var path = Path.Combine(TestPaths.VectorRoot(), "planets", "wet-rock-carbon", "params.json");
            using var document = JsonDocument.Parse(File.ReadAllText(path));
            var reference = document.RootElement;
            var cfg = PlanetStarters.All.Single(x => x.Id == reference.GetProperty("starter").GetString()).Config;
            var climate = new PlanetsHabitat(cfg, reference.GetProperty("seed").GetInt32(), cfg.mass_earth, legacy);
            climate.Update(reference.GetProperty("age_myr").GetInt32());
            Assert.Equal(reference.GetProperty(key + "_ppm").GetDouble(), climate.CarbonPpm, 6);
            Assert.Equal(reference.GetProperty(key + "_mean_c").GetDouble(),
                Enumerable.Range(0, 12).Average(climate.TemperatureAtBand) - 273.15, 7);
        }

        [Fact]
        public void OnlyLiquidWaterWeathersRockAndOceanPlanetsRetainAWeakerSink()
        {
            var cfg = PlanetStarters.All.Single(x => x.Id == "solar-earth").Config;
            var env = new HeatonLife.Planet.Environment(2);
            env.temperature_k[0] = env.temperature_k[1] = 288.15;
            env.water_depth_km[1] = 1;
            double mixed = CarbonCycle.Weathering(cfg, env, 280, true);
            env.water_depth_km[0] = 1;
            double underwater = CarbonCycle.Weathering(cfg, env, 280, true);
            Assert.InRange(underwater, 0.001, mixed - 0.001);
            env.temperature_k[0] = env.temperature_k[1] = 253;
            Assert.Equal(0, CarbonCycle.Weathering(cfg, env, 280, true));
            Assert.True(CarbonCycle.NextConcentration(cfg, env, 280, 1_000_000, true) > 280);
            env.temperature_k[0] = env.temperature_k[1] = 400;
            env.vapor_fraction[0] = env.vapor_fraction[1] = 1;
            Assert.Equal(0, CarbonCycle.Weathering(cfg, env, 280, true));
        }
    }
}
