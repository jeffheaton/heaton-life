"""Family registry: everything the playground knows about a simulation family.

Deliberately Qt-free so it can be tested headlessly. New families appear in the UI
by registering here — there is no per-family widget code.
"""

from __future__ import annotations

import dataclasses
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import cast

import numpy as np

from heaton_life.boids import Boids, BoidsParams
from heaton_life.ca import (
    Cyclic,
    CyclicParams,
    Elementary,
    ElementaryParams,
    MergeLife,
    MergeLifeParams,
    Wireworld,
    WireworldParams,
)
from heaton_life.ca.hashlife import LifeView
from heaton_life.ca.mergelife import parse_rule_error
from heaton_life.core import decimal_text
from heaton_life.core.params import Params
from heaton_life.core.protocols import Simulation
from heaton_life.core.topology import Axis, Boundary
from heaton_life.fractal import BurningShip, Julia, Mandelbrot, Newton
from heaton_life.lenia import (
    AsymptoticLenia,
    ClassicLenia,
    FlowLenia,
    FlowLeniaParams,
    LeniaBase,
    LeniaParams,
    LeniaRule,
)
from heaton_life.playground.fractal_sim import (
    BurningShipSimParams,
    FractalSim,
    JuliaSimParams,
    MandelbrotSimParams,
    NewtonSimParams,
    make_burning_ship,
    make_julia,
    make_mandelbrot,
    make_newton,
    zoom_paint,
)
from heaton_life.playground.hashlife_sim import (
    RLE_FILTER,
    SAVE_FILTER,
    HashLifeSim,
    HashLifeSimParams,
)
from heaton_life.playground.hashlife_sim import validate as _validate_hashlife
from heaton_life.playground.hashlife_sim import view_of as _hashlife_view_of
from heaton_life.playground.hashlife_sim import with_view as _hashlife_with_view
from heaton_life.playground.lifelike_sim import LifeLikeSim, LifeLikeSimParams
from heaton_life.playground.lifelike_sim import advise as _lifelike_advice
from heaton_life.playground.lifelike_sim import validate as _validate_lifelike
from heaton_life.rd import GRAY_SCOTT_PRESETS, GrayScott, GrayScottParams

# Paint buttons: 1 = left, 2 = right, 3 = modifier+left, 4/5 = wheel in/out.
# A paint fn may mutate in place (return None) or return the Simulation to adopt — a
# replacement (fractal zoom) or the same one with new params (HashLife navigation); the
# engine swaps it in and echoes its params to the form.
PaintFn = Callable[[Simulation, int, int, int], Simulation | None]


@dataclasses.dataclass(frozen=True)
class Redirect:
    """A family's advice that some params belong in another family: the engine offers it
    in place of building them, and the user chooses."""

    key: str
    """What the advice is about (a file): a go-ahead to build here anyway is kept by it."""
    family: str
    """The family to build in instead…"""
    changes: Mapping[str, object]
    """…with these of its params; the rest are its defaults."""
    required: bool
    """This family can't build them at all: it is the other family, or nothing."""
    title: str
    """The dialog's headline (macOS shows no window title on an alert)."""
    text: str
    """What was found, in a sentence or two."""
    detail: str
    """What the other family would do with it."""


@dataclasses.dataclass(frozen=True)
class Family:
    key: str
    label: str
    category: str
    params_cls: type[Params]
    build: Callable[[Params], Simulation]
    hot_fields: frozenset[str]
    """Params that can change without discarding the current state."""
    hot_apply: Callable[[Simulation, Params], Simulation]
    validate: Callable[[Params], tuple[str, str] | None]
    """Returns (field_name, message) for the first invalid field, or None."""
    default_cmap: str
    presets: dict[str, dict[str, object]]
    paint: PaintFn | None = None
    wheel_zoom: bool = False
    """Route wheel events (buttons 4/5) to paint; only navigation-style families want this."""
    reset_in_place: bool = False
    """Reset calls the sim's own reset() — HashLife restores its starting snapshot — instead
    of rebuilding from params, which would reload the pattern and refit the view."""
    creature_catalog: bool = False
    """Allow catalog starts and stamps in Classic Lenia."""
    pattern_files: bool = False
    """The sim saves its cells as a pattern file: enables Save pattern…"""
    save_filter: str = ""
    """…whose dialog offers these formats (Qt filter syntax)."""
    advise: Callable[[Params], Redirect | None] | None = None
    """Asked before each build: a Redirect for params another family should build (a
    pattern file too large for a Life-like grid), or None. May raise ValueError, as
    ``build`` may."""
    view_of: Callable[[Params], LifeView] | None = None
    """A live-view family (HashLife) keeps its view and frame size in its params: the
    canvas zooms and pans the view at once, previewing the last frame there until the
    engine renders anew, and sizes the frame to fill itself."""
    frame_size: Callable[[Params], tuple[int, int]] | None = None
    with_view: Callable[[Params, LifeView, tuple[int, int]], Params] | None = None
    """The params showing a view in frames of a (width, height)."""


