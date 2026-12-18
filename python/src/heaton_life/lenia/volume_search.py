"""3D observations for the shared Lenia search and challenge protocols."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, replace
from threading import Event

import numpy as np

from heaton_life.core.rng import Pcg32
from heaton_life.lenia._components import ComponentTracker, LeniaComponent
from heaton_life.lenia.diagnostics import Plane
from heaton_life.lenia.measurements import _center, _period, _wrap
from heaton_life.lenia.scenario import _check_cancel
from heaton_life.lenia.search import (
    LeniaResult,
    LeniaSearchRecipe,
    LeniaTrial,
    _Descendants,
    _repeats,
)
from heaton_life.lenia.validation import LeniaChallenge, _shape_period, _Shapes, _similarity, _trait
from heaton_life.lenia.volume import LeniaVolume, VolumeField


@dataclass(frozen=True)
class _Bodies:
    area: int
    components: tuple[LeniaComponent, ...]
    splits: tuple[int, ...]
    topology: str = "torus"


class _Trace:
    """One bounded history. Density and geometry are measured before any projection."""

    def __init__(self) -> None:
        self.tracker = ComponentTracker()
        self.history: deque[tuple[float, float]] = deque(maxlen=128)
        self.last: tuple[float, float, float] | None = None
        self.dx = self.dy = self.dz = self.path = 0.0
        self.extinct = self.runaway = self.ambiguous = False
        self.minimum = math.inf
        self.maximum = 0.0
        self.low = 2**31 - 1
        self.high = self.area = self.count = 0
        self.localized = 0.0

    @property
    def distance(self) -> float:
        return 0.0 if self.ambiguous else math.hypot(self.dx, self.dy, self.dz)

    @property
    def direction(self) -> float:
        return min(1.0, self.distance / self.path) if self.path else 0.0

    def observe(self, field: VolumeField, elapsed: float) -> _Bodies:
        mass = float(field.sum())
        if not math.isfinite(mass):
            raise ValueError("nonfinite volume density")
        self.history.append((elapsed, mass))
        self.minimum = min(self.minimum, mass)
        self.maximum = max(self.maximum, mass)
        x = _center(field.sum(axis=(0, 1)), mass, False)
        y = _center(field.sum(axis=(0, 2)), mass, False)
        z = _center(field.sum(axis=(1, 2)), mass, False)
        if x is None or y is None or z is None:
            self.ambiguous = True
            self.last = None
        else:
            if self.last is not None:
                depth, height, width = field.shape
                sx = _wrap(x - self.last[0], width)
                sy = _wrap(y - self.last[1], height)
                sz = _wrap(z - self.last[2], depth)
                self.dx += sx
                self.dy += sy
                self.dz += sz
                self.path += math.hypot(sx, sy, sz)
            self.last = (x, y, z)

        components, splits, _ = self.tracker.update(field > 0.05)
        area = sum(b.area for b in components)
        self.extinct |= area == 0
        self.runaway |= area >= 0.8 * field.size
        self.low = min(self.low, area)
        self.high = max(self.high, area)
        self.area += area
        self.count += 1
        if area:
            self.localized += (1 - area / field.size) * max(b.area for b in components) / area
        return _Bodies(area, components, splits)


def volume_trial(recipe: LeniaSearchRecipe, world: LeniaVolume, cancel: Event | None) -> LeniaTrial:
    """Measure one 3D trajectory with the usual version 1 scoring rules."""
    trace = _Trace()
    descendants = _Descendants()
    dt = world.rule.dt
    for step in range(recipe.horizon + 1):
        _check_cancel(cancel)
        if step:
            world.step()
        if step >= recipe.warmup and step % recipe.interval == 0:
            sample = trace.observe(world.state, (step - recipe.warmup) * dt)
            descendants.observe(sample, trace.tracker, world.rule.radius)
    period, confidence = _period(trace.history)
    if not period or not _repeats(
        deque(m for _, m in trace.history), round(period / (recipe.interval * dt))
    ):
        period = confidence = 0.0
    peak = float(world.state.max())
    trial = LeniaTrial(
        mean_area=trace.area / trace.count,
        speed=trace.distance / ((recipe.horizon - recipe.warmup) * dt),
        path=trace.path,
        directionality=trace.direction,
        final_mass=trace.history[-1][1],
        final_peak=peak,
        final_area=sample.area,
        final_bodies=len(sample.components),
        confidence=confidence or 0.0,
        period=period,
        min_mass=trace.minimum,
        max_mass=trace.maximum,
        localization=trace.localized / trace.count,
        ever_extinct=trace.extinct,
        ever_runaway=trace.runaway,
        uniform=peak - float(world.state.min()) <= 1e-9,
        replicated=descendants.duration >= 3,
        score=0.0,
    )
    return replace(trial, score=trial._fitness(recipe.objective))


def _disturb(world: LeniaVolume, arm: str, seed: int, identifier: int) -> None:
    field = world.state
    occupied = np.flatnonzero(field > 0.05)
    if not occupied.size:
        return
    rng = Pcg32((seed << 32) | identifier, seq=5 if arm == "damage" else 6)
    if arm == "damage":
        origin = np.unravel_index(occupied[rng.next_u32() % len(occupied)], field.shape)
        n = world.rule.radius // 3
        delta = np.arange(-n, n + 1)
        box = [(center + delta) % size for center, size in zip(origin, field.shape, strict=True)]
        field[np.ix_(*box)] = 0
    else:
        noise = rng.fill_u32(len(occupied)).astype(float) / 4294967296.0
        field.flat[occupied] = np.minimum(1.0, field.flat[occupied] * (0.90 + 0.20 * noise))


def follow_volume(
    result: LeniaResult,
    arm: str,
    seed: int | None,
    windows: tuple[int, ...],
    cadence: int,
    reference: dict[int, tuple[Plane | None, int]],
    cancel: Event | None,
) -> list[LeniaChallenge]:
    """Measure all requested prefixes in a single private 3D replay."""
    _check_cancel(cancel)
    recipe = result.candidate.recipe
    if arm == "ancestor":
        world = recipe.create_volume()
    elif arm == "seed":
        assert seed is not None
        world = result.candidate.create_validation_volume(seed)
    else:
        world = result.create_volume()
        if arm in ("damage", "noise"):
            assert seed is not None
            _disturb(world, arm, seed, result.id)

    trace = _Trace()
    shapes = _Shapes()
    outcomes = []
    for step in range(windows[-1] + 1):
        _check_cancel(cancel)
        if step:
            world.step()
            if arm == "environment":
                world.state[:, :, world.width // 2] = 0
        if step % cadence:
            continue
        elapsed = step * world.rule.dt
        sample = trace.observe(world.state, elapsed)
        assert trace.tracker.labels is not None
        shapes.observe(sample, trace.tracker.labels)
        if step not in windows:
            continue
        if arm == "control":
            reference[step] = (shapes.history[-1], sample.area)
        target, area = reference[step]
        recovery = (
            _similarity(shapes.history[-1], target)
            * min(area, sample.area)
            / max(1, area, sample.area)
        )
        stability = trace.low / trace.high if trace.high else 0.0
        speed = trace.distance / elapsed
        period = _shape_period(shapes.history, cadence)
        replicated = shapes.matched >= 3
        localized = trace.localized / trace.count
        trait = _trait(recipe, speed, trace.direction, period, replicated)
        survived = not (trace.extinct or trace.runaway)
        outcomes.append(
            LeniaChallenge(
                arm=arm,
                seed=seed,
                horizon=step,
                survived=survived,
                speed=speed,
                directionality=trace.direction,
                localization=localized,
                stability=stability,
                recovery=recovery,
                mean_area=trace.area / trace.count,
                final_area=sample.area,
                bodies=len(sample.components),
                shape_period=period,
                replicated=replicated,
                score=localized * (stability + recovery + 2 * trait) / 4 if survived else 0.0,
            )
        )
    return outcomes
