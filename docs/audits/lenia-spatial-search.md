# Extended Flow and 3D discovery on macOS

**Phase 9E · December 18, 2026 · local development builds**

[Extended Flow](../../spec/lenia-flow-search.md) and [3D Classic](../../spec/lenia-volume-search.md)
use the same candidate scheduler, scoring and replay rules as the other
Lenia searches. Both native ports support [HSEARCH4](../../spec/lenia-search.md#portable-search-archives).
Unity embeds the two .NET assemblies. PyQt uses the Python package.

## Reference comparisons

We used the [pinned Chan CPU model](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python)
for Classic and the [pinned Plantec model](../../vectors/lenia-flow-environments/README.md)
for Flow. The criterion was exact starting fields and at most 10⁻⁶
absolute error per evolved value. The maxima below round up.

| Input | Coverage | Largest absolute field error |
| --- | --- | ---: |
| [Classic catalog](../../spec/lenia-catalog.md) | 530/530 starts and resets, 543 evolved fields | 1.44 × 10⁻¹³ |
| [Classic optimizers](../../vectors/lenia-optimization/README.md) | 132 fields at update 12 | 4.17 × 10⁻¹⁴ |
| [3D catalog](../../vectors/lenia-volume/README.md) | 36/36 center trials, one update at 64³ | 8.88 × 10⁻¹⁴ |
| [3D search](../../vectors/lenia-volume-search/README.md) | 60 full fields at update 6 | 1.30 × 10⁻¹³ |
| [Extended Flow search](../../vectors/lenia-flow-search/README.md) | 4 cases at updates 0, 1, 5 and 10, including embedded strengths | 5.27 × 10⁻¹⁴ |

The Classic count includes 402 specimens with more than one ring.
Expanded remains a separate set of 357 records. The 19 packaged regression
tables from the previous discovery audit were byte-identical. The standalone
macOS player checked all 530 starts and 543 fields, ran the 36 catalog
volume searches and restored saved worlds on a second launch.

To check the proposed fields, we rebuilt the 3D and Classic fixtures
with Chan’s original Board and Automaton and compared every ZIP entry.
The Heaton-Life optimizers supply the proposals. The external models
supply the field values. Scores, lineage, shape tests and event handling
are tested against the shared Heaton-Life contracts. Flow walls,
resource schedules and search policy are not covered by Chan's catalogs.

## Reproduce the app exchange

Run the commands in the [exchange guide](../../vectors/lenia-optimization/README.md#3d-and-extended-flow-exchange).
The Python example in the [introductory notebook](../../python/examples/heaton_life_intro.ipynb)
and the [.NET example](../../dotnet/README.md#search-3d-classic-and-extended-flow)
use the same short searches. Start with a 3 × 3 CMA-ME grid, search seed
42 and selection seed 17. Combine mover, oscillator and replicator scores
with weights 3, 2 and 1. Measure speed and mass on an adaptive 5 × 5 map.
Resume at nine proposals and evolve four offspring with sparse edits.
Each trial takes eight steps with two steps of warm-up and a cadence of two.

| Start | Winner | Occupied bins | Largest score difference |
| --- | ---: | ---: | ---: |
| Diguttome saliens at 32³ | #10 | 12 | 5.45 × 10⁻¹⁵ |
| Two-channel published Flow course, layout 3 | #12 | 9 | 2.23 × 10⁻¹⁶ |

The local NuGet build and Unity produced identical completed archive bytes.
Reopening both results in PyQt preserved the candidates, ancestry, original
and perturbed starts, map positions, elite IDs and winners. PyQt saved
and reopened each Zoo entry. Unity exported a full starting world and
promoted the result without overwriting the source. For the center
candidate (#4) all seven challenge arms at 8 and 16 steps agreed within
7.51 × 10⁻¹⁴ across the two languages. An additional set of 35 checkpoint
transfers included noncubic grids, blocked boards, different mixing modes,
nonzero clocks and unsigned seed limits.

## Interpretation and limits

- A short search ranks leads. It cannot establish long-term survival,
  replication or novelty. Rerun promising candidates at longer horizons.
  Inspect the Flow mass ledger alongside motion and shape.
- The 3D model is single-channel Classic on a torus. The optimizer changes
  μ and σ for one interaction and can edit starting densities. Kernel
  geometry, transport parameters, sources and event schedules stay fixed.
- The 3D gallery shows projections. All three axes contribute to motion,
  26-neighbor connectivity, shape comparisons and voxel counts.
- In Unity, use **Export start…** for an entire Flow experiment or 3D
  world. A cropped 2D Zoo entry would lose the environment or depth.
  Retain the search archive for continued optimization.
- All runs used the Mac. Phone and tablet layouts were simulated in Unity.
  Device performance, memory pressure and thermal behavior remain unmeasured.
