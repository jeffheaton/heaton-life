"""Conservative Flow-Lenia, including local rule fields and explicit mass transfers."""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Sequence
from functools import lru_cache

import numpy as np
from numpy.typing import NDArray

from heaton_life.core.fftconv import kernel_fft
from heaton_life.lenia.base import LeniaBase, LeniaParams, make_lenia_params
from heaton_life.lenia.diagnostics import LeniaDiagnostics, Plane
from heaton_life.lenia.rule import LeniaInteraction, LeniaRule, _finite
from heaton_life.lenia.transport import (
    FlowEvent,
    FlowFields,
    FlowTransport,
    _advect,
    _gradient,
    _index,
    _plantec_kernel,
    _transfers,
)

MAX_DISPLACEMENT = 0.9  # cells per step; keeps the bilinear scatter local
_DEFAULT_TRANSPORT = FlowTransport()


@dataclasses.dataclass(frozen=True)
class FlowLeniaParams(LeniaParams):
    # Flow works at larger dt and higher mu than classic Lenia (mass must aggregate:
    # mu above the mean potential makes growth gradients point toward mass).
    mu: float = dataclasses.field(
        default=0.3, metadata={"min": 0.01, "max": 1.0, "step": 0.005, "decimals": 4}
    )
    sigma: float = dataclasses.field(
        default=0.08, metadata={"min": 0.001, "max": 0.2, "step": 0.001, "decimals": 4}
    )
    dt: float = dataclasses.field(default=2.0, metadata={"min": 0.1, "max": 8.0, "step": 0.1})
    theta: float = dataclasses.field(default=2.0, metadata={"min": 0.1, "max": 5.0, "step": 0.1})
    # Flow seeds SOUP, not the base class's blobs (spec/lenia.md "Parameters":
    # Flow "adds theta: 2.0 ... init soup"). Without this override the two entry
    # points disagreed with each other — FlowLenia() seeded soup while
    # FlowLenia.from_params(FlowLeniaParams()) inherited blobs — and since the
    # vector generator uses the params path, the case named "soup-64" was
    # actually recorded from blobs, leaving the real soup path unvectored.
    init: str = dataclasses.field(default="soup", metadata={"choices": ["blobs", "soup"]})

    def __post_init__(self) -> None:
        super().__post_init__()
        if _finite(self.theta, "theta") <= 0:
            raise ValueError("theta must be positive")


def _build_plantec_spectrum(
    size: tuple[int, int], radius: int, radius_scale: float, weights: tuple[float, ...]
) -> NDArray[np.complex128]:
    profile = LeniaInteraction(radius_scale=radius_scale, weights=weights)
    spectrum = kernel_fft(_plantec_kernel(size, radius, profile))
    spectrum.flags.writeable = False
    return spectrum


# Same retention limit as the ring cache. Growth and mixing never change the kernel.
_cached_plantec = lru_cache(maxsize=8)(_build_plantec_spectrum)


