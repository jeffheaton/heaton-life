using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;

namespace HeatonLife.Lenia.IO
{
    /// <summary>Seeded, action-free obstacle trials. See spec/lenia-research.md.</summary>
    public static class LeniaCourse
    {
        public const int Size = 64;
        public const int Steps = 32;
        public const int TargetX = 50;
        public const int TargetY = 32;
        public const int FirstHeldOut = 3;
        public static IReadOnlyList<(string Split, uint Seed, int Gap)> Cases { get; } =
            Array.AsReadOnly(new (string, uint, int)[] {
                ("train", 11, 32), ("train", 23, 29), ("train", 37, 35),
                ("held out", 73, 27), ("held out", 89, 36), ("held out", 107, 31),
                ("stress", 131, 16)
            });

        /// <summary>Vary only the first response. Default parameters give the fixed control.</summary>
        public static LeniaRule Rule(double mu = 0.30, double sigma = 0.08) =>
            LeniaRule.FromDt(8, 1, 2, new[] {
                new LeniaInteraction(1, 0, 1, mu, sigma, 1),
                new LeniaInteraction(0, 1, 1, 0, 0.08, 1)
            });

        private static readonly Lazy<LeniaRule> Fitted = new Lazy<LeniaRule>(() =>
        {
            using var stream = typeof(LeniaCourse).Assembly.GetManifestResourceStream(
                "HeatonLife.Lenia.Data.learned-course.hlenia") ?? throw new InvalidDataException("Missing course experiment.");
            using var data = new MemoryStream();
            stream.CopyTo(data);
            return ReadRule(data.ToArray());
        });

        /// <summary>The rule selected in Python, read from the same ordinary Flow experiment.</summary>
        public static LeniaRule Published => Fitted.Value;

        private static void Validate(LeniaRule rule)
        {
            if (rule == null || !rule.Matches(Rule(rule.Mu, rule.Sigma)))
                throw new ArgumentException("Expected the two-channel course rule with only mu and sigma varied.");
        }

        /// <summary>Extract only the rule from an exported Flow experiment. Create supplies the trial conditions.</summary>
        public static LeniaRule ReadRule(byte[] experiment)
        {
            if (LeniaExperiment.Read(experiment, 2 * Size * Size, 16L << 20).World is not FlowLenia world)
                throw new InvalidDataException("Expected a Flow experiment.");
            Validate(world.Rule);
            return world.Rule;
        }

        /// <summary>Start a new trial with its own reset point, seed, two channels and wall.</summary>
        public static FlowLenia Create(LeniaRule rule, int index = FirstHeldOut)
        {
            Validate(rule);
            if ((uint)index >= Cases.Count) throw new ArgumentOutOfRangeException(nameof(index));
            var trial = Cases[index];
            var rng = new Pcg32(trial.Seed);
            var cells = new double[2 * Size * Size];
            for (int channel = 0; channel < 2; channel++)
            {
                int cx = 22 + 5 * channel;
                for (int y = 29; y <= 35; y++)
                    for (int x = cx - 3; x <= cx + 3; x++)
                        if ((x - cx) * (x - cx) + (y - 32) * (y - 32) <= 9)
                            cells[(channel * Size + y) * Size + x] = (55 + rng.NextU32() % 11) / 100.0;
            }
            var world = new FlowLenia(Size, Size, rule, 2, cells, new FlowTransport(boundary: "wall"), seed: trial.Seed);
            for (int y = 0; y < Size; y++)
                if (Math.Abs(y - trial.Gap) > 5) world.SetWall(32, y);
            world.SetStart();
            return world;
        }

        /// <summary>Fit the published 24-candidate grid using the same evaluator as a custom course.</summary>
        public static FlowCourseResult Train(CancellationToken cancellationToken = default, Action<int, int>? progress = null) =>
            FlowCourse.Standard().Train(cancellationToken, progress);

        /// <summary>Evaluate the same progress objective used by the Python optimizer.</summary>
        public static double Score(LeniaRule rule, int index, CancellationToken cancellationToken = default) =>
            FlowScenario.Run(Create(rule, index), Steps, TargetX, TargetY, cancellationToken: cancellationToken).Progress;
    }
}
