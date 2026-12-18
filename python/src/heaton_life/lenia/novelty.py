"""Compare starting morphologies and rules without evolving the source archive."""

from __future__ import annotations

from concurrent.futures import CancelledError
from dataclasses import dataclass
from threading import Event

import numpy as np
from numpy.typing import NDArray

from heaton_life.lenia.catalog import LeniaCatalog
from heaton_life.lenia.flow import FlowLenia
from heaton_life.lenia.rule import LeniaRule
from heaton_life.lenia.search import LeniaResult, LeniaSearch
from heaton_life.lenia.volume_io import LeniaVolumeCatalog

Field = NDArray[np.float64]


@dataclass(frozen=True)
class LeniaMatch:
    """A nearest starting pattern. A low distance is evidence to inspect the pair."""

    id: str
    label: str
    distance: float
    exact: bool

    @property
    def near(self) -> bool:
        return self.distance <= 0.02

    def __str__(self) -> str:
        kind = "same start and rule" if self.exact else "near duplicate" if self.near else "nearest"
        return f"{self.label} · {kind} · distance {self.distance:.6f}"


def _crop(a: Field, volume: bool = False, anchored: bool = False) -> Field:
    planes = a.reshape(-1, *a.shape[-2:])
    # A shift relative to a wall or a resource map changes the experiment.
    if anchored:
        return planes
    mask = np.any(planes != 0, axis=0)
    y = np.flatnonzero(np.any(mask, axis=1))
    x = np.flatnonzero(np.any(mask, axis=0))
    if not len(y):
        return planes[:, :0, :0]
    if volume:
        z = np.flatnonzero(np.any(planes != 0, axis=(1, 2)))
        planes = planes[z[0] : z[-1] + 1]
    return planes[:, y[0] : y[-1] + 1, x[0] : x[-1] + 1]


def _shape(a: Field, b: Field) -> float:
    # Use max-normalized fields to keep the sums bounded for high-density Flow.
    scale = max(float(np.max(np.abs(a), initial=0)), float(np.max(np.abs(b), initial=0)))
    if scale == 0:
        return 0.0
    if not a.size or not b.size:
        return 1.0
    a, b = a / scale, b / scale
    d = min(a.shape[0], b.shape[0])
    h, w = min(a.shape[1], b.shape[1]), min(a.shape[2], b.shape[2])

    def center(x: Field) -> Field:
        i, j = (x.shape[1] - h) // 2, (x.shape[2] - w) // 2
        k = (x.shape[0] - d) // 2
        return x[k : k + d, i : i + h, j : j + w]

    u, v = center(a), center(b)
    shared = np.where(np.signbit(u) == np.signbit(v), np.minimum(np.abs(u), np.abs(v)), 0.0)
    return max(0.0, 1 - 2 * float(shared.sum()) / float(np.abs(a).sum() + np.abs(b).sum()))


def _delta(x: float, y: float) -> float:
    if x == y:
        return 0.0
    return min(1.0, abs(x - y) / max(abs(x), abs(y)))


def _rule(a: LeniaRule, b: LeniaRule) -> float:
    if len(a.interactions) != len(b.interactions):
        return 1.0
    d = max(_delta(a.radius, b.radius), _delta(a.dt, b.dt))
    for x, y in zip(a.interactions, b.interactions, strict=True):
        if (x.source, x.destination, x.kernel_id, x.growth_id, len(x.weights)) != (
            y.source,
            y.destination,
            y.kernel_id,
            y.growth_id,
            len(y.weights),
        ):
            return 1.0
        d = max(
            d,
            _delta(x.mu, y.mu),
            _delta(x.sigma, y.sigma),
            _delta(x.strength, y.strength),
            _delta(x.radius_scale, y.radius_scale),
            *(_delta(p, q) for p, q in zip(x.weights, y.weights, strict=True)),
        )
    return d


def find_lenia_near_tie(result: LeniaResult, archive: LeniaSearch) -> LeniaResult | None:
    """Find the closest selection score within 0.001 in the same search."""
    if result.candidate.recipe is not archive.recipe:
        raise ValueError("compare selection scores within one search")
    closest = None
    distance = 0.001
    score = result.score
    for other in archive.results:
        if other.id == result.id:
            continue
        delta = abs(other.score - score)
        if delta < distance or (closest is None and delta == distance):
            closest, distance = other, delta
    return closest


def find_lenia_matches(
    result: LeniaResult, archive: LeniaSearch | None = None, *, cancel: Event | None = None
) -> tuple[LeniaMatch, ...]:
    """Return closest catalog and archive starts. Exclude this result from its own search.

    Exact compares cropped, unquantized cells and dynamics. A translated seed can
    match even on another board. The test does not imply behavioral novelty.
    """

    def check() -> None:
        if cancel is not None and cancel.is_set():
            raise CancelledError

    check()
    recipe = result.candidate.recipe
    world = result.create_volume() if recipe.is_volume else result.create_world()
    target = _crop(world.state, recipe.is_volume, recipe.is_extended_flow)
    matches = []
    best: LeniaMatch | None = None

    def consider(id: str, label: str, rule: LeniaRule, field: Field) -> None:
        nonlocal best
        check()
        d = _rule(result.rule, rule)
        if best and d * 0.5 > best.distance + 1e-12:
            return
        dist = (_shape(target, field) + d) * 0.5
        exact = d == 0 and np.array_equal(target, field)
        distance = 0.0 if exact else dist
        if (
            best is None
            or (exact and not best.exact)
            or (not best.exact and distance < best.distance - 1e-12)
        ):
            best = LeniaMatch(id, label, distance, exact)

    if recipe.is_volume:
        for specimen in LeniaVolumeCatalog.builtin().entries:
            check()
            consider(
                specimen.id or "",
                f"{specimen.name or specimen.code} ({specimen.id})",
                specimen.rule,
                _crop(specimen.decode().astype(float) / 255, True),
            )
        if best is not None:
            matches.append(best)
    if recipe.family == "lenia-classic" and result.rule.channels == 1:
        for entry in LeniaCatalog.builtin().entries:
            check()
            consider(
                entry.id or "",
                f"{entry.name or entry.code} ({entry.id})",
                entry.rule,
                _crop(entry.decode().astype(np.float64) / 255),
            )
        if best is not None:
            matches.append(best)
    if (
        archive is not None
        and archive.recipe.family == recipe.family
        and archive.recipe.rule.channels == result.rule.channels
    ):
        other = (
            archive.recipe.create_volume() if recipe.is_volume else archive.recipe.create_world()
        )
        origin = recipe._control
        if (
            isinstance(origin, FlowLenia)
            and isinstance(other, FlowLenia)
            and (
                origin.params.theta != other.params.theta
                or (
                    (origin.is_extended or other.is_extended) and not origin.same_environment(other)
                )
            )
        ):
            return tuple(matches)
        best = None
        base = _crop(other.state, recipe.is_volume, recipe.is_extended_flow)
        for item in archive.results:
            check()
            if item is result:
                continue
            field = base
            if item.candidate.cell_index >= 0:
                start = item.create_volume() if recipe.is_volume else item.create_world()
                field = _crop(start.state, recipe.is_volume, recipe.is_extended_flow)
            consider(f"candidate-{item.id}", f"Candidate #{item.id}", item.rule, field)
        if best is not None:
            matches.append(best)
    return tuple(matches)
