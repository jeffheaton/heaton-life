# Creature search in extended Flow-Lenia

This profile uses [the shared discovery schedule](lenia-search.md),
[optimizer](lenia-optimization.md) and [Flow transport](lenia-flow.md).
It supports the central and Plantec profiles, one or more channels, and
global or embedded strengths. The existing diffusion experiment evaluates
a transport setting against fixed layouts. Creature search varies an
interaction's growth parameters in the user's captured environment.

## Control and proposals

Capture the **current** generation and density as both the live and reset
fields. Also copy the current parameter planes, walls, resource rates,
injection and removal counters, transport settings, θ, world seed and
ordered event list. A new trial starts at this generation. Keep past
events in the schedule for provenance. Replay only transitions that the
trial actually traverses. In particular, an event at generation g runs
during g → g + 1. Reset restores the maps and counters even when a worker
is reused for another candidate or another seed.

Vary μ and σ on the selected interaction. Use the same two draws as in
the Expanded schedule for MAP-Elites. This restriction applies to
single-interaction extended worlds too. Keep the other interactions,
bands, strengths, clock increment, radius and transport fixed.
Choose a density channel independently for measurements, cell mutation
and perturbations. Simulate all channels and local fields together.

Use the usual sequence 3 for proposals and sequence 4 for validation
seeds. For a sparse cell change, choose an occupied cell of positive
density in row-major order, using the first edit draw modulo the count.
When that plane is empty, choose among unblocked cells instead. When
the entire board is blocked, consume both draws and leave a zero-valued
edit at the first cell of the selected plane. Apply the ordinary Flow
amplitude and nonnegative limit. Store the index in channel-major order.

Compose all inherited edits, the current edit and any selection
perturbation into a density replacement against the original control.
Match the complete field once against the original maps. Preserve
parameter vectors where some mass remains, initialize newly occupied
sites with the global strengths and clear a vacuum. A starting density
choice is a new initial condition and keeps the captured ledger intact.
Track injections and removals during simulation relative to that start.

The per-worker memory estimate is the [transport estimate](lenia-flow.md#limits-and-storage)
plus 8 × width × height × (24 + 2 × channels) bytes for trial density,
perturbations, tracking and workspace. Require the complete control
to fit in the portable experiment limit of 4,194,304 doubles per payload.

## Measurements and challenges

Retain the version 1 selection score. Automatic tracking uses wall
geometry for wall-bounded transport, even though the convolution remains
periodic. Split separation uses direct distances on a bounded grid.
For [independent validation](lenia-validation.md), align each occupied
shape to the low corner of its ordinary bounding box on bounded grids.
On a torus use the usual longest empty gaps.

Reserve all scheduled noise seeds in addition to the search, selection
and world seeds. Clip the damage square at a wall boundary. Wrap it only
on toroidal boards. Apply damage, noise and the absorbing stripe through
the ordinary Flow cell editor so local strengths and the mass ledger
follow transfers. Keep the source schedule and resource rates active in
all arms. An injection can restore mass after a temporary extinction.
A moving or growing pattern in an open system can depend on its sources,
so inspect controls and the mass budget alongside a candidate's score.

A/B replay uses the same edited starting densities, maps, clock and
events for each arm. The ancestor challenge instead reopens the original
control unchanged. Compare archive starts only with matching environments.
Include the clock, dimensions, θ, transport, complete auxiliary payload
and ordered events when testing environment equality.

## Exchange and tests

Use HSEARCH4 with a version 3 .hlenia control, including for a scalar
extended profile with no optimizer options. Reject a reset payload with
different fields or counters even when every checksum is valid. Legacy
Flow remains on its original schedule and archive versions.

The [shared search fixture](../vectors/lenia-flow-search/README.md)
covers both adaptive methods and compares the archived center trial
against four sets of independently generated Plantec fields.
