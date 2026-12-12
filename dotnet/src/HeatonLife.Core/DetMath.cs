using System;

namespace HeatonLife
{
    /// <summary>
    /// Deterministic elementary functions (spec/detmath.md): exp, expm1, log, log2, log10,
    /// pow, sin, cos, atan2, asin, acos and tanh computed with float64 addition,
    /// subtraction, multiplication, division and square root only, in a fixed order, so every
    /// platform gives the same bits. <see cref="Math"/>'s versions come from the platform's C
    /// math library, which rounds differently in the last bit on macOS, Linux and Windows; a
    /// simulation that amplifies one-bit differences (Planets) needs these instead. A line
    /// for line port of the Python reference <c>heaton_life.core.detmath</c>; the contract is
    /// sameness, not correct rounding (results are within about one unit in the last place).
    /// Errors follow Python's <c>math</c>: a domain error throws
    /// <see cref="ArgumentOutOfRangeException"/>, a range error <see cref="OverflowException"/>.
    /// </summary>
    public static class DetMath
    {
        private static readonly double Ln2Hi = Bits(0x3FE62E42FEE00000UL); // 0x1.62e42fee00000p-1: ln 2 truncated to 32 bits: k * Ln2Hi is exact for |k| < 2^21
        private static readonly double Ln2Lo = Bits(0x3DEA39EF35793C76UL); // 0x1.a39ef35793c76p-33: ln 2 - Ln2Hi, rounded
        private static readonly double InvLn2 = Bits(0x3FF71547652B82FEUL); // 0x1.71547652b82fep+0: 1/ln 2
        private static readonly double Ln2 = Bits(0x3FE62E42FEFA39EFUL); // 0x1.62e42fefa39efp-1: ln 2
        private static readonly double Ln10 = Bits(0x40026BB1BBB55516UL); // 0x1.26bb1bbb55516p+1: ln 10
        private static readonly double Pio2_1 = Bits(0x3FF921FB54400000UL); // 0x1.921fb54400000p+0: pi/2 truncated to 33 bits
        private static readonly double Pio2_2 = Bits(0x3DD0B4611A600000UL); // 0x1.0b4611a600000p-34: the next 33 bits of pi/2
        private static readonly double Pio2_3 = Bits(0x3BA3198A2E037073UL); // 0x1.3198a2e037073p-69: pi/2 - Pio2_1 - Pio2_2, rounded
        private static readonly double InvPio2 = Bits(0x3FE45F306DC9C883UL); // 0x1.45f306dc9c883p-1: 2/pi
        private static readonly double Pi = Bits(0x400921FB54442D18UL); // 0x1.921fb54442d18p+1: pi
        private static readonly double Pio2 = Bits(0x3FF921FB54442D18UL); // 0x1.921fb54442d18p+0: pi/2
        private static readonly double Pio4 = Bits(0x3FE921FB54442D18UL); // 0x1.921fb54442d18p-1: pi/4
        private static readonly double TanPi8 = Bits(0x3FDA827999FCEF32UL); // 0x1.a827999fcef32p-2: tan(pi/8)
        private static readonly double SqrtHalf = Bits(0x3FE6A09E667F3BCDUL); // 0x1.6a09e667f3bcdp-1: sqrt(1/2)
        private static readonly double Ln2Half = Bits(0x3FD62E42FEFA39EFUL); // 0x1.62e42fefa39efp-2: ln(2)/2
        private static readonly double ExpMax = Bits(0x40862E42FEFA39EFUL); // 0x1.62e42fefa39efp+9: ln(largest double): above it Exp overflows
        private static readonly double L1Lo = Bits(0x3C85555555555555UL); // 0x1.5555555555555p-55: 2/3 - L1, rounded