class FlowLenia(LeniaBase):
    """Raw density is nonnegative and can exceed one. Only frame() scales it for display."""

    params: FlowLeniaParams

    def frame(self, channel: int = 0) -> NDArray[np.float64]:
        """Return density divided by max(1, peak) for the display colormap."""
        return LeniaDiagnostics.normalize(self.channel(channel))[0]

    def __init__(
        self,
        *,
        size: tuple[int, int] = (128, 128),
        radius: int = 13,
        mu: float = 0.3,
        sigma: float = 0.08,
        dt: float = 2.0,
        theta: float = 2.0,
        init: str | NDArray[np.float64] = "soup",
        blobs: int = 40,
        density: float = 0.5,
        seed: int = 0,
        time_steps: float | None = None,
        ring_text: str | None = None,
        transport: FlowTransport | None = None,
        rule: LeniaRule | None = None,
        parameters: Plane | None = None,
    ) -> None:
        if rule is not None:
            if transport is None:
                raise ValueError("a network requires explicit Flow transport")
            radius, mu, sigma, dt = rule.radius, rule.mu, rule.sigma, rule.dt
            time_steps, ring_text = rule.time_steps, rule.ring_text
        else:
            rule = LeniaRule(radius, mu, sigma, dt, time_steps=time_steps, ring_text=ring_text)
        if transport is not None:
            transport.check(rule, size)
        params, initial = make_lenia_params(
            FlowLeniaParams,
            size,
            init,
            radius=radius,
            mu=mu,
            sigma=sigma,
            dt=dt,
            theta=theta,
            channels=rule.channels,
            edges=rule.edges,
            weights=rule.weights,
            kernel_id=rule.kernel_id,
            growth_id=rule.growth_id,
            blobs=blobs,
            density=density,
            seed=seed,
            time_steps=time_steps,
            ring_text=ring_text,
        )
        assert isinstance(params, FlowLeniaParams)

        self._transport = transport or FlowTransport()
        self._custom_profile = transport is not None
        self._fields: FlowFields | None = None
        self._start_fields: FlowFields | None = None
        self._events: tuple[FlowEvent, ...] = ()
        super().__init__(params, initial)
        if self.is_extended:
            h, w = params.height, params.width
            local = None
            if self.transport.mixing != "none":
                if parameters is None:
                    local = self._strengths[:, None, None] * (self._planes.sum(axis=0) > 0)
                else:
                    local = np.array(parameters, dtype=np.float64, copy=True)
                    if local.shape != (len(rule.interactions), h, w):
                        raise ValueError("expected one local parameter plane per interaction")
            self._fields = FlowFields(local, np.zeros((h, w), dtype=np.bool_), np.zeros((h, w)))
            self._fields.validate(self.state)
            self._start_fields = self._fields.copy()
        if parameters is not None and self.parameters is None:
            raise ValueError("local strengths require a mixing profile")

    @classmethod
    def from_rule(
        cls,
        rule: LeniaRule,
        *,
        size: tuple[int, int] = (128, 128),
        init: str | Plane = "soup",
        theta: float = 2.0,
        transport: FlowTransport = _DEFAULT_TRANSPORT,
        parameters: Plane | None = None,
        seed: int = 0,
    ) -> FlowLenia:
        """Construct an extended experiment with explicit transport settings."""
        return cls(
            size=size,
            init=init,
            theta=theta,
            rule=rule,
            transport=transport,
            parameters=parameters,
            seed=seed,
        )

    @classmethod
    def example(cls, *, size: tuple[int, int] = (64, 64)) -> FlowLenia:
        """Two populations with opposing local strengths on one shared graph."""
        w, h = size
        if min(w, h) < 32:
            raise ValueError("choose a world at least 32 by 32")
        rule = LeniaRule.network(
            8,
            0.2,
            1,
            [
                LeniaInteraction(mu=0.15, sigma=0.03, weights=(1.0, 1.0, 1.0)),
                LeniaInteraction(mu=0.27, sigma=0.05, weights=(1.0, 1.0, 1.0), radius_scale=0.7),
            ],
        )
        transport = FlowTransport("plantec", "torus", 1.0, 0.65, 2.35, "average")
        transport.check(rule, size)
        y, x = np.ogrid[:h, :w]
        a = np.zeros((h, w))
        p = np.zeros((2, h, w))
        for i, delta in enumerate((-6, 6)):
            disk = (x - w // 2 - delta) ** 2 + (y - h // 2) ** 2 <= 25
            a[disk] = 0.6
            p[i, disk] = 1.0
            p[1 - i, disk] = 0.1
        return cls.from_rule(rule, size=size, init=a, transport=transport, parameters=p)

    @classmethod
    def from_params(cls, params: FlowLeniaParams) -> FlowLenia:
        params.require_default_profile()
        if params.init == "array":
            raise ValueError("params with init='array' need the array: FlowLenia(init=...)")
        return cls(
            size=(params.width, params.height),
            radius=params.radius,
            mu=params.mu,
            sigma=params.sigma,
            dt=params.dt,
            theta=params.theta,
            init=params.init,
            blobs=params.blobs,
            density=params.density,
            seed=params.seed,
            time_steps=params.time_steps,
            ring_text=params.ring_text,
        )

    @property
    def is_extended(self) -> bool:
        return self._custom_profile

    @property
    def transport(self) -> FlowTransport:
        return self._transport

    @property
    def _environment(self) -> FlowFields:
        if self._fields is None:
            raise ValueError("create an environmental experiment with FlowLenia.from_rule")
        return self._fields

    @property
    def _planes(self) -> Plane:
        return self.state.reshape(self.channels, self.params.height, self.params.width)

    @property
    def _strengths(self) -> Plane:
        return np.array([e.strength for e in self.rule.interactions], dtype=float)

    @property
    def parameters(self) -> Plane | None:
        """Live [interaction, y, x] local strengths, or None when not embedded."""
        return self._fields.parameters if self._fields else None

    @property
    def walls(self) -> NDArray[np.bool_]:
        """True at a solid cell. Use set_wall to change occupancy."""
        result = self._environment.walls.view()
        result.setflags(write=False)
        return result

    @property
    def resources(self) -> Plane:
        """Signed mass added per step to channel zero. Use set_resource to edit."""
        result = self._environment.resources.view()
        result.setflags(write=False)
        return result

    @property
    def injected(self) -> float:
        return self._fields.injected if self._fields else 0.0

    @property
    def removed(self) -> float:
        return self._fields.removed if self._fields else 0.0

    @property
    def mass(self) -> float:
        return float(self.state.sum())

    @property
    def events(self) -> tuple[FlowEvent, ...]:
        return self._events

    def schedule(self, event: FlowEvent) -> None:
        """Add a disturbance, retaining insertion order within each generation."""
        if not self.is_extended or not isinstance(event, FlowEvent) or len(self._events) >= 128:
            raise ValueError("extended Flow experiments accept up to 128 events")
        event.check(self.params.width, self.params.height, self.channels)
        self._events = tuple(sorted((*self._events, event), key=lambda e: e.generation))

    def clear_events(self) -> None:
        self._events = ()

    def _check_cell(self, x: int, y: int) -> None:
        _index(x, self.params.width, "x")
        _index(y, self.params.height, "y")

    def set_wall(self, x: int, y: int, blocked: bool = True) -> None:
        """Make a cell solid, debiting any displaced mass to removed."""
        self._check_cell(x, y)
        fields = self._environment
        if type(blocked) is not bool:
            raise ValueError("blocked must be a boolean")
        if blocked:
            fields.removed += float(self._planes[:, y, x].sum())
            self._planes[:, y, x] = 0.0
            if fields.parameters is not None:
                fields.parameters[:, y, x] = 0.0
            fields.resources[y, x] = 0.0
        fields.walls[y, x] = blocked

    def clear_walls(self) -> None:
        self._environment.walls.fill(False)

    def set_resource(self, x: int, y: int, rate: float) -> None:
        self._check_cell(x, y)
        fields = self._environment
        value = _finite(rate, "rate")
        if fields.walls[y, x] and value:
            raise ValueError("walls cannot supply or drain mass")
        fields.resources[y, x] = value

    def place_population(
        self, x: int, y: int, mass: float, strengths: Sequence[float] | Plane, channel: int = 0
    ) -> None:
        """Add a cell of a compatible local population, mixing by incoming mass."""
        self._check_cell(x, y)
        fields = self._environment
        p = fields.parameters
        amount = _finite(mass, "mass")
        values = np.asarray(strengths, dtype=float)
        if fields.walls[y, x] or amount < 0:
            raise ValueError("place nonnegative mass on an open cell")
        if (
            p is None
            or values.shape != (p.shape[0],)
            or not np.isfinite(values).all()
            or np.any(values < 0)
        ):
            raise ValueError(
                "expected one nonnegative strength per interaction on an embedded world"
            )
        target = self.channel(channel)
        total = float(self._planes[:, y, x].sum()) + amount
        if amount:
            p[:, y, x] += (values - p[:, y, x]) * (amount / total)
            target[y, x] += amount
            fields.injected += amount

    def set_cell(self, x: int, y: int, value: float, channel: int = 0) -> None:
        """Replace one density and account for transfers in an extended world."""
        self._check_cell(x, y)
        plane = self.channel(channel)
        value = _finite(value, "density")
        if value < 0 or self._fields is not None and self._fields.walls[y, x] and value:
            raise ValueError("set a nonnegative density on an open cell")
        delta = value - float(plane[y, x])
        if self._fields is not None:
            if delta > 0 and self.parameters is not None:
                self.place_population(x, y, delta, self._strengths, channel)
                plane[y, x] = value
                return
            self._fields.injected += max(0.0, delta)
            self._fields.removed += max(0.0, -delta)
        plane[y, x] = value
        if self.parameters is not None and not self._planes[:, y, x].any():
            self.parameters[:, y, x] = 0.0

    def identity(self) -> Plane:
        """Share of local strength assigned to interaction zero. Empty cells display zero."""
        p = self.parameters
        if p is None:
            raise ValueError("identity requires embedded strengths")
        total = p.sum(axis=0)
        ratio: Plane = np.divide(p[0], total, out=np.zeros_like(total), where=total > 0)
        return ratio

    @staticmethod
    def _same_fields(a: FlowFields | None, b: FlowFields | None) -> bool:
        if a is None or b is None:
            return a is b
        return (
            a.injected == b.injected
            and a.removed == b.removed
            and np.array_equal(a.walls, b.walls)
            and np.array_equal(a.resources, b.resources)
            and (
                a.parameters is b.parameters
                or (
                    a.parameters is not None
                    and b.parameters is not None
                    and np.array_equal(a.parameters, b.parameters)
                )
            )
        )

    @property
    def matches_start(self) -> bool:
        """True when reset would preserve the density, environment and current clock."""
        return (
            self.generation == self.start_generation
            and np.array_equal(self.state, self.copy_start())
            and self._same_fields(self._fields, self._start_fields)
        )

    def same_environment(self, other: FlowLenia) -> bool:
        """Compare transport, clock, maps, ledger and events separately from rule and density."""
        return (
            isinstance(other, FlowLenia)
            and self.params.theta == other.params.theta
            and self.transport == other.transport
            and self.state.shape == other.state.shape
            and self.generation == other.generation
            and self.events == other.events
            and self._same_fields(self._fields, other._fields)
        )

    def _match_trial(self, control: object) -> None:
        # A trial is a density replacement against the captured control. Never
        # use a previous perturbation's support or a past trial's counters.
        assert isinstance(control, FlowLenia)
        fields = control.capture_fields()
        self._match_density(fields, self.state, control.state)
        self._fields = fields

    def capture_fields(self, *, start: bool = False) -> FlowFields:
        """Copy every auxiliary plane and counter at either clock."""
        aux = self._start_fields if start else self._fields
        if aux is None:
            raise ValueError("no auxiliary fields")
        return aux.copy()

    def restore_frame(self, density: Plane, generation: int, fields: FlowFields) -> None:
        """Atomically restore a matching density, counters, parameters and wall layout."""
        if (
            type(generation) is not int
            or not 0 <= generation < 2**31
            or density.shape != self.params.shape
        ):
            raise ValueError("invalid Flow frame")
        state = np.array(density, dtype=np.float64, copy=True)
        self._check_fields(fields, state)
        self._fields = fields.copy()
        self._state = state
        self._generation = generation

    def _check_fields(self, fields: FlowFields, density: Plane) -> None:
        """Restore auxiliary planes with the matching density before resuming."""
        expected = self._environment
        if (
            fields.walls.dtype != np.bool_
            or fields.walls.shape != expected.walls.shape
            or fields.resources.shape != expected.resources.shape
            or (fields.parameters is None) != (expected.parameters is None)
            or (
                fields.parameters is not None
                and expected.parameters is not None
                and fields.parameters.shape != expected.parameters.shape
            )
        ):
            raise ValueError("incompatible Flow field layout")
        fields.validate(density)

    def restore_fields(self, fields: FlowFields, *, start: bool = False) -> None:
        """Restore auxiliary fields for the corresponding density plane."""
        self._check_fields(fields, self.copy_start() if start else self.state)
        if start:
            self._start_fields = fields.copy()
        else:
            self._fields = fields.copy()

    def fork(self, diffusion: float | None = None) -> FlowLenia:
        """Copy the current state and schedule as a new independent start."""
        world = copy.copy(self)
        if diffusion is not None:
            if not self.is_extended:
                raise ValueError("custom diffusion requires extended Flow")
            world._transport = self.transport.replace(diffusion=diffusion)
        world._state = self.state.copy()
        world._fields = self._fields.copy() if self._fields else None
        world.set_start()
        return world

    def _make_start(self, p: LeniaParams) -> Plane:
        density = super()._make_start(p)
        if self._start_fields is not None and p.init != "array":
            density[..., self._start_fields.walls] = 0
        return density

    def reset(self, seed: int | None = None) -> None:
        # Reseeding blobs can change which cells are occupied. Keep existing
        # strengths where the starts overlap and initialize newly occupied cells.
        previous = None
        if seed is not None and self._start_fields is not None and self.params.init != "array":
            previous = self.copy_start()
        super().reset(seed)
        if self._start_fields is not None:
            if previous is not None:
                self._match_density(self._start_fields, self.state, previous)
            self._fields = self._start_fields.copy()

    def set_state(
        self, state: NDArray[np.generic], generation: int = 0, *, keep_start: bool = False
    ) -> None:
        aux = self._fields.copy() if self._fields else None
        if aux is not None:
            if type(generation) is not int or not 0 <= generation < 2**31:
                raise ValueError("invalid Flow generation")
            density = np.asarray(state, dtype=np.float64)
            self._match_density(aux, density)
        super().set_state(state, generation, keep_start=keep_start)
        self._fields = aux

    def _match_density(
        self, aux: FlowFields, density: Plane, previous: Plane | None = None
    ) -> None:
        if density.shape != self.params.shape:
            raise ValueError("density shape must match the world")
        if aux.parameters is not None:
            old = self._planes if previous is None else previous.reshape(self._planes.shape)
            mass = density.reshape(self._planes.shape).sum(axis=0)
            aux.parameters[:, mass == 0] = 0.0
            aux.parameters[:, (mass > 0) & (old.sum(axis=0) == 0)] = self._strengths[:, None]
        aux.validate(density)

    def set_start(
        self, state: NDArray[np.generic] | None = None, generation: int | None = None
    ) -> None:
        aux = self._fields.copy() if self._fields else None
        if aux is not None:
            density = self.state if state is None else np.asarray(state, dtype=np.float64)
            self._match_density(aux, density)
        super().set_start(state, generation)
        self._start_fields = aux

    def clear_rect(self, x0: int, y0: int, x1: int, y1: int) -> None:
        before = self.mass
        super().clear_rect(x0, y0, x1, y1)
        if self._fields is not None:
            self._fields.removed += before - self.mass
            if self._fields.parameters is not None:
                self._fields.parameters[:, self._planes.sum(axis=0) == 0] = 0.0

    def _prepare_spectra(self, rule: LeniaRule) -> tuple[NDArray[np.complex128], ...]:
        size = self.params.width, self.params.height
        if self.is_extended:
            self.transport.check(rule, size)
            if self.parameters is not None and self.parameters.shape[0] != len(rule.interactions):
                raise ValueError("changing the local parameter layout requires a new world")
        if self.transport.profile == "plantec":
            return self._collect_spectra(size, rule)
        return super()._prepare_spectra(rule)

    def _spectrum(
        self, size: tuple[int, int], radius: int, edge: LeniaInteraction
    ) -> NDArray[np.complex128]:
        if self.transport.profile == "plantec":
            build = _cached_plantec if max(size) <= 512 else _build_plantec_spectrum
            return build(size, radius, edge.radius_scale, edge.weights)
        return super()._spectrum(size, radius, edge)

    def step(self, n: int = 1) -> None:
        """Advance the event clock at every boundary, even for batched updates."""
        if type(n) is not int or not 0 <= n <= 2**31 - 1 - self.generation:
            raise ValueError("invalid Flow step count")
        for _ in range(n):
            self._step_once()
            self._generation += 1

    def step_diagnostics(self, interaction: int = 0) -> LeniaDiagnostics:
        if type(interaction) is not int or not 0 <= interaction < len(self.rule.interactions):
            raise ValueError("invalid interaction index")
        if self.generation >= 2**31 - 1:
            raise ValueError("invalid Flow step count")
        result = self._update(True, interaction, True)
        assert result is not None
        self._generation += 1
        return result

    def _step_once(self, diagnose: bool = False, interaction: int = 0) -> LeniaDiagnostics | None:
        return self._update(diagnose, interaction, not diagnose)

    def _update(self, diagnose: bool, interaction: int, advance: bool) -> LeniaDiagnostics | None:
        p = self.params
        fields = self._fields
        transport = self.transport
        density = self._planes
        if fields is not None:
            fields.validate(density)
        sobel = transport.profile == "plantec"
        growth = np.zeros_like(density)
        for i, (edge, potential, final_use) in enumerate(self._potentials()):
            response = self._growth(potential, edge, reuse=final_use and not diagnose)
            strength = edge.strength if self.parameters is None else self.parameters[i]
            contribution = np.multiply(response, strength, out=None if diagnose else response)
            growth[edge.destination] += contribution
            if diagnose and i == interaction:
                inspect_potential, inspect_response, inspect_contribution = (
                    potential,
                    response,
                    contribution,
                )
        gy, gx = _gradient(density.sum(axis=0), sobel)
        fy = np.empty_like(density)
        fx = np.empty_like(density)
        for c in range(self.channels):
            dy, dx = _gradient(growth[c], sobel)
            alpha = np.clip((density[c] / p.theta) ** 2, 0.0, 1.0)
            fy[c] = (1.0 - alpha) * dy - transport.diffusion * alpha * gy
            fx[c] = (1.0 - alpha) * dx - transport.diffusion * alpha * gx

        def displacement(v: Plane) -> Plane:
            cap = transport.cap
            if sobel and self.parameters is not None:
                v = np.clip(v, -cap, cap)
            return np.clip(p.dt * v, -cap, cap)

        result, local = _advect(density, displacement(fy), displacement(fx), transport, fields)
        transported = result.copy() if diagnose and fields is not None else result
        aux = None
        if fields is not None:
            aux = dataclasses.replace(fields, parameters=local)
            _transfers(result, aux, self.events, self.generation, self._strengths)
            aux.validate(result)
        final = result.reshape(self.state.shape)
        diagnostics = None
        if diagnose:
            diagnostics = self._diagnostics(
                inspect_potential,
                growth.reshape(final.shape),
                final,
                fx.reshape(final.shape),
                fy.reshape(final.shape),
                interaction=interaction,
                response=inspect_response,
                contribution=inspect_contribution,
                kernel=_plantec_kernel(
                    (p.width, p.height), p.radius, self.rule.interactions[interaction]
                )
                if sobel
                else None,
            )
            if fields is not None:
                transported.setflags(write=False)
                diagnostics = dataclasses.replace(
                    diagnostics, transported=transported.reshape(final.shape)
                )
        if advance:
            self._state = final.copy() if diagnose else final
            self._fields = aux
        return diagnostics
