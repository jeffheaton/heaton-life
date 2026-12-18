# Custom Flow-Lenia courses

A course compares one change to a growth interaction across user-supplied
starting worlds. Run the existing [Flow scenario](lenia-flow.md) evaluator
with layout `open`. This adds no extra wall. Both arms keep all captured
walls, resources and local strengths. The treatment follows the original
event schedule. The paired control omits scheduled events. A second,
separate comparison evaluates the original rule alongside the fitted
rule. Both use the identical course.

## Layouts and splits

Capture the current generation and fields as a new reset point with
[Flow experiment version 3](lenia-flow.md#limits-and-storage). Keep the
clock, seed, transport settings, both mass counters, local parameters
and all events. Each layout has an in-bounds integer target (x, y).
Allow wall and toroidal boundaries. Boards may have different dimensions
and transport. Require the same ordered Lenia rule on every board.

Use 2–32 layouts, including at least one **train** and one **held out**.
**Stress** layouts are optional. Reject repeated starts anywhere in the
course. Compare the complete density field and [environment](lenia-flow-search.md)
including the clock and ordered events. Changing the target, split or
world seed alone cannot create a new example. Related layouts can still
be highly correlated. Use independently designed tests for claims of
generalization.

## Fit and evaluate

- Choose one interaction by zero-based index, a horizon from 1 to 4,096
  updates and one objective. Each clock must fit signed int32 after the
  last update. Limit the estimated transport workspace of each layout
  to 96 MiB. Train sequentially on private copies.
- Supply two nonempty ordered lists of finite binary64 values. Require
  positive σ and at most 256 pairs. Vary μ in the outer loop, σ in the
  inner loop. Default to the [published grid](lenia-research.md#a-learned-two-channel-course).
  Each pair replaces only the chosen interaction's μ and σ. Restore the
  exact original start for every trial. Duplicate pairs are permitted.
- **Progress** is the distance gained toward the target divided by the board
  diagonal. **Robustness** is the mean similarity to the undisturbed arm
  over the horizon. **Recovery** is the final similarity. Use the ordinary
  FlowScenario definitions, including empty states and periodic distances.
  With identical nonempty arms, robustness and recovery equal one. Add
  scheduled disturbances to make these objectives useful. Neither mass
  gain nor progress implies passage through a barrier.
- Score only the training layouts in input order, using their unweighted
  mean. Replace the incumbent only when the new mean exceeds it by more
  than 10⁻¹². Progress callbacks count finished candidates. Cancellation
  must also be honored during final evaluation. Do not return partial fits.
- Freeze the winner. Then run the unmodified baseline followed by the
  winner on every layout, in input order. Total scenario evaluations
  equal candidates × training layouts + 2 × all layouts. Report all
  trial scores and mass ledgers. Treat repeated tuning against the held-out
  split as training. Choose fresh tests before reporting generalization.
- Export the winning layout as an ordinary version 3 `.hlenia` experiment
  at its captured start. The standard course reproduces the seven original
  boards and selects μ = 0.1, σ = 0.04. The fitted-rule reader for that
  demonstration still accepts only the original two-channel rule family.

## Portable recipe

A `.hcourse` stores the reproducible inputs. Training results are a
separate UTF-8 CSV. Multi-byte numbers are little-endian. Integers are
signed int32. Bound the complete file to 64 MiB including its digest.

1. Write the eight ASCII bytes `HCOURSE1`. Write six integers for horizon,
   interaction, objective (0 progress, 1 robustness, 2 recovery), number
   of means, number of widths and number of layouts.
2. Write all means then all widths as binary64.
3. For each layout write four integers for split (0 train, 1 held out,
   2 stress), target x, target y and experiment byte length. Append the
   complete experiment. Require equal current and reset clocks, density,
   local fields, walls, resources and counters. Preserve the original
   experiment bytes on a read/write round trip.
4. Append the raw 32-byte SHA-256 of all preceding bytes. Verify the
   digest, bounds, experiment checksums, profile and semantic constraints
   before use. Reject extra bytes.

CSV version 1 uses the following header and LF line endings.

```text
version,phase,candidate,case,split,objective,steps,interaction,mu,sigma,target_x,target_y,generation,score,robustness,recovery,progress,mass,injected,removed,residual
```

Write `selection` rows in candidate order then training layout order.
Follow with interleaved `baseline` and `winner` rows for each layout.
Indices start at zero. Baseline uses candidate −1. Each row records
the actual pair, initial generation and objective for that case.
Use invariant round-trip precision. Compare discrete columns exactly
and numerical measurements within 10⁻⁶ absolute error.

See [reproduction data](../vectors/lenia-custom-course/README.md) for
the training split, portability checks and independent transport inputs.