        // 1/n!, n = 2 .. 13 (e^r - 1)
        private static readonly double E2 = Bits(0x3FE0000000000000UL); // 0x1.0000000000000p-1
        private static readonly double E3 = Bits(0x3FC5555555555555UL); // 0x1.5555555555555p-3
        private static readonly double E4 = Bits(0x3FA5555555555555UL); // 0x1.5555555555555p-5
        private static readonly double E5 = Bits(0x3F81111111111111UL); // 0x1.1111111111111p-7
        private static readonly double E6 = Bits(0x3F56C16C16C16C17UL); // 0x1.6c16c16c16c17p-10
        private static readonly double E7 = Bits(0x3F2A01A01A01A01AUL); // 0x1.a01a01a01a01ap-13
        private static readonly double E8 = Bits(0x3EFA01A01A01A01AUL); // 0x1.a01a01a01a01ap-16
        private static readonly double E9 = Bits(0x3EC71DE3A556C734UL); // 0x1.71de3a556c734p-19
        private static readonly double E10 = Bits(0x3E927E4FB7789F5CUL); // 0x1.27e4fb7789f5cp-22
        private static readonly double E11 = Bits(0x3E5AE64567F544E4UL); // 0x1.ae64567f544e4p-26
        private static readonly double E12 = Bits(0x3E21EED8EFF8D898UL); // 0x1.1eed8eff8d898p-29
        private static readonly double E13 = Bits(0x3DE6124613A86D09UL); // 0x1.6124613a86d09p-33

        // (-1)^k/(2k+1)!, 2k+1 = 3 .. 17 (sine)
        private static readonly double S3 = Bits(0xBFC5555555555555UL); // -0x1.5555555555555p-3
        private static readonly double S5 = Bits(0x3F81111111111111UL); // 0x1.1111111111111p-7
        private static readonly double S7 = Bits(0xBF2A01A01A01A01AUL); // -0x1.a01a01a01a01ap-13
        private static readonly double S9 = Bits(0x3EC71DE3A556C734UL); // 0x1.71de3a556c734p-19
        private static readonly double S11 = Bits(0xBE5AE64567F544E4UL); // -0x1.ae64567f544e4p-26
        private static readonly double S13 = Bits(0x3DE6124613A86D09UL); // 0x1.6124613a86d09p-33
        private static readonly double S15 = Bits(0xBD6AE7F3E733B81FUL); // -0x1.ae7f3e733b81fp-41
        private static readonly double S17 = Bits(0x3CE952C77030AD4AUL); // 0x1.952c77030ad4ap-49

        // (-1)^k/(2k)!, 2k = 4 .. 16 (cosine)
        private static readonly double C4 = Bits(0x3FA5555555555555UL); // 0x1.5555555555555p-5
        private static readonly double C6 = Bits(0xBF56C16C16C16C17UL); // -0x1.6c16c16c16c17p-10
        private static readonly double C8 = Bits(0x3EFA01A01A01A01AUL); // 0x1.a01a01a01a01ap-16
        private static readonly double C10 = Bits(0xBE927E4FB7789F5CUL); // -0x1.27e4fb7789f5cp-22
        private static readonly double C12 = Bits(0x3E21EED8EFF8D898UL); // 0x1.1eed8eff8d898p-29
        private static readonly double C14 = Bits(0xBDA93974A8C07C9DUL); // -0x1.93974a8c07c9dp-37
        private static readonly double C16 = Bits(0x3D2AE7F3E733B81FUL); // 0x1.ae7f3e733b81fp-45

        // 2/(2n+1), n = 1 .. 10 (the logarithm's series)
        private static readonly double L1 = Bits(0x3FE5555555555555UL); // 0x1.5555555555555p-1
        private static readonly double L2 = Bits(0x3FD999999999999AUL); // 0x1.999999999999ap-2
        private static readonly double L3 = Bits(0x3FD2492492492492UL); // 0x1.2492492492492p-2
        private static readonly double L4 = Bits(0x3FCC71C71C71C71CUL); // 0x1.c71c71c71c71cp-3
        private static readonly double L5 = Bits(0x3FC745D1745D1746UL); // 0x1.745d1745d1746p-3
        private static readonly double L6 = Bits(0x3FC3B13B13B13B14UL); // 0x1.3b13b13b13b14p-3
        private static readonly double L7 = Bits(0x3FC1111111111111UL); // 0x1.1111111111111p-3
        private static readonly double L8 = Bits(0x3FBE1E1E1E1E1E1EUL); // 0x1.e1e1e1e1e1e1ep-4
        private static readonly double L9 = Bits(0x3FBAF286BCA1AF28UL); // 0x1.af286bca1af28p-4
        private static readonly double L10 = Bits(0x3FB8618618618618UL); // 0x1.8618618618618p-4

