"""Worker-owned Lenia observations. Only detached fields and immutable samples cross threads."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from itertools import islice
from math import ceil

import numpy as np
from numpy.typing import NDArray

from heaton_life.lenia import (
    AsymptoticLenia,
    FlowLenia,
    LeniaBase,
    LeniaComparison,
    LeniaDiagnostics,
    LeniaRule,
    LeniaSample,
    LeniaTracker,
    lenia_csv,
)

Field = NDArray[np.float64]
TRACE_LIMIT = 4096
PLOT_LIMIT = 240


@dataclass(frozen=True)
class Settings:
    cadence: int = 1
    threshold: float = 0.05
    runaway: float = 0.8
    pause_extinct: bool = False
    pause_runaway: bool = False
    channel: int = 0


@dataclass(frozen=True)
class Reading:
    family: str
    rule: LeniaRule
    theta: float | None
    cells: Field
    samples: tuple[LeniaSample, ...]
    count: int
    discarded: int
    latest_event: str


@dataclass(frozen=True)
class Inspect:
    channel: int = 0
    interaction: int = 0


@dataclass(frozen=True)
class Inspection:
    center: LeniaSample
    diagnostic: LeniaDiagnostics
    radii: Field
    weights: Field
    domain: Field
    response: Field
    rule: LeniaRule

    def plane(self, key: str) -> Field | None:
        """Select raw interaction fields or the pinned channel of a planar field."""
        if self.rule.is_simple and key in ("response", "contribution"):
            return None
        field: Field | None = getattr(self.diagnostic, key)
        if field is not None and field.ndim == 3:
            field = field[self.center.channel]
        return field


@dataclass(frozen=True)
class Compare:
    """Build an independent pair. 'family' explicitly uses the live cells as numeric input."""

    key: str
    value: str
    by_time: bool
    channel: int = 0
    interaction: int = 0


@dataclass(frozen=True)
class Side:
    label: str
    cells: Field
    samples: tuple[LeniaSample, ...]


@dataclass(frozen=True)
class Pair:
    a: Side
    b: Side
    start: str


class Trace:
    """Keep full observations for CSV and send a short tail to the plot."""

    def __init__(self) -> None:
        self._samples: deque[LeniaSample] = deque()
        self._bodies = 0
        self.discarded = 0
        self.latest_event = ""

    def append(self, sample: LeniaSample) -> None:
        self._samples.append(sample)
        self._bodies += len(sample.components)
        if sample.events:
            self.latest_event = f"Gen {sample.generation}   " + ", ".join(sample.events[:3])
        # Bound memory even for a world with thousands of scattered singletons.
        while len(self._samples) > 1 and (len(self._samples) > TRACE_LIMIT or self._bodies > 50000):
            self._bodies -= len(self._samples.popleft().components)
            self.discarded += 1

    def __len__(self) -> int:
        return len(self._samples)

    def tail(self) -> tuple[LeniaSample, ...]:
        return tuple(reversed(tuple(islice(reversed(self._samples), PLOT_LIMIT))))

    def csv(self, arm: str = "") -> str:
        return lenia_csv(self._samples, arm)


def family(world: LeniaBase) -> str:
    if isinstance(world, FlowLenia):
        return "lenia-flow"
    if isinstance(world, AsymptoticLenia):
        return "lenia-asymptotic"
    return "lenia-classic"


def _copy(world: LeniaBase, channel: int) -> Field:
    cells = world.channel(channel).copy()
    cells.setflags(write=False)
    return cells


_INSPECT = Inspect()


def inspect(
    world: LeniaBase, sample: LeniaSample | None, request: Inspect = _INSPECT
) -> Inspection:
    preview = world.preview_step(request.interaction)
    edge = world.rule.interactions[request.interaction]
    radius = min(min(world.state.shape[-2:]) // 2, ceil(world.rule.radius * edge.radius_scale))
    domain = np.linspace(edge.mu - 4 * edge.sigma, edge.mu + 4 * edge.sigma, 401)
    # Use actual sampled lattice distances in the first quadrant. Limit work for large kernels.
    offsets = np.arange(0, radius + 1, max(1, (radius + 255) // 256))
    squared = offsets**2
    unique, indices = np.unique(squared[:, None] + squared, return_index=True)
    keep = np.flatnonzero(unique <= radius**2)
    if len(keep) > 2048:
        keep = keep[np.linspace(0, len(keep) - 1, 2048, dtype=int)]
    radii = np.sqrt(unique[keep])
    weights = preview.kernel[np.ix_(offsets, offsets)].ravel()[indices[keep]]
    if sample is None or sample.generation != world.generation or sample.channel != request.channel:
        sample = LeniaTracker(channel=request.channel).observe(world)
        assert sample is not None
    response = world.growth_response(domain, request.interaction)
    for values in (radii, weights, domain, response):
        values.setflags(write=False)
    return Inspection(sample, preview, radii, weights, domain, response, world.rule)


def parameter(rule: LeniaRule, theta: float | None, key: str, interaction: int = 0) -> str:
    if key == "theta":
        return str(theta)
    if key in ("radius", "dt", "growth_id"):
        return str(getattr(rule, key))
    if not 0 <= interaction < len(rule.interactions):
        raise ValueError("Choose a valid interaction.")
    edge = rule.interactions[interaction]
    if key == "weights":
        return edge.weight_text
    return str(getattr(edge, key))


class Study:
    """A trace follows the live world. A comparison owns separate copies of its start."""

    def __init__(self, token: object, world: LeniaBase, settings: Settings) -> None:
        self.token = token
        self.pair: LeniaComparison | None = None
        self._start = ""
        self._labels = ("", "")
        self.restart(world, settings)

    def restart(self, world: LeniaBase, settings: Settings) -> None:
        if settings.channel >= world.channels and getattr(self, "world", world) is not world:
            settings = replace(settings, channel=0)
        tracker = LeniaTracker(
            cadence=settings.cadence,
            threshold=settings.threshold,
            runaway=settings.runaway,
            channel=settings.channel,
        )
        sample = tracker.observe(world)
        assert sample is not None
        self.world = world
        self.settings = settings
        self.trace = Trace()
        self.trace.append(sample)
        self.cells = _copy(world, settings.channel)
        self.tracker = tracker
        self.dirty = True

    def inspect(self, request: Inspect = _INSPECT) -> Inspection:
        return inspect(self.world, self.tracker.last, request)

    def observe(self) -> str:
        """Called exactly once after each completed generation even under display pressure."""
        sample = self.tracker.observe(self.world)
        if sample is None:
            return ""
        self.trace.append(sample)
        self.cells = _copy(self.world, self.settings.channel)
        self.dirty = True
        if sample.extinct and self.settings.pause_extinct:
            return f"Paused at generation {sample.generation} · no occupied cells"
        if sample.runaway and self.settings.pause_runaway:
            return f"Paused at generation {sample.generation} · runaway coverage"
        return ""

    def reading(self) -> Reading:
        world = self.world
        self.dirty = False
        return Reading(
            family(world),
            world.rule,
            world.params.theta if isinstance(world, FlowLenia) else None,
            self.cells,
            self.trace.tail(),
            len(self.trace),
            self.trace.discarded,
            self.trace.latest_event,
        )

    def build_pair(self, request: Compare) -> None:
        world = self.world
        key, text = request.key, request.value
        opts = self.settings
        if key == "family":
            if not world.rule.is_simple or isinstance(world, FlowLenia) and world.is_extended:
                raise ValueError("Variant comparisons require a simple rule.")
            # This operation deliberately passes no catalog or Zoo identity.
            pair = LeniaComparison.from_field(
                world.state,
                family(world),
                text,
                seed=world.params.seed,
                by_time=request.by_time,
                threshold=opts.threshold,
                runaway=opts.runaway,
            )
            labels = (
                family(world).removeprefix("lenia-").title(),
                text.removeprefix("lenia-").title(),
            )
            rule = pair.a.rule
            start = (
                f"Shared field from gen {world.generation} · restart at 0 · "
                f"R {rule.radius}   μ {rule.mu}   σ {rule.sigma}   dt {rule.dt}"
            )
        else:
            original = candidate = world.rule
            theta = world.params.theta if isinstance(world, FlowLenia) else None
            index = request.interaction
            if not 0 <= index < len(original.interactions):
                raise ValueError("Choose a valid interaction.")
            before = parameter(original, theta, key, index)
            if key == "theta":
                theta = float(text)
            elif key in ("radius", "growth_id"):
                candidate = original.replace(**{key: int(text)})
            elif key == "dt":
                candidate = original.replace(dt=float(text))
            else:
                edge = original.interactions[index]
                if key == "weights":
                    edge = edge.replace(weights=LeniaRule.parse_weights(text), ring_text=text)
                elif key == "kernel_id":
                    edge = edge.replace(kernel_id=int(text))
                elif key in ("mu", "sigma", "strength", "radius_scale"):
                    edge = edge.replace(**{key: float(text)})
                else:
                    raise ValueError("Choose a Lenia setting.")
                candidate = original.with_interaction(index, edge)
            if request.by_time and original.dt / candidate.dt > 256:
                raise ValueError("Use generation alignment for more than 256 B steps per A step.")
            pair = LeniaComparison(
                world,
                rule=candidate,
                theta=theta,
                by_time=request.by_time,
                threshold=opts.threshold,
                runaway=opts.runaway,
                channel=request.channel,
            )
            labels = f"{key} = {before}", f"{key} = {parameter(candidate, theta, key, index)}"
            start = f"Start at generation {world.generation}"
            if not original.is_simple:
                start += f" · channel {request.channel}"
                if key not in ("radius", "dt", "growth_id"):
                    start += f" · interaction {index}"
        self._labels = labels
        self._start = start + (" · by simulated time" if request.by_time else " · by generation")
        self.pair = pair
        self._traces = Trace(), Trace()

    def compare(self, command: Compare | str) -> Pair:
        if isinstance(command, Compare):
            self.build_pair(command)
        elif self.pair is None:
            raise ValueError("Create a comparison first.")
        elif command == "reset":
            self.pair.reset()
            self._traces = Trace(), Trace()
        elif command == "step":
            self.pair.step()
        else:
            raise ValueError("Unknown comparison command.")
        assert self.pair is not None
        a, b = self._traces
        a.append(self.pair.sample_a)
        b.append(self.pair.sample_b)
        return Pair(
            Side(self._labels[0], _copy(self.pair.a, self.pair.channel), a.tail()),
            Side(self._labels[1], _copy(self.pair.b, self.pair.channel), b.tail()),
            self._start,
        )

    def export(self, pair: bool) -> str:
        if not pair:
            return self.trace.csv()
        if self.pair is None:
            raise ValueError("Create a comparison first.")
        a, b = self._traces
        return a.csv("A") + b.csv("B").partition("\n")[2]


@dataclass(frozen=True)
class Export:
    path: str
    pair: bool


@dataclass(frozen=True)
class Notice:
    message: str
    error: bool = False
