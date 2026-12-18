# Expanded Lenia

[Classic Lenia](lenia.md) accepts an ordered list of interactions on a two-dimensional torus. For example, open Bert Chan’s Found #16 with `expanded_example(3)` in Python or `LeniaExpanded.Example(3)` in .NET. It has one kernel for each of the nine ordered pairs of three channels. To see the effect of the connection from 0 to 2, set its strength to zero on an independent copy, advance both copies by 20 generations and compare the mass of channel 2.

[Reference checks](../docs/audits/lenia-expanded.md) · [Shared fixtures](../vectors/lenia-expanded/README.md) · [Python](../python/README.md) · [.NET](../dotnet/README.md) · [Unity](../docs/manual-app.md#expanded-lenia)

## One synchronous step

Each channel is a plane of finite binary64 cells in [0, 1]. Store C planes contiguously in channel, row, column order. The zero-based offset of (c, x, y) is `(c * height + y) * width + x`. Python exposes shape `(C, H, W)` for C > 1 and retains `(H, W)` for a single channel, even with multiple kernels. In .NET, `State` contains all planes. Python `channel(c)` and .NET `Plane(c)` address one plane. A frame of one plane is still two-dimensional.

All interactions read the same input. Compute each used source transform once. Cache each sampled kernel spectrum by geometry, radius, scale, profile and ordered bands. The destination and growth settings do not change the spectrum. For each interaction i from channel s to d, in stored order, compute

```text
U_i = inverseFFT(FFT(A_s) * FFT(K_i))
G_i = growth(U_i, m_i, sigma_i, gn)
D_d += (dt * h_i) * G_i
H_d += h_i
```

For positive H, set `next_d = clip(A_d + D_d/H_d, 0, 1)`. A destination with no input or zero total strength retains its previous values exactly. A zero-strength edge can still be inspected. Commit all planes together. Normalization occurs after nonlinear growth, once per destination. Clipping occurs only after adding the combined increment. A single edge with unit scale and strength and a Classic profile uses the original rule representation and this same update.

The [inspector](lenia-behavior.md) returns the selected interaction’s kernel, potential, response G and contribution `(dt * h_i) * G_i / H_d` (zero if H is zero). Aggregate growth is the strength-weighted average. Applied change is `next − current`, so it can differ from summed contributions at a clipped cell. A preview changes neither the field nor the clock.

## Rule and Chan JSON

Use the [pinned 2D Board and Automaton](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/LeniaNDKC.py#L428-L499) convention. The interchange unit is one UTF-8 object up to 4 MiB. Metadata consists of optional `code`, `name` and `cname`. A `>` heading is not a creature. Accept an ordered `params` array with 1–64 interactions and a `cells` array of 1–8 equal-size [Chan RLE](lenia-catalog.md) bodies. A single body may also be a string. Center all planes on the same torus with the same top-left offset, rounding down. Preserve zeros in both bands and planes.

| Chan field | Meaning |
|---|---|
| `c` | Pair [source, destination], both zero-based and in range. Only one-channel input may omit it. |
| `R`, `T` | Common integer base radius ≥ 2. Every T is positive. Use dt = 1 / first T, even if later T values differ. Export the effective T on every row. |
| `r`, `h` | Positive radius multiplier and nonnegative strength, each defaulting to 1. |
| `kn`, `b` | Per-interaction kernel profile and one to 64 ordered decimal or fractional weights. At least one weight must be positive. |
| `m`, `s`, `gn` | Per-interaction mean and positive width. Use one shared growth selector, 1 polynomial, 2 Gaussian or 3 step. |

Use the Classic radial equations with distance divided by R and support strictly inside r. Split this interval into equal bands and apply each weight to the within-band coordinate x. Profiles 1–3 follow [Classic](lenia.md). Profile 4 is a staircase, 0.5 for x < 0.25, 1 for 0.25 ≤ x ≤ 0.75 and 0 otherwise. Normalize each sampled kernel to unit mass. Reject zero or nonfinite mass, invalid indices, incompatible growth selectors and unsupported fields.

Require `2 * R * max(1, r) + 1` to fit the shorter side for every interaction. Estimate simulation bytes as `8 * W * H * (2 * interactions + 6 * C + 8)`. Diagnostics add `8 * W * H * (4 * C + 4)`. This estimate excludes application objects, history and concurrent experiments. Reject Expanded simulations estimated above 1 GiB. Devices can impose a smaller budget. Validate the complete network before replacing a live rule. The number of channels stays fixed during in-place edits.

In Python use `read_expanded_specimen`, `read_expanded_lenia` and `write_expanded_lenia`. In .NET use `LeniaExpanded.ReadSpecimen`, `Read` and `Write` in HeatonLife.Lenia.IO. Export one common rectangle in all channels, rounded to eight bits as in Classic. The Classic collection importer and its 530 identifiers remain separate. A single Expanded record is different from an upstream notebook or a comma-separated list of records.

## Editing, display and storage

- A channel tab selects the editable plane. Painting changes just that plane. A direct stamp requires matching channel counts, even when adopting the specimen rule. A rule change and the stamped cells form one undoable edit.
- Solo displays one channel through the selected color map. Composite converts each cell v to `clip(v / scale, 0, 1)` with a positive display maximum per plane, default 1. For multiple channels, add multiples of red, green, blue, yellow, magenta, cyan, white and orange (1, 0.5, 0) in order. For a single plane use white. Clamp each component, multiply by 255 and round half up. Display settings never affect stored values, measurements or search.
- The [experiment](lenia-experiments.md) header remains `HLENIA1\n`. Simple profiles retain version 1. Networks use manifest and rule version 2 in the Classic family. The rule contains `radius`, `channels`, one of `T` or `dt`, and ordered `interactions`. Each row contains `source`, `destination`, `radius_scale`, `strength`, `kernel_id`, `growth_id`, `mu`, `sigma` and `weights` as a string. Both current and reset fields contain C × H × W little-endian doubles, at most 4,194,304 values each. Keep the original 64 KiB manifest and 4,096 per-side limits. Checksums cover every plane.
- A history frame, saved experiment or Unity Zoo capture keeps the complete network and all planes regardless of solo selection. The [behavior tools](lenia-behavior.md) measure a selected channel and simulate the whole network in both comparison arms.
- [Search](lenia-search.md) varies the selected interaction and scores the selected channel. Perturbations and sparse mutations use that channel. Store an absolute planar cell offset. An Expanded archive starts with `HSEARCH2`. After the embedded control, write the channel then the interaction index as two little-endian signed 32-bit integers. The scoring version remains 1. Classic scalar archives retain `HSEARCH1` with both indices implicitly zero.

The scope is deterministic 2D Classic dynamics with hard clipping. Asymptotic retains its single-plane rule. [Flow-Lenia](lenia-flow.md) defines separate transport semantics for coupled planes. Higher-dimensional records, noise, alternate integrators and automatic interpretation of mixed text files are outside this format.
