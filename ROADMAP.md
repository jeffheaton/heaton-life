# Roadmap

Build order for the library — the Python reference implementation, the PyQt6 playground, and the .NET port — sequenced so each phase proves the layer the next one leans on. Phases 0–11 are complete: 1.0.0 of both packages shipped on 2026-08-22 with Phases 0–9, 1.1.0 (2026-09-25) carries Phase 10, and 1.2.0 (2026-11-23) carries Phase 11 ([CHANGELOG.md](CHANGELOG.md)); what remains is under "Future work". Every phase also lands its spec pages and conformance vectors — the spec is written *with* the first implementation, not after it.

## Phase 0 — Scaffold ✅

Monorepo top-level (`spec/`, `vectors/`, `python/`, `dotnet/` placeholder), Python package skeleton, this roadmap.

## Phase 1 — Core contracts + first family end-to-end ✅

The goal is one complete vertical slice that exercises every core abstraction.

- `core/`: `Simulation` / `Field` protocols, params-dataclass base with snake_case JSON round-trip, pinned PCG32, neighbor-count helpers, **`Viewport` with decimal-string centers** (the deep-zoom contract lands here, before any fractal exists).
- `init/`: soup, blob, single-cell; RLE pattern import.
- `render/`: colormaps, `to_image`, GIF export, Jupyter display.
- `ca/lifelike.py`: `B3/S23` rulestring parsing, toroidal default.
- Tests: glider displaces (1,1) per 4 generations; RLE round-trip; PCG32 known-answer tests.
- First vectors committed (`vectors/lifelike/…`); CI (ruff + mypy + pytest) goes green.

**Done when:** `hl.render.animate(hl.ca.LifeLike("B3/S23", size=(256,256), seed=42), steps=500).save("life.gif")` works and the vector suite passes.

## Phase 2 — Playground skeleton (PyQt6) ✅

Built early on purpose: the playground is the library's first real consumer and will shake out API flaws while they're cheap to fix.

- Main window: taxonomy tree sidebar → canvas center → transport bar (play/pause/step/reset/speed) → params dock.
- **Param form auto-generated from the params dataclasses** (introspect fields → spinbox/slider/combo/seed widgets). This is the payoff of params-as-dataclasses; no per-family UI code.
- Simulation on a worker `QThread`, frames delivered by signal with latest-frame backpressure; canvas blits `frame()` → `QImage(Format_RGB888)`.
- PNG snapshot export; seed + reset reproducibility.
- Wired to Life-like only.

**Done when:** interactive Life at 512² runs at 60 fps with live-editable params.

## Phase 3 — Complete the discrete CAs (bit-exact tier) ✅

- `elementary.py` (Wolfram 0–255; 1-D tape state, space-time diagram as the frame).
- `cyclic.py` (states/threshold/range), `wireworld.py` (4-state machine + pattern files).
- `mergelife.py`: hex-rule parse/format, update rule specified in integer math, random-rule helper.
- Playground: paint-cells brush, per-family preset dropdowns.
- Spec pages + bit-exact vectors for all five CAs.

## Phase 4 — Continuous grids (ε tier) ✅

- `core/`: dt-scaled explicit Euler updates with spec'd operation order, 5-point Laplacian + torus gradient stencils, FFT convolution utility.
- `rd/gray_scott.py` first (plain 5-point stencil — proves the continuous path without FFT), with named presets (mitosis, coral, worms…) — all verified pattern-forming.
- `lenia/`: shared ring-kernel builder; `classic.py`, then `asymptotic.py` (same engine, different update), `flow.py` last (mass-conserving bilinear reintegration). Classic accepts ordered networks. A single field keeps its `(H, W)` shape.
- Playground: stamp/seed paint tools, per-family preset dropdowns.

## Phase 5 — Fractals + deep zoom ✅

Per `spec/deep-zoom.md` (contract already in core since Phase 1):

