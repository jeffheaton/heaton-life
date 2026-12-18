# Measuring 3D Classic discoveries

A [volumetric Classic world](lenia-research.md) uses one scalar channel,
one interaction and a periodic x, y, z lattice. Apply the [search
contract](lenia-search.md) to the whole field. The specimen ID is
preserved as provenance. The family is `lenia-classic-3d`. Use zero
for the absent world seed. The radius, kernel, weights, growth function
and time step are fixed. Search the interaction's μ and σ. For sparse
edits, sample uniformly from positive voxels in C order over [z, y, x],
x fastest. Use all voxels for an entirely empty start. The selection
and independent seed perturbations use the same positive-density
criterion. The damage and noise challenges use the mask below.
Perturbations and trials all start at the captured generation.

## Selection

Use the existing simulation, objective weights and ranking. In the
stored trial and the CSV, area measures **occupied voxels** (density
strictly above 0.05), mass sums densities over all voxels, and runaway
means at least 80% of the voxel count occupied. Localization uses the
fraction of occupied voxels belonging to the largest component multiplied
by the unoccupied fraction. An empty mask has zero localization.

Use all 26 neighbors, including diagonals that wrap across one, two
or three seams. Use the ordinary [persistent component
IDs](lenia-behavior.md) based on overlaps. For the selection split test,
extend minimum-image distance between the two first occupied locations
to all three axes. Retain the same three-sample confirmation, size and
separation requirements.

Compute independent circular mass centroids along x, y and z from all
positive density. A resultant length ≤ 10⁻⁶ of total density in any axis
makes the sample ambiguous. Resolve periodic motion with the shortest
signed offset in each dimension, choosing the negative half-turn for a
tie. Use the Euclidean norm of the accumulated vector for net distance,
and sum the Euclidean lengths of successive offsets for path length.
An ambiguous sample suppresses net speed and directionality. The
simulation time of a window is its update count multiplied by dt.
Use the existing 128-sample recurrence and cycle tests on total mass.

## Independent challenges

Keep the [version 2 report](lenia-validation.md), horizons and seeds.
Apply damage to an axis-aligned periodic cube centered at the selected
occupied voxel, extending floor(R/3) in each direction. Use PCG32 stream
6 for density noise over occupied voxels, clamping to one. For the
environment challenge clear the entire plane at x = floor(width / 2)
after each update. All changes occur on private trials.

For recurrence, recovery and matched daughters align the occupied mask
in each axis as in the planar signature. Scale by the longest occupied
extent and count into 16 × 16 × 16 bins, with index per axis
floor(16 × offset / extent). Normalize by occupied volume. All similarity
thresholds and persistence requirements remain unchanged. Projection,
slice and camera choices affect only the displayed previews.

For the two short optimizer schedules, see the [60 independent fields
and 14 challenge rows](../vectors/lenia-volume-search/README.md).