        // (-1)^n/(2n+1), n = 1 .. 20 (arctangent): T[0] is T1
        private static readonly double[] T =
        {
            Bits(0xBFD5555555555555UL), // -0x1.5555555555555p-2
            Bits(0x3FC999999999999AUL), // 0x1.999999999999ap-3
            Bits(0xBFC2492492492492UL), // -0x1.2492492492492p-3
            Bits(0x3FBC71C71C71C71CUL), // 0x1.c71c71c71c71cp-4
            Bits(0xBFB745D1745D1746UL), // -0x1.745d1745d1746p-4
            Bits(0x3FB3B13B13B13B14UL), // 0x1.3b13b13b13b14p-4
            Bits(0xBFB1111111111111UL), // -0x1.1111111111111p-4
            Bits(0x3FAE1E1E1E1E1E1EUL), // 0x1.e1e1e1e1e1e1ep-5
            Bits(0xBFAAF286BCA1AF28UL), // -0x1.af286bca1af28p-5
            Bits(0x3FA8618618618618UL), // 0x1.8618618618618p-5
            Bits(0xBFA642C8590B2164UL), // -0x1.642c8590b2164p-5
            Bits(0x3FA47AE147AE147BUL), // 0x1.47ae147ae147bp-5
            Bits(0xBFA2F684BDA12F68UL), // -0x1.2f684bda12f68p-5
            Bits(0x3FA1A7B9611A7B96UL), // 0x1.1a7b9611a7b96p-5
            Bits(0xBFA0842108421084UL), // -0x1.0842108421084p-5
            Bits(0x3F9F07C1F07C1F08UL), // 0x1.f07c1f07c1f08p-6
            Bits(0xBF9D41D41D41D41DUL), // -0x1.d41d41d41d41dp-6
            Bits(0x3F9BACF914C1BAD0UL), // 0x1.bacf914c1bad0p-6
            Bits(0xBF9A41A41A41A41AUL), // -0x1.a41a41a41a41ap-6
            Bits(0x3F98F9C18F9C18FAUL), // 0x1.8f9c18f9c18fap-6
        };

        private const double ExpMin = -745.25;  // below it Exp is +0.0
        private const double Split = 134217729.0;  // 2^27 + 1, Dekker's splitter
        private const double TrigMax = 1048576.0;  // 2^20: Sin and Cos take |x| <= this
        private static readonly double TwoM64 = Bits(0x3BF0000000000000UL);  // 2^-64
        private static readonly double Two1023 = Bits(0x7FE0000000000000UL);  // 2^1023
        private const double Two53 = 9007199254740992.0;
        private const double Two63 = 9223372036854775808.0;

        private static double Bits(ulong bits) => BitConverter.Int64BitsToDouble(unchecked((long)bits));

        private static bool SignBit(double x) => BitConverter.DoubleToInt64Bits(x) < 0;

        /// <summary>2^n for -1022 &lt;= n &lt;= 1023, built from its bits.</summary>
        private static double Pow2(int n) => BitConverter.Int64BitsToDouble((long)(n + 1023) << 52);

        /// <summary>y · 2^k with one rounding at most: y is within [0.5, 2).</summary>
        private static double Scale(double y, int k)
        {
            if (k > 1023)
                return y * Two1023 * Pow2(k - 1023);
            if (k >= -1022)
                return y * Pow2(k);
            if (k < -1076)
                return 0.0;
            return y * Pow2(k + 64) * TwoM64;
        }

