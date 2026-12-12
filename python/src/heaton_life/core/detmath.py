"""detmath — deterministic elementary functions (spec/detmath.md).

A platform's ``exp``, ``log``, ``pow``, ``sin`` and ``cos`` come from its C math library,
and those libraries round differently in the last bit: macOS, glibc and Windows' UCRT
each return a neighbor of the correct result on their own small share of inputs.
CPython's ``math`` and .NET's ``Math`` both call that library, so a simulation that
amplifies small differences (Planets does, over billions of years) produced a different
world on each operating system from the same seed (measured 2026-12-11: seed 20005 reached
431.6 million intelligent residents on macOS, 447.7 million on Linux, 522.9 million on
Windows).

These functions use only IEEE-754 binary64 addition, subtraction, multiplication,
division and square root, exact operations (comparison, floor, splitting a float into
mantissa and exponent, multiplying by a power of two) and the constants on the spec page,
in the order the page gives. Under the library's platform contract (round to nearest even,
no fused multiply-add, no extended precision, gradual underflow: spec/README.md) every
implementation computes the same bits. The contract is sameness, not correct rounding:
results are within about one unit in the last place of the true value.
"""

from __future__ import annotations

import math

_h = float.fromhex

# Constants (spec/detmath.md "Constants"); each is a float64 given by its hex form.
LN2_HI = _h("0x1.62e42fee00000p-1")  # ln 2 to 32 bits: k * LN2_HI is exact for |k| < 2**21
LN2_LO = _h("0x1.a39ef35793c76p-33")  # ln 2 - LN2_HI, rounded
INV_LN2 = _h("0x1.71547652b82fep+0")
LN2 = _h("0x1.62e42fefa39efp-1")
LN10 = _h("0x1.26bb1bbb55516p+1")
PIO2_1 = _h("0x1.921fb54400000p+0")  # pi/2 to 33 bits
PIO2_2 = _h("0x1.0b4611a600000p-34")  # the next 33 bits
PIO2_3 = _h("0x1.3198a2e037073p-69")  # the rest, rounded
INV_PIO2 = _h("0x1.45f306dc9c883p-1")
PI = _h("0x1.921fb54442d18p+1")
PIO2 = _h("0x1.921fb54442d18p+0")
PIO4 = _h("0x1.921fb54442d18p-1")
TAN_PI_8 = _h("0x1.a827999fcef32p-2")
SQRT_HALF = _h("0x1.6a09e667f3bcdp-1")
LN2_HALF = _h("0x1.62e42fefa39efp-2")
EXP_MAX = _h("0x1.62e42fefa39efp+9")  # ln(largest double): above it exp overflows
EXP_MIN = -745.25  # below it exp is 0 (the least subnormal is about e**-744.44)
SPLIT = 134217729.0  # 2**27 + 1, Dekker's splitter
TRIG_MAX = 1048576.0  # 2**20: sin and cos take |x| <= this

# 1/n! for n = 2 .. 13 (the e**r - 1 series)
E2 = _h("0x1.0000000000000p-1")
E3 = _h("0x1.5555555555555p-3")
E4 = _h("0x1.5555555555555p-5")
E5 = _h("0x1.1111111111111p-7")
E6 = _h("0x1.6c16c16c16c17p-10")
E7 = _h("0x1.a01a01a01a01ap-13")
E8 = _h("0x1.a01a01a01a01ap-16")
E9 = _h("0x1.71de3a556c734p-19")
E10 = _h("0x1.27e4fb7789f5cp-22")
E11 = _h("0x1.ae64567f544e4p-26")
E12 = _h("0x1.1eed8eff8d898p-29")
E13 = _h("0x1.6124613a86d09p-33")

# (-1)**k / (2k+1)! for 2k+1 = 3 .. 17 (sine)
S3 = -_h("0x1.5555555555555p-3")
S5 = _h("0x1.1111111111111p-7")
S7 = -_h("0x1.a01a01a01a01ap-13")
S9 = _h("0x1.71de3a556c734p-19")
S11 = -_h("0x1.ae64567f544e4p-26")
S13 = _h("0x1.6124613a86d09p-33")
S15 = -_h("0x1.ae7f3e733b81fp-41")
S17 = _h("0x1.952c77030ad4ap-49")

