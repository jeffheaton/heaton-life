import io, json, struct, zlib
from pathlib import Path
import numpy as np
from PIL import Image
from PyQt6.QtWidgets import QApplication
from heaton_life.ca import LifeLike, Cyclic, Elementary, Wireworld
from heaton_life.boids import Boids
from heaton_life.core.viewport import Viewport
from heaton_life.fractal import Mandelbrot, Newton
from heaton_life.evolve import Evolver
from heaton_life.evolve.objective import ObjectiveRule, _score_stats
from heaton_life.init import compatible, mergelife_from_png
from heaton_life.lenia import FlowLenia
from heaton_life.playground.engine import SimEngine
from heaton_life.playground.registry import FAMILIES
from heaton_life.playground.fractal_sim import (
    FractalSim,
    MandelbrotSimParams,
    make_mandelbrot,
)
from heaton_life.playground.app import MainWindow
from heaton_life.render import Animation

app = QApplication([])


def show(label, value):
    print(label + ": " + str(value))


# Follow a hot edit through the next step and reset, for all non-fractal families.
for key, change in [
    ("lifelike", {"rule": "B36/S23"}),
    ("elementary", {"rule": 90}),
    ("cyclic", {"threshold": 2}),
    ("wireworld", {"boundary": "torus"}),
    ("mergelife", {"rule": "0000-" * 7 + "0000"}),
    ("grayscott", {"feed": 0.03}),
    ("lenia-classic", {"mu": 0.16}),
    ("lenia-asymptotic", {"mu": 0.16}),
    ("lenia-flow", {"mu": 0.31}),
    ("boids", {"perception": 13.0}),
]:
    f = FAMILIES[key]
    p = f.params_cls()
    e = SimEngine()
    errors = []
    e.error.connect(errors.append)
    e.load(key, p, f.default_cmap)
    e.single_step()
    e.set_params(p.replace(**change))
    gen = e.generation
    e.single_step()
    e.reset()
    show(
        "hot " + key,
        {
            "generation_after_edit": gen,
            "init_after_step": e._params.init,
            "reset_errors": errors,
        },
    )
# Backpressure cap bypass.
e = SimEngine()
e.load("lifelike", FAMILIES["lifelike"].params_cls(), "gray")
for _ in range(5):
    e.single_step()
show("pending_without_acks", e._pending)
# Invalid enum silently becomes a valid different configuration.
a = Elementary(size=(8, 8), boundary="typo")
b = Elementary(size=(8, 8), boundary="dead")
a.step(4)
b.step(4)
show("invalid_boundary_equals_dead", np.array_equal(a.state, b.state))
show(
    "cyclic_missing_target_count",
    compatible("cyclic", "cyclic", np.array([[255]], dtype=np.uint8)),
)
with np.errstate(all="ignore"):
    c = Cyclic(0, size=(8, 8))
    c.step()
    show("cyclic_zero_states", np.unique(c.state).tolist())
    show(
        "newton_zero_iterations",
        np.unique(Newton(max_iter=0).iterations((4, 4), Viewport())).tolist(),
    )
    show(
        "radius_one_render_finite",
        np.isfinite(Mandelbrot(escape_radius=1).render((8, 8), Viewport())).all(),
    )
    show(
        "NaN_center_counts",
        np.unique(
            Mandelbrot(max_iter=10).iterations((4, 4), Viewport("NaN", "0"))
        ).tolist(),
    )
try:
    Animation([np.zeros((2, 2, 3), dtype=np.uint8)], fps=0)._repr_html_()
except Exception as exc:
    show("fps_zero_error", type(exc).__name__)
