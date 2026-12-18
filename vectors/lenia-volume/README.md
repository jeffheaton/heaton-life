# Chan's 3D Classic reference

Use the [pinned Lenia repository](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python).
Place the original `LeniaNDKC.py` and `animals3D.json` next to `generate.py`
in an empty working directory. Run the generator with the repository's
Python environment and NumPy. It checks both source hashes before executing
only the original Board and Automaton definitions on CPU in three dimensions.
See [Chan's license](../../python/src/heaton_life/lenia/data/LICENSE.md).

`chan.zip` covers all 36 records with cells. Skip the 11 headings.
The source index is zero-based in the unfiltered file. Center the crop
at native scale using Board.add on a 64 × 64 × 64 torus. Each start hash
covers little-endian float64 in C order [z, y, x]. Require exact starts.
The field named by the source index contains the first update in the same
layout. Verify its integrity against step_sha256 and compare every value
with absolute error ≤ 10⁻⁶. These checkpoints measure short-term agreement.
