# Expanded Lenia compatibility

On December 17, 2026, Python, .NET and Unity matched all **530 Classic creatures** and **357 Expanded records** in the reference sets below. The Expanded set is a specified subset of Bert Chan’s experiments. Counts refer to records and include repeated names. They do not establish compatibility with every file in the upstream repository.

## Reference runs

Use Bert Chan’s [Lenia repository at adfc5429](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python). For Expanded, verify each source file against the Git tree and use the CPU Board and Automaton from [LeniaNDKC.py](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/LeniaNDKC.py#L75-L504). The source SHA-256 is `ffd8e4cc83156f44fb8f3ceae64c79517636713ce9414d2b9a49c397a9c61e99`. Use two dimensions, a 128 × 128 torus, the native centered crop, no extra rescaling and the file’s channel count. Preserve the order of interactions. The first T determines dt, including in 233p.

| [Source files](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python/found) | Channels | Kernels per creature | Records |
|---|---:|---:|---:|
| 212, 213 | 1 | 2, 3 | 132 |
| 221, 222, 223 | 2 | 4, 6, 8 | 70 |
| 231, 232, 233p | 3 | 9, 12, 15 | 87 |
| 241 | 4 | 16 | 48 |
| 251 | 5 | 25 | 1 |
| 261 | 6 | 36 | 16 |
| 271 | 7 | 49 | 3 |

Take all 356 cell-bearing objects in the eleven numeric files. Ignore headings. For [233p.json](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/found/233p.json), take only the first complete object because the file mixes data with notes. Extract each record before using the single-creature importer. Compare all initial planes byte for byte, round-trip the eight-bit start through JSON and check every cell at generation one. Continue record zero in each of the twelve files to generation ten. Save and reopen every resulting experiment, then reset to its original start.

| Test | Python | .NET | Unity |
|---|---:|---:|---:|
| Expanded starts, JSON and full-precision reloads with reset | 357/357 | 357/357 | 357/357 |
| Expanded reference fields after evolution | 369/369 | 369/369 | 369/369 |
| Largest absolute Expanded cell error | 8.39 × 10⁻¹⁵ or less | 1.10 × 10⁻¹³ or less | 1.10 × 10⁻¹³ or less |
| Classic starts | 530/530 | 530/530 | 530/530 |
| Classic reference fields after evolution | 543/543 | 543/543 | 543/543 |

The Classic replay uses the [original catalog procedure](../../spec/lenia-catalog.md) at 256 × 256, including 402 multiring records. The worst absolute cell error across the tested Classic runtimes was below 1.44 × 10⁻¹³. The acceptance threshold in both sets is 10⁻⁶. Equality at these checkpoints does not imply that long chaotic runs stay synchronized.

## Reproduction and application checks

- The [shared fixture](../../vectors/lenia-expanded/README.md) includes 12 uncompressed numerical fields inside a ZIP file. Run `python -m pytest tests/test_lenia_interactions.py tests/test_playground_interactions.py tests/test_playground_lenia_expanded.py` from Python, `dotnet test --filter FullyQualifiedName~LeniaExpandedCoreTests` from .NET and the Unity EditMode and PlayMode tests matching `LeniaExpanded`.
- Python and .NET exchanged twelve full-precision experiments and resumed an interrupted 15-candidate search in both directions. The scored channel was 2 and the varied interaction was 4. The proposal fields, rules and winning identifiers matched. A separate synthetic 64 × 32 test with eight planes and 64 interactions matched across Python and .NET within 6.67 × 10⁻¹⁶ at generation five. This limit case has no Chan reference.
- For Found #16, compare the untouched rule with a copy whose interaction from 0 to 2 has strength zero. On the same centered start, channel 2 mass after 20 steps was 590.434 and 564.117 respectively. The original has three positive inputs to this plane. Removing one changes the normalization of the other two.
- The PyQt tests exercise preview, opening, stamping, solo and composite display, selective painting, validation, undo, redo, measurement, comparison and reopening all planes. The macOS standalone Unity test checked all Classic starts and evolved fields, then exercised three-channel editing, inspection, Zoo, experiment save and cold restart. Unity also uses the same .NET Core and IO assemblies for its editor checks.

## Limits

Read the [network specification](../../spec/lenia-expanded.md) for channel order, memory estimates and file versions. Support covers deterministic two-dimensional Classic updates, one shared growth selector, up to eight planes and 64 interactions. A single JSON export quantizes the common crop. Native experiments preserve both clocks and unquantized fields. A world’s channel count is fixed for live edits and stamps. Open a different world to change it. Asymptotic and Flow remain single-channel. Physical iOS and Android devices and Windows and Linux standalone players were not tested in this pass.
