# Star, satellites and surface

The planet occupies a circular orbit around one star. Its clock reads integer Julian years since formation. The star and satellites enter the surface model through sunlight and tidal forcing. The spatial ecological rules consume the annual temperature, liquid-water access, light and tidal mixing factor in each cell. Recomputing these fields at a given age, cover and configuration is deterministic.

## R01. Stellar and satellite forcing

Let $a$ be the planetary orbital radius in AU, $L$ stellar luminosity in solar units, and $M_*$ stellar mass. Mean incident sunlight scales as $L/a^2$. A body of gravitational parameter $\mu=GM$ on a circular orbit at distance $d$ from a primary has period $P=2\pi\sqrt{d^3/(\mu+\mu_{primary})}$. The library exposes the planetary year in days and, for each active prograde moon, the sidereal month $P_m$, synodic month $(1/P_m-1/P_p)^{-1}$ and half that synodic month as the characteristic spring–neap interval. Day-scale cycles are reported analytically. Their long-term forcing enters ecology as a secular average so a geological turn cannot alias the tide at a single phase. Distances use AU = 149,597,870.7 km, a terrestrial radius of 6,371 km, 86,400 seconds per day, and the DE440 gravitational parameters. [JPL constants](https://ssd.jpl.nasa.gov/astro_par.html)

A moon appears at its configured epoch of formation or acquisition, $b$. These are externally specified boundary conditions that permit comparison of orbital histories. The first model represents the resulting bound satellite. The encounter or impact that delivered it lies outside the simulation. On one episode of fixed migration direction with initial radius $r_0$ in planetary radii and initial rate $v$ in radii/Myr, use

$$
r(t)=r_0\left[1+\tfrac{13}{2}(v/r_0)(t-b)/10^6\right]^{2/13}.
$$

This integrates $dr/dt_{Myr}=v(r/r_0)^{-11/2}$, the radial dependence of circular, constant-$Q$ tidal migration. The signed initial speed absorbs the unknown spin and dissipation. Setting $v=0$ keeps an orbit stationary. Inward migrants are removed at a prescribed fluid disruption boundary of 2.9 radii, outward migrants at $0.49a(M_p/3M_*)^{1/3}$ (convert $a$ to planetary radii). Invert the same power law for the crossing time and assign the event to the first integer year at or after it, at least one year after arrival. A moon is active on the half-open interval from arrival to loss. The outer cutoff approximates prograde circular stability. Eccentricity, resonances, satellite interactions, spin reversal, fragments and planetary mass accretion are outside the model. Moon arrival, lifetime, and forcing are independent of biological milestones. [Barnes and O’Brien, eq. 7](https://arxiv.org/pdf/astro-ph/0205035) · [Domingos, Winter and Yokoyama, circular stability limits](https://doi.org/10.1111/j.1365-2966.2006.11104.x)

The dimensionless tidal index $U=\sum_j (GM_j/GM_{Moon})(384400\,\mathrm{km}/d_j)^3$ sums the star and active moons. Each term scales with the differential gravitational field. Doubling one moon's distance reduces its contribution eightfold. The sum is a forcing scale that neglects phase cancellation, resonance and basin geometry. R02 converts this index to enhanced mixing only in wet regions, strongest near sea level.

## R02. Equilibrated surface

Regions partition $\sin(\text{latitude})$ and longitude uniformly. Each has area $4\pi R_p^2/(BS)$ for $B$ bands and $S$ sectors. Row zero borders the south pole. East/west faces wrap. Meridional neighbors share a finite-length face in the next band. A face ending at a pole has zero length and carries zero cross-pole flux. The effect of the resulting anisotropy on ecological spread is resolution dependent. Regional values are area densities and global means are arithmetic means.

1. **Geography and water.** The analytic terrain below gives each site height $z_i$ in km. The fixed water inventory $W$ is a global equivalent depth in km. A shallow distributed store $f=\min(0.005,0.1W)$ represents soil, surface or atmospheric water. Fill the lowest basins to a uniform level $h$ with the remainder, giving $d_i=f+\max(h-z_i,0)$ and $\overline d=W$. Sorted basin filling solves the global sum directly, including the dry limit. The inventory only changes through explicit external controls. The geographic allocation is fixed at a given inventory. Phase changes repartition water within that geography.
2. **Radiation and exchange.** With $y=\sin(\text{latitude})$, $P_2(y)=(3y^2-1)/2$, set $I_i=(L/a^2)[1-0.42(P_2(y_i)-\overline{P_2})]$. Light $I$ is measured relative to the present terrestrial global mean. Absorbed flux in W/m² is $Q_i=(1361/4) I_i(0.70+0.09c_i)$ for continuous producer cover $c_i\in[0,1]$. Redistribute a fixed fraction of absorbed radiation across cells using $Q'_i=0.55Q_i+0.45\overline Q$. The redistribution has zero net flux. It does not propagate weather or delay heat exchange. This compact annual closure takes inspiration from latitudinal, albedo-dependent energy-balance models. [climlab energy-balance model](https://climlab.readthedocs.io/en/latest/api/climlab.model.ebm.html)
3. **Surface and habitat.** With the Stefan–Boltzmann constant $\sigma$, temperature in kelvin is $T_i=(Q'_i/\sigma)^{1/4}+33+H_0e^{-t/(8\times10^6)}-5.5\max(z_i-h,0)$. In 0.5.0, use the founding waterline for $h$ in the temperature formula and the current waterline in the mixing formula. The fixed 33 K greenhouse offset and 5.5 K/km lapse rate are Earth-like proxies. The exponential initially warm anomaly can represent a hot starter. Its 8 Myr timescale is a scenario assumption. Fraction frozen is $F=\mathrm{sat}[(279-T_i)/12]$ and fraction vapor is $V=\mathrm{sat}[(T_i-367)/12]$, where $\mathrm{sat}(x)=\min(1,\max(0,x))$. Their disjoint transitions leave $1-F-V$ liquid. The two 12 K transition bands approximate subregional variation around freezing and boiling at 1 bar. Liquid access $w_i=d_i(1-F-V)/(0.02+d_i)$ accounts for finite water supply. Tidal mixing $m_i=1+w_i[U/(1+U)]/[1+|z_i-h|/0.65]$ multiplies the ecological substrate release flux. It contributes neither new water nor nutrients. Increasing cover darkens the surface and can warm an icy margin or overheat a warm habitat.

### Geometry recipe

At row $j$, column $k$, use $y=(2j+1)/B-1$, $s=\sqrt{1-y^2}$ and longitude $\lambda=2\pi(k+1/2)/S$. Set $p=2\pi[(2654435761\,\texttt{terrain_seed}\bmod2^{32})/2^{32}]$. Heights in km are

$$
z=1.6s\cos(\lambda+p)+0.9s^2\sin(2\lambda-p)+1.1ys\cos(\lambda-2p)+0.8(3y^2-1).
$$

These four bounded modes produce connected land and basin structure at low resolution and at the same locations on refinement. Their amplitudes are chosen map coefficients. The mixed integer selects the phase. Stochastic replicates hold the terrain fixed. Discrete $\overline{P_2}=-1/(2B^2)$ fixes the global stellar flux at every resolution.

### Inputs and numerical domain

| Field | Default | Admitted range and interpretation |
|---|---:|---|
| `seed`, `terrain_seed` | 1, 1 | Integers 0–2³¹−1. Independent stochastic and topographic choices |
| `bands`, `sectors` | 3, 6 | 2–32 and 3–64. Numerical resolution |
| `stellar_mass_solar`, `stellar_luminosity_solar` | 1, 1 | 0.1–3 solar masses and 0.01–8 solar luminosities. Constant host-star properties. Mass sets periods, tides and the Hill boundary |
| `mass_earth` | 1 | 0.00001–10 Earth masses. Controls volatile and heat retention in the formation research model. Older saves default to one Earth mass. |
| `orbit_au` | 1 | 0.2–5 AU, circular semimajor axis |
| `water_inventory` | 1 | 0–10 km global equivalent. More water lifts the level and floods more terrain |
| `formation_heat_k` | 0 | 0–1,000 K initial excess surface temperature |
| `geological_activity` | 1 | 0–4, dimensionless geological material recycling multiplier |
| `moons` | [] | Zero or more independent satellite specifications |
| `moon_id`, `origin` | Luna, formation | Unique nonempty string and `formation` or `capture` |
| `arrival_year` | 0 | Integer 0–10¹⁰ years since formation. May represent delayed assembly or capture |
| `mass_lunar` | 1 | 10⁻⁶–5 lunar masses |
| `orbit_radii` | 384400/6371 | Strictly between the disruption and escape limits, fixed terrestrial radii |
| `drift_radii_per_myr` | 0 | −20 to +20 radii/Myr. Signed initial radial migration rate, user-selected physical scenario |

Climate, terrain, mixing and phase-partition parameters are shared, phenomenological coefficients. The stellar constant and Stefan–Boltzmann constant set physical units. Water depths of 0.005 and 0.02 km control distributed water and accessible fraction. Littoral mixing depends on the 0.65 km scale. Migration boundaries and orbit conventions are literature-informed approximations. Input bounds delimit the numerical experiment. Some allowed combinations fall outside the terrestrial climate domain. Temperatures on very hot or cold starters indicate departure from surface habitability in this model. The model assumes a fixed background atmosphere and global heat exchange, and omits stellar evolution, atmospheric loss, latent heat dynamics, seasonal circulation and subsurface life. A hot early starter models cooling into the surface domain, without reconstructing the Hadean or modeling a magma ocean.

### Executable checks

`python3 -m unittest discover -s tests -p test_physics.py` checks water and radiative normalization at three resolutions, polar adjacency, formation cooling, cover sensitivity, physical limits on inputs, multiple satellites and both loss boundaries. A synthetic test starts one inward migrant at 3.5 radii with $v=-1$ and captures another at year 55 at 110 radii with $v=+10$. The engine emits disruption at year 379,863 and escape at 580,024. A moon at the nominal lunar distance yields sidereal, synodic and spring–neap periods of 27.28, 29.49 and 14.74 days in this circular model.
