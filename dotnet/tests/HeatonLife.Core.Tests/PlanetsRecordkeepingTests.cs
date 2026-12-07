using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsRecordkeepingTests
    {
        [Fact]
        public void AnInventorWithoutATrainedSuccessorLeavesNoWorkingTradition()
        {
            var records = new PlanetsRecordkeeping(7, 24, 5);
            records.Begin(1_000_000, 1.0, 1.0);
            // A real previous transaction provides an oral reference for subsequent variation.
            double work = .004;
            Assert.False(records.ObserveTrade(6, true, .1, ref work));
            Assert.Equal(.004, work);
            // Enough effort to try and mark, but never enough extra effort to teach.
            for (int trade = 0; trade < 32 && !records.HasNotation; trade++)
            {
                work = .004;
                records.ObserveTrade(6, true, trade % 2 == 0 ? 1.0 : .1, ref work);
                Assert.True(work < .004);
            }
            Assert.Equal(1, records.Inventions);
            Assert.True(records.HasNotation);
            Assert.True(records.RecordMarks > 0);
            Assert.Equal(0, records.Lessons);
            Assert.False(records.HasReaders);

            records.Begin(2_000_000, .01, 1.0);
            Assert.False(records.HasNotation);
            Assert.False(records.HasReaders);
            Assert.False(records.HasTradition);
            Assert.Equal(0, records.Request(6, true, .01, 0, 1, out _, out _));
        }

        [Fact]
        public void AReaderUsesOnlyMatchingOlderMarksWhenOrdinarySupplyFallsShort()
        {
            var records = new PlanetsRecordkeeping(7, 24, 5);
            for (int year = 1; year <= 4; year++)
                records.Begin(year * 1_000_000L, 1.0, 1.0);
            double work = .5;
            for (int trade = 0; trade < 32 && !records.HasNotation; trade++)
                records.ObserveTrade(6, true, trade % 2 == 0 ? .4 : .05, ref work);
            Assert.True(records.HasNotation);
            Assert.Equal(1, records.Lessons);
            Assert.True(work < .5);
            Assert.Equal(0, records.Request(6, true, .01, 0, 1, out _, out _));

            records.Begin(5_000_000, .01, .01);
            Assert.True(records.HasReaders);
            Assert.False(records.HasTradition);
            Assert.Equal(0, records.Request(7, true, .01, 0, 1, out _, out _));
            Assert.Equal(0, records.Request(6, false, .01, 0, 1, out _, out _));
            Assert.Equal(0, records.Request(6, true, .01, 1.0, 1, out _, out _));
            Assert.True(records.Request(6, true, .01, 0, 1, out _, out _) > 0);
            // Consulting a mark alone did not change anybody's cargo.
            Assert.Equal(0, records.ShortageUses);
            Assert.False(records.HasTradition);
            records.Begin(6_000_000, .01, .01);
            Assert.False(records.HasReaders);
            Assert.Equal(0, records.Request(6, true, .01, 0, 1, out _, out _));
        }
    }
}
