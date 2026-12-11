"""spec/detmath.md — deterministic elementary functions. The known answers pin the bits
across languages (the .NET suite replays the same vector); the mpmath sweeps bound the
accuracy, and the constant checks re-derive the page's table."""

import json
import math
import random
import struct
from fractions import Fraction
from pathlib import Path

import mpmath
import pytest

from heaton_life.core import detmath

VECTOR = (
    Path(__file__).resolve().parents[2] / "vectors" / "detmath" / "known-answers" / "params.json"
)


def _bits(x: float) -> str:
    return f"0x{struct.unpack('<Q', struct.pack('<d', x))[0]:016X}"


def _float(bits: str) -> float:
    value: float = struct.unpack("<d", struct.pack("<Q", int(bits, 16)))[0]
    return value


def test_known_answers() -> None:
    meta = json.loads(VECTOR.read_text(encoding="utf-8"))
    assert (meta["spec_version"], meta["family"], meta["tier"]) == (
        "0.17.0",
        "detmath",
        "bit-exact",
    )
    for case in meta["cases"]:
        fn = getattr(detmath, case["function"])
        args = [_float(a) for a in case["args"]]
        if "error" in case:
            error = ValueError if case["error"] == "domain" else OverflowError
            with pytest.raises(error):
                fn(*args)
            continue
        got = fn(*args)
        want = _float(case["expected"])
        if math.isnan(want):
            assert math.isnan(got), f"{case['function']}{tuple(args)}"
        else:
            assert _bits(got) == case["expected"], f"{case['function']}{tuple(args)}: {_bits(got)}"


mpmath.mp.prec = 160
_M = mpmath.mpf


def _ulps(got: float, true: object) -> float:
    t = float(true)  # type: ignore[arg-type]
    if got == t:
        return 0.0
    return float(abs(_M(got) - true) / _M(math.ulp(t)))


# function, argument draw, mpmath truth, bound in ulps (the page's measured accuracy, with margin)
_SWEEPS = [
    ("exp", lambda r: (r.uniform(-708.0, 709.0),), lambda x: mpmath.exp(_M(x)), 0.75),
    ("exp", lambda r: (r.uniform(-1.0, 1.0),), lambda x: mpmath.exp(_M(x)), 0.75),
    ("expm1", lambda r: (r.uniform(-2.0, 2.0),), lambda x: mpmath.expm1(_M(x)), 1.0),
    ("log", lambda r: (math.exp(r.uniform(-700.0, 700.0)),), lambda x: mpmath.log(_M(x)), 0.6),
    ("log", lambda r: (r.uniform(0.5, 2.0),), lambda x: mpmath.log(_M(x)), 0.6),
    (
        "pow",
        lambda r: (r.uniform(0.01, 2.0), r.uniform(-40.0, 40.0)),
        lambda x, y: mpmath.power(_M(x), _M(y)),
        1.0,
    ),
    (
        "pow",
        lambda r: (r.uniform(0.05, 1.3), float(r.randint(3, 900))),
        lambda x, y: mpmath.power(_M(x), _M(y)),
        2.0,
    ),
    ("sin", lambda r: (r.uniform(-10.0, 10.0),), lambda x: mpmath.sin(_M(x)), 0.75),
    ("cos", lambda r: (r.uniform(-10.0, 10.0),), lambda x: mpmath.cos(_M(x)), 0.75),
    ("sin", lambda r: (r.uniform(-1e6, 1e6),), lambda x: mpmath.sin(_M(x)), 0.75),
    (
        "atan2",
        lambda r: (r.uniform(-5.0, 5.0), r.uniform(-5.0, 5.0)),
        lambda y, x: mpmath.atan2(_M(y), _M(x)),
        3.0,
    ),
    ("asin", lambda r: (r.uniform(-1.0, 1.0),), lambda x: mpmath.asin(_M(x)), 3.0),
    ("acos", lambda r: (r.uniform(-1.0, 1.0),), lambda x: mpmath.acos(_M(x)), 3.0),
    ("tanh", lambda r: (r.uniform(-3.0, 3.0),), lambda x: mpmath.tanh(_M(x)), 2.5),
]