FAMILIES: dict[str, Family] = {}


def register(family: Family) -> None:
    FAMILIES[family.key] = family


def _no_validate(_params: Params) -> tuple[str, str] | None:
    return None


def _no_hot(sim: Simulation, _params: Params) -> Simulation:
    return sim


# -- Life-like ---------------------------------------------------------------------------


def _hot_lifelike(sim: Simulation, params: Params) -> Simulation:
    assert isinstance(sim, LifeLikeSim) and isinstance(params, LifeLikeSimParams)
    sim.apply(params)
    return sim


def _advise_lifelike(params: Params) -> Redirect | None:
    """A pattern file that belongs in HashLife: too large for any grid, or just better
    off there (playground/lifelike_sim.py has the measuring)."""
    advice = _lifelike_advice(params)
    if advice is None:
        return None
    assert isinstance(params, LifeLikeSimParams)
    name = Path(params.pattern).name
    if advice.required:
        title = f"{name} is too large for Life-like"
        detail = "HashLife runs a pattern of any size, on a plane with no edges."
    else:
        title = f"{name} may be better in HashLife"
        detail = "HashLife has no edges, and opens the file as it was written."
    return Redirect(
        key=params.pattern,
        family="hashlife",
        changes={"pattern": params.pattern},
        required=advice.required,
        title=title,
        text=advice.reason,
        detail=detail,
    )


def _paint_binary(sim: Simulation, x: int, y: int, button: int) -> None:
    sim.state[y, x] = 0 if button == 2 else 1


register(
    Family(
        key="lifelike",
        label="Life-like",
        category="Cellular Automata",
        params_cls=LifeLikeSimParams,
        build=LifeLikeSim.build,
        hot_fields=frozenset({"rule", "boundary", "shift", "axis"}),
        hot_apply=_hot_lifelike,
        validate=_validate_lifelike,
        default_cmap="phosphor",
        presets={
            "Conway soup": {"rule": "B3/S23", "init": "soup", "density": 0.35},
            "HighLife": {"rule": "B36/S23", "init": "soup", "density": 0.4},
            "Seeds": {"rule": "B2/S", "init": "blob", "density": 0.15},
            "Day & Night": {"rule": "B3678/S34678", "init": "soup", "density": 0.5},
            "Maze": {"rule": "B3/S12345", "init": "blob", "density": 0.3},
            "Diamoeba": {"rule": "B35678/S5678", "init": "soup", "density": 0.48},
            # Patterns: any built-in name, or a file (Browse…). The gun's gliders leave by
            # a dead edge; around a torus they would come back and wreck it.
            "R-pentomino": {"rule": "B3/S23", "init": "pattern", "pattern": "R-pentomino"},
            "Gosper glider gun": {
                "rule": "B3/S23",
                "init": "pattern",
                "pattern": "Gosper glider gun",
                "boundary": "dead",
            },
        },
        paint=_paint_binary,
        pattern_files=True,
        save_filter=RLE_FILTER,
        advise=_advise_lifelike,
    )
)


# -- HashLife -----------------------------------------------------------------------------


def _hot_hashlife(sim: Simulation, params: Params) -> Simulation:
    assert isinstance(sim, HashLifeSim) and isinstance(params, HashLifeSimParams)
    sim.apply(params)
    return sim


def _paint_hashlife(sim: Simulation, x: int, y: int, button: int) -> Simulation | None:
    assert isinstance(sim, HashLifeSim)
    return sim if sim.paint(x, y, button) else None


def _hashlife_view(params: Params) -> LifeView:
    assert isinstance(params, HashLifeSimParams)
    return _hashlife_view_of(params)


def _hashlife_set_view(params: Params, view: LifeView, size: tuple[int, int]) -> Params:
    assert isinstance(params, HashLifeSimParams)
    return _hashlife_with_view(params, view, size)


