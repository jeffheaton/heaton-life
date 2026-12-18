# Flow-Lenia and environmental experiments

[Lenia](lenia.md) · [Portable experiments](lenia-experiments.md) · [Reference fields](../vectors/lenia-flow-environments/README.md)

Flow-Lenia moves existing matter. With no external edits, sources or sinks, the total mass of **each channel** must remain constant to relative error 10⁻⁹. Raw densities are finite and nonnegative and can exceed one. A completely empty channel stays empty until a source adds mass. Use binary64 arithmetic and compare evolved reference fields to absolute tolerance 10⁻⁶ per cell. Never renormalize the board to pass a conservation check.

## Transport

Use the channel-major layout and ordered interactions of [Expanded Lenia](lenia-expanded.md). Let C count density planes, K count interactions and N be width × height. An interaction connects exactly one source plane to one destination plane. For each step, read all inputs from the old world. Use zero-based (x, y) coordinates with x increasing to the right and y downward.

1. Convolve each source with its normalized kernel on the torus. For each interaction k, evaluate Gaussian growth g with its own mean and width. Add hₖ × g to the destination affinity U. When local parameters are enabled, the source of hₖ is the parameter field Pₖ at the location where g is evaluated. Sum contributions without dividing by incoming strengths.
2. Let S be the sum of all density planes. For destination c, use α = clip((A꜀ / θ)², 0, 1). Its velocity is F꜀ = (1 − α) ∇U꜀ − diffusion × α ∇S. For the embedded Plantec profile clip each velocity component to ±cap here. In every case the displacement is clip(dt × F꜀, −cap, cap), component by component.
3. Send the old cell's mass to the displaced center with a uniform square footprint of half-width s. The fraction received at a destination center a distance (dx, dy) away is L(dx) × L(dy) / (4s²), where L(d) = clip(0.5 + s − |d|, 0, min(1, 2s)). With s = 0.5 use the original bilinear fractions and corner order. Accumulate every contribution before committing the next density and parameter fields.
4. On a torus wrap target indices. With a wall boundary, clamp each displaced center in cell-index coordinates to [s − 0.5, dimension − 0.5 − s]. The boundary setting controls transport. Kernel convolution remains periodic. The gradient stencil is specified by the profile, independent of transport boundaries.
5. Apply scheduled events and resource rates to the resulting densities before advancing the generation.

### Which model is implemented?