- Escape-time engine, T0 float64 direct path; smooth coloring.
- Perturbation + rebasing engine (T1): cached reference orbits, NumPy lockstep iteration with fancy-indexed `Z[m]` gather. (Orbits were a gmpy2/mpmath floating-point shim until 2026-09-23; they are now the spec's fixed-point arithmetic on Python ints, gmpy2 mpz optional, identical to the C# port.)
- Mandelbrot, Julia, Burning Ship (diffabs), Newton (T0 only) — T1 validated against T0 (exact for Julia/Ship; Mandelbrot agreement equals T0's own 1-ulp chaos bound).
- Playground: click recenters, Ctrl-click recenters and zooms ×4, the wheel zooms anchored at the cursor — exact decimal arithmetic through the library's `fractal.navigation` since 2026-09-23 ([spec/navigation.md](spec/navigation.md)); zoom movies via `fractal.zoom_animation`.
- Vectors: int32 iteration/root grids (bit-exact) incl. a deep-zoom case with its exported reference orbit.
- Past zoom 1e290 (2026-09-24): the T2 tier to 1e9000, floatexp deltas with float64 steps between small reference samples ([spec/floatexp.md](spec/floatexp.md)), and BLA iteration skipping at T1 and T2 with double-double coefficients (spec/deep-zoom.md "BLA", "BLA at T2").
- Deferred (see Future work): progressive refinement with cancellation (renders are single-pass), optional numba kernels.

## Phase 6 — Boids ✅

- `boids/reynolds.py`: vectorized separation/alignment/cohesion, perception radius, wrap/bounce boundaries. O(N²) neighbors spec'd and capped at 2k boids; a spatial hash is future work if bigger flocks are ever needed.
- Rasterized `frame()` for the shared pipeline **plus** a playground vector overlay (oriented triangles) — the first non-grid renderer, proving `state` ≠ `frame`. Trails skipped.
- ε-tier vectors; oracle suite includes bitwise momentum conservation with zero steering.
- Playground extras: scare/lure clicks (left shoves nearby boids away, right pulls them in).

## Phase 7 — Release polish & dotnet kickoff ✅

- `evolve/`: faithful port of the paper's objective statistics (Sec. 4: steps /
  foreground / active / largest-rect / mode-age, with the reference's exact scoring
  formula) and GA operators (Sec. 5: digit-swap mutation, sub-rule crossover,
  tournament selection) — with every random decision drawn from PCG32, so scoring
  and whole evolution runs replay from a seed. `PAPER_OBJECTIVE` included.
- MP4 export (`Animation.save("*.mp4")`, video extra); gallery generator
  (`tools/gen_gallery.py` → `docs/gallery.png`, embedded in the README).
- Packaging: classifiers/urls, wheel builds clean; publishing was deferred to Phase 9.
- Spec completion pass: every family page + rng, deep-zoom, fractals, evolve.
- **.NET port begun and green**: `HeatonLife.Core` (netstandard2.1) with PCG32
  (known-answer tested) and Life-like; the xunit suite replays the shared
  `vectors/lifelike/` byte-for-byte via a dependency-free PNG reader, and CI runs it.

## Phase 8 — .NET parity ✅

`HeatonLife.Core` replays every shared vector: all families, colormaps
(spec/render.md), patterns, PNG I/O, and the evolver (spec/evolve.md). Reference-orbit
generation (bignum) runs on the C# side too (`ReferenceOrbit`, the normative
fixed-point arithmetic of spec/deep-zoom.md, pinned by regenerating every shipped
orbit byte for byte). The package is a dependency-free `netstandard2.1` assembly with a symbols package.

## Phase 9 — First releases ✅

`heaton-life` 1.0.0 on PyPI and `HeatonLife.Core` 1.0.0 on NuGet, both on 2026-08-22,
published by the manually dispatched Build Library workflows (python/DEVELOPMENT.md and
dotnet/DEVELOPMENT.md, "Releasing"; NuGet through Trusted Publishing, no stored key).
Consumer-facing READMEs on both package pages, the intro notebook installing from PyPI.