@pytest.mark.parametrize(("name", "draw", "truth", "bound"), _SWEEPS)
def test_accuracy_against_mpmath(name, draw, truth, bound) -> None:  # type: ignore[no-untyped-def]
    rng = random.Random(f"{name}-{bound}")
    fn = getattr(detmath, name)
    for _ in range(1500):
        args = draw(rng)
        assert _ulps(fn(*args), truth(*args)) <= bound, f"{name}{args}"


def test_constants_are_the_pages() -> None:
    ln2 = mpmath.log(2)
    pio2 = mpmath.pi / 2

    def nearest(v: object) -> float:
        return float(mpmath.nstr(v, 60))  # 60 digits, then float()'s correct rounding

    assert detmath.LN2 == nearest(ln2)
    assert detmath.LN2_LO == nearest(ln2 - _M(detmath.LN2_HI))
    assert detmath.PIO2_3 == nearest(pio2 - _M(detmath.PIO2_1) - _M(detmath.PIO2_2))
    # The split constants have their low bits clear, so k times them is exact.
    for value, bits in ((detmath.LN2_HI, 32), (detmath.PIO2_1, 33), (detmath.PIO2_2, 33)):
        mantissa = Fraction(value) / Fraction(2) ** math.frexp(value)[1]
        assert (mantissa * 2**bits).denominator == 1
    assert detmath.PIO2_2 == float(int((pio2 - _M(detmath.PIO2_1)) * 2**67) / _M(2) ** 67)
    factorials = [
        detmath.E2,
        detmath.E3,
        detmath.E4,
        detmath.E5,
        detmath.E6,
        detmath.E7,
        detmath.E8,
        detmath.E9,
        detmath.E10,
        detmath.E11,
        detmath.E12,
        detmath.E13,
    ]
    assert factorials == [float(Fraction(1, math.factorial(n))) for n in range(2, 14)]
    sines = [
        detmath.S3,
        detmath.S5,
        detmath.S7,
        detmath.S9,
        detmath.S11,
        detmath.S13,
        detmath.S15,
        detmath.S17,
    ]
    assert sines == [float(Fraction((-1) ** k, math.factorial(2 * k + 1))) for k in range(1, 9)]
    cosines = [
        detmath.C4,
        detmath.C6,
        detmath.C8,
        detmath.C10,
        detmath.C12,
        detmath.C14,
        detmath.C16,
    ]
    assert cosines == [float(Fraction((-1) ** k, math.factorial(2 * k))) for k in range(2, 9)]
    logs = [
        detmath.L1,
        detmath.L2,
        detmath.L3,
        detmath.L4,
        detmath.L5,
        detmath.L6,
        detmath.L7,
        detmath.L8,
        detmath.L9,
        detmath.L10,
    ]
    assert logs == [float(Fraction(2, 2 * n + 1)) for n in range(1, 11)]
    assert detmath.L1_LO == float(Fraction(2, 3) - Fraction(detmath.L1))
    assert list(detmath.T) == [float(Fraction((-1) ** n, 2 * n + 1)) for n in range(1, 21)]


def test_shortcuts_match_the_exact_operations() -> None:
    rng = random.Random(7)
    for _ in range(200):
        x = rng.uniform(0.001, 1000.0)
        assert detmath.pow(x, 2.0) == x * x
        assert detmath.pow(x, 0.5) == math.sqrt(x)
        assert detmath.pow(x, 1.0) == x
        assert detmath.pow(x, 0.0) == 1.0


def test_errors_mirror_math() -> None:
    with pytest.raises(ValueError):
        detmath.log(0.0)
    with pytest.raises(ValueError):
        detmath.log(-1.0)
    with pytest.raises(OverflowError):
        detmath.exp(710.0)
    with pytest.raises(OverflowError):
        detmath.pow(10.0, 309.0)
    with pytest.raises(ValueError):
        detmath.pow(-2.0, 0.5)
    with pytest.raises(ValueError):
        detmath.pow(0.0, -1.0)
    with pytest.raises(ValueError):
        detmath.sin(math.inf)
    with pytest.raises(ValueError):
        detmath.cos(2.0**21)
    with pytest.raises(ValueError):
        detmath.asin(1.0000000000000002)
    assert detmath.exp(-math.inf) == 0.0
    assert detmath.exp(-746.0) == 0.0
    assert math.copysign(1.0, detmath.tanh(-0.0)) < 0.0
    assert math.copysign(1.0, detmath.expm1(-0.0)) < 0.0
