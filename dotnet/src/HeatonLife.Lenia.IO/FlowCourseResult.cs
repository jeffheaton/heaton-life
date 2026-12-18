using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace HeatonLife.Lenia.IO
{
    /// <summary>Selection means and paired scores in course order. Retain the course for reproducible replay.</summary>
    public sealed class FlowCourseResult
    {
        private readonly FlowScore[] _selection;
        public FlowCourse Course { get; }
        public LeniaRule Winner { get; }
        public int WinnerIndex { get; }
        public IReadOnlyList<double> Training { get; }
        public IReadOnlyList<FlowScore> Baseline { get; }
        public IReadOnlyList<FlowScore> Fitted { get; }

        internal FlowCourseResult(FlowCourse course, LeniaRule winner, int winnerIndex, double[] training,
            FlowScore[] selection, FlowScore[] baseline, FlowScore[] fitted)
        {
            Course = course;
            Winner = winner;
            WinnerIndex = winnerIndex;
            Training = Array.AsReadOnly(training);
            _selection = selection;
            Baseline = Array.AsReadOnly(baseline);
            Fitted = Array.AsReadOnly(fitted);
        }

        /// <summary>Replay the fitted or baseline rule on exactly the same captured field.</summary>
        public FlowLenia Create(int index, bool fitted = true) => Course.Open(index, fitted ? Winner : Course.Rule);

        /// <summary>Export the fitted layout as a version 3 Flow experiment.</summary>
        public byte[] Export(int index) => LeniaExperiment.Write(Create(index));

        /// <summary>Invariant, full-precision trial rows. Selection precedes baseline and winner comparisons.</summary>
        public string ToCsv()
        {
            var csv = new StringBuilder("version,phase,candidate,case,split,objective,steps,interaction,mu,sigma,target_x,target_y,")
                .Append("generation,score,robustness,recovery,progress,mass,injected,removed,residual\n");
            static string Int(int n) => n.ToString(CultureInfo.InvariantCulture);
            static string Real(double value) => LeniaRule.FormatNumber(value);
            void Append(string phase, int id, int index, LeniaRule rule, FlowScore score)
            {
                var layout = Course.Cases[index];
                var edge = rule.Interactions[Course.Interaction];
                csv.Append(string.Join(",", "1", phase, Int(id), Int(index), layout.Split, Course.Objective,
                    Int(Course.Steps), Int(Course.Interaction), Real(edge.Mu), Real(edge.Sigma), Int(layout.TargetX),
                    Int(layout.TargetY), Int(layout.Generation), Real(Course.Score(score)), Real(score.Robustness),
                    Real(score.Recovery), Real(score.Progress), Real(score.Mass), Real(score.Injected),
                    Real(score.Removed), Real(score.Residual))).Append('\n');
            }

            int next = 0;
            for (int candidate = 0; candidate < Training.Count; candidate++)
            {
                var rule = Course.Candidate(candidate);
                for (int i = 0; i < Course.Cases.Count; i++)
                    if (Course.Cases[i].Split == "train")
                        Append("selection", candidate, i, rule, _selection[next++]);
            }
            for (int i = 0; i < Course.Cases.Count; i++)
            {
                Append("baseline", -1, i, Course.Rule, Baseline[i]);
                Append("winner", WinnerIndex, i, Winner, Fitted[i]);
            }
            return csv.ToString();
        }
    }
}
