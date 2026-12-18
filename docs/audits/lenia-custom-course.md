# Training a Flow rule on custom layouts

**Phase 9F · December 18, 2026 · macOS development builds**

## Reproduce the fit

Open [custom.hcourse](../../vectors/lenia-custom-course/custom.hcourse)
in **Learned course**. Choose **Open .hcourse…** in Unity or **Open…**
in PyQt. Train the six candidates, then compare the baseline and fitted
replays. Export the CSV and the fitted start for layout 1. The
[recipe and generator](../../vectors/lenia-custom-course/README.md)
give the exact inputs. The [course specification](../../spec/lenia-custom-course.md)
defines the evaluation order and file format.

Each of four 32 × 32 starts has two populations, local strengths,
a wall, a source, a sink and a schedule. Capture occurs at generation 1,
after the initial injection. Only seeds 11 and 23 contribute to selection.
The 12 selection trials choose candidate 3 (zero-based), changing σ from
0.08 to 0.04 at μ = 0 on interaction 1. Freeze the rule before the final
eight evaluations.

| Layout | Seed | Role | Baseline progress | Fitted progress |
| ---: | ---: | --- | ---: | ---: |
| 0 | 11 | Train | 0.013614 | 0.016128 |
| 1 | 73 | Held out | 0.012007 | 0.013497 |
| 2 | 23 | Train | 0.013179 | 0.015257 |
| 3 | 131 | Stress | 0.010122 | 0.010390 |

Progress measures the fraction of the board diagonal gained toward
the target in eight updates. The gain on the held-out layout was small.
Its recovery score fell from 0.955 to 0.946. The course tests one
objective at a time. Movement toward a target alone cannot establish
barrier crossing or general navigation.

## Portability and regression results

Python and .NET agreed on all 118 trial rows across the custom example,
the seven-layout demonstration and a .NET-authored three-layout course.
The largest measurement difference was below 10⁻¹³. The demonstration
still selected candidate 4, μ = 0.1 and σ = 0.04.

PyQt, .NET, Unity EditMode, Unity PlayMode and the standalone Mac player
all selected the same custom winner. All four inputs survived export,
including generation, local fields, events and counters. Python reopened
each fitted held-out start exactly. After eight Python updates, the density
and local strengths were identical for all five exports.

| Reference | Coverage | Result |
| --- | --- | --- |
| [Chan Classic](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python) | 530/530 exact starts and resets, including 402 multiring creatures | 543 evolved fields passed, maximum error below 1.44 × 10⁻¹³ |
| [Expanded](../../spec/lenia-expanded.md) | 357 separate records | All passed |
| [Chan 3D](../../vectors/lenia-volume/README.md) | 36 exact starts and first updates | Maximum error below 8.88 × 10⁻¹⁴ |
| [Plantec Flow-Lenia](../../vectors/lenia-flow-environments/README.md) | Four transport cases at generations 0, 1, 5 and 10 | Maximum error below 5.27 × 10⁻¹⁴ |

The absolute field tolerance was 10⁻⁶. Chan supplies the Classic
and 3D reference data. Plantec supplies the independent Flow transport
fields. Course selection, event handling and scores use Heaton-Life
regression tests. All 19 packaged regression tables matched the
[9E run](lenia-spatial-search.md) byte for byte.

The focused runs passed 316 Python tests, 204 .NET tests and 72 Unity
PlayMode tests. The full Unity EditMode run passed 1,429 tests. The
standalone macOS QA player verified the catalog and custom fit on first
launch and restored saved worlds on cold reopen. Testing was Mac only.
Device performance and native file pickers on other platforms remain
unverified.