        /// <summary>x = m · 2^e with 0.5 &lt;= |m| &lt; 1, exactly, for finite nonzero x.</summary>
        private static double Frexp(double x, out int e)
        {
            long bits = BitConverter.DoubleToInt64Bits(x);
            int biased = (int)((bits >> 52) & 0x7FF);
            int shift = 0;
            if (biased == 0)
            {
                x *= 18014398509481984.0;  // 2^54: a subnormal becomes normal
                bits = BitConverter.DoubleToInt64Bits(x);
                biased = (int)((bits >> 52) & 0x7FF);
                shift = 54;
            }
            e = biased - 1022 - shift;
            return BitConverter.Int64BitsToDouble((bits & unchecked((long)0x800FFFFFFFFFFFFFUL)) | (1022L << 52));
        }

        private static double TwoSum(double a, double b, out double err)
        {
            double s = a + b;
            double bb = s - a;
            err = (a - (s - bb)) + (b - bb);
            return s;
        }

        private static double SplitHi(double a, out double lo)
        {
            double t = Split * a;
            double hi = t - (t - a);
            lo = a - hi;
            return hi;
        }

        private static double TwoProd(double a, double b, out double err)
        {
            double p = a * b;
            double ah = SplitHi(a, out double al);
            double bh = SplitHi(b, out double bl);
            err = ((ah * bh - p) + ah * bl + al * bh) + al * bl;
            return p;
        }

        /// <summary>(e^r − 1 − r)/r² for |r| &lt;= about ln(2)/2: the Taylor series to r^13.</summary>
        private static double Expm1Tail(double r)
        {
            double q = E13;
            q = E12 + r * q;
            q = E11 + r * q;
            q = E10 + r * q;
            q = E9 + r * q;
            q = E8 + r * q;
            q = E7 + r * q;
            q = E6 + r * q;
            q = E5 + r * q;
            q = E4 + r * q;
            q = E3 + r * q;
            return E2 + r * q;
        }

        /// <summary>hi + lo = k·ln 2 + (r + rlo), k = round(hi / ln 2).</summary>
        private static int ReduceLn2(double hi, double lo, out double r, out double rlo)
        {
            double k = Math.Floor(hi * InvLn2 + 0.5);
            double a = hi - k * Ln2Hi;
            double b = k * Ln2Lo - lo;
            r = TwoSum(a, -b, out rlo);
            return (int)k;
        }

        /// <summary>e^(hi + lo) for ExpMin &lt;= hi &lt;= ExpMax and |lo| tiny beside hi.</summary>
        private static double ExpDd(double hi, double lo)
        {
            int k = ReduceLn2(hi, lo, out double r, out double rlo);
            double one = TwoSum(1.0, r, out double oneLo);
            double y = one + ((oneLo + rlo) + r * r * Expm1Tail(r));
            return Scale(y, k);
        }

        /// <summary>e^x. NaN gives NaN, +∞ gives +∞, below −745.25 (and −∞) gives 0; a finite x
        /// above ln(double.MaxValue) throws <see cref="OverflowException"/>.</summary>
        public static double Exp(double x)
        {
            if (double.IsNaN(x))
                return x;
            if (x > ExpMax)
            {
                if (double.IsPositiveInfinity(x))
                    return x;
                throw new OverflowException("DetMath.Exp: the result overflows.");
            }
            if (x < ExpMin)
                return 0.0;
            return ExpDd(x, 0.0);
        }

        /// <summary>e^x − 1, accurate near 0. Zero keeps its sign; overflow throws as Exp does.</summary>
        public static double Expm1(double x)
        {
            if (double.IsNaN(x) || x == 0.0)
                return x;
            if (-Ln2Half <= x && x <= Ln2Half)
                return x + x * x * Expm1Tail(x);
            if (x < -40.0)
                return -1.0;
            if (x > 36.0)
                return Exp(x) - 1.0;
            int k = ReduceLn2(x, 0.0, out double r, out double rlo);
            double two = Pow2(k);
            double head = TwoSum(two - 1.0, two * r, out double headLo);
            return head + (headLo + two * (rlo + r * r * Expm1Tail(r)));
        }

