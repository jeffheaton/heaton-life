# Classic Lenia specimens

## Source and identity

Use [Bert Chan's 2D catalog](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals.json)
at revision `adfc542939266de7f4bb7ebb552e8499701ee107`. The shared
[data directory](../python/src/heaton_life/lenia/data/) contains the unmodified
UTF-8 file, its MIT notice and the identity manifest. The wheel and .NET
adapter carry this same offline data. Preserve the notice when redistributing.

The SHA-256 of the source bytes, including line endings, is
`09cf0a831c1ef8a73ebfaa9126257fbe076108362b706a98d88650ca9848d206`.
The 614 rows contain 66 headings, 530 Classic Lenia records in the Exokernel,
Mesokernel and Endokernel classes, two SmoothLife and 16 Conway examples.
Codes beginning with `>` and a level set the heading at that level, clearing
deeper headings. Preserve the path, code, name and Unicode `cname`. Only
the three Lenia classes appear in the built-in collection.

Manifest version 1 assigns one ID to each specimen in source order.
`source_index` is zero-based in the complete pinned array, including headings.
Neither it nor the displayed names and codes are stable keys. There are only
439 distinct codes. The first import assigned `chan-` plus the first 16 hex
digits of each crop's SHA-256. Always read IDs from the manifest. Retain them
when reviewing later updates, including renamed or corrected records.
The manifest records width, height, taxonomy, the full decoded crop digest
and a digest of the source params object (sorted keys, compact JSON, UTF-8).

## Catalogs and ID lookup

Look up an exact ID within its collection. Search the ID, code, name,
Unicode name and taxonomy for all matches in file order. For example,
both O2v records must remain addressable even when only those two records
are exported. The original rows 9 and 10 have T = 320 and 1280.

Chan JSON has no ID field. To recover a manifest ID after an exchange,
compare the dimensions, SHA-256 of the decoded crop, code, name, `cname`,
R, T, m, s, kn, gn and the ordered numeric band weights. The row position
and heading path can change. A match by name or crop alone is insufficient.
An unmatched single specimen has no ID. In an imported collection give it
`local-` plus the first 16 lowercase hex digits of its crop digest.
For each repeated ID append `-2`, `-3` and so on in order. Local IDs and
duplicate suffixes are scoped to that collection. Keep all the rows.

The bulk reader accepts one record or a JSON array of records and headings.
A heading has code `>1` through `>16`, a nonempty name and an optional
`cname`. Start at level 1 and descend at most one level at a time. A new
heading replaces its level and clears all deeper levels. Preserve both
names at each level. Headerless records have an empty path. Count and
omit the non-Classic records under the top-level headings `SmoothLife`
and `Conway's Game of Life` in Chan's original file. Other headings may
describe custom collections. Report errors by zero-based input row,
including headings in the count. Failure or cancellation discards the
whole operation. Importing a collection alone creates no live worlds.

For a 2D record with multiple kernels, several channels or nontrivial
routing, use the [Expanded Lenia reader](lenia-expanded.md).

## Reading one specimen

Read a JSON object with `params` and `cells` and optional `code`, `name` and
`cname` strings. A one-element outer array is equivalent. Accept the single
channel/single kernel writer's one-element arrays for params and cells.
Additional dimensions, extra channels, unknown fields
and nontrivial routing are outside this format. If present, `c` is `[0,0]`,
`r` and `h` are 1. Reject duplicate keys, nonfinite numbers, bad types and
malformed input before creating a world. Keep JSON within 4 MiB UTF-8 and
16 levels of nesting. Limit each collection to 4,096 rows including headings
and 16,777,216 decoded cells in aggregate, counting right padding.

| Stored field | Interpretation |
|---|---|
| R | Integer radius ≥ 2 |
| T | Positive steps per time unit. Use binary64 dt = 1/T. |
| m, s | Finite growth mean and positive finite standard deviation |
| b | Comma-separated ordered weights. Preserve fractions and zero bands. At most 64 nonnegative weights with at least one positive value. |
| kn | 1 polynomial, 2 exponential, 3 step |
| gn | 1 polynomial, 2 Gaussian, 3 step |

The [reference code](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/LeniaNDKC.py#L338-L499)
indexes its function tables with the stored ID minus one. A weight is an
unsigned decimal or a fraction of integers from 0 through 2,147,483,647
with a positive denominator. There is no exponent or sign. The [Classic
model](lenia.md#classic-rules) runs all 530 pinned specimens. Of these, 523
use polynomial functions, five use exponential cores with Gaussian growth,
and two use step functions. There are 402 multiband rules, including 24
with zero bands. Keep the original ordering and count. Reject invalid rules
before changing the active world. Never substitute a different rule.

## Continuous cell encoding

Read ASCII from left to right. Each tag consumes its optional positive
decimal run count (default 1, no leading zeros). `$` advances that many
rows and resets the column. A single final `!` terminates the crop. No
whitespace or unused counts are allowed. Pad short rows on the right with
zeros, preserving leading and trailing blank cells and rows.

| Tag | Byte |
|---|---|
| `.` or `b` | 0 |
| `o` | 255 |
| `A` through `X` | 1–24, including uppercase B and O |
| `pA` through `yO` | 25 + 24 × (prefix − p) + (suffix − A), suffix A–X, result ≤ 255 |

Measure before expanding runs. Reject malformed or truncated tokens, empty
dimensions, either side above 4,096 or more than 4,194,304 cells after
padding. The decoder yields exact row-major bytes. The usual Life RLE
interpretation of `o` as one would corrupt the specimen.

## Export

Write a single specimen as a Chan JSON object. Write a collection as an
array in the requested order, emitting the headings needed to restore
each path. When moving back to an ancestor, repeat that final heading.
Chan has no heading that clears a nonempty path completely. Reject that
transition instead of assigning the wrong taxonomy to later records.
Keep the code, both names, original T and original spelling of b when the
rule is unchanged. Default routing is one channel with c = [0, 0], r = h = 1.
Keep IDs, revision, generation and reset data outside Chan JSON.

Encode every row at full width, including blank edges. Use `.` for zero,
`A` through `X` and `pA` through `yO` for the other values. Prefix runs
longer than one with their decimal length. Separate rows with `$` and
end the crop with `!`. An unedited specimen must round-trip byte for byte
after decoding, even if the input used different runs or aliases.

For a live Classic world export the current field or an explicit in-bounds
rectangle (x, y, width, height) from the top left. Require finite cells in
[0, 1]. Multiply each sample by 255 and round to nearest, ties to even.
Require the exported T to reproduce dt exactly under binary64 division.
Reject unrepresentable rules, crops or output sizes. Use a native save
to resume at the same generation with full precision.

## Native rules, captures and migration

The native `lenia_rule` object has version 1. Store `radius`, `mu`, `sigma`,
`kernel_id`, `growth_id`, the original `weights` string and exactly one of
`T` and `dt`. Use T for a Chan rule and dt for a directly specified step.
Keep binary64 precision. A slider's displayed float never replaces an
untouched parameter. Compare rules by radius, mean, standard deviation,
effective dt, both function IDs and all numeric weights in order. Thus
`1/2` and `0.5` have the same effect. Preserve the original spelling on disk.

When loading older Classic worlds that only have radius, mu, sigma and dt,
use one band of weight 1 and IDs 2 and 2. Retain the old dt exactly.
Upgrade on the next ordinary save. Reject invalid and future rule versions
without rewriting the original files. Optional `lenia_source` metadata
supplies the source ID, revision when known, code, names and original
bounds. A world works without access to the source catalog.

Use little-endian row-major float64 bytes for the current field and reset
field. Keep the generation separately. A native selection carries its own
width, height, full-precision values and the effective rule at capture time.
Starting a world from it adopts that rule and centers the cells on a blank
field. Its generation starts at zero. A stamp copies the rectangle on the
target torus and keeps the generation and reset point. A differing rule
requires an explicit choice. Pass `allow_mismatch=True` or `allowMismatch: true`
to keep the destination rule. Pass `adopt_rule=True` or `adoptRule: true` to
adopt the specimen rule. Reject conflicting options and invalid kernels
before changing any cell. Never stamp Classic cells across families.
See [live experiments](lenia-experiments.md) for undo and portable storage.

An older Zoo capture without rule metadata has unknown settings. Allow
the historical paste into Classic with an advisory. Do not infer its rule
from the name, or assign a new rule to it during a read.

## Placement and tests

Start with a zero field, 256 × 256 by default. Both dimensions must fit
the crop and be at least 2R + 1. Set the top left to
`(floor((width − crop_width)/2), floor((height − crop_height)/2))`.
Divide each byte by 255 in binary64, with y increasing down the rows.
Do not scale, rotate, wrap or clip the crop. Use this array at generation
zero as the reset start in the existing Classic simulator. Native saves
keep full float64 cells. This interchange format is for importing starts.

The fast checks use the following [reference fields](../vectors/lenia-classic/).
Each directory contains the native crop and complete fields for generations
0, 1 and 10. The numeric rule in `params.json` permits an independent replay
without loading the catalog.

| Source index | Code | Specimen | What it exercises |
|---:|---|---|---|
| 4 | O2u | Orbium | Polynomial core and growth |
| 231 | 3GH2s | Hydrogeminium | Three bands with weights 11/12, 11/12 and 1 |
| 212 | 3C0ll | Cumulocircium | Zero middle band |
| 339 | 5Q7s | Heptaquadrium | Five ordered bands |
| 593 | ~4T2v | Ditubium | Zero inner band and exponential core |
| 64 | ~S2p | Discutium | Step core and step growth |
| 65 | ~H3p | Trihelicium | Second step profile and odd crop |
| 22 | O4dp | Parorbium | Legacy exponential core and Gaussian growth |

[Parorbium dividuus pedes](../vectors/lenia-classic/parorbium-256/params.json)
is row 22, code O4dp, ID `chan-f0a03edb03a6e106`. The 79 × 54 crop starts
at (88, 101). Its R, T, m, s are 25, 10, 0.11 and 0.011. Its sole weight
is 1. Verify the crop and generation zero exactly, then compare every
finite cell at generations 1 and 10 within 1e-6 absolute error. Validate
the whole field, since plausible mass alone can hide misplacement.

These checkpoints come from Chan's unmodified Board and Automaton classes
at the pinned revision on NumPy CPU, with centered Board.add, stored R,
one channel, one kernel, hard clipping, continuous values and no noise or
transforms. They are independent of the Heaton-Life vector generator.
See the [fixture notes](../vectors/lenia-classic/parorbium-256/README.md).

## Complete reference check

The default suites check the published counts for codes, profiles and multiring
rules. To replay every record, supply the independent `Lenia-catalog-reference.zip`
fixture using an absolute path. Run these commands from the library root.

```sh
export HEATON_LIFE_LENIA_REFERENCE=/path/to/Lenia-catalog-reference.zip
(cd python && .venv/bin/python -m pytest -q tests/test_lenia_reference.py)
dotnet test dotnet --filter FullyQualifiedName~LeniaReferenceTests
```

The archive contains Chan's source data, a manifest and little-endian CPU
fields. The pinned SHA-256 of `manifest.json` is
`9718faec3ed33da95535ad85fc5072f139bee048106025a34f2c584bff2f59aa`.
Both tests verify hashes before comparing the 530 exact starts and 543
evolved fields, then check lossless native resume and reset. An unreadable
or different archive fails the check. See the [device results](../docs/audits/lenia-catalog-1g.md).

## Reviewing a catalog update

From the Python project, run `.venv/bin/python tools/audit_lenia_catalog.py`
to check the packaged source and manifest. Pass a candidate `animals.json`
as the last argument to compare revisions. The command never writes the
manifest. It reports added, missing, ambiguous and repeated matches, as
well as changes to crops, rule parameters, taxonomy, names and row numbers.
A match by code and name when a crop changes is only a suggestion. Reconcile
IDs by hand, review the upstream license, pin the revision and source digest,
and verify new crop digests against independent reference data before updating.
