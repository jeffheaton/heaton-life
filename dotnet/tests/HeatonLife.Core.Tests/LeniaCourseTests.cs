using System;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaCourseTests
    {
        private static void Check(bool condition, string message)
        {
            if (!condition) throw new InvalidDataException(message);
        }

        private static string Hash(double[] values)
        {
            using var hash = SHA256.Create();
            var bytes = new byte[values.Length * 8];
            Buffer.BlockCopy(values, 0, bytes, 0, bytes.Length);
            return BitConverter.ToString(hash.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant();
        }

        private static double Compare(ZipArchive archive, string file, ReadOnlySpan<double> state)
        {
            var entry = archive.GetEntry(file) ?? throw new InvalidDataException(file);
            Check(entry.Length == state.Length * 8, "Incorrect field size");
            using var reader = new BinaryReader(entry.Open());
            var bytes = reader.ReadBytes(checked((int)entry.Length));
            var values = new double[state.Length];
            Buffer.BlockCopy(bytes, 0, values, 0, bytes.Length);
            double error = 0;
            for (int i = 0; i < state.Length; i++)
                error = Math.Max(error, Math.Abs(state[i] - values[i]));
            Check(error <= 1e-6, $"{file} maximum error {error:R}");
            return error;
        }

        [Fact]
        public void LeniaCourseReplaysEveryCase()
        {
            string folder = Path.Combine(TestPaths.VectorRoot(), "lenia-course");
            using var archive = ZipFile.OpenRead(Path.Combine(folder, "course.zip"));
            int count = 0;
            Check(LeniaCourse.Published.Matches(LeniaCourse.Rule(.1, .04)), "Wrong fitted rule");
            foreach (string line in File.ReadLines(Path.Combine(folder, "course.csv")).Skip(1))
            {
                string[] row = line.Split(',');
                int index = int.Parse(row[1], CultureInfo.InvariantCulture);
                var rule = row[0] == "baseline" ? LeniaCourse.Rule() : LeniaCourse.Published;
                var world = LeniaCourse.Create(rule, index);
                Check(Hash(world.State.ToArray()) == row[8], "Course start");
                var raw = LeniaExperiment.Write(world);
                Check(LeniaCourse.ReadRule(raw).Matches(rule), "Rule exchange");
                double worst = 0;
                foreach (int g in new[] { 1, 8, 16, 24, 32 })
                {
                    world.Step(g - world.Generation);
                    worst = Math.Max(worst, Compare(archive, $"{row[0]}-{index}-{g}.f64", world.State));
                }
                double score = LeniaCourse.Score(rule, index);
                Check(Math.Abs(score - double.Parse(row[5], CultureInfo.InvariantCulture)) <= 1e-6, "Course score");
                world.Reset();
                Check(raw.SequenceEqual(LeniaExperiment.Write(world)), "Course reset");
                Console.WriteLine(FormattableString.Invariant($"COURSE {row[0]} {index} {score:R} {worst:R}"));
                count++;
            }
            Check(count == 14, "All course cases");
        }
    }
}
