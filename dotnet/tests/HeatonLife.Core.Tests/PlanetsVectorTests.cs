using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsVectorTests
    {
        [Fact]
        public void ClockAndImpactMatchSharedReference()
        {
            var path = Path.Combine(TestPaths.VectorRoot(), "planets", "clock-and-impact", "params.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var vector = doc.RootElement;
            var rules = vector.GetProperty("spec_version").GetString()!;
            var session = PlanetsSession.Create(vector.GetProperty("starter").GetString()!,
                                                 vector.GetProperty("seed").GetInt32(), rules);
            var tolerance = vector.GetProperty("epsilon");
            double absolute = tolerance.GetProperty("absolute").GetDouble();
            double relative = tolerance.GetProperty("relative").GetDouble();
            foreach (var step in vector.GetProperty("steps").EnumerateArray())
            {
                session.AdvanceTo(step.GetProperty("advance_to").GetInt64());
                foreach (var region in step.GetProperty("strike").EnumerateArray())
                    session.TriggerAsteroidImpact(region.GetInt32());
                if (step.GetProperty("reopen").GetBoolean())
                {
                    using var recipe = new MemoryStream();
                    session.Save(recipe);
                    recipe.Position = 0;
                    session = PlanetsSession.Load(recipe);
                }

                var expected = step.GetProperty("expected");
                var snapshot = session.Snapshot();
                Assert.Equal(expected.GetProperty("age_years").GetInt64(), snapshot.AgeYears);
                Assert.Equal(expected.GetProperty("regions").GetInt32(), snapshot.RegionCount);
                Assert.Equal(expected.GetProperty("microbial_year").GetInt64(), session.World.MicrobialYear);
                Assert.Equal(expected.GetProperty("current_level").GetInt32(), snapshot.CurrentLevel);
                Assert.Equal(expected.GetProperty("living_species").GetInt32(), snapshot.Groups.Sum(g => g.LivingSpecies));
                var strikes = expected.GetProperty("impact_regions").EnumerateArray().Select(v => v.GetInt32()).ToArray();
                Assert.Equal(strikes, session.World.ImpactHistory.Select(hit => hit.Region).ToArray());
                Assert.Equal(strikes.Length, snapshot.ImpactCount);
                foreach (var (key, actual) in new[] { ("biomass", snapshot.Biomass),
                    ("sunlight", session.World.ImpactSunlightFraction), ("cooling_kelvin", session.World.ImpactCoolingKelvin) })
                {
                    double target = expected.GetProperty(key).GetDouble();
                    Assert.InRange(Math.Abs(target - actual), 0, Math.Max(absolute, relative * Math.Abs(target)));
                }
            }
        }
    }
}
