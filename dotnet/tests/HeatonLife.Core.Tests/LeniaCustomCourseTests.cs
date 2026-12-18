using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Threading;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Portable course training and independent evaluation (spec/lenia-custom-course.md).</summary>
    public class LeniaCustomCourseTests
    {
        [Fact]
        public void PublishedCoursePreservesSelectionAndAllSevenReplays()
        {
            var callbacks = new List<int>();
            var result = LeniaCourse.Train(progress: (done, total) =>
            {
                Assert.Equal(24, total);
                callbacks.Add(done);
            });
            Assert.Equal(Enumerable.Range(1, 24), callbacks);
            Assert.Equal(4, result.WinnerIndex);
            Assert.True(LeniaCourse.Published.Matches(result.Winner));
            Assert.Equal(86, result.Course.TrialCount);
            Assert.Equal(LeniaCourse.FirstHeldOut, result.Course.FirstHeldOut);
            var path = Path.Combine(TestPaths.VectorRoot(), "lenia-course");
            string[] grid = File.ReadAllLines(Path.Combine(path, "training.csv"));
            Assert.Equal(grid.Length - 1, result.Training.Count);
            for (int i = 0; i < result.Training.Count; i++)
                Assert.InRange(Math.Abs(result.Training[i] - LeniaRule.ParseNumber(grid[i + 1].Split(',')[5])), 0, 1e-6);
            foreach (var row in File.ReadLines(Path.Combine(path, "course.csv")).Skip(1))
            {
                var fields = row.Split(',');
                int index = int.Parse(fields[1], CultureInfo.InvariantCulture);
                var scores = fields[0] == "baseline" ? result.Baseline : result.Fitted;
                Assert.InRange(Math.Abs(scores[index].Progress - LeniaRule.ParseNumber(fields[5])), 0, 1e-6);
            }
            Assert.True(result.Export(3).SequenceEqual(LeniaExperiment.Write(LeniaCourse.Create(LeniaCourse.Published))));
        }

        [Fact]
        public void CustomCourseReplaysAllPythonTrialsAndPreservesEachCapturedStart()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "lenia-custom-course");
            var data = File.ReadAllBytes(Path.Combine(path, "custom.hcourse"));
            var course = FlowCourse.Read(data);
            Assert.Equal(data, course.Write());
            Assert.Equal(1, course.FirstHeldOut);
            Assert.Equal(1, course.Interaction);
            Assert.Equal(6, course.CandidateCount);
            Assert.Equal(20, course.TrialCount);
            var result = course.Train();
            Assert.Equal(3, result.WinnerIndex);
            var expected = File.ReadAllLines(Path.Combine(path, "results.csv"));
            var actual = result.ToCsv().TrimEnd('\n').Split('\n');
            Assert.Equal(21, actual.Length);
            Assert.Equal(expected.Length, actual.Length);
            Assert.Equal(expected[0], actual[0]);
            for (int i = 1; i < actual.Length; i++)
            {
                var a = expected[i].Split(',');
                var b = actual[i].Split(',');
                Assert.Equal(21, b.Length);
                for (int j = 0; j < b.Length; j++)
                {
                    if (j >= 13 || j == 8 || j == 9)
                        Assert.InRange(Math.Abs(LeniaRule.ParseNumber(a[j]) - LeniaRule.ParseNumber(b[j])),
                            0, j >= 13 ? 1e-6 : 0);
                    else Assert.Equal(a[j], b[j]);
                }
            }
            for (int index = 0; index < course.Cases.Count; index++)
            {
                var source = course.Cases[index].Create();
                var fitted = (FlowLenia)LeniaExperiment.Read(result.Export(index)).World;
                Assert.True(fitted.MatchesStart && source.SameEnvironment(fitted));
                Assert.True(source.State.SequenceEqual(fitted.State));
                Assert.Equal(source.Seed, fitted.Seed);
                Assert.Equal(1, fitted.Generation);
                Assert.Equal(3, fitted.Events.Count);
                Assert.Equal(0, fitted.Rule.Interactions[1].Mu);
                Assert.Equal(.04, fitted.Rule.Interactions[1].Sigma);
            }
        }

        private static FlowLenia Example()
        {
            var w = FlowLenia.Example(32, 32);
            w.SetWall(10, 16);
            w.SetResource(2, 4, .02);
            w.Schedule(new FlowEvent(0, "inject", 8, 4, .75));
            w.Schedule(new FlowEvent(2, "noise", 0, 0, .0001, 401));
            w.Step();
            return w;
        }

        [Theory]
        [InlineData("progress")]
        [InlineData("recovery")]
        [InlineData("robustness")]
        public void TrainingUsesDetachedCasesAndNeverSelectsOnHeldOutOrStress(string objective)
        {
            var control = Example();
            var live = Example();
            var train = new FlowCourseCase(live, "train", 29, 14);
            live.SetWall(0, 1);
            var held = new FlowCourseCase(live, "held out", 3, 12);
            live.SetResource(13, 17, .5);
            var stress = new FlowCourseCase(live, "stress", 11, 2);
            var layouts = new[] { stress, train, held };
            var means = new[] { .09, .20, .09 };
            var course = new FlowCourse(layouts, 3, 1, objective, means, new[] { .04 });
            var bytes = course.Write();
            layouts[0] = train;
            means[0] = -13;
            live.ClearEvents();
            live.ClearWalls();
            live.Step();
            Assert.Equal(bytes, course.Write());
            var reopened = FlowCourse.Read(bytes);
            Assert.Equal(bytes, reopened.Write());
            Assert.Equal(2, reopened.FirstHeldOut);
            Assert.Equal(3, reopened.CandidateCount);
            Assert.Equal(9, reopened.TrialCount);
            var result = reopened.Train();
            Assert.Equal(result.Training[0], result.Training[2]);
            Assert.NotEqual(2, result.WinnerIndex);
            Assert.Equal(control.Rule.Interactions[0].Mu, result.Winner.Interactions[0].Mu);
            var unaltered = result.Create(1, false);
            Assert.True(unaltered.SameEnvironment(control) && unaltered.State.SequenceEqual(control.State));
            Assert.True(unaltered.MatchesStart);
            var found = (FlowLenia)LeniaExperiment.Read(result.Export(1)).World;
            Assert.True(found.MatchesStart && found.SameEnvironment(control) && found.State.SequenceEqual(control.State));
            Assert.True(found.Rule.Matches(result.Winner));
            found.Step(3);
            Assert.InRange(Math.Abs(found.Mass - result.Fitted[1].Mass), 0, 1e-6);
            found.Reset();
            Assert.True(found.SameEnvironment(control));

            var changed = new FlowCourse(new[] { train, new FlowCourseCase(live, "held out", 0, 0) },
                course.Steps, course.Interaction, objective, course.Means, course.Widths).Train();
            Assert.True(changed.Training.SequenceEqual(result.Training));
            Assert.Equal(result.WinnerIndex, changed.WinnerIndex);
            var csv = result.ToCsv().TrimEnd('\n').Split('\n');
            Assert.Equal(10, csv.Length);
            Assert.StartsWith("1,selection,0,1,train," + objective + ",", csv[1]);
            Assert.StartsWith("1,baseline,-1,0,stress,", csv[4]);
            Assert.StartsWith($"1,winner,{result.WinnerIndex},2,held out,", csv[9]);
            for (int i = 0; i < result.Training.Count; i++)
            {
                var row = csv[i + 1].Split(',');
                Assert.Equal(21, row.Length);
                Assert.Equal(result.Training[i], LeniaRule.ParseNumber(row[13]));
                Assert.Equal(row[13], row[Array.IndexOf(csv[0].Split(','), objective)]);
            }
        }

        [Fact]
        public void InvalidLayoutsAndSplitsCannotEnterSelection()
        {
            var world = Example();
            var train = new FlowCourseCase(world, "train", 8, 3);
            var copy = (FlowLenia)LeniaExperiment.Read(LeniaExperiment.Write(world, 8765)).World;
            var repeated = new FlowCourseCase(copy, "held out", 1, 4);
            Assert.Throws<ArgumentException>(() => new FlowCourse(new[] { train, repeated }));
            Assert.Throws<ArgumentException>(() => new FlowCourseCase(new FlowLenia(32, 32), "train", 1, 1));
            Assert.Throws<ArgumentException>(() => new FlowCourseCase(world, "test", 1, 1));
            Assert.Throws<ArgumentException>(() => new FlowCourseCase(world, "train", 32, 1));
            copy.SetWall(0, 0);
            var cases = new[] { train, new FlowCourseCase(copy, "held out", 1, 1) };
            Assert.Throws<ArgumentException>(() => new FlowCourse(new[] { train, new FlowCourseCase(copy, "stress", 0, 0) }));
            Assert.Throws<ArgumentException>(() => new FlowCourse(new[] { new FlowCourseCase(world, "held out", 1, 1), cases[1] }));
            Assert.Throws<ArgumentOutOfRangeException>(() => new FlowCourse(cases, interaction: 2));
            Assert.Throws<ArgumentOutOfRangeException>(() => new FlowCourse(cases, steps: 4097));
            Assert.Throws<ArgumentException>(() => new FlowCourse(cases, objective: "mass"));
            Assert.Throws<ArgumentException>(() => new FlowCourse(cases, means: new double[65]));
            Assert.Throws<ArgumentException>(() => new FlowCourse(cases, means: new[] { double.NaN }));
            Assert.Throws<ArgumentException>(() => new FlowCourse(cases, widths: new[] { 0.0 }));
            copy.SetState(copy.State, int.MaxValue, true);
            Assert.Throws<ArgumentException>(() => new FlowCourse(new[] { train, new FlowCourseCase(copy, "held out", 0, 0) }));
            var other = new FlowCourseCase(LeniaCourse.Create(LeniaCourse.Rule()), "held out", 0, 0);
            Assert.Throws<ArgumentException>(() => new FlowCourse(new[] { train, other }));
            using var stop = new CancellationTokenSource();
            var small = new FlowCourse(cases, steps: 1, means: new[] { .18 }, widths: new[] { .05 });
            Assert.Throws<OperationCanceledException>(() => small.Train(stop.Token, (_, _) => stop.Cancel()));
            Assert.Throws<OperationCanceledException>(() => small.Train(stop.Token));
        }

        [Fact]
        public void RehashedMalformedCoursesAreRejectedIncludingDifferentResetMaps()
        {
            var world = Example().Fork();
            var train = new FlowCourseCase(world, "train", 1, 1);
            world.SetResource(0, 1, 1);
            var held = new FlowCourseCase(world, "held out", 1, 1);
            var course = new FlowCourse(new[] { train, held }, 3, means: new[] { .1 }, widths: new[] { .04 });
            var data = course.Write();
            var invalid = (byte[])data.Clone();
            invalid[^1] ^= 1;
            Assert.Throws<InvalidDataException>(() => FlowCourse.Read(invalid));
            void Reject(byte[] payload)
            {
                var bytes = payload.Concat(SHA256.HashData(payload)).ToArray();
                Assert.Throws<InvalidDataException>(() => FlowCourse.Read(bytes));
            }
            foreach ((int offset, int value) in new[] { (8, 0), (12, -1), (16, 3), (20, int.MaxValue),
                (24, int.MaxValue), (28, 33), (48, 3), (52, 32), (56, -1), (60, int.MaxValue) })
            {
                var payload = data[..^32];
                BitConverter.GetBytes(value).CopyTo(payload, offset);
                Reject(payload);
            }
            Reject(data[..^33]);
            Reject(data[..^31]);
            // The additional resource is live only. Even a valid inner checksum cannot authorize a reset mismatch.
            var experiment = LeniaExperiment.Write(world);
            var header = data[..64];
            BitConverter.GetBytes(experiment.Length).CopyTo(header, 60);
            // A distinct second case keeps the reset mismatch as the only reason for rejection.
            world.SetWall(3, 2);
            var distinct = new FlowCourseCase(world, "held out", 1, 1);
            var pair = new FlowCourse(new[] { train, distinct }, 3, means: new[] { .1 }, widths: new[] { .04 }).Write();
            Reject(header.Concat(experiment).Concat(pair[(64 + BitConverter.ToInt32(pair, 60))..^32]).ToArray());
        }
    }
}