# (-1)**k / (2k)! for 2k = 4 .. 16 (cosine)
C4 = _h("0x1.5555555555555p-5")
C6 = -_h("0x1.6c16c16c16c17p-10")
C8 = _h("0x1.a01a01a01a01ap-16")
C10 = -_h("0x1.27e4fb7789f5cp-22")
C12 = _h("0x1.1eed8eff8d898p-29")
C14 = -_h("0x1.93974a8c07c9dp-37")
C16 = _h("0x1.ae7f3e733b81fp-45")

# 2/(2n+1) for n = 1 .. 10 (log's atanh series)
L1 = _h("0x1.5555555555555p-1")
L1_LO = _h("0x1.5555555555555p-55")  # 2/3 - L1, rounded
L2 = _h("0x1.999999999999ap-2")
L3 = _h("0x1.2492492492492p-2")
L4 = _h("0x1.c71c71c71c71cp-3")
L5 = _h("0x1.745d1745d1746p-3")
L6 = _h("0x1.3b13b13b13b14p-3")
L7 = _h("0x1.1111111111111p-3")
L8 = _h("0x1.e1e1e1e1e1e1ep-4")
L9 = _h("0x1.af286bca1af28p-4")
L10 = _h("0x1.8618618618618p-4")

# (-1)**n / (2n+1) for n = 1 .. 20 (arctangent)
T = (
    -_h("0x1.5555555555555p-2"),
    _h("0x1.999999999999ap-3"),
    -_h("0x1.2492492492492p-3"),
    _h("0x1.c71c71c71c71cp-4"),
    -_h("0x1.745d1745d1746p-4"),
    _h("0x1.3b13b13b13b14p-4"),
    -_h("0x1.1111111111111p-4"),
    _h("0x1.e1e1e1e1e1e1ep-5"),
    -_h("0x1.af286bca1af28p-5"),
    _h("0x1.8618618618618p-5"),
    -_h("0x1.642c8590b2164p-5"),
    _h("0x1.47ae147ae147bp-5"),
    -_h("0x1.2f684bda12f68p-5"),
    _h("0x1.1a7b9611a7b96p-5"),
    -_h("0x1.0842108421084p-5"),
    _h("0x1.f07c1f07c1f08p-6"),
    -_h("0x1.d41d41d41d41dp-6"),
    _h("0x1.bacf914c1bad0p-6"),
    -_h("0x1.a41a41a41a41ap-6"),
    _h("0x1.8f9c18f9c18fap-6"),
)

_INF = math.inf
_NAN = math.nan
_TWO_M64 = 2.0**-64
_TWO_1023 = 2.0**1023
_DOMAIN = "math domain error"
_RANGE = "math range error"


def _pow2(n: int) -> float:
    """2**n for -1022 <= n <= 1023: exact (math.ldexp of 1 rounds nothing here)."""
    return math.ldexp(1.0, n)


def _scale(y: float, k: int) -> float:
    """y * 2**k with one rounding at most: y is within [0.5, 2) and k an integer."""
    if k > 1023:
        return y * _TWO_1023 * _pow2(k - 1023)
    if k >= -1022:
        return y * _pow2(k)
    if k < -1076:
        return 0.0
    return y * _pow2(k + 64) * _TWO_M64


def _two_sum(a: float, b: float) -> tuple[float, float]:
    s = a + b
    bb = s - a
    return s, (a - (s - bb)) + (b - bb)


def _split(a: float) -> tuple[float, float]:
    t = SPLIT * a
    hi = t - (t - a)
    return hi, a - hi


def _two_prod(a: float, b: float) -> tuple[float, float]:
    p = a * b
    ah, al = _split(a)
    bh, bl = _split(b)
    return p, ((ah * bh - p) + ah * bl + al * bh) + al * bl


