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
        public void WetterFormationKeepsOriginalPlatePaths()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "water-delivery", "params.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var data = doc.RootElement;
            int seed = data.GetProperty("seed").GetInt32();
            string starter = data.GetProperty("starter").GetString()!;
            var original = SolarFixture.Create(seed, starter: starter);
            var current = PlanetsSession.Create(starter, seed);
            double tolerance = data.GetProperty("absolute_tolerance_km").GetDouble();
            int[] regions = data.GetProperty("regions").EnumerateArray().Select(r => r.GetInt32()).ToArray();
            foreach (var sample in data.GetProperty("samples").EnumerateArray())
            {
                foreach (var (prefix, session) in new[] { ("original_", original), ("", current) })
                {
                    session.AdvanceTo(sample.GetProperty("year").GetInt64());
                    double water = sample.GetProperty(prefix + "retained_km").GetDouble();
                    Assert.InRange(Math.Abs(water - session.SurfaceWaterInventory), 0, tolerance);
                    var surface = session.ObserveSurface();
                    Assert.Equal(sample.GetProperty(prefix + "exposed_regions").GetInt32(),
                        surface.water_depth_km.Count(depth => depth == 0));
                    for (int i = 0; i < regions.Length; i++)
                    {
                        double expected = sample.GetProperty("heights_km")[i].GetDouble();
                        Assert.InRange(Math.Abs(expected - surface.elevation_km[regions[i]]), 0, tolerance);
                    }
                }
                Assert.Equal(original.ObserveSurface().elevation_km, current.ObserveSurface().elevation_km);
            }
        }

        [Fact]
        public void ShortWorkshopsMatchTheSharedHistoryEvenWhenSkipped()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "civilization-clock", "params.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var data = doc.RootElement;
            PlanetsSession Create() => PlanetsSession.Create(data.GetProperty("starter").GetString()!,
                data.GetProperty("seed").GetInt32());
            static long? Year(JsonElement year) => year.ValueKind == JsonValueKind.Null ? null : year.GetInt64();
            var session = Create();
            Assert.Equal(PlanetsSession.Model, data.GetProperty("spec_version").GetString());
            int species = data.GetProperty("species").GetInt32();
            int region = data.GetProperty("region").GetInt32();
            long first = data.GetProperty("first_online").GetInt64();
            int exchanges = 0;
            foreach (var step in data.GetProperty("steps").EnumerateArray())
            {
                session.AdvanceTo(step.GetProperty("year").GetInt64());
                var view = session.Snapshot();
                Assert.Equal(Year(step.GetProperty("next")) ?? long.MaxValue, session.World.NextCivilizationYear);
                Assert.Equal(step.GetProperty("level").GetInt32(), view.CurrentLevel);
                Assert.Equal(step.GetProperty("knowledge").GetInt32(), view.KnowledgeLevel);
                Assert.Equal(step.GetProperty("peak").GetInt32(), view.PeakLevel);
                Assert.Equal(step.GetProperty("people").GetInt64(), view.IntelligentPopulation);
                var web = session.World.FoodWeb!;
                var pairs = step.GetProperty("pairs");
                Assert.Equal(pairs.GetArrayLength(), view.WorkingDigitalLinks);
                Assert.Equal(pairs.EnumerateArray().Select(pair => (pair[0].GetInt32(), pair[1].GetInt32())),
                    web.WorkingDigitalPairs());
                var home = web.Societies!.Settlements.Single(s => s.Region == region && s.SpeciesId == species);
                var communities = web.Societies.Settlements
                    .Where(s => s.SpeciesId == species && s.CivilizationId == home.CivilizationId).ToArray();
                var expected = step.GetProperty("communities");
                Assert.Equal(expected.GetArrayLength(), communities.Length);
                for (int i = 0; i < communities.Length; i++)
                {
                    var site = communities[i];
                    var community = expected[i];
                    Assert.Equal(community.GetProperty("region").GetInt32(), site.Region);
                    Assert.Equal(community.GetProperty("civilization").GetInt32(), site.CivilizationId);
                    Assert.Equal(community.GetProperty("level").GetInt32(), site.CurrentLevel);
                    Assert.Equal(community.GetProperty("tools").GetInt32(), site.WorkingToolUses);
                    Assert.Equal(community.GetProperty("teams").GetInt32(), site.SuccessfulTeams);
                    Assert.Equal(community.GetProperty("harvests").GetInt32(), site.ProductiveHarvests);
                    Assert.Equal(community.GetProperty("helpers").GetDouble(), site.TrainedHelpers);
                    Assert.Equal(community.GetProperty("catch").GetDouble(), site.CooperativeCatch);
                    Assert.Equal(community.GetProperty("cost").GetDouble(), site.CooperativeCost);
                    Assert.Equal(community.GetProperty("nursery").GetDouble(), site.Nursery);
                    if (site.CurrentLevel >= 3)
                    {
                        Assert.True(site.WorkingToolUses >= 2);
                        Assert.True(site.SuccessfulTeams >= 2);
                        Assert.True(site.ProductiveHarvests >= 2);
                    }
                }
                if (session.AgeYears >= first && session.AgeYears <= first + 164)
                {
                    // Do not count a retained display level as a new message.
                    var peer = web.Societies.SiteInRegion(home, home.Industry.LastPacketPeer);
                    Assert.NotNull(peer);
                    Assert.NotSame(home, peer);
                    void CheckMessage(PlanetsSettlement sender, PlanetsSettlement receiver)
                    {
                        var port = sender.Industry;
                        Assert.Equal(session.AgeYears, port.LastMessageYear);
                        Assert.True(port.PowerConsumed > 0 && port.ComputerOperations > 0);
                        Assert.True(port.PacketsSent > 0 && port.PacketsReceived > 0);
                        Assert.Equal(receiver.Region, port.LastPacketPeer);
                        Assert.True(port.SentPacketValue > 0);
                        Assert.Equal(port.SentPacketValue, receiver.Industry.LastPacketValue);
                    }
                    CheckMessage(home, peer);
                    CheckMessage(peer, home);
                    if (exchanges < 11) Assert.Equal(first + exchanges, session.AgeYears);
                    exchanges++;
                }
                var granary = step.GetProperty("granary");
                var farm = home.Industry.Records != null ? home : null;
                if (granary.ValueKind == JsonValueKind.Null) Assert.Null(farm);
                else
                {
                    Assert.NotNull(farm);
                    var records = farm.Industry.Records!;
                    Assert.Equal(granary.GetProperty("level").GetInt32(), farm.CurrentLevel);
                    Assert.Equal(granary.GetProperty("knowledge").GetInt32(), farm.KnowledgeLevel);
                    Assert.Equal(granary.GetProperty("lessons").GetInt32(), records.GranaryLessons);
                    Assert.Equal(granary.GetProperty("stored").GetDouble(), records.StoredRations);
                    Assert.Equal(granary.GetProperty("issued").GetDouble(), records.IssuedRations);
                    Assert.Equal(granary.GetProperty("operating").GetBoolean(), records.OperatingGranary);
                    Assert.Equal(granary.GetProperty("trades").GetInt32(), farm.Industry.RecordedTrades);
                    Assert.Equal(granary.GetProperty("operating_accounts").GetBoolean(), farm.Industry.OperatingAccounts);
                    Assert.Equal(granary.GetProperty("research_labor").GetDouble(), farm.Industry.ResearchLabor);
                    Assert.Equal(granary.GetProperty("confirmed_predictions").GetInt32(), farm.Industry.ConfirmedPredictions);
                }
                var terminals = step.GetProperty("terminals").EnumerateArray().Select(t => (
                    t.GetProperty("region").GetInt32(), t.GetProperty("species").GetInt32(), t.GetProperty("level").GetInt32(),
                    t.GetProperty("knowledge").GetInt32(), Year(t.GetProperty("first_terminal_year")),
                    Year(t.GetProperty("first_operator_year")), Year(t.GetProperty("last_exchange_year")),
                    t.GetProperty("operating").GetBoolean()));
                Assert.Equal(terminals, web.Societies!.Settlements
                    .Where(s => s.SpeciesId == species && s.Industry.RegionalPort != null)
                    .Select(s =>
                    {
                        var port = s.Industry.RegionalPort!;
                        return (s.Region, s.SpeciesId, s.CurrentLevel, s.KnowledgeLevel,
                            port.FirstTerminalYear, port.FirstOperatorYear, s.Industry.LastMessageYear, port.Operating);
                    }));
                var workshop = home.Industry;
                var science = step.GetProperty("workshop");
                Assert.Equal(science.GetProperty("trades").GetInt32(), workshop.RecordedTrades);
                Assert.Equal(science.GetProperty("operating_accounts").GetBoolean(), workshop.OperatingAccounts);
                Assert.Equal(science.GetProperty("research_labor").GetDouble(), workshop.ResearchLabor);
                Assert.Equal(science.GetProperty("experiments").GetInt32(), workshop.Experiments);
                Assert.Equal(science.GetProperty("confirmed_predictions").GetInt32(), workshop.ConfirmedPredictions);
                var school = workshop.School;
                var lab = step.GetProperty("laboratory");
                if (lab.ValueKind == JsonValueKind.Null) Assert.Null(school);
                else
                {
                    Assert.NotNull(school);
                    Assert.Equal(lab.GetProperty("funded").GetInt32(), school.ClassesFunded);
                    Assert.Equal(lab.GetProperty("graduated").GetInt32(), school.ClassesGraduated);
                    Assert.Equal(lab.GetProperty("local_experiments").GetInt32(), school.LocalExperiments);
                    Assert.Equal(lab.GetProperty("specimens").GetInt32(), school.SamplesReceived);
                    Assert.Equal(lab.GetProperty("records").GetInt32(), school.RecordsReceived);
                    Assert.Equal(lab.GetProperty("local_assays_of_imports").GetInt32(), school.ImportedAssays);
                    Assert.Equal(lab.GetProperty("joint_tests").GetInt32(), school.RemoteTests);
                    Assert.Equal(lab.GetProperty("accepted_joints").GetInt32(), school.AcceptedJoints);
                }
            }

            Assert.Equal(14, exchanges); // Opening through year 10, then years 23, 100 and 164.
            Assert.Equal(9, session.Snapshot().PeakLevel);
            Assert.Equal(0, session.Snapshot().WorkingDigitalLinks);
            var jump = Create();
            jump.AdvanceTo(session.AgeYears);
            Assert.Equal(session.World.BiosphereHistory, jump.World.BiosphereHistory);
            Assert.Equal(JsonSerializer.Serialize(session.Snapshot()), JsonSerializer.Serialize(jump.Snapshot()));
            Assert.Equal(session.World.NextCivilizationYear, jump.World.NextCivilizationYear);
        }

        [Fact]
        public void ClockAndImpactMatchSharedReference()
        {
            var path = Path.Combine(TestPaths.VectorRoot(), "planets", "clock-and-impact", "params.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var vector = doc.RootElement;
            var rules = vector.GetProperty("spec_version").GetString()!;
            var session = SolarFixture.Create(vector.GetProperty("seed").GetInt32(), rules,
                vector.GetProperty("starter").GetString()!);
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