        /// <summary>ln x as hi + lo, for finite x &gt; 0.</summary>
        private static double LogDd(double x, out double lo)
        {
            double m = Frexp(x, out int e);
            if (m < SqrtHalf)
            {
                m = m * 2.0;
                e = e - 1;
            }
            double f = m - 1.0;
            double d = TwoSum(2.0, f, out double dlo);
            double s = f / d;
            double p = TwoProd(s, d, out double perr);
            double slo = (((f - p) - perr) - s * dlo) / d;
            double z = TwoProd(s, s, out double zlo);
            double q = L10;
            q = L9 + z * q;
            q = L8 + z * q;
            q = L7 + z * q;
            q = L6 + z * q;
            q = L5 + z * q;
            q = L4 + z * q;
            q = L3 + z * q;
            q = L2 + z * q;
            double rest = s * z * z * q;  // 2s^5/5 + 2s^7/7 + ...
            double cube = TwoProd(s, z, out double cubeLo);
            cubeLo = cubeLo + s * zlo;  // s^3 = cube + cubeLo
            double u = TwoProd(cube, L1, out double ulo);
            ulo = ulo + ((cubeLo * L1 + cube * L1Lo) + z * (2.0 * slo));  // 2(s + slo)^3/3
            double ke = e;
            double h = TwoSum(ke * Ln2Hi, 2.0 * s, out double hlo);
            h = TwoSum(h, u, out double hlo2);
            double low = ((hlo + hlo2) + ((2.0 * slo + ulo) + rest)) + ke * Ln2Lo;
            double hi = h + low;
            lo = low - (hi - h);
            return hi;
        }

        /// <summary>ln x. NaN gives NaN, +∞ gives +∞; x &lt;= 0 throws <see cref="ArgumentOutOfRangeException"/>.</summary>
        public static double Log(double x)
        {
            if (double.IsNaN(x))
                return x;
            if (x <= 0.0)
                throw new ArgumentOutOfRangeException(nameof(x), x, "DetMath.Log takes x > 0.");
            if (double.IsPositiveInfinity(x))
                return x;
            return LogDd(x, out _);
        }

        /// <summary>Log(x) / ln 2: what Python's math.log(x, 2) computes, with this class's Log.</summary>
        public static double Log2(double x) => Log(x) / Ln2;

        /// <summary>Log(x) / ln 10.</summary>
        public static double Log10(double x) => Log(x) / Ln10;

        private static bool IsInteger(double y) => Math.Floor(y) == y;

        private static bool IsOddInteger(double y) =>
            Math.Abs(y) < Two53 && IsInteger(y) && ((long)y & 1) != 0;

