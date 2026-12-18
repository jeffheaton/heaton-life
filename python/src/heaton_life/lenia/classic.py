"""Classic Lenia (Chan 2018): additive growth with clipping."""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Sequence
from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import ArrayLike, NDArray

from heaton_life.lenia.base import LeniaBase, LeniaParams, make_lenia_params
from heaton_life.lenia.diagnostics import LeniaDiagnostics
from heaton_life.lenia.rule import LeniaInteraction, LeniaRule, _finite

if TYPE_CHECKING:
    from heaton_life.lenia.catalog import LeniaSpecimen


@dataclasses.dataclass(frozen=True)
class LeniaSource:
    """Origin of a Classic experiment. A catalog lookup is optional."""

    id: str
    code: str
    name: str
    cname: str
    width: int
    height: int
    revision: str | None = None


@dataclasses.dataclass(frozen=True)
class LeniaSnapshot:
    """An exact Classic checkpoint. Fields are planar, row-major little-endian float64."""

    width: int
    height: int
    generation: int
    rule: LeniaRule
    state: bytes = dataclasses.field(repr=False)
    start: bytes = dataclasses.field(repr=False)
    source: LeniaSpecimen | None = None
    start_generation: int = 0
    seed: int = 0
    source_metadata: LeniaSource | None = None


