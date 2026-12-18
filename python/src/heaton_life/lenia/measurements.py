"""Generation-based measurements of raw Lenia fields on toroidal and bounded boards."""

from __future__ import annotations

import csv
import io
import math
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from heaton_life.lenia._components import ComponentTracker, Labels, LeniaComponent
from heaton_life.lenia.asymptotic import AsymptoticLenia
from heaton_life.lenia.base import LeniaBase
from heaton_life.lenia.classic import ClassicLenia
from heaton_life.lenia.diagnostics import Plane
from heaton_life.lenia.flow import FlowLenia
from heaton_life.lenia.rule import MAX_CHANNELS, LeniaRule, _finite


@dataclass(frozen=True)
class LeniaSample:
    """One immutable observation in cells, simulation time and radians (+y down)."""

    generation: int
    elapsed: float
    dt: float
    cadence: int
    family: str
    specimen_id: str
    seed: int
    revision: int
    threshold: float
    runaway_fraction: float
    mass: float
    area: int
    peak: float
    x: float | None
    y: float | None
    displacement_x: float | None
    displacement_y: float | None
    speed: float | None
    heading: float | None
    orientation: float | None
    angular_speed: float | None
    period: float | None
    confidence: float | None
    components: tuple[LeniaComponent, ...]
    splits: tuple[int, ...]
    merges: tuple[int, ...]
    extinct: bool
    runaway: bool
    channels: int = 1
    channel: int = 0
    topology: str = "torus"

    @property
    def events(self) -> tuple[str, ...]:
        """Split parent IDs and merge result IDs, in ascending order within each kind."""
        return tuple(f"split {i}" for i in self.splits) + tuple(f"merge {i}" for i in self.merges)


def _center(weights: Plane, total: float, wall: bool) -> float | None:
    size = len(weights)
    if wall:
        return float((weights / total) @ np.arange(size)) if total else None
    angles = math.tau * np.arange(size) / size
    x = float(np.sum(weights * np.cos(angles)))
    y = float(np.sum(weights * np.sin(angles)))
    if math.hypot(x, y) <= 1e-6 * total:
        return None
    value = (math.atan2(y, x) * (size / math.tau)) % size
    return 0.0 if min(value, size - value) <= 1e-10 else value


def _offsets(size: int, center: float, wall: bool) -> Plane:
    delta = np.arange(size, dtype=np.float64) - center
    if wall:
        return delta
    delta -= size * np.floor(delta / size + 0.5)
    delta[np.abs(delta) <= 1e-10] = 0.0
    delta[np.abs(np.abs(delta) - size / 2) <= 1e-10] = -size / 2
    return delta


def _wrap(delta: float, period: float) -> float:
    delta -= period * math.floor(delta / period + 0.5)
    if abs(delta) <= 1e-10:
        return 0.0
    return -period / 2 if abs(abs(delta) - period / 2) <= 1e-10 else delta


def _pose(field: Plane, wall: bool) -> tuple[float | None, float | None, float | None]:
    """Centroid and unoriented major axis of positive mass."""
    weights = np.maximum(field, 0.0)
    with np.errstate(over="ignore"):
        columns, rows = weights.sum(axis=0), weights.sum(axis=1)
        total = float(columns.sum())
    if not math.isfinite(total):
        raise ValueError("total mass exceeds available precision")
    x, y = _center(columns, total, wall), _center(rows, total, wall)
    if x is None or y is None:
        return None, None, None
    dx, dy = _offsets(len(columns), x, wall), _offsets(len(rows), y, wall)
    xx, yy = float(np.sum(columns * dx * dx)), float(np.sum(rows * dy * dy))
    xy = float(np.sum(weights * dx * dy[:, None]))
    if math.hypot(2 * xy, xx - yy) <= 1e-6 * (xx + yy):
        return x, y, None
    angle = 0.5 * math.atan2(2 * xy, xx - yy) % math.pi
    if min(angle, math.pi - angle) <= 1e-10:
        angle = 0.0
    return x, y, angle


