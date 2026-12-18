# Searching for Lenia creatures

On December 17, 2026, Python, .NET and Unity matched Bert Chan’s reference
for **530 of 530 Classic creatures**. The search preserved every start and
passed all 543 catalog checkpoints. The three runtimes also matched all 120
reference fields for the shared discovery example. No existing catalog
entries or simulation rules changed.

## An evolved mover

Start with **Orbium unicaudatus** (`chan-d6475252fc81b1c0`, O2u) on a
128 × 128 torus. Search μ from 0.14 through 0.16 and σ from 0.01125
through 0.01875. The 9 × 9 grid holds the starting cells fixed. Six
rounds of eight offspring mutate rules and starting cells. Use seed 42
and validation seeds 17 and 91. Run for 160 generations and measure
every fourth generation starting at 40. The cost is 129 candidates,
387 simulations and 61,920 updates.

At speed threshold 0.1, 97 candidates moved and 32 died out. Six bins
retained a winner. Candidate 27, an unchanged starting field with a new
rule, led with a score of 0.987514. **Candidate 104** was the best
offspring, second overall at 0.987433. It shared a bin with 27. Browse
all results to find promising alternatives to the bin winner.

| Parameter | Candidate 104 |
|---|---|
| Parent | Grid point 69 |
| Radius | 12 |
| μ | 0.15263075179653243 |
| σ | 0.018510185196355448 |
| dt | 0.09260963172418997 |
| Cell at zero-based (59, 58) | 0.20265503003828084 |
| Net speed | 6.47027 cells per simulated time unit |
| Mean occupied area | 181.42 cells |