def _expm1_tail(r: float) -> float:
    """(e**r - 1 - r) / r**2 for |r| <= about ln(2)/2: the Taylor series to r**13."""
    q = E13
    q = E12 + r * q
    q = E11 + r * q
    q = E10 + r * q
    q = E9 + r * q
    q = E8 + r * q
    q = E7 + r * q
    q = E6 + r * q
    q = E5 + r * q
    q = E4 + r * q
    q = E3 + r * q
    return E2 + r * q


def _reduce_ln2(hi: float, lo: float) -> tuple[int, float, float]:
    """hi + lo = k*ln 2 + (r + rlo), k = round(hi / ln 2), |r| <= about ln(2)/2."""
    k = math.floor(hi * INV_LN2 + 0.5)
    a = hi - k * LN2_HI
    b = k * LN2_LO - lo
    r, rlo = _two_sum(a, -b)
    return k, r, rlo


def _exp_dd(hi: float, lo: float) -> float:
    """e**(hi + lo) for EXP_MIN <= hi <= EXP_MAX and |lo| tiny beside hi."""
    k, r, rlo = _reduce_ln2(hi, lo)
    one, one_lo = _two_sum(1.0, r)
    y = one + ((one_lo + rlo) + r * r * _expm1_tail(r))
    return _scale(y, k)


def exp(x: float) -> float:
    """e**x. NaN gives NaN, +inf gives +inf, below EXP_MIN (and -inf) gives 0.0; a finite
    x above EXP_MAX raises OverflowError, as math.exp does."""
    if math.isnan(x):
        return x
    if x > EXP_MAX:
        if x == _INF:
            return _INF
        raise OverflowError(_RANGE)
    if x < EXP_MIN:
        return 0.0
    return _exp_dd(x, 0.0)


def expm1(x: float) -> float:
    """e**x - 1, accurate near 0. Zero keeps its sign; overflow raises as exp does."""
    if math.isnan(x) or x == 0.0:
        return x
    if -LN2_HALF <= x <= LN2_HALF:
        return x + x * x * _expm1_tail(x)
    if x < -40.0:
        return -1.0
    if x > 36.0:
        return exp(x) - 1.0
    k, r, rlo = _reduce_ln2(x, 0.0)
    two = _pow2(k)
    head, head_lo = _two_sum(two - 1.0, two * r)
    return head + (head_lo + two * (rlo + r * r * _expm1_tail(r)))


def _log_dd(x: float) -> tuple[float, float]:
    """ln x as hi + lo with |lo| <= ulp(hi)/2, for finite x > 0."""
    m, e = math.frexp(x)
    if m < SQRT_HALF:
        m = m * 2.0
        e = e - 1
    f = m - 1.0
    d, dlo = _two_sum(2.0, f)
    s = f / d
    p, perr = _two_prod(s, d)
    slo = (((f - p) - perr) - s * dlo) / d
    z, zlo = _two_prod(s, s)
    q = L10
    q = L9 + z * q
    q = L8 + z * q
    q = L7 + z * q
    q = L6 + z * q
    q = L5 + z * q
    q = L4 + z * q
    q = L3 + z * q
    q = L2 + z * q
    rest = s * z * z * q  # 2s**5/5 + 2s**7/7 + ...
    cube, cube_lo = _two_prod(s, z)
    cube_lo = cube_lo + s * zlo  # s**3 = cube + cube_lo
    u, ulo = _two_prod(cube, L1)
    ulo = ulo + ((cube_lo * L1 + cube * L1_LO) + z * (2.0 * slo))  # 2(s + slo)**3/3
    ke = float(e)
    h, hlo = _two_sum(ke * LN2_HI, 2.0 * s)
    h, hlo2 = _two_sum(h, u)
    low = ((hlo + hlo2) + ((2.0 * slo + ulo) + rest)) + ke * LN2_LO
    hi = h + low
    return hi, low - (hi - h)


def log(x: float) -> float:
    """ln x. NaN gives NaN, +inf gives +inf; x <= 0 raises ValueError, as math.log does."""
    if math.isnan(x):
        return x
    if x <= 0.0:
        raise ValueError(_DOMAIN)
    if x == _INF:
        return _INF
    return _log_dd(x)[0]


