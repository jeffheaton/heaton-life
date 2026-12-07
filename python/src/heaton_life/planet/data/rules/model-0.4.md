# Model 0.4.0 · Feeding, evidence and construction

The standard rules follow the same physical and cultural dynamics as 0.3.0. Two new observations describe what a lineage actually consumed and what a player could infer from surviving material. The experimental construction rule changes one feedback while retaining the same material budget. All ages are integer years since planet formation.

## Feeding observations · R05 and OBS

For each accepted transfer, add the primary harvest and 0.45 times the captured prey mass to separate cumulative accounts for each lineage and region. These are amounts assimilated, in model material units. A lineage's accounts persist after extinction. Dividing grazing intake by the sum of the two gives its realized grazing share. Report zero when the denominator is zero and show the two amounts to distinguish absence of feeding from entirely primary feeding. Subtract the two cumulative accounts at two ages on the same history to measure diet during an interval.

The recent global grazing share uses the most recent flow interval. At accepted boundaries, mean living biomass of at least 0.002 and a grazing share of at least 20% sustained for two million years produce a consumers_established observation. Loss is observed on the first subsequent boundary that fails the condition. The inherited trophic trait describes a propensity. Actual intake also depends on available prey, resources and competition. These observations consume no material or random draws.

## Construction uses · experimental R07 variant

Each region still has one construction budget and one total standing stock W. Communication works C occupy part of W. Processing works W − C supply the existing bounded harvest benefit. For new construction, let p = 0.15/(0.15 + R) at the local available resource stock and let g be the largest positive pre-step knowledge gap from a neighbor. Set q = g/(0.10 + g). Commit the fraction q/(q + p) of new works to communication and the rest to processing. Both uses weather at the same rate. All construction retains its builder attribution. The per-use split is regional and only tracks standing works.

When two occupied neighbors exchange knowledge, multiply their existing copying rate by 1 + min(Cᵢ/(0.08 + Cᵢ), Cⱼ/(0.08 + Cⱼ)). Both ends must invest to increase the rate. The split is a local response to scarcity and a knowledge opportunity. The stocks and scale constants use the same units as standing material or regional resource, as applicable. Knowledge and its gap are dimensionless. Players can select this rule at formation with the two_uses variant. The standard game uses one construction stock for production. The no_exchange and two_uses_no_exchange controls remove copying alone while preserving local innovation, its costs and forgetting.

## Archaeology and reversibility

A survey freezes the displayed frame. Each distinct sampled cell reveals its surviving standing and buried material, in model units. Three samples are available by default. Returning to a site is free. After at least one sample, the player can commit one verdict on whether the planet ever met the sustained civilization criterion by the survey date. The host then shows recorded establishment and loss dates. Construction below that planet-wide threshold leaves real material. A site can be empty even on a world with a recorded episode.

A rewind forks the recorded history. Both engines start from the saved formation conditions, variant and numerical settings, replay effective external actions in their recorded order, then advance to the requested year. A host can also restore a turn checkpoint directly. The default includes actions at the requested year. Before-actions mode opens the instant before the first player action that year. Observation and choosing a turn length consume no random draws.

In a text-host trial, 30 fine steps on each of Cooling Coast and Rift Coast advanced 300,000 years from their playable ages without surfacing any events. Enter now stops at the next origin, moon event or sustained-regime transition within a suggested span. The host allows up to ten million years on a quiet surface, five million in active ecology and two million with supported construction. A known near-term moon boundary can shorten the span. Thirty default turns then carried Cooling Coast forward 51.6 million years through three consumer transitions and Rift Coast forward 56.9 million years through one. The player can type `turn` for the finer engine suggestion or specify an exact duration. Each path follows the same physical history up to the first intervention.

## What changed in the experiments

The main comparison crossed the original 20 physical starters with biological seeds 31, 57 and 83. Each of the 60 cases ran to year 160,000,000 on its 4 × 8 grid in Python and C#. Each case ran with one or two construction uses, each with copying on or off. Within each group of four, the formation conditions, geographic marks and random proposal schedule matched. A separate panel used eight other environments and four other seeds. In all 60 catalog baselines, the common physical checkpoint fields and historical events at the horizon matched the 0.3.0 reference exactly. Across 768 catalog, intervention and holdout checkpoint pairs, the runtimes agreed on discrete state. The largest absolute floating-point difference was approximately 1.35 × 10⁻¹³, within the comparison’s 10⁻¹¹ absolute/relative tolerance. [Full records and playable ages](../experiments/results/compare-0.4.0.json)

| Observation at 160 million years | 60 starter histories | 32 other histories |
| --- | ---: | ---: |
| Living biosphere at the horizon (positive biomass) | 25 | 16 |
| Ever sustained the observed consumer regime | 22 | 10 |
| Still in that consumer regime | 21 | 8 |
| Ever sustained civilization | 21 | 7 |
| Still sustaining civilization | 14 | 3 |
| Civilization timelines changed when only copying was switched on, with one construction use | 11 | 5 |

