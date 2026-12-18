# Discovery optimizer checks

The [search specification](../../spec/lenia-optimization.md) defines the
optimizer. The fitness and proposal policy belong to Heaton Life. The
reference field computation uses [Bert Chan's pinned CPU code](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python)
under the [MIT license](../../python/src/heaton_life/lenia/data/LICENSE.md).

Start with Orbium unicaudatus (row 4, `chan-d6475252fc81b1c0`) on a
64 × 64 torus. Run the same 3 × 3 initial grid with six rounds of four
offspring using MAP-Elites and CMA-ME. Set speed and mass as the two
adaptive descriptors with five bins per side. Use objective weights
3, 2 and 1. Set seed 42, selection seed 17, cell mutation on, horizon 12,
warm-up 4 and cadence 2. Checkpoint after candidate count 17 and compare
resumed results against a one-worker run without interruption.

`search.csv` contains 33 records per method, including exact ancestry,
rule parameters, sparse edits, final membership, robust scores and SHA-256
digests of both initial fields. `chan.zip` contains the 132 independently
evolved fields in little-endian float64 with X fastest. Within each method
folder, `id-0.f64` identifies the primary trial and `id-17.f64` the
perturbation. Require exact start hashes, IDs, bins and winners. Use
absolute tolerance 10⁻⁶ per cell and for fitness measurements.

To regenerate in a fresh directory, place the original `LeniaNDKC.py`
and `animals.json` next to `generate.py`. Use the library virtual
environment with NumPy to run the generator. It verifies the upstream
hashes, obtains candidate proposals from the ordinary Python search and
reconstructs their inputs from Chan's decoded start and sparse edits. It
checks both initial fields exactly and compares the independent CPU update
against the installed library before saving a reference field.

## Exercise the app exchange

Run `exchange.py <new-input-folder>` with the project Python environment.
Each Classic and Expanded search has a paused archive at 17 proposals
and an uninterrupted reference at 33. Supply the absolute input path
as `HEATON_LIFE_DISCOVERY_INPUT` and a separate, existing scratch output
directory as `HEATON_LIFE_DISCOVERY_OUTPUT` when running the Unity Editor
tests `LeniaDiscoveryExchangeTests` and the PlayMode test
`LeniaDiscoveryResumesDroppedCmaArchiveAndExportsForPython`. Both tests
write completed searches into that output directory. Then run
`exchange.py <input-folder> --returned <output-folder>`.

For a manual review, open each returned search in PyQt. Check candidate 4
at 32 and 128 steps, export the 14 trial rows and save the search. Reopen
the PyQt file with `LeniaSearchFile.Read` in .NET. Compare both axes,
the winner, elite IDs, lineage and the results from
`LeniaValidation.Validate(search.Results[4], new[] { 32, 128 })`.
Keep the original file to distinguish earlier results from resumed work.

## 3D and extended Flow exchange

Use `exchange.py <new-input-folder> --spatial` for the HSEARCH4 pair.
Set `HEATON_LIFE_DISCOVERY_SPATIAL_INPUT` and
`HEATON_LIFE_DISCOVERY_SPATIAL_OUTPUT` to separate absolute directories.
Run the Unity PlayMode test
`LeniaDiscoveryResumesSpatialArchivesAndReturnsTheFinalBatch`, then
`exchange.py <input-folder> --spatial --returned <output-folder>`.

Both CMA-ME searches pause after 9 of 13 candidates. They use Diguttome
saliens at 32³ and the two-channel published Flow course on layout 3.
The check compares the exact initial and perturbed fields, lineage,
map locations, winner and elite IDs with an uninterrupted run. It checks
scores to 10⁻⁶ absolute error. For a paired review use candidate 4 and
challenge horizons 8 and 16. See the [verification record](../../docs/audits/lenia-spatial-search.md).
