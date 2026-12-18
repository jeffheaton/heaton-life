"""Conformance-vector codecs: how each family's state maps to/from vector files,
and how a simulation is rebuilt from a vector's params.json.

This module is the Python side of the cross-language contract in ../../vectors/;
the .NET implementation mirrors it. Encodings are per-family and spec'd:

- lifelike:        PNG, pixel = state * 255                       (bit-exact)
- lifelike-history: PNG, pixel = raw state (0–6), a History rule  (bit-exact)
- ruletable:       PNG, pixel = raw state; rule_text for a rule file (bit-exact)
- lifelike-super:  PNG, pixel = raw state (0–25), a Super rule    (bit-exact)
- elementary:      PNG, 1 x width, pixel = tape * 255             (bit-exact)
- cyclic:          PNG, pixel = raw state                         (bit-exact)
- wireworld:       PNG, pixel = state * 85                        (bit-exact)
- generations:     PNG, pixel = raw state                         (bit-exact)
- mergelife:       RGB PNG, raw bytes                             (bit-exact)
- ltl:             PNG, pixel = raw state (0 to S − 1)            (bit-exact)
- grayscott:       .f64 raw little-endian float64, shape (2,H,W)  (epsilon)
- lenia-classic:   .f64, shape (H,W)                              (epsilon)
- lenia-asymptotic:.f64, shape (H,W)                              (epsilon)
- lenia-flow:      .f64, shape (H,W)                              (epsilon)

Float checkpoints carry their shape in the checkpoint entry; ε-tier cases carry
an "epsilon" in params.json (max absolute deviation for cross-language replay —
same-language replay is exact).
"""

from __future__ import annotations

import io
from collections.abc import Callable, Sequence
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from heaton_life.boids import Boids, BoidsParams
from heaton_life.ca import (
    Cyclic,
    CyclicParams,
    Elementary,
    ElementaryParams,
    Generations,
    GenerationsParams,
    LargerThanLife,
    LargerThanLifeParams,
    LifeLike,
    LifeLikeParams,
    MergeLife,
    MergeLifeParams,
    RuleTableCA,
    RuleTableParams,
    Wireworld,
    WireworldParams,
)
from heaton_life.ca.rulefile import parse_rule_file
from heaton_life.core.protocols import Simulation
from heaton_life.lenia import (
    AsymptoticLenia,
    ClassicLenia,
    FlowLenia,
    FlowLeniaParams,
    LeniaParams,
)
from heaton_life.rd import GrayScott, GrayScottParams

FloatArray = NDArray[np.float64]
StateArray = NDArray[Any]


class Codec(Protocol):
    ext: str

    def encode(self, state: StateArray) -> bytes: ...

    def decode(self, data: bytes, shape: Sequence[int] | None) -> StateArray: ...

    def build(self, params: dict[str, Any], initial: StateArray | None) -> Simulation: ...