**Realized diets.** Grazing contributed to intake at some point in 29 of the 60 starter histories. The duration and biomass requirements narrowed that to 22 sustained consumer histories. On baseline Cooling Coast with seed 31, at year 160,000,000, lineages 27 and 21 were both alive. At cell 8, their cumulative diets contained 2.8% and 43.3% assimilated prey, respectively. The whole-planet cumulative share was 25.8%. `planet inspect CHECKPOINT --cell 8` exposes the amounts behind those fractions. Feeding does not assign a lineage an animal identity.

**Knowledge copying.** In the one-use model, switching only copying on increased mean retained knowledge in all 25 inhabited starter histories and all 16 inhabited holdout histories. The counts of worlds that ever sustained civilization and those still sustaining it were identical between the paired arms. On Rift Coast, seed 31, both arms first sustained civilization at year 78,694,976. Without copying, support lapsed at 133,174,835 and recovered at 138,495,283. With copying the episode continued uninterrupted until 139,905,562, the final loss date in both histories. The timing and continuity changed even though the final civilization flags agreed.

**Construction uses.** Among the 21 starter histories with at least one cell holding 0.015 standing material, all had a difference of more than ten percentage points between the largest and smallest local communication share across qualifying cells in the two-use, copying-enabled variant. The largest spread was 84.4 percentage points. On the independent panel, 11 of 12 qualifying histories passed that same test. Seven starter histories ended with less area sustaining construction than their one-use counterparts. Deep Basin at seed 57 lost the most, four of 32 cells. Two uses produce regional differences at a measurable productive cost. That trade-off supports keeping the split optional.

**Pulse placement.** A pilot at 80 million years found several surfaces already fully occupied, so the earlier trial moved to year 42,082,622. The second trial used 120,089,775. Both years are natural integration boundaries. Each of the 20 seed-31 starters supplied an untouched branch and paired core and frontier placements at each date. Each placement released exactly 0.05 or 0.20 units of the receiving cell's rock to floating-point precision. The required fraction depended on the local stock. Of the 40 world–date pairs, seven had an actual wet, unoccupied site adjoining an occupied region. Five used a liquid-access boundary, one used the lowest-biomass fallback, and 27 had no occupied core. The report labels these cases individually.

On all seven actual frontiers, putting 0.20 units in the core yielded more global biomass five million years later than putting it at the frontier. In six of seven, putting it at the frontier yielded more biomass in that frontier cell. The occupancy classification at that cell agreed at both sampling dates. On Deep Basin, seed 31, the early core pulse advanced civilization's onset from year 91,837,879 to 90,258,933, about 1.58 million years. The frontier pulse shared the untouched onset, and all three histories ceased sustaining civilization in year 137,495,283. These are conditional outcomes at two doses and two dates on the catalog grid.

**Blind archaeology.** We used the maximum buried material among sampled sites as a simple reproducible guess. The threshold of 0.0140185 material units was fitted on 20 seed-31 cases using three sites. Before inspecting labels on seeds 57 and 83, we fixed this threshold and used the first one, three or six sites of the same geography-only traversal. The table shows the 40 held-out predictions at each budget.

| Sites | True positives | Missed civilizations | False positives | True negatives |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 6 | 8 | 0 | 26 |
| 3 | 14 | 0 | 1 | 25 |
| 6 | 14 | 0 | 1 | 25 |

Three samples recovered all four held-out post-collapse histories. Cooling Ridge at seed 83 had enough local construction to lead the three-site rule to a false positive. These are held-out biological seeds on the same physical starters. Players can choose their own sites and verdict. The six mystery cases are curated for play and include histories with misleading local evidence. Each has surviving material, a 4 × 8 grid, and no active civilization at the common survey age. [Survey records and site readings](../experiments/results/survey-0.4.0.json)

Rerun the comparisons from the repository root with `python3 -m experiments.compare_04` and `python3 -m experiments.survey_04`. The first command requires .NET SDK 10 and checks complete checkpoints. The second uses the same Python survey API as the player. The experiment measures rule behavior on this grid. Earlier work found civilization episodes sensitive to mesh and timestep, so the frequencies above apply to the tested physical settings and seeds. [Grid and timestep study](grid-cap-study.md)

A subsequent 24 × 48 and 32 × 64 comparison followed Rift Coast from formation in both runtimes. Copying increased retained knowledge and affected local construction on both fine grids. Neither treatment crossed the sustained-civilization criterion by 160 Myr. A separate baseline search found a shared post-collapse date on Copper Basin, seed 57, and saved both independently evolved worlds. [Fine-grid findings and playable checkpoints](fine-grids-0.4.md)
