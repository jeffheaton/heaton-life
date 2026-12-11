using System;
using System.IO;
using System.Text.Json;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>
    /// detmath vectors (spec/detmath.md): every call must give the Python reference's result
    /// bit for bit (a NaN matches any NaN), or throw the error the case names. Strict: an
    /// unknown key fails the case.
    /// </summary>
    public class DetMathConformanceTests
    {
        [Fact]
        public void KnownAnswers()
        {
            string path = Path.Combine(TestPaths.VectorRoot(), "detmath", "known-answers", "params.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var root = doc.RootElement;
            int rootKeys = 0;
            foreach (var property in root.EnumerateObject())
            {
                Assert.Contains(property.Name, new[] { "spec_version", "family", "tier", "cases" });
                rootKeys++;
            }
            Assert.Equal(4, rootKeys);
            Assert.Equal("0.17.0", root.GetProperty("spec_version").GetString());
            Assert.Equal("detmath", root.GetProperty("family").GetString());
            Assert.Equal("bit-exact", root.GetProperty("tier").GetString());
            int count = 0;
            foreach (var c in root.GetProperty("cases").EnumerateArray())
            {
                int keys = 0;
                foreach (var property in c.EnumerateObject())
                {
                    Assert.Contains(property.Name, new[] { "function", "args", "expected", "error" });
                    keys++;
                }
                Assert.Equal(3, keys);
                string function = c.GetProperty("function").GetString()!;
                var args = c.GetProperty("args");
                double a = Double(args[0].GetString()!);
                double b = args.GetArrayLength() > 1 ? Double(args[1].GetString()!) : double.NaN;
                Func<double> call = () => Call(function, a, b, args.GetArrayLength());
                if (c.TryGetProperty("error", out var error))
                {
                    if (error.GetString() == "domain")
                        Assert.Throws<ArgumentOutOfRangeException>(() => call());
                    else
                        Assert.Throws<OverflowException>(() => call());
                }
                else
                {
                    double got = call();
                    string want = c.GetProperty("expected").GetString()!;
                    if (double.IsNaN(Double(want)))
                        Assert.True(double.IsNaN(got), $"{function}({Describe(args)}): got {Bits(got)}");
                    else
                        Assert.True(Bits(got) == want, $"{function}({Describe(args)}): got {Bits(got)}, want {want}");
                }
                count++;
            }
            Assert.Equal(528, count);
        }

        [Fact]
        public void ShortcutsMatchTheExactOperations()
        {
            var rng = new Random(7);
            for (int i = 0; i < 200; i++)
            {
                double x = 0.001 + rng.NextDouble() * 1000;
                Assert.Equal(x * x, DetMath.Pow(x, 2));
                Assert.Equal(Math.Sqrt(x), DetMath.Pow(x, 0.5));
                Assert.Equal(x, DetMath.Pow(x, 1));
            }
        }

        [Fact]
        public void StaysWithinAnUlpOrTwoOfThePlatform()
        {
            // Not a parity test (the vector is): a gross porting slip shows here as a large
            // difference from Math on ordinary arguments.
            var rng = new Random(11);
            for (int i = 0; i < 2000; i++)
            {
                double x = -10 + 20 * rng.NextDouble(), p = 0.05 + rng.NextDouble();
                Assert.True(Ulps(DetMath.Exp(x), Math.Exp(x)) <= 2, $"Exp({x})");
                Assert.True(Ulps(DetMath.Sin(x), Math.Sin(x)) <= 2, $"Sin({x})");
                Assert.True(Ulps(DetMath.Cos(x), Math.Cos(x)) <= 2, $"Cos({x})");
                Assert.True(Ulps(DetMath.Log(p * 100), Math.Log(p * 100)) <= 2, $"Log({p * 100})");
                Assert.True(Ulps(DetMath.Pow(p, x * 10), Math.Pow(p, x * 10)) <= 4, $"Pow({p}, {x * 10})");
                Assert.True(Ulps(DetMath.Tanh(x / 3), Math.Tanh(x / 3)) <= 4, $"Tanh({x / 3})");
            }
        }

        private static double Call(string function, double a, double b, int arity)
        {
            Assert.Equal(function == "pow" || function == "atan2" ? 2 : 1, arity);
            switch (function)
            {
                case "exp": return DetMath.Exp(a);
                case "expm1": return DetMath.Expm1(a);
                case "log": return DetMath.Log(a);
                case "log2": return DetMath.Log2(a);
                case "log10": return DetMath.Log10(a);
                case "pow": return DetMath.Pow(a, b);
                case "sin": return DetMath.Sin(a);
                case "cos": return DetMath.Cos(a);
                case "atan2": return DetMath.Atan2(a, b);
                case "asin": return DetMath.Asin(a);
                case "acos": return DetMath.Acos(a);
                case "tanh": return DetMath.Tanh(a);
                default: throw new InvalidOperationException("unknown function " + function);
            }
        }

        private static double Ulps(double got, double want)
        {
            if (got == want)
                return 0;
            long a = BitConverter.DoubleToInt64Bits(got), b = BitConverter.DoubleToInt64Bits(want);
            return Math.Abs((double)(a - b));
        }

        private static string Describe(JsonElement args)
        {
            var parts = new string[args.GetArrayLength()];
            for (int i = 0; i < parts.Length; i++)
                parts[i] = Double(args[i].GetString()!).ToString("R");
            return string.Join(", ", parts);
        }

        private static double Double(string bits) =>
            BitConverter.Int64BitsToDouble(unchecked((long)Convert.ToUInt64(bits.Substring(2), 16)));

        private static string Bits(double value) => $"0x{BitConverter.DoubleToInt64Bits(value):X16}";
    }
}