def _period(history: deque[tuple[float, float]]) -> tuple[float | None, float | None]:
    """Shortest best recurrence with at least three cycles and a 90% score."""
    if len(history) < 6:
        return None, None
    mass = np.fromiter((m for _, m in history), dtype=np.float64, count=len(history))
    # A slow monotone drift can fit a short lag almost perfectly. Require
    # two reversals in each direction, ignoring flat parts of the signal.
    changes = np.diff(mass)
    rises = changes[changes != 0] > 0
    if np.count_nonzero(rises[1:] != rises[:-1]) < 4:
        return None, None
    baseline = (mass - mass.mean()) ** 2
    period = confidence = None
    for lag in range(2, len(history) // 3 + 1):
        denom = float(baseline[lag:].sum())
        if denom <= 1e-20:
            continue
        score = 1 - float(np.sum((mass[lag:] - mass[:-lag]) ** 2)) / denom
        if score >= 0.9 and (confidence is None or score > confidence + 1e-10):
            period = history[-1][0] - history[-1 - lag][0]
            confidence = score
    return period, confidence


def _family(world: LeniaBase) -> str:
    if isinstance(world, ClassicLenia):
        return "lenia-classic"
    if isinstance(world, AsymptoticLenia):
        return "lenia-asymptotic"
    if isinstance(world, FlowLenia):
        return "lenia-flow"
    raise TypeError("expected a Lenia world")


class LeniaTracker:
    """Track one trajectory. Call observe before stepping and after each generation.

    Sampling uses the generation counter, independent of rendering. Calls may
    span multiple steps with the same rule if they skip no scheduled sample.
    Start a new trace after reset, undo, a time jump or a change of world.
    Use measure instead to analyze an existing trace with known timestamps.
    """

    def __init__(
        self,
        *,
        cadence: int = 1,
        threshold: float = 0.05,
        runaway: float = 0.8,
        channel: int = 0,
        topology: str = "auto",
    ) -> None:
        if topology not in ("auto", "torus", "wall"):
            raise ValueError("expected auto, torus or wall topology")
        self._topology = topology
        if type(channel) is not int or not 0 <= channel < MAX_CHANNELS:
            raise ValueError("invalid measurement channel")
        self._channel = channel
        if type(cadence) is not int or cadence < 1:
            raise ValueError("cadence must be a positive integer")
        self.cadence = cadence
        self.threshold = _finite(threshold, "threshold")
        self.runaway_fraction = _finite(runaway, "runaway")
        if self.threshold < 0 or not 0 < self.runaway_fraction <= 1:
            raise ValueError("threshold must be nonnegative and runaway a fraction in (0, 1]")
        self.reset()

    def reset(self) -> None:
        """Restart elapsed time, cadence, motion, identity and period history."""
        self._components = ComponentTracker()
        self._masses: deque[tuple[float, float]] = deque(maxlen=128)
        self._rule: tuple[LeniaRule, float | None] | None = None
        self._revision = 0
        self._seen = -1
        self._elapsed = 0.0
        self._last: LeniaSample | None = None

    @property
    def channel(self) -> int:
        """The tracked plane. Use a separate tracker for another channel."""
        return self._channel

    @property
    def labels(self) -> Labels | None:
        """An independent field of the last component IDs, with zero for background."""
        labels = self._components.labels
        return None if labels is None else labels.copy()

    @property
    def last(self) -> LeniaSample | None:
        return self._last

    def observe(self, world: LeniaBase) -> LeniaSample | None:
        """Sample the initial generation and every cadence steps. Integrate each dt."""
        family = _family(world)
        topology = self._topology
        if topology == "auto":
            topology = world.transport.boundary if isinstance(world, FlowLenia) else "torus"
        field = world.channel(self.channel)
        generation = world.generation
        dt = world.params.dt
        previous = self._last
        if previous is not None:
            if (
                previous.topology != topology
                or previous.family != family
                or self._shape != field.shape
                or previous.channels != world.channels
            ):
                raise ValueError("a trace requires the same topology, family and shape")
            if generation <= self._seen or generation > previous.generation + self.cadence:
                raise ValueError("observations must advance without skipping a scheduled sample")
        elapsed = self._elapsed + (generation - self._seen) * dt if previous is not None else 0.0
        if not math.isfinite(elapsed) or (previous is not None and elapsed <= self._elapsed):
            raise ValueError("simulation time must be finite and increasing")
        rule = (world.rule, world.params.theta if isinstance(world, FlowLenia) else None)
        revision = self._revision + int(self._rule is not None and rule != self._rule)
        sample = None
        if previous is None or generation == previous.generation + self.cadence:
            origin = world.source_metadata if isinstance(world, ClassicLenia) else None
            sample = self._record(
                field,
                generation,
                elapsed,
                revision,
                dt,
                family,
                origin.id if origin else "",
                world.params.seed,
                world.channels,
                topology,
            )
        self._rule = rule
        self._revision = revision
        self._elapsed = elapsed
        self._seen = generation
        return sample

    def measure(
        self, field: ArrayLike, generation: int, elapsed: float, revision: int = 0
    ) -> LeniaSample:
        """Measure one field or one selected [channel,y,x] plane at its recorded time."""
        if self._rule is not None:
            raise ValueError("use a separate tracker for captured fields")
        if type(revision) is not int or revision < 0:
            raise ValueError("invalid rule revision")
        elapsed = _finite(elapsed, "elapsed")
        values = np.asarray(field, dtype=np.float64)
        channels = values.shape[0] if values.ndim == 3 else 1
        if not self.channel < channels <= MAX_CHANNELS:
            raise ValueError("invalid field channel")
        if values.ndim == 3:
            values = values[self.channel]
        if values.ndim != 2 or not values.size:
            raise ValueError("expected a nonempty 2D field")
        last = self._last
        dt = 0.0
        if last is not None:
            if (
                generation <= last.generation
                or elapsed <= last.elapsed
                or values.shape != self._shape
                or channels != last.channels
            ):
                raise ValueError(
                    "captured fields require increasing generation/time and fixed shape"
                )
            dt = (elapsed - last.elapsed) / (generation - last.generation)
        return self._record(
            values,
            generation,
            elapsed,
            revision,
            dt,
            "field",
            "",
            0,
            channels,
            "wall" if self._topology == "wall" else "torus",
        )

    def _record(
        self,
        field: Plane,
        generation: int,
        elapsed: float,
        revision: int,
        dt: float,
        family: str,
        specimen_id: str,
        seed: int,
        channels: int,
        topology: str,
    ) -> LeniaSample:
        if type(generation) is not int or generation < 0 or elapsed < 0:
            raise ValueError("invalid generation or elapsed time")
        if not np.isfinite(field).all():
            raise ValueError("nonfinite cells")
        with np.errstate(over="ignore", invalid="ignore"):
            mass = float(field.sum())
        if not math.isfinite(mass):
            raise ValueError("total mass exceeds available precision")
        peak = float(field.max())
        occupied = field > self.threshold
        area = int(np.count_nonzero(occupied))
        height, width = field.shape
        wall = topology == "wall"
        x, y, orientation = _pose(field, wall)
        dx = dy = speed = heading = angular_speed = None
        last = self._last
        if x is not None and y is not None:
            dx = dy = 0.0
            if last is not None and last.x is not None and last.y is not None:
                duration = elapsed - last.elapsed
                sx = x - last.x if wall else _wrap(x - last.x, width)
                sy = y - last.y if wall else _wrap(y - last.y, height)
                assert last.displacement_x is not None and last.displacement_y is not None
                dx = last.displacement_x + sx
                dy = last.displacement_y + sy
                distance = math.hypot(sx, sy)
                speed = distance / duration
                if distance > 1e-10:
                    heading = math.atan2(sy, sx)
                if last.orientation is not None and orientation is not None:
                    angular_speed = _wrap(orientation - last.orientation, math.pi) / duration
        if last is not None and revision != last.revision:
            self._masses.clear()
        self._masses.append((elapsed, mass))
        period, confidence = _period(self._masses)
        components, splits, merges = self._components.update(occupied, wall)
        self._shape = field.shape
        self._last = LeniaSample(
            generation,
            elapsed,
            dt,
            self.cadence,
            family,
            specimen_id,
            seed,
            revision,
            self.threshold,
            self.runaway_fraction,
            mass,
            area,
            peak,
            x,
            y,
            dx,
            dy,
            speed,
            heading,
            orientation,
            angular_speed,
            period,
            confidence,
            components,
            splits,
            merges,
            area == 0,
            area / field.size >= self.runaway_fraction,
            channels,
            self.channel,
            topology,
        )
        return self._last


_CSV_COLUMNS = (
    "generation,elapsed,dt,cadence,family,specimen_id,seed,revision,threshold,runaway_fraction,"
    "mass,area,peak,x,y,displacement_x,displacement_y,speed,heading,orientation,angular_speed,"
    "period,confidence,component_count,component_ids,splits,merges,extinct,runaway,units"
)


def _csv_text(value: str) -> str:
    # Catalog IDs may also originate from imported experiments.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def lenia_csv(samples: Iterable[LeniaSample], arm: str = "") -> str:
    """CSV with explicit units, blank unknowns and optional A/B arm label."""
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    extra = [_csv_text(arm)] if arm else []
    rows = tuple(samples)
    channel_columns = ["channels", "channel"] if any(s.channels > 1 for s in rows) else []
    boundary = ["topology"] if any(s.topology == "wall" for s in rows) else []
    writer.writerow(_CSV_COLUMNS.split(",") + channel_columns + boundary + (["arm"] if arm else []))
    for s in rows:
        writer.writerow(
            [
                s.generation,
                s.elapsed,
                s.dt,
                s.cadence,
                s.family,
                _csv_text(s.specimen_id),
                s.seed,
                s.revision,
                s.threshold,
                s.runaway_fraction,
                s.mass,
                s.area,
                s.peak,
                s.x,
                s.y,
                s.displacement_x,
                s.displacement_y,
                s.speed,
                s.heading,
                s.orientation,
                s.angular_speed,
                s.period,
                s.confidence,
                len(s.components),
                ";".join(str(c.id) for c in s.components),
                ";".join(map(str, s.splits)),
                ";".join(map(str, s.merges)),
                int(s.extinct),
                int(s.runaway),
                "cell|sim_time|rad",
                *((s.channels, s.channel) if channel_columns else ()),
                *((s.topology,) if boundary else ()),
                *extra,
            ]
        )
    return output.getvalue()
