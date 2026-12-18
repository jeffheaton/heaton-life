"""Version 2 discovery follow-up, separate from selection. See spec/lenia-validation.md."""

from __future__ import annotations

import csv
import io
import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from threading import Event

import numpy as np

from heaton_life.core.rng import Pcg32
from heaton_life.lenia._components import BodySample, Labels
from heaton_life.lenia.base import LeniaBase
from heaton_life.lenia.diagnostics import Plane
from heaton_life.lenia.flow import FlowLenia
from heaton_life.lenia.measurements import LeniaTracker
from heaton_life.lenia.scenario import _check_cancel
from heaton_life.lenia.search import LeniaResult, LeniaSearchRecipe


@dataclass(frozen=True)
class FlowCrossing:
    """Fractions to the right of the divider and first sustained crossing, in updates."""

    initial: float
    peak: float
    final: float
    first_sustained: int | None


def flow_crossing(
    source: FlowLenia,
    steps: int = 32,
    *,
    wall_x: int | None = None,
    threshold: float = 0.1,
    sustain: int = 3,
    cancel: Event | None = None,
) -> FlowCrossing:
    """Track a wall-bounded Flow world without changing it, including its schedule."""
    if not isinstance(source, FlowLenia) or source.transport.boundary != "wall":
        raise ValueError("crossing requires wall boundaries")
    if wall_x is None:
        wall_x = source.params.width // 2
    if type(wall_x) is not int or not 0 <= wall_x < source.params.width - 1:
        raise ValueError("invalid divider")
    if (
        type(steps) is not int
        or type(sustain) is not int
        or not 1 <= sustain <= steps <= 100_000
        or steps > 2_147_483_647 - source.generation
        or not 0 < threshold <= 1
    ):
        raise ValueError("invalid crossing window or threshold")
    _check_cancel(cancel)
    world = source.fork()

    def fraction() -> float:
        total = world.mass
        return min(1.0, float(world.state[..., wall_x + 1 :].sum()) / total) if total else 0.0

    initial = peak = final = fraction()
    below = initial < threshold
    streak = 0
    first = None
    for step in range(1, steps + 1):
        _check_cancel(cancel)
        world.step()
        final = fraction()
        peak = max(peak, final)
        if final < threshold:
            below = True
            streak = 0
        elif below:
            streak += 1
            if first is None and streak == sustain:
                first = step - sustain + 1
    return FlowCrossing(initial, peak, final, first)


@dataclass(frozen=True)
class LeniaChallenge:
    """Cumulative metrics for one challenge prefix. Shape period is in updates."""

    arm: str
    seed: int | None
    horizon: int
    survived: bool
    speed: float
    directionality: float
    localization: float
    stability: float
    recovery: float
    mean_area: float
    final_area: int
    bodies: int
    shape_period: int
    replicated: bool
    score: float


@dataclass(frozen=True)
class LeniaValidationReport:
    """Immutable record. Aggregates exclude control, ancestor and intermediate horizons."""

    candidate_id: int
    parent_id: int
    family: str
    channel: int
    objective: str
    generation: int
    search_seed: int
    world_seed: int
    cadence: int
    selection_score: float
    trials: tuple[LeniaChallenge, ...]
    score: float
    worst_score: float
    score_std_dev: float
    survival: float
    ancestor_score: float
    version: int = 2

    @property
    def summary(self) -> str:
        return f"Survival {self.survival:.0%} · Score {self.score:.2f} ± {self.score_std_dev:.2f} · Ancestor {self.ancestor_score:.2f}"

    def to_csv(self) -> str:
        """Write one row per checkpoint. Keep the original search with the report."""
        out = io.StringIO(newline="")
        w = csv.writer(out, lineterminator="\n")
        w.writerow(
            [
                "version",
                "candidate_id",
                "parent_id",
                "family",
                "channel",
                "objective",
                "generation",
                "search_seed",
                "world_seed",
                "cadence",
                "selection_score",
                "arm",
                "seed",
                "horizon",
                "survived",
                "speed",
                "directionality",
                "localization",
                "stability",
                "recovery",
                "mean_area",
                "final_area",
                "bodies",
                "shape_period",
                "replicated",
                "score",
            ]
        )
        for t in self.trials:
            w.writerow(
                [
                    self.version,
                    self.candidate_id,
                    self.parent_id,
                    self.family,
                    self.channel,
                    self.objective,
                    self.generation,
                    self.search_seed,
                    self.world_seed,
                    self.cadence,
                    self.selection_score,
                    t.arm,
                    t.seed,
                    t.horizon,
                    int(t.survived),
                    t.speed,
                    t.directionality,
                    t.localization,
                    t.stability,
                    t.recovery,
                    t.mean_area,
                    t.final_area,
                    t.bodies,
                    t.shape_period,
                    int(t.replicated),
                    t.score,
                ]
            )
        return out.getvalue()