def log2(x: float) -> float:
    """log(x) / LN2: what math.log(x, 2) computes, with this module's log."""
    return log(x) / LN2


def log10(x: float) -> float:
    """log(x) / LN10."""
    return log(x) / LN10


def _is_integer(y: float) -> bool:
    return math.floor(y) == y


def _is_odd_integer(y: float) -> bool:
    return abs(y) < 9007199254740992.0 and _is_integer(y) and int(y) % 2 == 1


def pow(x: float, y: float) -> float:
    """x**y for floats. Shortcuts: y == 0 or x == 1 give 1.0, y == 1 gives x, y == 2 gives
    x*x, y == 0.5 gives sqrt(x). A negative x needs an integer y; 0 to a negative power,
    and a negative x to a fractional one, raise ValueError, as math.pow does. Otherwise
    e**(y * ln x) from a double-double logarithm. Finite inputs that overflow raise
    OverflowError."""
    if y == 0.0 or x == 1.0:
        return 1.0
    if math.isnan(x) or math.isnan(y):
        return _NAN
    if y == 1.0:
        return x
    if y == 2.0:
        square = x * x
        if square == _INF and math.isfinite(x):
            raise OverflowError(_RANGE)
        return square
    if y == _INF or y == -_INF:
        ax = -x if x < 0.0 else x
        if ax == 1.0:
            return 1.0
        return 0.0 if (ax < 1.0) == (y > 0.0) else _INF
    negative = False
    if x < 0.0:
        if not _is_integer(y):
            raise ValueError(_DOMAIN)
        negative = _is_odd_integer(y)
        x = -x
    if x == 0.0:
        if y < 0.0:
            raise ValueError(_DOMAIN)
        return -0.0 if negative else 0.0
    if x == _INF:
        result = _INF if y > 0.0 else 0.0
        return -result if negative else result
    if y == 0.5:
        return math.sqrt(x)
    # Even the closest neighbor of 1 has |log(x)| >= 2**-53. Decide the range
    # before a huge exponent can overflow Dekker's splitter in _two_prod.
    if abs(y) >= 2.0**63:
        if x == 1.0:
            return 1.0
        if (x < 1.0) == (y > 0.0):
            return 0.0
        raise OverflowError(_RANGE)
    lh, ll = _log_dd(x)
    th, tl = _two_prod(y, lh)
    tl = tl + y * ll
    hi = th + tl
    lo = tl - (hi - th)
    if hi > EXP_MAX:
        raise OverflowError(_RANGE)
    if hi < EXP_MIN:
        return -0.0 if negative else 0.0
    result = _exp_dd(hi, lo)
    if result == _INF:  # hi == EXP_MAX and lo carried the result over the limit.
        raise OverflowError(_RANGE)
    return -result if negative else result


def _reduce_half_pi(x: float) -> tuple[int, float, float]:
    """x = k*(pi/2) + (r + rlo), k = round(x * 2/pi), |r| <= about pi/4; returns
    (k mod 4, r, rlo)."""
    k = math.floor(x * INV_PIO2 + 0.5)
    r1 = x - k * PIO2_1
    r2, e2 = _two_sum(r1, -(k * PIO2_2))
    r, e3 = _two_sum(r2, -(k * PIO2_3))
    return k % 4, r, e2 + e3


def _sin_kernel(r: float, rlo: float) -> float:
    """sin(r + rlo) for |r| <= about pi/4."""
    z = r * r
    q = S17
    q = S15 + z * q
    q = S13 + z * q
    q = S11 + z * q
    q = S9 + z * q
    q = S7 + z * q
    q = S5 + z * q
    q = S3 + z * q
    return r + (rlo * (1.0 - 0.5 * z) + r * z * q)


def _cos_kernel(r: float, rlo: float) -> float:
    """cos(r + rlo) for |r| <= about pi/4."""
    z, zlo = _two_prod(r, r)
    q = C16
    q = C14 + z * q
    q = C12 + z * q
    q = C10 + z * q
    q = C8 + z * q
    q = C6 + z * q
    q = C4 + z * q
    hz = 0.5 * z
    w = 1.0 - hz
    return w + ((((1.0 - w) - hz) - 0.5 * zlo) + (z * z * q - r * rlo))


