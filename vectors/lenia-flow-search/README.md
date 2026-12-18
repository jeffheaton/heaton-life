# Extended Flow search vectors

Use the [extended Flow discovery contract](../../spec/lenia-flow-search.md).
Run `generate.py` under the project Python environment in a fresh
directory to reproduce `search.csv`. These are Heaton-Life search
expectations. The independent transport oracle is kept separately.

Start with the 32 × 32 two-population example and its embedded strengths.
Add a wall at (10, 16), a sink of 0.007 at (19, 14) and a source of
0.013 at (10, 15). At generation 2 inject 0.25 then drain 0.15 at
(16, 11). At generation 3 add noise of 0.00001 with seed 731.

Search interaction 1, measure channel 0, and use an adaptive 4 × 4 mass
and area map. The objective weights are 3, 2, 1. Use a 3 × 3 initial
grid and three batches of three cell-mutating offspring. Sample at
0, 2, 4, 6 and 8 updates, using the original start and selection seed
17. Pause after 12 proposals and resume to 18. Require exact IDs, parent
links, edited indices, areas, body counts, bins and membership. Compare
parameters and edit values to 10⁻¹² and scores and other measurements
to 10⁻⁶ absolute error. Both methods select #8. MAP-Elites occupies
nine bins, CMA-ME ten. The first unseen challenge seed is 732.

Python, .NET and Unity also run one unchanged center proposal for
each case in [the Plantec reference pack](../lenia-flow-environments/README.md).
Reopen the search and check all density channels and any local strength
planes at 0, 1, 5 and 10 steps. Require exact starts and at most 10⁻⁶
absolute error per evolved value. Measure the last channel and search
the last interaction to cover nonzero indices in coupled worlds.
