"""Classic Lenia rule metadata, independent of grid, seed and initial cells."""

from __future__ import annotations

import dataclasses
import math
import re
from collections.abc import Mapping, Sequence
from functools import cached_property
from typing import TYPE_CHECKING, Any, Self

import numpy as np

from heaton_life.core.params import Params

if TYPE_CHECKING:
    from heaton_life.lenia.base import LeniaParams

MAX_RINGS = 64
MAX_CHANNELS = 8
MAX_INTERACTIONS = 64
_MAX_WORLD_BYTES = 1024**3
_PROFILE = ("mu", "sigma", "weights", "kernel_id", "growth_id", "ring_text")


def _finite(value: object, field: str) -> float:
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        try:
            if math.isfinite(value):
                return float(value)
        except OverflowError:
            pass
    raise ValueError(f"{field} must be a finite number")


def _weight(token: str) -> float:
    token = token.strip()
    if re.fullmatch(r"[0-9]+/[0-9]+", token):
        n, d = map(int, token.split("/"))
        if d and max(n, d) <= 2_147_483_647:
            return n / d
    elif re.fullmatch(r"[0-9]+(?:\.[0-9]*)?|\.[0-9]+", token):
        return float(token)
    raise ValueError("b requires nonnegative decimals or fractions with positive denominators")


@dataclasses.dataclass(frozen=True)
class LeniaInteraction(Params):
    """One source-to-destination contribution. Channel indices start at zero."""

    source: int = 0
    destination: int = 0
    radius_scale: float = 1.0
    strength: float = 1.0
    mu: float = 0.15
    sigma: float = 0.017
    weights: tuple[float, ...] = (1.0,)
    kernel_id: int = 2
    growth_id: int = 2
    ring_text: str | None = dataclasses.field(default=None, kw_only=True, compare=False)

    def __post_init__(self) -> None:
        for index in (self.source, self.destination):
            if type(index) is not int or not 0 <= index < MAX_CHANNELS:
                raise ValueError("invalid Lenia interaction channel")
        if _finite(self.radius_scale, "radius_scale") <= 0:
            raise ValueError("radius_scale must be positive")
        if _finite(self.strength, "strength") < 0:
            raise ValueError("strength must be nonnegative")
        if type(self.kernel_id) is not int or not 1 <= self.kernel_id <= 4:
            raise ValueError("kernel_id (kn) must be 1, 2, 3 or 4")
        if type(self.growth_id) is not int or not 1 <= self.growth_id <= 3:
            raise ValueError("growth_id (gn) must be 1, 2 or 3")
        _finite(self.mu, "mu (m)")
        if _finite(self.sigma, "sigma (s)") <= 0:
            raise ValueError("sigma (s) must be positive")
        if not isinstance(self.weights, (tuple, list)) or not 1 <= len(self.weights) <= MAX_RINGS:
            raise ValueError(f"weights (b) must contain 1 to {MAX_RINGS} rings")
        values = tuple(_finite(value, "weight (b)") for value in self.weights)
        if min(values) < 0 or max(values) == 0:
            raise ValueError("weights (b) must be nonnegative with a positive band")
        object.__setattr__(self, "weights", values)
        if self.ring_text is not None and LeniaRule.parse_weights(self.ring_text) != values:
            raise ValueError("band text must match the numeric weights")

    def replace(self, **changes: Any) -> Self:
        if "weights" in changes and changes["weights"] != self.weights:
            changes.setdefault("ring_text", None)
        return super().replace(**changes)

    @property
    def weight_text(self) -> str:
        if self.ring_text is not None:
            return self.ring_text
        return ",".join(np.format_float_positional(w, trim="-") if w else "0" for w in self.weights)

    def to_metadata(self) -> dict[str, object]:
        row = self.to_dict()
        del row["ring_text"]
        row["weights"] = self.weight_text
        return row

    @classmethod
    def from_metadata(cls, data: object) -> LeniaInteraction:
        keys = {
            "source",
            "destination",
            "radius_scale",
            "strength",
            "mu",
            "sigma",
            "weights",
            "kernel_id",
            "growth_id",
        }
        if (
            not isinstance(data, dict)
            or data.keys() != keys
            or not isinstance(data["weights"], str)
        ):
            raise ValueError("expected one complete Lenia interaction")
        text = data["weights"]
        return cls.from_dict({**data, "weights": LeniaRule.parse_weights(text), "ring_text": text})


