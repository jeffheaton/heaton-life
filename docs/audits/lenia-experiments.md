# Live Lenia experiment checks

On December 17, 2026, the local Python, .NET and Unity builds preserved all **530 Classic creatures** in [Bert Chan’s catalog](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals.json). The counts refer to distinct records, including those with repeated names or codes. The catalog contains 523 polynomial, five exponential and two step profiles. Of these, 402 use multiple rings.

## Edit Orbium at generation 150

Use **Orbium virtualis** with ID `chan-5eee3cb8e158551d`, code `O2v` and T = 320. Another entry shares its name and code. On a blank 256 × 256 torus, advance 150 steps at the catalog settings, set the reset point here and change only σ from 0.004 to 0.005. Run 50 more steps. The [Python](../../python/README.md#edit-a-living-orbium-and-save-the-experiment) and [.NET](../../dotnet/README.md#edit-a-living-orbium-and-save-the-experiment) examples perform this experiment. The [desktop](../manual-app.md#save-and-resume-a-live-experiment) and [mobile](../manual-mobile.md#save-and-resume-a-live-experiment) manuals describe the controls.

We generated independent fields using Chan’s unmodified [Board and Automaton](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/LeniaNDKC.py#L75-L504) on the NumPy CPU backend. The [manifest](../../vectors/lenia-experiments/orbium-256/manifest.json) records the source hashes, backend, edit, precision and field digests. The reference data includes Chan’s [MIT license](../../vectors/lenia-experiments/orbium-256/LICENSE-Chan.md).

Python, .NET and Unity EditMode matched every cell at generations 150, 151 and 200 within an absolute tolerance of 10⁻⁶. The edit itself kept every current and reset byte and both counters. Undo restored the original cells and rule at 150. Redo restored the edited result at 200. Opening the Mac player’s saved experiment in Python reproduced generation 200 within 2.25 × 10⁻¹⁵ of the reference. Reset restored generation 150 within 2.59 × 10⁻¹⁵ and retained σ = 0.005.

## Catalog and file exchange

| Check | Result |
|---|---|
| Exact initial fields on the 256 × 256 torus | 530 of 530 |
| Independent CPU field comparisons | 530 at generation 1 and 13 at generation 10, all within 10⁻⁶ |
| Threaded PyQt browser with the installed wheel | 530 edits, undo, redo, saves, reloads and resets passed |
| Painted Python → .NET → Unity Editor → Python worlds | 530 of 530 retained both fields byte for byte, with matching rule, source, seed and counters |
| Next step after the painted exchange | Maximum absolute cell difference from Python below 1.04 × 10⁻¹⁴ in both .NET and Unity |
| Unity app import, duplicate, reopen, export and reset | Classic, Asymptotic and Flow passed, including distinct current and reset generations |
| Standalone Mac player | 530 exact starts, 543 fields within 1.44 × 10⁻¹³, Orbium edit and cold reopen passed |

For each painted case we stepped once, set two cells to fractional values that cannot survive an 8-bit export and saved a [portable experiment](../../spec/lenia-experiments.md). We compared parsed manifest values and the binary field payloads separately. JSON spacing and equivalent numeric spellings may differ. The unchanged reset field also had to match Chan’s initial field digest. The app tests included a rejected corrupt import, a rejected edit, a rule change during playback, timeline branching, adoption with a stamp and a seeded reset after changing radius.

## Repeat the numerical checks

Run from the library root. The three edited Orbium checkpoints are in the repository. Set the environment variable to the [complete reference archive](../../spec/lenia-catalog.md#complete-reference-check) to enable all 543 additional comparisons.

```sh
export HEATON_LIFE_LENIA_REFERENCE=/path/to/Lenia-catalog-reference.zip
(cd python && QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_lenia*.py tests/test_playground_lenia.py)
dotnet test dotnet -c Release --filter FullyQualifiedName~Lenia
```

Unity’s EditMode tests read the same edited Orbium fields. The PlayMode suite exercises the live controls, history, file imports, native saves and Zoo. The macOS player check uses a separate test installation and two launches.

## Limits

- The Chan comparisons cover 2D, single-channel, single-kernel Classic Lenia. Asymptotic and Flow have their own cross-runtime tests. The checkpoints establish short-run agreement. They cannot predict long-term survival.
- A portable file stores current and reset cells, both generations, the active rule, seed and available origin metadata. Timeline and undo history stay in the session. Chan JSON rounds cells to eight bits. Use plain `.hlenia` for exchange with the libraries. Unity also recognizes a gzip wrapper.
- The Unity UI passed nine simulated phone, tablet and foldable configurations. This run covered the macOS standalone player. Windows, iOS, Android, physical touch, native file dialogs and sharing need separate checks for this version. [Earlier platform results](lenia-catalog-1g.md) predate live editing.
