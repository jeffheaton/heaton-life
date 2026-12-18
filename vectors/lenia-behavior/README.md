# Lenia measurement vectors

The [behavior specification](../../spec/lenia-behavior.md) defines the units, thresholds and unknown values.

## Seam crossing

For each row of `trace.csv`, start with a zero 16 × 16 field. Put the given mass at the one cell (x, y). Use one tracker for the sequence. Positions wrap across x = 15 to x = 0, displacement increases by one per sample, speed remains four cells per simulated time unit after the first sample and the mass oscillates twice per unit. Empty fields in the table mean unknown.

## Orbium comparison

The two runs in `orbium.csv` use the [pinned Chan catalog and NumPy reference](../lenia-experiments/orbium-256/manifest.json) and its [MIT license](../lenia-experiments/orbium-256/LICENSE-Chan.md). Follow that manifest’s setup on a 256 × 256 torus through generation 150. Copy the field, set the elapsed clock to zero, keep σ = 0.004 for A, and set σ = 0.005 for B. Advance each field through generation 200 with Chan’s CPU Automaton, recording the common initial field and every subsequent generation.

Mass is the sum of all cells, area counts cells strictly above 0.05 and peak is the maximum cell. Compare area exactly and real-valued observations within 10⁻⁶ absolute error. SHA-256 identifies the reference field in row-major little-endian binary64. FFT implementations can agree within tolerance while producing different hashes.