def _hashlife_frame_size(params: Params) -> tuple[int, int]:
    assert isinstance(params, HashLifeSimParams)
    return params.width, params.height


def _hashlife_presets() -> dict[str, dict[str, object]]:
    presets: dict[str, dict[str, object]] = {
        # Every preset starts at one generation per step, so it plays in real time where
        # the engine keeps up; raise Step (2^k gens) to jump ahead.
        "Gosper glider gun": {"pattern": "Gosper glider gun", "step_exponent": 0},
        "R-pentomino": {"pattern": "R-pentomino", "step_exponent": 0},
        "Acorn": {"pattern": "Acorn", "step_exponent": 0},
        "Replicator (HighLife)": {"pattern": "Replicator (HighLife)", "step_exponent": 0},
    }
    # The giants, when tools/fetch_patterns.py's cache is where HEATON_LIFE_PATTERNS says,
    # with budgets they run well at in Python (python/DEVELOPMENT.md, "HashLife giants").
    cache = os.environ.get("HEATON_LIFE_PATTERNS")
    if cache:
        giants = (
            ("The Caterpillar (17c/45)", "caterpillar.mc", 4000),
            ("Annelid ((28,3)c/84)", "annelid.mc.gz", 8000),
        )
        for label, name, budget in giants:
            path = Path(cache) / name
            if path.is_file():
                presets[label] = {
                    "pattern": str(path),
                    "step_exponent": 0,
                    "max_memory_mb": budget,
                }
    return presets


register(
    Family(
        key="hashlife",
        label="HashLife",
        category="Cellular Automata",
        params_cls=HashLifeSimParams,
        build=HashLifeSim.build,
        hot_fields=frozenset(f.name for f in dataclasses.fields(HashLifeSimParams)) - {"pattern"},
        hot_apply=_hot_hashlife,
        validate=_validate_hashlife,
        default_cmap="phosphor",
        presets=_hashlife_presets(),
        paint=_paint_hashlife,
        wheel_zoom=True,
        reset_in_place=True,
        view_of=_hashlife_view,
        with_view=_hashlife_set_view,
        frame_size=_hashlife_frame_size,
        pattern_files=True,
        save_filter=SAVE_FILTER,
    )
)


# -- Elementary ---------------------------------------------------------------------------


def _build_elementary(params: Params) -> Simulation:
    assert isinstance(params, ElementaryParams)
    return Elementary.from_params(params)


def _hot_elementary(sim: Simulation, params: Params) -> Simulation:
    assert isinstance(params, ElementaryParams)
    return Elementary(
        params.rule,
        size=(params.width, params.height),
        init=np.asarray(sim.state, dtype=np.uint8),
        boundary=params.boundary,
    )


register(
    Family(
        key="elementary",
        label="Elementary",
        category="Cellular Automata",
        params_cls=ElementaryParams,
        build=_build_elementary,
        hot_fields=frozenset({"rule", "boundary"}),
        hot_apply=_hot_elementary,
        validate=_no_validate,
        default_cmap="gray",
        presets={
            "Rule 30": {"rule": 30, "init": "single"},
            "Rule 90 (Sierpinski)": {"rule": 90, "init": "single"},
            "Rule 110": {"rule": 110, "init": "single"},
            "Rule 110 soup": {"rule": 110, "init": "soup", "density": 0.5},
            "Rule 184 (traffic)": {"rule": 184, "init": "soup", "density": 0.5},
        },
        paint=None,  # painting a space-time diagram makes no sense
    )
)


# -- Cyclic -------------------------------------------------------------------------------


def _build_cyclic(params: Params) -> Simulation:
    assert isinstance(params, CyclicParams)
    return Cyclic.from_params(params)


def _hot_cyclic(sim: Simulation, params: Params) -> Simulation:
    assert isinstance(params, CyclicParams)
    return Cyclic(
        params.states,
        size=(params.width, params.height),
        threshold=params.threshold,
        reach=params.reach,
        neighborhood=params.neighborhood,
        init=np.asarray(sim.state, dtype=np.uint8),
    )


def _paint_cyclic(sim: Simulation, x: int, y: int, button: int) -> None:
    if button == 2:
        sim.state[y, x] = 0
    else:
        states = int(sim.params.states)  # type: ignore[attr-defined]
        sim.state[y, x] = (int(sim.state[y, x]) + 1) % states


