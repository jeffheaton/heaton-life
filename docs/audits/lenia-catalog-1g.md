# Classic Lenia compatibility and device checks

The December 17, 2026 local test build used Heaton-Life 1.3.0 and Unity 6000.5.0f1. These results apply to this checkout, including uncommitted changes. The library build identified itself as `2a10e2802e4a-dirty`. The staged Core and Lenia.IO assemblies matched the rebuilt, stamped NuGet payloads byte for byte.

## Catalog coverage

The source was [Bert Chan’s animals.json](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals.json), distributed under the [MIT license](../../python/src/heaton_life/lenia/data/LICENSE.md). Its 614 rows contain 530 Classic creatures, 66 headings, 2 SmoothLife examples and 16 Conway examples. The last two groups are skipped. There are 439 distinct codes. Use stable IDs to distinguish records, including the two entries named Orbium virtualis.

| Classic profile | Checked | Passed |
|---|---:|---:|
| Polynomial kernel and growth | 523 | 523 |
| Exponential kernel and Gaussian growth | 5 | 5 |
| Step kernel and growth | 2 | 2 |
| **Total** | **530** | **530** |

The total includes 402 multiring rules. All 530 catalog records survived Chan JSON export and reimport. The Python wheel and NuGet packages produced identical catalog JSON. In both directions they also restored native checkpoints with exact rule values, generation, current cells and reset cells. The threaded, offscreen PyQt browser opened, stepped and reset every creature. Unity tested all 530 through the Zoo and verified the cells, rule and exported identity.

## Independent reference fields

All targets reproduced all 530 initial fields exactly on a 256 × 256 torus. Each run checked every cell at generation 1 for all 530 creatures and generation 10 for the 13 records with a second reference. The tolerance was 0.000001 in absolute cell value. Errors below are rounded upward to three significant digits.

| Target | Environment | Fields passed | Maximum error bound |
|---|---|---:|---:|
| Python and PyQt | macOS, installed wheel | 543/543 | 4.50 × 10⁻¹⁵ |
| .NET | macOS, installed NuGet packages | 543/543 | 1.44 × 10⁻¹³ |
| Unity Editor | macOS, Python catalog export | 543/543 | 1 × 10⁻⁶ |
| macOS 26.7.3 | Apple silicon, Mono | 543/543 | 1.44 × 10⁻¹³ |
| Windows 11 | Parallels VM, x64 Mono player | 543/543 | 1.42 × 10⁻¹³ |
| Android 17 | Physical Pixel 10, ARM64 IL2CPP | 543/543 | 1.43 × 10⁻¹³ |
| iOS 27.2 | iPhone 18 Pro simulator, IL2CPP | 543/543 | 1.44 × 10⁻¹³ |
| iPadOS 27.2 | iPad Air 11-inch simulator, IL2CPP | 543/543 | 1.44 × 10⁻¹³ |

Each standalone player passed its built-in math self-check, search and cancel, and an import through JSON export test for Hydrogeminium and both Orbium virtualis records. Each stepped ten times, saved, reopened, reset and checked a Zoo capture. A second process launch restored the last world at generation 10 and confirmed its cells, settings, reset point and all three Zoo captures.

On the Pixel, touch input opened the saved world, World settings and stamp catalog. Searching for `3GH2s` returned one match. **Export JSON** opened Android’s document picker. Canceling left the local file available. Python read the exported rule and all 65,536 quantized cells matched the independent generation-ten field after rounding to eight bits.

## Regression and recovery

| Check | Passed | Skipped |
|---|---:|---:|
| Python full suite | 3,452 | 7 |
| .NET Release full suite | 3,065 | 6 |
| Unity EditMode with the additional reference vectors | 1,393 | 0 |
| Unity PlayMode full suite | 685 | 12 |
| Unity PlayMode follow-up for saving, importing, resizing, history and Zoo | 90 | 0 |

The follow-up reran overlapping tests after the last recovery edits. The new library compatibility test in each language also passed separately, both with and without the complete reference archive. Ruff, scoped Python type checks and .NET formatting passed. Full-project mypy reported 1,779 diagnostics in 50 Planets files. Those files were outside the Lenia work.

A .NET harness used the tagged v1.2.0 serializers and archived Core assembly to create an old world and Zoo entry. The current Unity assembly read a separate copy. The IDs, name, favorite flag, generation 6 cells, generation 2 reset cells and Zoo payload survived. All 16,384 cells agreed exactly after continuing to generation 7. This exercised the old file formats without installing an old store build. Editor tests also covered a missing reset file, a pause followed by a controller restart, failed writes, interrupted replacement, save retry, and unknown versions.

## Mobile layouts

The Lenia browser, World page and Zoo passed the dedicated test on nine simulated phone, tablet and foldable screen configurations. The broader mobile check recorded 424 screen layouts across those configurations. All safe-area invariants passed.

The separate exact comparison against the November 23 v1.2.0 baseline failed. For example, the Worlds screen now has a Manage control beside Delete. To isolate this change, the same check ran against a disposable copy of the pre-1G sources. All nine screen dumps, the summary, the empty invariant report and the touch-target report matched the current run byte for byte. The old baseline was left unchanged. The advisory report still lists 203 distinct controls under 48 units in at least one direction across the app, up from 202 in the older baseline. The additional control is Manage.

## Remaining limits

- The paired physical iPhone 13 Pro accepted the development install, but iOS blocked launch while locked. Physical iPhone and iPad behavior remains unverified. The temporary test apps were removed.
- Player file checks used local paths. Native desktop file panels, Apple security-scoped URLs, external file associations, Android document-provider completion and sharing to another app still need interactive verification. The Android picker was canceled before saving an external copy.
- The numerical checks cover short runs. They do not establish long-term creature survival, thermal stability or sustained memory use. Hardware-specific graphics coverage is limited by the Windows VM and Apple simulators.
- Classic exchange covers two dimensions, one channel and one kernel. Additional dimensions, channels and kernels are outside this format. Chan JSON quantizes cells to eight bits. Use a native world to preserve doubles, generation and reset. Older captures without rule metadata retain unknown settings.
- These local test builds were not signed for distribution or published. See the [desktop](../manual-app.md#catalog-compatibility) and [mobile](../manual-mobile.md#catalog-compatibility) guides for workflows and the [specification](../../spec/lenia-catalog.md#complete-reference-check) for reproduction.