The following reproduces the search with the [Python API](../../python/README.md#search-for-lenia-creatures).
The [C# example](../../dotnet/README.md#search-for-lenia-creatures) uses the
same recipe and file formats.

```python
from pathlib import Path
from heaton_life.lenia import (
    LeniaCatalog, LeniaSearch, LeniaSearchRecipe,
    write_lenia_experiment, write_lenia_search,
)

source = LeniaCatalog.builtin().get("chan-d6475252fc81b1c0").create_world((128, 128))
recipe = LeniaSearchRecipe(source, size=9, horizon=160, warmup=40, interval=4,
                           rounds=6, batch_size=8, seed=42, mutate_cells=True,
                           validation_seeds=(17, 91))
print(recipe.simulations, recipe.work)
run = LeniaSearch(recipe).run(workers=4)
Path("movers.hsearch").write_bytes(write_lenia_search(run))
pick = run.results[104]
Path("mover-104.hlenia").write_bytes(write_lenia_experiment(pick.create_world()))
```

We followed this candidate in Python and Chan's CPU implementation through
2,048 generations. We compared fields every eight generations, including
the original cells, both validation trials and an additional disturbance
with seed 2026 that did not contribute to selection. Chan's Board decoded
the original start. For the perturbations both simulators received the
same edited input. The four runs occupied 173–206 cells at sampled points
and reached a net unwrapped displacement of 1,229.61–1,230.02 cells.

The maximum per-cell difference through generation 160 was 3.47 × 10⁻¹³
or less. Through 512 it was below 5.25 × 10⁻¹¹. The first sampled error
above 10⁻⁶ occurred at 1,544. The largest was 7.35 × 10⁻⁴ or less at
1,960. At 2,048 three of the four runs exceeded 10⁻⁶ and the largest
error was 3.55 × 10⁻⁵ or less. A similar path can coexist with local
numerical drift. Keep the original search and full-precision start.

## What a score means

The [scoring rules](../../spec/lenia-search.md) are Heaton Life’s.
Chan provides the starting data and independent Classic trajectories.
Survival and localization can earn a positive score even without a
confirmed period or split. Recheck promising results over a longer window.
For example, switching the same sweep to the oscillator objective with two
extra rounds selected candidate 58. Its apparent mass period of 0.8 at
generation 160 also appeared when sampling every generation. The primary
trial no longer passed the three-cycle check at 512 or 2,048. The replication
check screens for persistent separation and can still accept fragments.
These measurements cannot establish novelty or indefinite survival.

## Verification

The sources are the [2D catalog](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals.json)
and the unmodified [Board and Automaton classes](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/LeniaNDKC.py#L75-L504).
The [manifest](../../vectors/lenia-experiments/orbium-256/manifest.json) records
their digests. The [MIT license](../../vectors/lenia-experiments/orbium-256/LICENSE-Chan.md)
covers Chan's data. The short-run limit is an absolute difference of 10⁻⁶
per cell.

| Check | Python | .NET | Unity |
|---|---:|---:|---:|
| Classic controls reopened with exact cells and rules | 530/530 | 530/530 | 530/530 |
| Catalog fields at generation 1 and selected generation 10 | 543/543 | 543/543 | 543/543 |
| Maximum catalog cell error, rounded up | 4.50 × 10⁻¹⁵ | 1.44 × 10⁻¹³ | 1.44 × 10⁻¹³ |
| Discovery fields for Orbium virtualis | 120/120 | 120/120 | 120/120 |
| Maximum discovery cell error, rounded up | 2.23 × 10⁻¹⁶ | 2.17 × 10⁻¹⁵ | 2.17 × 10⁻¹⁵ |

- The installed Python wheel and local NuGet packages ran a one-point
  control sweep per creature, saved and read the search, reopened the
  result via `.hlenia` and reset after replay. All 530 first-step areas
  agreed. The largest first-step score difference was below 1.85 × 10⁻¹³.
  The 256 × 256 reference set checks generation 1 for every creature
  and generation 10 for 13. It includes 402 multiring records.
- The [discovery fixture](../../vectors/lenia-search/README.md) uses a
  different Orbium, O2v with T = 320. It covers nine grid points, three
  offspring and two trials each. All ports selected 5, 2, 8, 9, 10, 0,
  6 and 4 in bin order. We exchanged checkpoints at candidate count nine
  and compared the resumed runs. The .NET packages also opened three
  longer Python archives and replayed all 28 elites among 347 candidates.
- Additional cross-runtime checks used a four-ring Classic rule, negative
  Asymptotic cells and Flow density above one. All 261 comparisons of 87
  candidates passed, covering independent execution and both directions
  of resumption. On each build, one and four workers produced identical
  archives. Canceling a batch preserved the previous checkpoint.
- Unity EditMode checked all 530 controls, 3,180 first-step diagnostic
  planes and the search fixture. PlayMode opened all eight fixture winners
  as editable worlds and exercised pause, suspension and resume. The
  standalone macOS Mono player checked the catalog, ran the search, replayed
  and created a world, and reopened the world and archive after relaunch.
  The phone, tablet and foldable sizes were simulated. Physical iOS and
  Android devices and a Windows player were outside this run.

## Repeat the checks

The 120 discovery fields ship with the repository. For complete catalog
coverage set `HEATON_LIFE_LENIA_REFERENCE` to the absolute path of the
[catalog reference ZIP](../../spec/lenia-catalog.md#complete-reference-check).
For diagnostic planes use the [observation archive](lenia-behavior.md#repeat-the-checks).
Run from the library root.

```sh
(cd python && QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_lenia*.py)
dotnet test dotnet -c Release --filter FullyQualifiedName~Lenia
```

Run Unity’s `LeniaDiscoveryTests` in EditMode and filter by `LeniaDiscovery`
in PlayMode. The sibling library checkout supplies the shared vectors.
Set `HEATON_LIFE_LENIA_PICTURES` to an empty output folder for screenshots
and the PlayMode archive. In the app use [Discover Lenia](../manual-app.md#discover-lenia)
or the [mobile controls](../manual-mobile.md#discover-lenia). The app manages
`.hsearch` files in its own `lenia-searches` directory. Use `.hlenia` for
the normal world import workflow.
