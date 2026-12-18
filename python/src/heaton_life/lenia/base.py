"""Shared Lenia machinery: params, seeding, kernel/potential/growth pipeline."""

from __future__ import annotations

import dataclasses
import math
import operator
from collections.abc import Callable, Iterator
from concurrent.futures import CancelledError

import numpy as np
from numpy.typing import NDArray

from heaton_life.core.fftconv import fft_convolve
from heaton_life.core.rng import Pcg32
from heaton_life.init.patterns import clear
from heaton_life.lenia.diagnostics import LeniaDiagnostics, Plane
from heaton_life.lenia.kernels import _ring_spectrum, _sample_kernel
from heaton_life.lenia.rule import LeniaInteraction, LeniaRule, _RuleParams


@dataclasses.dataclass(frozen=True)
class LeniaParams(_RuleParams):
    radius: int = dataclasses.field(default=13, metadata={"min": 2, "max": 64})
    mu: float = dataclasses.field(
        default=0.15, metadata={"min": 0.01, "max": 1.0, "step": 0.005, "decimals": 4}
    )
    sigma: float = dataclasses.field(
        default=0.017, metadata={"min": 0.001, "max": 0.2, "step": 0.001, "decimals": 4}
    )
    dt: float = dataclasses.field(default=0.1, metadata={"min": 0.01, "max": 1.0, "step": 0.05})
    width: int = dataclasses.field(default=128, metadata={"min": 32, "max": 1024})
    height: int = dataclasses.field(default=128, metadata={"min": 32, "max": 1024})
    init: str = dataclasses.field(default="blobs", metadata={"choices": ["blobs", "soup"]})
    blobs: int = dataclasses.field(default=40, metadata={"min": 1, "max": 100})
    density: float = dataclasses.field(default=0.5, metadata={"min": 0.0, "max": 1.0, "step": 0.05})
    seed: int = dataclasses.field(default=0, metadata={"min": 0, "max": 4294967295, "role": "seed"})

    # Keep the pre-catalog positional signatures, including FlowLeniaParams.theta.
    # Only Classic exposes these fields for editing.
    weights: tuple[float, ...] = dataclasses.field(
        default=(1.0,), kw_only=True, metadata={"hidden": True}
    )
    kernel_id: int = dataclasses.field(default=2, kw_only=True, metadata={"hidden": True})
    growth_id: int = dataclasses.field(default=2, kw_only=True, metadata={"hidden": True})

    def __post_init__(self) -> None:
        rule = LeniaRule.from_params(self)
        for name in ("weights", "kernel_id", "growth_id", "mu", "sigma", "ring_text", "edges"):
            object.__setattr__(self, name, getattr(rule, name))

    @property
    def shape(self) -> tuple[int, ...]:
        """Channel-major storage, keeping the legacy two-dimensional single field."""
        return (
            (self.height, self.width)
            if self.channels == 1
            else (self.channels, self.height, self.width)
        )

    def require_default_profile(self) -> None:
        """The Asymptotic and Flow updates use the original exponential and Gaussian pair."""
        if self.edges or (self.kernel_id, self.growth_id, self.weights) != (2, 2, (1.0,)):
            raise ValueError("custom kernels and growth functions require Classic Lenia")


