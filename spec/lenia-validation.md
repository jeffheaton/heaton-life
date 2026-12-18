# Lenia validation version 2

Validation is a follow-up to [discovery](lenia-search.md). A search result's
selection score, proposal order and archive remain immutable. Retain the
original .hsearch with its report. Candidate ID, parent ID, world seed,
search seed, generation, objective and channel identify the experiment
within that archive. Both ports advance the regular world in private.

## Tracker topology

Choose auto, torus or wall. Auto follows a Flow world's transport boundary,
using torus for all other worlds and for raw fields. Explicit wall mode
on raw fields is useful for bounded recordings. Reset before changing
topology. Keep [toroidal behavior](lenia-behavior.md) and its CSV unchanged.
For wall measurements, discard neighbors outside the rectangle, use the
positive-mass arithmetic centroid, ordinary coordinate differences for
moments and motion, and the usual half-turn symmetry for orientation.
Add a topology column before arm when any CSV sample uses walls. Interior
walls exclude mass but do not change the eight-neighbor rule.

## Independent challenges

Request 1–16 strictly increasing horizons from 1 to 100,000 updates each
(default 128 and 512) divisible by a common cadence (default 4). Sample
from update zero. Reject generation overflow. Use 1–16 distinct unsigned
32-bit challenge seeds disjoint from search, world and selection seeds.
By default take the first two available starting at 731. Run these arms
once to the last horizon and record the entire prefix at each checkpoint.

1. Control reopens the exact unperturbed candidate. Ancestor reopens the
   recipe start, including its original rule and cells.
2. Damage removes the square within Chebyshev distance floor(R/3) of one
   occupied cell. Pick in row-major order, using the first PCG32 draw
   modulo the occupied count. An empty start needs no edit.
3. Noise multiplies each occupied density in row-major order by
   0.90 + 0.20 × next_u32 / 2³². Clamp to one except for Flow.
4. Environment clears column floor(width/2) after every step, modeling
   an absorbing stripe. Convolution and ordinary motion stay periodic.
5. Each seed arm uses the original single-cell validation operation.

Use the measured channel for edits and measurements. Occupied means
density > 0.05. Damage and noise use streams 5 and 6 respectively with
(first challenge seed << 32) | candidate ID. Record seed details with
each trial. Probe sensitivity with different seeds before generalizing.

## Shape and persistence

For each occupied mask cut each axis immediately after the longest
empty gap around the torus (ties favor the lowest first coordinate).
Align the occupied rectangle to its low corner. Bin occupied counts
in a 32 × 32 grid using floor(32 × offset / longest occupied side).
Divide counts by occupied area. Shape similarity is one minus half
the L1 distance. A missing body has zero similarity. This signature
is translation tolerant. It does not establish identity or novelty.

For recurrence inspect up to 96 most recent observations, including
the endpoint. Try lags from 2 through floor(count/3), in order. Require
three full nonempty cycles. Mean dissimilarity at a one-sample shift
must reach 0.02. At the trial lag require mean dissimilarity at most
min(0.10, one-quarter of the one-sample value) and maximum at most
0.20. Report the first passing lag in updates or zero. Steady translated
shapes cannot qualify solely by retaining the same mass or silhouette.

Require a tracked split of one body into exactly two with the same two
IDs through the checkpoint. Each daughter must occupy at least four
cells and 75–150% of the area of the first single body in the trace.
Both daughters must match that template and each other at similarity
≥ 0.60 for at least three consecutive observations ending at the checkpoint.
Treat this as replication evidence. A visual review is still necessary.

## Version 2 score and report

Survival requires no sampled extinction or runaway. Speed is net
unwrapped displacement per simulated time, zero for an ambiguous path.
Directionality is net distance over path length. Localization is the
mean occupied fraction in the largest body times the unoccupied fraction,
computed per sample. Stability is minimum over maximum sampled area
(zero for empty). Recovery compares final shape to control at the same
horizon, multiplied by smaller over larger occupied area. It ignores
translation and does not imply the original trajectory was recovered.

The trait is speed / (5 + speed) times directionality for a mover,
confirmed shape recurrence for an oscillator and matched daughter
persistence for a replicator. The latter two traits are binary. For a weighted search use the
weighted mean of the three traits and record the integer weights in
mover, oscillator, replicator order as blend-M-O-R in the objective.
All shape cutoff comparisons allow 10⁻¹² rounding error. A
survivor scores localization × (stability + recovery + 2 × trait) / 4.
A nonsurvivor scores zero. Compare ancestor and candidate control
separately from the challenge aggregate. Report arithmetic mean,
population standard deviation, minimum and surviving fraction over
the damage, noise, environment and seed arms at the longest horizon.
The deviation describes scenario spread, not a confidence interval.
Portable UTF-8 CSV uses one row per arm and horizon, explicit version
and units as above, with empty seed for deterministic arms.

## Crossing

For a wall-bounded Flow experiment fork the current state and record
the fraction of total mass strictly to the right of a selected column
(default middle), at each simulated update. An empty board contributes
zero. Report the initial, peak (including initial) and final fraction
and the first update starting a sustained crossing after an observation
below threshold. Default to 32 steps and three successive observations
at or above 10%. This is a spatial diagnostic. Resources and injections
can also introduce mass on the far side.
