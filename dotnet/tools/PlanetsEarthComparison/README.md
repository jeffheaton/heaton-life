# Continental drift benchmark

Replay each Solar Earth evolutionary seed twice from hot, lifeless formation to 4.54 billion years. Both histories begin on the same 24 × 48 map, with terrain seed 77003 and the starter's geological activity. One keeps its crust fixed (`continental-v1`), the other uses gradual plate motion (`plate-drift-v2`). The simulation receives no interventions. This isolates the effect of enabling this plate layout across different evolutionary histories.

## Run the original 100 Earths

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

For histories from the first drift release, add `--drift-profile plate-drift-v1`. Profile v2 keeps a city's local partners when both move and remain neighbors. Portable saves retain their own version.

To compare a different starting map, add `--terrain-seed N` to either command. The two runs for each evolutionary seed use the same starting elevations, water inventory, and geological activity. The archived control check applies to terrain 77003.

A single history can also be run directly:

```sh
dotnet run --project dotnet/tools/PlanetsEarthComparison -c Release -- 20005 drift dist/planets/drift-20005.json
```

## What the counts mean

- **Appeared** counts a world if that group produced a founder. **Established** records establishment under the engine’s breeding rules. **Alive at cutoff** means the group retained positive living biomass. The per-world record also contains the number of species alive in each group.
- **Sustained Digital** credits a species after its inhabited settlements exchange messages between powered computers on ten consecutive million-year production updates. Several species in a group count as one group on that world. Different qualifying groups each receive credit. The first-to-qualify column credits all groups tied on the earliest qualifying update.
- **Qualified and online at cutoff** means the same species qualified at some point and was exchanging messages on the final update. It may have gone offline and recovered. **Active ten-update streak at cutoff** requires an uninterrupted streak ending on the final update.
- **Only fixed** and **only drift** count seeds that changed outcome. Comparing these columns reveals turnover even when the two totals look similar. The module’s original 100 evolutionary seeds all use the same starting continents and the same drift pattern.

## Reference result and regression checks

In all three runs, the same 95 seeds reached multicellular life at the same ages. Sustained Digital occurred on 74 fixed Earths, 62 under the original drift rules and 70 under the corrected rules. In the fixed versus corrected comparison, 65 qualified both ways, nine only with fixed terrain, five only with drift, and 21 with neither. At the cutoff, previously qualified species were online on 13, eight and 11 worlds, respectively.

| Group | Sustained Digital with fixed terrain | Original drift | Corrected drift |
|---|---:|---:|---:|
| Invertebrates | 43 | 35 | 34 |
| Fish | 0 | 0 | 0 |
| Amphibians | 22 | 15 | 19 |
| Reptiles | 39 | 37 | 35 |
| Birds | 19 | 13 | 11 |
| Mammals | 17 | 13 | 16 |

The other six groups sustained Digital on zero worlds in all three runs. The fixed controls reproduced the accepted pre-drift archive. Reference counts describe a measured run; the simulation does not use them.

The smoke check uses nine histories measured with the current rules. The controls check verifies fixed-terrain output from the original archived rules. Their results can differ after a rule correction.

```sh
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/verify.py smoke
python/.venv/bin/python dotnet/tools/PlanetsEarthComparison/verify.py controls dist/planets/drift-100/histories
```
