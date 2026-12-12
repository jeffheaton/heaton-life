# detmath: deterministic elementary functions (pinned)

`exp`, `expm1`, `log`, `log2`, `log10`, `pow`, `sin`, `cos`, `atan2`, `asin`, `acos` and
`tanh` on float64, computed the same way, bit for bit, by every implementation. Python
`heaton_life.core.detmath`, C# `HeatonLife.DetMath`.

A platform's versions of these come from its C math library, and the libraries
legitimately differ in the last bit: macOS's libm, glibc and Windows' UCRT each return a
neighbor of the correctly rounded result on their own small share of inputs (on macOS, 659
of the 1.02 million calls one Planets census run makes, 0.06%). CPython's `math` and
.NET's `Math` both call that library. [Planets](planets.md) amplifies a difference of one
bit over billions of years: before this page, seed 20005 of `solar-earth` reached 431.6
million intelligent residents on macOS, 447.7 million on Linux and 522.9 million on
Windows (2026-12-11), the same in Python and C# on each system. So Planets calls these
functions and never the platform's. Like [pow10.md](pow10.md) and [turns.md](turns.md),
the page replaces a platform primitive with a fixed procedure; unlike them it works in
float64, because Planets calls these about a million times per run.

## Contract

**Sameness, not correct rounding.** Each function below uses only float64 addition,
subtraction, multiplication, division and square root (each rounded to nearest, ties to
even), exact operations (comparison, sign tests, `floor`, `frexp`, multiplying by a power
of two) and the constants in the table, in the order written. Under the library's platform
contract ([README](README.md#determinism-contract): no fused multiply-add, no extended
precision, gradual underflow) every implementation therefore computes the same bits. An
implementation evaluates each line exactly as parenthesized, left to right where it is
not: `a + b * c * d` is `a + ((b · c) · d)`, never reassociated.

Measured against mpmath at 160 bits on the suite's seeded draws (each function's sweep in
`python/tests/test_detmath.py`, whose bounds add a margin):

| function | range swept | worst error | correctly rounded |
|---|---|---|---|
| `exp` | −745 … 709 | 0.62 ulp | 98% |
| `expm1` | −2 … 2 | 0.93 ulp | 97% |
| `log` | e^−700 … e^700; 0.5 … 2 | 0.50 ulp | 99.98% |
| `pow` | x 0.01 … 2, y −40 … 40 | 0.66 ulp | 98% |
| `pow` | x 0.05 … 1.3, integer y 3 … 900 | 1.6 ulp | 97% |
| `sin`, `cos` | −10 … 10; ±10⁶ | 0.67 ulp | 98% |
| `tanh` | −3 … 3 | 2.1 ulp | 86% |
| `atan2`, `asin`, `acos` | the unit square; −1 … 1 | 2.8 ulp | 66–74% |

