# Plantec Flow-Lenia reference fields

[plantec-fields.zip](plantec-fields.zip) contains four small experiments and raw CPU arrays. The reference is [Erwan Plantec’s JAX implementation](https://github.com/erwanplantec/FlowLenia/tree/dce428c6b0c5079a06e5606fb7b5ac1fe1323bc5) at commit `dce428c6b0c5079a06e5606fb7b5ac1fe1323bc5`. These are deterministic inputs to the original model classes. They do not reproduce the random initializations from the example notebooks.

| Start | Density planes | Affinities | Test |
|---|---:|---:|---|
| single | 1 | 1 | Asymmetric interior crop and a torus seam |
| coupled | 2 | 4 | Both cross-channel directions, distinct growth and scales |
| embedded | 2 | 4 | Two spatially varying parameter vectors, deterministic softmax mixing |
| boundary | 1 | 1 | Same start as single, confinement at the edge |

Each `<name>.hlenia` is a [version 3 starting state](../../spec/lenia-flow.md) assembled independently of the implementations under test. Read each `<name>-<step>.f64` as little-endian binary64 in channel, row, column order on a 64 × 64 grid. For the embedded case also check `embedded-<step>-p.f64` in interaction, row, column order. Require exact starts and resets and absolute errors ≤ 10⁻⁶ at generations 1, 5 and 10. Check mass per channel to 10⁻⁹ relative error.

## Reproduce

Use Python 3.12 in a separate environment with JAX and jaxlib 0.5.3, NumPy 2.2.6, Equinox 0.11.12, jaxtyping 0.3.2 and Matplotlib 3.10.3. Run `python generate.py /path/to/pinned/FlowLenia` from a scratch directory with the generator copied there. It verifies the upstream modules by SHA-256, invokes the original JAX kernels and integrator on CPU with 64-bit fields, and writes a fresh archive. Compare the extracted entries. No Python or .NET Heaton-Life engine generates the reference arrays.

The original single-channel mass and aggregation controls remain in [lenia-flow](../lenia-flow). These additional experiments do not replace their bytes or tolerances.
