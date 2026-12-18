# Expanded Lenia CPU fixtures

[chan.zip](chan.zip) contains four single-record JSON inputs and exact CPU
fields from Bert Chan’s [LeniaNDKC.py](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/LeniaNDKC.py)
at revision `adfc542939266de7f4bb7ebb552e8499701ee107`. Inputs are record
zero in the corresponding [found files](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python/found).
© 2018 Bert Chan. See the [MIT license](../lenia-experiments/orbium-256/LICENSE-Chan.md).

| Record | Channels | Kernels | Purpose |
|---|---:|---:|---|
| 212-000 | 1 | 2 | Multiple responses on one plane |
| 221-000 | 2 | 4 | Bidirectional coupling |
| 231-000 | 3 | 9 | All ordered source and destination pairs |
| 233p-000 | 3 | 15 | Multiple weighted inputs, scaled radii and differing T values |

Use a 128 × 128 torus and the original crop. Each `<record>-<generation>.f64`
file contains C contiguous planes of row-major little-endian doubles. Match
generation 0 exactly, then compare each cell at generations 1 and 10 within
1e-6 absolute error. Reset restores generation 0 exactly. Run the Python
interaction tests, .NET LeniaExpandedCoreTests or Unity LeniaExpandedReferenceTests.

For the larger 357-record replay see the [audit](../../docs/audits/lenia-expanded.md).
