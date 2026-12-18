# Live Lenia experiments

[Expanded Classic networks](lenia-expanded.md) use version 2 for the manifest and rule, with all planes in each field.
[Extended Flow](lenia-flow.md#limits-and-storage) uses version 3 to preserve the environment, local strengths, disturbance schedule and mass ledger. The following describes the original version 1 layout.

A same-shape edit changes the rule at a settled generation. It keeps every
current and reset cell, both generation counters, and the seed. Classic accepts
all [catalog profiles](lenia-catalog.md). Asymptotic and Flow use the
exponential kernel with one unit band and Gaussian growth. Only Flow takes
a positive finite θ. Reconfigure validates the entire candidate, including
kernel fit and a positive sampled sum, before publishing it. Reuse the FFT
spectrum unless the radius, kernel ID or ordered weights change. Growth, μ, σ,
dt and θ do not affect the spectrum. A failed edit leaves the world unchanged.

Ordinary reset uses the field and generation at the reset point with the
**current** rule. A seeded blob recipe keeps its original radius through rule
edits. Explicit reseeding makes a fresh start with the current radius. Set start
pins the current cells and clock. Reopening an original catalog creature uses
its recorded rule and native cells in a fresh world. A timeline frame carries
the rule used to compute it. Scrubbing restores that rule and field. Editing in
the past drops the future branch. A same-family stamp can keep the destination
rule or adopt a known source rule together with the stamp in one undo action.
Simply arming a paste leaves the world untouched.

## Portable format v1

A file with extension `.hlenia` has eight ASCII bytes `HLENIA1\n` (final byte
0A), a little-endian unsigned 32-bit count of manifest bytes, a UTF-8 JSON
object of that length (1 through 65,536 bytes), the current field and then the
reset field. Both fields use row-major little-endian binary64 samples with x
fastest. The frozen reset field is authoritative even when a seed is known.
Do not regenerate it from the seed or require an installed catalog.

| Manifest key | Value |
|---|---|
| `version` | Integer 1 |
| `family` | `lenia-classic`, `lenia-asymptotic` or `lenia-flow` |
| `width`, `height` | Positive integers up to 4,096 each, at most 4,194,304 cells, both sides at least 2R + 1 |
| `generation`, `start_generation` | Independent integers from 0 to 2,147,483,647 |
| `seed` | Integer from 0 to 4,294,967,295 |
| `rule` | Version 1 native rule with radius, mu, sigma, weights as text, kernel_id, growth_id and exactly one of T or dt |
| `theta` | Required only for Flow |
| `source` | Optional only for Classic. Object containing strings id, code, name, cname, optional string revision, and the original crop's width and height with the same side and area limits |
| `state_length`, `start_length` | Byte counts, each 8 × width × height |
| `state_sha256`, `start_sha256` | Lowercase hexadecimal SHA-256 of each corresponding field |

Reject unknown, duplicate or missing keys, unsupported versions, malformed
text, invalid parameters, inconsistent lengths, bad digests, nonfinite samples
and trailing data. Classic cells must be in [0, 1]. Flow mass must be
nonnegative and can exceed one. Asymptotic uses finite samples. Validate a
complete candidate before replacing a live document. JSON spacing, key order
and equivalent number spellings may vary. Field bytes and numeric rule values
must survive a round trip exactly. The checksums detect damage to fields and
do not authenticate a file.