## Phase 10 — Deep zoom to 1e9000, zoom movies, platform self-check ✅

Aligning the library with Heaton Fractal's deep zoom, in stages (spec_version 0.2.0 →
0.13.0, every vector 1.0.0 shipped byte-identical), released as 1.1.0 (see
[CHANGELOG.md](CHANGELOG.md)):

- One orbit arithmetic in both ports (fixed point on integers), Julia's critical-orbit
  rebasing, an exact software fma, and one decimal grammar for centers.
- Off-center references, exact navigation, location import (Kalles Fraktaler,
  Fraktaler-3, Heaton Fractal), and a nucleus finder.
- Pixel status, interior shortcuts, the distance estimate, an iteration policy, and
  fractal color (stretch, depth phase, distance shading, cyclic palettes).
- T2 floatexp perturbation to 1e9000 for Mandelbrot and Julia, and BLA at T1 and T2
  with double-double coefficients.
- Newton's roots from pinned integer turns instead of libm `cos`/`sin`.
- Zoom movies: schedules, plans and measured budgets in both ports, rendering in Python
  (`render_zoom_movie`, [spec/zoom.md](spec/zoom.md)).
- The platform self-check ([spec/self-check.md](spec/self-check.md)), which a host runs
  on its own runtime. The Heaton Life app runs it at launch from its next release, and
  it passed on every platform the app ships to (macOS, the Mac App Store sandbox,
  Windows, Android, and iOS).
- Python requires NumPy 2.0.2: before it, NumPy counted an output that merely touched an
  input's memory as overlapping (numpy#27077) and took a plain C loop, unfused in most
  builds.

## Phase 11 — HashLife, every common rule and file, editing for builders ✅

The unbounded plane and the pattern-building toolkit around it (spec_version 0.13.0 →
0.16.0, every vector 1.1.0 shipped byte-identical), released as 1.2.0 together with the
Heaton Life apps that use it (see [CHANGELOG.md](CHANGELOG.md)):

- HashLife ([spec/hashlife.md](spec/hashlife.md)): any Life-like rule, B0 included, on a
  hash-consed quadtree with big-integer generations, populations and coordinates, a
  memory budget that changes speed and never results, cancellation, snapshots, views
  and frames at any distance; and multi-state HashLife for Wireworld, History, Super,
  Generations and rule tables.
- Rules ([spec/rules.md](spec/rules.md)): every two-state rule over the 3×3 neighborhood
  as one 512-entry table (outer-totalistic, isotropic Hensel notation, MAP, hexagonal,
  von Neumann), with one canonical spelling; the History and Super variants,
  Generations, Larger than Life, and rule tables from any `.rule` file; the Life-like,
  Generations, Larger than Life, rule-table and Wireworld grids on every topology.
- Files ([spec/formats.md](spec/formats.md)): RLE, Macrocell (with rule tables and
  timelines), MCell, plaintext, Life 1.05 and 1.06, PNG and BMP, recognized by content,
  gzip or not, measured before they are read, with their metadata.
- Editing for builders: paste modes, turns both ways, flips, random fill, Advance
  Selection and Advance Outside, and HashLife rectangle tools that never make a dense
  copy.
- The evolver's restart search (PCG32 stream 2), per-state palettes, and a 22nd
  self-check, `hashlife`.

## Classic Lenia catalog (unreleased)

The [Classic catalog](spec/lenia-catalog.md) supports Chan JSON exchange
and exact world checkpoints in Python and .NET. The PyQt and Unity browsers
let users preview and stamp creatures. All 530 pinned records
passed the first-step reference comparison. The 13 selected for generation
10 also passed. The [intro notebook](python/examples/heaton_life_intro.ipynb)
shows how to reproduce Hydrogeminium and reset its world.

## Lenia editing and preservation (unreleased)

[Phase 2](spec/lenia-experiments.md) adds transactional edits for all three
families, rule-aware timeline frames, undoable stamp choices and a shared
`.hlenia` format. See the [experiment checks](docs/audits/lenia-experiments.md)
for the 530-record exchange and the generation-150 edit to Orbium.

