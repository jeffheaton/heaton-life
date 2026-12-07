# Mobility, builders and the movement of knowledge in 0.3.0

The new model asks which populations contribute to a region's construction and whether a neighboring population can benefit from its knowledge. All planets use the same equations. The star, water, terrain, founder opportunities, material budget, calendar and civilization observer follow the earlier model. The changes below extend R04–R07. Time intervals (h) are in millions of years and (N) is the number of equal-area regions. [Base rules](rules.md) · [Clock and event order](engine.md)

## R05–R06 · Independent inherited traits

A lineage has five traits. Temperature optimum, feeding allocation and thermal flexibility (`skill` in the checkpoint) retain their previous ecological meanings. Mobility (m) and learning (l) each range from zero to one. Founders start with mobility 0.5 and learning 0.08. A successful mutation chooses one of the five axes uniformly. The daughter inherits the other four. The new axes use the existing reflected mutation of up to 0.42 in either direction. The founder and mutation streams consume exactly as many random draws as in 0.2.0, allowing matched opportunities across versions. Births can subsequently succeed in different locations as habitats and populations diverge.

A lineage exchanges biomass with each neighbor using a fraction `(1 − exp(−4 × 0.012 × (N/24) × (0.25 + 1.5m) × h))/4` of the difference in starting biomass across the edge. Faster dispersal carries a maintenance cost of `0.08m²` per Myr. Thermal flexibility still broadens temperature tolerance and carries its existing maintenance cost. A lineage spends the fraction `0.24l` of its assimilated intake on study and construction. Increasing learning therefore reduces immediate biomass growth even at the thermal optimum. These coefficients define experimental trade-offs.

## R07 · Builder identity and contact between regions

Each lineage has two material accounts in each region, `standing_built` and `buried_built`. Its own retained construction enters its standing account. Old standing material depreciates at 0.09 per Myr, with 20% of that loss entering the builder's buried account. Old buried material erodes at 0.003 per Myr. The arrays remain associated with the original builder through migration, births and extinction. At each cell their sums across lineages equal regional infrastructure and trace. These accounts describe the same material as the regional stocks and are counted once in the planetary budget. Surviving shares identify contributors to regional material. Individual buildings, technologies and political ownership are unresolved.

Retaining attribution adds two arrays of length N per historical lineage, including extinct ones. The directional knowledge history adds four values per cell. Checkpoint size and the work of weathering old structures grow with grid resolution and the number of lineages that have existed.

Each step first runs local innovation and forgetting. Local support `s_i` is the sum of each lineage's learning times its post-growth biomass in cell (i). Define contact strength `a_i = s_i/(0.1+s_i)`. Take a snapshot of local knowledge `K` after local learning. Along each shared edge, receiver (i) copies from neighbor (j) an increment

```text
q = (1 − exp(−4 × 0.02 × (N/24) × h)) / 4
increment(j → i) = q × min(a_i, a_j) × max(0, K_j − K_i)
```

Both regions need populations that support learning. The source retains its knowledge. All receivers use the same snapshot, so a newly copied increment can travel another edge in a later step. With at most four neighbors and `q` at most one quarter, copying keeps knowledge within its existing bounds. Biomass dispersal follows this exchange. The `no_learning` variant disables innovation and copying.

The cumulative array `knowledge_received[4*cell + direction]` measures the knowledge increments received along each edge since formation. Directions 0–3 denote west, east, south and north. Longitude wraps and the missing polar neighbors contribute zero. Two saved ages can be differenced to locate transfers within that interval. Local innovation, later forgetting and repeated copying mean cumulative receipts can exceed current knowledge. The model tracks transmission between regional populations. It does not assign an inventor or reconstruct the route of a particular idea.

## R04 · A regional geological pulse

At the displayed year a player chooses a zero-based cell and a fraction `f` in [0, 1]. Of the region's current bound rock `G`, the amount `fG` moves immediately to its available resource pool. The local budget closes, the rock pays the cost, and repeated pulses can exhaust it. Growth, construction and climate then follow their ordinary rules. A zero-sized transfer leaves state and clock untouched. A material transfer records its year, region, requested fraction, and rock stock before and after, under event kind `geological_pulse` and rule `EXT`. The same command can be replayed at that year from the same history.

## Reading a world

Each of the 20 physical starters opens either at formation or at a measured age from its own unassisted 0.3.0 history. For example, `python3 -m experiments.ages inner-shelf --model 0.3.0 --out runs/inner-03` opens seed 31 at its first sustained civilization in year 139,495,283. The comparison report records the age and selection reason per world.