def _align(index: Labels, size: int, bounded: bool = False) -> tuple[Labels, int]:
    """Start after the largest cyclic gap, breaking ties by the first occupied index."""
    used = np.flatnonzero(np.bincount(index, minlength=size))
    if bounded:
        return index - used[0], int(used[-1] - used[0]) + 1
    gaps = used - np.roll(used, 1)
    gaps[0] += size
    best = int(gaps.argmax())
    return (index - used[best]) % size, size - int(gaps[best]) + 1


def _shape(labels: Labels, body: int | None = None, *, bounded: bool = False) -> Plane | None:
    coords = np.nonzero(labels if body is None else labels == body)
    if not coords[0].size:
        return None
    aligned = [_align(axis, size, bounded) for axis, size in zip(coords, labels.shape, strict=True)]
    side = max(extent for _, extent in aligned)
    resolution = 16 if labels.ndim == 3 else 32
    bins = np.zeros_like(coords[0])
    for axis, _ in aligned:
        bins = resolution * bins + resolution * axis // side
    return np.bincount(bins, minlength=resolution**labels.ndim).astype(float) / len(coords[0])


def _similarity(left: Plane | None, right: Plane | None) -> float:
    if left is None or right is None:
        return 0.0
    return max(0.0, 1 - 0.5 * float(np.abs(left - right).sum()))


