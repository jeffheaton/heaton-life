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
animated GIF, or an MP4. A genetic evolver can search for new MergeLife rules, and an
optional PyQt6 playground lets you explore everything interactively.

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