@dataclasses.dataclass(frozen=True)
class _RuleParams(Params):
    """Source spellings are optional and independent of numeric rule equality."""

    channels: int = dataclasses.field(default=1, kw_only=True, metadata={"hidden": True})
    # Empty only for legacy scalar profiles. Public rule.interactions always has at least one row.
    edges: tuple[LeniaInteraction, ...] = dataclasses.field(
        default=(), kw_only=True, metadata={"hidden": True}
    )
    time_steps: float | None = dataclasses.field(
        default=None, kw_only=True, compare=False, metadata={"hidden": True}
    )
    ring_text: str | None = dataclasses.field(
        default=None, kw_only=True, compare=False, metadata={"hidden": True}
    )

    def replace(self, **changes: Any) -> Self:
        if self.edges and "edges" not in changes:
            edits = {key: changes[key] for key in _PROFILE if key in changes}
            if edits:
                # Scalar editors address the first row. Growth selection is global.
                rows = list(self.edges)
                rows[0] = rows[0].replace(**edits)
                if "growth_id" in edits:
                    rows[1:] = [row.replace(growth_id=edits["growth_id"]) for row in rows[1:]]
                changes["edges"] = tuple(rows)
        for key, origin in (("dt", "time_steps"), ("weights", "ring_text")):
            if key in changes and changes[key] != getattr(self, key):
                changes.setdefault(origin, None)
        return super().replace(**changes)

    def to_dict(self) -> dict[str, Any]:
        values = super().to_dict()
        for key in ("time_steps", "ring_text"):
            if values[key] is None:
                del values[key]
        if self.edges:
            values["edges"] = [row.to_dict() for row in self.edges]
        else:
            del values["edges"], values["channels"]
        return values

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        if "edges" in data:
            rows = data["edges"]
            if not isinstance(rows, (tuple, list)) or not 1 <= len(rows) <= MAX_INTERACTIONS:
                raise ValueError("expected 1 to 64 interactions")
            if not all(isinstance(row, Mapping) for row in rows):
                raise ValueError("expected Lenia interactions")
            data = {**data, "edges": tuple(LeniaInteraction.from_dict(row) for row in rows)}
        return super().from_dict(data)


