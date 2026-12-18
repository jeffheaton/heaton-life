"""Behavior grids and two-dimensional CMA-ME, specified in spec/lenia-optimization.md."""

from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from heaton_life.core.rng import Pcg32

if TYPE_CHECKING:
    from heaton_life.lenia.search import LeniaCandidate, LeniaResult

METHODS = ("map_elites", "cma_me")
DESCRIPTORS = (
    "speed",
    "area",
    "mass",
    "directionality",
    "variation",
    "period",
    "bodies",
    "localization",
)
_UNITS = (1.0, 32.0, 16.0, 0.125, 0.125, 1.0, 1.0, 0.125)


@dataclass(frozen=True, slots=True)
class LeniaSearchOptions:
    """Opt into a configurable archive. Weights are mover, oscillator, replicator.

    A zero vector keeps the recipe objective. Positive weights combine the
    three worst-trial fitness values. The first descriptor is the slower
    varying index, matching the original speed × area ordering.
    """

    method: str = "map_elites"
    x: str = "speed"
    y: str = "area"
    bins: int = 8
    adaptive: bool = True
    weights: tuple[int, int, int] = (0, 0, 0)

    def __post_init__(self) -> None:
        if self.method not in METHODS:
            raise ValueError("unknown Lenia search method")
        if self.x not in DESCRIPTORS or self.y not in DESCRIPTORS or self.x == self.y:
            raise ValueError("choose two distinct Lenia descriptors")
        if (
            type(self.bins) is not int
            or not 2 <= self.bins <= 32
            or type(self.adaptive) is not bool
        ):
            raise ValueError("use 2 to 32 bins per side and a boolean adaptive flag")
        if (
            not isinstance(self.weights, tuple)
            or len(self.weights) != 3
            or any(type(w) is not int or not 0 <= w <= 1000 for w in self.weights)
        ):
            raise ValueError("use three integer weights in [0, 1000]")


def _descriptor(result: LeniaResult, name: str) -> float:
    t = result.primary
    value = (
        t.speed,
        t.mean_area,
        t.final_mass,
        t.directionality,
        t.variation,
        t.period,
        t.final_bodies,
        t.localization,
    )[DESCRIPTORS.index(name)]
    # Do not split a near tie because two FFTs differ at a rounding boundary.
    return math.floor(min(1e12, max(0.0, value)) * 1e8 + 0.5) / 1e8


