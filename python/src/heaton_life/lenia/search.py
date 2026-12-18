"""Grid search and reproducible evolution of Lenia worlds (spec/lenia-search.md)."""

from __future__ import annotations

import copy
import math
import threading
from collections import deque
from collections.abc import Callable
from concurrent.futures import CancelledError, ThreadPoolExecutor
from dataclasses import InitVar, dataclass, field, fields, replace
from typing import Any, Literal

import numpy as np

from heaton_life.core.rng import Pcg32
from heaton_life.lenia._components import BodySample, ComponentTracker
from heaton_life.lenia.base import LeniaBase
from heaton_life.lenia.catalog import LeniaCatalog
from heaton_life.lenia.comparison import LeniaComparison
from heaton_life.lenia.experiment import read_lenia_experiment, write_lenia_experiment
from heaton_life.lenia.flow import FlowLenia
from heaton_life.lenia.kernels import _ring_spectrum
from heaton_life.lenia.measurements import LeniaTracker, _family
from heaton_life.lenia.optimization import LeniaSearchOptions, _ArchiveGrid, _CmaEmitter
from heaton_life.lenia.rule import LeniaInteraction, LeniaRule, _finite
from heaton_life.lenia.volume import LeniaVolume
from heaton_life.lenia.volume_io import read_lenia_volume, write_lenia_volume

Objective = Literal["mover", "oscillator", "replicator"]
Outcome = Literal["extinct", "expanded", "stationary", "moving"]


def _integer(value: int, name: str, lower: int, upper: int) -> int:
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f"{name} must be an integer from {lower} to {upper}")
    return value


