# Volumetric Classic Lenia and learned Flow rules

The two studies have independent data and tests. See the [catalog](lenia-catalog.md),
[Flow experiments](lenia-flow.md) and [CPU execution contract](lenia-performance.md).
All scientific fields use float64. Keep existing 2D rules, native files and catalog IDs.

## 3D Classic

Use the pinned [animals3D.json](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals3D.json).
The volumetric catalog has 36 specimens in 47 rows. Identify a specimen by
`chan3d-NNN`, the three-digit zero-based source row. Keep duplicate and
empty names and codes. A name or code alone cannot establish identity.

The shape argument is (width, height, depth). Coordinates are (x, y, z).
The byte grid and floating fields use [z, y, x] with x contiguous.
Decode the [Chan byte alphabet](lenia-catalog.md), with $ between rows,
% between slices and ! at the end. Right-pad shorter rows and slices with
zero. Require at least one % in a 3D exchange record. Reject counted %
delimiters, higher dimensions and implicit 2D conversions. A depth-one
selection can still be held in a native 3D array. Chan export quantizes
each cell to a byte. Use a native experiment to preserve the exact state.

For each specimen divide its bytes by 255 and center the unscaled crop
with the low offset rounded down on each axis. Default to 64³.
Require 2R + 1 ≤ min(width, height, depth). For each wrapped axis index i
of length n set u = min(i,n−i)/R. Apply the ordinary Classic ring profile
at sqrt(uₓ² + uᵧ² + u_z²), normalize over all voxels together and convolve
on the three-dimensional torus. Use the same growth and hard clipping as
[2D Classic](lenia.md). This profile supports a single channel and kernel.

XY maps (x,y) at fixed z, XZ maps (x,z) at fixed y and YZ maps (y,z)
at fixed x. A maximum projection reduces the missing axis. For a volume
render, traverse that axis from low to high. At each pixel initialize
opacity A and light L to zero. For density d add (1 − A)d² to L, then
add (1 − A)d to A. Display L. This uses density for both the intensity
and opacity of each voxel. All views
share the same integer cursor. Select an inclusive box in world coordinates.
A paste must fit on all axes. A view change never edits the field.

The HLENIA1 container uses manifest version 4, family `lenia-classic-3d`,
the existing scalar rule metadata, width, height, depth, seed 0, generation,
start generation and optional printable ASCII source_id of length 1–128.
Write current then reset fields as little-endian doubles in [z,y,x] order.
Check the complete shape, lengths, values and metadata before publishing.
Limit each side to 4,096 and total voxels to 4,194,304. Estimate bytes as
96 × width × height × depth + 512 × (width + height + depth).
Apply the caller's smaller budget before allocating a world. The
[shared vectors](../vectors/lenia-volume/README.md) require exact starts
and absolute error ≤ 10⁻⁶ at every voxel after the first update.

For additional layouts and interaction choices, see [custom Flow
courses](lenia-custom-course.md). The trainer in both libraries also
runs the original seven-layout example below.

## A learned two-channel course

The task measures movement toward (50,32) on a 64 × 64 board. It has no
actions, controller, additional mass, sensing input or external events.
Use extended Flow-Lenia with central differences, wall boundary, diffusion
1, half-width 0.5, cap 0.9, no parameter mixing, θ = 2, R = 8 and dt = 1.
Two unit-weight exponential kernels have unit strength and scale. The
Gaussian response from channel 1 to 0 has adjustable μ, σ. From 0 to 1
use μ = 0 and σ = 0.08. The baseline sets the first pair to 0.30 and 0.08.

Initialize two closed disks of radius 3 at (22,32) and (27,32), one per
channel. Visit channel, y, x in ascending order. For each occupied cell
draw once from PCG32(seed, sequence 0). Set density to
(55 + unsigned draw modulo 11) / 100. All other cells start empty.
Block x = 32 except where |y − gap| ≤ 5. Save this as the reset state.
Within a case, both rules see identical cells and obstacles.

| Split | Seed and gap center |
| --- | --- |
| Train | (11,32), (23,29), (37,35) |
| Held out | (73,27), (89,36), (107,31) |
| Stress only | (131,16) |

Observe the two densities, wall mask, total mass, fraction of mass at
x > 32 and the ordinary FlowScenario progress score at generation 32.
Score is initial minus final mass-weighted mean Euclidean distance to
target, divided by the board diagonal. A positive score need not mean a
crossing. The stress case checks that distinction.

Python exhausts the grid in μ-major order. Try μ in (0.08, 0.10, 0.12,
0.16, 0.20, 0.30), then σ in (0.04, 0.06, 0.08, 0.12) for each μ.
Use the existing FlowScenario evaluator with the wall already in both
arms. Rank by the mean training score, keeping the earlier rule within
10⁻¹². This uses 24 × 3 trials of 32 updates per arm. Evaluate the winner
and baseline on three held-out layouts only after selection. Report all
candidates and the stress result. There is no claim of general navigation.

The exported file is an ordinary version 3 Flow experiment at generation
zero. The published example uses the fourth case (index 3, seed 73). Replay is the ordinary Flow step.
Loading just the fitted rule for a new course restores that case's fixed
initial conditions. Reject networks outside this two-parameter family.
See [reproduction data](../vectors/lenia-course/README.md).

## Differentiable study

Python exposes Jacobian-vector products in `heaton_life.lenia.gradients`
for the 2D scalar Classic model. Hold integer radius, support and band
membership fixed. For unnormalized ring field B and K = B / sum(B),
dK = (dB − K sum(dB)) / sum(B). Differentiate the weighted core of each
band. Convolve dA with K and A with dK and sum to get dU.

For z = (U − μ)/σ, dz = (dU − dμ − z dσ)/σ. The Gaussian slope is
−2z exp(−z²/2). The polynomial slope is −16z max(0,1−z²/9)³ / 9.
The step tangent is dA + dt dG + G d(dt) strictly inside the clip and
zero outside or exactly at 0 and 1. Use the ordinary preview for the
forward fields. The slope in the saturated tails is zero. Skip the
product with dz there, including when a narrow width makes dz overflow.
Reject unrepresentable derivatives, discontinuous profiles and expanded graphs.
This sensitivity API is separate from the derivative-free Flow search.
It does not differentiate obstacle transport.