class LeniaBase:
    """Common state/kernel/growth plumbing; subclasses implement `_step_once`."""

    _custom_profile = False

    def __init__(self, params: LeniaParams, initial: NDArray[np.float64] | None) -> None:
        self.params = params
        # The radius of a seeded start can differ from the current rule.
        self._start_params = params
        self._start_generation = 0
        self._initial = initial
        self._rule = LeniaRule.from_params(params)
        self._spectra = self._prepare_spectra(self._rule)
        self._kfft = self._spectra[0]
        self._last_source, self._last_kernel = self._uses(self._rule, self._spectra)
        self._generation = 0
        self._state: NDArray[np.float64]
        self.reset()

    def __setstate__(self, state: dict[str, object]) -> None:
        self.__dict__.update(state)
        # Older Python snapshots predate the per-rule use table. NumPy
        # pickling also drops the read-only flag on shared spectra.
        if "_last_kernel" not in state:
            self._last_source, self._last_kernel = self._uses(self.rule, self._spectra)
        for spectrum in self._spectra:
            if spectrum.flags.writeable:
                spectrum.flags.writeable = False

    @property
    def rule(self) -> LeniaRule:
        """The current kernel, growth and time increment. Flow also has params.theta."""
        return self._rule

    @property
    def channels(self) -> int:
        return self.params.channels

    def channel(self, index: int = 0) -> Plane:
        """Return a writable [y,x] view of the selected channel until the next update."""
        if type(index) is not int or not 0 <= index < self.channels:
            raise ValueError("invalid channel index")
        return self._state if self.channels == 1 else self._state[index]

    @staticmethod
    def _uses(
        rule: LeniaRule, spectra: tuple[NDArray[np.complex128], ...]
    ) -> tuple[tuple[int, ...], tuple[int, ...]]:
        # Build the read-only use table when a rule changes. Equal profiles
        # in a world always refer to the same read-only spectrum.
        source_last: dict[int, int] = {}
        kernel_last: dict[tuple[int, int], int] = {}
        for i, (edge, spectrum) in enumerate(zip(rule.interactions, spectra, strict=True)):
            source_last[edge.source] = i
            kernel_last[edge.source, id(spectrum)] = i
        return (
            tuple(source_last[e.source] for e in rule.interactions),
            tuple(
                kernel_last[e.source, id(k)]
                for e, k in zip(rule.interactions, spectra, strict=True)
            ),
        )

    def _spectrum(
        self, size: tuple[int, int], radius: int, edge: LeniaInteraction
    ) -> NDArray[np.complex128]:
        return _ring_spectrum(size, radius, edge.kernel_id, edge.weights, edge.radius_scale)

    def _prepare_spectra(self, rule: LeniaRule) -> tuple[NDArray[np.complex128], ...]:
        """Reuse equal spectra within this world, including above the global cache cutoff."""
        size = self.params.width, self.params.height
        rule._validate_size(size)
        return self._collect_spectra(size, rule)

    def _collect_spectra(
        self, size: tuple[int, int], rule: LeniaRule
    ) -> tuple[NDArray[np.complex128], ...]:
        def key(r: LeniaRule, edge: LeniaInteraction) -> tuple[int, int, tuple[float, ...], float]:
            return r.radius, edge.kernel_id, edge.weights, edge.radius_scale

        spectra = {}
        if hasattr(self, "_spectra"):
            spectra = {
                key(self._rule, row): spectrum
                for row, spectrum in zip(self._rule.interactions, self._spectra, strict=True)
            }
        result = []
        for row in rule.interactions:
            profile = key(rule, row)
            if profile not in spectra:
                spectra[profile] = self._spectrum(size, rule.radius, row)
            result.append(spectra[profile])
        return tuple(result)

    def reconfigure(
        self,
        rule: LeniaRule,
        *,
        theta: float | None = None,
        is_current: Callable[[], bool] | None = None,
    ) -> None:
        """Apply one complete edit at a step boundary. The field and both clocks stay put.

        Call on the same thread as step(), or settle the current batch first.
        A superseded request (is_current returns False) raises CancelledError.
        Scalar edits reuse the current spectrum even on grids too large to cache.
        """
        if not isinstance(rule, LeniaRule):
            raise TypeError("expected a LeniaRule")
        old = self.params
        if theta is not None and not hasattr(old, "theta"):
            raise ValueError("theta requires Flow Lenia")
        if rule.channels != self.channels:
            raise ValueError("changing channel count requires a new world")
        candidate = old.replace(
            channels=rule.channels,
            edges=rule.edges,
            radius=rule.radius,
            mu=rule.mu,
            sigma=rule.sigma,
            dt=rule.dt,
            weights=rule.weights,
            kernel_id=rule.kernel_id,
            growth_id=rule.growth_id,
            time_steps=rule.time_steps,
            ring_text=rule.ring_text,
            **({} if theta is None else {"theta": theta}),
        )
        if not self._custom_profile:
            candidate.require_default_profile()

        spectra = self._prepare_spectra(rule)
        uses = self._uses(rule, spectra)
        if is_current is not None and not is_current():
            raise CancelledError()
        # All validation and allocation precede publication.
        self._last_source, self._last_kernel = uses
        self.params, self._rule, self._spectra, self._kfft = candidate, rule, spectra, spectra[0]

    @property
    def start_generation(self) -> int:
        """The clock restored by reset()."""
        return self._start_generation

    def _make_start(self, p: LeniaParams) -> NDArray[np.float64]:
        if p.init == "array":
            assert self._initial is not None
            return self._initial.copy()
        if p.init == "soup":
            draws = Pcg32(p.seed).fill_u32(p.width * p.height).reshape(p.height, p.width)
            field = draws.astype(np.float64) / 4294967296.0 * p.density
        elif p.init == "blobs":
            field = _blobs(p)
        else:
            raise ValueError(f"unknown init strategy: {p.init!r}")
        if p.channels > 1:
            field = np.repeat(field[None, :, :], p.channels, axis=0)
        return field

    def copy_start(self) -> NDArray[np.float64]:
        """Return an independent copy of the reset field without moving the world."""
        return self._make_start(self._start_params)

    def reset(self, seed: int | None = None) -> None:
        """Restore the stored start. An explicit seed regenerates a seeded start under this rule."""
        if seed is not None:
            params = self.params.replace(seed=seed)
            field = self._make_start(params)
            self.params = self._start_params = params
        else:
            field = self.copy_start()
        self._state = field
        self._generation = self._start_generation

    def set_start(
        self, state: NDArray[np.generic] | None = None, generation: int | None = None
    ) -> None:
        """Remember the current field and clock, or an explicit pair, without moving the world."""
        if (state is None) != (generation is None):
            raise ValueError("supply both start field and generation, or neither")
        clock = self.generation if generation is None else operator.index(generation)
        if not 0 <= clock <= 2_147_483_647:
            raise ValueError("invalid start generation")
        field = np.array(self._state if state is None else state, dtype=np.float64, copy=True)
        if field.shape != self.params.shape:
            raise ValueError("start shape must match the world")
        self.params = self._start_params = self.params.replace(init="array")
        self._initial = field
        self._start_generation = clock

    def set_state(
        self, state: NDArray[np.generic], generation: int = 0, *, keep_start: bool = False
    ) -> None:
        """Replace the state (all channels) and set the generation
        (spec/README.md "A world's state and its start"). The state also becomes the start
        ``reset()`` returns to (``init`` ``array``), unless ``keep_start``: then the start
        stays as it was, and no copy of the state is kept for it."""
        p = self.params
        field = np.array(state, dtype=np.float64)
        if field.shape != p.shape:
            raise ValueError(f"state shape {field.shape} does not match {p.shape}")
        generation = operator.index(generation)
        if not keep_start:
            self.set_start(field, 0)
        self._state = field
        self._generation = generation

    def step(self, n: int = 1) -> None:
        for _ in range(n):
            self._step_once()
        self._generation += n

    def preview_step(self, interaction: int = 0) -> LeniaDiagnostics:
        """Inspect the next update without committing it or changing either clock."""
        if type(interaction) is not int or not 0 <= interaction < len(self.rule.interactions):
            raise ValueError("invalid interaction index")
        result = self._step_once(diagnose=True, interaction=interaction)
        assert result is not None
        return result

    def step_diagnostics(self, interaction: int = 0) -> LeniaDiagnostics:
        """Advance one generation and return isolated read-only snapshots of the update."""
        result = self.preview_step(interaction)
        self._state = result.next_state.copy()
        self._generation += 1
        return result

    def _step_once(self, diagnose: bool = False, interaction: int = 0) -> LeniaDiagnostics | None:
        raise NotImplementedError

    def _diagnostics(
        self,
        potential: Plane,
        growth: Plane,
        result: Plane,
        velocity_x: Plane | None = None,
        velocity_y: Plane | None = None,
        *,
        interaction: int = 0,
        response: Plane | None = None,
        contribution: Plane | None = None,
        kernel: Plane | None = None,
    ) -> LeniaDiagnostics:
        p = self.params
        row = self.rule.interactions[interaction]
        if kernel is None:
            kernel = _sample_kernel(
                (p.width, p.height), p.radius, row.kernel_id, row.weights, row.radius_scale
            )
        state = self._state.copy()
        change = result - state
        for field in (
            state,
            kernel,
            potential,
            growth,
            change,
            result,
            velocity_x,
            velocity_y,
            response,
            contribution,
        ):
            if field is not None:
                field.setflags(write=False)
        return LeniaDiagnostics(
            self.generation,
            state,
            kernel,
            potential,
            growth,
            change,
            result,
            velocity_x,
            velocity_y,
            result if velocity_x is not None else None,
            interaction,
            response if response is not None else growth,
            contribution,
        )

    def growth_response(self, potential: Plane, interaction: int = 0) -> Plane:
        """Evaluate the selected growth curve for arbitrary potential values."""
        if type(interaction) is not int or not 0 <= interaction < len(self.rule.interactions):
            raise ValueError("invalid interaction index")
        return self._growth(potential, self.rule.interactions[interaction])

    def _potential(self) -> NDArray[np.float64]:
        return fft_convolve(self._state, self._kfft)

    def _potentials(self) -> Iterator[tuple[LeniaInteraction, Plane, bool]]:
        """Convolve in rule order. Only immutable spectra can be shared across worlds.

        Each active source is transformed once. Reuse a single product buffer and
        release the source at its last consumer. A single-use spectrum is itself
        the product buffer. All scratch is private to this update.
        """
        edges = self.rule.interactions
        potentials: dict[int, Plane] = {}
        sources: dict[int, NDArray[np.complex128]] = {}
        scratch = None
        for i, (edge, kernel) in enumerate(zip(edges, self._spectra, strict=True)):
            src = edge.source
            key = self._last_kernel[i]
            final = key == i
            if key in potentials:
                yield edge, potentials.pop(key) if final else potentials[key], final
                continue
            if src not in sources:
                sources[src] = np.fft.rfft2(self.channel(src))
            if self._last_source[i] == i:
                product = sources.pop(src)
                product *= kernel
            else:
                if scratch is None:
                    scratch = np.empty_like(sources[src])
                np.multiply(sources[src], kernel, out=scratch)
                product = scratch
            potential = np.fft.irfft2(product, s=self._state.shape[-2:])
            if not final:
                potentials[key] = potential
            yield edge, potential, final

    def _growth(
        self, potential: Plane, edge: LeniaInteraction | None = None, *, reuse: bool = False
    ) -> Plane:
        """Reuse an unobserved potential. Public calls and inspections retain their inputs."""
        p = self.params if edge is None else edge
        return _growth_response(p, potential, reuse=reuse)

    @property
    def state(self) -> NDArray[np.float64]:
        return self._state

    @property
    def generation(self) -> int:
        return self._generation

    def clear_rect(self, x0: int, y0: int, x1: int, y1: int) -> None:
        """spec/patterns.md "Clear": inclusive rectangle to this family's blank.

        Lenia's blank is 0.0. The generation is untouched, exactly like stamping. The C# port has
        carried this per family as ``ClearRect`` all along; the Python library had
        no equivalent at all, even though the spec lists Clear alongside Extract
        and Stamp as normative.
        """
        for i in range(self.channels):
            clear(self.channel(i), x0, y0, x1, y1, 0.0)

    def frame(self) -> NDArray[np.float64]:
        return self._state