Errors follow Python's `math` module: a domain error (C#: `ArgumentOutOfRangeException`)
where `math` raises `ValueError`, a range error (C#: `OverflowException`) where it raises
`OverflowError`. NaN in gives NaN out unless a case below says otherwise.

## Helpers

All exact under the platform contract.

```
two_sum(a, b):            # a + b = s + e exactly
    s = a + b; bb = s − a
    return (s, (a − (s − bb)) + (b − bb))

split(a):                 # Dekker: a = hi + lo, each half 26 bits
    t = SPLIT · a; hi = t − (t − a)
    return (hi, a − hi)

two_prod(a, b):           # a · b = p + e exactly (|a|, |b| < 2^996, no underflow)
    p = a · b; (ah, al) = split(a); (bh, bl) = split(b)
    return (p, ((ah·bh − p) + ah·bl + al·bh) + al·bl)

pow2(n):                  # 2^n, −1022 ≤ n ≤ 1023, built exactly (bits or ldexp(1, n))

scale(y, k):              # y · 2^k, y within [0.5, 2), k an integer: one rounding at most
    k > 1023:   return (y · 2^1023) · pow2(k − 1023)
    k ≥ −1022:  return y · pow2(k)
    k < −1076:  return +0.0
    otherwise:  return (y · pow2(k + 64)) · 2^−64
```

`frexp(x)` splits a finite, nonzero `x` into `m · 2^e` with `0.5 ≤ |m| < 1`, exactly
(subnormals included).

## Constants

| name | float64 | what |
|---|---|---|
| `LN2_HI` | `0x1.62e42fee00000p-1` | ln 2 truncated to 32 bits: `k · LN2_HI` is exact for \|k\| < 2^21 |
| `LN2_LO` | `0x1.a39ef35793c76p-33` | ln 2 − `LN2_HI`, rounded |
| `INV_LN2` | `0x1.71547652b82fep+0` | 1/ln 2 |
| `LN2` | `0x1.62e42fefa39efp-1` | ln 2 |
| `LN10` | `0x1.26bb1bbb55516p+1` | ln 10 |
| `PIO2_1` | `0x1.921fb54400000p+0` | π/2 truncated to 33 bits |
| `PIO2_2` | `0x1.0b4611a600000p-34` | the next 33 bits of π/2 |
| `PIO2_3` | `0x1.3198a2e037073p-69` | π/2 − `PIO2_1` − `PIO2_2`, rounded |
| `INV_PIO2` | `0x1.45f306dc9c883p-1` | 2/π |
| `PI`, `PIO2`, `PIO4` | `0x1.921fb54442d18p+1`, `p+0`, `p-1` | π, π/2, π/4 |
| `TAN_PI_8` | `0x1.a827999fcef32p-2` | tan(π/8) |
| `SQRT_HALF` | `0x1.6a09e667f3bcdp-1` | √½ |
| `LN2_HALF` | `0x1.62e42fefa39efp-2` | (ln 2)/2 |
| `EXP_MAX` | `0x1.62e42fefa39efp+9` | 709.78…: above it `exp` overflows |
| `EXP_MIN` | −745.25 | below it `exp` is +0.0 |
| `SPLIT` | 134217729 | 2^27 + 1 |
| `TRIG_MAX` | 1048576 | 2^20 |
| `E2` … `E13` | the nearest float64 to 1/n!, n = 2 … 13 | e^r − 1 |
| `S3` … `S17` | nearest to (−1)^k/(2k+1)!, 2k+1 = 3 … 17 | sine |
| `C4` … `C16` | nearest to (−1)^k/(2k)!, 2k = 4 … 16 | cosine |
| `L1` … `L10` | nearest to 2/(2n+1), n = 1 … 10 | the logarithm's series |
| `L1_LO` | `0x1.5555555555555p-55` | 2/3 − `L1`, rounded |
| `T1` … `T20` | nearest to (−1)^n/(2n+1), n = 1 … 20 | arctangent |

The series coefficients are written out as hex in both ports; the Python suite derives
each from `fractions.Fraction` and requires the ports' table to equal it.

## exp and expm1

```
expm1_tail(r):            # (e^r − 1 − r)/r², |r| ≤ about ln(2)/2: Horner, E13 first
    q = E13; q = E12 + r·q; … ; q = E3 + r·q
    return E2 + r·q

reduce_ln2(hi, lo):       # hi + lo = k·ln 2 + (r + rlo)
    k = floor(hi · INV_LN2 + 0.5)
    a = hi − k·LN2_HI     # exact
    b = k·LN2_LO − lo
    (r, rlo) = two_sum(a, −b)
    return (k, r, rlo)

exp_dd(hi, lo):           # e^(hi + lo), EXP_MIN ≤ hi ≤ EXP_MAX
    (k, r, rlo) = reduce_ln2(hi, lo)
    (one, one_lo) = two_sum(1, r)
    return scale(one + ((one_lo + rlo) + r·r·expm1_tail(r)), k)
```

`exp(x)`: NaN → NaN; `x > EXP_MAX` → +∞ when `x` is +∞, else a range error;
`x < EXP_MIN` (−∞ included) → +0.0; else `exp_dd(x, 0)`.

`expm1(x)`: NaN or ±0 → `x`; `|x| ≤ LN2_HALF` → `x + x·x·expm1_tail(x)`; `x < −40` → −1;
`x > 36` → `exp(x) − 1`; otherwise:

```
(k, r, rlo) = reduce_ln2(x, 0); two = pow2(k)
(head, head_lo) = two_sum(two − 1, two·r)
return head + (head_lo + two·(rlo + r·r·expm1_tail(r)))
```

## log, log2 and log10

```
log_dd(x):                # ln x = hi + lo, finite x > 0
    (m, e) = frexp(x); if m < SQRT_HALF: m = m·2; e = e − 1
    f = m − 1                                   # exact
    (d, dlo) = two_sum(2, f); s = f / d
    (p, perr) = two_prod(s, d)
    slo = (((f − p) − perr) − s·dlo) / d        # s + slo = f/(2 + f)
    (z, zlo) = two_prod(s, s)
    q = L10; q = L9 + z·q; … ; q = L2 + z·q
    rest = s·z·z·q                              # 2s⁵/5 + 2s⁷/7 + …
    (cube, cube_lo) = two_prod(s, z); cube_lo = cube_lo + s·zlo
    (u, ulo) = two_prod(cube, L1)
    ulo = ulo + ((cube_lo·L1 + cube·L1_LO) + z·(2·slo))   # 2(s + slo)³/3
    (h, hlo) = two_sum(e·LN2_HI, 2·s)
    (h, hlo2) = two_sum(h, u)
    low = ((hlo + hlo2) + ((2·slo + ulo) + rest)) + e·LN2_LO
    hi = h + low
    return (hi, low − (hi − h))
```

`log(x)`: NaN → NaN; `x ≤ 0` → a domain error; +∞ → +∞; else `hi` of `log_dd(x)`.
`log2(x) = log(x) / LN2` (what `math.log(x, 2)` computes); `log10(x) = log(x) / LN10`.

## pow

`pow(x, y)`, in this order:

1. `y = 0` or `x = 1` → 1. Then NaN in either → NaN. `y = 1` → `x`.
   `y = 2` → `x·x`, with a range error if a finite base squares to infinity.
2. `y = ±∞`: `|x| = 1` → 1; `|x| < 1` and `y = +∞`, or `|x| > 1` and `y = −∞` → +0.0; else +∞.
3. `x < 0`: a non-integer `y` is a domain error; else `negative` is "`y` is an odd integer"
   (`|y| < 2^53` and `y = floor(y)` and `y` odd) and `x = −x`.
4. `x = ±0`: `y < 0` is a domain error; else ±0.0 by `negative`.
5. `x = +∞`: +∞ for `y > 0`, else +0.0; negated when `negative`.
6. `y = 0.5` → `sqrt(x)`.
7. For `|y| ≥ 2^63`, return 1 if `x = 1` (including a base of −1 before step 3).
   Return +0.0 if `(x < 1) = (y > 0)`, otherwise raise a range error. Every such
   exponent is even. Even the closest binary64 neighbor of 1 has `|ln x| ≥ 2^−53`,
   so `|y·ln x| ≥ 1024`. This check keeps the splitter in `two_prod` finite.
8. Otherwise:
   ```
   (lh, ll) = log_dd(x)
   (th, tl) = two_prod(y, lh); tl = tl + y·ll
   hi = th + tl; lo = tl − (hi − th)
   hi > EXP_MAX → a range error;  hi < EXP_MIN → ±0.0 by negative
   r = exp_dd(hi, lo)
   r = +∞ → a range error   # the low term can overflow the result at hi = EXP_MAX
   return −r when negative, else r
   ```

The shortcuts give exactly what a correctly rounded `pow` gives (`x·x` and `sqrt` round
once). Planets' integer powers (up to 840) take step 8.

## sin and cos

```
reduce_half_pi(x):        # x = k·π/2 + (r + rlo), |x| ≤ TRIG_MAX
    k = floor(x · INV_PIO2 + 0.5)
    r1 = x − k·PIO2_1                           # exact
    (r2, e2) = two_sum(r1, −(k·PIO2_2))         # k·PIO2_2 exact
    (r, e3) = two_sum(r2, −(k·PIO2_3))
    return (k mod 4, r, e2 + e3)                # k mod 4 in 0 … 3

sin_kernel(r, rlo):
    z = r·r; q = S17; q = S15 + z·q; … ; q = S3 + z·q
    return r + (rlo·(1 − 0.5·z) + r·z·q)

cos_kernel(r, rlo):
    (z, zlo) = two_prod(r, r); q = C16; q = C14 + z·q; … ; q = C4 + z·q
    hz = 0.5·z; w = 1 − hz
    return w + ((((1 − w) − hz) − 0.5·zlo) + (z·z·q − r·rlo))
```

`sin(x)`, `cos(x)`: NaN → NaN; `|x| > TRIG_MAX` (±∞ included) → a domain error. With
`(q, r, rlo) = reduce_half_pi(x)`, `sin` is `sin_kernel`, `cos_kernel`, `−sin_kernel`,
`−cos_kernel` for `q = 0, 1, 2, 3`, and `cos` is `cos_kernel`, `−sin_kernel`,
`−cos_kernel`, `sin_kernel`.

## atan2, asin and acos

```
atan_kernel(v):           # |v| ≤ TAN_PI_8: Horner from T20 down to T1
    z = v·v; q = T20; q = T19 + z·q; … ; q = T1 + z·q
    return v + v·z·q

atan_unit(u):             # 0 ≤ u ≤ 1
    u > TAN_PI_8: return PIO4 + atan_kernel((u − 1)/(u + 1))
    otherwise:    return atan_kernel(u)
```

`atan2(y, x)`: NaN in either → NaN. `sign` is −1 when `y`'s sign bit is set, else 1;
`ax`, `ay` are the magnitudes; `x` is "negative" when its sign bit is set (−0 included).
Then, in order: `y = ±0` → `sign·PI` when `x` is negative, else `y`; `x = ±0` →
`sign·PIO2`; `ax = ∞` → `sign·(3·PIO4)` or `sign·PIO4` when `ay = ∞` (by `x`'s sign),
else `sign·PI` or `sign·0`; `ay = ∞` → `sign·PIO2`. Otherwise `a = PIO2 − atan_unit(ax/ay)`
when `ay > ax`, else `atan_unit(ay/ax)`; `a = PI − a` when `x` is negative; return
`sign·a`.

`asin(x) = atan2(x, sqrt((1 − x)·(1 + x)))`, `acos(x) = atan2(sqrt((1 − x)·(1 + x)), x)`:
NaN → NaN; `|x| > 1` → a domain error.

## tanh

NaN or ±0 → `x`. `ax = |x|`; `t = 1` when `ax > 22`, else `e = expm1(2·ax)` and
`t = e/(e + 2)`; return `−t` for negative `x`, else `t`.

## Known answers

`vectors/detmath/known-answers` (spec version 0.17.0) lists 540 calls: the edges above
(signed zeros, infinities, NaN, the overflow and underflow thresholds, subnormal results,
`π/4` either side of a quadrant, `TRIG_MAX`, every `pow` special case and its errors) and
seeded random draws over each function's working range. Each case gives its arguments
and result as IEEE-754 bit patterns, or `"error": "domain"` / `"range"`; a NaN result
matches any NaN.