@dataclass(frozen=True, slots=True)
class LeniaSearchRecipe:
    """Capture the current rule, cells and generation as an immutable search start.

    The initial grid includes the endpoints. Rows vary sigma and columns vary
    mu. Set rounds to add evolutionary batches. Each validation seed adds a
    separate perturbed trial. Inspect simulations and work before calling run.
    Expanded rules search the selected interaction's mu and sigma. Measurements,
    cell mutations and held-out perturbations use the selected channel.
    """

    source: InitVar[LeniaBase | LeniaVolume]
    size: int = 9
    horizon: int = 64
    warmup: int = 16
    interval: int = 4
    objective: Objective = "mover"
    rounds: int = 0
    batch_size: int = 8
    seed: int = 42
    mutate_cells: bool = False
    mu_min: float | None = None
    mu_max: float | None = None
    sigma_min: float | None = None
    sigma_max: float | None = None
    validation_seeds: tuple[int, ...] = (17,)
    channel: int = 0
    interaction: int = 0
    scoring_version: int = field(init=False, default=1)
    experiment: bytes = field(init=False, repr=False)
    _control: LeniaBase | LeniaVolume = field(init=False, repr=False, compare=False)
    rule: LeniaRule = field(init=False)
    family: str = field(init=False)
    width: int = field(init=False)
    height: int = field(init=False)
    generation: int = field(init=False)
    world_seed: int = field(init=False)
    options: LeniaSearchOptions | None = None

    def __post_init__(self, source: LeniaBase | LeniaVolume) -> None:
        if self.options is not None and not isinstance(self.options, LeniaSearchOptions):
            raise ValueError("expected LeniaSearchOptions")
        if isinstance(source, LeniaVolume):
            family = "lenia-classic-3d"
            width, height, seed = source.width, source.height, 0
        else:
            family = _family(source)
            width, height, seed = source.params.width, source.params.height, source.params.seed
        _integer(self.channel, "channel", 0, source.rule.channels - 1)
        _integer(self.interaction, "interaction", 0, len(source.rule.interactions) - 1)
        edge = source.rule.interactions[self.interaction]
        _integer(self.size, "size", 1, 41)
        if self.size % 2 == 0:
            raise ValueError("grid size must be odd")
        _integer(self.horizon, "horizon", 1, 1_000_000)
        _integer(self.warmup, "warmup", 0, self.horizon - 1)
        _integer(self.interval, "interval", 1, self.horizon)
        if self.horizon % self.interval or self.warmup % self.interval:
            raise ValueError("interval must divide both warmup and horizon")
        _integer(source.generation, "start generation", 0, 2_147_483_647 - self.horizon)
        _integer(self.batch_size, "batch_size", 1, 256)
        _integer(self.rounds, "rounds", 0, (100_000 - self.size * self.size) // self.batch_size)
        _integer(self.seed, "seed", 0, 0xFFFFFFFF)
        if self.objective not in ("mover", "oscillator", "replicator"):
            raise ValueError("unknown search objective")
        if type(self.mutate_cells) is not bool:
            raise ValueError("mutate_cells must be a boolean")
        if not isinstance(self.validation_seeds, (tuple, list)) or len(self.validation_seeds) > 32:
            raise ValueError("supply at most 32 validation seeds")
        seeds = tuple(_integer(x, "validation seed", 0, 0xFFFFFFFF) for x in self.validation_seeds)
        if len(set(seeds)) != len(seeds):
            raise ValueError("validation seeds must be distinct")
        object.__setattr__(self, "validation_seeds", seeds)
        if self.simulations > 1_000_000:
            raise ValueError("search exceeds one million simulations")
        for key, default in (
            ("mu_min", edge.mu - 0.01),
            ("mu_max", edge.mu + 0.01),
            ("sigma_min", edge.sigma * 0.75),
            ("sigma_max", edge.sigma * 1.25),
        ):
            value = getattr(self, key)
            object.__setattr__(self, key, _finite(default if value is None else value, key))
        for low, high in (self.mu_range, self.sigma_range):
            if low > high or not math.isfinite((high - low) * self.size):
                raise ValueError("expected finite, ordered search bounds")
        if self.sigma_range[0] <= 0:
            raise ValueError("sigma must be positive")
        snapshot = copy.copy(source)
        snapshot.set_start()
        raw = (
            write_lenia_volume(snapshot)
            if isinstance(snapshot, LeniaVolume)
            else write_lenia_experiment(snapshot)
        )
        object.__setattr__(self, "family", family)
        object.__setattr__(self, "experiment", raw)
        self._prepare_control()
        object.__setattr__(self, "rule", source.rule)
        object.__setattr__(self, "width", width)
        object.__setattr__(self, "height", height)
        object.__setattr__(self, "generation", source.generation)
        object.__setattr__(self, "world_seed", seed)

    def __getstate__(self) -> list[object]:
        # Keep the original dataclass slot order, excluding the derived cache.
        return [getattr(self, f.name) for f in fields(self) if f.name != "_control"]

    def __setstate__(self, state: list[object]) -> None:
        names = [f.name for f in fields(self) if f.name != "_control"]
        if len(state) == len(names) - 1:
            state = [*state, None]
        for name, value in zip(names, state, strict=True):
            object.__setattr__(self, name, value)
        self._prepare_control()

    def _prepare_control(self) -> None:
        # Retain one verified start and its read-only spectra for this recipe.
        # The exact native control preserves origin semantics after save and resume.
        if self.is_volume:
            volume = read_lenia_volume(self.experiment)
            volume._start.setflags(write=False)
            volume._state = volume._start
            object.__setattr__(self, "_control", volume)
            return
        control = read_lenia_experiment(self.experiment)
        assert control._initial is not None
        control._initial.setflags(write=False)
        control._state = control._initial
        object.__setattr__(self, "_control", control)

    @classmethod
    def orbium(cls, **options: Any) -> LeniaSearchRecipe:
        """Use Orbium virtualis, O2v, T=320 at its catalog start on a 256 × 256 torus."""
        source = LeniaCatalog.builtin().get("chan-5eee3cb8e158551d").create_world()
        return cls(source, **options)

    @property
    def is_volume(self) -> bool:
        return self.family == "lenia-classic-3d"

    @property
    def depth(self) -> int:
        return self._control.depth if isinstance(self._control, LeniaVolume) else 1

    @property
    def volume_source_id(self) -> str | None:
        return self._control.source_id if isinstance(self._control, LeniaVolume) else None

    def create_volume(self) -> LeniaVolume:
        """Open a fresh copy of the captured voxels, sharing only immutable kernel data."""
        if not isinstance(self._control, LeniaVolume):
            raise TypeError("use create_world for a planar search")
        volume = copy.copy(self._control)
        volume._state = volume.copy_start()
        return volume

    def create_world(self) -> LeniaBase:
        """Return a fresh, editable copy of the unmodified planar control."""
        if isinstance(self._control, LeniaVolume):
            raise TypeError("use create_volume for a 3D search")
        if isinstance(self._control, FlowLenia) and self._control.is_extended:
            return self._control.fork()
        world = copy.copy(self._control)
        world._state = world.copy_start()
        return world

    @property
    def is_extended_flow(self) -> bool:
        """The captured start includes transport, parameters and environmental maps."""
        return isinstance(self._control, FlowLenia) and self._control.is_extended

    @property
    def worker_bytes(self) -> int:
        """Conservative simulation, FFT and measurement workspace per candidate."""
        if isinstance(self._control, FlowLenia) and self._control.is_extended:
            size = self.width, self.height
            return self._control.transport.estimate_bytes(self.rule, size) + (
                8 * self.width * self.height * (24 + 2 * self.rule.channels)
            )
        if self.is_volume:
            return 32 * 8 * self.width * self.height * self.depth + 512 * (
                self.width + self.height + self.depth
            )
        planes = 24 + 8 * self.rule.channels + 2 * len(self.rule.interactions)
        if self.family == "lenia-flow":
            planes += 16
        return 8 * self.width * self.height * planes

    def worker_limit(self, workers: int, memory_bytes: int | None = None) -> int:
        """Limit concurrent trials without changing the logical evolutionary batch."""
        _integer(workers, "workers", 1, 256)
        if memory_bytes is None:
            memory_bytes = max(512 * 1024**2, self.worker_bytes)
        if type(memory_bytes) is not int or memory_bytes < self.worker_bytes:
            raise ValueError("memory_bytes must accommodate at least one Lenia search worker")
        return min(workers, self.batch_size, memory_bytes // self.worker_bytes)

    @property
    def target(self) -> LeniaInteraction:
        """The control interaction whose growth parameters are varied."""
        return self.rule.interactions[self.interaction]

    @property
    def total(self) -> int:
        """Number of candidates, including the grid and evolutionary rounds."""
        return self.size * self.size + self.rounds * self.batch_size

    @property
    def simulations(self) -> int:
        return self.total * (1 + len(self.validation_seeds))

    @property
    def work(self) -> int:
        """Total number of generation updates, including validation trials."""
        return self.simulations * self.horizon

    @property
    def mu_range(self) -> tuple[float, float]:
        assert self.mu_min is not None and self.mu_max is not None
        return self.mu_min, self.mu_max

    @property
    def sigma_range(self) -> tuple[float, float]:
        assert self.sigma_min is not None and self.sigma_max is not None
        return self.sigma_min, self.sigma_max


def _edit(
    world: LeniaBase | LeniaVolume, family: str, rng: Pcg32, amplitude: float, channel: int
) -> tuple[int, float]:
    cells = (
        world.state.ravel() if isinstance(world, LeniaVolume) else world.channel(channel).ravel()
    )
    active = np.flatnonzero(cells > 0)
    draw = rng.next_u32()
    if not len(active) and isinstance(world, FlowLenia) and world.is_extended:
        active = np.flatnonzero(~world.walls)
        if not len(active):
            rng.next_u32()  # Keep the same two draws for an all-wall no-op.
            return channel * cells.size, 0.0
    index = int(active[draw % len(active)]) if len(active) else draw % len(cells)
    value = float(cells[index])
    lower = -1.0 if family == "lenia-asymptotic" else 0.0
    upper = max(1.0, value) if family == "lenia-flow" else 1.0
    return channel * cells.size + index, min(upper, max(lower, value + _signed(rng) * amplitude))


@dataclass(frozen=True, slots=True)
class LeniaCandidate:
    """An absolute rule and a sparse edit relative to a previously committed start."""

    recipe: LeniaSearchRecipe = field(repr=False)
    id: int
    rule: LeniaRule
    parent_id: int = -1
    cell_index: int = -1
    cell_value: float = 0.0
    _parent: LeniaCandidate | None = field(default=None, repr=False, compare=False)

    @property
    def target(self) -> LeniaInteraction:
        """Selected interaction with this candidate's growth parameters."""
        return self.rule.interactions[self.recipe.interaction]

    def create_world(self) -> LeniaBase:
        """Open a new world whose reset field is the exact one that was scored."""
        world = self.recipe.create_world()
        world.reconfigure(self.rule)
        if self.cell_index >= 0:
            self._apply_edits(world)
            if isinstance(world, FlowLenia) and world.is_extended:
                world._match_trial(self.recipe._control)
            world.set_start()
        return world

    def _apply_edits(self, world: LeniaBase | LeniaVolume) -> None:
        edits = []
        node: LeniaCandidate | None = self
        while node is not None and node.cell_index >= 0:
            edits.append((node.cell_index, node.cell_value))
            node = node._parent
        for index, value in reversed(edits):
            world.state.flat[index] = value

    def create_volume(self) -> LeniaVolume:
        """The immutable kernel is constant over a 3D search. Apply growth and voxel edits."""
        volume = self.recipe.create_volume()
        volume._rule = self.rule
        if self.cell_index >= 0:
            self._apply_edits(volume)
            volume.set_start()
        return volume

    def create_validation_volume(self, seed: int) -> LeniaVolume:
        _integer(seed, "validation seed", 0, 0xFFFFFFFF)
        volume = self.create_volume()
        self._perturb(volume, seed)
        volume.set_start()
        return volume

    def create_validation_world(self, seed: int) -> LeniaBase:
        """Replay a held-out perturbation, with its exact cells as the reset point."""
        _integer(seed, "validation seed", 0, 0xFFFFFFFF)
        world = self.create_world()
        self._perturb(world, seed)
        world.set_start()
        return world

    def _perturb(self, world: LeniaBase | LeniaVolume, seed: int) -> None:
        rng = Pcg32((seed << 32) | self.id, seq=4)
        index, value = _edit(world, self.recipe.family, rng, 0.01, self.recipe.channel)
        world.state.flat[index] = value
        if isinstance(world, FlowLenia) and world.is_extended:
            world._match_trial(self.recipe._control)


@dataclass(frozen=True, slots=True)
class LeniaTrial:
    """One trajectory's measurements over the sampled window after warm-up."""

    mean_area: float
    speed: float
    path: float
    directionality: float
    final_mass: float
    final_peak: float
    final_area: int
    final_bodies: int
    confidence: float
    period: float
    min_mass: float
    max_mass: float
    localization: float
    ever_extinct: bool
    ever_runaway: bool
    uniform: bool
    replicated: bool
    score: float

    @property
    def variation(self) -> float:
        return (self.max_mass - self.min_mass) / max(1e-12, abs(self.max_mass))

    def _valid_period(self, recipe: LeniaSearchRecipe, dt: float) -> bool:
        if self.period == 0:
            return self.confidence == 0
        # Tracker periods span whole sample intervals. Allow elapsed-time roundoff.
        lag = self.period / (recipe.interval * dt)
        if not math.isfinite(lag):
            return False
        nearest = round(lag)
        samples = min(128, 1 + (recipe.horizon - recipe.warmup) // recipe.interval)
        return (
            self.confidence >= 0.9
            and self.min_mass < self.max_mass
            and nearest >= 2
            and 3 * nearest <= samples
            and abs(lag - nearest) <= 1e-9 * nearest
        )

    def _fitness(self, objective: Objective) -> float:
        if self.ever_extinct or self.ever_runaway or self.uniform:
            return 0.0
        if objective == "mover":
            trait = min(1.0, self.speed / 5) * self.directionality
        elif objective == "oscillator":
            trait = self.confidence * min(1.0, self.variation / 0.05) if self.period > 0 else 0.0
        else:
            trait = float(self.replicated)
        return self.localization * (0.25 + 0.75 * trait)


@dataclass(frozen=True, slots=True)
class LeniaResult:
    """The primary evaluation followed by the validation trials in recipe order."""

    candidate: LeniaCandidate
    trials: tuple[LeniaTrial, ...]

    def __post_init__(self) -> None:
        r = self.candidate.recipe
        if len(self.trials) != 1 + len(r.validation_seeds):
            raise ValueError("expected one primary and one trial per validation seed")
        for t in self.trials:
            cells = r.width * r.height * r.depth
            expected = t._fitness(r.objective)
            if (
                not 0 <= t.mean_area <= cells
                or not math.isfinite(t.speed)
                or not math.isfinite(t.path)
                or t.speed < 0
                or t.path < 0
                or not 0 <= t.directionality <= 1
                or not 0 <= t.final_bodies <= t.final_area <= cells
                or (t.final_bodies == 0) != (t.final_area == 0)
                or not 0 <= t.confidence <= 1
                or (t.final_area == 0) != (t.final_peak <= 0.05)
                or not t._valid_period(r, self.candidate.rule.dt)
                or not t.min_mass <= t.final_mass <= t.max_mass
                or not 0 <= t.localization <= 1
                or not 0 <= t.score <= 1
                or (t.final_area == 0 and not t.ever_extinct)
                or (t.final_area >= 0.8 * cells and not t.ever_runaway)
                or (t.replicated and (t.final_bodies != 2 or t.final_area < 8))
                or (r.family != "lenia-asymptotic" and (t.min_mass < 0 or t.final_peak < 0))
                or (
                    (r.is_volume or r.family == "lenia-classic")
                    and (t.final_peak > 1 or t.max_mass > cells)
                )
                # A zero score excludes the candidate from every elite bin.
                or (t.score == 0) != (expected == 0)
                or abs(t.score - expected) > 1e-9
            ):
                raise ValueError("invalid Lenia search measurement or score")

    @property
    def primary(self) -> LeniaTrial:
        return self.trials[0]

    @property
    def id(self) -> int:
        return self.candidate.id

    @property
    def rule(self) -> LeniaRule:
        return self.candidate.rule

    @property
    def target(self) -> LeniaInteraction:
        return self.candidate.target

    @property
    def objective_scores(self) -> tuple[float, float, float]:
        """Worst trial for each objective, in mover, oscillator, replicator order."""
        return (
            min(t._fitness("mover") for t in self.trials),
            min(t._fitness("oscillator") for t in self.trials),
            min(t._fitness("replicator") for t in self.trials),
        )

    @property
    def score(self) -> float:
        """Use the selected objective or the configured blend of robust scores."""
        options = self.candidate.recipe.options
        if options is not None and any(options.weights):
            a, b, c = self.objective_scores
            x, y, z = options.weights
            return (a * x + b * y + c * z) / (x + y + z)
        return min(t.score for t in self.trials)

    @property
    def mean_area(self) -> float:
        return self.primary.mean_area

    @property
    def speed(self) -> float:
        return self.primary.speed

    @property
    def bin_key(self) -> int:
        """Row-major 8 × 8 archive key, speed by mean occupied area."""
        return 8 * min(7, int(self.speed)) + min(7, int(self.mean_area / 32))

    def outcome(self, speed_threshold: float = 0.1) -> Outcome:
        """Reclassify the stored primary measurements without running the simulation."""
        threshold = _finite(speed_threshold, "speed threshold")
        if threshold < 0:
            raise ValueError("speed threshold must be nonnegative")
        r = self.candidate.recipe
        if self.primary.final_area == 0:
            return "extinct"
        if self.primary.final_area >= 0.8 * (r.width * r.height * r.depth):
            return "expanded"
        return "moving" if self.speed >= threshold else "stationary"

    def create_world(self) -> LeniaBase:
        """Reopen the unperturbed candidate at the start of the experiment."""
        return self.candidate.create_world()

    def create_volume(self) -> LeniaVolume:
        return self.candidate.create_volume()

    def create_control_volume(self) -> LeniaVolume:
        """Use the original rule on the same voxels as the candidate."""
        volume = self.create_volume()
        volume._rule = self.candidate.recipe.rule
        return volume

    def compare(self, *, by_time: bool = False) -> LeniaComparison:
        """Compare base and selected rules using the same candidate cells."""
        return LeniaComparison.from_candidate(
            self.create_world(),
            self.candidate.recipe.rule,
            by_time=by_time,
            channel=self.candidate.recipe.channel,
        )

    def nearby(self) -> LeniaSearchRecipe:
        """Center a finer sweep on this candidate, preserving the other settings."""
        r = self.candidate.recipe
        edge = self.target
        mu, sigma = edge.mu, edge.sigma
        dm = (r.mu_range[1] - r.mu_range[0]) / 4
        ds = (r.sigma_range[1] - r.sigma_range[0]) / 4
        return replace(
            r,
            source=self.create_volume() if r.is_volume else self.create_world(),
            mu_min=mu - dm,
            mu_max=mu + dm,
            sigma_min=max(sigma * 0.001, sigma - ds),
            sigma_max=sigma + ds,
        )


def _grid_value(bounds: tuple[float, float], index: int, size: int, base: float) -> float:
    lo, hi = bounds
    if size == 1:
        x = lo + (hi - lo) / 2
    elif index == 0:
        return lo
    elif index == size - 1:
        return hi
    else:
        x = lo + (hi - lo) * index / (size - 1)
    return base if index == size // 2 and abs(x - base) <= 1e-14 else x


def _signed(rng: Pcg32) -> float:
    return rng.next_u32() / 2147483648.0 - 1.0


def _mutate(value: float, bounds: tuple[float, float], rng: Pcg32) -> float:
    lo, hi = bounds
    return min(hi, max(lo, value + _signed(rng) * ((hi - lo) / 4)))


def _propose(
    recipe: LeniaSearchRecipe,
    index: int,
    elites: tuple[LeniaResult, ...],
    results: list[LeniaResult],
    emitter: _CmaEmitter | None = None,
) -> LeniaCandidate:
    base = recipe.rule
    size = recipe.size
    grid = size * size
    if index < grid:
        y, x = divmod(index, size)
        edge = recipe.target
        rule = base.with_interaction(
            recipe.interaction,
            edge.replace(
                mu=_grid_value(recipe.mu_range, x, size, edge.mu),
                sigma=_grid_value(recipe.sigma_range, y, size, edge.sigma),
            ),
        )
        return LeniaCandidate(recipe, index, rule)

    # A stream per proposal makes the next ID the entire scheduling cursor.
    rng = Pcg32((recipe.seed << 32) | index, seq=3)
    draw = rng.next_u32()
    parent: LeniaCandidate | None = None
    if emitter is not None:
        parent = emitter.parent
    elif recipe.batch_size == 1 or (index - grid) % recipe.batch_size != 0:
        chosen = elites[draw % len(elites)] if elites else results[grid // 2]
        parent = chosen.candidate
    original = base if parent is None else parent.rule
    edge = original.interactions[recipe.interaction]
    if emitter is not None:
        mu, sigma = emitter.sample(rng)
    else:
        mu = _mutate(edge.mu, recipe.mu_range, rng)
        sigma = _mutate(edge.sigma, recipe.sigma_range, rng)
    if emitter is not None or not base.is_simple or recipe.is_extended_flow or recipe.is_volume:
        # Expanded rules leave all other interactions and global settings fixed.
        rule = original.with_interaction(recipe.interaction, edge.replace(mu=mu, sigma=sigma))
    else:
        max_radius = min(base.radius + 2, (min(recipe.width, recipe.height) - 1) // 2)
        radius = min(
            max_radius, max(max(2, base.radius - 2), original.radius + rng.next_u32() % 3 - 1)
        )
        dt = min(base.dt * 2, max(base.dt * 0.5, original.dt * (1 + _signed(rng) * 0.125)))
        weights = list(original.weights)
        if len(weights) > 1:
            i = rng.next_u32() % len(weights)
            peak = max(base.weights)
            weights[i] = min(2 * peak, max(0.0, weights[i] + _signed(rng) * 0.125 * peak))
        bands = tuple(weights) if any(weights) else original.weights
        if len(bands) > 1 and (radius, bands) != (original.radius, original.weights):
            try:
                _ring_spectrum((recipe.width, recipe.height), radius, base.kernel_id, bands)
            except ValueError:
                # A thin band may miss every lattice site after a discrete radius edit.
                radius, bands = original.radius, original.weights
        rule = original.replace(mu=mu, sigma=sigma, radius=radius, dt=dt, weights=bands)
    cell_index, cell_value = -1, 0.0
    if recipe.mutate_cells:
        start = recipe if parent is None else parent
        source = start.create_volume() if recipe.is_volume else start.create_world()
        cell_index, cell_value = _edit(source, recipe.family, rng, 0.05, recipe.channel)
    return LeniaCandidate(
        recipe, index, rule, -1 if parent is None else parent.id, cell_index, cell_value, parent
    )


@dataclass(slots=True)
class _Descendants:
    """Require a split followed by the same two separated IDs through the last sample."""

    previous_count: int = 0
    pair: tuple[int, ...] = ()
    duration: int = 0

    def observe(
        self, sample: BodySample, tracker: LeniaTracker | ComponentTracker, radius: int
    ) -> None:
        bodies = sample.components
        split = self.previous_count == 1 and bool(sample.splits)
        self.previous_count = len(bodies)
        if len(bodies) == 2 and min(bodies[0].area, bodies[1].area) >= 4:
            ids = tuple(sorted((bodies[0].id, bodies[1].id)))
            if split or self.pair == ids:
                labels = tracker.labels
                assert labels is not None
                first = int(np.argmax(labels == ids[0]))
                second = int(np.argmax(labels == ids[1]))
                offsets = []
                for size in reversed(labels.shape):
                    first, a = divmod(first, size)
                    second, b = divmod(second, size)
                    d = abs(a - b)
                    offsets.append(d if sample.topology == "wall" else min(d, size - d))
                distance = math.hypot(*offsets)
                if distance >= max(3.0, radius / 2):
                    self.duration += 1
                    self.pair = ids
                    return
        self.duration = 0
        self.pair = ()


def _repeats(masses: deque[float], lag: int) -> bool:
    """Check cycle amplitude and phase agreement after the tracker proposes a lag.

    Gradual mass drift can score highly for a short lag. Demand three
    consecutive oscillations with similar values at every phase.
    """
    if lag < 2 or len(masses) < 3 * lag:
        return False
    tail = list(masses)[-3 * lag :]
    cycles = (tail[:lag], tail[lag : 2 * lag], tail[2 * lag :])
    amplitude = min(max(cycle) - min(cycle) for cycle in cycles)
    scale = max(1e-12, max(map(abs, tail)))
    return amplitude > 1e-5 * scale and all(
        abs(tail[i] - tail[i - lag]) <= 0.25 * amplitude for i in range(lag, len(tail))
    )


def _trial(
    recipe: LeniaSearchRecipe, world: LeniaBase | LeniaVolume, cancel: threading.Event | None
) -> LeniaTrial:
    if isinstance(world, LeniaVolume):
        from heaton_life.lenia.volume_search import volume_trial

        return volume_trial(recipe, world, cancel)

    def advance(steps: int) -> None:
        if cancel is None:
            world.step(steps)
            return
        for _ in range(steps):
            if cancel.is_set():
                raise CancelledError
            world.step()

    advance(recipe.warmup)
    tracker = LeniaTracker(cadence=recipe.interval, channel=recipe.channel)
    descendants = _Descendants()
    masses: deque[float] = deque(maxlen=128)
    size = recipe.width * recipe.height
    missing_center = False
    ever_extinct = ever_runaway = False
    lower, upper = math.inf, -math.inf
    area_sum = 0
    localization = path = elapsed = 0.0
    count = 1 + (recipe.horizon - recipe.warmup) // recipe.interval
    for i in range(count):
        if i:
            advance(recipe.interval)
        sample = tracker.observe(world)
        assert sample is not None
        descendants.observe(sample, tracker, world.params.radius)
        ever_extinct |= sample.extinct
        ever_runaway |= sample.runaway
        missing_center |= sample.x is None
        if sample.speed is not None:
            path += sample.speed * (sample.elapsed - elapsed)
        elapsed = sample.elapsed
        masses.append(sample.mass)
        lower = min(lower, sample.mass)
        upper = max(upper, sample.mass)
        area_sum += sample.area
        if sample.area:
            largest = max(body.area for body in sample.components)
            localization += (1 - sample.area / size) * largest / sample.area
    assert sample is not None
    net = 0.0
    if (
        not missing_center
        and sample.displacement_x is not None
        and sample.displacement_y is not None
    ):
        net = math.hypot(sample.displacement_x, sample.displacement_y)
    period, confidence = sample.period or 0.0, sample.confidence or 0.0
    if period and not _repeats(masses, round(period / (recipe.interval * world.params.dt))):
        period = confidence = 0.0
    trial = LeniaTrial(
        mean_area=area_sum / count,
        speed=net / ((recipe.horizon - recipe.warmup) * world.params.dt),
        path=path,
        directionality=min(1.0, net / path) if path else 0.0,
        final_mass=sample.mass,
        final_peak=sample.peak,
        final_area=sample.area,
        final_bodies=len(sample.components),
        confidence=confidence,
        period=period,
        min_mass=lower,
        max_mass=upper,
        localization=localization / count,
        ever_extinct=ever_extinct,
        ever_runaway=ever_runaway,
        uniform=sample.peak - float(world.channel(recipe.channel).min()) <= 1e-9,
        replicated=descendants.duration >= 3,
        score=0.0,
    )
    return replace(trial, score=trial._fitness(recipe.objective))


def _evaluate(candidate: LeniaCandidate, cancel: threading.Event | None) -> LeniaResult:
    if cancel is not None and cancel.is_set():
        raise CancelledError
    r = candidate.recipe
    world = candidate.create_volume() if r.is_volume else candidate.create_world()
    trials = [_trial(r, world, cancel)]
    for seed in r.validation_seeds:
        if cancel is not None and cancel.is_set():
            raise CancelledError
        # All trials begin with the same scored cells and rule. Only the
        # perturbation differs. No intermediate trial escapes this worker.
        world.reset()
        candidate._perturb(world, seed)
        trials.append(_trial(r, world, cancel))
    return LeniaResult(candidate, tuple(trials))


def _rank(result: LeniaResult) -> tuple[int, int]:
    return math.floor(result.score * 1e9 + 0.5), -result.id


class LeniaSearch:
    """Step a deterministic search by batches, or run to completion from any boundary.

    Each candidate has a private world. Worker count affects throughput only.
    Cancel via threading.Event. A partial batch is discarded. Read the results,
    checkpoint the search, or continue at the next committed ID.
    """

    def __init__(self, recipe: LeniaSearchRecipe, *, memory_bytes: int | None = None) -> None:
        from heaton_life import __version__

        self.software_version = f"heaton-life {__version__}"
        self._recipe = recipe
        self._worker_limit = recipe.worker_limit(256, memory_bytes)
        self._results: list[LeniaResult] = []
        self._bins: dict[int, LeniaResult] = {}
        self._best: LeniaResult | None = None
        self._grid = _ArchiveGrid(recipe.options) if recipe.options is not None else None
        self._emitter: _CmaEmitter | None = None
        self._gate = threading.Lock()
        self._active = threading.Lock()

    @property
    def recipe(self) -> LeniaSearchRecipe:
        return self._recipe

    @property
    def results(self) -> tuple[LeniaResult, ...]:
        """Every finished grid and evolutionary candidate, in ID order."""
        with self._gate:
            return tuple(self._results)

    @property
    def best(self) -> LeniaResult | None:
        with self._gate:
            return self._best

    @property
    def elites(self) -> tuple[LeniaResult, ...]:
        """One winner per occupied behavior bin, in numeric bin order."""
        with self._gate:
            return tuple(self._bins[key] for key in sorted(self._bins))

    def lineage(self, index: int) -> tuple[int, ...]:
        """Committed ancestor IDs, from the root through the candidate itself."""
        with self._gate:
            _integer(index, "candidate id", 0, len(self._results) - 1)
            path = []
            while index >= 0:
                path.append(index)
                index = self._results[index].candidate.parent_id
            return tuple(reversed(path))

    def bin_for(self, result: LeniaResult) -> int:
        """Return a result's bin using the current descriptor cut points."""
        with self._gate:
            return self._bin(result)

    def _bin(self, result: LeniaResult) -> int:
        return self._grid.bin_for(result) if self._grid is not None else result.bin_key

    @property
    def completed(self) -> int:
        with self._gate:
            return len(self._results)

    @property
    def complete(self) -> bool:
        return self.completed == self.recipe.total

    def at(self, row: int, column: int) -> LeniaResult:
        """Return a completed grid cell by zero-based sigma row and mu column."""
        size = self.recipe.size
        _integer(row, "row", 0, size - 1)
        _integer(column, "column", 0, size - 1)
        with self._gate:
            index = row * size + column
            if index >= len(self._results):
                raise IndexError("grid cell has not been evaluated")
            return self._results[index]

    def _proposals(self) -> tuple[LeniaCandidate, ...]:
        r = self.recipe
        offset = len(self._results)
        grid = r.size * r.size
        stop = min(offset + r.batch_size, grid if offset < grid else r.total)
        elites = self.elites
        return tuple(
            _propose(r, i, elites, self._results, self._emitter) for i in range(offset, stop)
        )

    def _place(self, result: LeniaResult) -> None:
        if result.score > 0:
            key = self._bin(result)
            previous = self._bins.get(key)
            if previous is None or _rank(result) > _rank(previous):
                self._bins[key] = result

    def _commit(self, batch: tuple[LeniaResult, ...]) -> None:
        with self._gate:
            grid = self.recipe.size**2
            before = len(self._results)
            old = self._bins.copy() if self._emitter is not None else {}
            for result in batch:
                self._results.append(result)
                if self._best is None or _rank(result) > _rank(self._best):
                    self._best = result
                self._place(result)

            options = self.recipe.options
            n = len(self._results)
            if options is None or n < grid:
                return
            if self._emitter is not None:
                # Compare against the archive before moving any cut points.
                gains: list[tuple[int, int, int, LeniaResult]] = []
                for key, winner in self._bins.items():
                    if winner.id >= before:
                        prior = old.get(key)
                        delta = _rank(winner)[0] - (_rank(prior)[0] if prior else 0)
                        gains.append((int(prior is None), delta, -winner.id, winner))
                if gains:
                    gains.sort(reverse=True)
                    self._emitter.update([row[3] for row in gains])
                else:
                    self._emitter = None
            if options.adaptive and (
                n == grid
                or n == self.recipe.total
                or (before // grid).bit_length() != (n // grid).bit_length()
            ):
                assert self._grid is not None
                self._grid.fit(self._results)
                self._bins.clear()
                for result in self._results:
                    self._place(result)
            if options.method == "cma_me" and self._emitter is None:
                if n == grid:
                    assert self._best is not None
                    anchor = self._best
                elif self._bins:
                    rng = Pcg32((self.recipe.seed << 32) | n, seq=8)
                    anchor = self._bins[sorted(self._bins)[rng.next_u32() % len(self._bins)]]
                else:
                    anchor = self._results[grid // 2]
                self._emitter = _CmaEmitter(anchor.candidate)

    def advance(self, workers: int = 1, *, cancel: threading.Event | None = None) -> bool:
        """Commit one batch. Return False on cancellation or if already complete."""
        _integer(workers, "workers", 1, 256)
        if not self._active.acquire(blocking=False):
            raise RuntimeError("a search batch is already in progress")
        try:
            if self.complete or (cancel is not None and cancel.is_set()):
                return False
            proposals = self._proposals()
            workers = min(workers, len(proposals), self._worker_limit)
            if workers == 1:
                batch = tuple(_evaluate(candidate, cancel) for candidate in proposals)
            else:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    batch = tuple(pool.map(lambda c: _evaluate(c, cancel), proposals))
            if cancel is not None and cancel.is_set():
                return False
            self._commit(batch)
            return True
        except CancelledError:
            return False
        finally:
            self._active.release()

    def run(
        self,
        workers: int = 1,
        *,
        cancel: threading.Event | None = None,
        progress: Callable[[LeniaSearch], None] | None = None,
    ) -> LeniaSearch:
        """Run batches and call progress on the calling thread after each commit."""
        while self.advance(workers, cancel=cancel):
            if progress is not None:
                progress(self)
        return self