The [Flow-Lenia paper, equations 5–7](https://arxiv.org/pdf/2212.07906) describes affinity-driven advection, a density-dependent opposing term, Sobel gradients and overlap of a displaced distribution with each target cell. Equation 5 uses total concentration for its weighting. We follow the [pinned implementation](https://github.com/erwanplantec/FlowLenia/tree/dce428c6b0c5079a06e5606fb7b5ac1fe1323bc5/flowlenia) where its numerical choices differ from the paper. The same transport update serves both profiles.

| Choice | Existing defaults | Plantec reference settings |
|---|---|---|
| Kernel | One exponential Classic ring. Extended central rules can use multiple weighted ring profiles. | Three Gaussian bumps with coefficients b from the interaction, centers a = (0.25, 0.5, 0.75) and denominators w = (0.04, 0.04, 0.04). |
| Gradient | Centered periodic difference, divided by two | Unscaled Sobel with zero padding, including for toroidal transport |
| Density weight | θ = 2, one channel | [Ordinary](https://github.com/erwanplantec/FlowLenia/blob/dce428c6b0c5079a06e5606fb7b5ac1fe1323bc5/flowlenia/flowlenia.py#L80-L102) uses θ = C. [Embedded](https://github.com/erwanplantec/FlowLenia/blob/dce428c6b0c5079a06e5606fb7b5ac1fe1323bc5/flowlenia/flowlenia_params.py#L81-L108) uses θ = 2. Both use each channel’s density in α and the total density gradient in F. |
| Displacement | dt = 2, cap = 0.9 | dt = 0.2, cap = dd − s. The embedded variant also clips F before applying dt. |
| Footprint and boundary | Unit square, torus | Square of side 2s. The fixtures use dd = 3 and s = 0.65, testing both torus and wall. |

For the Plantec profile measure distance on the shortest toroidal offset. Let d = distance / (radius × radius_scale), with effective radius equal to upstream R + 15. Multiply the sum of bᵢ exp(−(d − aᵢ)² / wᵢ) by 0.5 × (1 + tanh(5 × (1 − d))) and normalize the **entire** kernel to unit mass. The Sobel x derivative sums the differences between right and left neighbors in three rows with weights (1, 2, 1). Transpose this stencil for y. Upstream allows random centers and widths. This profile pins them and leaves b, radius scale, growth, strength, θ, dt and diffusion configurable.

### Local populations

A population shares the kernel graph and transport settings with the world. It carries a vector of K local strengths. Different populations can share one density plane. At a target, let qᵢ be the mass arriving from source cell i summed across all density planes. Contributions from a single source are grouped before mixing.

- With `none`, use the global strengths. There is no parameter payload.
- With `average`, use Σ qᵢ Pᵢ / Σ qᵢ. This implements conservative mass-weighted blending. The pinned upstream `avg` branch overwrites density with a reduction of the parameter array, so it is excluded from compatibility claims.
- With `softmax`, use the [reference deterministic embedding](https://github.com/erwanplantec/FlowLenia/blob/dce428c6b0c5079a06e5606fb7b5ac1fe1323bc5/flowlenia/reintegration_tracking.py#L108-L123). Replace qᵢ by exp(qᵢ) − 1 in the weighted mean and add 10⁻¹⁰ to its denominator.

A vacuum has a zero parameter vector. New occupied cells use the global strengths unless explicit local values are supplied. Placement blends the added and original vectors by mass. Removal retains the current vector while any mass remains. The identity diagnostic uses the first local strength divided by the sum of local strengths, or zero when the denominator vanishes. Display scaling never enters transport.

## Environment and replay

An internal wall excludes matter. Painting over matter records its removal and clears parameters and resource rates there. Removing a wall leaves an empty cell. For each source-to-destination contribution, trace the unwrapped integer offset (dx, dy) before wrapping. Let m = max(|dx|, |dy|). For i from 1 to m, inspect offsets floor(i × delta / m + 0.5) on each axis. A blocked path returns that contribution to its source. This also stops jumps over a one-cell barrier. Walls obstruct transport. Convolution still samples across them.

Replacing raw density preserves local strengths where matter remains. Clear them where the replacement creates a vacuum and initialize newly occupied cells with the global strengths. Reject a replacement that puts matter on a wall. To transfer a complete experiment use the version 3 file.

A schedule retains at most 128 events in stable generation order. An event labeled g runs during the transition from g to g + 1, after transport. Coordinates and channel indices must be valid. An `inject` event adds the specified nonnegative mass to one cell, using the global strengths. A `drain` removes at most the available mass. A `noise` event draws one [PCG32](rng.md) value per cell from its own seed, sequence zero, in row-major order. Multiply the unsigned draw by amount / 2³². Consume the draw at blocked cells and skip adding it. Finally apply each signed resource rate on channel 0, with the same source and sink rules. A wall cannot carry a resource. Keep a running total of actual injections and removals. The mass residual over a run is final mass − initial mass − newly injected mass + newly removed mass.

For a search over growth parameters in a captured world, use
[Flow creature search](lenia-flow-search.md). Keep the current density,
local parameter fields and environment together. The separate diffusion
sweep below answers which transport setting performs best on fixed layouts.

## Controlled scenarios and search

Run from an independent copy of the complete current world. Keep the original unchanged. The control retains the starting walls and resource rates and omits scheduled disturbances. The treatment uses the schedule and the selected extra layout. `open` adds nothing. The other layouts add a vertical barrier at floor(width / 2) with an opening where |y − center| ≤ floor(height / 8). Upper, lower and center openings use floor(height / 4), floor(3 × height / 4) and floor(height / 2). Count any mass removed by the new barrier in the treatment ledger. Compare the two worlds after each of 1 to 100,000 steps.

| Objective | Definition |
|---|---|
| Robustness | Mean of 1 − Σ abs(A − B) / Σ(A + B) over the steps, using all cells and channels. Two empty fields score zero. |
| Recovery | The same similarity at the final step. This measures resemblance to the undisturbed control. |
| Progress | Reduction in mass-weighted mean distance to a selected target from the initial state to the final treatment, divided by hypot(width, height). Use shortest offsets on a torus. Empty fields use the full diagonal. |

Try diffusion 0.5, 1 and 1.5, in order, on open and upper layouts. Select the highest mean objective, retaining the earlier candidate within 10⁻¹². Only then evaluate that winner on lower and center layouts. Report the two means separately and return the winner at the original starting state. This is a small deterministic search for a transport setting. The [Sensorimotor Lenia experiments](https://developmentalsystems.org/sensorimotor-lenia-companion/) motivate the obstacles, perturbations and targets. They use different dynamics and training procedures.

## Limits and storage

Extended worlds support up to four density channels and sixteen interactions, Gaussian growth, diffusion from 0 to 10, half-width from 0.25 to 1, positive displacement cap up to 8 and positive θ. Require cap + s below half the shorter dimension. Estimate bytes as 8 × N × (2K + 16C + 20 + 3K if embedded, omitting the final 3K otherwise). Reject estimates above 1 GiB. Apps can impose a lower device budget.

A legacy Flow experiment keeps version 1. Extended `lenia-flow` uses the [same header and integrity checks](lenia-experiments.md) with manifest version 3. Include θ as `theta`, a version 1 scalar or version 2 network rule, `transport` with profile, boundary, diffusion, half_width, cap and mixing, and `events` with generation, kind, x, y, amount, seed and channel. The rule, transport and event list apply to current and reset together.

The two individually hashed payloads contain, in order, C density planes, K parameter planes when embedded, one 0/1 wall plane, one signed resource plane, then injected and removed counters. Each plane has N little-endian binary64 values, row-major. Enforce the existing limit of 4,194,304 doubles per payload. Reject bad geometry, invalid metadata, nonfinite fields, negative density or parameters, matter or resources on a wall, parameters in vacuum, bad digests or trailing data before replacing the live world. Replay restores the complete reset payload and its generation.
