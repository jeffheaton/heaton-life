# Lenia discovery

For numbered channel and interaction choices, see [Expanded Lenia](lenia-expanded.md).
The scalar Flow formulas below describe the original profile. For extended
worlds, apply [Flow creature search](lenia-flow-search.md). For 3D Classic,
use [volumetric measurements and challenges](lenia-volume-search.md).
These profiles share the scheduler, trial summaries and archive checks below.

This page defines the original search and score version 1. Seeds called
validation seeds in this API participate in **selection**. Reserve different
seeds for [independent challenges](lenia-validation.md). See also
[adaptive search](lenia-optimization.md) and [archive review](lenia-discovery.md).

Python and .NET share this search and scoring specification. Unity uses the
.NET library. Simulation, editing, and measurement use the ordinary
[Lenia](lenia.md), [experiment](lenia-experiments.md) and
[behavior](lenia-behavior.md) implementations. For working examples, see
[Python](../python/README.md#search-for-lenia-creatures),
[.NET](../dotnet/README.md#search-for-lenia-creatures) and the
[app manual](../docs/manual-app.md#discover-lenia).

## Control and budget

Capture the **current** field and generation as both the trial start and reset
point. Preserve the family, dimensions, world seed, source metadata and rule.
Search on a private copy. Classic, Asymptotic and Flow keep their respective
value ranges. Preserve the kernel, growth function and other fixed settings.
The Orbium shortcut uses `chan-5eee3cb8e158551d` on a 256 × 256 torus.

| Setting | Default | Limits |
|---|---|---|
| Side N | 9 | Odd, 1 to 41 |
| μ endpoints | μ₀ ± 0.01 | Finite, ordered |
| σ endpoints | 0.75σ₀ to 1.25σ₀ | Finite, positive, ordered |
| Horizon H | 64 | 1 to 1,000,000, final generation fits a signed 32-bit integer |
| Warm-up W | 16 | 0 ≤ W < H |
| Interval I | 4 | Positive, divides both H and W |
| Objective | Mover | Mover, oscillator, replicator |
| Rounds, batch size B | 0, 8 | Nonnegative rounds, B from 1 to 256 |
| Search seed, validation seeds | 42, [17] | Unsigned 32-bit integers, 0 to 32 distinct validation seeds |
| Mutate starting cells | Off | Evolution only |
| Scoring version | 1 | Reject unsupported versions |

There are N² + rounds × B candidates (at most 100,000). Each requires
1 + number of validation seeds simulations, at most 1,000,000 simulations
in total. Report these counts and H × simulations updates before launch.

## Scheduling and proposals

1. Fill the grid in row-major order from ID 0. Increase σ by row and μ by
   column. Use exact endpoints and `lo + (hi - lo) * index / (N - 1)` inside.
   N = 1 takes the midpoint. Snap the middle to its original parameter if
   within 10⁻¹⁴. The grid always uses the captured cells.
2. Split the grid into batches of B, ending with a shorter batch if necessary.
   Each subsequent round produces B offspring. Generate a whole batch in ID
   order from the previous committed population. Evaluate independently in
   private worlds, then commit in ID order. Publish progress at commits.
   Discard unfinished batches on cancellation. Preserve all completed ones.
3. Each offspring has an independent [PCG32](rng.md) stream 3 initialized
   with `(searchSeed << 32) | id` using a 64-bit shift. Always take a draw.
   The first child of each round restarts from the control when B > 1.
   Otherwise select the elite at `draw % count` in increasing bin order,
   falling back to the center of the grid if no bin is occupied. Grid and
   restart candidates have parent −1. Restarts receive the same mutations.

For a signed draw use `next_u32 / 2147483648 - 1`. Each use consumes a
fresh draw. Apply changes in this order.

- Add a signed draw times one quarter of the μ range to the parent μ and
  clamp to that range. Repeat for σ.
- Add `next_u32 % 3 - 1` to the radius. Clamp to the original radius ±2,
  intersected with [2, floor((shorter side − 1)/2)].
- Multiply dt by 1 + 0.125 times a signed draw. Clamp to [0.5, 2] times
  the original dt.
- With multiple ordered ring weights, select `next_u32 % count` and add a
  signed draw times 0.125 times the largest control weight. Clamp between
  zero and twice that largest weight. Revert all-zero weights. Revert the
  radius and weights to the parent's if the bands miss every lattice site.
- If enabled, choose one strictly positive cell from the parent in row-major
  order using `next_u32 % count`. Use all cells if none are positive. Add a
  signed draw times 0.05. Clamp to [0, 1] for Classic, [−1, 1] for Asymptotic
  and [0, max(1, old value)] for Flow. Store its flat index and absolute
  value. Apply ancestor edits first when reconstructing a start.

Evaluate the unmodified candidate first. For each validation seed S, take a
fresh copy of that candidate, apply the same cell operation once at amplitude
0.01 using stream 4 initialized with `(S << 32) | id`, then evaluate it.
Perturbations affect the validation trial alone. Scores incorporate all
specified seeds. Reserve additional seeds for independent follow-up.

## Measurements and scoring version 1

Advance W steps. Start a fresh tracker there and observe every I steps
through H, including both ends. Occupied cells exceed 0.05. The runaway
fraction is 0.8. The summary keeps final mass, peak, area and component count,
mean area, minimum and maximum sampled mass, motion and the following evidence.

- **Motion.** Net distance is the magnitude of the unwrapped displacement,
  or zero if any center is missing. Speed is net distance divided by
  (H − W) × dt. Path sums consecutive sample speeds times their elapsed
  increments, skipping missing speeds. Directionality is min(1, net/path)
  or zero for a zero path.
- **Localization.** Average (1 − occupied fraction) × largest component
  area / occupied area. An empty sample contributes zero.
- **Repeat motion.** Use the tracker's last mass period and confidence.
  Round period / (I × dt) to the nearest integer lag L. Within the last
  128 samples require L ≥ 2 and three complete cycles ending at the last
  sample. Let A be the smallest peak-to-peak mass range of these cycles.
  Require A > 10⁻⁵ × max(10⁻¹², largest absolute mass in those cycles)
  and every pair of masses L apart in the three cycles to differ by at most
  A/4. Otherwise set period and confidence to zero. This rejects smooth
  drift with a high short-lag correlation.
- **Replication evidence.** Require an observed split from one component
  to exactly two. From the split through the last sample require the same
  two distinct tracked IDs, each with at least four cells, for at least
  three observations. The shortest toroidal distance between their first
  row-major occupied cells must remain at least max(3, radius/2). This is
  a screening criterion. Inspect the replay for genuine reproduction.

Any sampled extinction or runaway, or a final field with range ≤ 10⁻⁹,
scores zero. Otherwise the score is `localization × (0.25 + 0.75 × trait)`.

| Objective | Trait |
|---|---|
| Mover | min(1, speed / 5) × directionality |
| Oscillator | Confidence × min(1, variation / 0.05) if a period was confirmed, else zero. Variation is (max mass − min mass) / max(10⁻¹², abs(max mass)). |
| Replicator | One if the split check passed, else zero |

Rank by the **minimum** trial score, rounded with `floor(score × 10⁹ + 0.5)`,
then prefer the smaller ID. Keep the best overall and all results. Admit only
positive scores to MAP-Elites. Each bin keeps its best result. Compute the key
on the primary trial as `8 × min(7, floor(speed)) + min(7, floor(meanArea / 32))`.

Classify the primary trial by final area first. Zero is extinct and ≥80%
is expanded. Otherwise speed at or above the display threshold (default 0.1)
is moving and the rest stationary. Changing this threshold leaves the
measurements, score and population intact. A/B compares the control rule and
selected rule from the same candidate cells. Nearby uses that candidate as
control, with each half-width one quarter of the old full range and a lower
σ bound of at least 0.001 times the selected σ.

## Portable search archives

`.hsearch` uses little-endian numbers. Integers are signed 32-bit unless
marked unsigned, reals are finite binary64 values and flags are single
bytes 0 or 1. Lengths and counts are integers. The total limit is 256 MiB.

The list below describes HSEARCH1. For [Expanded Lenia](lenia-expanded.md),
HSEARCH2 substitutes that magic and inserts channel and interaction after
the control. [HSEARCH3](lenia-optimization.md#interchange-and-verification)
stores both indices and optimizer options even for a scalar field.
Choose the version from the recipe, independently of the report version.

Use `HSEARCH4` for every extended Flow or 3D Classic search, including
a plain sweep. In step 2 use an extended Flow control (manifest v3) or
a 3D control (v4). Require matching live and reset clocks and fields,
including auxiliary maps and counters. Right after the control write one
flag indicating optimizer options, followed by two mandatory integers
for channel and interaction (both zero for 3D). If the flag is 1, write
the eight optimizer integers in HSEARCH3 order. Continue at step 3.
Reject other profile and version combinations. Depth, provenance and
transport come from the control. Flat voxel indices use x fastest, then
y, then z. In 3D every area field counts occupied voxels.

1. Eight ASCII bytes `HSEARCH1`, scoring version, byte length of the last
   writer's software identifier, then that many printable ASCII bytes (1–128).
2. Byte length and raw [`.hlenia` control](lenia-experiments.md) with equal
   current and reset fields and generations.
3. N, H, W, I, objective (0 mover, 1 oscillator, 2 replicator), rounds, B,
   unsigned search seed, mutation flag, four real endpoints μ min/max then
   σ min/max, validation count and each unsigned seed in order.
4. Committed result count, also the next ID. Valid counts end at a batch
   boundary, including zero and the exact end of the grid.
5. For each result in ID order store ID, parent ID, edit index (−1 for none),
   real edit value (zero for none), radius, real μ, σ and dt, weight count
   and real weights. Follow with the primary summary then one per seed.
6. Each 108-byte summary stores six reals (mean area, speed, path,
   directionality, final mass, final peak), two integers (final area and
   body count), five reals (confidence, period, minimum mass, maximum mass,
   localization), four flags (ever extinct, ever runaway, final uniform,
   replicated) and real score.
7. Append the 32 raw SHA-256 bytes over all preceding bytes.

Readers check bounds, versions, integrity, summaries and scores, reject
trailing bytes and reconstruct proposals batch by batch from the stored
results. The next ID and seeds specify the RNG state. The committed trials
determine the population without simulation. Keep the original archive for
provenance when resaving with a different build.

## Worker budgets

[Size the worker pool](lenia-performance.md#search-workspace) using the
dimensions, interactions and available memory. The requested worker count
limits concurrency. Even a single worker evaluates every proposal in its
logical batch before publication. The recipe and checkpoint carry no device
or worker settings.

## Conformance

The [Orbium fixture](../vectors/lenia-search/README.md) requires exact IDs,
parent choices, cell indices, starts, counts, bins and winners. Check the
short trajectories and real measurements with absolute error ≤10⁻⁶. The
proposal bytes in a checkpoint must match the deterministic schedule. Within
a build the same seed, settings and completed batches must agree across
worker counts and resumes. Floating-point drift can reorder long searches.
See the [verification report](../docs/audits/lenia-search.md).
