using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsOrbitTests
    {
        [Fact]
        public void NativeLibrariesAgreeOnEveryCraftAndInventoryMessage()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "orbits", "params.json");
            using var data = JsonDocument.Parse(File.ReadAllText(path));
            Assert.Equal(PlanetsSession.Model, data.RootElement.GetProperty("spec_version").GetString());
            foreach (var test in data.RootElement.GetProperty("cases").EnumerateArray())
            {
                var world = PlanetsSession.Create(test.GetProperty("starter").GetString()!, test.GetProperty("seed").GetInt32());
                foreach (var step in test.GetProperty("steps").EnumerateArray())
                {
                    world.AdvanceTo(step.GetProperty("year").GetInt64());
                    Assert.Equal(step.GetProperty("satellites").EnumerateArray().Select(s =>
                        (s[0].GetInt32(), s[1].GetInt32(), s[2].GetInt32(), s[3].GetInt64(), s[4].GetInt64(), s[5].GetBoolean())),
                        world.Satellites.Select(s => (s.CivilizationId, s.Slot, s.Region, s.LaunchYear, s.RetirementYear, s.Active)));
                    Assert.Equal(step.GetProperty("links").EnumerateArray().Select(s =>
                        (s[0].GetInt32(), s[1].GetInt32(), s[2].GetInt32(), s[3].GetInt32(), s[4].GetInt32())),
                        world.SatelliteLinks.Select(s => (s.CivilizationId, s.From, s.To, s.Sent, s.Received)));
                    Assert.All(world.SatelliteLinks, l => Assert.Equal(world.AgeYears, l.Year));
                }
                Assert.Equal(test.GetProperty("events").EnumerateArray().Select(s =>
                    (s[0].GetInt64(), s[1].GetInt32(), s[2].GetString()!, s[3].GetInt32())),
                    world.SatelliteHistory.Select(s => (s.Year, s.CivilizationId, s.Phase, s.Region)));
            }
        }

        [Fact]
        public void NativeLibrariesRecordTheSamePaidAssistanceAndCanReopenIt()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "satellite-coordination", "params.json");
            using var data = JsonDocument.Parse(File.ReadAllText(path));
            Assert.Equal(PlanetsSession.Model, data.RootElement.GetProperty("spec_version").GetString());
            foreach (var test in data.RootElement.GetProperty("cases").EnumerateArray())
            {
                var world = PlanetsSession.Create(test.GetProperty("starter").GetString()!, test.GetProperty("seed").GetInt32());
                var disaster = test.GetProperty("disaster").GetString()!;
                if (disaster.Length > 0)
                    world.TriggerDisaster(disaster, test.GetProperty("region").GetInt32(), test.GetProperty("setting").GetInt32());
                foreach (var step in test.GetProperty("checks").EnumerateArray())
                {
                    world.AdvanceTo(world.OpeningYear + step.GetProperty("offset").GetInt64());
                    Assert.Equal(step.GetProperty("links").GetInt32(), world.Snapshot().WorkingDigitalLinks);
                    Assert.Equal(step.GetProperty("actions").EnumerateArray().Select(a =>
                        (a[0].GetInt32(), a[1].GetString()!, a[2].GetInt64(), a[3].GetInt64(), a[4].GetInt32(),
                            a[5].GetInt32(), a[6].GetInt64(), a[7].GetInt32(), a[8].GetInt32())),
                        world.SatelliteBenefits.Select(u => (u.CivilizationId, u.Kind, u.Count, u.FirstYear,
                            u.FirstFrom, u.FirstTo, u.Year, u.From, u.To)));
                    using var cache = new MemoryStream();
                    world.WriteResumeState(new BinaryWriter(cache));
                    cache.Position = 0;
                    var restored = PlanetsSession.ReadResumeState(new BinaryReader(cache));
                    SameSpaceflight(world, restored);
                    world = restored;
                }
                using var save = new MemoryStream();
                world.Save(save);
                save.Position = 0;
                SameSpaceflight(world, PlanetsSession.Load(save));
            }
        }

        private static void SameSpaceflight(PlanetsSession a, PlanetsSession b)
        {
            Assert.Equal(a.AgeYears, b.AgeYears);
            Assert.Equal(a.Satellites, b.Satellites);
            Assert.Equal(a.SatelliteBenefits, b.SatelliteBenefits);
            Assert.Equal(a.SatelliteLinks, b.SatelliteLinks);
            Assert.Equal(a.SatelliteHistory.ToArray(), b.SatelliteHistory.ToArray());
        }

        [Fact]
        public void PaidReplacementIsIndependentOfStepSizeAndResume()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var one = session.RestartFromFormation();
            long start = session.AgeYears;
            var opening = session.Satellites;
            Assert.Equal(48, opening.Length);
            foreach (long offset in new long[] { 1, 23, 24, 30, 38, 100, 10_000 })
                session.AdvanceTo(start + offset);
            one.AdvanceTo(session.AgeYears);
            SameSpaceflight(session, one);
            Assert.All(opening, s => Assert.True(s.Commissioned));
            Assert.Equal(48, one.Satellites.Length);
            Assert.All(one.Satellites, s => Assert.True(!s.Commissioned && s.LaunchYear > start));
            Assert.Equal(24, one.SatelliteLinks.Length);
            Assert.All(one.SatelliteHistory, e => Assert.Equal("survey", e.Phase));
            using var cache = new MemoryStream();
            session.WriteResumeState(new BinaryWriter(cache));
            cache.Position = 0;
            var loaded = PlanetsSession.ReadResumeState(new BinaryReader(cache));
            SameSpaceflight(session, loaded);
            foreach (var world in new[] { session, loaded })
            {
                world.TriggerDisaster("solar_storm", setting: 2);
                Assert.Empty(world.SatelliteLinks);
                Assert.Equal(48, world.Satellites.Length);
                Assert.Equal(6, world.SatelliteHistory.Count(e => e.Phase == "offline"));
                world.AdvanceTo(start + 10_010);
                Assert.NotEmpty(world.SatelliteLinks);
                Assert.Contains(world.SatelliteHistory, e => e.Phase == "restored");
            }
            SameSpaceflight(session, loaded);
        }

        [Fact]
        public void LossOfGroundControlLeavesSilentCraftAndReplayPreservesTheirLifetime()
        {
            const long date = 1_395_010_851;
            var world = PlanetsSession.Create("solar-earth", 20005);
            world.AdvanceTo(date);
            var ships = world.Satellites;
            Assert.Equal(8, ships.Length);
            Assert.Equal(3, world.SatelliteLinks.Length);
            Assert.Contains(world.SatelliteLinks, link => link.From == 694 && link.To == 696);
            world.TriggerDisaster("nuclear_war", setting: 2);
            Assert.All(ships, s => Assert.True(s.Active));
            Assert.All(world.Satellites, s => Assert.False(s.Active));
            Assert.Empty(world.SatelliteLinks);
            Assert.Equal(date, world.SatelliteHistory.Last(e => e.Phase == "offline").Year);
            long end = ships.Max(s => s.RetirementYear);
            world.AdvanceTo(end - 1);
            Assert.Single(world.Satellites);
            using var save = new MemoryStream();
            world.Save(save);
            save.Position = 0;
            SameSpaceflight(world, PlanetsSession.Load(save));
            world.AdvanceTo(end);
            Assert.Empty(world.Satellites);
            Assert.Contains(world.SatelliteHistory, e => e.Phase == "last_retired" && e.Year == end && e.CivilizationId == 7);
            var rewound = world.ReplayTo(date, includeActionsAtYear: false);
            Assert.Equal(ships, rewound.Satellites);
            Assert.Equal(3, rewound.SatelliteLinks.Length);
        }
    }
}
