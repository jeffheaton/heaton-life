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
        public void MigrationAndIndependentTownsMatchTheSharedMap()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "civilization-clock", "params.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var data = doc.RootElement;
            var world = PlanetsSession.Create(data.GetProperty("starter").GetString()!,
                data.GetProperty("seed").GetInt32());
            int species = data.GetProperty("species").GetInt32();
            foreach (var step in data.GetProperty("range").EnumerateArray())
            {
                world.AdvanceTo(step.GetProperty("year").GetInt64());
                var land = world.InspectRegions().Where(r => r.DepthKm <= 0).ToArray();
                Assert.Equal(step.GetProperty("occupied").EnumerateArray().Select(r => r.GetInt32()),
                    land.Where(r => r.Populations.Any(p => p.SpeciesId == species && p.Individuals > 0))
                        .Select(r => r.Region));
                var towns = land.SelectMany(r => r.Settlements).Where(t =>
                    t.SpeciesId == species && t.Inhabitants > 0 && t.CurrentLevel > 0);
                Assert.Equal(step.GetProperty("towns").EnumerateArray()
                        .Select(t => (t[0].GetInt32(), t[1].GetInt32(), t[2].GetInt32())),
                    towns.Select(t => (t.Region, t.CivilizationId, t.CurrentLevel)));
            }
        }

        private static void CheckPackets(PlanetsSession session, int species)
        {
            var web = session.World.FoodWeb!;
            // Check the actual endpoints, even if the original farming settlement is offline.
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
            foreach (var (from, to) in web.WorkingDigitalPairs())
            {
                var origin = web.Societies!.Settlements.Single(t => t.Region == from && t.SpeciesId == species);
                var peer = web.Societies.SiteInRegion(origin, to);
                Assert.NotNull(peer);
                Assert.NotSame(origin, peer);
                CheckMessage(origin, peer);
                CheckMessage(peer, origin);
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
            long outage = data.GetProperty("first_outage").GetInt64();
            long recovery = data.GetProperty("first_recovery").GetInt64();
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
                var local = view.Settlements.Single(t => t.Region == region && t.SpeciesId == species);
                var rates = step.GetProperty("local");
                Assert.Equal(rates.GetProperty("residents").GetInt64(), local.Inhabitants);
                Assert.Equal(rates.GetProperty("capacity").GetInt64(), local.CarryingCapacity);
                Assert.Equal(rates.GetProperty("births").GetDouble(), local.BirthsPerThousand, 12);
                Assert.Equal(rates.GetProperty("deaths").GetDouble(), local.DeathsPerThousand, 12);
                Assert.Equal(rates.GetProperty("reserve").GetDouble(), local.PlanetaryReadiness, 12);
                Assert.Equal(rates.GetProperty("ready").GetBoolean(), local.PlanetaryLinkReady);
                Assert.Equal(rates.GetProperty("coordinated_links").GetInt32(), local.CoordinatedLinks);
                Assert.Equal(rates.GetProperty("coordinated_reach").GetInt32(), local.CoordinatedReach);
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
                bool online = (session.AgeYears >= first && session.AgeYears < outage) || session.AgeYears >= recovery;
                Assert.Equal(online, pairs.GetArrayLength() > 0);
                if (online)
                {
                    CheckPackets(session, species);
                    if (exchanges < 2) Assert.Equal(first + exchanges, session.AgeYears);
                    else if (exchanges == 3) Assert.Equal(outage - 1, session.AgeYears);
                    else if (exchanges >= 4 && exchanges < 22) Assert.Equal(recovery + exchanges - 4, session.AgeYears);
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

            Assert.True(exchanges >= 31); // Opening, 18 consecutive years of recovery and later maintenance.
            Assert.Contains(data.GetProperty("steps").EnumerateArray(), step => step.GetProperty("year").GetInt64() == outage - 1);
            Assert.Equal(10, session.Snapshot().PeakLevel);
            Assert.Equal(1, session.Snapshot().WorkingDigitalLinks);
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

        [Fact]
        public void SharedShoreKilnSuppliesSubmergedGenerators()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "shore-industry", "params.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var shore = doc.RootElement;
            Assert.Equal(PlanetsSession.Model, shore.GetProperty("spec_version").GetString());
            var session = PlanetsSession.Create(shore.GetProperty("starter").GetString()!,
                shore.GetProperty("seed").GetInt32());
            int civilization = shore.GetProperty("civilization").GetInt32();
            int species = shore.GetProperty("species").GetInt32();
            int region = shore.GetProperty("region").GetInt32();
            foreach (var step in shore.GetProperty("steps").EnumerateArray())
            {
                session.AdvanceTo(step.GetProperty("year").GetInt64());
                var view = session.Snapshot();
                var town = session.World.FoodWeb!.Societies!.Settlements.Single(t =>
                    t.CivilizationId == civilization && t.Region == region);
                Assert.Equal(species, town.SpeciesId);
                Assert.Equal(step.GetProperty("colonies").EnumerateArray().Select(t =>
                    (t[0].GetInt32(), t[1].GetInt32(), t[2].GetInt32(), t[3].GetInt64())),
                    view.Settlements.Where(t => t.SpeciesId == species && t.FoundedByMigrants)
                        .Select(t => (t.Region, t.CivilizationId, t.CurrentLevel, t.Inhabitants)));
                Assert.Equal(step.GetProperty("level").GetInt32(), town.CurrentLevel);
                Assert.Equal(step.GetProperty("peak").GetInt32(), town.PeakLevel);
                Assert.Equal(step.GetProperty("world_level").GetInt32(), view.CurrentLevel);
                Assert.Equal(step.GetProperty("world_peak").GetInt32(), view.PeakLevel);
                var kiln = town.Industry.Metalworking!;
                var ledger = town.Industry.ElectricalMaterials!;
                Assert.Equal(shore.GetProperty("shore_region").GetInt32(), kiln.ShoreRegion);
                var first = step.GetProperty("first_firing");
                Assert.Equal(first.ValueKind == JsonValueKind.Null ? null : first.GetInt64(), kiln.FirstFiringYear);
                Assert.Equal(step.GetProperty("first_generator").GetInt64(), ledger.FirstGeneratorYear);
                Assert.Equal(step.GetProperty("freight").GetDouble(), kiln.ShoreFreightUsed);
                Assert.Equal(step.GetProperty("fuel_gathered").GetDouble(), kiln.FuelGathered);
                Assert.Equal(step.GetProperty("fuel_burned").GetDouble(), kiln.FuelBurned);
                Assert.Equal(step.GetProperty("fired").GetDouble(), kiln.FiredCeramic);
                Assert.Equal(step.GetProperty("stock").GetDouble(), kiln.InsulatorMass);
                Assert.Equal(step.GetProperty("used").GetDouble(), ledger.InsulationMass);
                Assert.Equal(step.GetProperty("unfilled").GetDouble(), ledger.UnfilledInsulator);
                Assert.Equal(step.GetProperty("bought").GetDouble(), ledger.InsulatorBought);
                Assert.Equal(step.GetProperty("sold").GetDouble(), ledger.InsulatorSold);
                if (town.PeakLevel < 8)
                {
                    Assert.Equal(0, ledger.InsulatorBought);
                    Assert.Equal(0, ledger.InsulatorSold);
                }
                var smelt = step.GetProperty("first_smelt");
                Assert.Equal(smelt.ValueKind == JsonValueKind.Null ? null : smelt.GetInt64(), kiln.FirstSmeltYear);
                Assert.Equal(step.GetProperty("smelted").GetDouble(), kiln.SmeltedMetal);
                Assert.Equal(step.GetProperty("recycled").GetDouble(), kiln.RecycledMetal);
                Assert.Equal(step.GetProperty("conductors").GetDouble(), kiln.ConductorMass);
                Assert.Equal(step.GetProperty("operations").GetInt32(), town.Industry.ComputerOperations);
                var pairs = step.GetProperty("pairs");
                Assert.Equal(pairs.GetArrayLength(), view.WorkingDigitalLinks);
                Assert.Equal(pairs.EnumerateArray().Select(pair => (pair[0].GetInt32(), pair[1].GetInt32())),
                    session.World.FoodWeb.WorkingDigitalPairs());
                CheckPackets(session, species);
                Assert.Equal(step.GetProperty("power").GetDouble(), town.Industry.PowerGenerated);
            }
            var expeditions = session.World.FoodWeb!.Societies!.Migrations.Where(m => m.SpeciesId == species && m.IsFounding);
            Assert.Equal(shore.GetProperty("expeditions").EnumerateArray().Select(m =>
                (m[0].GetInt64(), m[1].GetInt32(), m[2].GetInt32(), m[3].GetInt64(), m[4].GetInt64(), m[5].GetInt64())),
                expeditions.Select(m => (m.Year, m.FromRegion, m.ToRegion, m.TargetBefore, m.Individuals, m.TargetAfter)));
        }
    }
}
