# Geographic coupling across resolutions

In version 0.1.0, R03 and R06 selected a row-major cell using a single uniform draw. Every equal-area cell had the intended chance within one run. When the grid changed, some bits that selected longitude on the coarse grid selected latitude on the fine one. A seed comparison therefore sampled different geographic opportunities as well as different representations of the surface.

## One physical location per proposal

The revised sampler treats a PCG32 word as two independent 16-bit ranks, one for normalized sin(latitude) and one for longitude in turns. It uses the top two bits as the high latitude bits, the next three as the high longitude bits, the next fourteen as the remaining latitude bits, and the last thirteen as the remaining longitude bits. This is a permutation of all 32 input bits. Every pair of ranks has equal probability. The first five bits retain the original 4 × 8 study location, which gives a direct control for the changed sampler.

For a rank r on an axis with n cells, choose the zero-based index floor[(r + ½)n/65536]. Each axis bin receives at most one rank more than any other. On a nested refinement, the selected fine region always belongs to the coarse region. On nonnested meshes, each selected region contains the same physical point. Temporal hazard, event dates, acceptance rules and the four trait/acceptance draws retain their previous definitions. The corrected geography changes which environment and parents these draws encounter. Once trajectories diverge, a common event mark can still succeed in one simulation and fail in another.

The three registered biological seeds (31, 57 and 83) together generated 491 origin and mutation opportunities by year 160,000,000. At 8 × 16, the old sampler put 425 of those opportunities outside their 4 × 8 parent region. The new sampler put zero outside. The mean great-circle distance between selected coarse and fine region centers fell from 68.51° to 13.29°. These distances measure discretization of opportunity sites, independently of whether an organism appeared. The regression test reproduces the counts directly from the two proposal streams. [Spatial sampling checks](../tests/test_spatial_refinement.py)

## Other sources of resolution sensitivity

The material rules operate on regional densities. A successful founder deposits a constant planet-mean mass of 0.00012 in its selected cell. Its initial local density is consequently 0.00384, 0.00864 or 0.01536 on the three study grids. A daughter receives 7% of its parent's local biomass density from one cell. For unit parent density this corresponds to the following whole-planet mean transfers. Both events balance the donor exactly within floating-point precision.

| Mesh | Daughter's initial planet-mean mass at unit local parent density | Decay rate of one smooth longitudinal dispersal mode, per Myr |
| --- | ---: | ---: |
| 4 × 8 | 0.00218750 | 0.009309 |
| 6 × 12 | 0.00097222 | 0.009486 |
| 8 × 16 | 0.00054688 | 0.009449 |

The final column isolates R06 neighbor exchange on a longitude cosine that completes one cycle around the planet. It uses h = 0.25 Myr, N cells, S sectors and the existing per-bond exchange fraction e = [1 − exp(−4 × 0.012 × N/24 × h)]/4. The mode's exact decay rate under that discrete update is −log[1 − 2e(1 − cos(2π/S))]/h. The range is under 2% across these three meshes for this mode. This check covers low spatial frequency along longitude at the study aspect ratio. It does not establish convergence at polar sites, short wavelengths or much finer grids.

Finer grids also sample more local variation in liquid water and temperature, apply the knowledge and construction thresholds over smaller areas and start each local founder or daughter over a smaller geographic footprint. Changing the founding or inheritance footprint requires a biological length scale and a rule for participating parent material. The paired study keeps these rules fixed to isolate the opportunity-location correction and the lineage cap.

A separate 72-run diagnostic tested a conservative fixed-area mutation transfer on these same three wet starter planets. It reduced the built-area discrepancy on the two finest meshes while increasing the coarse-to-fine discrepancy. The complete comparison includes the candidate rule and its adoption criterion. [Mutation footprint diagnostic](mutation-footprint.md)

## Finest grids and the integration interval

After observing changes in advanced classifications beyond the primary study's 16 × 32 mesh, we selected three sensitive histories for a targeted timestep check: deep-basin seeds 57 and 83 and temperate-basin seed 31. Use geographic sampling, unlimited lineages, a 160 Myr horizon and 16 × 32, 24 × 48 and 32 × 64 meshes. At each mesh compare the original 250 kyr populated step ceiling with 125 kyr and 62.5 kyr ceilings. All three ceilings are pinned explicitly for this comparison. The reference can take sterile steps up to 1 Myr. Both shorter policies apply from formation, including during the sterile period. Known proposal and moon boundaries can shorten any interval. The pending random states and event schedules at the horizon must agree across each seed's nine cases. Use the same Release C# host and 100,000-step ceiling, with 120 wall seconds per case. The eighteen additional runs start with formation checkpoints generated by Python, and are compared to the nine ordinary reference cases. This design changes all timestep-dependent processes together.

All 27 histories reached the horizon and retained matching proposal streams for their seed. Across the nine combinations of world, seed and mesh, halving the populated step from 250 to 125 kyr changed whether an advanced episode ever occurred in two cases. Halving again to 62.5 kyr produced zero further changes to that classification. The table shows final supported area as a percentage of the globe. A dagger marks a run that experienced an advanced episode at some time up to 160 Myr.

