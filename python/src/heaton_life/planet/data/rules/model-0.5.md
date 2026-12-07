# Planet model 0.5.0

This release changes how water and geological recycling work, gives a regional pulse a fixed share of the planet's surface, and lets a player compare a choice with the same world at the same age. New worlds use 0.5.0. The model identifier in a saved world selects its rules on resume and rewind.

## Two physical changes

**R02 · Water and habitat.** At formation, compute each region's terrain temperature correction in kelvin as `−5.5 × max(z − h₀, 0)`, with terrain elevation `z` and the founding waterline `h₀` in kilometers. Keep this correction for the world's lifetime. A water intervention still redistributes water over the actual terrain, changes water depths, liquid access and tidal mixing, and can affect the climate later through changes in biological cover. The founding datum preserves the original starting climates. It approximates the thermal conditions of newly submerged land. Both hosts recover it from the checkpoint's initial configuration.

**R04 · Geological recycling.** During a step of length `h` Myr, freeze the local release rate `a = 0.016 × geological activity × mixing` and binding rate `b = 0.020`. For initial rock `G` and available material `R`, the net transfer from rock to available material is

```text
Δ = (aG − bR) × (1 − exp(−(a+b)h)) / (a+b)
```

Credit `Δ` to available material and debit the same amount from rock. A negative value binds material back into rock. Eroding trace supplies a separate addition to rock. The two-pool transfer is exact for these frozen rates. Changing tidal mixing, trace erosion, and biological activity still make the complete simulation sensitive to timestep. [Original control study and numerical diagnosis](control-review-0.4.md)

## What a player sees

**Sustained grazing** means that at least 20% of recent assimilated intake came from grazing for two million simulated years, with mean biomass at least 0.002 throughout the observed interval. The measurement describes feeding activity. It cannot identify which individual or species supplied the prey. Use the current `sustained_grazing` metric for display. The previous metric and the `consumers_established` and `consumers_lost` event identifiers remain available to readers of the historical record.

**Regional pulse.** Pick a cell as the center and use the default release fraction of one quarter. The footprint spans one quarter of the map's equal-area latitude coordinate and one eighth of its longitude, covering 1/32 of the surface. The footprint wraps at the date line and shifts toward the interior at a pole. A partially covered cell releases the requested fraction times its overlap fraction times its own bound rock. The actual amount therefore depends on local stocks. The preview measures this transfer before the player acts. Both the debit from rock and the credit to available material occur in each affected cell. The original one-cell pulse is still available for experiments and historical replays.

**Same-age comparison.** After changing light, adding or removing water, changing geological activity, or applying a pulse, advance any number of turns and use `compare`. The comparison skips the most recent intervention and preserves earlier interventions, including earlier ones in that same year. It reports the physical change at the intervention and the differences from the untouched branch at the displayed age. Viewing the comparison preserves the player's current world, RNG state and undo history. A later intervention becomes the new comparison point.

## Reproducing the catalog

Run `python3 -m experiments.compare_05` from the repository root with Python and the .NET SDK. The experiment starts the 20 original 4 × 8 worlds at seeds 31, 57 and 83, and repeats the original 32 held-out histories. It compares complete Python and C# checkpoints, displayed metrics and material budgets. It also branches all 60 catalog histories at their first mutation proposal after year 80 million, adds 0.75 km of global-equivalent water and compares them with an untouched world twenty million years later. Seed 31 supplies the twenty dated playable starts. Each selected age is checked by reloading and continuing to year 160 million.

By year 160 million, 25 of the 60 catalog histories contained living biomass, 21 had reached sustained civilization at some point, and 14 still qualified. The corresponding counts on the 32 held-out histories were 16, seven and three. Compared with 0.4.0, all 92 histories retained the same sequence of civilization milestones. Deep Basin/31 and holdout-04/7001 each lost civilization one coarse-grid observation step (250,000 years) earlier. The other 90 retained their event dates. Across all 60 matched water additions, the immediate temperature change was zero in every cell, and 45 increased liquid access. The hosts agreed at all 293 full checkpoint comparisons, including the delayed water outcomes, with a maximum absolute checkpoint difference of 1.56 × 10⁻¹³. [Catalog, playable ages, held-out controls and paired water measurements](../experiments/results/compare-0.5.0.json)

## Two fine-grid replays from formation

Rift Coast used the catalog terrain and biological seed 31 in two arms. Both retained local innovation, forgetting and the single construction use. One also allowed neighboring communities to copy knowledge. Copper Basin used seed 57, the single-use default, and no player actions. All runs used geographic proposal locations and allowed every eligible lineage. Years below count from planet formation.

| Grid | Rift Coast mean knowledge at 160 Myr, copying on / off | Rift Coast supported cells at 130 Myr, on / off | Copper Basin civilization established | Copper Basin civilization lost |
| --- | ---: | ---: | ---: | ---: |
| 24 × 48 | 0.07785 / 0.05675 | 97 / 83 | 85,380,416 | 128,937,552 |
| 32 × 64 | 0.08074 / 0.05492 | 155 / 128 | 88,010,329 | 130,371,656 |

On both fine grids, Rift Coast accumulated more local knowledge and left more buried construction when copying was enabled. At 160 Myr, the increases in buried material were 12.3% and 15.8%, respectively. Every fine-grid arm had zero supported cells at that endpoint and no history of meeting the planet-wide civilization threshold. The 130 Myr observations show a regional building effect that an endpoint-only count would miss. The same seed on 4 × 8 did reach sustained civilization. With copying disabled, its civilization lapsed from year 133,174,835 until 138,495,283. With copying enabled, it remained established throughout that interval.

Copper Basin had a common active period between years 88,010,329 and 128,937,552. The default-step event dates on each grid matched their 0.4.0 counterparts. At the shared save age of 160 million years, both grids had a living biosphere, zero supported construction, and over five times as much buried construction material as standing works. Both stayed post-collapse to 165 Myr. Halving the maximum C# step retained the rise and loss on both grids. The collapse moved about 0.39 Myr earlier on 24 × 48 and 0.43 Myr earlier on 32 × 64. These dates describe this planet and seed. [Copper Basin evidence and sensitivity runs](../experiments/results/silurian-0.5.0.json) · [24 × 48 playable save](../experiments/results/saved/buried-works-0.5.0-24x48.json.gz) · [32 × 64 playable save](../experiments/results/saved/buried-works-0.5.0-32x64.json.gz)

All 20 pairs of full checkpoints from the independent Python and C# formation runs agreed on event dates, lineage identities and pending random proposals. The maximum absolute difference was 5.22 × 10⁻¹³ in checkpoint values and 7.96 × 10⁻¹³ in displayed metrics. All six arms also passed a continuation with the final release sources. [Fine-grid experiment and cross-runtime measurements](../experiments/results/fine-grids-0.5.0.json)

To reproduce the fine-grid panel in a fresh work directory, run `python3 -m experiments.fine_grids_05 --work runs/fine05-replay`. It runs both implementations from formation at the default timestep, repeats the comparisons at half the timestep in C#, and verifies continuation of the published saves. Use `python3 -m planet play --starter buried-works` to explore the 24 × 48 world, or pass the 32 × 64 save above to `play --checkpoint`. On either grid, `rewind 110000000` opens the established civilization.
