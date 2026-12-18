# Independent Orbium challenges

Run generate.py with this project's Python environment in an empty
directory. A one-candidate weighted search starts from Orbium unicaudatus
on a 64² torus. Seed 731 already contributed to selection, so the default
challenge seeds advance to 732 and 733. Both ports replay this recipe and
compare the 14 report rows with orbium.csv. Require exact metadata, seeds,
counts and flags and absolute tolerance 10⁻⁶ for the real columns.

The [catalog](../../spec/lenia-catalog.md) is Bert Chan's. The
[challenge metrics](../../spec/lenia-validation.md) are Heaton Life's.
These checks test short trajectories. They do not establish equivalence
after arbitrary horizons or the generality of an observed behavior.
