using System.IO;
using PlanetsEarthComparison;
using Xunit;

namespace HeatonLife.Tests;

public class PlanetsNetworkContinuityTests
{
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void AWorldWithoutServiceHasNoOutages(bool reportOffline)
    {
        var service = new NetworkContinuity(25);
        if (reportOffline) service.Observe(20, false);
        service.Finish();

        Assert.Null(service.FirstOnline);
        Assert.Null(service.FirstOutage);
        Assert.Null(service.FirstRecovery);
        Assert.Equal(0, service.Outages);
        Assert.Equal(0, service.OnlineYears);
        Assert.Equal(0, service.LongestOutageYears);
        Assert.False(service.OnlineAtCutoff);
    }

    [Fact]
    public void OnlyTheLastObservationOfEachYearCounts()
    {
        var service = new NetworkContinuity(24);
        service.Observe(10, true);
        service.Observe(10, false);
        service.Observe(15, true);
        service.Observe(16, true);
        service.Observe(20, false);
        service.Observe(20, true);
        service.Observe(24, true);
        service.Finish();
        service.Finish();

        Assert.Equal(15, service.FirstOnline);
        Assert.Equal(10, service.OnlineYears);
        Assert.Equal(10, service.LongestOnlineYears);
        Assert.Equal(0, service.Outages);
        Assert.True(service.OnlineAtCutoff);
    }

    [Fact]
    public void CountUnfinishedOutageThroughTheLastYear()
    {
        var service = new NetworkContinuity(30);
        service.Observe(10, true);
        service.Observe(14, false);
        service.Observe(16, false);
        service.Observe(17, true);
        service.Observe(25, false);
        service.Finish();

        Assert.Equal(14, service.FirstOutage);
        Assert.Equal(17, service.FirstRecovery);
        Assert.Equal(2, service.Outages);
        Assert.Equal(1, service.Recoveries);
        Assert.Equal(12, service.OnlineYears);
        Assert.Equal(8, service.LongestOnlineYears);
        Assert.Equal(6, service.LongestOutageYears);
        Assert.False(service.OnlineAtCutoff);
    }

    [Fact]
    public void ClipFinalWindowAndIncludeRecoveryInCutoffYear()
    {
        var service = new NetworkContinuity(200_000_000);
        service.Observe(1, true);
        service.Observe(100_000_001, false);
        service.Observe(100_000_002, true);
        service.Observe(199_999_997, false);
        service.Observe(200_000_000, true);
        service.Finish();

        Assert.Equal(199_999_996, service.OnlineYears);
        Assert.Equal(99_999_996, service.OnlineYearsInFinalWindow);
        Assert.Equal(2, service.Recoveries);
        Assert.Equal(1, service.LateRecoveries);
        Assert.True(service.OnlineAtCutoff);
    }

    [Fact]
    public void RejectNonmonotonicAndOutOfRangeData()
    {
        var service = new NetworkContinuity(20);
        Assert.Throws<InvalidDataException>(() => service.Observe(-1, false));
        service.Observe(20, true);
        Assert.Throws<InvalidDataException>(() => service.Observe(19, true));
        Assert.Throws<InvalidDataException>(() => service.Observe(21, false));
        service.Finish();
        Assert.Equal(1, service.OnlineYears);
        Assert.Throws<InvalidDataException>(() => service.Observe(20, true));
    }
}
