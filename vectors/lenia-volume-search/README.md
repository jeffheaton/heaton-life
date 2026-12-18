# 3D creature search

Start with Diguttome saliens (Chan's animals3D.json index 3,
`chan3d-003`) centered on a 32 × 32 × 32 torus. Search μ and σ using
each optimizer on a 3 × 3 sweep followed by two batches of three
offspring. Use the default search and selection seeds, mutate starting
voxels, measure every update to step six without warm-up, and combine
mover, oscillator and replicator scores with weights 3, 2, 1. The five
bins per axis adapt to speed and mass. Resume after candidate count 12.

The [ordinary search](../../spec/lenia-optimization.md) chooses the
proposals. To check the evolution separately the generator reconstructs
the sparse edits from the recorded ancestry and repeats both trials
using [Bert Chan's pinned CPU code](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python)
under the [MIT license](../../python/src/heaton_life/lenia/data/LICENSE.md).
Place `LeniaNDKC.py`, `animals3D.json` and `generate.py` together in
an empty directory and run `generate.py` with the project Python
environment. The generator checks both upstream hashes.

- `search.csv` lists 30 proposals including exact starts, lineage, map
  positions, scores and elite membership.
- `chan.zip` contains 60 independent fields at step six in little-endian
  float64, x fastest. File suffixes 0 and 17 denote original and perturbed
  trials respectively. Require exact initial hashes and check maximum
  absolute error ≤ 10⁻⁶ per cell.
- `challenge.csv` records the [Heaton Life volume checks](../../spec/lenia-volume-search.md)
  for grid center #4 at updates four and eight. Require exact trial
  identity, survival, occupied volume, body count, shape period and
  replication, with absolute tolerance 10⁻⁶ for floating-point metrics.
