using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public readonly struct ArchaeologySample
    {
        public readonly int cell;
        public readonly double standing_built, buried_built;
        internal ArchaeologySample(int cell, double standing, double buried)
            => (this.cell, standing_built, buried_built) = (cell, standing, buried);
    }

    public readonly struct CivilizationEpisode
    {
        public readonly long year;
        public readonly string kind;
        internal CivilizationEpisode(long year, string kind) => (this.year, this.kind) = (year, kind);
    }

    public sealed class ArchaeologyVerdict
    {
        public readonly bool guess, ever_civilization, correct;
        public readonly IReadOnlyList<CivilizationEpisode> civilization_history;
        internal ArchaeologyVerdict(bool guess, IReadOnlyList<CivilizationEpisode> history)
        {
            this.guess = guess;
            civilization_history = history;
            foreach (var episode in history)
                if (episode.kind == "civilization_established") { ever_civilization = true; break; }
            correct = guess == ever_civilization;
        }
    }

    // Freeze the displayed surface so a host can continue or rewind the timeline during a survey.
    public sealed class ArchaeologySurvey
    {
        private readonly double[] standing, buried;
        private readonly IReadOnlyList<CivilizationEpisode> history;
        private readonly HashSet<int> sampled = new HashSet<int>();
        private bool concluded;
        public long AgeYears { get; }
        public int Bands { get; }
        public int Sectors { get; }
        public int Budget { get; }
        public int Remaining => Budget - sampled.Count;

        public ArchaeologySurvey(Engine world, int budget = 3)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            var config = world.Config;
            (Bands, Sectors) = (config.bands, config.sectors);
            if (budget < 1 || budget > Bands * Sectors) throw new ArgumentOutOfRangeException(nameof(budget));
            Budget = budget;
            AgeYears = world.AgeYears;
            var view = world.Biosphere;
            standing = view.infrastructure;
            buried = view.trace;
            var episodes = new List<CivilizationEpisode>();
            foreach (var item in world.Events)
                if (item.year <= AgeYears && (item.kind == "civilization_established" || item.kind == "civilization_lost"))
                    episodes.Add(new CivilizationEpisode(item.year, item.kind));
            history = episodes.AsReadOnly();
        }

        public ArchaeologySample Sample(int cell)
        {
            if (concluded) throw new InvalidOperationException("Survey already concluded");
            if (cell < 0 || cell >= standing.Length) throw new ArgumentOutOfRangeException(nameof(cell));
            if (Remaining == 0 && !sampled.Contains(cell)) throw new InvalidOperationException("Survey budget exhausted");
            sampled.Add(cell);
            return new ArchaeologySample(cell, standing[cell], buried[cell]);
        }

        public ArchaeologyVerdict Conclude(bool predictedPastCivilization)
        {
            if (concluded) throw new InvalidOperationException("Survey already concluded");
            if (sampled.Count == 0) throw new InvalidOperationException("Sample a region before concluding the survey");
            concluded = true;
            return new ArchaeologyVerdict(predictedPastCivilization, history);
        }
    }
}