@dataclasses.dataclass(frozen=True)
class LeniaRule(_RuleParams):
    """One Classic rule. Chan's kernel and growth IDs start at 1.

    Select the kernel and growth independently, with ordered ring weights.
    """

    radius: int = 13
    mu: float = 0.15
    sigma: float = 0.017
    dt: float = 0.1
    weights: tuple[float, ...] = (1.0,)
    kernel_id: int = 2
    growth_id: int = 2

    def __post_init__(self) -> None:
        if type(self.radius) is not int or not 2 <= self.radius <= 2_147_483_647:
            raise ValueError("radius (R) must be a 32-bit integer of at least 2")
        if _finite(self.dt, "dt") <= 0:
            raise ValueError("dt must be positive")
        if self.time_steps is None and not math.isfinite(1 / self.dt):
            raise ValueError("dt must have a finite reciprocal")
        if self.time_steps is not None:
            steps = _finite(self.time_steps, "T")
            if steps <= 0 or 1 / steps != self.dt:
                raise ValueError("T must be positive and exactly reproduce dt")
        if type(self.channels) is not int or not 1 <= self.channels <= MAX_CHANNELS:
            raise ValueError(f"channels must be in 1..{MAX_CHANNELS}")
        if not isinstance(self.edges, (tuple, list)) or len(self.edges) > MAX_INTERACTIONS:
            raise ValueError("expected at most 64 interactions")
        if not self.edges:
            object.__setattr__(self, "edges", ())
            if self.channels != 1:
                raise ValueError("multichannel rules need interactions")
            if self.kernel_id == 4:
                raise ValueError("kernel_id (kn) must be 1, 2 or 3 for simple rules")
            object.__setattr__(self, "weights", self.interactions[0].weights)
            return
        rows = tuple(self.edges)
        totals = [0.0] * self.channels
        for edge in rows:
            if not isinstance(edge, LeniaInteraction):
                raise TypeError("expected a Lenia interaction")
            if max(edge.source, edge.destination) >= self.channels:
                raise ValueError("interaction refers to an unknown channel")
            if edge.growth_id != rows[0].growth_id:
                raise ValueError("all interactions require the same growth_id")
            totals[edge.destination] += edge.strength
        if not all(math.isfinite(t) and math.isfinite(self.dt * t) for t in totals):
            raise ValueError("incoming strength or growth increment exceeds available precision")
        first = rows[0]
        for key in _PROFILE:
            object.__setattr__(self, key, getattr(first, key))
        if (
            self.channels == len(rows) == 1
            and first.strength == first.radius_scale == 1
            and first.kernel_id <= 3
        ):
            rows = ()
        object.__setattr__(self, "edges", rows)

    @classmethod
    def network(
        cls,
        radius: int,
        dt: float,
        channels: int,
        interactions: Sequence[LeniaInteraction],
        *,
        time_steps: float | None = None,
    ) -> LeniaRule:
        """Build an ordered Classic rule with shared radius, dt and growth selector."""
        if (
            not isinstance(interactions, (tuple, list))
            or not 1 <= len(interactions) <= MAX_INTERACTIONS
        ):
            raise ValueError("expected 1 to 64 interactions")
        return cls(
            radius=radius,
            dt=dt,
            channels=channels,
            edges=tuple(interactions),
            time_steps=time_steps,
        )

    @property
    def is_simple(self) -> bool:
        """True for profiles representable in version 1 of the native format."""
        return not self.edges

    @cached_property
    def interactions(self) -> tuple[LeniaInteraction, ...]:
        """All ordered contributions, including the implicit one of a simple rule."""
        if self.edges:
            return self.edges
        return (
            LeniaInteraction(
                mu=self.mu,
                sigma=self.sigma,
                weights=self.weights,
                kernel_id=self.kernel_id,
                growth_id=self.growth_id,
                ring_text=self.ring_text,
            ),
        )

    def with_interaction(self, index: int, edge: LeniaInteraction) -> LeniaRule:
        """Return a rule with one interaction replaced, preserving all other rows."""
        if type(index) is not int or not 0 <= index < len(self.interactions):
            raise ValueError("invalid interaction index")
        rows = list(self.interactions)
        rows[index] = edge
        return self.network(self.radius, self.dt, self.channels, rows, time_steps=self.time_steps)

    def estimate_bytes(self, size: tuple[int, int], *, diagnostics: bool = False) -> int:
        """Estimate world, FFT and temporary storage before creating a world."""
        if any(type(n) is not int or n <= 0 for n in size) or len(size) != 2:
            raise ValueError("expected positive width and height")
        planes = 2 * len(self.interactions) + 6 * self.channels + 8
        if diagnostics:
            planes += 4 * self.channels + 4
        return 8 * size[0] * size[1] * planes

    def _validate_size(self, size: tuple[int, int]) -> None:
        if self.estimate_bytes(size) > _MAX_WORLD_BYTES and not self.is_simple:
            raise ValueError("expanded Lenia working set exceeds 1 GiB")
        if size[0] * size[1] > 2_147_483_647:
            raise ValueError("Lenia field exceeds the supported cell count")
        for edge in self.interactions:
            if 2 * self.radius * max(1.0, edge.radius_scale) + 1 > min(size):
                raise ValueError(f"radius {self.radius} does not fit {size}")

    @staticmethod
    def parse_weights(text: str) -> tuple[float, ...]:
        """Parse the shared decimal and fraction syntax for b and native rules."""
        if not isinstance(text, str) or text.count(",") >= MAX_RINGS:
            raise ValueError(f"b must be a string of up to {MAX_RINGS} weights")
        values = tuple(_weight(s) for s in text.split(","))
        if not all(math.isfinite(v) for v in values) or not any(values):
            raise ValueError("weights (b) must be finite with a positive band")
        return values

    @property
    def weight_text(self) -> str:
        """Ordered bands, keeping their exact spelling when available."""
        return self.interactions[0].weight_text

    def to_metadata(self) -> dict[str, object]:
        """Versioned native rule metadata (spec/lenia-catalog.md)."""
        if self.is_simple:
            result: dict[str, object] = {
                "version": 1,
                "radius": self.radius,
                "mu": self.mu,
                "sigma": self.sigma,
                "weights": self.weight_text,
                "kernel_id": self.kernel_id,
                "growth_id": self.growth_id,
            }
        else:
            result = {
                "version": 2,
                "radius": self.radius,
                "channels": self.channels,
                "interactions": [edge.to_metadata() for edge in self.interactions],
            }
        if self.time_steps is not None:
            result["T"] = self.time_steps
        else:
            result["dt"] = self.dt
        return result

    @classmethod
    def from_metadata(cls, data: Mapping[str, object]) -> LeniaRule:
        """Read native rules, including pre-catalog scalar settings without a version."""
        common = {"radius", "mu", "sigma"}
        if not isinstance(data, Mapping):
            raise TypeError("expected a Classic Lenia rule")
        if set(data) == common | {"dt"}:
            return cls.from_dict(data)
        if type(data.get("version")) is not int or data.get("version") not in (1, 2):
            raise ValueError("unsupported Classic Lenia rule version")
        expanded = data["version"] == 2
        keys = (
            {"version", "radius", "channels", "interactions"}
            if expanded
            else common | {"version", "weights", "kernel_id", "growth_id"}
        )
        if set(data) - keys not in ({"T"}, {"dt"}) or not keys <= data.keys():
            raise ValueError("Classic Lenia requires a complete rule and exactly one of T or dt")
        values = dict(data)
        del values["version"]
        if "T" in values:
            steps = _finite(values.pop("T"), "T")
            if steps <= 0:
                raise ValueError("T must be positive")
            values["time_steps"] = data["T"] if expanded else steps
            values["dt"] = 1 / steps
        if expanded:
            rows = values.pop("interactions")
            if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_INTERACTIONS:
                raise ValueError("expected 1 to 64 interactions")
            values["edges"] = tuple(LeniaInteraction.from_metadata(row) for row in rows)
            rule = cls(**values)  # type: ignore[arg-type]
            if rule.is_simple:
                raise ValueError("simple profiles require version 1")
            return rule
        text = values["weights"]
        if not isinstance(text, str):
            raise TypeError("expected a string of Classic Lenia weights")
        values["weights"] = cls.parse_weights(text)
        values["ring_text"] = text
        return cls.from_dict(values)

    @property
    def is_supported(self) -> bool:
        """All validated Classic profiles can run, subject to sampling on the target grid."""
        return True

    @classmethod
    def from_params(cls, params: LeniaParams) -> LeniaRule:
        """The rule of an existing Classic world."""
        return cls(
            params.radius,
            params.mu,
            params.sigma,
            params.dt,
            params.weights,
            params.kernel_id,
            params.growth_id,
            channels=params.channels,
            edges=params.edges,
            time_steps=params.time_steps,
            ring_text=params.ring_text,
        )

    def require_supported(self) -> None:
        """Check for unsupported functions or bands before allocating a world."""
        if not self.is_supported:
            raise ValueError(
                f"unsupported Classic Lenia rule: kn={self.kernel_id}, gn={self.growth_id}, "
                f"{len(self.weights)} ring(s)."
            )

    def to_params(self, *, size: tuple[int, int] = (128, 128)) -> LeniaParams:
        """Keep all rule fields when adding a grid and the default seeding settings."""
        from heaton_life.lenia.base import LeniaParams

        self.require_supported()
        self._validate_size(size)
        return LeniaParams(
            width=size[0],
            height=size[1],
            channels=self.channels,
            edges=self.edges,
            radius=self.radius,
            mu=self.mu,
            sigma=self.sigma,
            dt=self.dt,
            weights=self.weights,
            kernel_id=self.kernel_id,
            growth_id=self.growth_id,
            time_steps=self.time_steps,
            ring_text=self.ring_text,
        )