register(
    Family(
        key="cyclic",
        label="Cyclic",
        category="Cellular Automata",
        params_cls=CyclicParams,
        build=_build_cyclic,
        hot_fields=frozenset({"threshold", "reach", "neighborhood"}),
        hot_apply=_hot_cyclic,
        validate=_no_validate,
        default_cmap="rainbow",
        presets={
            "Demon spirals": {"states": 14, "threshold": 1, "reach": 1, "neighborhood": "moore"},
            "313": {"states": 3, "threshold": 3, "reach": 3, "neighborhood": "moore"},
            "Amoeba": {"states": 2, "threshold": 10, "reach": 3, "neighborhood": "vonneumann"},
        },
        paint=_paint_cyclic,
    )
)


# -- Wireworld ----------------------------------------------------------------------------


def _build_wireworld(params: Params) -> Simulation:
    assert isinstance(params, WireworldParams)
    return Wireworld.from_params(params)


def _hot_wireworld(sim: Simulation, params: Params) -> Simulation:
    assert isinstance(params, WireworldParams)
    return Wireworld(
        size=(params.width, params.height),
        init=np.asarray(sim.state, dtype=np.uint8),
        boundary=cast(Boundary, params.boundary),
        shift=params.shift,
        axis=cast(Axis, params.axis),
    )


def _paint_wireworld(sim: Simulation, x: int, y: int, button: int) -> None:
    value = {1: 3, 2: 0, 3: 1}.get(button, 3)  # left: conductor, right: erase, mod: head
    sim.state[y, x] = value


register(
    Family(
        key="wireworld",
        label="Wireworld",
        category="Cellular Automata",
        params_cls=WireworldParams,
        build=_build_wireworld,
        hot_fields=frozenset({"boundary", "shift", "axis"}),
        hot_apply=_hot_wireworld,
        validate=_no_validate,
        default_cmap="wireworld",
        presets={
            "Clock loop": {"init": "clock", "width": 64, "height": 64},
        },
        paint=_paint_wireworld,
    )
)


# -- MergeLife ----------------------------------------------------------------------------


def _build_mergelife(params: Params) -> Simulation:
    assert isinstance(params, MergeLifeParams)
    return MergeLife.from_params(params)


def _hot_mergelife(sim: Simulation, params: Params) -> Simulation:
    assert isinstance(params, MergeLifeParams)
    return MergeLife(
        params.rule,
        size=(params.width, params.height),
        init=np.asarray(sim.state, dtype=np.uint8),
        seed=params.seed,
    )


def _validate_mergelife(params: Params) -> tuple[str, str] | None:
    assert isinstance(params, MergeLifeParams)
    message = parse_rule_error(params.rule)
    if message is not None:
        return ("rule", message)
    return None


def _paint_mergelife(sim: Simulation, x: int, y: int, button: int) -> None:
    sim.state[y, x] = (0, 0, 0) if button == 2 else (255, 255, 255)


# -- Gray-Scott ---------------------------------------------------------------------------


def _build_grayscott(params: Params) -> Simulation:
    assert isinstance(params, GrayScottParams)
    return GrayScott.from_params(params)


def _hot_grayscott(sim: Simulation, params: Params) -> Simulation:
    assert isinstance(params, GrayScottParams)
    return GrayScott(
        size=(params.width, params.height),
        du=params.du,
        dv=params.dv,
        feed=params.feed,
        kill=params.kill,
        dt=params.dt,
        init=np.asarray(sim.state, dtype=np.float64),
        spots=params.spots,
        seed=params.seed,
    )


def _paint_grayscott(sim: Simulation, x: int, y: int, button: int) -> None:
    u, v = sim.state[0], sim.state[1]
    half = 3
    ys = slice(max(0, y - half), y + half + 1)
    xs = slice(max(0, x - half), x + half + 1)
    if button == 2:
        u[ys, xs] = 1.0
        v[ys, xs] = 0.0
    else:
        u[ys, xs] = 0.5
        v[ys, xs] = 0.25


register(
    Family(
        key="grayscott",
        label="Gray-Scott",
        category="Reaction-Diffusion",
        params_cls=GrayScottParams,
        build=_build_grayscott,
        hot_fields=frozenset({"du", "dv", "feed", "kill", "dt"}),
        hot_apply=_hot_grayscott,
        validate=_no_validate,
        default_cmap="fire",
        presets={name: dict(fk) for name, fk in GRAY_SCOTT_PRESETS.items()},
        paint=_paint_grayscott,
    )
)


