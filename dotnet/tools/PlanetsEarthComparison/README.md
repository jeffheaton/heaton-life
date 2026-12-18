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
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/compare.py --first 20005 --last 20005 --continuity --output dist/planets/drift-20005
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/compare.py --workers 14 --output dist/planets/drift-100-parallel
```

To test the first drift profile with the current starter and rules, add `--drift-profile plate-drift-v1`. Profile v2 keeps a city's local partners when both move and remain neighbors. Portable saves retain their own version.

To compare a different starting map, add `--terrain-seed N` to either command. The two runs for each evolutionary seed use the same starting elevations, water inventory, and geological activity. The archived control check applies to terrain 77003.

A single history can also be run directly:

```sh
dotnet run --project dotnet/tools/PlanetsEarthComparison -c Release -- 20005 drift dist/planets/drift-20005.json --continuity
```

## What the counts mean

- **Appeared** counts a world if that group produced a founder. **Established** records establishment under the engine’s breeding rules. **Alive at cutoff** means the group retained positive living biomass. The per-world record also contains the number of species alive in each group.
- **Sustained Digital** credits a species after its inhabited settlements exchange messages between powered computers on ten consecutive million-year checkpoints. Exchanges between checkpoints count as evidence for first Digital, but neither add to nor interrupt the ten-check streak. Several species in a group count as one group on that world. Different qualifying groups each receive credit. The first-to-qualify column credits all groups tied on the earliest qualifying update.
- **Qualified and online at cutoff** means the same species qualified at some point and was exchanging messages on the final update. It may have gone offline and recovered. **Active ten-update streak at cutoff** requires ten consecutive successful checks ending on the final update.
- **Only fixed** and **only drift** count seeds that changed outcome. Comparing these columns reveals turnover even when the two totals look similar. The module’s original 100 evolutionary seeds all use the same starting continents and the same drift pattern.

## Tracking interruptions between checkpoints

Add `--continuity` to either command to count years with at least one working link anywhere on the planet. The summary adds rows for outages, recoveries, and service through the last 100 million years. This measurement is independent of the ten-check species histogram. One species can replace another without interrupting the planet’s service.

Each history’s `continuity` object records the first connection, loss and recovery, the number of outages and recoveries, years online, longest online and offline stretches, and status at the cutoff. `online_years_in_final_window` covers the final 100 million years. A late recovery follows a loss more than 100 million years after first service.

The separate `planetary` object follows dated Level 10 changes when `--continuity` is set. The first and last occupied years are `first` and `last`. The world totals `years`, `episodes`, `longest` and `current` allow one government to succeed another without a gap. The fields `civ_longest` and `civ_current` require one government to stay at Level 10 throughout each stretch. For example, `civ_current >= 10000` means at least one civilization maintained Level 10 for the last 10,000 years including modern age. An earlier loss followed by recovery starts a new stretch.

The observer listens to completed censuses and repairs. The last observation in a year holds until the next change. The totals include the cutoff year and any unfinished outage. Time before first service never counts as an outage. Unobserved dates are null. The observer never schedules extra simulation steps.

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

The smoke check compares model 58 with `current-sample.json`. It replays seed 20005 with the current drift profile, plus seed 20053 with and without drift for the case where no link ever works. It checks the original biological, technological and species measures, the number of occupied bridges that closed, and the new service history.

The model 57 results from before recurring grid recovery are preserved in `model-57-sample.json`. The model 56 results from before satellite coordination are preserved in `model-56-sample.json`. The earlier nine model 42 checks remain in `model-42-sample.json`. To run them, give `verify.py smoke` both `--sample dotnet/tools/PlanetsEarthComparison/model-42-sample.json` and `--runner` with the matching archived runner DLL.

Run the controls check only on fixed-terrain histories saved from the original benchmark. Its digest reflects the historical inputs and rules.

```sh
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/verify.py smoke
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/verify.py controls /path/to/original-archive/histories
```
