# Learned course replay

Run generate.py in a fresh directory with the installed Python package.
It runs [the fixed training protocol](../../spec/lenia-research.md), writes
the portable learned-course.hlenia and logs every candidate. The packaged
experiment under python/src/heaton_life/lenia/data is the common source for
both libraries and Unity. Check selected parameters, trial order, seeds,
start hashes and layout definitions exactly. Compare densities and scores
at absolute tolerance 10⁻⁶. Avoid comparing timestamps in generated ZIPs.

course.csv contains all seven cases for both rules. In course.zip, filenames
use rule-index-generation.f64. The complete float64 fields are little-endian
[channel,y,x] at generations 1, 8, 16, 24 and 32. These are Heaton Life
cross-language fixtures for a project-specific task. Chan's independent
[3D fixtures](../lenia-volume/README.md) have different provenance.
