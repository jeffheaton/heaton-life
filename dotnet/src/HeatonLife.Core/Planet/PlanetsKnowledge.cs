using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>One civilization's history and living capabilities. See spec/planets.md, Retained knowledge and operating capability.</summary>
    public readonly struct PlanetsCivilizationLevels
    {
        public int CivilizationId { get; }
        /// <summary>Highest demonstrated operation, including settlements since lost.</summary>
        public int PeakLevel { get; }
        /// <summary>Highest level still known at an inhabited settlement.</summary>
        public int KnowledgeLevel { get; }
        /// <summary>Highest level actually operating at an inhabited settlement.</summary>
        public int CurrentLevel { get; }

        /// <summary>First active settlement since complete loss, bounded by the opening survey.</summary>
        public long? ActiveSinceYear { get; }

        /// <summary>First year of the current uninterrupted Agrarian or higher administration.</summary>
        public long? AdministrationSinceYear { get; }
        /// <summary>First year below Agrarian at the most recent collapse.</summary>
        public long? PreviousEndYear { get; }
        /// <summary>Administrations started, including the current one if active.</summary>
        public int AdministrationNumber { get; }
        /// <summary>Best year-end operation during this administration, zero if inactive.</summary>
        public int AdministrationPeak { get; }
        /// <summary>Best year-end operation of the most recently ended administration.</summary>
        public int PreviousPeak { get; }

        internal PlanetsCivilizationLevels(int id, int peak, int knowledge, int current, long? activeSince = null,
            long? administrationSince = null, long? previousEnd = null, int administrationNumber = 0,
            int administrationPeak = 0, int previousPeak = 0)
        {
            (CivilizationId, PeakLevel, KnowledgeLevel, CurrentLevel, ActiveSinceYear) =
                (id, peak, knowledge, current, activeSince);
            (AdministrationSinceYear, PreviousEndYear, AdministrationNumber, AdministrationPeak, PreviousPeak) =
                (administrationSince, previousEnd, administrationNumber, administrationPeak, previousPeak);
        }
    }

    public sealed partial class PlanetsSocieties
    {
        private struct Administration
        {
            internal long? Since, PreviousEnd;
            internal int Number, Peak, PreviousPeak;

            internal void Settle(long year, int level)
            {
                if (level >= 3)
                {
                    if (!Since.HasValue)
                    {
                        Since = year;
                        Number++;
                    }
                    Peak = Math.Max(Peak, level);
                }
                else if (Since.HasValue)
                {
                    PreviousEnd = year;
                    PreviousPeak = Peak;
                    Since = null;
                    Peak = 0;
                }
            }
        }

        // Count occupied levels so each change costs at most one pass over the tech ladder.
        private sealed class CivilizationHistory
        {
            private readonly int[] counts = new int[11];
            private Administration administration;
            private long year = -1;
            private int highest, peak;
            private long? activeSince;

            internal bool AdministrationChanged(long since) => (administration.Since ?? year) > since;
            internal void Settle() => administration.Settle(year, highest);

            internal void Change(long at, int previous, int level)
            {
                // Keep this year's result open for other settlements changing on the same date.
                if (at > year)
                {
                    Settle();
                    year = at;
                }
                if (previous > 0) counts[previous]--;
                if (level > 0)
                {
                    counts[level]++;
                    activeSince ??= at;
                }
                highest = Math.Max(highest, level);
                while (highest > 0 && counts[highest] == 0) highest--;
                if (highest == 0) activeSince = null;
                peak = Math.Max(peak, level);
            }

            internal PlanetsCivilizationLevels Observe(int id, int knowledge, int current)
            {
                var projected = administration;
                projected.Settle(year, current);
                return new PlanetsCivilizationLevels(id, peak, knowledge, current, current > 0 ? activeSince : null,
                    projected.Since, projected.PreviousEnd, projected.Number, projected.Peak, projected.PreviousPeak);
            }
        }

        internal bool AdministrationChanged(int id, long since) => histories[id - 1].AdministrationChanged(since);

        internal void RecordOpeningAdministrations()
        {
            // The opening already existed before any player action that same year.
            foreach (var history in histories) history.Settle();
        }

        // Aggregate living sites only when taking a snapshot. IDs are assigned consecutively from one.
        internal PlanetsCivilizationLevels[] ObserveLevels(IReadOnlyList<PlanetsSettlementSnapshot> settlements)
        {
            var result = new PlanetsCivilizationLevels[histories.Count];
            foreach (var site in settlements)
            {
                if (site.Inhabitants <= 0) continue;
                int i = site.CivilizationId - 1;
                var previous = result[i];
                result[i] = new PlanetsCivilizationLevels(site.CivilizationId, 0,
                    Math.Max(site.KnowledgeLevel, previous.KnowledgeLevel),
                    Math.Max(site.CurrentLevel, previous.CurrentLevel));
            }
            for (int i = 0; i < result.Length; i++)
                result[i] = histories[i].Observe(i + 1, result[i].KnowledgeLevel, result[i].CurrentLevel);
            return result;
        }
    }

    public sealed partial class PlanetsSettlement
    {
        /// <summary>Local practice still remembered, even if trade or power is interrupted.</summary>
        public int KnowledgeLevel { get; private set; }
        private const int YearsPerLostLevel = 75;
        private long? unsupportedSince;

        internal void LearnOperation(long year, int level)
        {
            if (level > 0 && level < KnowledgeLevel)
            {
                unsupportedSince ??= year;
                return;
            }
            KnowledgeLevel = level;
            unsupportedSince = null;
            if (level == 0 && Industry.Design != null) Industry.Design.RetainedRatio = 0;
        }

        // Looking at a settlement must never change its next working shift.
        internal int KnowledgeAt(long year)
        {
            if (unsupportedSince is not long since || year <= since) return KnowledgeLevel;
            return (int)Math.Max(CurrentLevel, KnowledgeLevel - (year - since) / YearsPerLostLevel);
        }

        // Settle elapsed generations before anyone can use a forgotten design.
        internal void AgeKnowledge(long year)
        {
            if (unsupportedSince is not long since || year - since < YearsPerLostLevel) return;
            int loss = KnowledgeLevel - KnowledgeAt(year);
            KnowledgeLevel -= loss;
            unsupportedSince = KnowledgeLevel > CurrentLevel ? since + loss * YearsPerLostLevel : null;
            if (KnowledgeLevel < 7 && Industry.Design != null) Industry.Design.RetainedRatio = 0;
        }

        internal void MaintainKnowledge(long year)
        {
            var design = Industry.Design;
            if (CurrentLevel >= 7 && Industry.MachineOutput > .0001 && design?.OutputRatio > 0)
                design.RetainedRatio = design.OutputRatio;
            if (KnowledgeLevel <= CurrentLevel) return;
            if (Industry.TaughtPractice(year)) unsupportedSince = null;
            else unsupportedSince ??= year;
        }
    }

    public sealed partial class PlanetsIndustry
    {
        // Production clears old marks and OpenDistrict clears old students before charging tuition.
        internal bool TaughtPractice(long year) => lastProductionYear == year &&
            (RecordedTrades > 0 && records is { HasReaders: true, RecordMarks: > 0 } ||
             design?.LastTaughtYear == year ||
             RegionalPort is { Installed: true, Technicians: > 0, Students: > 0 });
    }
}