In Python use `engine.geological_pulse(cell, fraction)` and read `engine.biosphere` at the displayed year. In C# use `engine.GeologicalPulse(cell, fraction)` and `engine.Biosphere`. Each lineage exposes its ID, inherited traits and the two builder accounts. The biosphere exposes the incoming knowledge array. Metrics `mobility_mean` and `learning_mean` weight traits by living biomass. `knowledge_copied` is cumulative incoming knowledge per region. `builder_effective_diversity` is the inverse sum of squared builder shares of surviving standing plus buried material, including extinct builders.

```sh
python3 -m planet run --config experiments/results/starters/quiet-basin.json \
  --until 120089775 --out runs/quiet-03
python3 -m planet inspect runs/quiet-03/checkpoint.json --cell 23
python3 -m planet resume --checkpoint runs/quiet-03/checkpoint.json \
  --until 160000000 --out runs/quiet-control
python3 -m planet pulse --checkpoint runs/quiet-03/checkpoint.json \
  --cell 23 --fraction 0.5 --until 160000000 --out runs/quiet-pulse
python3 -m planet compare runs/quiet-control/checkpoint.json runs/quiet-pulse/checkpoint.json
```

Cell IDs are row-major, starting in the southernmost band. The `inspect --cell` output lists builders by surviving local material and gives the source cell for each incoming contact. Older checkpoints continue under the stored model. Starting the same physical config from formation in 0.3.0 produces its own genealogy and cultural history.

## What changed on the same starters?

We replayed the original 20 physical configurations from formation on their 4 × 8 grids to year 160,000,000. We used the original biological seeds 31, 57 and 83 in both models and both languages. Every 0.2.0 trajectory also reproduced its previously published catalog observations. The additional pulse comparison used seed 31 on every world. The Python and C# checks compared all fields of 160 paired checkpoints, including event dates, ancestry, pending random opportunities and regional material and contact arrays. Discrete state agreed exactly. The largest absolute numerical difference was 4.44 × 10⁻¹⁵. [Reproduce the comparison](../experiments/compare_03.py) · [Per-world measurements](../experiments/results/compare-0.3.0.json)

| Across 60 unassisted histories | 0.2.0 | 0.3.0 |
| --- | ---: | ---: |
| Inhabited at 160 Myr | 25 | 25 |
| Ever reached sustained civilization | 12 | 21 |
| Civilization active at 160 Myr | 7 | 14 |
| Median living lineage count on inhabited worlds | 57 | 58 |
| Median effective diversity on inhabited worlds | 3.85 | 3.25 |

The same 25 histories remained inhabited. Nine additional histories sustained civilization, including Copper Basin, Inner Shelf and Deep Basin under seed 31. Effective diversity weights lineages by their share of living biomass. Its median fell despite the extra axes of heritable variation. On Cooling Coast, seed 31, living lineages ranged from 0.112 to 0.818 in mobility and 0.080 to 0.464 in learning. The biomass-weighted means were 0.498 and 0.0804. The comparison changes multiple rules together and measures their combined effect on these selected starters.

**Tracing the builders.** Cooling Coast retained buried material from 93 lineages, including 45 that had gone extinct. In cell 8, lineage 7, a daughter of lineage 2, supplied 43.9% of the buried construction. The largest cumulative transfer across a single directed edge was 0.07927 knowledge units from cell 16 to cell 24.

**Pulsing one cell.** At year 120,089,775, an accepted integration boundary for seed 31, we released half the bound rock in the most populated cell of each planet. Ties used the lowest cell index. Compared with the unperturbed futures, this changed endpoint biomass on all eight inhabited worlds. Quiet Basin showed the largest absolute response. Releasing 1.29818 material units in cell 23 raised final mean biomass from 0.10063 to 0.13611, about 35%. Across the 20 paired worlds, endpoint occupied area, supported construction area and the recorded rise/loss histories matched their controls. The timing, location and amount matter when interpreting this pulse test.

**Replaying the older relic.** Inner Shelf, seed 57, had a confirmed civilization followed by collapse on both fine meshes in 0.2.0. Starting again under 0.3.0, neither mesh reached the sustained threshold through year 185,000,000. The 24 × 48 and 32 × 64 runs still accumulated mean buried material of 0.01475 and 0.01473 respectively. This is a case where a construction trace alone would give the wrong answer about an advanced civilization. The fine runs used C# from formation. Python restored each fine save and advanced another 125,000 years alongside C#, matching the full resulting state within tolerance. Reproduce with `python3 -m experiments.relic_03`. [Fine-grid comparison](../experiments/results/relic-0.3.0.json)