        /// <summary>
        /// x^y. Shortcuts: y = 0 or x = 1 give 1, y = 1 gives x, y = 2 gives x·x, y = 0.5 gives
        /// √x. A negative x needs an integer y; 0 to a negative power and a negative x to a
        /// fractional one throw <see cref="ArgumentOutOfRangeException"/>, overflow
        /// <see cref="OverflowException"/>. Otherwise e^(y·ln x) from a double-double logarithm.
        /// </summary>
        public static double Pow(double x, double y)
        {
            if (y == 0.0 || x == 1.0)
                return 1.0;
            if (double.IsNaN(x) || double.IsNaN(y))
                return double.NaN;
            if (y == 1.0)
                return x;
            if (y == 2.0)
            {
                double square = x * x;
                if (double.IsInfinity(square) && !double.IsInfinity(x))
                    throw new OverflowException("DetMath.Pow: the result overflows.");
                return square;
            }
            if (double.IsInfinity(y))
            {
                double ax = x < 0.0 ? -x : x;
                if (ax == 1.0)
                    return 1.0;
                return (ax < 1.0) == (y > 0.0) ? 0.0 : double.PositiveInfinity;
            }
            bool negative = false;
            if (x < 0.0)
            {
                if (!IsInteger(y))
                    throw new ArgumentOutOfRangeException(nameof(x), x, "DetMath.Pow: a negative base needs an integer exponent.");
                negative = IsOddInteger(y);
                x = -x;
            }
            if (x == 0.0)
            {
                if (y < 0.0)
                    throw new ArgumentOutOfRangeException(nameof(x), x, "DetMath.Pow: zero to a negative power.");
                return negative ? -0.0 : 0.0;
            }
            if (double.IsPositiveInfinity(x))
            {
                double result = y > 0.0 ? double.PositiveInfinity : 0.0;
                return negative ? -result : result;
            }
            if (y == 0.5)
                return Math.Sqrt(x);
            // Even the closest neighbor of 1 has |log(x)| >= 2^-53. Decide the range
            // before a huge exponent can overflow Dekker's splitter in TwoProd.
            if (Math.Abs(y) >= Two63)
            {
                if (x == 1.0)
                    return 1.0;
                if ((x < 1.0) == (y > 0.0))
                    return 0.0;
                throw new OverflowException("DetMath.Pow: the result overflows.");
            }
            double lh = LogDd(x, out double ll);
            double th = TwoProd(y, lh, out double tl);
            tl = tl + y * ll;
            double hi = th + tl;
            double lo = tl - (hi - th);
            if (hi > ExpMax)
                throw new OverflowException("DetMath.Pow: the result overflows.");
            if (hi < ExpMin)
                return negative ? -0.0 : 0.0;
            double r = ExpDd(hi, lo);
            if (double.IsInfinity(r))  // hi == ExpMax and lo carried the result over the limit.
                throw new OverflowException("DetMath.Pow: the result overflows.");
            return negative ? -r : r;
        }

        /// <summary>x = k·π/2 + (r + rlo), k = round(x·2/π); returns k mod 4.</summary>
        private static int ReduceHalfPi(double x, out double r, out double rlo)
        {
            double k = Math.Floor(x * InvPio2 + 0.5);
            double r1 = x - k * Pio2_1;
            double r2 = TwoSum(r1, -(k * Pio2_2), out double e2);
            r = TwoSum(r2, -(k * Pio2_3), out double e3);
            rlo = e2 + e3;
            return (int)(((long)k % 4 + 4) % 4);
        }

        private static double SinKernel(double r, double rlo)
        {
            double z = r * r;
            double q = S17;
            q = S15 + z * q;
            q = S13 + z * q;
            q = S11 + z * q;
            q = S9 + z * q;
            q = S7 + z * q;
            q = S5 + z * q;
            q = S3 + z * q;
            return r + (rlo * (1.0 - 0.5 * z) + r * z * q);
        }

        private static double CosKernel(double r, double rlo)
        {
            double z = TwoProd(r, r, out double zlo);
            double q = C16;
            q = C14 + z * q;
            q = C12 + z * q;
            q = C10 + z * q;
            q = C8 + z * q;
            q = C6 + z * q;
            q = C4 + z * q;
            double hz = 0.5 * z;
            double w = 1.0 - hz;
            return w + ((((1.0 - w) - hz) - 0.5 * zlo) + (z * z * q - r * rlo));
        }

        private static void CheckTrig(double x)
        {
            if (!(-TrigMax <= x && x <= TrigMax))
                throw new ArgumentOutOfRangeException(nameof(x), x, "DetMath.Sin and Cos take |x| <= 2^20.");
        }

        /// <summary>sin x for |x| &lt;= 2^20 (beyond it, and for infinities, <see cref="ArgumentOutOfRangeException"/>); NaN gives NaN.</summary>
        public static double Sin(double x)
        {
            if (double.IsNaN(x))
                return x;
            CheckTrig(x);
            switch (ReduceHalfPi(x, out double r, out double rlo))
            {
                case 0: return SinKernel(r, rlo);
                case 1: return CosKernel(r, rlo);
                case 2: return -SinKernel(r, rlo);
                default: return -CosKernel(r, rlo);
            }
        }

