# Lenia research and compatibility

**All 530 original Classic creatures remain compatible.** The separate 3D
catalog adds **36** specimens. The fitted Flow rule beat the fixed baseline
on each of three held-out layouts, although it failed to get meaningful
mass through the opening in a more difficult stress case.

These results cover local development builds on an Apple M5 Max Mac,
macOS 26.7.3, December 17, 2026. The tests used Python 3.12, NumPy 2.5.1,
.NET 10 and Unity 6000.5.0f1. The standalone Mac player used Mono with
HeatonLife.Core 1.3.0+2a10e2802e4a-dirty. No mobile device or simulator
was used. See the [specification](../../spec/lenia-research.md),
[desktop instructions](../manual-app.md#explore-a-3d-creature) and
[mobile layout instructions](../manual-mobile.md#explore-a-3d-creature).

## Independent reference fields

| Source | Exact starts | Evolved fields | Largest absolute density error, rounded up |
| --- | ---: | ---: | ---: |
| [Chan’s Classic catalog](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals.json), 256² | 530/530 | 543/543 | 1.44 × 10⁻¹³ |
| [Chan’s volumetric catalog](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals3D.json), 64³ | 36/36 | 36/36 | 8.88 × 10⁻¹⁴ |
| [Chan’s Expanded examples](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python/found), 128² | 357/357 | 369/369 | 1.10 × 10⁻¹³ |

The maximum allowed absolute error was 10⁻⁶ per cell. Every record was
checked at generation one. The 2D Classic and Expanded sets also include
13 and 12 generation-ten fields respectively. The Classic set includes
402 multiring creatures and both step profiles. For the separate 3D set,
the [generator](../../vectors/lenia-volume/README.md) checks both source
hashes, then uses Chan’s CPU Board and Automaton to place and update each
specimen. It skips the 11 headings in the original 47 rows.

The [independent Flow reference](https://github.com/erwanplantec/FlowLenia/tree/dce428c6b0c5079a06e5606fb7b5ac1fe1323bc5)
covered 16 density fields at generations 0, 1, 5 and 10 across four cases,
including four embedded parameter fields. Maximum density error was below
5.27 × 10⁻¹⁴. Separate environmental tests cover 48 irregular boards, six
closed runs, 12 layouts and three search objectives. See the earlier
[Flow audit](lenia-flow.md) for the scope of the reference.

## Volumes and persistence

Python, .NET, Unity Editor and the standalone Mac player checked all 36
initial hashes and first updates. The worst voxel error was 3.05 × 10⁻¹⁵
or less in Python and below 8.88 × 10⁻¹⁴ in the other runtimes. Tiny
toroidal worlds, including odd sizes, also passed direct convolution tests.

For each specimen both libraries exchanged Chan JSON at original byte
precision and passed native saves in both directions. The current and
reset fields survived without any change in their bits. On identical
generation-one input bytes, all **108** plane comparisons agreed exactly
for the slice at index 32, the maximum and the front-to-back opacity view.
Version 4 `.hlenia` keeps both fields and clocks. JSON uses 8-bit samples,
requires at least two Z layers and loses precision on continuous states.

The two apps provide linked XY, XZ and YZ views and an axis-aligned
projection. They reject a planar paste. Only single-channel, single-kernel
3D Classic is supported. The memory estimate includes depth, and the apps
reserve space for history. A 64³ reference result says nothing about the
speed or memory available for a larger volume. Free camera rotation, 4D,
volumetric Flow and multichannel volumes are outside this profile.

## What the fitted rule learned

The [course](../../vectors/lenia-course/README.md) is a Heaton Life test
of two-channel Flow-Lenia. It has no independent Chan answer. The Python
optimizer used the existing Flow evaluator and ranked 24 combinations of
μ and σ on seeds 11, 23 and 37. The winner uses μ = 0.10 and σ = 0.04
instead of the fixed baseline’s 0.30 and 0.08. Both populations start
from the same seeded cells in each pair. No steering, sensing or injections
are supplied. All other parameters stay fixed.

Score is the reduction in mass-weighted mean distance to the target (50, 32)
after 32 updates, divided by the board diagonal. Crossing is the fraction
of mass beyond the wall at that instant. It does not count earlier crossings.

| Held-out seed | Baseline score | Fitted score | Baseline crossing | Fitted crossing |
| --- | ---: | ---: | ---: | ---: |
| 73 | 0.017916 | 0.038062 | 3.23% | 16.16% |
| 89 | 0.018324 | 0.043507 | 3.67% | 20.49% |
| 107 | 0.018595 | 0.047824 | 4.38% | 30.39% |
| **Mean** | **0.018278** | **0.043131** | **3.76%** | **22.35%** |

The held-out mean score rose **2.36×**. The rule can still move toward
the wall without getting through. On stress seed 131 the gap center is
at y = 16. The score rose from 0.016235 to 0.025664, but just 2.0 × 10⁻²⁵
of the fitted mass reached the far side. This small study establishes
short-horizon improvement on these layouts. It leaves navigation through
unfamiliar obstacles unproven.

Retraining from the installed Python wheel reproduced the candidate table,
the exported start at seed 73 and all 70 reference fields byte for byte.
.NET and Unity Editor replayed each arm on all seven layouts, checking
both channels at generations 1, 8, 16, 24 and 32. The largest absolute
field difference from Python was below 2.98 × 10⁻¹⁴. The largest score
difference was below 6.18 × 10⁻¹⁶. The ordinary version 3 Flow experiment
contains the fitted rule, initial densities and wall. Training runs only
in Python. The two apps can replay the fit and open it for editing.

The separate Python derivative checks use centered finite differences
for all four smooth 2D Classic kernel and growth pairs. They cover input
density, ring weights, μ, σ and time step. The derivative vanishes at
the clipping limits. Step profiles are excluded. The study leaves Flow
transport and the grid search outside the differentiable API.

## Regression checks

| Local suite | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Python and offscreen PyQt | 3,614 | 0 | 7 |
| .NET Release | 3,166 | 0 | 6 |
| Unity EditMode with full Classic fixtures | 1,413 | 0 | 0 |
| Unity PlayMode | 739 | 0 | 12 |

The skips require optional giant HashLife inputs or opt-in Unity screenshot,
layout and timing checks. All 53 Lenia PlayMode tests also passed in a
separate focused run. Mac Editor tests exercised narrow and wide layouts
and the mobile memory budget. No hardware, touch, thermal or IL2CPP
conclusions follow from those checks.

Against the earlier [Phase 7 build](lenia-performance.md), the same-runtime
results matched byte for byte across the 19 comparison tables, including
all 928 previous density checkpoints and the 530 Classic search archive
digests in each library. All 28 native experiments and four search files
in the exchange checks matched. The Mac player also reproduced its eight
generation-24 hashes, Orbium experiment, 102 comparison samples and search
archive. A second launch restored the 3D world including its reset point,
along with the earlier Classic, Expanded, Zoo, search and Flow data.

The player’s first history check initially filled a voxel already at 1.0.
The corrected test verifies a different density before checking undo and
redo. Both launches then passed. This regression run covers the specified
short trajectories and file exchange. It cannot establish long-run
identity across runtimes or architectures.
