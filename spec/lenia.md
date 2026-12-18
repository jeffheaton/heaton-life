# Lenia (classic, asymptotic, flow)

Conformance tier: **ε-tolerance** (ε = 1e-6, and keep cross-language comparisons to
few steps — Lenia is chaotic and FFT/`exp` rounding differences compound). Vectors:
[`vectors/lenia-classic/`](../vectors/lenia-classic/),
[`vectors/lenia-asymptotic/`](../vectors/lenia-asymptotic/),
[`vectors/lenia-flow/`](../vectors/lenia-flow/).

## Shared machinery

- A one-channel world uses a float64 torus of shape `(height, width)`.
  Classic cells lie in [0, 1]. Flow density is nonnegative and may exceed
  one. Asymptotic accepts finite samples and stays in [0, 1] when initialized
  there with dt ≤ 1. Preserve raw values for brushes, files and measurements.
  Scale only for display, as defined in [behavior](lenia-behavior.md).
  [Expanded Lenia](lenia-expanded.md) generalizes the Classic update to
  multiple kernels and interacting planes in channel, row, column order.
- **Kernel**: normalized radial weights centered at array index `[0,0]`.
- **Potential**: `U = K ∗ A`, circular convolution (FFT).
- **Growth**: a pointwise response `G(u)` in [−1, 1].

### Classic rules

The kernel and growth IDs are independent and one-based, matching
[Chan's function tables](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/LeniaNDKC.py#L338-L350).
Default Classic, Asymptotic and Flow use one unit-weight ring and IDs 2 and 2.
Only Classic accepts other profiles.

For each cell, use `dx = min(x, width − x)` and `dy = min(y, height − y)`.
Compute `r = sqrt((dx/R)² + (dy/R)²)`. For the original unit-weight
exponential ring keep the historical operation order `sqrt(dx² + dy²)/R`.
Both dimensions must be at least `2R + 1`. Leave `r ≥ 1` at zero.

For `B` ordered bands of weights β, compute `q = B·r`, `i = floor(q)` and
`t = q − i`. The unnormalized kernel sample is `β[i]·core(t)`. Retain zero
bands in B. A zero band leaves a gap of exactly the same width as its neighbors.
Divide by the sum of **all** samples once. Reject a nonfinite or nonpositive
sampled sum, including a narrow positive band that misses the lattice.
Cache only spectra built from the same size, radius, kernel ID and ordered
weights. The wrapped origin already accounts for Chan's shift.

With `d = u − mu` and positive `sigma`, select a column independently for
each ID.

| ID | Kernel core at t | Growth at u |
|---|---|---|
| 1 | `(4·t·(1−t))⁴` | `2·max(0, 1 − d²/(9·sigma²))⁴ − 1` |
| 2 | `exp(4 − 1/(t·(1−t)))` inside (0,1), zero at either endpoint | `2·exp(−d²/(2·sigma²)) − 1` |
| 3 | 1 when ¼ ≤ t ≤ ¾, otherwise 0 | +1 when `abs(d) ≤ sigma`, otherwise −1 |

The interval endpoints are inclusive for both step functions. Do not use
the conformance tolerance to widen the intervals.
If the polynomial or Gaussian denominator rounds to zero or overflows,
evaluate the ratio as `(d/sigma)² / 9` or `(d/sigma)² / 2` respectively.

## The three updates

| Variant | Update | Notes |
|---|---|---|
| Classic (Chan 2018) | `A ← clip(A + dt·G(U), 0, 1)` | canonical Lenia |
| Asymptotic (Kawaguchi et al. 2021) | `A ← A + dt·(T(U) − A)`, `T = (G+1)/2` | convex for dt ≤ 1, no clipping |
| Flow (Plantec et al. 2022, simplified) | mass advection along `F` (below) | conserves total mass within rounding error |

See [Flow-Lenia environments](lenia-flow.md) for the general transport
model, coupled fields, local parameters, obstacles and scheduled events.

The original Flow settings use `alpha = clip((A/theta)², 0, 1)` and `F = (1−alpha)·∇G(U) − alpha·∇A` (central differences
on the torus). The displacement is `d = clip(dt·F, ±0.9)` cells. Each cell's mass is
distributed to the 4 cells around its displaced position with bilinear weights,
torus-wrapped. There is no growth term — patterns emerge purely from transport.

## Parameters

```json
{ "radius": 13, "mu": 0.15, "sigma": 0.017, "dt": 0.1,
  "width": 128, "height": 128, "init": "blobs", "blobs": 40,
  "density": 0.5, "seed": 0 }
```

Classic accepts optional `kernel_id`, `growth_id` and `weights` with defaults
`2`, `2` and `[1.0]`. In vectors, weights are an array of finite nonnegative
binary64 numbers with at least one positive value. The [catalog adapter](lenia-catalog.md)
decodes Chan's fractions and preserves the original text on the specimen.

Flow adds `"theta": 2.0` and uses different defaults (`mu 0.3, sigma 0.08, dt 2.0`,
init `soup`): aggregation needs `mu` *above* the mean potential so growth gradients
point toward mass.

## Initialization

- **array**: take the supplied row-major float64 field as the start. For
  [Chan's catalog](lenia-catalog.md), decode and place the native crop before
  entering Classic. The model must support the specimen's rule.
- **soup**: PCG32 seq 0, `width·height` draws row-major; `A = draw/2³² · density`.
- **blobs**: 3 draws per blob (cx, cy, amplitude∈(0.5,1.0]); gaussian bump of width
  `R/2` at wrapped distances; sum clipped to [0,1].

## Vector encoding

Raw little-endian float64 (`.f64`), shape in the checkpoint entry. With array
initialization the first checkpoint must be generation zero. Independently
replay each [catalog case](lenia-catalog.md#placement-and-tests) both from
its explicit field and from the decoded specimen. Reject nonfinite results.

## Oracles

- Kernel sums to 1; `K[0,0] = 0`; wrapped point symmetry.
- For the default rules an empty world stays empty. Custom rules may grow at zero.
- Classic clips to [0, 1]. Asymptotic is a convex update for dt ≤ 1.
- Flow conserves total mass to relative 1e-9 and aggregates soup (std grows).

## Live editing and portable storage

See [Live Lenia experiments](lenia-experiments.md) for same-shape rule changes, reset points and the lossless `.hlenia` format.

See [Observing and comparing Lenia worlds](lenia-behavior.md) for intermediate fields, movement, component tracking, controlled runs and CSV.
