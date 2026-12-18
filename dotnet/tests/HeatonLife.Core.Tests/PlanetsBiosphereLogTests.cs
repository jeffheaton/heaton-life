using System;
using System.Collections.Generic;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Lossless date and census storage required by spec/planets.md.</summary>
    public class PlanetsBiosphereLogTests
    {
        private static PlanetsBiosphereSample Reading(int i)
        {
            // Exercise byte boundaries, zero-width blocks, signed zeros,
            // a carbon change without any other census change, and high bits.
            int width = (i / 32) % 9;
            long bits = width == 0 || i % 32 == 0 ? 0 : -1L >>> (64 - width * 8);
            double mass = BitConverter.Int64BitsToDouble(bits);
            double carbon = i % 2 == 0 ? 0.0 : -0.0;
            return new PlanetsBiosphereSample(bits, mass, i / 77, carbon, bits,
                i < 751 ? "" : "Mammals", i < 751 ? -1 : 4_500_000_000);
        }

        private static void Check(PlanetsBiosphereSample expected, PlanetsBiosphereSample actual)
        {
            Assert.Equal(expected.Year, actual.Year);
            Assert.Equal(BitConverter.DoubleToInt64Bits(expected.Biomass), BitConverter.DoubleToInt64Bits(actual.Biomass));
            Assert.Equal(BitConverter.DoubleToInt64Bits(expected.MicrobialCarbonMetricTons),
                BitConverter.DoubleToInt64Bits(actual.MicrobialCarbonMetricTons));
            Assert.Equal(expected.IntelligentPopulation, actual.IntelligentPopulation);
            Assert.Equal(expected.LivingSpecies, actual.LivingSpecies);
            Assert.Equal(expected.FirstIntelligentGroup, actual.FirstIntelligentGroup);
            Assert.Equal(expected.FirstIntelligentYear, actual.FirstIntelligentYear);
        }

        [Fact]
        public void ReadersCanSwitchPagesAndWorldsWithoutSharingDecoderState()
        {
            const int count = 3072;
            var first = new PlanetsBiosphereLog();
            var second = new PlanetsBiosphereLog();
            for (int i = 0; i <= count; i++)
            {
                first.Add(Reading(i));
                second.Add(Reading(count - i));
            }
            var a = first.Capture();
            var b = second.Capture();
            System.Threading.Tasks.Parallel.For(0, 4, worker =>
            {
                for (int i = 0; i < count; i += 2)
                {
                    int index = (i + worker * 1024) % count;
                    Check(Reading(index), a[index]);
                    Check(Reading(index + 1), a[index + 1]);
                    Check(Reading(count - index), b[index]);
                    Check(Reading(count - index - 1), b[index + 1]);
                    Check(Reading(index), a[index]);
                }
            });
        }

        [Fact]
        public void UnalignedColumnsRoundTripEveryBitWidthIncludingSignedExtremes()
        {
            var log = new PlanetsBiosphereLog();
            var expected = new List<PlanetsBiosphereSample>();
            for (int width = 0; width <= 64; width++)
            {
                ulong mask = width == 0 ? 0 : ulong.MaxValue >> (64 - width);
                for (int i = 0; i < 32; i++)
                {
                    // Keep the total stride odd so each column starts at all
                    // eight bit offsets. Include both ends of the signed range.
                    ulong delta = i == 0 ? 0 : i == 1 ? mask : unchecked((ulong)i * 0x9e3779b97f4a7c15UL) & mask;
                    long bits = unchecked(long.MinValue + (long)delta);
                    long date = i % 2;
                    var sample = new PlanetsBiosphereSample(date, BitConverter.Int64BitsToDouble(bits),
                        1, 1, bits);
                    expected.Add(sample);
                    log.Add(sample);
                }
            }
            // Seal the block containing the full 64-bit range before reading.
            while (log.Count <= 3072) log.Add(Reading(0));
            for (int i = expected.Count - 1; i >= 0; i--) Check(expected[i], log[i]);
        }

        [Fact]
        public void PageBoundsPreserveEarliestTiesAndDoNotIncludeTheLiveTail()
        {
            var log = new PlanetsBiosphereLog();
            for (int i = 0; i < 2049; i++)
            {
                int offset = i % 1024;
                long people = offset == 1 ? 0 : offset == 4 ? (1L << 53) + 1 : 1L << 53;
                log.Add(new PlanetsBiosphereSample(5_000_000_000L + i, 0, offset % 10, 10 - offset % 10, people));
            }
            var frame = log.Capture();
            Assert.False(PlanetsBiosphereRange.TryGet(frame, -1, out _));
            Assert.False(PlanetsBiosphereRange.TryGet(frame, 1, out _));
            Assert.False(PlanetsBiosphereRange.TryGet(frame, 2048, out _));
            Assert.True(PlanetsBiosphereRange.TryGet(frame, 1024, out var bounds));
            Assert.Equal(5_000_001_024, bounds.FirstYear);
            Assert.Equal(5_000_002_047, bounds.LastYear);
            Assert.Equal(2047, bounds.LastIndex);
            Assert.Equal(1024, bounds.FewestSpecies);
            Assert.Equal(1033, bounds.MostSpecies);
            Assert.Equal(1033, bounds.LeastMicrobialCarbon);
            Assert.Equal(1024, bounds.MostMicrobialCarbon);
            Assert.Equal(1025, bounds.SmallestPopulation);
            Assert.Equal(1024, bounds.LargestPopulation);
            log.RemoveLast();
            Assert.False(PlanetsBiosphereRange.TryGet(log, 1024, out _));
            Assert.True(PlanetsBiosphereRange.TryGet(frame, 1024, out _));
        }

        [Fact]
        public void PublishedFramesKeepOldPagesWhenAnotherGroupIsOpenedAndRolledBack()
        {
            var history = new PlanetsBiosphereLog();
            const int boundary = 256 * 1024;
            for (int i = 0; i < boundary + 1024; i++) history.Add(Reading(i));
            var fullGroup = history.Capture();
            history.Add(Reading(history.Count));
            var another = history.Capture();
            for (int i = 0; i < 1025; i++) history.RemoveLast();
            history.ReplaceLast(Reading(109));
            history.Add(Reading(113));
            Check(Reading(109), history[boundary - 1]);
            Check(Reading(113), history[boundary]);
            foreach (var saved in new[] { fullGroup, another })
            {
                Check(Reading(boundary - 1), saved[boundary - 1]);
                Check(Reading(boundary), saved[boundary]);
                Check(Reading(boundary + 1023), saved[boundary + 1023]);
            }
            Check(Reading(boundary + 1024), another[boundary + 1024]);
        }

        [Fact]
        public void FullWidthValuesAndCensusChangesRoundTripInAnyOrder()
        {
            var history = new PlanetsBiosphereLog();
            for (int i = 0; i < 2051; i++) history.Add(Reading(i));
            for (int i = 0; i < history.Count; i++)
            {
                int position = (i * 128) % history.Count;
                Check(Reading(position), history[position]);
            }
            Assert.Throws<ArgumentOutOfRangeException>(() => history[-1]);
            Assert.Throws<ArgumentOutOfRangeException>(() => history[history.Count]);
        }

        [Fact]
        public void ReplacingAndRemovingTheLastDateNeverChangesPublishedFrames()
        {
            var history = new PlanetsBiosphereLog();
            var frames = new List<IReadOnlyList<PlanetsBiosphereSample>> { history.Capture() };
            for (int i = 0; i < 3073; i++)
            {
                history.Add(Reading(i));
                if (i % 1024 == 1023 || i % 1024 == 0) frames.Add(history.Capture());
            }
            while (history.Count > 0)
            {
                Check(Reading(history.Count - 1), history[history.Count - 1]);
                history.ReplaceLast(Reading(5678));
                Check(Reading(5678), history[history.Count - 1]);
                history.RemoveLast();
            }
            history.Add(Reading(4000));
            var single = history.Capture();
            history.Clear();
            history.Add(Reading(5000));
            Check(Reading(5000), Assert.Single(history));
            Check(Reading(4000), Assert.Single(single));
            Assert.Empty(frames[0]);
            foreach (var frame in frames)
                for (int i = 0; i < frame.Count; i++) Check(Reading(i), frame[i]);
        }

        [Fact]
        public void ReusingHistoryStorageAfterRestoreAndRollbackPreservesPublishedPages()
        {
            const int page = 1024;
            var history = new PlanetsBiosphereLog();
            for (int i = 0; i <= 4 * page; i++) history.Add(Reading(i));
            using var stream = new System.IO.MemoryStream();
            using var output = new System.IO.BinaryWriter(stream);
            var writer = new ResumeWriter(output, default);
            Assert.True(writer.First(history));
            history.WriteState(writer);
            output.Flush();
            stream.Position = 0;
            using var input = new System.IO.BinaryReader(stream);
            var restored = PlanetsBiosphereLog.RestoreState(new ResumeReader(input, default));
            var published = restored.Capture();

            // Drop the last sealed page, then replace it with different data.
            // A reader may still be viewing that page in the original frame.
            while (restored.Count > 3 * page) restored.RemoveLast();
            for (int i = 3 * page; i <= 12 * page; i++) restored.Add(Reading(i + 117));
            for (int i = published.Count - 1; i >= 0; i--) Check(Reading(i), published[i]);
            for (int i = 0; i < restored.Count; i++)
                Check(Reading(i < 3 * page ? i : i + 117), restored[i]);
        }

        [Fact]
        public void UnchangingReadingsKeepEveryObservationEvenWithZeroByteColumns()
        {
            var history = new PlanetsBiosphereLog();
            var point = new PlanetsBiosphereSample(6_000_000_000, -0.0, 21, 1.2, long.MaxValue, "Birds", 900_000_000);
            for (int i = 0; i < 1025; i++) history.Add(point);
            var frame = history.Capture();
            history.RemoveLast();
            history.ReplaceLast(Reading(480));
            history.Add(Reading(481));
            Check(Reading(480), history[1023]);
            Check(Reading(481), history[1024]);
            Assert.Equal(1025, frame.Count);
            foreach (var sample in frame) Check(point, sample);
        }
    }
}
