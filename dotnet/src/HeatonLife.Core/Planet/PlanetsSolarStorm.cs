using System;
using System.Collections.Generic;
using System.Threading;

namespace HeatonLife.Planet
{
    /// <summary>Observed interruption of a previously powered settlement (spec/planets.md).</summary>
    public sealed partial class PlanetsStormSettlement
    {
        public int Region { get; }
        public int SpeciesId { get; }
        public int CivilizationId { get; }
        /// <summary>Electricity consumed by the settlement's equipment in its last working shift.</summary>
        public double PowerBefore { get; }
        private readonly long start;
        private long firstRestoredYear = -1;
        // Usually a single entry. Immutable transition snapshots are safe for the UI to read during replay.
        private long[] powerChanges = Array.Empty<long>();
        internal PlanetsSettlement? OriginalSettlement;
        internal readonly int PreviousPeer;

        /// <summary>First observed use of electricity after the interruption, including a same-year restart.</summary>
        public long? RestoredYear
        {
            get
            {
                long first = Volatile.Read(ref firstRestoredYear);
                return first < 0 ? null : first;
            }
        }

        /// <summary>Service in the most recent observation at or before this year.</summary>
        public bool IsPoweredAt(long year)
        {
            if (year < start) return true;
            var changes = Volatile.Read(ref powerChanges);
            int index = Array.BinarySearch(changes, year);
            int count = index >= 0 ? index + 1 : ~index;
            return (count & 1) != 0;
        }

        internal void RecordPower(long year, bool powered)
        {
            if (powered && firstRestoredYear < 0) Volatile.Write(ref firstRestoredYear, year);
            var changes = powerChanges;
            int count = changes.Length;
            if (((count & 1) != 0) == powered) return;
            // Multiple player actions may occur in one calendar year; keep that year's final observation.
            bool replace = count > 0 && changes[count - 1] == year;
            var next = new long[replace ? count - 1 : count + 1];
            Array.Copy(changes, next, Math.Min(count, next.Length));
            if (!replace) next[count] = year;
            Volatile.Write(ref powerChanges, next);
        }

        internal PlanetsStormSettlement(PlanetsSettlement site, long year)
        {
            start = year;
            Region = site.Region;
            SpeciesId = site.SpeciesId;
            CivilizationId = site.CivilizationId;
            PowerBefore = site.Industry.PowerConsumed;
            PreviousPeer = site.Industry.LastPacketPeer;
            OriginalSettlement = site;
        }
    }

    // Record original settlement objects only while service is being monitored. A replacement in the same region
    // cannot inherit an earlier city's recovery, even if the same species establishes it.
    internal sealed partial class PlanetsOutageHistory
    {
        private readonly List<PlanetsStormSettlement> outages = new();
        private Dictionary<PlanetsSettlement, PlanetsStormSettlement>? interrupted = new();
        internal bool TracksStormRepairs;
        internal IReadOnlyList<PlanetsStormSettlement> Settlements { get; }
        internal PlanetsOutageHistory() => Settlements = outages.AsReadOnly();

        internal void RecordLoss(PlanetsSettlement site, PlanetsDisasterReport report)
        {
            if (site.Industry.PowerConsumed <= 0) return;
            var outage = new PlanetsStormSettlement(site, report.Year);
            interrupted!.Add(site, outage);
            outages.Add(outage);
        }

        internal PlanetsStormSettlement? OriginalSite(PlanetsSettlement site) =>
            interrupted!.TryGetValue(site, out var outage) && site.Region == outage.Region ? outage : null;

        internal void Observe(long year, PlanetsSocieties? survivors)
        {
            foreach (var outage in outages)
            {
                var site = outage.OriginalSettlement;
                bool powered = site != null && site.Region == outage.Region &&
                    ReferenceEquals(site, survivors?.At(site.Slot)) && site.Industry.PowerConsumed > 0;
                outage.RecordPower(year, powered);
            }
        }

        internal void Close()
        {
            foreach (var outage in outages) outage.OriginalSettlement = null;
            interrupted = null;
            pairs.Clear();
            LatestLinks = Array.Empty<PlanetsRecoveryLink>();
        }
    }

    /// <summary>Annual auroral activity and settlement outages recorded during a solar storm (spec/planets.md).</summary>
    public sealed partial class PlanetsSolarStorm
    {
        private readonly double atmosphericRetention;
        public long Year { get; }
        public long EndYear { get; }
        public IReadOnlyList<PlanetsStormSettlement> Settlements { get; }

        internal PlanetsSolarStorm(PlanetsDisasterReport report)
        {
            Year = report.Year;
            EndYear = report.EndYear;
            atmosphericRetention = report.AtmosphericRetention * (.50 + .25 * report.Setting);
            Settlements = report.PowerOutages;
        }

        /// <summary>Illustrative polar auroral activity, from zero to one, at the given formation year.</summary>
        public double AuroraStrengthAt(long year)
        {
            if (year < Year || year >= EndYear) return 0;
            return atmosphericRetention;
        }
    }
}