def _check_trig(x: float) -> None:
    if not -TRIG_MAX <= x <= TRIG_MAX:
        raise ValueError(_DOMAIN)


def sin(x: float) -> float:
    """sin x for |x| <= 2**20 (beyond it, and for infinities, ValueError); NaN gives NaN."""
    if math.isnan(x):
        return x
    _check_trig(x)
    quadrant, r, rlo = _reduce_half_pi(x)
    if quadrant == 0:
        return _sin_kernel(r, rlo)
    if quadrant == 1:
        return _cos_kernel(r, rlo)
    if quadrant == 2:
        return -_sin_kernel(r, rlo)
    return -_cos_kernel(r, rlo)


def cos(x: float) -> float:
    """cos x for |x| <= 2**20 (beyond it, and for infinities, ValueError); NaN gives NaN."""
    if math.isnan(x):
        return x
    _check_trig(x)
    quadrant, r, rlo = _reduce_half_pi(x)
    if quadrant == 0:
        return _cos_kernel(r, rlo)
    if quadrant == 1:
        return -_sin_kernel(r, rlo)
    if quadrant == 2:
        return -_cos_kernel(r, rlo)
    return _sin_kernel(r, rlo)


def _atan_kernel(v: float) -> float:
    """atan v for |v| <= TAN_PI_8: the series to v**41."""
    z = v * v
    q = T[19]
    for i in range(18, -1, -1):
        q = T[i] + z * q
    return v + v * z * q


def _atan_unit(u: float) -> float:
    """atan u for 0 <= u <= 1."""
    if u > TAN_PI_8:
        return PIO4 + _atan_kernel((u - 1.0) / (u + 1.0))
    return _atan_kernel(u)


def atan2(y: float, x: float) -> float:
    """The angle of (x, y) in [-pi, pi], with C99's zeros and infinities; NaN gives NaN."""
    if math.isnan(x) or math.isnan(y):
        return _NAN
    y_negative = math.copysign(1.0, y) < 0.0
    x_negative = math.copysign(1.0, x) < 0.0
    sign = -1.0 if y_negative else 1.0
    ay = -y if y_negative else y
    ax = -x if x_negative else x
    if y == 0.0:
        return sign * PI if x_negative else y
    if x == 0.0:
        return sign * PIO2
    if ax == _INF:
        if ay == _INF:
            return sign * (3.0 * PIO4 if x_negative else PIO4)
        return sign * PI if x_negative else sign * 0.0
    if ay == _INF:
        return sign * PIO2
    if ay > ax:
        a = PIO2 - _atan_unit(ax / ay)
    else:
        a = _atan_unit(ay / ax)
    if x_negative:
        a = PI - a
    return sign * a


def asin(x: float) -> float:
    """asin x for -1 <= x <= 1 (else ValueError); NaN gives NaN."""
    if math.isnan(x):
        return x
    if not -1.0 <= x <= 1.0:
        raise ValueError(_DOMAIN)
    return atan2(x, math.sqrt((1.0 - x) * (1.0 + x)))


def acos(x: float) -> float:
    """acos x for -1 <= x <= 1 (else ValueError); NaN gives NaN."""
    if math.isnan(x):
        return x
    if not -1.0 <= x <= 1.0:
        raise ValueError(_DOMAIN)
    return atan2(math.sqrt((1.0 - x) * (1.0 + x)), x)


def tanh(x: float) -> float:
    """tanh x: expm1(2|x|) / (expm1(2|x|) + 2), and +-1 past |x| = 22. Zero keeps its sign."""
    if math.isnan(x) or x == 0.0:
        return x
    ax = -x if x < 0.0 else x
    if ax > 22.0:
        t = 1.0
    else:
        e = expm1(2.0 * ax)
        t = e / (e + 2.0)
    return -t if x < 0.0 else t
