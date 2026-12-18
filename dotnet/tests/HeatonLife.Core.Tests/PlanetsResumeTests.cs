using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Threading;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsResumeTests
    {
        private static PlanetsSession Resume(PlanetsSession live)
        {
            using var stream = new MemoryStream();
            using (var writer = new BinaryWriter(stream, Encoding.UTF8, leaveOpen: true))
                live.WriteResumeState(writer);
            stream.Position = 0;
            using var reader = new BinaryReader(stream);
            var restored = PlanetsSession.ReadResumeState(reader);
            Assert.Equal(stream.Length, stream.Position);
            Assert.Equal(live.AgeYears, restored.AgeYears);
            return restored;
        }

        private static void Same<T>(T expected, T actual) =>
            Assert.Equal(JsonSerializer.Serialize(expected), JsonSerializer.Serialize(actual));

        private static void Compare(PlanetsSession live, PlanetsSession restored, long year)
        {
            live.AdvanceTo(year);
            restored.AdvanceTo(year);
            Same(live.Snapshot(), restored.Snapshot());
            Assert.Equal(live.World.ClimateHistory, restored.World.ClimateHistory);
            Assert.Equal(live.World.BiosphereHistory, restored.World.BiosphereHistory);
            using var a = new MemoryStream();
            using var b = new MemoryStream();
            live.Save(a);
            restored.Save(b);
            Assert.Equal(a.ToArray(), b.ToArray());
        }

        [Fact]
        public void OpenClaimKeepsItsCanalAndCountsLaterDeathsAndMoves()
        {
            var live = PlanetsSession.Create("earth-modern", 58104);
            live.ApplyExchange("divert_freshwater", 5665, 5664, percent: 50);
            foreach (int region in new[] { 5665, 5664 })
            {
                live.SetWaterRelief(region, false);
                live.TriggerDisaster("megadrought", region);
            }
            live.AdvanceTo(live.OpeningYear + 1);
            Assert.Equal("claim", live.World.WaterDisputeHistory.Last().Phase);
            var restored = Resume(live);
            Compare(live, restored, live.OpeningYear + 2);
            Assert.Equal("conflict", restored.World.WaterDisputeHistory.Last().Phase);
            Compare(live, restored, live.OpeningYear + 40);
            Same(live.World.WaterRequestHistory, restored.World.WaterRequestHistory);
            Same(live.World.WaterDisputeHistory, restored.World.WaterDisputeHistory);
            Assert.Equal(live.World.Exchanges.Single().Amount, restored.World.Exchanges.Single().Amount);
        }

        [Fact]
        public void SolarStormRepairsTheOriginalTerminalsAndUpdatesTheOutageHistory()
        {
            var live = PlanetsSession.Create("earth-modern", 58104);
            var storm = live.TriggerDisaster("solar_storm", setting: 2);
            var restored = Resume(live);
            var outages = Assert.Single(restored.World.DisasterHistory).SolarStorm!.Settlements;
            Assert.Contains(outages, s => !s.IsPoweredAt(storm.Year));
            foreach (int offset in new[] { 1, 3, 5 })
            {
                Compare(live, restored, storm.Year + offset);
                Same(storm.PowerOutages, outages);
                Assert.Equal(storm.PowerOutages.Select(s => s.IsPoweredAt(live.AgeYears)),
                    outages.Select(s => s.IsPoweredAt(restored.AgeYears)));
            }
            Assert.All(outages, s => Assert.True(s.IsPoweredAt(restored.AgeYears)));
        }

        [Fact]
        public void PartialIntervalKeepsPackedHistoryAndFutureEvolution()
        {
            var live = PlanetsSession.Create("solar-earth", 20005);
            live.AdvanceTo(1_250_000_123);
            Assert.True(live.World.BiosphereHistory.Count > 1024);
            var restored = Resume(live);
            Compare(live, restored, 1_260_000_321);
            Same(live.InspectRegions(), restored.InspectRegions());
            Same(live.World.ClimateEvents, restored.World.ClimateEvents);
        }

        [Fact]
        public void CanceledAndWrongVersionImagesAreRejected()
        {
            var live = PlanetsSession.Create("solar-earth", 30048);
            var canceled = new CancellationToken(true);
            using var stream = new MemoryStream();
            using var writer = new BinaryWriter(stream, Encoding.UTF8, leaveOpen: true);
            Assert.Throws<OperationCanceledException>(() => live.WriteResumeState(writer, canceled));
            Assert.Equal(0, stream.Length);
            writer.Write("obsolete");
            writer.Flush();
            stream.Position = 0;
            using var reader = new BinaryReader(stream);
            Assert.Throws<OperationCanceledException>(() => PlanetsSession.ReadResumeState(reader, canceled));
            Assert.Equal(0, stream.Position);
            Assert.Throws<InvalidDataException>(() => PlanetsSession.ReadResumeState(reader));
        }
    }
}
