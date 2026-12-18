using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>Measurements from one unperturbed or held-out trial (spec/lenia-search.md).</summary>
    public sealed class LeniaEvidence
    {
        public double MeanArea { get; }
        public double Speed { get; }
        public double Path { get; }
        public double Directionality { get; }
        public double FinalMass { get; }
        public double FinalPeak { get; }
        public int FinalArea { get; }
        public int FinalBodies { get; }
        public double Confidence { get; }
        public double Period { get; }
        public double MinMass { get; }
        public double MaxMass { get; }
        public double Localization { get; }
        public bool EverExtinct { get; }
        public bool EverRunaway { get; }
        public bool Uniform { get; }
        public bool Replicated { get; }
        public double Score { get; }
        public double Variation => (MaxMass - MinMass) / Math.Max(1e-12, Math.Abs(MaxMass));

        public LeniaEvidence(double meanArea, double speed, double path, double directionality,
            double finalMass, double finalPeak, int finalArea, int finalBodies, double confidence,
            double period, double minMass, double maxMass, double localization, bool everExtinct,
            bool everRunaway, bool uniform, bool replicated, double score)
        {
            if (!double.IsFinite(meanArea) || !double.IsFinite(speed) || !double.IsFinite(path) ||
                !double.IsFinite(directionality) || !double.IsFinite(finalMass) || !double.IsFinite(finalPeak) ||
                !double.IsFinite(confidence) || !double.IsFinite(period) || !double.IsFinite(minMass) ||
                !double.IsFinite(maxMass) || !double.IsFinite(localization) || !double.IsFinite(score) ||
                meanArea < 0 || speed < 0 || path < 0 || directionality < 0 || directionality > 1 ||
                finalArea < 0 || finalBodies < 0 || finalBodies > finalArea ||
                confidence < 0 || confidence > 1 || period < 0 || minMass > finalMass || maxMass < finalMass ||
                localization < 0 || localization > 1 || score < 0 || score > 1 ||
                (finalArea == 0) != (finalBodies == 0) || (finalArea == 0) != (finalPeak <= 0.05) ||
                (finalArea == 0 && !everExtinct) || (replicated && (finalBodies != 2 || finalArea < 8)) ||
                (period == 0) != (confidence == 0))
                throw new ArgumentException("Invalid Lenia search measurements.");
            MeanArea = meanArea;
            Speed = speed;
            Path = path;
            Directionality = directionality;
            FinalMass = finalMass;
            FinalPeak = finalPeak;
            FinalArea = finalArea;
            FinalBodies = finalBodies;
            Confidence = confidence;
            Period = period;
            MinMass = minMass;
            MaxMass = maxMass;
            Localization = localization;
            EverExtinct = everExtinct;
            EverRunaway = everRunaway;
            Uniform = uniform;
            Replicated = replicated;
            Score = score;
        }

        internal static double Fitness(LeniaObjective objective, double speed, double directionality,
            double confidence, double period, double minMass, double maxMass, double localization,
            bool everExtinct, bool everRunaway, bool uniform, bool replicated)
        {
            if (everExtinct || everRunaway || uniform) return 0;
            double variation = (maxMass - minMass) / Math.Max(1e-12, Math.Abs(maxMass));
            double trait = objective switch
            {
                LeniaObjective.Mover => Math.Min(1, speed / 5) * directionality,
                LeniaObjective.Oscillator => period > 0 ? confidence * Math.Min(1, variation / 0.05) : 0,
                _ => replicated ? 1 : 0
            };
            return localization * (0.25 + 0.75 * trait);
        }

        internal double Fitness(LeniaObjective objective) => Fitness(objective, Speed, Directionality,
            Confidence, Period, MinMass, MaxMass, Localization, EverExtinct, EverRunaway, Uniform, Replicated);

        private bool ValidPeriod(LeniaSearchRecipe recipe, double dt)
        {
            if (Period == 0) return true;
            // Tracker periods span whole sample intervals. Allow elapsed-time roundoff.
            double lag = Period / (recipe.Interval * dt);
            double nearest = Math.Round(lag);
            int samples = Math.Min(128, 1 + (recipe.Horizon - recipe.Warmup) / recipe.Interval);
            return Confidence >= 0.9 && MinMass < MaxMass && nearest >= 2 &&
                3 * nearest <= samples && Math.Abs(lag - nearest) <= 1e-9 * nearest;
        }

        internal void Validate(LeniaCandidate candidate)
        {
            LeniaSearchRecipe recipe = candidate.Recipe;
            int cells = recipe.CellCount;
            double expected = Fitness(recipe.Objective);
            if (FinalArea > cells || MeanArea > cells || (FinalArea >= 0.8 * cells && !EverRunaway) ||
                ((recipe.IsVolume || recipe.Family == "lenia-classic") && (MinMass < 0 || MaxMass > cells || FinalPeak < 0 || FinalPeak > 1)) ||
                (recipe.Family == "lenia-flow" && (MinMass < 0 || FinalPeak < 0)) ||
                !ValidPeriod(recipe, candidate.Rule.Dt) ||
                // A zero score excludes the candidate from every elite bin.
                (expected == 0) != (Score == 0) || Math.Abs(expected - Score) > 1e-9)
                throw new ArgumentException("Lenia search measurements disagree with the recipe.");
        }
    }

    /// <summary>One replayable search result scored by its weakest trial (spec/lenia-search.md).</summary>
    public sealed class LeniaResult
    {
        public LeniaCandidate Candidate { get; }
        public int Id => Candidate.Id;
        public LeniaRule Rule => Candidate.Rule;
        public LeniaInteraction Target => Candidate.Target;
        /// <summary>First the primary trial, then each validation seed in recipe order.</summary>
        public IReadOnlyList<LeniaEvidence> Runs { get; }
        public LeniaEvidence Primary => Runs[0];
        public double Score { get; }
        public double Speed => Primary.Speed;
        public double MeanArea => Primary.MeanArea;
        /// <summary>Worst trial score per objective, independent of configured weights.</summary>
        public (double Mover, double Oscillator, double Replicator) ObjectiveScores
        {
            get
            {
                double m = 1, o = 1, r = 1;
                foreach (var run in Runs)
                {
                    m = Math.Min(m, run.Fitness(LeniaObjective.Mover));
                    o = Math.Min(o, run.Fitness(LeniaObjective.Oscillator));
                    r = Math.Min(r, run.Fitness(LeniaObjective.Replicator));
                }
                return (m, o, r);
            }
        }

        /// <summary>Legacy 8 by 8 map. Use LeniaSearch.BinFor for a configurable map.</summary>
        public int Bin => 8 * (int)Math.Min(7, Speed) + (int)Math.Min(7, MeanArea / 32);

        internal LeniaResult(LeniaCandidate candidate, LeniaEvidence[] evidence)
        {
            if (evidence == null || evidence.Length != candidate.Recipe.ValidationSeeds.Count + 1)
                throw new ArgumentException("Expected a primary trial and one trial per validation seed.");
            Candidate = candidate;
            Runs = Array.AsReadOnly((LeniaEvidence[])evidence.Clone());
            double score = 1;
            foreach (var run in Runs)
            {
                if (run == null) throw new ArgumentException("Missing Lenia trial.");
                run.Validate(candidate);
                score = Math.Min(score, run.Score);
            }
            var options = candidate.Recipe.Options;
            if (options != null && options.Mover + options.Oscillator + options.Replicator > 0)
            {
                var (a, b, c) = ObjectiveScores;
                score = (a * options.Mover + b * options.Oscillator + c * options.Replicator)
                    / (options.Mover + options.Oscillator + options.Replicator);
            }
            Score = score;
        }

        /// <summary>Reclassify the primary observation without recomputing a simulation or its score.</summary>
        public LeniaOutcome Outcome(double speedThreshold = 0.1)
        {
            if (!double.IsFinite(speedThreshold) || speedThreshold < 0)
                throw new ArgumentOutOfRangeException(nameof(speedThreshold));
            if (Primary.FinalArea == 0) return LeniaOutcome.Extinct;
            if (Primary.FinalArea >= 0.8 * Candidate.Recipe.CellCount)
                return LeniaOutcome.Expanded;
            return Speed >= speedThreshold ? LeniaOutcome.Moving : LeniaOutcome.Stationary;
        }

        public LeniaBase CreateWorld() => Candidate.CreateWorld();
        public LeniaVolume CreateVolume() => Candidate.CreateVolume();
        /// <summary>Original rule on the very same voxels as the proposed rule.</summary>
        public LeniaVolume CreateControlVolume() => Candidate.OpenVolume(Candidate.Recipe.Rule);
        public LeniaSearchRecipe Nearby() => Candidate.Recipe.Nearby(Candidate);

        /// <summary>
        /// Compare the original and proposed rules on the same exact candidate cells.
        /// Unlike an isolated parameter edit, a search proposal may change multiple constants.
        /// </summary>
        public LeniaComparison Compare()
        {
            var recipe = Candidate.Recipe;
            var variant = CreateWorld();
            var control = recipe.Open(recipe.Rule, variant.State);
            return new LeniaComparison((control, variant), recipe.Source?.Id ?? "", 0.05, 0.8, recipe.Channel);
        }
    }
}