class ClassicLenia(LeniaBase):
    """Ordered Classic interactions sampled together, then clipped per destination."""

    _custom_profile = True
    # Export metadata only, never consulted for simulation or reset.
    _chan_source: LeniaSpecimen | None = None
    _origin: LeniaSource | None = None

    def __init__(
        self,
        *,
        size: tuple[int, int] = (128, 128),
        radius: int = 13,
        channels: int = 1,
        edges: tuple[LeniaInteraction, ...] = (),
        mu: float = 0.15,
        sigma: float = 0.017,
        dt: float = 0.1,
        weights: tuple[float, ...] = (1.0,),
        kernel_id: int = 2,
        growth_id: int = 2,
        time_steps: float | None = None,
        ring_text: str | None = None,
        init: str | NDArray[np.float64] = "blobs",
        blobs: int = 40,
        density: float = 0.5,
        seed: int = 0,
    ) -> None:
        params, initial = make_lenia_params(
            LeniaParams,
            size,
            init,
            radius=radius,
            channels=channels,
            edges=edges,
            mu=mu,
            sigma=sigma,
            dt=dt,
            weights=weights,
            kernel_id=kernel_id,
            growth_id=growth_id,
            time_steps=time_steps,
            ring_text=ring_text,
            blobs=blobs,
            density=density,
            seed=seed,
        )
        super().__init__(params, initial)

    @classmethod
    def from_rule(
        cls,
        rule: LeniaRule,
        *,
        size: tuple[int, int] = (128, 128),
        init: str | NDArray[np.float64] = "blobs",
        blobs: int = 40,
        density: float = 0.5,
        seed: int = 0,
    ) -> ClassicLenia:
        """Build a supported rule with a supplied start or the usual Classic seeding options."""
        p = rule.to_params(size=size)
        return cls(
            size=size,
            radius=p.radius,
            channels=p.channels,
            edges=p.edges,
            mu=p.mu,
            sigma=p.sigma,
            dt=p.dt,
            weights=p.weights,
            kernel_id=p.kernel_id,
            growth_id=p.growth_id,
            time_steps=p.time_steps,
            ring_text=p.ring_text,
            init=init,
            blobs=blobs,
            density=density,
            seed=seed,
        )

    @classmethod
    def from_params(cls, params: LeniaParams) -> ClassicLenia:
        if params.init == "array":
            raise ValueError("params with init='array' need the array: ClassicLenia(init=...)")
        return cls(
            size=(params.width, params.height),
            radius=params.radius,
            channels=params.channels,
            edges=params.edges,
            mu=params.mu,
            sigma=params.sigma,
            dt=params.dt,
            weights=params.weights,
            kernel_id=params.kernel_id,
            growth_id=params.growth_id,
            time_steps=params.time_steps,
            ring_text=params.ring_text,
            init=params.init,
            blobs=params.blobs,
            density=params.density,
            seed=params.seed,
        )

    @property
    def source(self) -> LeniaSpecimen | None:
        """Original catalog specimen for display and export. The current rule is authoritative."""
        if self._chan_source is not None:
            return self._chan_source
        # Resolve imported origins only on request. Loading, stepping and
        # exchanging portable experiments need no catalog installation.
        origin = self._origin
        if origin is None or not origin.id.startswith("chan-"):
            return None
        from heaton_life.lenia.catalog import LeniaCatalog

        try:
            catalog = LeniaCatalog.builtin()
            if origin.revision is not None and origin.revision != catalog.revision:
                return None
            return catalog.get(origin.id)
        except (KeyError, OSError, ValueError):
            return None

    @property
    def source_metadata(self) -> LeniaSource | None:
        """Portable source labels survive even if the original catalog is unavailable."""
        if self._origin is not None:
            return self._origin
        source = self.source
        if source is None:
            return None
        from heaton_life.lenia.catalog import LeniaCatalog

        return LeniaSource(
            source.id or "",
            source.code,
            source.name,
            source.cname,
            source.width,
            source.height,
            LeniaCatalog.builtin().revision
            if source.id and source.id.startswith("chan-")
            else None,
        )

    def source_crop(self) -> tuple[int, int, int, int] | None:
        """The original centered rectangle if it contains all activity, else the full field (None)."""
        source = self.source_metadata
        if source is None:
            return None
        h, w = self.state.shape[-2:]
        left, top = (w - source.width) // 2, (h - source.height) // 2
        if left < 0 or top < 0:
            return None
        region = self.state[..., top : top + source.height, left : left + source.width]
        if np.count_nonzero(region) != np.count_nonzero(self.state):
            return None
        return left, top, source.width, source.height

    def with_rule(self, rule: LeniaRule) -> ClassicLenia:
        """Fork a world and apply the same transaction used for in-place edits."""
        result = copy.copy(self)
        result.reconfigure(rule)
        result._state = self.state.copy()
        # Like a restored checkpoint, a detached fork has a frozen array start.
        if self._initial is None:
            result.set_start(self.copy_start(), self.start_generation)
        return result

    def snapshot(self) -> LeniaSnapshot:
        """Capture the exact live field and reset point without stepping or mutating either."""
        return LeniaSnapshot(
            self.params.width,
            self.params.height,
            self.generation,
            self.rule,
            self.state.astype("<f8", copy=False).tobytes(),
            self.copy_start().astype("<f8", copy=False).tobytes(),
            self.source,
            self.start_generation,
            self.params.seed,
            self.source_metadata,
        )

    @classmethod
    def restore(cls, snapshot: LeniaSnapshot) -> ClassicLenia:
        """Reopen a native checkpoint using its own rule, independently of the catalog."""
        width, height = snapshot.width, snapshot.height
        if any(type(n) is not int or n < 1 for n in (width, height)):
            raise ValueError("invalid Classic Lenia snapshot dimensions")
        for generation in (snapshot.generation, snapshot.start_generation):
            if type(generation) is not int or not 0 <= generation <= 2_147_483_647:
                raise ValueError("invalid Classic Lenia snapshot generation")
        if type(snapshot.seed) is not int or not 0 <= snapshot.seed <= 0xFFFFFFFF:
            raise ValueError("invalid Classic Lenia snapshot seed")

        params = snapshot.rule.to_params(size=(width, height))

        def plane(data: bytes) -> NDArray[np.float64]:
            if len(data) != 8 * width * height * params.channels:
                raise ValueError("invalid Classic Lenia snapshot length")
            array: NDArray[np.float64] = np.frombuffer(data, dtype="<f8").reshape(params.shape)
            if not np.all((0 <= array) & (array <= 1)):
                raise ValueError("invalid Classic Lenia snapshot cells")
            return array

        start, state = plane(snapshot.start), plane(snapshot.state)
        world = cls.from_rule(snapshot.rule, size=(width, height), init=start, seed=snapshot.seed)
        world._start_generation = snapshot.start_generation
        world.set_state(state, snapshot.generation, keep_start=True)
        world._chan_source = snapshot.source
        world._origin = snapshot.source_metadata
        return world

    def frame(self, channel: int = 0) -> NDArray[np.float64]:
        """The selected channel in [y, x] order. Defaults to the first channel."""
        return self.channel(channel)

    def composite(self, scales: Sequence[float] | None = None) -> NDArray[np.uint8]:
        """Compose channels additively into RGB8. Each scale is the value at full intensity."""
        return self.composite_rgb(self._state, scales)

    @staticmethod
    def composite_rgb(field: ArrayLike, scales: Sequence[float] | None = None) -> NDArray[np.uint8]:
        """Apply the world palette directly to a [y,x] or [channel,y,x] array."""
        data = np.asarray(field, dtype=np.float64)
        if data.ndim == 2:
            data = data[None, :, :]
        if (
            data.ndim != 3
            or not 1 <= data.shape[0] <= 8
            or not data.size
            or not np.isfinite(data).all()
        ):
            raise ValueError("expected 1 to 8 nonempty, finite channel fields")
        channels, height, width = data.shape
        if scales is None:
            scales = (1.0,) * channels
        if len(scales) != channels:
            raise ValueError("expected one scale per channel")
        colors = (
            (1, 0, 0),
            (0, 1, 0),
            (0, 0, 1),
            (1, 1, 0),
            (1, 0, 1),
            (0, 1, 1),
            (1, 1, 1),
            (1, 0.5, 0),
        )
        rgb = np.zeros((height, width, 3), dtype=np.float64)
        for index, value in enumerate(scales):
            scale = _finite(value, "display scale")
            if scale <= 0:
                raise ValueError("expected a positive display scale")
            color = (1, 1, 1) if channels == 1 else colors[index]
            with np.errstate(over="ignore"):
                intensity = np.clip(data[index] / scale, 0.0, 1.0)
            for component, weight in enumerate(color):
                if weight:
                    rgb[:, :, component] += intensity * weight
        return (np.clip(rgb, 0, 1) * 255.0 + 0.5).astype(np.uint8)

    def _step_once(self, diagnose: bool = False, interaction: int = 0) -> LeniaDiagnostics | None:
        """All interactions use the old field, including a one-edge Classic rule."""
        rule = self.rule
        shape = (rule.channels, self.params.height, self.params.width)
        increments = np.zeros(shape, dtype=np.float64)
        growth = np.zeros_like(increments) if diagnose else None
        totals = [0.0] * rule.channels
        for i, (edge, potential, final_use) in enumerate(self._potentials()):
            dst = edge.destination
            response = self._growth(potential, edge, reuse=final_use and not diagnose)
            # Preserve Chan's order, including dt before h and normalization after accumulation.
            delta = np.multiply(
                rule.dt * edge.strength, response, out=None if diagnose else response
            )
            increments[dst] += delta
            totals[dst] += edge.strength
            if growth is not None:
                growth[dst] += edge.strength * response
                if i == interaction:
                    selected_potential, selected_response, contribution = potential, response, delta
        for index, total in enumerate(totals):
            destination = increments[index]
            if total == 0:
                # A disconnected destination retains every bit, including signed zeros.
                np.copyto(destination, self.channel(index))
                continue
            if total != 1.0:
                destination /= total
                if growth is not None:
                    growth[index] /= total
            destination += self.channel(index)
            np.clip(destination, 0.0, 1.0, out=destination)
        result = increments.reshape(self._state.shape)
        if growth is not None:
            total = totals[rule.interactions[interaction].destination]
            if total:
                contribution /= total
            return self._diagnostics(
                selected_potential,
                growth.reshape(result.shape),
                result,
                interaction=interaction,
                response=selected_response,
                contribution=contribution,
            )
        self._state = result
        return None