## Lenia behavior and comparisons (unreleased)

[Phase 3](spec/lenia-behavior.md) adds field diagnostics, movement and mass
measurements, component tracking, CSV and linked comparisons. The
[validation report](docs/audits/lenia-behavior.md) covers all 530 entries
and the two Orbium runs at generations 150 through 200.

## Lenia discovery (unreleased)

[Phase 4](spec/lenia-search.md) adds reproducible sweeps, evolutionary
search, perturbation checks and resumable archives. Python, .NET and the
Unity app share a [reference fixture](vectors/lenia-search/README.md).
The [audit](docs/audits/lenia-search.md) covers the full Classic catalog
and the first longer mover search.

## Lenia discovery and verification (unreleased)

Phase 9A–9D adds [boundary-aware measurements and challenges](spec/lenia-validation.md),
[archive review and exchange](spec/lenia-discovery.md), and
[adaptive optimization](spec/lenia-optimization.md) across Python and .NET.
PyQt and Unity use those libraries. The [Mac audit](docs/audits/lenia-discovery.md)
covers all 530 Classic starts.

Phase 9E brings [extended Flow](spec/lenia-flow-search.md) and
[3D Classic](spec/lenia-volume-search.md) to the same discovery workflow.
The [verification record](docs/audits/lenia-spatial-search.md) covers
Chan's catalogs, Plantec transport and cross-application resume.

Phase 9F adds [custom Flow courses](spec/lenia-custom-course.md). Python,
.NET, PyQt and Unity train a shared rule on captured layouts and compare
the winner with the baseline on unseen layouts. See the [Mac results](docs/audits/lenia-custom-course.md).
Physical mobile validation remains open.

## Expanded Lenia (unreleased)

[Phase 5](spec/lenia-expanded.md) adds multiple kernels and coupled channels
to Classic in both libraries and the Unity app. The [audit](docs/audits/lenia-expanded.md)
covers 357 Expanded records, all 530 Classic creatures and portable network edits.

## Lenia research (unreleased)

[Phase 8](spec/lenia-research.md) adds 36 volumetric Classic creatures,
a two-channel Flow training task and paired replays. Python also exposes
directional derivatives for smooth scalar 2D Classic steps. See the
[compatibility and training results](docs/audits/lenia-research.md).
Larger obstacle sets and physical mobile testing remain open.

## Lenia throughput (unreleased)

[Phase 7](spec/lenia-performance.md) reuses transforms and trial storage,
limits search workers by memory and schedules interactive Lenia work by
cost. The [benchmark and compatibility report](docs/audits/lenia-performance.md)
covers Classic, Expanded and Flow. Sustained physical mobile measurements
remain open.

## Flow-Lenia environments (unreleased)

[Phase 6](spec/lenia-flow.md) adds coupled transport and local rule populations
to Python, .NET and Unity. Both apps support wall and resource editing,
replay, controlled trials and diffusion search. The [audit](docs/audits/lenia-flow.md)
covers the Plantec and Chan reference fields and long-run mass conservation.

## Future work

- Fractals: progressive refinement with cancellation in the playground; optional
  numba kernels; BLA for Julia and the Burning Ship; the Burning Ship past 1e290.
- Zoom movies: log-polar strips, rotation, and motion blur (spec/zoom.md, "Not yet");
  rendering movies in the .NET port, where the Unity app would use them.
- Evaluate demand and memory costs before extending Lenia beyond 3D.
- Boids spatial hash for larger flocks and MP4/GIF export buttons in the playground.
- A pattern catalog: a builder's parts bin and starters for every new family, which
  the apps' zoo categories and search would draw on; then builder conveniences that
  make the library a stronger substitute for scripting.

## Cross-cutting rules

- Nothing merges without its spec page and vectors.
- The playground consumes only the public API — if the playground needs a hack, the API is wrong.
- Pure-NumPy stays the reference implementation; numba/GPU paths must match it within tier tolerance.