b = Boids(2, size=(64, 64), min_speed=5, max_speed=1)
b.step()
show("inverted_speed_limits_actual", np.linalg.norm(b.state[:, 2:], axis=1).tolist())
# 3D overlay points are x,y,z,vx,vy,vz.
points = np.array([[10.0, 10.0, 40.0, 0.0, 1.0, 0.0]])
show(
    "3d_heading_degrees",
    {
        "canvas": float(np.degrees(np.arctan2(points[0, 3], points[0, 2]))),
        "correct": 90.0,
    },
)
p = MandelbrotSimParams(width=32, height=32, max_iter=100)
a = FractalSim(p, make_mandelbrot)
b = FractalSim(p, make_mandelbrot)
a.frame()
a.step()
b.step()
show("frame_changes_autozoom_trajectory", a.params.center_re != b.params.center_re)
a = FractalSim(p, make_mandelbrot)
b = FractalSim(p, make_mandelbrot)
a.frame()
b.frame()
a.step(2)
b.step()
b.frame()
b.step()
show("batched_autozoom_differs", a.params != b.params)
a.reset()
show("fractal_reset_restores_initial_params", a.params == p)
# Preset defaults.
w = MainWindow(threaded=False)
w.select_family("lenia-classic")
w._form.set_values({"mu": 0.8})
w._on_preset(1)
show("standard_soup_preset_mu", w._engine._params.mu)
w.close()
# PNG format and bit-depth validation.
buf = io.BytesIO()
Image.new("RGB", (2, 2), (123, 4, 5)).save(buf, format="JPEG")
show("JPEG_accepted_by_PNG_decoder", mergelife_from_png(buf.getvalue()).shape)


def chunk(kind, data):
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


data = (
    b"\x89PNG\r\n\x1a\n"
    + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 16, 2, 0, 0, 0))
    + chunk(b"IDAT", zlib.compress(b"\0" + struct.pack(">HHH", 0x1234, 0x5678, 0x9ABC)))
    + chunk(b"IEND", b"")
)
show("16bit_PNG_accepted_and_truncated", mergelife_from_png(data).tolist())
for seed in range(10):
    e = Evolver(
        size=(8, 8),
        population_size=2,
        crossover_rate=1,
        eval_cycles=1,
        max_steps=2,
        seed=seed,
    )
    e.run(3)
    if e.evals > 3:
        show("evolver_budget_3", {"seed": seed, "evals": e.evals})
        break
show(
    "objective_midpoint_weight10",
    _score_stats({"x": 15}, [ObjectiveRule("x", 10, 20, 10, -1, -1)]),
)
s = Wireworld(size=(16, 16))
s.step()
first = s.state.copy()
for t in range(1, 101):
    s.step()
    if np.array_equal(first, s.state):
        show("clock_period_vs_perimeter", (t, 44))
        break
f = FlowLenia(size=(64, 64))
f.step(100)
show("flow_frame_max", float(f.frame().max()))
# Snapshot I/O errors escape the UI helper.
w = MainWindow(threaded=False)
try:
    w.save_png("/private/tmp/nonexistent-heaton-audit-dir/file.png")
except Exception as exc:
    show("snapshot_error", type(exc).__name__)
w.close()
# Additional targeted checks, with direct calls so Qt does not handle uncaught exceptions.
e = SimEngine()
errs = []
e.error.connect(errs.append)
try:
    e.load(
        "mandelbrot",
        MandelbrotSimParams(center_re="sNaN", width=8, height=8, max_iter=10),
        "fire",
    )
except Exception as exc:
    show(
        "lazy_render_escapes_error_signal",
        {"exception": type(exc).__name__, "errors": errs},
    )
from heaton_life.fractal.engine import smooth_iterations

with np.errstate(all="ignore"):
    show(
        "escape_radius_one_smooth",
        smooth_iterations(
            np.array([1], dtype=np.int32), np.array([2 + 0j]), 1.0
        ).tolist(),
    )
s = LifeLike(size=(8, 8))
state = s.state.copy()
s.step(-1)
show(
    "negative_step",
    {"generation": s.generation, "state_unchanged": np.array_equal(state, s.state)},
)
from heaton_life.core.bignum import reference_orbit

orb = reference_orbit("mandelbrot", "-0.5", "0.0", 14.0, 10)
old = orb[0]
orb[0] = 123
show(
    "cached_orbit_is_mutable", reference_orbit("mandelbrot", "-0.5", "0.0", 14.0, 10)[0]
)
orb[0] = old
import dataclasses

e = SimEngine()
errs = []
e.error.connect(errs.append)
e.load("lifelike", FAMILIES["lifelike"].params_cls(), "gray")


def broken_paint(*args):
    raise ValueError("paint failed")


e._family = dataclasses.replace(e._family, paint=broken_paint)
e.paint(1, 1, 1)
show("paint_failure_error_signals", errs)
