using System;
using System.Collections.Generic;
using System.IO;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>
    /// Planets takes every transcendental from <see cref="DetMath"/> (spec/detmath.md;
    /// spec/planets.md, "Replay and numerical agreement"). <see cref="Math"/>'s versions come
    /// from the platform's C library and differ in the last bit between macOS, Linux and
    /// Windows, which Planets amplifies into a different history.
    /// </summary>
    public class PlanetsDeterministicMathTests
    {
        private static readonly string[] Forbidden =
        {
            "Exp", "Log", "Log10", "Log2", "Pow", "Sin", "Cos", "Tan", "Asin", "Acos", "Atan",
            "Atan2", "Sinh", "Cosh", "Tanh", "Asinh", "Acosh", "Atanh", "Cbrt", "ScaleB",
            "IEEERemainder", "FusedMultiplyAdd",
        };

        [Fact]
        public void PlanetsUsesNoPlatformTranscendentals()
        {
            string root = Path.GetDirectoryName(TestPaths.VectorRoot())!;
            string[] files = Directory.GetFiles(Path.Combine(root, "dotnet", "src", "HeatonLife.Core", "Planet"), "*.cs");
            Assert.True(files.Length > 50);
            var found = new List<string>();
            foreach (string file in files)
                foreach (string hit in Hits(File.ReadAllText(file)))
                    found.Add(Path.GetFileName(file) + ": " + hit);
            Assert.Empty(found);
        }

        [Fact]
        public void TheScanSeesWhatItForbids()
        {
            const string sample = "x = Math.Exp(1) + System.Math.Pow(2, .5) + MathF.Sin(1f) + DetMath.Log(2) + Math.Sqrt(2) + Math.Max(1, 2);";
            Assert.Equal(new[] { "Math.Exp(", "Math.Pow(", "MathF.Sin(" }, Hits(sample));
        }

        /// <summary>Calls of Math.X( or MathF.X( for a forbidden X; DetMath.X( is not one.</summary>
        private static List<string> Hits(string source)
        {
            var hits = new List<string>();
            foreach (string type in new[] { "Math.", "MathF." })
            {
                int at = 0;
                while ((at = source.IndexOf(type, at, StringComparison.Ordinal)) >= 0)
                {
                    int start = at;
                    at += type.Length;
                    if (start > 0 && (char.IsLetterOrDigit(source[start - 1]) || source[start - 1] == '_'))
                        continue;
                    int end = at;
                    while (end < source.Length && char.IsLetterOrDigit(source[end]))
                        end++;
                    string name = source.Substring(at, end - at);
                    if (end < source.Length && source[end] == '(' && Array.IndexOf(Forbidden, name) >= 0)
                        hits.Add(type + name + "(");
                }
            }
            return hits;
        }
    }
}