# -- Lenia (classic / asymptotic / flow) ---------------------------------------------------


def _paint_lenia(sim: Simulation, x: int, y: int, button: int, *, channel: int = 0) -> None:
    a = sim.channel(channel) if isinstance(sim, ClassicLenia) else sim.state
    height, width = a.shape
    r = 6
    ys = slice(max(0, y - r), min(height, y + r + 1))
    xs = slice(max(0, x - r), min(width, x + r + 1))
    if button == 2:
        a[ys, xs] = 0.0
    else:
        yy, xx = np.mgrid[ys, xs]
        bump = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2.0 * (r / 2.0) ** 2))
        if isinstance(sim, FlowLenia):
            # Mass can accumulate past one. Only the display maps it into [0, 1].
            a[ys, xs] += bump
        else:
            np.clip(a[ys, xs] + bump, 0.0, 1.0, out=a[ys, xs])


@dataclasses.dataclass(frozen=True)
class LeniaFormParams(LeniaParams):
    """Preserve portable starts and full-precision values in all three editors."""

    radius: int = dataclasses.field(default=13, metadata={"min": 2, "max": 2047})
    width: int = dataclasses.field(default=128, metadata={"min": 5, "max": 4096})
    height: int = dataclasses.field(default=128, metadata={"min": 5, "max": 4096})
    mu: float = dataclasses.field(default=0.15, metadata={"role": "exact", "label": "Mean μ"})
    sigma: float = dataclasses.field(default=0.017, metadata={"role": "exact", "label": "Width σ"})
    dt: float = dataclasses.field(default=0.1, metadata={"role": "interval", "label": "Step dt"})
    init: str = dataclasses.field(
        default="blobs", metadata={"choices": ("blobs", "soup"), "role": "start"}
    )
    seed: int = dataclasses.field(default=0, metadata={"role": "seed32", "max": 4294967295})


@dataclasses.dataclass(frozen=True)
class FlowFormParams(LeniaFormParams, FlowLeniaParams):
    mu: float = dataclasses.field(default=0.3, metadata={"role": "exact", "label": "Mean μ"})
    sigma: float = dataclasses.field(default=0.08, metadata={"role": "exact", "label": "Width σ"})
    dt: float = dataclasses.field(default=2.0, metadata={"role": "interval", "label": "Step dt"})
    theta: float = dataclasses.field(
        default=2.0, metadata={"role": "exact", "label": "Threshold θ"}
    )
    init: str = dataclasses.field(
        default="soup", metadata={"choices": ("blobs", "soup"), "role": "start"}
    )


@dataclasses.dataclass(frozen=True)
class ClassicFormParams(LeniaFormParams):
    weights: tuple[float, ...] = dataclasses.field(
        default=(1.0,),
        kw_only=True,
        metadata={"role": "weights", "label": "Ring weights b"},
    )
    kernel_id: int = dataclasses.field(
        default=2,
        kw_only=True,
        metadata={"choices": ("Polynomial", "Exponential", "Step"), "label": "Kernel"},
    )
    growth_id: int = dataclasses.field(
        default=2,
        kw_only=True,
        metadata={"choices": ("Polynomial", "Gaussian", "Step"), "label": "Growth"},
    )


def _validate_lenia(params: Params) -> tuple[str, str] | None:
    assert isinstance(params, LeniaParams)
    if params.width * params.height > 4_194_304:
        return "width", "Choose a Lenia grid of up to 4,194,304 cells."
    if 2 * params.radius + 1 > min(params.width, params.height):
        return "radius", "The grid must fit at least twice the radius plus one."
    return None


def _build_lenia_classic(params: Params) -> Simulation:
    assert isinstance(params, LeniaParams)
    return ClassicLenia.from_params(params)


def reconfigure_lenia(
    sim: Simulation, params: Params, *, is_current: Callable[[], bool] | None = None
) -> Simulation:
    assert isinstance(params, LeniaParams)
    assert isinstance(sim, LeniaBase)
    sim.reconfigure(
        LeniaRule.from_params(params),
        theta=params.theta if isinstance(params, FlowLeniaParams) else None,
        is_current=is_current,
    )
    return sim


def _build_lenia_asymptotic(params: Params) -> Simulation:
    assert isinstance(params, LeniaParams)
    return AsymptoticLenia.from_params(params)


