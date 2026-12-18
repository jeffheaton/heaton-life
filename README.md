<p align="center">
  <img src="docs/heaton_life_icon_160.png" alt="Heaton Life" width="160">
</p>

# heaton-life

[![PyPI](https://img.shields.io/pypi/v/heaton-life?style=flat-square&label=PyPI)](https://pypi.org/project/heaton-life/)
[![NuGet](https://img.shields.io/nuget/v/HeatonLife.Core?style=flat-square&label=NuGet)](https://www.nuget.org/packages/HeatonLife.Core/)
[![Python versions](https://img.shields.io/pypi/pyversions/heaton-life?style=flat-square)](https://pypi.org/project/heaton-life/)
[![Python tests](https://img.shields.io/github/actions/workflow/status/jeffheaton/heaton-life/test-lib.yml?branch=main&label=Python%20tests&style=flat-square)](https://github.com/jeffheaton/heaton-life/actions/workflows/test-lib.yml)
[![Python coverage](https://img.shields.io/codecov/c/github/jeffheaton/heaton-life/main?flag=python&label=Python%20coverage&style=flat-square)](https://app.codecov.io/gh/jeffheaton/heaton-life)
[![.NET tests](https://img.shields.io/github/actions/workflow/status/jeffheaton/heaton-life/test-lib-dotnet.yml?branch=main&label=.NET%20tests&style=flat-square)](https://github.com/jeffheaton/heaton-life/actions/workflows/test-lib-dotnet.yml)
[![.NET coverage](https://img.shields.io/codecov/c/github/jeffheaton/heaton-life/main?flag=dotnet&label=.NET%20coverage&style=flat-square)](https://app.codecov.io/gh/jeffheaton/heaton-life)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue?style=flat-square)](LICENSE)

![Gallery: one tile per system](docs/gallery.png)
*One tile per system, rendered by the library itself. Bottom right: the Mandelbrot set at a zoom of 10¹⁴.*

heaton-life is a library for exploring **emergence**: simple rules that give rise to
complex, organic-looking behavior. It brings the classic systems of artificial life
together in one place, with one consistent way to set them up, step them, and render
them:

| Family | Systems |
|---|---|
| Cellular automata | MergeLife, Life-like (Conway's Life and its relatives, with the History and Super variants), Generations, Larger than Life, rule tables (any `.rule` file), HashLife, Elementary, Cyclic, Wireworld |
| Lenia | Classic, Expanded, Asymptotic, Flow |
| Fractals | Newton's basins, and Mandelbrot, Julia, and Burning Ship with perturbation deep zoom far beyond float64 (Mandelbrot and Julia to 10⁹⁰⁰⁰) |
| Boids | Reynolds flocking in 2D and 3D |
| Reaction-diffusion | Gray-Scott |

Life-like rules can be written in any common notation (B/S, isotropic, MAP, hexagonal,
and von Neumann), and most grids can wrap as a torus, Klein bottle, cross-surface, or sphere.
HashLife runs patterns of trillions of cells on an unbounded plane and can jump any
number of generations in a single step. There is also a genetic algorithm that evolves
new MergeLife rules, and a rendering pipeline that turns any system into still images
and, in Python, animated GIFs or MP4s.

What makes heaton-life different is that it is **specification first**. Every system
is defined by a language-neutral spec and pinned by a set of conformance vectors, and
two independent implementations, Python and .NET, are held to the same vectors. The
same parameters and seed give the same run in either language, which makes results
reproducible and lets the implementations check each other.

## Get the library

- **Python** (3.11+): `pip install heaton-life`. See the [Python README](python/README.md)
  for the API and a quick start, or open the
  [intro notebook](https://colab.research.google.com/github/jeffheaton/heaton-life/blob/main/python/examples/heaton_life_intro.ipynb)
  in Colab (also [viewable on GitHub](python/examples/heaton_life_intro.ipynb)). Includes
  an optional PyQt6 playground for exploring interactively.
- **.NET**: `dotnet add package HeatonLife.Core`, a dependency-free `netstandard2.1`
  assembly that runs anywhere .NET does, including Unity and IL2CPP. See the
  [.NET README](dotnet/README.md) for the API and a quick start.

## Explore a 3D creature or a learned rule

Open one of [Bert Chan’s 36 3D specimens](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals3D.json)
in **Classic Lenia**. Move through linked slices, edit a box and save both
the current and reset fields. In **Flow Lenia**, compare a fitted rule
and its baseline on seven obstacle layouts. In Python, .NET, PyQt or
Unity, [train a rule on your own Flow experiments](spec/lenia-custom-course.md).
Keep layouts aside to check whether the selected rule also works on new starts.
A `.hcourse` file preserves the full set of inputs for another run.

See the [research specification](spec/lenia-research.md) and
[Mac verification results](docs/audits/lenia-research.md), including
the stress case and the regression check for all **530 Classic creatures**.

## Running larger Lenia experiments

[Size a search](spec/lenia-performance.md#search-workspace) for the memory
available on your machine. Python and .NET reuse kernels and working space.
Unity moves expensive updates off the main thread. The [performance report](docs/audits/lenia-performance.md)
compares simulation, discovery and the full 530-creature Classic catalog.

## Flow-Lenia experiments

Start [Two populations](docs/manual-app.md#flow-lenia-experiments) to watch local
rules mix. Paint barriers and sources, schedule disturbances, then compare
a trial with its control. Search for a diffusion setting and check it on
two unseen layouts. Both libraries and Unity share the [transport model](spec/lenia-flow.md),
portable experiments and [reference checks](docs/audits/lenia-flow.md).

## Expanded Lenia

Open Bert Chan’s **Found #16** in [Python](python/README.md), [.NET](dotnet/README.md)
or [Unity](docs/manual-app.md#expanded-lenia). Explore nine kernels connecting
three channels, inspect each contribution and change the network while keeping
the current field. [Expanded Lenia](spec/lenia-expanded.md) supports up to
eight channels and 64 interactions on a 2D torus. The [reference checks](docs/audits/lenia-expanded.md)
cover 357 Expanded records and all 530 Classic creatures.

## Classic Lenia creatures

Explore all 530 Classic creatures from [Bert Chan's 2D catalog](spec/lenia-catalog.md)
offline. Search for `3GH2s` to open Hydrogeminium with three weighted rings,
or compare the two `O2v` records by ID. The [Python](python/README.md#start-orbium-from-bert-chans-lenia-catalog)
and [.NET](dotnet/README.md#start-orbium-from-bert-chans-lenia-catalog)
examples show how to exchange creatures and resume a saved world. Python
includes the catalog. In .NET, add `HeatonLife.Lenia.IO` alongside the
matching Core version.

Change rules while a world runs in Classic, Asymptotic and Flow Lenia.
[Portable experiments](spec/lenia-experiments.md) preserve both the live
field and the reset field. [See how the edited Orbium example compares
with Chan’s reference](docs/audits/lenia-experiments.md).

[Measure behavior](spec/lenia-behavior.md) from raw fields, preview the
next update or compare two copies of the same living creature. In PyQt or
Unity, choose **Measure and compare…**. See [the two Orbium runs](docs/audits/lenia-behavior.md)
for an example with one changed setting.

[Search for new creatures](spec/lenia-search.md) from Orbium or a live
Lenia world. Sweep μ and σ, evolve promising rules and reopen a result at
its exact starting field. Try the [Python notebook](python/examples/heaton_life_intro.ipynb),
the [.NET example](dotnet/README.md#search-for-lenia-creatures) or
[Discover Lenia](docs/manual-app.md#discover-lenia) in Unity.
The [PyQt playground](python/README.md#review-a-discovery) opens the same
searches. Inspect an adaptive map, trace a parent, compare nearby scores,
and challenge a finalist on fresh seeds. See the [Mac checks](docs/audits/lenia-discovery.md)
for the four-way exchange and the longer runs.

Search [3D Classic](spec/lenia-volume-search.md) using motion and shapes
in all three dimensions. In [extended Flow](spec/lenia-flow-search.md),
choose the growth interaction and the density channel to measure. Trials
retain walls, resources, local parameters and events. See the [catalog
and checkpoint results](docs/audits/lenia-spatial-search.md).
The [search report](docs/audits/lenia-search.md) follows one mover for 2,048 generations.

## Planets

The Planets engine starts with a hot, lifeless world and follows regional food webs, species, settlements, and technology. Python and .NET each run the Planets rules natively. A world can move between the two libraries using its seed, initial conditions and recorded interventions. [Use the Planets engine](docs/planet-integration/planets.md)

[Compare 100 Earth histories with and without continental drift](dotnet/tools/PlanetsEarthComparison/README.md) to see which species groups appear, survive, and build a lasting Digital civilization.

## Apps

**Heaton Life** is a free app built on this library: every system above, on your
phone, tablet, or desktop. It is the easiest way to play with these systems, including
MergeLife, the cellular automaton I created.

- [App Store](https://apps.apple.com/us/app/heaton-life/id6804346957) (Mac, iPhone, iPad)
- [Microsoft Store](https://apps.microsoft.com/detail/9NS1693PBPVN) (Windows 10 and 11)
- [Google Play](https://play.google.com/store/apps/details?id=com.heatonresearch.heatonlife) (Android)

## Repository layout

| Path | Contents |
|---|---|
| [`spec/`](spec/) | Language-neutral algorithm specifications, the source of truth every implementation conforms to |
| [`vectors/`](vectors/) | Golden conformance vectors (parameters plus expected states) shared by all implementations |
| [`python/`](python/) | Python implementation (NumPy), the playground, the intro notebook, and the [development guide](python/DEVELOPMENT.md) |
| [`dotnet/`](dotnet/) | C#/.NET implementation (a netstandard2.1 library; see [Python and .NET](#python-and-net)) and its [development guide](dotnet/DEVELOPMENT.md) |
| [`docs/`](docs/) | The README gallery image (regenerated by `python/tools/gen_gallery.py`), the package icon, the Heaton Life app's user manuals, and privacy policies for the Heaton Life and Heaton Fractal apps |
| [`.github/workflows/`](.github/workflows/) | Test, build, and release workflows |
| [`ROADMAP.md`](ROADMAP.md) | How the library was built, and what is planned next |
| [`CHANGELOG.md`](CHANGELOG.md) | What changed in each release |

## Design principles

- **Spec first.** Each system is defined by its math, its parameters, and its
  conformance vectors, not by the quirks of any one implementation.
- **Deterministic replay.** Parameters and a seed fully determine a run. The random
  number generator (PCG32) is pinned in the spec, and the discrete automata are
  specified in integer math so every language produces identical states.
- **Params in, frames out.** Every system produces array frames; one rendering
  pipeline serves all families.
- **Precision is designed in.** Fractal viewports carry arbitrary-precision centers,
  so deep zooms stay sharp (see [`spec/deep-zoom.md`](spec/deep-zoom.md)).

## Python and .NET

Both packages include every system above and pass the same conformance vectors. The
cellular automata produce identical results in both languages, and the continuous
systems agree within a small recorded tolerance. MergeLife matches the original
[MergeLife](https://github.com/jeffheaton/mergelife) engine exactly.

A few features are Python-only: animated GIF and MP4 export (including fractal zoom
movies), saving parameters and viewports as JSON, and the PyQt6 playground. Both
packages include a [platform self-check](spec/self-check.md) you can run to confirm
that your runtime gives the same results. See the [changelog](CHANGELOG.md) for what's
new in each release.

## Contributing

Bug reports and questions are welcome on the
[issue tracker](https://github.com/jeffheaton/heaton-life/issues). Please include the
system, its parameters and seed, and the package and version you're using
(`heaton_life.__version__` in Python, or the HeatonLife.Core version in .NET).

Pull requests are welcome too. Because the two packages must give identical results, a
change to how a system behaves starts with its [specification](spec/), then the Python
implementation and any new [conformance vectors](vectors/), then the .NET port, with
both test suites passing. Existing vectors change only when a specification changes on
purpose. The [Python](python/DEVELOPMENT.md) and [.NET](dotnet/DEVELOPMENT.md)
development guides explain how to set up, run the checks, and add a new system.

## License

Copyright 2026 Jeff Heaton. Licensed under the [Apache License, Version 2.0](LICENSE).
The bundled Lenia catalog and Expanded examples are © 2018 Bert Chan and carry their own
[MIT license](python/src/heaton_life/lenia/data/LICENSE.md).