def _growth_response(
    p: LeniaParams | LeniaRule | LeniaInteraction, potential: Plane, *, reuse: bool = False
) -> Plane:
    """Apply the same scalar growth law to whole planes and volumes."""
    # Keep a writable array even for a single, zero-dimensional sample.
    out: Plane = np.asarray(np.subtract(potential, p.mu, out=potential if reuse else None))
    if p.growth_id == 3:
        np.abs(out, out=out)
        return np.where(out <= p.sigma, 1.0, -1.0)
    sigma = float(p.sigma)
    factor = 9.0 if p.growth_id == 1 else 2.0
    denom = factor * (sigma * sigma) if p.growth_id == 1 else 2.0 * sigma * sigma
    with np.errstate(over="ignore", under="ignore"):
        if denom == 0.0 or not math.isfinite(denom):
            # A valid width can square to zero or infinity. Keep the peak at mu.
            out /= sigma
            denom = factor
        np.square(out, out=out)
        out /= denom
        if p.growth_id == 1:
            np.subtract(1.0, out, out=out)
            np.maximum(0.0, out, out=out)
            np.power(out, 4, out=out)
        else:
            np.negative(out, out=out)
            np.exp(out, out=out)
        out *= 2.0
        out -= 1.0
    return out


def _blobs(p: LeniaParams) -> NDArray[np.float64]:
    """Seeded gaussian bumps; wrapped distances; 3 draws per blob (cx, cy, amplitude)."""
    rng = Pcg32(p.seed)
    a = np.zeros((p.height, p.width), dtype=np.float64)
    ys = np.arange(p.height, dtype=np.float64)[:, None]
    xs = np.arange(p.width, dtype=np.float64)[None, :]
    rb = max(p.radius / 2.0, 1.0)
    for _ in range(p.blobs):
        cx = rng.next_u32() % p.width
        cy = rng.next_u32() % p.height
        amp = 0.5 + 0.5 * (rng.next_u32() / 4294967296.0)
        dy = np.minimum(np.abs(ys - cy), p.height - np.abs(ys - cy))
        dx = np.minimum(np.abs(xs - cx), p.width - np.abs(xs - cx))
        a += amp * np.exp(-(dx * dx + dy * dy) / (2.0 * rb * rb))
    result: NDArray[np.float64] = np.clip(a, 0.0, 1.0)
    return result


def make_lenia_params(
    cls: type[LeniaParams],
    size: tuple[int, int],
    init: str | NDArray[np.float64],
    **kwargs: object,
) -> tuple[LeniaParams, NDArray[np.float64] | None]:
    """Shared constructor plumbing: array-init detection + params assembly."""
    width, height = size
    initial: NDArray[np.float64] | None = None
    init_name = "array" if isinstance(init, np.ndarray) else init
    params = cls(width=width, height=height, init=init_name, **kwargs)  # type: ignore[arg-type]
    if isinstance(init, np.ndarray):
        if init.shape != params.shape:
            raise ValueError(f"init array shape {init.shape} does not match {params.shape}")
        if params.edges:
            LeniaRule.from_params(params)._validate_size(size)
        initial = init.astype(np.float64, order="C")
    return params, initial
