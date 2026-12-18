# Checking a Lenia discovery

The December 18, 2026 Mac run retained **530 of 530 Classic creatures**.
All 543 Classic evolution checks and the 132 new search fields passed.
The main finding from the longer runs is that a high score at 160 steps
can predict survival while doing a poor job of ranking later behavior.

## What changed

- **9A.** Automatic tracking respects the transport boundary of Flow worlds.
  Wall measurements use ordinary positions and neighbors. A pair of masses
  at x = 0 and 63 gives two bodies centered at 31.5 with walls and one
  body centered at 63.5 on the torus. Search selection keeps version 1.
  The [separate report](../../spec/lenia-validation.md) records survival,
  localization, speed, directionality, stability, recovery and shape evidence.
- **9B.** Python and .NET share [the search contract](../../spec/lenia-search.md).
  PyQt and Unity support search, exchange, animated review, lineage, replay,
  and saving individual finds. Optional [adaptive maps](../../spec/lenia-optimization.md)
  and weighted objectives use the existing evaluator. The bounded CMA-ME
  emitter adapts the selected interaction's μ and σ.
- **9C.** Recheck finalists against independent perturbations and an ancestor.
  Compare aligned shapes and require similar, persistent daughters for the
  replication screen. Inspect [nearest starts and score ties](../../spec/lenia-discovery.md).
  A result within 0.001 of another selection score merits a closer look.
- **9D.** Resume and inspect the same checkpoint across all four surfaces.
  Preserve IDs, trials, saved edits and lineage. Check short winners and
  report later ranking changes separately.

## Reference checks

The reference source was [Bert Chan's Lenia CPU implementation](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python).
Use maximum absolute cell error ≤ 10⁻⁶ for evolution. Decoded starts must
match exactly. Scores, challenges, matching criteria and search algorithms
are Heaton-Life measurements. Chan's code supplies the comparison fields.

| Case | Coverage | Largest cell error |
| --- | --- | ---: |
| Classic | 530 starts and resets, 543 checkpoints, including 402 multi-ring creatures | 1.44 × 10⁻¹³ or less |
| Expanded | 357 records, including 12 ten-step comparisons | 1.10 × 10⁻¹³ or less |
| 3D Classic | 36 exact starts and first updates, 108 views | 8.88 × 10⁻¹⁴ or less |
| Orbium discovery | 2 methods × 33 proposals × 2 starts at update 12 | 4.17 × 10⁻¹⁴ or less |

Python, .NET, and the Mac player checked the Classic fields. Unity Editor
also checked the first step and inspection planes, the Expanded records,
3D starts and first steps, and [all 132 evolved search fields](../../vectors/lenia-optimization/README.md).
The search fixture uses Orbium unicaudatus, ID `chan-d6475252fc81b1c0`.
The original Unity shortcut uses Orbium virtualis. Both remain available.
The installed Python wheel and local NuGet packages reproduced all 19
prior comparison tables byte for byte. The Mac player also passed its
standalone self-check and cold reopening of the Zoo, worlds and search.

## Interchange results

Begin in Python on a 3 × 3 grid with six rounds of four offspring, a
12-step horizon, four-step warm-up and two-step interval. Use speed and
mass on a 5 × 5 adaptive grid with objective weights 3, 2, 1. Enable
cell edits and use selection seed 17. Stop after 17 completed proposals.

| Family | Method | Final count | Winner ID | Occupied bins |
| --- | --- | ---: | ---: | ---: |
| Classic | MAP-Elites | 33 | 0 | 12 |
| Classic | CMA-ME | 33 | 0 | 11 |
| Expanded | MAP-Elites | 33 | 2 | 17 |
| Expanded | CMA-ME | 33 | 2 | 14 |

Both directions of the Python and .NET exchange passed for all four
rows. The Unity Editor independently resumed each checkpoint. The app's
desktop file handler also opened the Classic CMA-ME checkpoint, resumed
a private copy and exported it without altering the original.

PyQt opened all five exports, compared the map and lineage, selected
candidate 4, ran seven arms at 32 and 128 updates, and saved the search
and trial CSV. The packaged .NET reader checked the starts, rules, IDs,
seeds, ancestry, bins, winners and 70 rows. Maximum report difference
was below 2.71 × 10⁻¹³. The standalone Mac player independently repeated
both Classic schedules and matched the same 14-row review for each.

The Classic center candidate matched the original Orbium exactly.
It survived the noise and both unseen single-cell challenges at 128
updates. Damage and the absorbing stripe eliminated it. The unperturbed
control and ancestor are reported separately from the three successes
in five challenges.

## Longer runs

Reopening the archived 129-candidate mover search in Python reproduced
all 1,548 earlier observations. These use a trailing 120-step window of
version 1 measurements. The minimum over the original three trials
determines each new ranking. The fourth trial, seed 731, is independent.

| Update | Leader | Original winner #27 | Original runner-up #104 | Original top ten retained |
| ---: | ---: | ---: | ---: | ---: |
| 160 | #27 | 1 | 2 | 10 |
| 512 | #101 | 53 | 9 | 3 |
| 2,048 | #95 | 74 | 5 | 5 |

The first two selection scores differed by about 0.000081. All 97
original movers still moved on their original starts at 2,048 updates.
Longer observation made a larger difference to the order than to survival.

A separate version 2 test checked movers #27, #104, #95, #101 and
oscillator #58 from its own archive. Python and .NET agreed on survival,
body count, shape period and replication for all 105 arm and horizon
combinations. Every control survived. All five failed the damage test.
Only #95 survived the stripe, giving it 4 of 5 successful challenges at
2,048 updates. The other four each survived 3 of 5. Oscillator #58's
control had an eight-step period at 160 and 2,048 updates, with no
confirmed period at 512. In three of the 35 final trials the occupied
area differed by one or two cells between the two libraries. The largest
absolute validation score difference was 0.005903 or less.

## Flow and scope

Flow-Lenia uses [Plantec's reference](../../vectors/lenia-flow-environments/README.md).
All four environments, mass checks, restarts and diffusion scenarios
passed. Rerunning the 24-rule course selection reproduced the training
table, fitted rule and all 14 baseline and fitted rollout fields on
seven layouts. With the fitted rule, layout 3 sustained a crossing
from step 19 and finished with 16.16% of mass beyond the divider.
Layout 6 never met the threshold. The crossing API is available in the
libraries. The Unity course retains its existing replay controls.

The search supports 2D Classic, Expanded, Asymptotic and original Flow.
Extended Flow uses the separate scenario tools. There is no 3D search
or new simulation backend. Shape matches, recurrence and replication
are evidence for visual review. Long searches can diverge near score
and bin boundaries. Keep the original archive and CSV. The Mac run
included simulated narrow layouts. Physical devices, mobile share sheets
and other operating systems were outside this test run.

## Mac regression results

| Suite | Passed | Skipped | Failed |
| --- | ---: | ---: | ---: |
| Python | 3,640 | 7 | 0 |
| .NET | 3,181 | 6 | 0 |
| Unity EditMode | 1,419 | 0 | 0 |
| Unity PlayMode | 740 | 12 | 0 |
| Unity Lenia PlayMode (overlaps full run) | 55 | 0 | 0 |

The focused PlayMode run includes the final desktop file exchange test.
Counts overlap with the broader run. No Lenia check was skipped.
