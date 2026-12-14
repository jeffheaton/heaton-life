using System.IO;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Input for historical Solar Earth vectors, independent of the current catalog.</summary>
    internal static class SolarFixture
    {
        internal static PlanetConfig Config(string starter = "solar-earth")
        {
            Assert.Equal("solar-earth", starter);
            using var input = File.OpenRead(Path.Combine(TestPaths.VectorRoot(), "planets", "water-delivery", "earth-original.json"));
            return PlanetPersistence.ReadConfig(input);
        }

        internal static PlanetsSession Create(int seed, string model = PlanetsSession.Model, string starter = "solar-earth") =>
            PlanetsSession.Create(Config(starter), seed, model);
    }
}
