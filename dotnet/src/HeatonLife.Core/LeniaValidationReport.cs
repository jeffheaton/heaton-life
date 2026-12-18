using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace HeatonLife
{
    /// <summary>Measurements from one prefix of one arm. See spec/lenia-validation.md.</summary>
    public sealed class LeniaChallenge
    {
        internal LeniaChallenge() { }
        public string Arm { get; internal set; } = "";
        public uint? Seed { get; internal set; }
        public int Horizon { get; internal set; }
        public bool Survived { get; internal set; }
        public double Speed { get; internal set; }
        public double Directionality { get; internal set; }
        public double Localization { get; internal set; }
        public double Stability { get; internal set; }
        public double Recovery { get; internal set; }
        public double MeanArea { get; internal set; }
        public int FinalArea { get; internal set; }
        public int Bodies { get; internal set; }
        public int ShapePeriod { get; internal set; }
        public bool Replicated { get; internal set; }
        public double Score { get; internal set; }
    }

    /// <summary>Version 2 discovery evidence separate from the search. See spec/lenia-validation.md.</summary>
    public sealed class LeniaValidationReport
    {
        public int Version => 2;
        public int CandidateId { get; }
        public int ParentId { get; }
        public string Family { get; }
        public int Channel { get; }
        public string Objective { get; }
        public int Generation { get; }
        public uint SearchSeed { get; }
        public uint WorldSeed { get; }
        public int Cadence { get; }
        public double SelectionScore { get; }
        public IReadOnlyList<LeniaChallenge> Trials { get; }
        public double Score { get; }
        public double WorstScore { get; }
        public double ScoreStdDev { get; }
        public double Survival { get; }
        public double AncestorScore { get; }
        public string Summary => FormattableString.Invariant(
            $"Survival {100 * Survival:F0}% · Score {Score:F2} ± {ScoreStdDev:F2} · Ancestor {AncestorScore:F2}");

        internal LeniaValidationReport(LeniaResult result, int cadence, List<LeniaChallenge> trials, int windows)
        {
            var recipe = result.Candidate.Recipe;
            CandidateId = result.Id;
            ParentId = result.Candidate.ParentId;
            Family = recipe.Family;
            Channel = recipe.Channel;
            Objective = recipe.Objective.ToString().ToLowerInvariant();
            var o = recipe.Options;
            if (o != null && o.Mover + o.Oscillator + o.Replicator > 0)
                Objective = FormattableString.Invariant($"blend-{o.Mover}-{o.Oscillator}-{o.Replicator}");
            Generation = recipe.Generation;
            SearchSeed = recipe.Seed;
            WorldSeed = recipe.WorldSeed;
            Cadence = cadence;
            SelectionScore = result.Score;
            Trials = trials.AsReadOnly();
            AncestorScore = trials[2 * windows - 1].Score;

            // Only the last horizon of each challenge contributes. The two
            // unperturbed arms are displayed alongside this aggregate.
            int count = trials.Count / windows - 2;
            double sum = 0, alive = 0, worst = 1, variance = 0;
            for (int i = 3 * windows - 1; i < trials.Count; i += windows)
            {
                sum += trials[i].Score;
                if (trials[i].Survived) alive++;
                worst = Math.Min(worst, trials[i].Score);
            }
            Score = sum / count;
            WorstScore = worst;
            Survival = alive / count;
            for (int i = 3 * windows - 1; i < trials.Count; i += windows)
            {
                double diff = trials[i].Score - Score;
                variance += diff * diff;
            }
            ScoreStdDev = Math.Sqrt(variance / count);
        }

        /// <summary>Invariant CSV. Keep the original archive with this table.</summary>
        public string ToCsv()
        {
            var csv = new StringBuilder("version,candidate_id,parent_id,family,channel,objective,generation,search_seed,world_seed,cadence,selection_score,")
                .Append("arm,seed,horizon,survived,speed,directionality,localization,stability,recovery,mean_area,final_area,bodies,shape_period,replicated,score\n");
            static string Int(long n) => n.ToString(CultureInfo.InvariantCulture);
            static string Real(double v) => LeniaRule.FormatNumber(v);
            string prefix = string.Join(",", Int(Version), Int(CandidateId), Int(ParentId), Family, Int(Channel), Objective,
                Int(Generation), Int(SearchSeed), Int(WorldSeed), Int(Cadence), Real(SelectionScore));
            foreach (var row in Trials)
            {
                csv.Append(string.Join(",", prefix, row.Arm, row.Seed.HasValue ? Int(row.Seed.Value) : "",
                    Int(row.Horizon), row.Survived ? "1" : "0", Real(row.Speed), Real(row.Directionality),
                    Real(row.Localization), Real(row.Stability), Real(row.Recovery), Real(row.MeanArea), Int(row.FinalArea),
                    Int(row.Bodies), Int(row.ShapePeriod), row.Replicated ? "1" : "0", Real(row.Score))).Append('\n');
            }
            return csv.ToString();
        }
    }

    /// <summary>Mass fractions and crossing time in updates. See spec/lenia-validation.md.</summary>
    public readonly struct FlowCrossing
    {
        public double Initial { get; }
        public double Peak { get; }
        public double Final { get; }
        public int? FirstSustained { get; }

        internal FlowCrossing(double initial, double peak, double final, int? first)
        {
            Initial = initial;
            Peak = peak;
            Final = final;
            FirstSustained = first;
        }
    }
}
