using System;
using System.IO;

namespace PlanetsEarthComparison;

/// <summary>Counts planet years with a working link from the engine's dated service changes.</summary>
internal sealed class NetworkContinuity(long cutoff)
{
    private const long Window = 100_000_000;
    private long pendingYear = -1;
    private bool pendingOnline;
    private long? onlineSince, offlineSince;

    public long? FirstOnline { get; private set; }
    public long? FirstOutage { get; private set; }
    public long? FirstRecovery { get; private set; }
    public long OnlineYears { get; private set; }
    public long OnlineYearsInFinalWindow { get; private set; }
    public long LongestOnlineYears { get; private set; }
    public long LongestOutageYears { get; private set; }
    public int Outages { get; private set; }
    public int Recoveries { get; private set; }
    public int LateRecoveries { get; private set; }
    public bool OnlineAtCutoff => onlineSince.HasValue;

    public void Observe(long year, bool online)
    {
        if (year < pendingYear || year < 0 || year > cutoff)
            throw new InvalidDataException("Network observation outside the ordered history.");
        // The last observation of a year wins, including a recovery in the same year.
        if (year != pendingYear)
        {
            RecordChange();
            pendingYear = year;
        }
        pendingOnline = online;
    }

    private void RecordChange()
    {
        if (pendingOnline == onlineSince.HasValue) return;
        if (pendingOnline)
        {
            if (offlineSince is long lost)
            {
                LongestOutageYears = Math.Max(LongestOutageYears, pendingYear - lost);
                FirstRecovery ??= pendingYear;
                Recoveries++;
                if (lost > FirstOnline + Window) LateRecoveries++;
                offlineSince = null;
            }
            FirstOnline ??= pendingYear;
            onlineSince = pendingYear;
        }
        else
        {
            CountOnlineUntil(pendingYear);
            FirstOutage ??= pendingYear;
            Outages++;
            offlineSince = pendingYear;
            onlineSince = null;
        }
    }

    private void CountOnlineUntil(long endExclusive)
    {
        long start = onlineSince!.Value;
        long years = endExclusive - start;
        OnlineYears += years;
        LongestOnlineYears = Math.Max(LongestOnlineYears, years);
        OnlineYearsInFinalWindow += Math.Max(0, endExclusive - Math.Max(start, cutoff + 1 - Window));
    }

    public void Finish()
    {
        if (pendingYear > cutoff) return;
        RecordChange();
        pendingYear = cutoff + 1;
        if (onlineSince.HasValue) CountOnlineUntil(pendingYear);
        if (offlineSince is long lost)
            LongestOutageYears = Math.Max(LongestOutageYears, pendingYear - lost);
    }
}
