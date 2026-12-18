# Observing and comparing Lenia worlds

For a network, select one interaction to inspect and one channel to measure. See [Expanded Lenia](lenia-expanded.md).

This contract applies to [all three variants](lenia.md). It defines Heaton Life’s measurements. The Classic field oracle is [Bert Chan’s CPU update](lenia-catalog.md#complete-reference-check). The tracker operates on the resulting fields independently of Chan’s analyzer.

## One update

Python exposes `preview_step()` and `step_diagnostics()`. In .NET, allocate one `LeniaDiagnostics(width, height, flow)` and pass it to `Preview` or `StepObserved`. A preview leaves the field, generation and reset point intact. An observed step advances exactly once through the same update as a normal step. Python returns detached read-only arrays. .NET overwrites the caller’s buffers on their next use. Observe only at a settled generation boundary.

| Python / .NET | Units and observation point |
|---|---|
| `input_generation` / `InputGeneration` | Generation g before the update |
| `state` / `Current` | Raw cells A at g |
| `kernel` / `Kernel` | Normalized weights K, wrapped offset (0, 0) at the first element |
| `potential` / `Potential` | Circular convolution K ∗ A before a scratch buffer is reused |
| `growth` / `Growth` | Proposed signed response G(U) before clipping, relaxation or transport |
| `change` / `Change` | Actual next − current, per step. Multiply Chan’s rate of change by dt to compare. |
| `next_state` / `Next` | Field at g + 1 |
| `velocity_x`, `velocity_y` / `VelocityX`, `VelocityY` | Flow force in cells per simulated time unit, before multiplying by dt and limiting displacement |
| `transported` / `Transported` | Flow mass after redistribution and before external transfers. [Scheduled events and resource rates](lenia-flow.md#environment-and-replay) can make the next field differ. |

Every plane is row-major binary64 with x fastest, indexed by row then column. The extra planes are absent in Python and empty in .NET outside Flow. Kernel plots use the sampled radial profile. Inspectors can center the kernel on screen. Display scale defaults to max(1, largest absolute value). Fit mode uses the largest absolute value or 1 for a zero field. For unsigned display, clamp value / scale to [0, 1]. Signed display maps zero to 0.5 and ±scale to 1 and 0. These operations affect presentation only. Flow density can exceed one and contributes its entire value to mass.

The periodic measurements below apply to Classic, Asymptotic and toroidal
Flow. With wall-bounded Flow, automatic tracking uses the [bounded
convention](lenia-validation.md#tracker-topology). The divider crossing
diagnostic uses actual positions at every update. Its clock starts at the
captured field, even when the world already has a nonzero generation.

## Sampling and units

Start a tracker with the current field and elapsed time zero. Observe every subsequent generation to integrate the dt that produced it. Emit the first sample, then every N generations from that point, independently of playback rate, display refreshes and transport batch size. Within a constant rule an observer may advance up to the next scheduled boundary in one call. Increment the zero-based revision when physical parameters change. Reset the tracker at a discontinuity, including a seek or new starting field. A captured trace supplies increasing generation and elapsed time explicitly to `measure` / `Measure`. Its first dt is zero. Later values are the elapsed differences divided by the corresponding generation differences.

| Measurement | Definition |
|---|---|
| Mass, peak | Sum and maximum of the complete raw field |
| Area | Number of samples strictly above the nonnegative threshold, initially 0.05 |
| Extinct, runaway | Area is zero, or area / total cells reaches the specified fraction, initially 0.8 |
| Centroid | Circular mean of each coordinate weighted by max(value, 0), in cell coordinates. Use angles 2πx / width and 2πy / height. Return unknown when there is no weight or either mean resultant length is at most 10⁻⁶. |
| Displacement | Accumulate shortest signed coordinate changes from the first valid center. Restart at zero after an unknown center. |
| Speed, heading | Length of that step’s displacement divided by elapsed time since the previous sample, and atan2(Δy, Δx). Both need two consecutive valid centers. Heading is unknown at rest. |
| Axis, spin | Major axis of the positive-weight second moments about the wrapped centroid, modulo π. Spin is the shortest directed change in this axis per unit time. |

Positive x points right and positive y down. Angles are radians. For extent L take the shortest offset in [−L/2, L/2). Resolve ties within 10⁻¹⁰ toward −L/2 and snap offsets within 10⁻¹⁰ of zero to zero. A step spanning more than half the torus can alias. Increase sampling frequency for fast motion.

Using minimum-image offsets, compute the second moments xx, xy and yy. The axis is half atan2(2xy, xx − yy), reduced to [0, π). It is unknown for a missing center, zero trace, or anisotropy hypot(xx − yy, 2xy) / (xx + yy) at most 10⁻⁶. Report no angular velocity across an unknown axis.

## Bodies and recurrence

Occupied cells form eight-connected components across both seams. Label in row-major discovery order. Count overlapping occupied cells between the previous and current samples. Match pairs greedily by descending overlap, then ascending prior ID, then new scan order. A body has at most one successor with the same ID. Assign fresh IDs starting at 1 to unmatched bodies. Splits list prior IDs with multiple overlaps, merges list current IDs with multiple predecessors. Fast motion with zero overlap gives a fresh ID. The centroid and orientation summarize the field as a whole.

Estimate a **mass period** within the latest 128 samples of one revision. Require six samples, at least two rises and two falls, and four direction reversals ignoring flat intervals. Test lags from 2 through floor(n / 3). For i from the lag through n − 1, sum squared differences between mass at i and at i − lag. Divide by the sum over those i of squared deviations from the whole window mean. Ignore denominators at most 10⁻²⁰. The score is one minus this ratio. Use the highest score at least 0.9, preferring the shorter lag within 10⁻¹⁰. Report the corresponding elapsed interval ending at the latest sample and the score as confidence. Otherwise both are unknown. A high score describes a recurring mass signal. Shape, motion and survival can still vary.

## Controlled comparisons

`LeniaComparison` duplicates the same immutable current cells and generation into two independent worlds. A keeps the source rule. B may match A or change one physical setting, counting an ordered ring vector as one. Reset restores both chosen rules, both captured fields and both time origins. Advance both through the pair API.

Generation alignment advances both by the requested count. Time alignment advances A by that count and B to its first available generation at or beyond A’s elapsed time. Use a tolerance of min(10⁻¹², dtB × 10⁻⁶). Reuse B if already there. Report both actual times. The libraries reject one request exceeding a million B steps. The live comparison controls limit the ratio to 256 B steps per A step.

For cross-variant research, `from_field` / `FromField` accepts an explicit finite rectangular [0, 1] field at least 5 × 5 with no specimen identity. Start both at generation zero. The default common settings are radius min(13, floor((shorter side − 1) / 2)), a single exponential ring, Gaussian growth, μ = 0.15, σ = 0.017, dt = 0.1 and θ = 2 for Flow. Zoo items retain their family.

## Interchange and checks

Use `lenia_csv` / `LeniaTracker.ToCsv` for invariant UTF-8 CSV. The header gives generation, elapsed, dt, cadence, family, specimen ID, seed, revision, thresholds, measurements, component count and IDs, events, flags, units and an optional arm. Unknown values are empty. ID lists use semicolons. Boolean flags use 0 and 1. Units are `cell|sim_time|rad`. Keep the [portable experiment](lenia-experiments.md) with the CSV to recover the full starting state and rule.

The [shared fixtures](../vectors/lenia-behavior/README.md) cover a seam crossing, known oscillation and both Orbium runs. See [validation results](../docs/audits/lenia-behavior.md) for catalog checks and limitations.