def _build_lenia_flow(params: Params) -> Simulation:
    assert isinstance(params, FlowLeniaParams)
    return FlowLenia.from_params(params)


_LENIA_HOT = frozenset({"radius", "mu", "sigma", "dt"})

register(
    Family(
        key="lenia-classic",
        label="Classic",
        category="Lenia",
        params_cls=ClassicFormParams,
        build=_build_lenia_classic,
        hot_fields=_LENIA_HOT | {"weights", "kernel_id", "growth_id"},
        hot_apply=reconfigure_lenia,
        validate=_validate_lenia,
        creature_catalog=True,
        reset_in_place=True,
        pattern_files=True,
        save_filter="Chan JSON (*.json)",
        default_cmap="ice",
        presets={
            "Standard soup": {},
            "Sparse solitons": {"blobs": 20},
            "Cool spots": {"mu": 0.13, "sigma": 0.014},
        },
        paint=_paint_lenia,
    )
)

register(
    Family(
        key="lenia-asymptotic",
        label="Asymptotic",
        category="Lenia",
        params_cls=LeniaFormParams,
        build=_build_lenia_asymptotic,
        hot_fields=_LENIA_HOT,
        hot_apply=reconfigure_lenia,
        validate=_validate_lenia,
        reset_in_place=True,
        default_cmap="violet",
        presets={
            "Standard": {},
            "Soft (wide sigma)": {"sigma": 0.02},
        },
        paint=_paint_lenia,
    )
)

register(
    Family(
        key="lenia-flow",
        label="Flow",
        category="Lenia",
        params_cls=FlowFormParams,
        build=_build_lenia_flow,
        hot_fields=_LENIA_HOT | {"theta"},
        hot_apply=reconfigure_lenia,
        validate=_validate_lenia,
        reset_in_place=True,
        default_cmap="phosphor",
        presets={
            "Clumping soup": {},
            "Fine grains": {"sigma": 0.05},
            "Sparse drift": {"density": 0.2, "mu": 0.15, "sigma": 0.05},
        },
        paint=_paint_lenia,
    )
)


# -- Boids --------------------------------------------------------------------------------


def _build_boids(params: Params) -> Simulation:
    assert isinstance(params, BoidsParams)
    return Boids.from_params(params)


def _hot_boids(sim: Simulation, params: Params) -> Simulation:
    assert isinstance(params, BoidsParams)
    return Boids(
        params.count,
        dimensions=params.dimensions,
        size=(params.width, params.height),
        depth=params.depth,
        perception=params.perception,
        separation_radius=params.separation_radius,
        w_separation=params.w_separation,
        w_alignment=params.w_alignment,
        w_cohesion=params.w_cohesion,
        max_speed=params.max_speed,
        min_speed=params.min_speed,
        max_force=params.max_force,
        boundary=params.boundary,
        init=np.asarray(sim.state, dtype=np.float64),
        seed=params.seed,
    )


def _paint_boids(sim: Simulation, x: int, y: int, button: int) -> None:
    """Left: scare boids away from the click; right: lure them toward it."""
    if button not in (1, 2, 3):
        return
    assert isinstance(sim, Boids)
    strength = sim.params.max_speed * 0.8
    sim.nudge(x, y, radius=48.0, strength=-strength if button == 2 else strength)


register(
    Family(
        key="boids",
        label="Reynolds",
        category="Boids",
        params_cls=BoidsParams,
        build=_build_boids,
        hot_fields=frozenset(
            {
                "perception",
                "separation_radius",
                "w_separation",
                "w_alignment",
                "w_cohesion",
                "max_speed",
                "min_speed",
                "max_force",
                "boundary",
            }
        ),
        hot_apply=_hot_boids,
        validate=_no_validate,
        default_cmap="phosphor",
        presets={
            "Flocking": {},
            "Murmuration": {
                "count": 700,
                "perception": 16.0,
                "w_alignment": 1.3,
                "w_cohesion": 0.7,
                "w_separation": 1.6,
                "max_speed": 3.5,
            },
            "Tight schools": {
                "count": 400,
                "perception": 10.0,
                "separation_radius": 4.0,
                "w_cohesion": 1.6,
                "max_speed": 2.5,
            },
            "Aviary (bounce)": {"count": 250, "boundary": "bounce"},
            "Deep flock (3D)": {"dimensions": 3, "count": 400, "perception": 14.0},
        },
        paint=_paint_boids,
    )
)


