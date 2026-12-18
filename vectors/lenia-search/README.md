# Orbium discovery fixture

Use [search version 1](../../spec/lenia-search.md) with the
[Chan catalog](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals.json)
at zero-based row 9, `chan-5eee3cb8e158551d`, Orbium virtualis O2v, T = 320.
The two O2v records have different starts. The [license](../lenia-experiments/orbium-256/LICENSE-Chan.md)
and [source hashes](../lenia-experiments/orbium-256/manifest.json) apply.

- Center the decoded Board on a 256 × 256 torus. Use a 3 × 3 grid with
  default ranges μ from 0.04 through 0.06 and σ from 0.003 through 0.005.
  Use seed 42, batches of three, one evolutionary round, cell mutation on,
  objective mover and one validation seed (17). Each grid point uses the
  identical start. Each of the three offspring changes a single cell.
- [orbium.csv](orbium.csv) records the 12 proposals and scores. The edit
  is a zero-based flat cell index and the value is absolute. −1 means no
  edit or no parent. Score is the lower of the two trial scores. The other
  measurements describe the primary trial. In increasing bin order the
  winners are 5, 2, 8, 9, 10, 0, 6 and 4.
- [orbium.zip](orbium.zip) contains 120 row-major little-endian binary64
  fields named `{id}/{base|validation}/{generation}.f64`. For each CSV row,
  set R, m, s and T = 1/dt on the original rule, apply the optional cell
  edit, then generate a separate validation start using stream 4. Run
  [Chan’s Board and Automaton](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/LeniaNDKC.py#L75-L504)
  with NumPy on CPU, one channel and one kernel. Record each trial after
  4, 6, 8, 10 and 12 calls to `calc_once()`. The warm-up is four steps.
  Chan supplies the states. Heaton Life defines tracking and fitness.

Python, .NET and Unity EditMode compare these files in their search tests.
To override the Unity reference file, set `HEATON_LIFE_LENIA_SEARCH_REFERENCE`
to the absolute path of `orbium.zip`. See the [audit](../../docs/audits/lenia-search.md)
for a longer experiment.