def _shape_period(history: deque[Plane | None], cadence: int) -> int:
    # Compare all phases of the last three cycles, without assuming that
    # the mass varies. Reject a constant translated silhouette.
    for lag in range(2, len(history) // 3 + 1):
        seq = list(history)[-3 * lag :]
        if any(p is None for p in seq):
            break
        change = sum(1 - _similarity(a, b) for a, b in pairwise(seq)) / (len(seq) - 1)
        if change < 0.02 - 1e-12:
            continue
        errors = [1 - _similarity(a, b) for a, b in zip(seq[:-lag], seq[lag:], strict=True)]
        if max(errors) <= 0.2 + 1e-12 and sum(errors) / len(errors) <= min(0.1, change / 4) + 1e-12:
            return lag * cadence
    return 0


class _Shapes:
    """Bounded shape history with overlap-based daughter identity checks."""

    def __init__(self, *, bounded: bool = False) -> None:
        self.bounded = bounded
        self.history: deque[Plane | None] = deque(maxlen=96)
        self.template: Plane | None = None
        self.area = 0
        self._single = False
        self._pair: tuple[int, int] | None = None
        self.matched = 0

    def observe(self, s: BodySample, labels: Labels) -> None:
        shape = _shape(labels, bounded=self.bounded)
        self.history.append(shape)
        bodies = s.components
        pair = None
        if len(bodies) == 1 and self.template is None:
            self.template = shape
            self.area = s.area
        if len(bodies) == 2:
            ids = min(bodies[0].id, bodies[1].id), max(bodies[0].id, bodies[1].id)
            if (self._single and s.splits) or self._pair == ids:
                pair = ids
        self._single = len(bodies) == 1
        self._pair = pair
        if pair and all(
            b.area >= 4 and 3 * self.area <= 4 * b.area <= 6 * self.area for b in bodies
        ):
            a = _shape(labels, pair[0], bounded=self.bounded)
            b = _shape(labels, pair[1], bounded=self.bounded)
            if (
                min(_similarity(a, b), _similarity(a, self.template), _similarity(b, self.template))
                >= 0.6 - 1e-12
            ):
                self.matched += 1
                return
        self.matched = 0


def _disturb(world: LeniaBase, channel: int, arm: str, seed: int, identifier: int) -> None:
    plane = world.channel(channel)
    y, x = np.nonzero(plane > 0.05)
    if not x.size:
        return
    rng = Pcg32(seed << 32 | identifier, seq=5 if arm == "damage" else 6)
    if arm == "damage":
        i = rng.next_u32() % len(x)
        n = world.rule.radius // 3
        delta = np.arange(-n, n + 1)
        if isinstance(world, FlowLenia) and world.is_extended:
            bounded = world.transport.boundary == "wall"
            for yy in y[i] + delta:
                for xx in x[i] + delta:
                    if bounded and not (0 <= yy < plane.shape[0] and 0 <= xx < plane.shape[1]):
                        continue
                    world.set_cell(int(xx % plane.shape[1]), int(yy % plane.shape[0]), 0, channel)
        else:
            plane[np.ix_((y[i] + delta) % plane.shape[0], (x[i] + delta) % plane.shape[1])] = 0
    else:
        values = plane[y, x] * (0.90 + 0.20 * (rng.fill_u32(len(x)).astype(float) / 4294967296.0))
        if isinstance(world, FlowLenia) and world.is_extended:
            for xx, yy, v in zip(x, y, values, strict=True):
                world.set_cell(int(xx), int(yy), float(v), channel)
        else:
            plane[y, x] = values if isinstance(world, FlowLenia) else np.minimum(1, values)


def _trait(
    r: LeniaSearchRecipe, speed: float, direction: float, period: int, replicated: bool
) -> float:
    mover = speed / (5 + speed) * direction
    if r.options is not None and any(r.options.weights):
        m, o, b = r.options.weights
        trait = (mover * m + (period > 0) * o + replicated * b) / (m + o + b)
    elif r.objective == "mover":
        trait = mover
    elif r.objective == "oscillator":
        trait = float(period > 0)
    else:
        trait = float(replicated)
    return trait


def _follow(
    result: LeniaResult,
    arm: str,
    seed: int | None,
    windows: tuple[int, ...],
    cadence: int,
    reference: dict[int, tuple[Plane | None, int]],
    cancel: Event | None,
) -> list[LeniaChallenge]:
    _check_cancel(cancel)
    r = result.candidate.recipe
    if r.is_volume:
        from heaton_life.lenia.volume_search import follow_volume

        return follow_volume(result, arm, seed, windows, cadence, reference, cancel)
    if arm == "ancestor":
        world = r.create_world()
    elif arm == "seed":
        assert seed is not None
        world = result.candidate.create_validation_world(seed)
    else:
        world = result.create_world()
        if arm in ("damage", "noise"):
            assert seed is not None
            _disturb(world, r.channel, arm, seed, result.id)

    tracker = LeniaTracker(cadence=cadence, channel=r.channel)
    shapes = _Shapes(bounded=isinstance(world, FlowLenia) and world.transport.boundary == "wall")
    area = high = 0
    cells = low = r.width * r.height
    localized = path = last_time = 0.0
    failed = ambiguous = False
    outcomes = []
    for step in range(0, windows[-1] + 1, cadence):
        if step:
            for _ in range(cadence):
                _check_cancel(cancel)
                world.step()
                if arm == "environment":
                    if isinstance(world, FlowLenia) and world.is_extended:
                        for y in range(r.height):
                            world.set_cell(r.width // 2, y, 0, r.channel)
                    else:
                        world.channel(r.channel)[:, r.width // 2] = 0
        s = tracker.observe(world)
        assert s is not None
        labels = tracker.labels
        assert labels is not None
        shapes.observe(s, labels)
        area += s.area
        low, high = min(low, s.area), max(high, s.area)
        failed |= s.extinct or s.runaway
        ambiguous |= s.x is None
        if s.area:
            localized += (1 - s.area / cells) * max(b.area for b in s.components) / s.area
        path += (s.speed or 0) * (s.elapsed - last_time)
        last_time = s.elapsed
        if step not in windows:
            continue
        if arm == "control":
            reference[step] = (shapes.history[-1], s.area)
        target, target_area = reference[step]
        recovery = (
            _similarity(shapes.history[-1], target)
            * min(s.area, target_area)
            / max(1, s.area, target_area)
        )
        distance = 0.0 if ambiguous else math.hypot(s.displacement_x or 0, s.displacement_y or 0)
        speed = distance / s.elapsed
        direction = min(1.0, distance / path) if path else 0.0
        count = 1 + step // cadence
        stability = low / high if high else 0.0
        period = _shape_period(shapes.history, cadence)
        replicated = shapes.matched >= 3
        trait = _trait(r, speed, direction, period, replicated)
        score = 0.0 if failed else (localized / count) * (stability + recovery + 2 * trait) / 4
        outcomes.append(
            LeniaChallenge(
                arm,
                seed,
                step,
                not failed,
                speed,
                direction,
                localized / count,
                stability,
                recovery,
                area / count,
                s.area,
                len(s.components),
                period,
                replicated,
                score,
            )
        )
    return outcomes


def validate_candidate(
    result: LeniaResult,
    *,
    horizons: Sequence[int] = (128, 512),
    seeds: Sequence[int] | None = None,
    cancel: Event | None = None,
    cadence: int = 4,
) -> LeniaValidationReport:
    """Challenge a discovery on private starts. Never reuse a seed involved in selection."""
    if not isinstance(result, LeniaResult):
        raise TypeError("expected a LeniaResult")
    r = result.candidate.recipe
    windows = tuple(horizons)
    if (
        type(cadence) is not int
        or cadence < 1
        or not 1 <= len(windows) <= 16
        or any(
            type(x) is not int
            or not 1 <= x <= 100_000
            or x % cadence
            or x > 2_147_483_647 - r.generation
            or (i and x <= windows[i - 1])
            for i, x in enumerate(windows)
        )
    ):
        raise ValueError("expected 1 to 16 increasing horizons divisible by cadence")
    used = {r.seed, r.world_seed, *r.validation_seeds}
    if isinstance(r._control, FlowLenia):
        used.update(event.seed for event in r._control.events if event.kind == "noise")
    extra = (
        tuple(i for i in range(731, 731 + len(used) + 2) if i not in used)[:2]
        if seeds is None
        else tuple(seeds)
    )
    if (
        not 1 <= len(extra) <= 16
        or any(type(x) is not int or not 0 <= x <= 0xFFFFFFFF or x in used for x in extra)
        or len(set(extra)) != len(extra)
    ):
        raise ValueError("expected 1 to 16 distinct challenge seeds unused by search")
    reference: dict[int, tuple[Plane | None, int]] = {}
    arms: list[tuple[str, int | None]] = [
        ("control", None),
        ("ancestor", None),
        ("damage", extra[0]),
        ("noise", extra[0]),
        ("environment", None),
    ]
    arms.extend(("seed", i) for i in extra)
    rows = tuple(
        t
        for arm, seed in arms
        for t in _follow(result, arm, seed, windows, cadence, reference, cancel)
    )
    _check_cancel(cancel)
    challenges = rows[len(windows) * 3 - 1 :: len(windows)]
    scores = [x.score for x in challenges]
    mean = sum(scores) / len(scores)
    deviation = math.sqrt(sum((value - mean) ** 2 for value in scores) / len(scores))
    objective: str = r.objective
    if r.options is not None and any(r.options.weights):
        objective = "blend-" + "-".join(map(str, r.options.weights))
    return LeniaValidationReport(
        result.id,
        result.candidate.parent_id,
        r.family,
        r.channel,
        objective,
        r.generation,
        r.seed,
        r.world_seed,
        cadence,
        result.score,
        rows,
        mean,
        min(scores),
        deviation,
        sum(x.survived for x in challenges) / len(scores),
        rows[len(windows) * 2 - 1].score,
    )
