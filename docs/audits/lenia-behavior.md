# Measuring and comparing Lenia worlds

On December 17, 2026, Python, .NET and the Unity app passed the checks for **all 530 Classic creatures**. Each initial field was exact. All 543 evolved fields and all 3,180 first-step diagnostic fields met the absolute tolerance of 10⁻⁶ per cell. Each observed update produced exactly the same cells as an ordinary step in that runtime.

## What changed for Orbium

Open **Orbium virtualis** (`chan-5eee3cb8e158551d`, code O2v, T = 320) on a 256 × 256 torus. A second entry has the same name and code. At generation 150, capture the current field for both runs. Keep σ = 0.004 for A and change only σ to 0.005 for B. Advance 50 generations at dt = 1/320. The [desktop](../manual-app.md#measure-behavior-and-compare-runs) and [mobile](../manual-mobile.md#measure-behavior-and-compare-runs) manuals describe the controls.

| Reading | Shared start at 150 | A at 200 | B at 200 |
|---|---:|---:|---:|
| Elapsed simulated time | 0 | 0.15625 | 0.15625 |
| Mass | 22.454882 | 22.433042 | 24.109112 |
| Cells above 0.05 | 146 | 141 | 156 |
| Peak value | 0.372470 | 0.362279 | 0.349381 |
| Speed in cells per simulated time unit | Unknown | 17.95505 | 19.81375 |

B ended with 7.47% more mass than A, spread over 15 more occupied cells, with a lower peak. At the chosen threshold A split into two components at generation 190 and rejoined at 191. B remained connected. Neither mass trace had enough evidence for a period. This comparison describes a short interval for one starting field.

We ran both arms independently through Bert Chan’s CPU code and checked every generation from 150 through 200. The installed Python wheel and local NuGet packages matched the 102 reference fields with maximum absolute cell errors below 4.59 × 10⁻¹⁶ and 2.59 × 10⁻¹⁵ respectively. Python, .NET, PyQt and the standalone Unity Mac player agreed with Chan’s fields on all 102 occupied areas. Mass and peak errors stayed below 4.62 × 10⁻¹⁴. Across the four exports the largest difference in any numeric measurement was below 2.00 × 10⁻¹¹. Reset restored both starting fields and their chosen rules. The source world remained at 150.

## Reference and coverage

We used the [catalog](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals.json) and unmodified [Board and Automaton classes](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/LeniaNDKC.py#L75-L504) from the same revision. The [manifest](../../vectors/lenia-experiments/orbium-256/manifest.json) records their SHA-256 digests and the CPU setup. The [MIT license](../../vectors/lenia-experiments/orbium-256/LICENSE-Chan.md) accompanies the reference data.

The catalog spans 523 polynomial, five exponential and two step profiles. It includes 402 multiring records. We matched entries by source row and stable ID, including repeated names and codes. On a 256 × 256 torus we checked generation 1 for all 530 entries and generation 10 for 13 of them. The six first-step planes below were compared cell by cell in Python, .NET and Unity EditMode.

| Plane | Maximum absolute difference across runtimes from Chan |
|---|---:|
| Input | 0 |
| Normalized kernel | 3.99 × 10⁻¹⁷ |
| Potential | 3.56 × 10⁻¹⁵ |
| Growth response | 1.03 × 10⁻¹³ |
| Applied change | 1.03 × 10⁻¹⁴ |
| Next field | 1.03 × 10⁻¹⁴ |

The bounds are rounded up. The kernel origin is at offset (0, 0). We applied `ifftshift` to Chan’s normalized kernel and multiplied Chan’s change rate by dt. Growth remains the proposed response before clipping.

- **Tracking.** The [measurement specification](../../spec/lenia-behavior.md) defines Heaton Life’s tracker. Chan supplies the fields. A shared 400-frame recording exercised wrapped motion, empty and ambiguous fields, changing orientation, four time increments, oscillations and drift. Python and .NET agreed on all IDs, unknowns and events, including 67 frames with splits and 63 with merges. Maximum numeric difference was below 6.23 × 10⁻¹². For the 530 catalog entries the largest first-step difference was below 6.48 × 10⁻¹⁰. Unity and .NET agreed exactly on these readings.
- **Controls.** All 530 identical .NET pairs agreed through generation 3 and reset. In threaded PyQt all 530 previews matched the actual update, both control arms agreed and linked reset succeeded. The Unity tests also checked sample timing within long steps, rule edits, pause conditions and timeline recording.
- **Time alignment and variant changes.** Three cross-variant pairs started from the same 32 × 32 numeric field. Each family also ran three dt comparisons, matching 0.1 against 0.06 and 0.16 by time and 0.1 against 0.06 by generation. We checked the initial fields and 16 advances per pair. All 408 fields agreed across Python and .NET within 2.56 × 10⁻¹⁵ per cell. Generation counts and occupied areas matched exactly and all 12 linked resets passed.
- **Portability.** .NET opened the three Python-generated Orbium experiments at 150 and 200. Both outcomes reset to the exact same generation-150 cells, retained the chosen σ and reproduced the saved outcomes after 50 steps within 10⁻⁶ per cell.
- **Runtime cost.** With diagnostics off, Python’s traced peak allocations matched the previous implementation in the 128 × 128 check. The .NET check measured zero step allocations and identical states through 340 updates per variant. Local median .NET step times differed by less than 2%. Timing depends on hardware and workload.
- **App.** The macOS standalone player checked 530 exact starts, 530 measured updates and all 543 checkpoints with maximum error below 1.44 × 10⁻¹³. It opened the inspector, exported the paired comparison, reset both runs and checked persistence after relaunch. The Unity Editor layout checks included desktop and nine simulated mobile sizes.

## Repeat the checks

The [shared measurement vectors](../../vectors/lenia-behavior/README.md) run without external files. For full coverage, supply the [catalog reference ZIP](../../spec/lenia-catalog.md#complete-reference-check) and the pinned `LeniaNDKC.py` above. From the library root, use absolute paths and a new output filename. The [offline generator](../../python/tools/lenia_observations.py) verifies the upstream file and manifest hashes before using their contents. The resulting ZIP occupies about 260 MiB.

```sh
export HEATON_LIFE_LENIA_REFERENCE=/path/to/Lenia-catalog-reference.zip
export HEATON_LIFE_LENIA_OBSERVATIONS=/path/to/observation.zip
python/.venv/bin/python python/tools/lenia_observations.py \
  "$HEATON_LIFE_LENIA_REFERENCE" /path/to/LeniaNDKC.py "$HEATON_LIFE_LENIA_OBSERVATIONS"
(cd python && QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_lenia*.py tests/test_playground*.py)
dotnet test dotnet -c Release --filter FullyQualifiedName~Lenia
```

Each observation entry is named `<source_index>/<plane>.f64` using the unpadded zero-based catalog row. Plane names are `current`, `kernel`, `potential`, `growth`, `change` and `next`. Each payload contains 256 × 256 little-endian binary64 values in row-major order. Pass the same observation path to Unity EditMode for `LeniaBehaviorTests`. Set `HEATON_LIFE_LENIA_RESULTS` to a scratch directory to collect per-creature errors and the first-step CSV.

## Limits

- The 530 records cover two-dimensional, single-channel, single-kernel Classic Lenia. Asymptotic and Flow use their own behavior and conservation checks. A finite checkpoint set cannot establish long-term survival.
- Position can be undefined for empty or balanced fields. A symmetric body may have no measurable orientation. Components depend on threshold and overlap. Moving over half a world between samples can alias the measured speed. Sampling more frequently can help.
- Live traces are session data. Export before leaving a comparison. History retains up to 4,096 samples and can trim sooner for many components. Time alignment uses actual steps and may overshoot the target by less than one B step. The app limits a single A step to 256 B steps.
- The Phase 3 device run covered macOS and simulated layouts. Windows players and physical iOS and Android devices still need a Phase 3 run.
