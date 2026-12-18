# Reviewing a Lenia discovery

Use a [search](lenia-search.md) to find promising candidates. Inspect the
original trial summaries and [behavior map](lenia-optimization.md), then run
[validation](lenia-validation.md) on a separate copy. A short score can
favor fast movers that later fail. Keep the producer and the original file,
including failures. No review action changes a committed trial or affects
future proposals.

## Two different comparisons

**Selection ties.** In the candidate's own search, exclude its ID. Among
other committed IDs within absolute score difference 0.001, choose the
smallest absolute difference, then the lower ID. This review cue includes
zero scores and leaves the original nanounit ordering intact. The cutoff
is a display convention. It carries no statistical guarantee.

**Nearest starts.** Compare the candidate's unperturbed initial field and
rule to two sources independently. For single-channel Classic use the 530
catalog entries in source order. For 3D Classic use the separate 36-entry
catalog and center the common box along all three axes. Compare the full
voxel densities. A preview cannot serve as the starting field.

For extended Flow require the [same environment](lenia-flow-search.md),
including generation, and align untrimmed planes at their actual coordinates.
A translation changes the location relative to walls, sources and events.
Skip the cropping and clock exceptions below for this profile.

For a supplied archive use all its
committed candidates in ID order, excluding the selected object itself.
A different archive may reuse the same ID. Require the same family and
channel count, and the same theta for legacy Flow. Omit a source with no
eligible starts.

1. Trim all-zero borders jointly across channels. Use native values,
   including signs. Keep all interior zeros. Catalog cells are byte / 255.
   Center the common rectangle, discarding floor(remaining width / 2)
   columns and floor(remaining height / 2) rows from the low sides.
2. For the same channel and sign, add the smaller absolute value in the
   overlap to the common mass. Shape distance is one minus twice that sum
   divided by the combined absolute mass of **both full crops**. Divide
   all values by the larger absolute peak before summing. Two empty
   fields have distance zero. One empty field gives one.
3. For each numeric rule parameter take the absolute difference divided
   by the larger absolute magnitude, capped at one. Two zeros agree.
   Use the maximum over radius, dt, and every ordered interaction's
   radius scale, strength, μ, σ and ring weights. Different edge count,
   routing, kernel or growth ID or number of weights gives distance one.
4. Return the mean of shape and rule distances. Prefer an exact cropped
   field with zero rule distance, then the smallest distance. Differences
   up to 10⁻¹² retain the earlier match. Flag distances at most 0.02 for
   inspection. A match ignores empty margins and clock. No rotation,
   toroidal recentering or rescaling is attempted.

These comparisons screen for duplicates. A distant match cannot establish
a discovery. Compare motion, recurrence and daughter persistence separately.

## Exchange

Keep the original control and sparse edits in the search archive. A/B replay
holds the candidate cells fixed and varies the rule. The ancestor challenge
instead uses the original rule **and** original cells. The Zoo receives a
starting specimen or world, without the other candidates. Use a .hsearch
file to resume, a .hlenia file for a single experiment and CSV for the
independent measurements. A CSV alone cannot restore an experiment.

See [extended Flow and 3D checks](../docs/audits/lenia-spatial-search.md)
for the two new profiles.

See [the Mac verification record](../docs/audits/lenia-discovery.md)
for the Python → Unity → PyQt → .NET exercise.
