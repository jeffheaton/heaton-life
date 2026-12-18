# Optimizing for multiple Lenia behaviors

See [the discovery contract](lenia-search.md) for the simulation, scheduling,
trial summaries and version 1 objective formulas. The optional settings below
change how the existing search proposes candidates, ranks results and
organizes elites. The same evaluator measures every trial.

## Recipe

Omitting options retains the version 1 objective, 8 × 8 speed and area map,
and proposal schedule. Planar Classic, Asymptotic and legacy Flow then
use HSEARCH1 or HSEARCH2. Extended Flow and 3D Classic always use
[HSEARCH4](lenia-search.md#portable-search-archives). Supply
`LeniaSearchOptions` to opt in. Configuration is immutable.

| Setting | Default | Values |
| --- | --- | --- |
| Method | MAP-Elites | `map_elites` or `cma_me` |
| X, Y | Speed, area | Two distinct descriptors from the table below |
| Bins | 8 | 2 through 32 on each axis |
| Adaptive | True | Update the boundaries using the observed distribution |
| Mover, oscillator, replicator weights | 0, 0, 0 | Three integers, each from 0 through 1,000 |

For each of the three objectives compute its worst version 1 score across
the primary trial and all selection perturbations. Expose these three values
as `objective_scores` or `ObjectiveScores`. For positive total weight,
rank by the weighted arithmetic mean of the three worst scores. An
all-zero weight vector keeps the recipe's selected single objective.
A candidate that receives a zero score for extinction on one trial
therefore receives zero for every combination.

Keep the existing nanounit score ranking, lower-ID tie break and admission
of positive scores. Each archived trial retains its version 1 score for
the selected objective. Recompute the robust vector and optional blend
from the unchanged trial measurements, including when reopening a search.
Report the objectives separately so a weighted trade-off is visible.

## Behavior map

Use the primary trial to locate a result. First clamp each descriptor to
[0, 10¹²], then use floor(v × 10⁸ + 0.5) / 10⁸. The table gives wire order
and fixed widths. Time, speed and area use the [behavior units](lenia-behavior.md).

| ID | Descriptor | Measurement | Fixed bin width |
| ---: | --- | --- | ---: |
| 0 | speed | Net speed | 1 |
| 1 | area | Mean occupied area | 32 |
| 2 | mass | Final mass | 16 |
| 3 | directionality | Net distance divided by path length | 0.125 |
| 4 | variation | Mass range divided by max(10⁻¹², absolute maximum mass) | 0.125 |
| 5 | period | Confirmed mass period or zero | 1 |
| 6 | bodies | Final component count | 1 |
| 7 | localization | Average localization | 0.125 |

For B bins per axis the fixed slot is min(B − 1, floor(v / width)).
Keep the original slow-to-fast ordering. The key is B × slot(X) + slot(Y).
Use `search.bin_for(result)` or `search.BinFor(result)` to query the
**current** key. The result's older `bin_key` or `Bin` remains the
legacy speed and area key.

Start with fixed slots. With adaptation enabled recompute cuts on the
commit that completes the initial grid G, on a commit that passes or
reaches G × 2ᵏ for positive k, and on completion. At each such commit
sort all N positive-score observations for that descriptor. Cut k for
k = 1 through B − 1 is the value at zero-based index floor((kN − 1)/B).
The slot is the number of cuts strictly below v. Ties share a slot and
some slots may be empty. With N = 0 keep fixed slots. Rebuild all bins
in candidate order after a cut change. This schedule bounds total
sorting cost while retaining all previous candidates for future cuts.

The MAP-Elites method uses the original mutation and restart procedure
with the selected map. Always retain each candidate's parent and sparse
edit. `lineage(id)` or `Lineage(id)` returns the root through that
candidate, inclusive. A restart has no parent. Follow-up searches using
`nearby` or `Nearby` preserve these optimizer settings.

## Two-dimensional CMA-ME

This bounded improvement emitter adapts μ and σ of the selected
interaction. It follows the [CMA-ME improvement strategy](https://arxiv.org/abs/1912.02400)
with [covariance and step-size adaptation](https://arxiv.org/abs/1604.00772).
The formulas below specify this project's two-coordinate variant. Its
coefficients, finite precision and bounds are part of the replay contract.

Start from the best grid candidate. Normalize μ and σ into [0, 1] using
the corresponding bounds, with 0.5 for an axis of zero width. Freeze
each normalized value with Q(x) = floor(x × 2²⁴ + 0.5) / 2²⁴. Apply Q
elementwise to all stored mean, path, scale and covariance updates.
Only proposal generation uses this quantization. Simulation fields,
measurements and the original grid retain full precision.

Set mean m to the normalized anchor, covariance C to the identity,
scale s = 0.25 and paths p and q to zero. Each offspring uses the
anchor as its cell parent. Use the original PCG32 stream 3 keyed by
search seed and candidate ID and consume its first draw. Generate signed
pairs a,b as in MAP-Elites until r = a²+b² is strictly between zero and
one. Form z = Q((a,b) × sqrt(−2 log(r)/r)). For lower triangular L with

- L₁₁ = sqrt(C₁₁)
- L₂₁ = C₁₂ / L₁₁
- L₂₂ = sqrt(max(10⁻⁶, C₂₂ − L₂₁²))

compute clip(Q(m + s Lz), 0, 1). Map back to the supplied physical bounds
using the exact endpoints. The other rule fields remain unchanged.
If cell mutations are enabled, consume the next two draws for an ordinary
one-cell mutation of the anchor's exact cells. The recorded parent identifies
the inherited cells. The emitter's mean can combine several proposals.

For each completed evolutionary batch, before rebalancing, consider only
new candidates that win a bin. Prioritize previously empty bins, then
larger gains in integer score over the previous occupant, then smaller ID.
Treat an empty bin as having zero previous score. If none win, reset the
emitter at an elite chosen by first draw modulo elite count, in ascending
bin order, using stream 8 keyed by (search seed << 32) | next ID. If no
elite exists use the center of the initial grid. Use the rebalanced
archive for this restart.

Otherwise choose the top K winners, up to ceil(batch size / 2), and make
the first the new cell parent. For rank i starting at 1, let
wᵢ = (K+1−i)/(K(K+1)/2). For normalized, frozen sample xᵢ set
yᵢ = (xᵢ−m)/s, d = Σ wᵢ yᵢ, M = Σ wᵢ yᵢ yᵢᵀ and
g = sqrt(0.75 / Σ wᵢ²). Accumulate in rank order. Use the previous
m, s and L for the following updates. The covariance uses the new path p.

1. m ← Q(m + s d)
2. q ← Q(0.5 q + g L⁻¹d), solving the triangular system directly
3. s ← Q(clip(s exp(min(1, (‖q‖ / 1.2533141373155001 − 1)/3)), 1/1024, 0.5))
4. p ← Q(0.5 p + g d)
5. C ← Q(0.6 C + 0.2 p pᵀ + 0.2 M + 10⁻⁶ I)

## Interchange and verification

HSEARCH3 keeps scoring version 1. After the control, always write the
two channel and interaction integers from HSEARCH2. Then write eight
little-endian signed int32 values in order. These are method (0 MAP-Elites,
1 CMA-ME), X, Y, bins, adaptive (0 or 1), mover, oscillator and replicator
weights. The original recipe, committed records and SHA-256 follow.
Replaying the ordered commits recovers all cut points and the emitter
state without evaluating a single simulation. Cancellation discards the
whole uncommitted batch. A reader must reject a regenerated proposal that
differs from the stored proposal.

See the [optimizer vectors](../vectors/lenia-optimization/README.md).
The short reference searches verify individual starts, parameters, bins,
parents, objective scores and generation-12 fields. Tiny numeric differences
near selection or quantization boundaries can change future long searches.
Always retain the producing build and original archive for comparison.