class _ArchiveGrid:
    """Rebuild quantile boundaries only at geometrically spaced checkpoints."""

    def __init__(self, options: LeniaSearchOptions) -> None:
        self.options = options
        self.x_cuts: tuple[float, ...] = ()
        self.y_cuts: tuple[float, ...] = ()

    def fit(self, results: Sequence[LeniaResult]) -> None:
        def cuts(name: str) -> tuple[float, ...]:
            values = sorted(_descriptor(item, name) for item in results if item.score > 0)
            n = len(values)
            b = self.options.bins
            return tuple(values[(k * n - 1) // b] for k in range(1, b)) if n else ()

        self.x_cuts = cuts(self.options.x)
        self.y_cuts = cuts(self.options.y)

    def bin_for(self, result: LeniaResult) -> int:
        def slot(name: str, cuts: tuple[float, ...]) -> int:
            v = _descriptor(result, name)
            if cuts:
                return bisect_left(cuts, v)
            return min(self.options.bins - 1, int(v / _UNITS[DESCRIPTORS.index(name)]))

        return self.options.bins * slot(self.options.x, self.x_cuts) + slot(
            self.options.y, self.y_cuts
        )


def _freeze(value: float) -> float:
    # Keep terminal libm bits out of proposals and out of the next generation.
    return math.floor(value * 16777216.0 + 0.5) / 16777216.0


def _unit(value: float, bounds: tuple[float, float]) -> float:
    lo, hi = bounds
    return _freeze((value - lo) / (hi - lo)) if hi != lo else 0.5


def _absolute(value: float, bounds: tuple[float, float]) -> float:
    lo, hi = bounds
    v = _freeze(value)
    return lo if v <= 0 else hi if v >= 1 else lo + v * (hi - lo)


def _normal_pair(rng: Pcg32) -> tuple[float, float]:
    # Marsaglia polar method, two independent standard normal variates.
    while True:
        a = rng.next_u32() / 2147483648.0 - 1
        b = rng.next_u32() / 2147483648.0 - 1
        radius = a * a + b * b
        if 0 < radius < 1:
            scale = math.sqrt(-2 * math.log(radius) / radius)
            return _freeze(a * scale), _freeze(b * scale)


class _CmaEmitter:
    """Improvement emitter over normalized mu and sigma with full covariance."""

    def __init__(self, parent: LeniaCandidate) -> None:
        self.parent = parent
        self.mx, self.my = self._point(parent)
        self.xx, self.xy, self.yy = 1.0, 0.0, 1.0
        self.px = self.py = self.sx = self.sy = 0.0
        self.scale = 0.25

    @staticmethod
    def _point(candidate: LeniaCandidate) -> tuple[float, float]:
        t = candidate.target
        r = candidate.recipe
        return _unit(t.mu, r.mu_range), _unit(t.sigma, r.sigma_range)

    def _cholesky(self) -> tuple[float, float, float]:
        a = math.sqrt(self.xx)
        b = self.xy / a
        return a, b, math.sqrt(max(1e-6, self.yy - b * b))

    def sample(self, rng: Pcg32) -> tuple[float, float]:
        zx, zy = _normal_pair(rng)
        a, b, c = self._cholesky()
        recipe = self.parent.recipe
        return (
            _absolute(self.mx + self.scale * (a * zx), recipe.mu_range),
            _absolute(self.my + self.scale * (b * zx + c * zy), recipe.sigma_range),
        )

    def update(self, winners: Sequence[LeniaResult]) -> None:
        # Higher archive improvement has higher recombination weight.
        count = min(len(winners), (self.parent.recipe.batch_size + 1) // 2)
        total = count * (count + 1) / 2
        dx = dy = xx = xy = yy = norm = 0.0
        for i in range(count):
            w = (count - i) / total
            x, y = self._point(winners[i].candidate)
            x = (x - self.mx) / self.scale
            y = (y - self.my) / self.scale
            dx += w * x
            dy += w * y
            xx += w * x * x
            xy += w * x * y
            yy += w * y * y
            norm += w * w
        self.parent = winners[0].candidate
        self.mx = _freeze(self.mx + self.scale * dx)
        self.my = _freeze(self.my + self.scale * dy)
        # Whiten the mean displacement for cumulative step-size adaptation.
        a, b, c = self._cholesky()
        zx = dx / a
        zy = (dy - b * zx) / c
        gain = math.sqrt(0.75 / norm)
        self.sx = _freeze(0.5 * self.sx + gain * zx)
        self.sy = _freeze(0.5 * self.sy + gain * zy)
        length = math.sqrt(self.sx * self.sx + self.sy * self.sy)
        factor = math.exp(min(1.0, (length / 1.2533141373155001 - 1) / 3))
        self.scale = _freeze(min(0.5, max(1 / 1024, self.scale * factor)))
        # Combine retained covariance, rank-one path and rank-mu samples.
        self.px = _freeze(0.5 * self.px + gain * dx)
        self.py = _freeze(0.5 * self.py + gain * dy)
        self.xx = _freeze(0.6 * self.xx + 0.2 * self.px * self.px + 0.2 * xx + 1e-6)
        self.xy = _freeze(0.6 * self.xy + 0.2 * self.px * self.py + 0.2 * xy)
        self.yy = _freeze(0.6 * self.yy + 0.2 * self.py * self.py + 0.2 * yy + 1e-6)