def _png_bytes(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


class _Binary:
    """0/1 grids stored as 0/255 grayscale PNG."""

    ext = "png"

    def __init__(self, family: str) -> None:
        self.family = family

    def encode(self, state: StateArray) -> bytes:
        arr = np.atleast_2d(state) * np.uint8(255)
        return _png_bytes(Image.fromarray(arr, mode="L"))

    def decode(self, data: bytes, shape: Sequence[int] | None) -> StateArray:
        with Image.open(io.BytesIO(data)) as img:
            arr = (np.asarray(img.convert("L")) > 0).astype(np.uint8)
        return arr[0] if self.family == "elementary" else arr

    def build(self, params: dict[str, Any], initial: StateArray | None) -> Simulation:
        if self.family == "elementary":
            if initial is not None:
                p = ElementaryParams.from_dict(params)
                return Elementary(
                    p.rule, size=(p.width, p.height), init=initial, boundary=p.boundary
                )
            return Elementary.from_params(ElementaryParams.from_dict(params))
        if initial is not None:
            p2 = LifeLikeParams.from_dict(params)
            return LifeLike(
                p2.rule,
                size=(p2.width, p2.height),
                init=initial,
                boundary=p2.boundary,  # type: ignore[arg-type]
                shift=p2.shift,
                axis=p2.axis,  # type: ignore[arg-type]
            )
        return LifeLike.from_params(LifeLikeParams.from_dict(params))


class _Indexed:
    """Small-integer state grids stored as grayscale PNG (optionally scaled)."""

    ext = "png"

    def __init__(self, family: str, scale: int) -> None:
        self.family = family
        self.scale = scale

    def encode(self, state: StateArray) -> bytes:
        return _png_bytes(Image.fromarray(state * np.uint8(self.scale), mode="L"))

    def decode(self, data: bytes, shape: Sequence[int] | None) -> StateArray:
        with Image.open(io.BytesIO(data)) as img:
            arr = np.asarray(img.convert("L"))
        return (arr // self.scale).astype(np.uint8)

    def build(self, params: dict[str, Any], initial: StateArray | None) -> Simulation:
        if self.family == "generations":
            if initial is not None:
                g = GenerationsParams.from_dict(params)
                return Generations(
                    g.rule,
                    size=(g.width, g.height),
                    init=initial,
                    boundary=g.boundary,  # type: ignore[arg-type]
                    shift=g.shift,
                    axis=g.axis,  # type: ignore[arg-type]
                )
            return Generations.from_params(GenerationsParams.from_dict(params))
        if self.family == "wireworld":
            if initial is not None:
                p = WireworldParams.from_dict(params)
                return Wireworld(
                    size=(p.width, p.height),
                    init=initial,
                    boundary=p.boundary,  # type: ignore[arg-type]
                    shift=p.shift,
                    axis=p.axis,  # type: ignore[arg-type]
                )
            return Wireworld.from_params(WireworldParams.from_dict(params))
        if initial is not None:
            p2 = CyclicParams.from_dict(params)
            return Cyclic(
                p2.states,
                size=(p2.width, p2.height),
                threshold=p2.threshold,
                reach=p2.reach,
                neighborhood=p2.neighborhood,
                init=initial,
            )
        return Cyclic.from_params(CyclicParams.from_dict(params))


class _History:
    """Life-like grids under a History or Super rule (spec/history.md, spec/super.md): the
    states stored as the raw pixel values of a grayscale PNG. Params are lifelike's, every
    key written."""

    ext = "png"

    def encode(self, state: StateArray) -> bytes:
        return _png_bytes(Image.fromarray(np.asarray(state, dtype=np.uint8), mode="L"))

    def decode(self, data: bytes, shape: Sequence[int] | None) -> StateArray:
        with Image.open(io.BytesIO(data)) as img:
            return np.asarray(img.convert("L")).astype(np.uint8)

    def build(self, params: dict[str, Any], initial: StateArray | None) -> Simulation:
        p = LifeLikeParams.from_dict(params)
        if initial is not None:
            return LifeLike(
                p.rule,
                size=(p.width, p.height),
                init=initial,
                boundary=p.boundary,  # type: ignore[arg-type]
                shift=p.shift,
                axis=p.axis,  # type: ignore[arg-type]
            )
        return LifeLike.from_params(p)


class _Ltl:
    """Larger than Life grids (spec/ltl.md): states 0 to S − 1 stored as the raw pixel values
    of a grayscale PNG. Params are every key of LargerThanLifeParams."""

    ext = "png"

    def encode(self, state: StateArray) -> bytes:
        return _png_bytes(Image.fromarray(np.asarray(state, dtype=np.uint8), mode="L"))

    def decode(self, data: bytes, shape: Sequence[int] | None) -> StateArray:
        with Image.open(io.BytesIO(data)) as img:
            return np.asarray(img.convert("L")).astype(np.uint8)

    def build(self, params: dict[str, Any], initial: StateArray | None) -> Simulation:
        p = LargerThanLifeParams.from_dict(params)
        if initial is not None:
            return LargerThanLife(
                p.rule,
                size=(p.width, p.height),
                init=initial,
                boundary=p.boundary,  # type: ignore[arg-type]
                shift=p.shift,
                axis=p.axis,  # type: ignore[arg-type]
            )
        return LargerThanLife.from_params(p)


class _RuleTable:
    """Rule-table grids (spec/ruletable.md): states as the raw pixel values of a grayscale
    PNG. Params are the family's, every key written, and ``rule_text``, the rule file, for
    a rule outside the starter set."""

    ext = "png"

    def encode(self, state: StateArray) -> bytes:
        return _png_bytes(Image.fromarray(np.asarray(state, dtype=np.uint8), mode="L"))

    def decode(self, data: bytes, shape: Sequence[int] | None) -> StateArray:
        with Image.open(io.BytesIO(data)) as img:
            return np.asarray(img.convert("L")).astype(np.uint8)

    def build(self, params: dict[str, Any], initial: StateArray | None) -> Simulation:
        params = dict(params)
        text = params.pop("rule_text", None)
        rule = None if text is None else parse_rule_file(text)
        p = RuleTableParams.from_dict(params)
        if initial is not None:
            return RuleTableCA(
                p.rule if rule is None else rule,
                size=(p.width, p.height),
                init=initial,
                boundary=p.boundary,  # type: ignore[arg-type]
                shift=p.shift,
                axis=p.axis,  # type: ignore[arg-type]
            )
        return RuleTableCA.from_params(p, rule=rule)


class _Rgb:
    ext = "png"

    def encode(self, state: StateArray) -> bytes:
        return _png_bytes(Image.fromarray(state, mode="RGB"))

    def decode(self, data: bytes, shape: Sequence[int] | None) -> StateArray:
        with Image.open(io.BytesIO(data)) as img:
            return np.asarray(img.convert("RGB")).astype(np.uint8)

    def build(self, params: dict[str, Any], initial: StateArray | None) -> Simulation:
        # The vector JSON key stays "genome" (frozen cross-language format);
        # the API calls it the rule (spec/mergelife.md terminology).
        mapped = {("rule" if k == "genome" else k): v for k, v in params.items()}
        p = MergeLifeParams.from_dict(mapped)
        if initial is not None:
            return MergeLife(p.rule, size=(p.width, p.height), init=initial, seed=p.seed)
        return MergeLife.from_params(p)


class _Float64:
    """Float fields stored as raw little-endian float64; shape lives in the checkpoint."""

    ext = "f64"

    def __init__(
        self,
        build_fn: Callable[[dict[str, Any]], Simulation],
        array_type: type[ClassicLenia | AsymptoticLenia | FlowLenia] | None = None,
    ) -> None:
        self._build_fn = build_fn
        self._array_type = array_type

    def encode(self, state: StateArray) -> bytes:
        return np.ascontiguousarray(state, dtype="<f8").tobytes()

    def decode(self, data: bytes, shape: Sequence[int] | None) -> StateArray:
        if shape is None:
            raise ValueError("f64 checkpoints require a 'shape' entry")
        return np.frombuffer(data, dtype="<f8").reshape(tuple(shape)).copy()

    def build(self, params: dict[str, Any], initial: StateArray | None) -> Simulation:
        if initial is not None:
            if self._array_type is None or params.get("init") != "array":
                raise ValueError("explicit initial state expects a Lenia array vector")
            kwargs = params.copy()
            if self._array_type is not ClassicLenia:
                # Shared LeniaParams includes the Classic profile. The other constructors
                # take only the scalar rule, so check the profile before removing it.
                cls = FlowLeniaParams if self._array_type is FlowLenia else LeniaParams
                cls.from_dict(params).require_default_profile()
                for name in ("weights", "kernel_id", "growth_id"):
                    kwargs.pop(name, None)
            size = (kwargs.pop("width"), kwargs.pop("height"))
            kwargs["init"] = initial
            return self._array_type(size=size, **kwargs)
        return self._build_fn(params)


CODECS: dict[str, Codec] = {
    "lifelike": _Binary("lifelike"),
    "lifelike-history": _History(),
    "ruletable": _RuleTable(),
    "lifelike-super": _History(),
    "elementary": _Binary("elementary"),
    "cyclic": _Indexed("cyclic", scale=1),
    "wireworld": _Indexed("wireworld", scale=85),
    "generations": _Indexed("generations", scale=1),
    "mergelife": _Rgb(),
    "ltl": _Ltl(),
    "grayscott": _Float64(lambda p: GrayScott.from_params(GrayScottParams.from_dict(p))),
    "lenia-classic": _Float64(
        lambda p: ClassicLenia.from_params(LeniaParams.from_dict(p)), ClassicLenia
    ),
    "lenia-asymptotic": _Float64(
        lambda p: AsymptoticLenia.from_params(LeniaParams.from_dict(p)), AsymptoticLenia
    ),
    "lenia-flow": _Float64(
        lambda p: FlowLenia.from_params(FlowLeniaParams.from_dict(p)), FlowLenia
    ),
    "boids": _Float64(lambda p: Boids.from_params(BoidsParams.from_dict(p))),
}

# (tier, epsilon): epsilon is the max absolute deviation for cross-language replay.
TIERS: dict[str, tuple[str, float | None]] = {
    "lifelike": ("bit-exact", None),
    "lifelike-history": ("bit-exact", None),
    "ruletable": ("bit-exact", None),
    "lifelike-super": ("bit-exact", None),
    "elementary": ("bit-exact", None),
    "cyclic": ("bit-exact", None),
    "wireworld": ("bit-exact", None),
    "generations": ("bit-exact", None),
    "mergelife": ("bit-exact", None),
    "ltl": ("bit-exact", None),
    "grayscott": ("epsilon", 1e-9),
    "lenia-classic": ("epsilon", 1e-6),
    "lenia-asymptotic": ("epsilon", 1e-6),
    "lenia-flow": ("epsilon", 1e-6),
    "boids": ("epsilon", 1e-6),
}


def state_to_bytes(family: str, state: StateArray) -> bytes:
    return CODECS[family].encode(state)


def bytes_to_state(family: str, data: bytes, shape: Sequence[int] | None = None) -> StateArray:
    return CODECS[family].decode(data, shape)


def build_sim(family: str, params: dict[str, Any], initial: StateArray | None = None) -> Simulation:
    return CODECS[family].build(params, initial)
