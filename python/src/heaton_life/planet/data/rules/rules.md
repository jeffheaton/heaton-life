# Regional population, material, and cultural rules

Models 0.1.0 and 0.2.0 use one food web on every rocky surface. Productive cover darkens its region, so the climate that favors a population can change as it grows. One inherited trait governs both thermal flexibility and investment in learning. Higher values widen the range of temperatures a lineage can exploit and divert a larger share of each harvest to learning and construction. Each effect can help or hurt its own population. Feedback between local growth and absorbed sunlight follows a precedent in the original Daisyworld experiment. [Watson and Lovelock (1983)](https://www.jameslovelock.org/biological-homeostasis-of-the-global-environment-the-parable-of-daisyworld/)

Model 0.3.0 extends the equations below with separate movement and learning traits, builder-specific material, knowledge transfer between regions, and a local geological pulse. [0.3.0 equations and update order](model-0.3.md)

Model 0.5.0 solves the reciprocal rock–resource transfer at fixed local rates. It also fixes the altitude term in R02 at formation and defines geographic pulse coverage. [0.5.0 equations](model-0.5.md)

## State and clock

There are N equal-area regions. A unit of material represents a surface density of available carbon **with a fixed matching proportion of limiting mineral nutrient**. The model measures inventories in this common unit. It cannot vary C:N stoichiometry, oxygen, or atmospheric carbon independently. Each region starts with soluble resource R = 0.8 and bound rock G = 2.2. Population B, built material W, buried construction trace X, and locally retained knowledge K begin at zero. K lies in [0,1]. Lineages store ancestry, founding year and location, a temperature optimum θ in kelvin, an allocation to feeding t, and flexibility and learning effort s. Both allocations lie in [0,1].

The area mean of R + G + ΣB + W + X stays at 3.0. To get a whole-planet material inventory, multiply mean density by surface area. Knowledge measures practices retained by local populations and carries no material itself. Each unit of photosynthetic intake requires external light. Grazing converts only 45% of captured living matter into usable intake. The rest returns to R, where building biomass from it requires fresh light. Death, study, and construction overhead dissipate usable energy and return their material. The currency provides an energy-limited production model without separate ATP, calorimetry, or atmospheric gas evolution.

One ecological interval has length h in millions of years (Myr). Public ages and turn lengths are integer years. All rates describe replacement and diffusion of **regional populations** on evolutionary timescales. Individual lifetimes, daily food intake, or human rates of technological change cannot be read off these coefficients.

## R03 · Founding

At each globally proposed origin, choose a uniform site and draw independent uniform marks. Accept with probability wet × max(0, 1 − |T − 296 K| / (32 K)) if enough R exists. Transfer 0.00012 N units from R to a founder at that site. The deposit occupies a smaller fraction of the map on a finer grid but uses the same integrated material. Draw θ uniformly on [285,313] K, t on [0,0.08], and s on [0,0.12]. A founder's eventual growth depends on the sampled traits and local environment. Origin continues to operate on inhabited worlds. Waiting times and event ordering are defined by the simulation clock.

## R04 · Exchange with geological storage

Let D(q) = 1 − exp(−qh), where q is a rate per Myr. Release G × D(0.016 × geological_activity × mixing) into R. Simultaneously sequester R × D(0.020) into G and erode X × D(0.003) into G. The first two transfers use their respective starting inventories. Tidal mixing can mobilize stored nutrients near shores. A finite stock ultimately limits this response. The low erosion rate allows buried material to persist across a change in civilization.

## R05 · Harvest, pay maintenance, recycle

For each lineage at a site, define habitat fit F = wet × max(0, 1 − [(T−θ)/(15 K + 20 K × s)]²). Let A = Σ B(1−t) be the accessible prey pool. Over h, demands for local primary production and integrated grazing are

```text
capture = light / (0.5 + light) × [1 + 0.45 W / (0.08 + W)]
P = h B × 1.8 F (1−t) × capture × R / (0.15 + R)
H = h B × 2.0 F t × A / (0.08 + A)
```

Scale all P by min(1, R / ΣP) and all H by min(1, A / ΣH), using zero when the respective total demand is zero. Subtract the realized fixation from R. Each lineage supplies prey in proportion to its contribution to A. Individuals from one lineage may consume other individuals from that lineage. Assimilated intake is P + 0.45H and the other 0.55H returns to R. Remaining prey biomass pays mortality D(0.18 + 0.14s² + 0.10t² + 0.35(1−F)), also returned to R. Of intake, 0.24s is a **fraction** committed to study and construction under R07. The balance grows biomass. Pure consumers lose mass in the absence of prey. Wide thermal breadth pays a measurable cost at the thermal optimum.

The following interval uses cover A/(0.25+A) in R02. Increased cover changes regional absorption and heat redistribution. The `no_cover` experiment supplies zero cover to R02 while leaving all material transactions intact.

## R06 · Descend and disperse

At each global mutation proposal, choose a uniform site and accept with probability local ΣB/(0.10 + ΣB). Select one parent proportional to its local biomass. Transfer 7% of that parent's local mass to a daughter if the transfer amounts to at least 10⁻⁷ N units. Inherit all three traits. Select one axis uniformly and add a uniform perturbation of ±12 K to θ or ±0.42 to t or s. Reflect t and s at 0 and 1. The daughter receives an immutable ID and its parent's ID. Model 0.2.0 permits every eligible proposal by default. Experiments may set a positive ceiling on simultaneously living lineages. At capacity, an otherwise eligible proposal increments `capacity_refusals` and leaves the donor untouched. An extinct lineage remains in the genealogy and frees its slot. The frozen 0.1.0 policy uses a ceiling of twelve. The displayed effective diversity is the inverse sum of squared shares of living biomass by lineage, or zero on an empty planet. It distinguishes coexistence at appreciable biomass from a list of tiny descendants.

After local transfers, neighbors exchange a fraction D(4 × 0.012 N/24)/4 of their starting biomass difference per undirected edge. The four-edge bound guarantees nonnegative donors. Scaling by N approximates inverse square cell width when both grid dimensions increase together. Graph diffusion on an equal-area grid is a geographic approximation, particularly near the poles and across grid aspect ratios. If a lineage's **global mean** falls below 10⁻⁸ after exchange, its unresolved remnant decomposes into each site's R. This explicit minimum viable population makes extinction measurable and prevents indefinite fractional survivors. No minimum biomass is added.

## R07 · Retain skills, build, leave material behind

Sum the committed portions of intake from R05 into a local effort E. Using starting knowledge K, allocate C = E × K / (0.35 + K) to construction and E − C to study. Convert 0.60C to W. Return study material and the remaining construction material to R. From the starting stock W, remove W × D(0.09) as depreciation. Return 80% of that material to R and retain 20% in X. Thus progress needs continuous intake, buildings consume material, and the buried trace can outlast them.

Set innovation a = 3(E−C)/h and forgetting b = 0.08/(1 + 3ΣsB), using post-harvest, pre-dispersal B. Integrate dK/dt = a(1−K) − bK with constant a and b over the interval. This is a shared local practice maintained by the current community. Higher inherited skill can pay off before any buildings exist through improved thermal breadth. The `no_learning` ablation sets a to zero and keeps study expenditures. Fixed starting traits, an imposed skill vocabulary, and local sharing bound the forms of novelty this model can generate.

X is an aggregate proxy with a known construction origin inside this artificial world. There is no independent dating, provenance inference, or generational layering within X. To study a possible prior civilization, track the onset and loss of construction alongside X on an executed branch. Inferring industry from an actual stratigraphic record is a different problem. [Schmidt and Frank (2018)](https://arxiv.org/abs/1804.03748)

## Observations, parameters, and limits

For each accepted interval, evaluate the R01–R02 environment from the starting cover at midpoint age. Apply R04, compute R05 and R07, and finally disperse and resolve extinction through R06. At the boundary, process marked candidates. A local site counts as occupied at B ≥ 0.001. A biosphere establishes after at least two Myr with global mean B ≥ 0.002 and at least 10% of the surface occupied. A maintained construction site requires K ≥ 0.15, W ≥ 0.015, and construction ≥ 0.003 stock units per Myr. Advanced civilization requires such sites on at least 20% of the surface for five Myr. Milestone detection samples accepted steps. It therefore has the timing uncertainty of one numerical interval. These are observational conventions. `consumer_fraction` reports mean trophic allocation weighted by biomass, which can differ from the fraction of energy obtained by grazing.

All ecological coefficients above are common phenomenological choices. Time constants and rate multipliers are nonnegative in Myr⁻¹, half-saturation constants are positive in the units of their stock, efficiencies and allocation fractions lie in [0,1], and thermal breadths and mutation ranges in kelvin are positive. The coefficient 3 for innovation has units of reciprocal material density, as does the 3 for retention support. The reference cell count 24 and degree bound 4 normalize the graph. The lineage cap and minimum represented masses are numerical representation choices. The build and occupancy criteria are dimensioned cutoffs used in experiments. Sensitivity to independently changing the fixed coefficients remains unmeasured except where an ablation or resolution study reports it. Independent atmospheric constituents, chemosynthesis, species-level fossil inference, and open-ended technology are outside this model's domain.
