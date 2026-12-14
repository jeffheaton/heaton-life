# Continental drift benchmark

Replay each Solar Earth evolutionary seed twice from hot, lifeless formation to 4.54 billion years. Both histories begin on the same 24 × 48 map, with terrain seed 77003 and the starter's geological activity. One keeps its crust fixed (`continental-v1`), the other uses gradual plate motion (`plate-drift-v2`). The simulation receives no interventions. This isolates the effect of enabling this plate layout across different evolutionary histories.

The current Solar Earth starter delivers water around a nominal 1.6 km global-equivalent depth with a log spread of 0.25. Both moving profiles still use a 1 km reference depth for the limits of plate travel. Water delivery can therefore change the shoreline while the underlying plate paths stay the same.

## Run the original 100 seeds with the current starter

From the root of the Heaton Life repository, use the .NET 10 SDK and a Python 3.10+ interpreter. The repository's Python environment works as shown. The reporting script uses the standard library and runs the native .NET engine from this checkout.

```sh
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/compare.py --output dist/planets/drift-100
```

Open **summary.md** in the output directory for the histogram and numerical results. **worlds.md** lists every seed side by side. **summary.json** identifies which seeds gained or lost each outcome. **histories/** contains the two individual records per seed, including the five early-life milestone ages, all 12 biological groups, settlement technology levels, and the species that operated networks.

The defaults are seeds 20001 through 20100, inclusive, and up to four parallel histories. Choose any new or empty output directory. For a quick pair on seed 20005, or for a faster full run on a machine with spare cores:

```sh
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/compare.py --first 20005 --last 20005 --output dist/planets/drift-20005
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/compare.py --workers 14 --output dist/planets/drift-100-parallel
```

To test the first drift profile with the current starter and rules, add `--drift-profile plate-drift-v1`. Profile v2 keeps a city's local partners when both move and remain neighbors. Portable saves retain their own version.

To compare a different starting map, add `--terrain-seed N` to either command. The two runs for each evolutionary seed use the same starting elevations, water inventory, and geological activity. The archived control check applies to terrain 77003.

A single history can also be run directly:

```sh
dotnet run --project dotnet/tools/PlanetsEarthComparison -c Release -- 20005 drift dist/planets/drift-20005.json
```

## What the counts mean

- **Appeared** counts a world if that group produced a founder. **Established** records establishment under the engine’s breeding rules. **Alive at cutoff** means the group retained positive living biomass. The per-world record also contains the number of species alive in each group.
- **Sustained Digital** credits a species after its inhabited settlements exchange messages between powered computers on ten consecutive million-year checkpoints. Exchanges between checkpoints count as evidence for first Digital, but neither add to nor interrupt the ten-check streak. Several species in a group count as one group on that world. Different qualifying groups each receive credit. The first-to-qualify column credits all groups tied on the earliest qualifying update.
- **Qualified and online at cutoff** means the same species qualified at some point and was exchanging messages on the final update. It may have gone offline and recovered. **Active ten-update streak at cutoff** requires ten consecutive successful checks ending on the final update.
- **Only fixed** and **only drift** count seeds that changed outcome. Comparing these columns reveals turnover even when the two totals look similar. The module’s original 100 evolutionary seeds all use the same starting continents and the same drift pattern.

## Historical benchmark

The table below records the original benchmark with its earlier rules and drier Solar Earth input. The archived `reference.json` preserves that measurement.

In all three historical runs, the same 95 seeds reached multicellular life at the same ages. Sustained Digital occurred on 74 fixed Earths, 62 under the original drift rules and 70 under the corrected rules. In the fixed versus corrected comparison, 65 qualified both ways, nine only with fixed terrain, five only with drift, and 21 with neither. At the cutoff, previously qualified species were online on 13, eight and 11 worlds, respectively.

| Group | Sustained Digital with fixed terrain | Original drift | Corrected drift |
|---|---:|---:|---:|
| Invertebrates | 43 | 35 | 34 |
| Fish | 0 | 0 | 0 |
| Amphibians | 22 | 15 | 19 |
| Reptiles | 39 | 37 | 35 |
| Birds | 19 | 13 | 11 |
| Mammals | 17 | 13 | 16 |

The other six groups sustained Digital on zero worlds in all three runs. The fixed controls reproduced the accepted pre-drift archive. The simulation never reads the reference counts.

## Regression checks

The smoke check replays seeds 20005, 20007 and 20088 on fixed terrain and both drift profiles against `current-sample.json`. These nine histories use model 42. A people can lose farming, remain present and later form a new administration. Between ecology updates, tool users can repeat a profitable trial, organize field work and train neighbors. Established terminals must continue to pay for parts, trained staff, energy and deliveries at both ends. The ten-check histogram still samples once per million years. To check a network's first decade, look for fresh messages on each annual update instead.

On the current `plate-drift-v2` starter, invertebrates begin farming on seed 20005 at age 1,248,001,400. The first Digital civilization comes from mammals that begin farming at age 1,389,003,600. Regions 612 and 613 exchange messages at age 1,389,009,566. The last working link goes offline 228 years later. Farming ends at 1,389,015,473. A successor takes over 200 years later, and 705 years into that administration, two links work again. At age 4.54 billion years two links are working, although both were offline a year earlier. The annual history matters when interpreting the million-year samples.

Run the controls check only on fixed-terrain histories saved from the original benchmark. Its digest reflects the historical inputs and rules.

```sh
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/verify.py smoke
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/verify.py controls /path/to/original-archive/histories
```