        /// <summary>cos x for |x| &lt;= 2^20 (beyond it, and for infinities, <see cref="ArgumentOutOfRangeException"/>); NaN gives NaN.</summary>
        public static double Cos(double x)
        {
            if (double.IsNaN(x))
                return x;
            CheckTrig(x);
            switch (ReduceHalfPi(x, out double r, out double rlo))
            {
                case 0: return CosKernel(r, rlo);
                case 1: return -SinKernel(r, rlo);
                case 2: return -CosKernel(r, rlo);
                default: return SinKernel(r, rlo);
            }
        }

        /// <summary>atan v for |v| &lt;= tan(π/8): the series to v^41.</summary>
        private static double AtanKernel(double v)
        {
            double z = v * v;
            double q = T[19];
            for (int i = 18; i >= 0; i--)
                q = T[i] + z * q;
            return v + v * z * q;
        }

        /// <summary>atan u for 0 &lt;= u &lt;= 1.</summary>
        private static double AtanUnit(double u)
        {
            if (u > TanPi8)
                return Pio4 + AtanKernel((u - 1.0) / (u + 1.0));
            return AtanKernel(u);
        }

        /// <summary>The angle of (x, y) in [−π, π], with C99's zeros and infinities; NaN gives NaN.</summary>
        public static double Atan2(double y, double x)
        {
            if (double.IsNaN(x) || double.IsNaN(y))
                return double.NaN;
            bool yNegative = SignBit(y);
            bool xNegative = SignBit(x);
            double sign = yNegative ? -1.0 : 1.0;
            double ay = yNegative ? -y : y;
            double ax = xNegative ? -x : x;
            if (y == 0.0)
                return xNegative ? sign * Pi : y;
            if (x == 0.0)
                return sign * Pio2;
            if (double.IsPositiveInfinity(ax))
            {
                if (double.IsPositiveInfinity(ay))
                    return sign * (xNegative ? 3.0 * Pio4 : Pio4);
                return xNegative ? sign * Pi : sign * 0.0;
            }
            if (double.IsPositiveInfinity(ay))
                return sign * Pio2;
            double a = ay > ax ? Pio2 - AtanUnit(ax / ay) : AtanUnit(ay / ax);
            if (xNegative)
                a = Pi - a;
            return sign * a;
        }

        /// <summary>asin x for −1 &lt;= x &lt;= 1 (else <see cref="ArgumentOutOfRangeException"/>); NaN gives NaN.</summary>
        public static double Asin(double x)
        {
            if (double.IsNaN(x))
                return x;
            if (!(-1.0 <= x && x <= 1.0))
                throw new ArgumentOutOfRangeException(nameof(x), x, "DetMath.Asin takes -1 <= x <= 1.");
            return Atan2(x, Math.Sqrt((1.0 - x) * (1.0 + x)));
        }

        /// <summary>acos x for −1 &lt;= x &lt;= 1 (else <see cref="ArgumentOutOfRangeException"/>); NaN gives NaN.</summary>
        public static double Acos(double x)
        {
            if (double.IsNaN(x))
                return x;
            if (!(-1.0 <= x && x <= 1.0))
                throw new ArgumentOutOfRangeException(nameof(x), x, "DetMath.Acos takes -1 <= x <= 1.");
            return Atan2(Math.Sqrt((1.0 - x) * (1.0 + x)), x);
        }

        /// <summary>tanh x: Expm1(2|x|)/(Expm1(2|x|) + 2), and ±1 past |x| = 22. Zero keeps its sign.</summary>
        public static double Tanh(double x)
        {
            if (double.IsNaN(x) || x == 0.0)
                return x;
            double ax = x < 0.0 ? -x : x;
            double t;
            if (ax > 22.0)
            {
                t = 1.0;
            }
            else
            {
                double e = Expm1(2.0 * ax);
                t = e / (e + 2.0);
            }
            return x < 0.0 ? -t : t;
        }
    }
}
