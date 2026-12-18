# Flow-Lenia compatibility and experiments

**December 17, 2026.** On the tested CPU builds, Python, .NET and Unity matched the four Flow-Lenia reference cases, all **530 Classic creatures** and all **357 Expanded records** in the selected reference sets. Counts are by record. The maximum permitted absolute error is 10⁻⁶ per evolved cell or local strength. Starts and restored reset fields must be exact.

## Reference data

| Independent reference | What was checked | Result in each implementation |
|---|---|---|
| [Bert Chan’s Classic catalog](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python) | 256 × 256, including 402 multiring creatures | 530/530 starts and 543/543 evolved fields |
| [Chan’s Expanded files](lenia-expanded.md) | 12 source files, 128 × 128, one to seven channels | 357/357 starts, JSON round trips and resets, 369/369 evolved fields |
| [Plantec’s Flow-Lenia](https://github.com/erwanplantec/FlowLenia/tree/dce428c6b0c5079a06e5606fb7b5ac1fe1323bc5) | 64 × 64, single, coupled, embedded and boundary cases | 16/16 density checkpoints and 4/4 parameter checkpoints, including generation zero |

The [paper](https://arxiv.org/pdf/2212.07906) by Plantec, Hamon, Etcheverry, Oudeyer, Moulin-Frier and Chan describes the transport model. The [specification](../../spec/lenia-flow.md) compares the paper and the pinned CPU implementation. The [fixture generator](../../vectors/lenia-flow-environments/README.md) hashes the original modules and runs the upstream JAX models in binary64 on fixed inputs. It records generations 0, 1, 5 and 10. The embedded case tests deterministic softmax mixing. The two-population starter uses mass-weighted averaging, checked separately against the specified mixing rule. Upstream’s experimental average branch reduces the parameter tensor into density, so its output is excluded.

| Worst absolute error, rounded up | Python | .NET | Unity |
|---|---:|---:|---:|
| Classic | 4.50 × 10⁻¹⁵ | 1.44 × 10⁻¹³ | 1.44 × 10⁻¹³ |
| Expanded | 8.39 × 10⁻¹⁵ | 1.10 × 10⁻¹³ | 1.10 × 10⁻¹³ |
| Flow, density and local strengths | 1.03 × 10⁻¹⁴ | 5.27 × 10⁻¹⁴ | 5.27 × 10⁻¹⁴ |

The Classic run includes one search candidate per catalog ID, native save and reset in the locally built Python and .NET packages, and a separate 543-field run in the macOS player. Unity Editor also compared the six first-step diagnostic planes for every Classic creature. The [Expanded selection](lenia-expanded.md) includes only the first complete object from the mixed text in 233p. Each match applies at the listed checkpoints. Chaotic trajectories may diverge over a long run.

## Does transport conserve mass?

Both libraries ran each of the four reference starts, the two-population starter and the same starter with a barrier for 256 steps. We checked nonnegativity, finiteness and mass after every step. The largest relative change in any channel was below 6.87 × 10⁻¹⁴, against the 10⁻⁹ limit. The original single-channel [Flow vectors](../../vectors/lenia-flow) remain unchanged.

In a separate exchange test, Python wrote 48 experiments at sizes 37 × 31 and 33 × 38. .NET advanced each four steps and exported it back to Python. These cases cover one through four channels, up to 16 interactions, both gradient profiles and boundaries, all three mixing choices, four footprint widths, walls, signed rates and scheduled events. Reset fields matched exactly. Maximum differences were below 1.25 × 10⁻¹³ in density and 8.31 × 10⁻¹⁴ in local strengths.

## What did the obstacle change?

Start **Two populations** on a 64 × 64 torus with diffusion 1. Add a source of 0.027 per step at (26, 32) and a sink of 0.019 at (38, 32). Keep both rates in the control. Use these events in the treatment. Event numbers specify the generation **before** the transition.

| Generation | Event |
|---:|---|
| 3 | Inject 1.25 at (29, 32) |
| 6 | Drain up to 1.8 at (39, 32) |
| 9 | Add noise with amplitude 0.00025 and seed 153 |
| 12 | Drain up to 2 at (29, 32), then inject 0.625 there |

At step 16, the upper-gap treatment ended with 98.990455 units of mass. It started at 97.2, added 2.813072 and removed 1.022617. Sinks can remove only the available mass. Across all 12 diffusion and layout combinations the absolute residual was below 4 × 10⁻¹³. Each library saved the upper-gap treatment at step 7 and resumed the other’s file through step 16. Same-runtime reloads reproduced both the field and its maps exactly.

At diffusion 1 the final similarity to the control fell from 0.852306 on the open board to 0.587548 with an upper gap. To isolate the wall, compare these two treatments with the same event schedule. To repeat the trial in code, see the [Python](../../python/README.md) and [.NET](../../dotnet/README.md) examples. For interactive steps see the [desktop](../manual-app.md#flow-lenia-experiments) and [mobile](../manual-mobile.md#flow-lenia-experiments) manuals.

| Objective over 16 steps | Winning diffusion | Mean on open and upper | Mean on lower and center |
|---|---:|---:|---:|
| Robustness | 1 | 0.870066 | 0.870064 |
| Recovery | 0.5 | 0.724131 | 0.724206 |
| Progress toward (49, 32) | 0.5 | −0.010009 | −0.010009 |

The search ranks three candidates using the first two layouts. Only the selected candidate is evaluated on the other layouts during search. Python, .NET and Unity agreed on each winner and both scores within 10⁻⁶. All tested settings increased mean distance from the target in this example. This search gives no evidence of successful navigation.

## Original Flow performance

On this Apple silicon Mac the previous and current local .NET packages produced identical state hashes after 100 steps for 64 × 64 and 128 × 128 default worlds. Neither allocated managed memory in the measured batches. We warmed up for 50 steps, reset before each batch and timed 100 steps seven times with tiered compilation off. We repeated in reverse order. The two-run mean of the medians increased from 30.52 to 40.27 ms on 64 × 64 and from 141.40 to 178.39 ms on 128 × 128. These local measurements, taken during other tests, suggest a CPU cost of about 32% and 26% respectively. Device timings require separate measurement.

## Scope and remaining limits

- The model supports Gaussian growth, at most four channels and sixteen interactions. The Plantec profile fixes three kernel centers and widths. Stochastic inheritance, mutation and learned sensorimotor policies remain outside the tested profiles. [Sensorimotor Lenia](https://developmentalsystems.org/sensorimotor-lenia-companion/) inspired the obstacle and target trials.
- The search varies diffusion only. It leaves the source unchanged. Imported files can supply other transport settings. The PyQt panel limits each trial to 128 steps. The library allows up to 100,000. Long searches and wide footprints can be expensive on the CPU.
- Use version 3 **.hlenia** for the whole extended experiment. Unity disables partial stamping, Zoo captures, resizing and reseeding for these worlds. Existing Clumping soup worlds retain the original defaults and version 1 files.
- Unity uses the same Core and IO assemblies as .NET. Tests included macOS standalone save and cold relaunch, Editor tests and simulated phone, foldable and tablet layouts. PyQt ran offscreen. Physical mobile devices, signed store builds, Windows and Linux players were outside this run.
