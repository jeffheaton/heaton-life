<p align="center">
  <img src="https://raw.githubusercontent.com/jeffheaton/heaton-life/main/docs/heaton_life_icon.png" alt="Heaton Life" width="160">
</p>

# heaton-life

[![PyPI version](https://img.shields.io/pypi/v/heaton-life?style=flat-square)](https://pypi.org/project/heaton-life/)
[![Python versions](https://img.shields.io/pypi/pyversions/heaton-life?style=flat-square)](https://pypi.org/project/heaton-life/)
[![Python tests](https://img.shields.io/github/actions/workflow/status/jeffheaton/heaton-life/test-lib.yml?branch=main&label=Python%20tests&style=flat-square)](https://github.com/jeffheaton/heaton-life/actions/workflows/test-lib.yml)
[![Python coverage](https://img.shields.io/codecov/c/github/jeffheaton/heaton-life/main?flag=python&label=Python%20coverage&style=flat-square)](https://app.codecov.io/gh/jeffheaton/heaton-life)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue?style=flat-square)](https://github.com/jeffheaton/heaton-life/blob/main/LICENSE)
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/jeffheaton/heaton-life/blob/main/python/examples/heaton_life_intro.ipynb)

heaton-life is a Python library for exploring emergence: simple rules that give rise to
complex, organic-looking behavior. It brings together cellular automata (MergeLife,
Life-like with its History and Super variants, Generations, Larger than Life, rule
tables from any `.rule` file, HashLife on an unbounded plane for two-state and
multi-state rules, Elementary, Cyclic, and Wireworld), three
flavors of Lenia, fractals
(Newton's basins, and Mandelbrot, Julia, and Burning Ship with deep zoom, to 10⁹⁰⁰⁰ for
Mandelbrot and Julia), Reynolds boids, and Gray-Scott reaction-diffusion under one
consistent API. Every system steps and
renders the same way, so a few lines of NumPy-backed code give you a still image, an
animated GIF, or an MP4. Search for new MergeLife rules with a genetic evolver
or find moving and oscillating Lenia creatures with controlled sweeps and
evolution. The optional PyQt6 playground lets you explore individual worlds
interactively.

Results are reproducible by design. Each system follows a written specification and a
set of conformance vectors, so the same parameters and seed always give the same run,
and the library's .NET implementation is held to the same vectors. The specifications,
the vectors, and the .NET port live in the
[heaton-life repository](https://github.com/jeffheaton/heaton-life).

Here is every system in the library, each rendered by the library itself. The
bottom-right tile is the Mandelbrot set at a zoom of 10¹⁴, far beyond what plain
floating point can resolve:

![heaton-life gallery: one tile per system](https://raw.githubusercontent.com/jeffheaton/heaton-life/main/docs/gallery.png)

# Install

Install from [PyPI](https://pypi.org/project/heaton-life/).

```
pip install heaton-life
```

heaton-life requires Python 3.11 or newer and depends only on NumPy (2.0.2 or newer)
and Pillow.
Extras: `heaton-life[playground]` (the PyQt6 app), `[precision]` (gmpy2 for faster
deep-zoom reference orbits; plain Python integers give the same orbit otherwise),
`[video]` (MP4 export).

# Sample Code

```python
import heaton_life as hl

# A Life-like automaton from a random soup, rendered to an animated GIF.
sim = hl.ca.LifeLike("B3/S23", size=(256, 256), init="soup", seed=42)
hl.render.animate(sim, steps=500, cmap="phosphor").save("life.gif")

# Deep zoom: float64 pixelates near 1e13; this renders via perturbation + rebasing.
frac = hl.fractal.Mandelbrot(max_iter=5000)
field = frac.render((1920, 1080), hl.Viewport(
    center_re="-0.743643887037158704752191506114774",
    center_im="0.131825904205311970493132056385139",
    zoom_log10=14.0,
))
hl.render.to_image(field, cmap="fire").save("deep.png")

# HashLife: the Gosper glider gun on an unbounded plane. One step can jump any number
# of generations, and populations and coordinates are exact integers. Any pattern file
# loads the same way (hl.ca.HashLife.from_file reads RLE, Macrocell, plaintext, Life
# 1.05/1.06, PNG, and BMP, gzip-compressed or not).
gun = hl.ca.HashLife.from_rle(
    "x = 36, y = 9, rule = B3/S23\n24bo$22bobo$12b2o6b2o12b2o$11bo3bo4b2o12b2o$"
    "2o8bo5bo3b2o$2o8bo3bob2o4bobo$10bo5bo7bo$11bo3bo$12b2o!"
)
gun.step(10**12)
print(gun.generation, gun.population)   # 1000000000000 166666666713, in a fraction of a second

# Zoom movie: each frame's iteration budget measured down the descent, colors that
# hold still, frames streamed to disk (an .mp4 needs the video extra; any other path
# is a folder of PNG frames):
hl.fractal.render_zoom_movie(
    lambda max_iter: hl.fractal.Mandelbrot(max_iter=max_iter),
    (640, 360),
    hl.Viewport(center_re="-0.7435", center_im="0.1314"),
    hl.fractal.ZoomPlan(start_zoom=0.0, end_zoom=4.0, frames=240, fps=30),
    "zoom.mp4",
)

# Evolve MergeLife rules with the paper's objective — reproducible from a seed
# (slow: a few minutes at these settings):
from heaton_life.evolve import Evolver
best = Evolver(size=(64, 64), population_size=20, seed=42).run(max_evals=200)
print(best.genome, best.score)
```

# Start Orbium from Bert Chan's Lenia catalog

```python
from heaton_life.lenia import LeniaCatalog

catalog = LeniaCatalog.builtin()
orbium = catalog.get("chan-d6475252fc81b1c0")  # O2u
world = orbium.create_world()
world.step(10)
world.reset()  # restore the exact 256 × 256 start
```

`catalog.search("Orbium")` returns all matches. Codes and names can repeat.
Use `heaton_life.lenia.read_lenia_specimen(text)` for one Chan JSON record.
All 530 built-in specimens can run in Classic. Try `catalog.search("3GH2s")`
for Hydrogeminium's three weighted rings or `catalog.search("~S2p")` for
Discutium's step functions. Inspect `specimen.rule` for the effective rule
and `specimen.decode()` for the original byte crop.

The [pinned collection](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-catalog.md)
uses two dimensions, one channel and one kernel. Against Chan's CPU reference
on a 256 × 256 torus, all 530 initial fields matched exactly. All 530 first
steps and all 13 available generation-ten fields matched within 1e-6 per
cell. Long runs can diverge. For 2D creatures with multiple kernels or
channels, see [Explore interacting Lenia channels](#explore-interacting-lenia-channels).
These models do not support 3D creatures.

# Edit a living Orbium and save the experiment

Choose the `O2v` with T = 320. Make generation 150 the reset point,
increase the growth width from 0.004 to 0.005, then run 50 more steps.
The edit preserves the cells and generation exactly.

```python
from pathlib import Path
from heaton_life.lenia import LeniaCatalog, read_lenia_experiment, write_lenia_experiment

world = LeniaCatalog.builtin().get("chan-5eee3cb8e158551d").create_world()
world.step(150)
world.set_start()
before = world.state.tobytes()
world.reconfigure(world.rule.replace(sigma=0.005))
assert world.generation == 150 and world.state.tobytes() == before
world.step(50)

path = Path("orbium.hlenia")
path.write_bytes(write_lenia_experiment(world))
resumed = read_lenia_experiment(path.read_bytes())
assert resumed.generation == 200 and resumed.state.tobytes() == world.state.tobytes()
resumed.reset()
assert resumed.generation == 150 and resumed.rule.sigma == 0.005
```

Call `reconfigure` between steps. Classic, Asymptotic and Flow all accept a
`LeniaRule`. For Flow, pass `theta=` to change its transport threshold.
A rejected edit leaves the original world intact. Reconfiguring a seeded
world keeps the original blob radius for `reset()`. An explicit reseed
such as `reset(seed=7)` uses the new radius on a blob-seeded world.

The [portable experiment format](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-experiments.md)
works across Python, .NET and the Unity app for Classic, Asymptotic and
Flow. It stores both fields as exact doubles, their generation counters,
the complete rule, the seed and any Classic source labels. Reset in a
reopened file uses the stored field, even when the original catalog is
unavailable.

# Measure behavior and compare two runs

Does increasing σ change Orbium’s mass? Sample the live world every 50
generations, then preview the update from 150 to 151. Growth is the proposed
response. Change is the actual signed difference after the update.

Start A and B with the exact same cells at generation 150. A keeps σ = 0.004
and B uses σ = 0.005. Record both arms through generation 200.

```python
from pathlib import Path
from heaton_life.lenia import LeniaCatalog, LeniaComparison, LeniaTracker, lenia_csv

world = LeniaCatalog.builtin().get("chan-5eee3cb8e158551d").create_world()
tracker = LeniaTracker(cadence=50, threshold=0.05)
for generation in range(151):
    if generation:
        world.step()
    sample = tracker.observe(world)
    if sample is not None:
        print(sample.generation, sample.elapsed, sample.mass, sample.area)

before = world.state.tobytes()
fields = world.preview_step()
assert fields.input_generation == world.generation == 150
assert world.state.tobytes() == before
print(fields.potential[128, 128], fields.growth[128, 128], fields.change[128, 128])

pair = LeniaComparison(world, world.rule.replace(sigma=0.005))
a, b = [pair.sample_a], [pair.sample_b]
for _ in range(50):
    pair.step()
    a.append(pair.sample_a)
    b.append(pair.sample_b)
for arm, trace in (("A", a), ("B", b)):
    print(arm, trace[-1].generation, trace[-1].mass, trace[-1].speed)
    Path(f"orbium-{arm}.csv").write_text(lenia_csv(trace, arm), encoding="utf-8")
pair.reset()
assert pair.a.state.tobytes() == pair.b.state.tobytes() == before
```

Use `step_diagnostics()` to advance and collect read-only arrays together.
For Flow, inspect `velocity_x`, `velocity_y` and `transported`. Density in
`world.state` may exceed one. Only `world.frame()` scales it for display.

When comparing different dt values, use `pair.step(by_time=True)`. B takes
whole steps until its elapsed time reaches A’s. Read both `sample.elapsed`
values. For an explicit numeric test across families use
`LeniaComparison.from_field(field, "lenia-classic", "lenia-flow")`.

In the PyQt playground, choose **Measure and compare…** in a Lenia world.
**Live behavior** tracks movement and mass. **Inspect one step** lets you
sample a cell. **Compare A/B** runs separate copies of the current field.

At generation 200, mass is about 22.43 in A and 24.11 in B. This short
run measures the response to one edit. It cannot establish long-term survival.
Speed uses cells per unit of simulated time. A blank CSV value means the
measurement is unknown. See the [behavior definitions](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-behavior.md)
for circular positions, orientation, periods, and split and merge events.

# Search for Lenia creatures

Which settings keep Orbium moving after a small disturbance? Start with the
original cells at generation zero. Sweep μ across columns and σ down rows.
The default 9 × 9 grid runs each rule on the original field and once with a
held-out perturbation. That makes 162 simulations and 10,368 updates.
Use the [notebook](https://github.com/jeffheaton/heaton-life/blob/main/python/examples/heaton_life_intro.ipynb)
to see the grid and continue a search.

```python
from pathlib import Path
from heaton_life.lenia import (
    LeniaSearch, LeniaSearchRecipe, read_lenia_search,
    write_lenia_search, write_lenia_experiment,
)

recipe = LeniaSearchRecipe.orbium()
print(recipe.total, recipe.simulations, recipe.work)
search = LeniaSearch(recipe).run(workers=2)
center = search.at(4, 4)  # the original rule
print(center.speed, center.outcome(), center.outcome(speed_threshold=20))

# Inspect an adjacent cell, then refine the region around it.
selection = search.at(5, 4)
pair = selection.compare()
pair.step(64)
print(pair.sample_a.mass, pair.sample_b.mass)
nearby = selection.nearby()
print(nearby.mu_range, nearby.sigma_range)

# A checkpoint preserves the grid, measurements and optimizer state.
archive = write_lenia_search(search)
Path("orbium.hsearch").write_bytes(archive)
restored = read_lenia_search(archive)
if restored.elites:
    selected = restored.best
    print(selected.id, selected.score, selected.primary.mean_area)
    Path("selected.hlenia").write_bytes(write_lenia_experiment(selected.create_world()))
```

Use `LeniaSearchRecipe(world, rounds=4, batch_size=8, mutate_cells=True)` to
capture a live Lenia field and evolve 32 more candidates
after the sweep. Choose `objective="mover"`, `"oscillator"` or `"replicator"`.
Each positive score competes in a speed and occupied-area bin. The lowest
score across the primary run and its validation trials determines rank.
The best candidate can score zero if none survives. Check `search.elites`
for positive results. Longer horizons and additional `validation_seeds`
help distinguish sustained behavior from short-lived transients.

Call `search.advance()` for one batch. For longer runs, pass a
`threading.Event` as `cancel` and a callback as `progress` to `search.run()`.
The callback receives the search after each complete batch. Cancellation
discards unfinished batches. To continue, read the checkpoint and call
`run()` again. Worker count can change on resume. Keep the actual results
and saved worlds because small floating-point differences can affect long
searches on other platforms. See the [discovery specification](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-search.md)
for scoring, validation and replay.

## Search 3D Classic and extended Flow

Start with Diguttome saliens and a two-channel Flow course. Each search
pauses after nine candidates, then resumes for four offspring. The
scoring channel and growth interaction both default to zero. Both
profiles vary μ and σ and can edit starting cells. Transport and
kernel settings stay fixed. These short trials demonstrate exchange.

```python
from heaton_life import lenia

volume = lenia.LeniaVolumeCatalog.builtin().get("chan3d-003").create_world((32, 32, 32))
flow = lenia.LeniaCourse.create(lenia.LeniaCourse.published(), 3)
for world in (volume, flow):
    recipe = lenia.LeniaSearchRecipe(
        world, size=3, horizon=8, warmup=2, interval=2,
        options=lenia.LeniaSearchOptions("cma_me", "speed", "mass", 5, True, (3, 2, 1)),
        rounds=1, batch_size=4, mutate_cells=True,
    )
    run = lenia.LeniaSearch(recipe)
    while run.completed < 9:
        run.advance()
    saved = lenia.write_lenia_search(run)
    winner = lenia.read_lenia_search(saved).run().best
    assert winner is not None
    start = winner.create_volume() if recipe.is_volume else winner.create_world()
    print(recipe.family, winner.id, start.state.shape)
```

Pass `channel=` and `interaction=` separately for extended Flow. Inspect
all channels and the resource budget before interpreting a high score.
Use `create_control_volume()` or `compare()` on the result to
replay the original rule with the candidate's starting cells.

## Review a discovery

In the Playground choose **Discover Lenia…** in a supported 2D world or
**Discover from here…** in the 3D viewer. Choose XY, XZ or YZ during
paired 3D playback. The measurements always use the entire volume.
Choose **Start new search** or **Open search…**. Cancel keeps completed
batches. **Save search…** writes a checkpoint that Unity and .NET can
resume. Pick a map cell or animated card in **Discoveries**. Use **Parent**
or **Descendants**, then **Compare and verify**. The paired preview holds
the starting cells fixed. **Add to Zoo** stores an exact .hlenia start
under the app data directory in Lenia Zoo.

This small Orbium example creates a checkpoint after 17 candidates and
resumes to 33. The center candidate is the original rule.

```python
from heaton_life import lenia

world = lenia.LeniaCatalog.builtin().get("chan-d6475252fc81b1c0").create_world((64, 64))
options = lenia.LeniaSearchOptions("cma_me", "speed", "mass", 5, True, (3, 2, 1))
recipe = lenia.LeniaSearchRecipe(
    world, options=options, size=3, horizon=12, warmup=4, interval=2,
    rounds=6, batch_size=4, mutate_cells=True,
)
discovery = lenia.LeniaSearch(recipe)
while discovery.completed < 17:
    discovery.advance()
checkpoint = lenia.write_lenia_search(discovery)
continued = lenia.read_lenia_search(checkpoint).run()
candidate = continued.results[4]
review = lenia.validate_candidate(candidate, horizons=(32, 128))
print(continued.lineage(candidate.id), review.summary)
for match in lenia.find_lenia_matches(candidate, continued):
    print(match)
from pathlib import Path

Path("paused.hsearch").write_bytes(checkpoint)
Path("review.csv").write_text(review.to_csv(), encoding="utf-8")
```

Use `find_lenia_near_tie(candidate, continued)` to inspect close scores.
Pass another search to `find_lenia_matches` for a second set of starts.
The challenge seeds must be disjoint from selection, world and search
seeds. Follow [the validation specification](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-validation.md)
for the score, bounded tracking and `flow_crossing(world)` on wall-bounded Flow.
Adaptive MAP-Elites and CMA-ME support two axes and optional objective
weights. Keep all weights at zero to use the single search objective.

## Size a Lenia search

For a 256 × 256 Orbium world the estimated working space is 17 MiB per
worker. This 48 MiB budget runs two candidates at a time. The grid, batch
boundaries, validation seeds and ranking stay the same.

```python
from heaton_life.lenia import LeniaSearch, LeniaSearchRecipe

recipe = LeniaSearchRecipe.orbium(size=3, horizon=8, warmup=2, interval=2)
budget = 48 * 1024**2
print(recipe.worker_bytes, recipe.worker_limit(4, budget))  # 17825792 2
search = LeniaSearch(recipe, memory_bytes=budget).run(workers=4)
```

Request 1–256 workers. The batch size and memory estimate limit concurrency.
The default budget is 512 MiB or one worker, whichever is larger. An explicit
budget below one worker raises `ValueError`. The estimate covers simulation,
FFT and measurement arrays. Allow extra memory for shared spectra, results
and Python itself. A checkpoint omits scheduling settings. To keep a
custom limit after loading, pass `workers=recipe.worker_limit(4, budget)`
to `run()`.

Each worker gets private cells from the captured start. Matching kernels
share read-only spectra. Within one step, connections from the same channel
with identical kernels share the convolution but keep separate growth
curves and accumulate contributions in rule order.

# Train a custom Flow course

In the Flow-Lenia Playground choose **Learned course… → New course…**.
Use **Add worlds…** for the saved layouts or **Open…** for a complete
course. Choose the training and test splits, interaction, targets and
grid, then train. Double-click a row on **Review** to replay both arms.

Fit μ and σ for a single growth interaction. This example drains a
cell during each trial. Only the first two layouts select the rule.
Compare it against the original rule on the held-out and stress layouts.
Use any extended Flow experiment in place of the example worlds.
All layouts must have the same rule.

```python
from heaton_life.lenia import FlowCourse, FlowCourseCase, FlowEvent, LeniaCourse

layouts = []
for index, split in [(0, "train"), (1, "train"), (3, "held out"), (6, "stress")]:
    world = LeniaCourse.create(LeniaCourse.rule(), index)
    world.schedule(FlowEvent(3, "drain", 22, 32, 0.2))
    layouts.append(FlowCourseCase(world, split, 50, 32))

course = FlowCourse(layouts, steps=16, means=[0.1, 0.3], widths=[0.04, 0.08])
recipe = course.write()
fit = FlowCourse.read(recipe).train()
held = course.first_held_out
print(fit.winner_index, fit.baseline[held].progress, fit.fitted[held].progress)
fitted_start = fit.export(held)
trials = fit.to_csv()
```

Use `.hcourse` for the input recipe, `.hlenia` for the fitted start
and `.csv` for the per-trial table. The trainer accepts up to 32 layouts
and 256 ordered pairs. Choose progress, robustness or recovery.
A cancellation during selection or evaluation returns no partial result.
See the [shared course specification](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-custom-course.md).

Pass a `threading.Event` as `cancel` and a `progress(done, total)`
callback to `train` for long runs. Use `interaction=1` for the second
growth interaction when the rule has one.

# Reproduce a learned Flow rule

Choose **Learned course…** in the Flow-Lenia Playground. Compare a fixed
baseline with the fitted rule, try the stress case and save a fitted start
as an ordinary Flow experiment. **Train 24 rules** evaluates three training
layouts per rule. Canceling keeps the previous fit.

```python
from pathlib import Path
from heaton_life.lenia import LeniaCourse

result = LeniaCourse.train()
assert result.winner.rule == LeniaCourse.published()
print(result.baseline, result.held_out)
Path("course.hlenia").write_bytes(result.export(index=3))
```

Case indices 3–5 are held out. Index 6 is a stress test where positive
progress leaves almost all mass on the starting side. The optimizer uses
the ordinary Flow evaluator. For a separate sensitivity study of smooth
2D Classic worlds, call `classic_step_jvp(world, d_mu=1.0)` to get the
derivative of the next field at fixed current state. See the
[training and derivative definitions](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-research.md).

# Open a 3D Classic world

[Bert Chan's 36 volumetric specimens](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals3D.json)
use an independent catalog. Each creature starts centered at native scale
on a 64 × 64 × 64 torus. The three coordinates are zero-based. Specify
dimensions and positions as (x, y, z) and index arrays as [z, y, x].

```python
from heaton_life.lenia import LeniaVolumeCatalog, read_lenia_volume, write_lenia_volume

catalog = LeniaVolumeCatalog.builtin()
diguttome = catalog.get("chan3d-003")
world = diguttome.create_world()
world.step()
world.set_start()
world.step(2)
saved = write_lenia_volume(world)
restored = read_lenia_volume(saved)
assert restored.generation == 3
assert restored.state.tobytes() == world.state.tobytes()
restored.reset()
assert restored.generation == 1
xy = restored.slice("XY", 32)
xz = restored.projection("XZ")
yz = restored.render_volume("YZ")
```

`projection` takes the maximum along the hidden axis. `render_volume`
composites from low to high coordinate using each voxel's density as
both intensity and opacity. `extract(a, b)` copies a cuboid between
inclusive corners. Use `fill(a, b, density)` to edit it or
`paste(cells, origin)` to place a 3D floating-point crop inside the world.
A flat array cannot be pasted into a volume.

The Playground opens **3D Lenia…** from Classic. Set W, H and D and press
**Load**. Click a plane to move the shared probe. Choose **Maximum** or
**Volume** for the fourth view. **Mark corner** fixes one corner of a
box while you move the probe to the opposite corner. **Copy 3D** uses
Chan JSON and requires at least two slices. **Paste here** places the
crop starting at the probe with the current rule. Playback runs one
generation at a time in a worker. Undo covers a complete playback run.

**Save…** writes a version 4 `.hlenia` file with the exact current field,
reset field and both clocks. **Export JSON…** uses
`write_volume_specimen` to quantize current cells to 8 bits. The separator
between XY slices is `%`. **Open…** accepts either file. Save before
closing this workspace or loading another volume. The underlying 2D
world stays paused while the dialog is open.

Each world supports one channel and one kernel, up to 4,194,304 voxels,
with a diameter of at least 2R + 1 on every axis. Use
`LeniaVolume.estimate_bytes((width, height, depth))` and pass a
`memory_bytes` budget to `create_world` or `read_lenia_volume`.
The Playground allows an estimated 192 MiB for a volume, with up to
64 MiB for undo. The [3D reference checks](https://github.com/jeffheaton/heaton-life/tree/main/vectors/lenia-volume)
compare exact initial cells and first updates for all 36 entries.

# Explore interacting Lenia channels

How does the red channel affect the blue one? Open Bert Chan’s three-channel
example and disable one connection in a separate run. Both worlds start
from the same cells. Their shared clock advances 20 steps.

```python
from heaton_life.lenia import (
    LeniaComparison, LeniaSearchRecipe, expanded_example,
    read_expanded_lenia, write_expanded_lenia,
)

world = expanded_example(3, size=(128, 128))
edge = world.rule.interactions[2]
assert (edge.source, edge.destination) == (0, 2)
preview = world.preview_step(interaction=2)
print(preview.contribution.min(), preview.contribution.max())
alternative = world.rule.with_interaction(2, edge.replace(strength=0.0))
pair = LeniaComparison(world, alternative, channel=2)
pair.step(20)
print(pair.sample_a.mass, pair.sample_b.mass)  # about 590.43 and 564.12
rgb = pair.b.composite()  # [height, width, 3] uint8

recipe = LeniaSearchRecipe(world, size=3, channel=2, interaction=2)
print(recipe.target.mu, recipe.target.sigma, recipe.simulations)
text = write_expanded_lenia(world)
reopened = read_expanded_lenia(text, size=(128, 128))
assert reopened.rule == world.rule
```

Pass 1, 2 or 3 to `expanded_example` for two, four or nine interactions.
The examples are separate from the 530 Classic catalog entries.
`read_expanded_lenia` accepts a single 2D Chan JSON creature with an array
of kernel parameters. Import uses the first T for every interaction.
`write_expanded_lenia` rounds cells to eight bits. Save a native `.hlenia`
experiment to keep every plane at full precision, both clocks and the
independent reset field.

To build a network, call `LeniaRule.network(radius, dt, channels, interactions)`
with an ordered list of `LeniaInteraction` objects. Classic supports 1–8
channels and 1–64 interactions. The radius and growth selector are shared.
Each interaction chooses a radius multiplier, weighted rings, a kernel
(selector 1–4), μ, σ and a nonnegative strength. Every interaction samples
the old fields. Each receiving channel combines responses in order, divides
by total incoming strength and clips after the update. Channels with no
incoming strength stay unchanged.

Use `rule.estimate_bytes((width, height), diagnostics=True)` before creating
large worlds. Expanded rules reject a simulation estimate above 1 GiB.
Inspection, saved copies and concurrent searches need additional memory.
Pass `init` to `ClassicLenia.from_rule` as an array with shape
`[channels, height, width]` or `[height, width]` for one channel.
`world.channel(i)` is writable until the next update. `world.frame(i)`
shows one plane and defaults to channel zero. `world.composite(scales)`
divides each channel by its positive display scale before adding colors.

In the PyQt **Creatures…** browser, choose **Expanded** to open the bundled samples.
Choose a numbered tab to paint that channel. Turn off **Composite** for a
solo view and set **Max** to adjust its brightness. **Kernels and channels…**
shows the number of kernels from each source row to each destination column.
Select a pair to find its interactions, or click repeatedly to cycle through
them. Duplicate a row, edit its strength or routing and choose **Apply network**.
**Undo** restores the previous network and cells. Open another sample or
a [network JSON file](../spec/lenia-expanded.md) to change the channel count.
In **Measure and compare…**, choose a channel to start a trace.
**Inspect one step** shows the selected interaction’s kernel, potential,
raw growth response and contribution including dt. The selected channel’s
growth combines all incoming responses. **Compare A/B** varies one setting.
Multichannel CSV exports identify the measured channel. Indices start at zero.

In a search, `interaction` selects the μ and σ to vary. `channel` selects
the plane to measure, perturb and optionally mutate. Every candidate keeps
the complete network and all its initial cells. The `.hsearch` checkpoint
preserves both selections when you resume.


# Run a Flow-Lenia experiment

How closely does the density of a disturbed population follow an
undisturbed control? Start two populations with different local
strengths, add a source, a sink and seeded noise, and compare a wall with
an upper opening against the original layout.

```python
from pathlib import Path
from heaton_life.lenia import (
    FlowEvent, FlowLenia, FlowScenario, read_lenia_experiment, write_lenia_experiment,
)

world = FlowLenia.example()  # 64 × 64, two interactions, one density plane
world.set_resource(26, 32, 0.027)
world.set_resource(38, 32, -0.019)
world.schedule(FlowEvent(3, "inject", 29, 32, 1.25))
world.schedule(FlowEvent(6, "drain", 39, 32, 1.8))
world.schedule(FlowEvent(9, "noise", 0, 0, 0.00025, seed=153))
world.schedule(FlowEvent(12, "drain", 29, 32, 2))
world.schedule(FlowEvent(12, "inject", 29, 32, 0.625))
world.set_start()

trial = FlowScenario.run(world, steps=16, target_x=49, target_y=32, layout="upper")
print(trial.mass, trial.injected, trial.removed, trial.residual)
assert abs(trial.residual) < 1e-9 * world.mass

result = FlowScenario.search(world, 16, 49, 32, "robustness")
print(result.diffusion, result.training, result.held_out)
assert world.generation == 0
winner = result.world
winner.step(7)
path = Path("flow.hlenia")
path.write_bytes(write_lenia_experiment(winner))
replay = read_lenia_experiment(path.read_bytes())
assert isinstance(replay, FlowLenia) and replay.events == winner.events
replay.reset()
assert replay.generation == 0
```

The trial starts with 97.2 units, adds about 2.8131 and removes 1.0226,
leaving 98.9905. The residual measures unexplained mass change. Both arms
start with the same walls and signed resource rates. The treatment adds
the selected layout and scheduled events. The control omits both additions.
A trial uses copies, so `world` keeps its original board and clocks.

Robustness averages density similarity over the run. Recovery measures
similarity at the end. Progress measures movement toward the target.
Search ranks diffusion values 0.5, 1 and 1.5 on open and upper layouts,
then scores only the winner on lower and center layouts. This run selects
1.0 with mean robustness near 0.87007 in training and 0.87006 on the
held-out layouts. The winner starts at the source's current generation.

## Edit, inspect and replay

In the PyQt playground choose **Lenia → Flow → New two-population trial**.
Use **Draw** to place a wall, source, sink or population on the canvas.
Right-click to erase the selected layer. Painting over matter with a wall
counts that mass as removed. Source and sink brushes change channel 0 by up
to 0.02 units per step. **Add noise** schedules a seeded disturbance on the
selected channel after the specified delay. Choose **Experiment → Set start**
to record the setup. Use **Reset** to replay it. Selecting a preset starts
a fresh single-channel world.

**Identity** shows the fraction of local strength in the first interaction.
**Velocity** uses hue for direction and brightness for speed. **Mass change**
previews gains in green and losses in red. **Run trial** and **Search** use
the current generation as their starting point. **Open winning trial**
loads the selected diffusion. The panel supports 1–128 steps per trial,
and the library supports up to 100,000.

Choose **Cancel run** to stop a trial or search between generations and
keep the source intact. In Python, pass a `threading.Event` as `cancel`
to `FlowScenario.run()` or `FlowScenario.search()`. Setting the event
raises `concurrent.futures.CancelledError` in the running call. Search
shares one control between paired layouts when six estimated workspaces
fit in 512 MiB. Larger trials evaluate one layout at a time.

For a custom experiment pass a `LeniaRule` and explicit `FlowTransport` to
`FlowLenia.from_rule(rule, size=(width, height), init=cells, transport=options)`.
Choose `profile="central"` or `"plantec"`, `boundary="torus"` or `"wall"`,
and `mixing="none"`, `"average"` or `"softmax"`. Extended worlds support up
to four channels and sixteen Gaussian-growth interactions. Plantec uses three
fixed kernel centers and widths. For local populations, supply one strength
per interaction, for example `world.place_population(10, 12, 0.6, [1, 0.1])`.
Use `set_cell`, `set_wall` and `set_resource` to keep the mass counters and
local strengths consistent. Raw NumPy edits bypass this accounting.

Event generation g means the transition from g to g + 1. Events follow
transport in insertion order at equal generations. Resource rates apply
last. In a diagnostic, `transported` records density before those external
transfers and `next_state` includes them. Version 3 `.hlenia` files store
density, local strengths, walls, rates and counters at both clocks, plus
the shared schedule, rule and transport. Existing `FlowLenia()` worlds keep
their original settings and version 1 format. See the [Flow specification](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-flow.md)
for the numerical conventions, size limits and reference fields.


# Exchange Classic Lenia creatures

```python
from heaton_life.lenia import (
    LeniaCatalog, read_lenia_catalog, write_lenia_catalog,
    write_lenia_specimen, write_lenia_world,
)

catalog = LeniaCatalog.builtin()
text = write_lenia_catalog(catalog)
imported = read_lenia_catalog(text)  # also accepts UTF-8 bytes from animals.json
for creature in imported.search("O2v"):
    print(creature.id, creature.time_steps)  # Separate IDs for T = 320 and T = 1280.
orbium = imported.get("chan-d6475252fc81b1c0")
record = write_lenia_specimen(orbium)  # original crop and rule
world = orbium.create_world()
world.step(10)
field_json = write_lenia_world(world, source=orbium)  # current 256 × 256 field
```

Use `write_lenia_catalog(imported.search("O2v"))` to exchange just the
matches. Reading Chan's complete file yields 530 entries and a
`skipped_count` of 18 for the other families. Pass `canceled=event.is_set`
to the bulk reader or writer to cancel the entire operation. World export
rounds cells to 8 bits. Use `crop=(x, y, width, height)` for a rectangle.
Opening that JSON starts a new world at generation zero. Keep a `.hlenia`
file for full precision, the generation and the original reset point.

# Browse and resume Classic worlds

In the PyQt playground, choose **Lenia → Classic → Creatures…**. Search by
ID, name, code or category. Try `O2v` to compare two distinct creatures.
Import a file or paste Chan JSON to browse your own collection. **Copy JSON**
and **Export selected…** use the original crop. **Open new world** starts
with the selected rule. For **Stamp at center**, the **Stamp** menu can ask
when rules differ, keep the current rule or use the specimen rule. Adopting
a rule and stamping its cells makes a single undoable edit.
The browser shows a static preview when the specimen or rule needs a
larger board than 256 × 256 or the preview estimate exceeds 32 MiB.
Open the world to run the full simulation.

Edit the ring weights, kernel, growth function or time step while the
creature is alive. **Undo**, **Redo** and **Timeline** restore both cells
and rule. Editing a past frame discards the later branch. Under **Experiment**,
use **Set start** to choose where Reset returns, **Reseed** to generate
fresh cells or **Reopen original** to revisit the catalog specimen. Use
**Save experiment as…** and **Open experiment…** to exchange `.hlenia` files.

```python
from heaton_life.lenia import ClassicLenia, LeniaCatalog, LeniaRule, LeniaSnapshot

creature = LeniaCatalog.builtin().search("3GH2s")[0]
world = creature.create_world()
world.step(10)
saved = world.snapshot()
metadata = saved.rule.to_metadata()
rule = LeniaRule.from_metadata(metadata)
checkpoint = LeniaSnapshot(saved.width, saved.height, saved.generation,
                           rule, saved.state, saved.start, source=saved.source,
                           start_generation=saved.start_generation, seed=saved.seed,
                           source_metadata=saved.source_metadata)
resumed = ClassicLenia.restore(checkpoint)
assert resumed.generation == 10 and resumed.snapshot().state == saved.state
resumed.reset()  # Original cells at generation zero.
assert resumed.generation == 0 and resumed.snapshot().state == saved.start
```

A Classic in-memory snapshot stores both generations, the seed, the rule,
and two planes of row-major little-endian doubles. A snapshot can also carry
the original specimen or its source metadata. `world.with_rule(rule)`
returns a world with the same live cells, generation and reset point.
`creature.stamp(world, x, y)` wraps at the edges. Pass `allow_mismatch=True`
to keep the destination rule, or `adopt_rule=True` to switch rules and stamp
the specimen together.

# Checking the runtime

The identical results rest on IEEE-754 double arithmetic with no fused multiply-add
contraction and no flush-to-zero, and on NumPy fusing its complex multiply the way the
specifications assume. To confirm that your own installation keeps that contract (an
unusual NumPy build, or a process that has loaded a library compiled with
`-ffast-math`), run the platform self-check: 22 checks against answers embedded in the
package, in well under a second.

```python
from heaton_life import self_check

ok, report = self_check.run()   # report: one PASS/FAIL line per check
print(report)
```

# Playground

```
pip install "heaton-life[playground]"
heaton-life                        # or: python -m heaton_life.playground
```

Space plays and pauses, N steps once, R resets, and Ctrl+S saves a PNG. Every system's
parameters can be changed while it runs.

# Planets

Use `PlanetsSession.create("solar-earth", 20005)` to start a planet at age zero. Advance the clock to follow species, settlements, and technology. Python and .NET can reopen each other’s saved worlds. [Planets API guide](../docs/planet-integration/planets.md)

All catalog starts use one simulation. `load_starter("earth-modern")` opens the
2026 survey with its regional human census, operating workshops and network.
`load_relic()` opens Copper Basin with the ecology and ruins recorded there.
Regional counts add up to species and world totals. The historical survey anchors
its counted species. For other animals, regional food-web stock and body size
determine how many individuals the habitat can support. Microbes, algae, fungi and
plants retain species counts and biomass.

```sh
python -m heaton_life.planet starters
python -m heaton_life.planet play --starter earth-modern
python -m heaton_life.planet run --starter solar-earth --seed 20005 --until 4540000000 --out runs/earth
python -m heaton_life.planet inspect runs/earth/checkpoint.json --cell 477
```

`run`, `resume`, `asteroid-impact` and `rewind` write a portable checkpoint
and a population and technology summary in the output directory.
The explicitly named `research` command provides the archived experiments and
their original numbered-model checkpoints.

# Helpful Links

- [Intro notebook](https://colab.research.google.com/github/jeffheaton/heaton-life/blob/main/python/examples/heaton_life_intro.ipynb) — the capabilities above, runnable in Colab
- [.NET package](https://www.nuget.org/packages/HeatonLife.Core/) — `HeatonLife.Core`, the same systems for C#, .NET, and Unity, held to the same conformance vectors
- [Repository](https://github.com/jeffheaton/heaton-life) — specifications, conformance vectors, and the .NET implementation
- [Algorithm specifications](https://github.com/jeffheaton/heaton-life/tree/main/spec)
- [Release notes](https://github.com/jeffheaton/heaton-life/blob/main/CHANGELOG.md) — what changed in each version
- [Bug tracker](https://github.com/jeffheaton/heaton-life/issues)

# Development

To work on the library itself, see the
[development guide](https://github.com/jeffheaton/heaton-life/blob/main/python/DEVELOPMENT.md).
It covers setting up, running the checks, adding a new system, and making a release.