# -- Fractals -----------------------------------------------------------------------------


def _validate_fractal(params: Params) -> tuple[str, str] | None:
    # The one center grammar every consumer shares (core.decimal_text): Decimal()
    # alone also accepted "NaN", "1_000" and non-ASCII digits, which Viewport rejects.
    for field in ("center_re", "center_im"):
        try:
            decimal_text.scan(getattr(params, field))
        except ValueError:
            return (field, f"{field} must be a decimal number string")
    return None


def _register_fractal(
    key: str,
    label: str,
    params_cls: type[Params],
    make_field: Callable[[Params], object],
    default_cmap: str,
    presets: dict[str, dict[str, object]],
    zoom_max: float,
) -> None:
    def build(params: Params) -> Simulation:
        return FractalSim(params, make_field, zoom_max=zoom_max)  # type: ignore[arg-type]

    def paint(sim: Simulation, x: int, y: int, button: int) -> Simulation | None:
        assert isinstance(sim, FractalSim)
        return zoom_paint(sim, x, y, button, build, zoom_max)  # type: ignore[arg-type]

    register(
        Family(
            key=key,
            label=label,
            category="Fractals",
            params_cls=params_cls,
            build=build,
            hot_fields=frozenset(),  # every change re-renders; build handles all
            hot_apply=lambda _sim, params: build(params),
            validate=_validate_fractal,
            default_cmap=default_cmap,
            presets=presets,
            paint=paint,
            wheel_zoom=True,
        )
    )


_register_fractal(
    "mandelbrot",
    "Mandelbrot",
    MandelbrotSimParams,
    make_mandelbrot,
    "fire",
    {
        "Home": {},
        "Seahorse valley": {
            "center_re": "-0.7435",
            "center_im": "0.1314",
            "zoom_log10": 2.5,
            "max_iter": 2000,
        },
        "Past float64 (1e14)": {
            "center_re": "-0.743643887037158704752191506114774",
            "center_im": "0.131825904205311970493132056385139",
            "zoom_log10": 14.0,
            "max_iter": 5000,
        },
    },
    zoom_max=Mandelbrot.max_zoom_log10,
)

_register_fractal(
    "julia",
    "Julia",
    JuliaSimParams,
    make_julia,
    "ice",
    {
        "Classic": {},
        "Douady rabbit": {"c_re": -0.123, "c_im": 0.745},
        "Dendrite (c = i)": {"c_re": 0.0, "c_im": 1.0},
    },
    zoom_max=Julia.max_zoom_log10,
)

_register_fractal(
    "burning-ship",
    "Burning Ship",
    BurningShipSimParams,
    make_burning_ship,
    "violet",
    {
        "Full ship": {},
        "Antenna armada": {
            "center_re": "-1.755",
            "center_im": "-0.03",
            "zoom_log10": 1.8,
            "max_iter": 1500,
        },
    },
    zoom_max=BurningShip.max_zoom_log10,
)

_register_fractal(
    "newton",
    "Newton",
    NewtonSimParams,
    make_newton,
    "rainbow",
    {
        "z³ − 1": {},
        "z⁵ − 1": {"degree": 5},
    },
    zoom_max=Newton.max_zoom_log10,
)


register(
    Family(
        key="mergelife",
        label="MergeLife",
        category="Cellular Automata",
        params_cls=MergeLifeParams,
        build=_build_mergelife,
        hot_fields=frozenset({"rule"}),
        hot_apply=_hot_mergelife,
        validate=_validate_mergelife,
        default_cmap="gray",  # unused: MergeLife frames are RGB passthrough
        presets={
            "Red World (paper)": {"rule": "e542-5f79-9341-f31e-6c6b-7f08-8773-7068"},
            "1c48-9004-8831-41be-2804-8f50-9901-db18": {
                "rule": "1c48-9004-8831-41be-2804-8f50-9901-db18"
            },
            "7e18-62ac-5c42-109e-45a1-9ff2-b7d8-64a1": {
                "rule": "7e18-62ac-5c42-109e-45a1-9ff2-b7d8-64a1"
            },
            "2152-9b71-abb7-162a-45ff-dd03-fe15-957e": {
                "rule": "2152-9b71-abb7-162a-45ff-dd03-fe15-957e"
            },
        },
        paint=_paint_mergelife,
    )
)
