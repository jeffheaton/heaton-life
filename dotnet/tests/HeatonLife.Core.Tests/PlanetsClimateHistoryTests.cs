using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsClimateHistoryTests
    {
        [Fact]
        public void OneLargeTurnRecordsTheSharedClimateVector()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "planets", "climate-history", "params.json");
            using var document = JsonDocument.Parse(File.ReadAllText(path));
            var values = document.RootElement;
            var session = SolarFixture.Create(values.GetProperty("seed").GetInt32(), starter: values.GetProperty("starter").GetString()!);
            long through = values.GetProperty("samples").EnumerateArray().Max(row => row.GetProperty("year").GetInt64());
            session.AdvanceTo(through);
            var history = session.World.ClimateHistory;
            Assert.Equal(1 + through / 1_000_000, history.Count);
            foreach (var row in values.GetProperty("samples").EnumerateArray())
            {
                long year = row.GetProperty("year").GetInt64();
                var point = history.Single(s => s.Year == year);
                var life = session.World.BiosphereHistory.Single(s => s.Year == year);
                Assert.Equal(row.GetProperty("biomass").GetDouble(), life.Biomass, 12);
                Assert.Equal(row.GetProperty("living_species").GetInt32(), life.LivingSpecies);
                double carbon = row.GetProperty("microbial_carbon_metric_tons").GetDouble();
                Assert.InRange(Math.Abs(life.MicrobialCarbonMetricTons - carbon), 0, Math.Max(1e-10, 1e-11 * carbon));
                Assert.Equal(row.GetProperty("mean_temperature_k").GetDouble(), point.MeanTemperatureK, 8);
                Assert.Equal(row.GetProperty("carbon_dioxide_ppm").GetDouble(), point.CarbonDioxidePpm, 7);
                Assert.Equal(row.GetProperty("volcanic_release_ppm").GetDouble(), point.VolcanicReleasePpm, 8);
                Assert.Equal(row.GetProperty("volcanic_warming_k").GetDouble(), point.VolcanicWarmingK, 8);
            }
            var expected = values.GetProperty("events");
            var events = session.World.ClimateEvents;
            Assert.Equal(expected.GetArrayLength(), events.Count);
            int i = 0;
            foreach (var row in expected.EnumerateArray())
            {
                var change = events[i++];
                Assert.Equal(row.GetProperty("previous_year").GetInt64(), change.Before.Year);
                Assert.Equal(row.GetProperty("year").GetInt64(), change.After.Year);
                Assert.Equal(row.GetProperty("kind").GetString(), change.Kind);
                Assert.Equal(row.GetProperty("cause").GetString(), change.Cause);
                Assert.Equal(row.GetProperty("all_basins_vapor").GetBoolean(), change.AllBasinsVapor);
                Assert.Equal(row.GetProperty("biosphere_lost").GetBoolean(), change.BiosphereLost);
            }
        }

        [Fact]
        public void EruptionsReleaseAccumulatedGasAndOnlyTheResultingGreenhouseWarmsTheSurface()
        {
            var world = PlanetsSession.Create("solar-earth", 20005);
            world.AdvanceTo(218_000_000);
            var history = world.World.ClimateHistory;
            var pulses = history.Where(s => s.VolcanicReleasePpm > 0).ToArray();
            Assert.Equal(new long[] { 48_000_000, 132_000_000, 218_000_000 }, pulses.Select(p => p.Year));
            double volcanicSupply = CarbonCycle.Outgassing(world.InitialConditions);
            long ageAtLastRelease = 0;
            foreach (var pulse in pulses)
            {
                var before = history[(int)(pulse.Year / 1_000_000) - 1];
                double interval = (pulse.Year - ageAtLastRelease) / 1_000_000;
                Assert.Equal(.2 * interval * volcanicSupply, pulse.VolcanicReleasePpm, 8);
                double background = before.CarbonDioxidePpm + .8 * volcanicSupply;
                double result = 4 * Math.Log((background + pulse.VolcanicReleasePpm) / background) / Math.Log(2);
                Assert.Equal(result, pulse.VolcanicWarmingK, 10);
                double backgroundTemperatureChange = pulse.MeanTemperatureK - before.MeanTemperatureK
                    - (CarbonCycle.Warming(pulse.CarbonDioxidePpm) - CarbonCycle.Warming(before.CarbonDioxidePpm));
                Assert.InRange(backgroundTemperatureChange, -8, .1);
                ageAtLastRelease = pulse.Year;
            }
            Assert.All(history.Where(s => s.VolcanicReleasePpm == 0), s => Assert.Equal(0, s.VolcanicWarmingK));
        }

        [Fact]
        public void AnInactiveInteriorSuppliesNoEruptiveGasOrWarming()
        {
            var config = PlanetsSession.Create("solar-earth", 20005).InitialConditions;
            config.geological_activity = 0;
            var world = PlanetsSession.Create(config, 20005);
            world.AdvanceTo(218_000_000);
            Assert.All(world.World.ClimateHistory, sample =>
            {
                Assert.Equal(0, sample.VolcanicReleasePpm);
                Assert.Equal(0, sample.VolcanicWarmingK);
            });
            Assert.DoesNotContain(world.World.ClimateEvents, e => e.Cause == "volcanic_pulse");
        }

        [Fact]
        public void ReopeningAtTheOceanAndAdvancingMatchesTheLongTurn()
        {
            var one = PlanetsSession.Create("solar-earth", 20005);
            one.AdvanceTo(100_000_000);
            var small = PlanetsSession.Create("solar-earth", 20005);
            for (int i = 1; i <= 47; i++) small.AdvanceTo(i * 1_000_000);
            using var checkpoint = new MemoryStream();
            small.Save(checkpoint);
            checkpoint.Position = 0;
            var resumed = PlanetsSession.Load(checkpoint);
            Assert.DoesNotContain(resumed.World.ClimateEvents, e => e.After.Year == 48_000_000);
            for (int i = 48; i <= 100; i++) resumed.AdvanceTo(i * 1_000_000);
            Assert.Equal(one.World.ClimateHistory.ToArray(), resumed.World.ClimateHistory.ToArray());
            Assert.Equal(one.World.BiosphereHistory.ToArray(), resumed.World.BiosphereHistory.ToArray());
            Assert.Equal(one.World.ClimateEvents.ToArray(), resumed.World.ClimateEvents.ToArray());
        }

        [Theory]
        [InlineData("earth-modern")]
        [InlineData("earth-snowball")]
        public void DatedWorldTracksOnlyItsSurveyAndLaterObservations(string starter)
        {
            var session = PlanetStarters.Open(starter);
            long opening = session.AgeYears;
            var survey = Assert.Single(session.World.ClimateHistory);
            var openingLife = Assert.Single(session.World.BiosphereHistory);
            Assert.Equal(opening, openingLife.Year);
            AssertMatchesSnapshot(session, openingLife);
            Assert.True(openingLife.LivingSpecies > 0);
            Assert.Equal(opening, survey.Year);
            Assert.Equal(session.ObserveSurface().temperature_k.Average(), survey.MeanTemperatureK, 8);
            Assert.Empty(session.World.ClimateEvents);
            session.AdvanceTo(opening + 1);
            Assert.Single(session.World.ClimateHistory);
            if (openingLife.IntelligentPopulation > 0)
            {
                Assert.Equal(opening + 1, session.World.BiosphereHistory.Last().Year);
                AssertMatchesSnapshot(session, session.World.BiosphereHistory.Last());
            }
            else Assert.Single(session.World.BiosphereHistory);
            session.AdvanceTo(opening + 1_000_000);
            AssertMatchesSnapshot(session, session.World.BiosphereHistory.Last());
            Assert.Equal(2, session.World.ClimateHistory.Count);
            Assert.Equal(session.ObserveSurface().temperature_k.Average(), session.World.ClimateHistory[1].MeanTemperatureK, 8);
        }


        [Fact]
        public void LivingHistoryMatchesTheFullCensusThroughMicrobesExtinctionAndSettlement()
        {
            var session = PlanetsSession.Create("solar-earth", 20005);
            AssertMatchesSnapshot(session, Assert.Single(session.World.BiosphereHistory));
            var workshopYears = new System.Collections.Generic.HashSet<long>();
            session.World.FoodWeb!.Societies!.TradePracticeObserved += (year, _) => workshopYears.Add(year);
            long firstLink = -1;
            void ObserveLink(long year, PlanetsSettlement? endpoint)
            {
                if (endpoint == null) return;
                firstLink = year;
                session.World.DigitalNetworkObserved -= ObserveLink;
            }
            session.World.DigitalNetworkObserved += ObserveLink;
            for (int myr = 1; myr <= 4_540; myr++)
            {
                // Include early foraging shifts, which predate written trade records.
                while (session.World.NextCivilizationYear < myr * 1_000_000L)
                {
                    long due = session.World.NextCivilizationYear;
                    workshopYears.Add(due);
                    session.AdvanceTo(due);
                }
                session.AdvanceTo(myr * 1_000_000L);
                if (myr <= 100 || myr % 29 == 0 || myr == 4_540)
                    AssertMatchesSnapshot(session, session.World.BiosphereHistory.Last());
            }
            // Extra observations must correspond to actual work or a political episode.
            Assert.True(firstLink > 0);
            Assert.Contains(firstLink, workshopYears);
            var readings = session.World.BiosphereHistory;
            Assert.Equal(Enumerable.Range(0, 4_541).Select(t => t * 1_000_000L),
                readings.Where(r => r.Year % 1_000_000 == 0).Select(r => r.Year));
            Assert.Equal(readings.Count, readings.Select(r => r.Year).Distinct().Count());
            foreach (var reading in readings.Where(r => r.Year % 1_000_000 != 0 && !workshopYears.Contains(r.Year)))
                Assert.Contains(session.World.ConflictHistory, e => e.Year >= reading.Year && e.StartedYear <= reading.Year);
            Assert.Contains(session.World.BiosphereHistory, s => s.LivingSpecies > 3);
            var history = session.World.BiosphereHistory;
            var first = history.First(s => s.IntelligentPopulation > 0);
            Assert.NotEmpty(first.FirstIntelligentGroup);
            Assert.Equal(first.Year, first.FirstIntelligentYear);
            Assert.All(history.Where(s => s.Year < first.Year), s =>
            {
                Assert.Equal("", s.FirstIntelligentGroup);
                Assert.Equal(-1, s.FirstIntelligentYear);
            });
            Assert.All(history.Where(s => s.Year >= first.Year), s =>
            {
                Assert.Equal(first.FirstIntelligentGroup, s.FirstIntelligentGroup);
                Assert.Equal(first.Year, s.FirstIntelligentYear);
            });
        }

        [Fact]
        public void ModernMicrobialCarbonIsCalibratedToBacteriaAndArchaeaOnly()
        {
            var starter = PlanetStarters.All.Single(s => s.Id == "earth-modern");
            var session = PlanetStarters.Open(starter.Id);
            double carbon = Assert.Single(session.World.BiosphereHistory).MicrobialCarbonMetricTons;
            Assert.InRange(Math.Abs(carbon - 77e9), 0, 0.01);

            var config = starter.Config;
            var opening = config.opening!;
            opening.species = opening.species!.Where(s => s.group != "Bacteria" && s.group != "Archaea").ToArray();
            var otherLife = PlanetsSession.Create(config, starter.Seed);
            var sample = Assert.Single(otherLife.World.BiosphereHistory);
            Assert.True(sample.Biomass > 0 && sample.LivingSpecies > 0);
            Assert.Equal(0, sample.MicrobialCarbonMetricTons);
        }

        [Fact]
        public void UnclassifiedPrimaryCellsHaveCarbonBeforeTheyAreNamed()
        {
            var starter = PlanetStarters.All.Single(s => s.Id == "solar-earth");
            var world = new PlanetsEcology(starter.Config, 20005);
            world.AdvanceTo(47_000_000);
            var sample = world.BiosphereHistory.Last();
            Assert.Equal(0, sample.LivingSpecies);
            Assert.True(sample.MicrobialCarbonMetricTons > 0);
            Assert.Equal(sample.Biomass * (77e9 / 0.026245996719751606), sample.MicrobialCarbonMetricTons);
        }

        [Fact]
        public void CapturedCensusesPreservePastFramesAcrossPageBoundariesAndTailEdits()
        {
            var history = new PlanetsBiosphereLog();
            PlanetsBiosphereSample Point(int i) =>
                new PlanetsBiosphereSample(i, .4 * i, i / 41, i / 77, 73L * i, i < 99 ? "" : "Birds", i < 99 ? -1 : 99);
            var expected = Enumerable.Range(0, 2049).Select(Point).ToArray();
            foreach (var point in expected) history.Add(point);
            var first = history.Capture();
            history.RemoveLast();
            history.ReplaceLast(Point(27));
            var second = history.Capture();
            history.Add(Point(3000));
            history.ReplaceLast(Point(3001));
            Assert.Equal(Point(3001), history[2048]);
            Assert.Throws<ArgumentOutOfRangeException>(() => second[2048]);
            history.Clear();
            history.Add(Point(4000));
            Assert.Equal(expected, first.ToArray());
            Assert.Equal(Point(27), second[2047]);
            Assert.Equal(2048, second.Count);
            Assert.Equal(Point(4000), Assert.Single(history));
        }

        [Fact]
        public void OverlappingImpactsAndWinterLossesMatchTheCensusAndReplayAtEveryAge()
        {
            var session = PlanetStarters.Open("earth-modern");
            long opening = session.AgeYears;
            session.AdvanceTo(opening + 12);
            session.TriggerAsteroidImpact(1);
            var history = session.World.BiosphereHistory;
            Assert.Equal(new long[] { 0, 1, 10, 12 }, history.Select(point => point.Year - opening));
            Assert.True(history.Last().Biomass < history[0].Biomass);
            AssertMatchesSnapshot(session, history.Last());
            var captured = session.World.CaptureBiosphereHistory();
            var firstImpact = history.ToArray();
            session.TriggerAsteroidImpact(3);
            Assert.Equal(4, history.Count);
            AssertMatchesSnapshot(session, history.Last());
            for (long elapsed = 1; elapsed <= 20; elapsed++)
            {
                session.AdvanceTo(opening + 12 + elapsed);
                AssertMatchesSnapshot(session, history.Last());
                Assert.Equal(session.AgeYears, history.Last().Year);
            }
            session.AdvanceTo(opening + 55);
            Assert.Equal(firstImpact, captured.ToArray());
            Assert.Equal(25, history.Count);
            Assert.Equal(opening + 55, history.Last().Year);
            using var save = new MemoryStream();
            session.Save(save);
            save.Position = 0;
            var loaded = PlanetsSession.Load(save);
            Assert.Equal(history.ToArray(), loaded.World.BiosphereHistory.ToArray());
            Assert.Equal(history.Last().Biomass, loaded.Snapshot().Biomass);
        }

        private static void AssertMatchesSnapshot(PlanetsSession session, PlanetsBiosphereSample life)
        {
            var observation = session.Snapshot();
            Assert.Equal(observation.Biomass, life.Biomass);
            Assert.Equal(observation.IntelligentPopulation, life.IntelligentPopulation);
            Assert.Equal(observation.Groups.Sum(g => g.LivingSpecies), life.LivingSpecies);
            double primary = observation.Groups.Where(g => g.Group == "Bacteria" || g.Group == "Archaea").Sum(g => g.Biomass);
            double carbon = primary * (77e9 / 0.026245996719751606);
            Assert.InRange(Math.Abs(life.MicrobialCarbonMetricTons - carbon), 0, Math.Max(1e-9, carbon * 1e-11));
        }

        [Fact]
        public void CoarseDryGridReportsItsActualMeanAndCannotLoseAnOcean()
        {
            var config = new PlanetConfig { seed = 1, bands = 3, sectors = 6, water_inventory = 0 };
            var session = PlanetsSession.Create(config, 20005);
            session.AdvanceTo(200_000_000);
            Assert.Equal(session.ObserveSurface().temperature_k.Average(), session.World.ClimateHistory.Last().MeanTemperatureK, 9);
            Assert.DoesNotContain(session.World.ClimateEvents, e => e.AllBasinsVapor || e.BiosphereLost);
        }

        [Fact]
        public void ImpactWinterDefersTheClimateObservationToItsActualUpdate()
        {
            var session = PlanetsSession.Create("solar-earth", 20005);
            session.AdvanceTo(47_999_995);
            session.TriggerAsteroidImpact(0);
            session.AdvanceTo(48_000_000);
            Assert.Equal(47_000_000L, session.World.ClimateHistory.Last().Year);
            session.AdvanceTo(48_000_015);
            var point = session.World.ClimateHistory.Last();
            Assert.Equal(48_000_015L, point.Year);
            Assert.Equal(session.ObserveSurface().temperature_k.Average(), point.MeanTemperatureK, 8);
        }
    }
}