| History | Mesh | 250 kyr | 125 kyr | 62.5 kyr |
| --- | --- | ---: | ---: | ---: |
| Deep basin 57 | 16 × 32 | 58.98† | 55.08† | 55.47† |
| | 24 × 48 | 37.07† | 42.01† | 44.44† |
| | 32 × 64 | 24.61 | 27.98† | 27.83† |
| Deep basin 83 | 16 × 32 | 13.28† | 10.74† | 9.38† |
| | 24 × 48 | 31.08† | 25.52† | 22.74† |
| | 32 × 64 | 36.28† | 30.13† | 26.03† |
| Temperate basin 31 | 16 × 32 | 33.79 | 28.71† | 27.54† |
| | 24 × 48 | 29.34 | 19.97 | 17.62 |
| | 32 × 64 | 32.81 | 21.97 | 17.04 |

The apparent loss of deep-basin 57's advanced episode on the finest spatial mesh disappeared under both shorter step policies. Deep-basin 83 retained an advanced episode throughout, but only the two finest meshes still supported it at 160 Myr under each timing policy. Temperate-basin 31 first qualified around 158.5 Myr on the 16 × 32 mesh under the tighter policies and never qualified on the other two meshes. An occupied built area exceeding 20% at the endpoint can persist for too little time to satisfy the five-Myr duration. No new civilization threshold was introduced for the diagnostic.

On the 32 × 64 mesh, the three-history mean absolute change in supported area was 6.79 percentage points under the first halving and 3.06 points under the second. The corresponding changes on 24 × 48 were 6.63 and 2.52 points. On 16 × 32 they were 3.84 and 0.98 points. These differences shrink with the smaller step on these cases, with a remaining maximum change of 4.93 points under the final halving. The largest absolute final material residual was 4.89 × 10⁻¹⁵. The selected histories are selected for sensitivity. Estimating a frequency across the catalog would require representative histories.

The isolated longitudinal-mode formula above gives the following decay rates per Myr for full steps of each size. The final column is the small-step limit at that mesh.

| Mesh | 250 kyr | 125 kyr | 62.5 kyr | Limit as h → 0 |
| --- | ---: | ---: | ---: | ---: |
| 16 × 32 | 0.008689 | 0.009240 | 0.009533 | 0.009838 |
| 24 × 48 | 0.007499 | 0.008568 | 0.009181 | 0.009856 |
| 32 × 64 | 0.006176 | 0.007722 | 0.008703 | 0.009862 |

The passive test demonstrates a spatial–temporal tradeoff in the current positive diffusion update. At high resolution the exponential per-bond transfer saturates at long steps, reducing the realized large-scale spread of this mode. The living simulations also change harvest, recycling, mortality, climate feedback and observation times when the step is shortened. The ecological contrasts cannot apportion the changes among these processes. Paired spatial comparisons should therefore report the populated step ceiling and repeat it at tighter settings before interpreting a change in classification. Reproduce the check with `python3 -m experiments.grid_timestep`. [Per-run measurements](../experiments/results/grid-timestep.csv)


## Step selection for a new world

For a newly created 0.2.0 world with no user-supplied step cap, choose an outer ceiling of one million years on meshes of at most 256 regions. On larger meshes use floor(64,000,000 / N) years. Apply the existing 250,000-year ecological ceiling in addition to this outer limit while biology or infrastructure is active. Quiet spans and the first geological steps use the same outer ceiling, so the fine-mesh default changes integration before founding as well. Proposal and moon dates continue to split steps. An explicit outer cap overrides the mesh choice. Loading a checkpoint always restores its recorded cap, including an older 0.2.0 checkpoint with an explicit or then-default one-million-year cap. New 0.1.0 worlds keep their historical one-million-year outer default.

The per-bond dispersal exponent for a populated step, measured in Myr, is 4 × 0.012 × N/24 × h = 0.002 N h. The new ceiling keeps this exponent at or below 0.128 across supported meshes. This bound is the previous value at 256 regions and 250 kyr. Equivalently, the finite-step bond transfer per unit time is at least (1 − exp(−0.128))/0.128 ≈ 0.939 of its small-step value for the same mesh. This constraint concerns the diffusion coefficient of one discrete exchange. Population growth, habitat averages, cultural thresholds and spatial anisotropy can still limit convergence.

| Mesh | New outer cap (years) | Largest populated step (years) |
| --- | ---: | ---: |
| 4 × 8 | 1,000,000 | 250,000 |
| 8 × 16 | 1,000,000 | 250,000 |
| 12 × 24 | 222,222 | 222,222 |
| 16 × 32 | 125,000 | 125,000 |
| 24 × 48 | 55,555 | 55,555 |
| 32 × 64 | 31,250 | 31,250 |

The primary grid-and-cap factorial, the mutation-footprint comparison and the three-timestep experiment each use their stated **explicit** caps to preserve the original controlled contrasts. The additional automatic-step evaluation starts separate histories using the mesh-selected defaults. [Grid-and-cap study](grid-cap-study.md) · [Fixed-area diagnostic](mutation-footprint.md)

With the automatic cap applied from formation, all 36 additional histories reached 160 Myr on the three wet starters and their three original seeds. Between 24 × 48 and 32 × 64, mean absolute final supported-area change was 2.29 percentage points across the nine pairs, with zero changes in whether an advanced episode ever occurred. Between 16 × 32 and 24 × 48, the corresponding changes were 3.76 points and one classification. These are coupled refinements of grid and step size. The fixed-mesh, explicit-step table above isolates changing the time policy at given resolution. Replaying all 27 explicit-step cases after introducing the new default reproduced every previously reported scientific measurement. [Automatic-step runs](../experiments/results/grid-cap-default-step.csv) · [Explicit-step runs](../experiments/results/grid-timestep.csv)
