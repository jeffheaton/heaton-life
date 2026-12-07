using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Core.Tests
{
    public class PlanetHistoricalCarbonTests
    {
        [Fact]
        public void ArchivedCarbonAndForagingReplayWithTheirRecordedRules()
        {
            var config = new PlanetConfig(5, bands: 4, sectors: 8, waterInventory: 1.2);
            var archive = new Engine(config, model: Engine.PracticeModel, variant: "without_foraging");
            archive.AdvanceTo(1_000_000);
            var resumed = Engine.Restore(archive.Snapshot());
            resumed.AdvanceTo(2_000_000);

            // Recorded on the original 0.12.0 engine before the climate calibration.
            Assert.Equal(311.5965617226917, resumed.Metrics()["atmospheric_co2_ppm"], 8);
            Assert.Equal(407.0728734601254, resumed.Metrics()["weathering_co2_ppm_per_myr"], 8);
            var current = new Engine(config, variant: "without_foraging");
            current.AdvanceTo(2_000_000);
            Assert.NotEqual(resumed.Metrics()["atmospheric_co2_ppm"], current.Metrics()["atmospheric_co2_ppm"]);
        }
    }
}
