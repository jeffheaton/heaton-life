"""Small-world independent ordinary-step trajectory for validating the CT2 ecology sweep.

All time arguments are in Myr. This deliberately favors direct, inspectable calculations
over the sweep engine's working buffers. The four ecology controls may vary independently.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

import numpy as np

from heaton_life.core import detmath

from . import carbon
from . import ecology2a as eco
from .physics import PlanetConfig, moon_events, neighbors, validate
from .random import Pcg32
from .summation import ordered_sum


def _fields(s: eco.Stocks) -> tuple[eco.FloatArray, ...]:
    return (s.nutrient, s.debris, s.charge, *(s.biomass[t] for t in sorted(s.biomass)))


def _world_biomass(regions: eco.FloatArray) -> float:
    # Keep the same region-by-region addition order as the .NET threshold comparison.
    return float(np.cumsum(regions)[-1])


def _interpolate(a: eco.Stocks, b: eco.Stocks, fraction: float) -> eco.Stocks:
    def blend(x: Any, y: Any) -> Any:
        return x + fraction * (y - x)

    return eco.Stocks(
        blend(a.nutrient, b.nutrient),
        blend(a.debris, b.debris),
        blend(a.charge, b.charge),
        {t: blend(a.biomass[t], b.biomass[t]) for t in a.biomass},
        blend(a.oxygen, b.oxygen),
        blend(a.co2, b.co2),
    )


def _error(a: Any, b: Any, scale: float) -> float:
    return float(np.max(np.abs(a - b) / (1e-5 * np.maximum(np.abs(a), np.abs(b)) + 1e-10 * scale)))


@dataclass(frozen=True)
class Crossing:
    field: str
    cell: int
    threshold: float
    species: int = -1

    def value(self, s: eco.Stocks, r: eco.Rates) -> float:
        if self.field == "charge":
            return float(s.charge[self.cell])
        if self.field == "nutrient":
            return float(s.nutrient[self.cell])
        if self.field == "temperature":
            return r.env.temperature_k[self.cell]
        if self.field == "oxygen":
            return s.oxygen
        if self.field == "world_biomass":
            return _world_biomass(s.biomass[r.traits[self.species]])
        if self.field == "biomass":
            return float(s.biomass[r.traits[self.species]][self.cell])
        return float(r.net[self.species, self.cell])


@dataclass
class Segment:
    length: float
    next_step: float
    middle: eco.Stocks
    end: eco.Stocks
    hazard: eco.FloatArray
    right_rates: eco.Rates
    start_rates: eco.Rates
    middle_rates: eco.Rates
    left_flow: eco.Rates
    right_flow: eco.Rates


class Phase2aReference:
    """Advance bare formation worlds independently of the frequency of display requests."""

    def __init__(
        self,
        config: PlanetConfig,
        gamma: float = 1.0,
        chi: float = 1.0,
        beta: float = 1.0,
        lv: float = 80.0,
        half_resolution: bool = False,
        *,
        inherit_membrane: bool | None = None,
        rule: str | None = None,
    ) -> None:
        validate(config)
        ranges = ((gamma, 0.5, 2.0), (chi, 0.25, 3.0), (beta, 0.25, 3.0), (lv, 0.0, 800.0))
        if not all(lo <= value <= hi for value, lo, hi in ranges):
            raise ValueError("Ecology setting outside CT2 bounds")
        self.config = deepcopy(config)
        self.knobs = (gamma, chi, beta, lv)
        if rule is None:
            # Explicit flags replay the reference policy that originally accepted them.
            rule = eco.RULE
            if inherit_membrane is not None:
                rule = eco.MEMBRANE_RULE if inherit_membrane else eco.LEGACY_RULE
        if rule not in (
            eco.LEGACY_RULE,
            eco.MEMBRANE_RULE,
            eco.EQUAL_SPECIES_RULE,
            eco.TISSUE_MEMBRANE_RULE,
            eco.BALANCED_CELL_RULE,
            eco.TISSUE_ORIGIN_RULE,
            eco.PREY_SIZE_RULE,
            eco.RULE,
        ):
            raise ValueError("Unknown Phase 2a rule")
        self.rule = rule
        self.inherit_membrane = rule != eco.LEGACY_RULE
        if inherit_membrane is not None and self.inherit_membrane != inherit_membrane:
            raise ValueError("Membrane setting conflicts with the selected Phase 2a rule")
        self.time = self.age_myr = (config.opening.age_years / 1e6) if config.opening else 0.0
        if config.opening and any(
            getattr(config.opening, k) is not None
            for k in ("producer_biomass", "consumer_biomass", "settlement_density", "species")
        ):
            raise ValueError("Phase 2a starts with bare geography")
        self.boundaries = [t / 1e6 for t, _, _ in moon_events(config) if t / 1e6 > self.time]
        self.anchor = eco.at_formation(config)
        self.current = _interpolate(self.anchor, self.anchor, 0)
        self.steps = self.rejected = 0
        self.ceiling = self.nominal = 0.5 if half_resolution else 1.0
        self.rng = [Pcg32(config.seed, seq) for seq in range(31, 35)]
        self.residual = np.array([-detmath.log(r.uniform()) for r in self.rng])
        self.exposures = np.zeros(4)
        self.first_myr = [-1.0] * 5
        self.events: list[tuple[float, str, int, int, int, float]] = []
        self.seen_groups: set[str] = set()
        self.pending: Segment | None = None
        self.face_from, self.face_to, self.weight = eco._faces(config)
        opening = self._rates(self.anchor, self.time)
        self.ocean = opening.land == 0
        self.clear = int(np.count_nonzero(self.ocean & (np.array(opening.env.ice_fraction) == 0)))
        self.first_clear = self.first_majority_clear = self.first_fed_land = -1.0
        self._thaw(self.time, self.anchor.co2)
        self.shortage_deficits: dict[tuple[eco.Traits, int], float] = {}

    def _rates(self, stocks: eco.Stocks, age: float) -> eco.Rates:
        return eco.fluxes(
            self.config,
            stocks,
            age,
            *self.knobs,
            size_limited_predation=self.rule in (eco.PREY_SIZE_RULE, eco.RULE),
        )

    def _channels(self, rates: eco.Rates) -> eco.FloatArray:
        return np.array(
            [
                ordered_sum(rates.origin),
                ordered_sum(rates.bud.T.flat),
                0,
                0.005 * (1 + self.config.geological_activity),
            ]
        )

    def _euler(
        self, old: eco.Stocks, start: float, h: float
    ) -> tuple[eco.Stocks, eco.Rates] | None:
        r = self._rates(old, start + h / 2)
        n = len(old.nutrient)
        nutrient_out = np.zeros(n)
        debris_out = eco.M * old.debris
        biomass = {}
        for k, t in enumerate(r.traits):
            if t.energy < 2 and not t.host:
                nutrient_out += r.assimilation[k]
            if t.energy == 3:
                debris_out += r.assimilation[k] / eco.ETA
            b = old.biomass[t]
            exports = (
                0.1
                * (1 + t.mobility(r.land[self.face_to]))
                * np.maximum(0, b[self.face_from] - eco.B_MIN)
                * r.habitat[k, self.face_to]
                * self.weight
            )
            body_out = (
                r.assimilation[k]
                - r.net[k]
                + np.bincount(self.face_from, weights=exports, minlength=n)
            )
            if np.any(h * body_out > b):
                return None
            biomass[t] = b + h * r.d_biomass[k]
        if np.any(h * nutrient_out > old.nutrient) or np.any(h * debris_out > old.debris):
            return None
        source, sink = carbon.fluxes(self.config, r.env, old.co2)
        next_co2 = (old.co2 + h * source) / (1 + h * sink / old.co2)
        state = eco.Stocks(
            old.nutrient + h * r.d_nutrient,
            old.debris + h * r.d_debris,
            np.clip(old.charge + h * r.d_charge, 0, 2 * eco.B_MIN),
            biomass,
            old.oxygen + h * r.d_oxygen,
            max(carbon.MIN_PPM, min(carbon.MAX_PPM, next_co2)),
        )
        if state.oxygen < 0 or any(np.any(item < 0) for item in _fields(state)):
            return None
        return state, r

    def _guard(
        self, a: eco.Stocks, b: eco.Stocks, r: eco.Rates, r_end: eco.Rates, h: float
    ) -> tuple[float, Crossing | None]:
        # Region order, then species/cell order, breaks genuinely simultaneous ties.
        earliest = math.inf
        target = None

        def check(
            left: float, right: float, threshold: float, field: str, i: int, k: int = -1
        ) -> None:
            nonlocal earliest, target
            leaving_world_minimum = field == "world_biomass" and left == threshold and right < left
            if (left < threshold <= right) or (left > threshold >= right) or leaving_world_minimum:
                at = h * ((threshold - left) / (right - left))
                if at < earliest:
                    earliest, target = at, Crossing(field, i, threshold, k)

        cap = 2 * eco.B_MIN
        for i in range(len(a.nutrient)):
            if a.charge[i] < cap and r.d_charge[i] > 0:
                at = (cap - a.charge[i]) / r.d_charge[i]
                if at <= h and at < earliest:
                    earliest, target = at, Crossing("charge", i, cap)
            if (r.env.wet[i] > 0) != (r_end.env.wet[i] > 0):
                for threshold in (267, 379):
                    check(
                        r.env.temperature_k[i],
                        r_end.env.temperature_k[i],
                        threshold,
                        "temperature",
                        i,
                    )
            check(a.nutrient[i], b.nutrient[i], cap, "nutrient", i)
        check(a.oxygen, b.oxygen, eco.K, "oxygen", -1)
        for k, t in enumerate(r.traits):
            for i, (old, new) in enumerate(zip(a.biomass[t], b.biomass[t])):
                check(old, new, eco.B_MIN, "biomass", i, k)
                check(old, new, cap, "biomass", i, k)
                if old >= eco.B_MIN:
                    check(r.net[k, i], r_end.net[k, i], 0, "surplus", i, k)
        if self.rule == eco.RULE:
            for k, t in enumerate(r.traits):
                check(
                    _world_biomass(a.biomass[t]),
                    _world_biomass(b.biomass[t]),
                    eco.B_MIN,
                    "world_biomass",
                    -1,
                    k,
                )
        return float(earliest), target

    def _side_changed(self, a: eco.Stocks, b: eco.Stocks, r: eco.Rates, z: eco.Rates) -> bool:
        def switched(x: Any, y: Any, t: float) -> bool:
            return bool(np.any((x >= t) != (y >= t)))

        cap = 2 * eco.B_MIN
        if (
            switched(a.oxygen, b.oxygen, eco.K)
            or switched(a.nutrient, b.nutrient, cap)
            or switched(a.charge, b.charge, cap)
        ):
            return True
        if np.any((np.asarray(r.env.wet) > 0) != (np.asarray(z.env.wet) > 0)):
            return True
        for k, t in enumerate(r.traits):
            x, y = a.biomass[t], b.biomass[t]
            if (
                switched(x, y, eco.B_MIN)
                or switched(x, y, cap)
                or np.any((x >= eco.B_MIN) & ((r.net[k] >= 0) != (z.net[k] >= 0)))
            ):
                return True
        if self.rule == eco.RULE:
            return any(
                (_world_biomass(a.biomass[t]) >= eco.B_MIN)
                != (_world_biomass(b.biomass[t]) >= eco.B_MIN)
                for t in r.traits
            )
        return False

    def _prepare(self) -> Segment:
        t, old = self.time, self.anchor
        h = min(
            self.nominal, 10000 - t, self.boundaries[0] - t if self.boundaries else self.nominal
        )
        truncated = bisecting = False
        lower = upper = 0.0
        witness = None
        precision = max(1e-12, math.ulp(t))
        while t + h > t:
            half = h / 2
            whole = self._euler(old, t, h)
            left = self._euler(old, t, half) if whole else None
            right = self._euler(left[0], t + half, half) if left else None
            if whole is None or left is None or right is None:
                self.rejected += 1
                h /= 2
                truncated = bisecting = False
                upper = 0.0
                continue
            full, rw = whole
            mid, rl = left
            end, rr = right
            final = self._rates(end, t + h)
            if self.config.moons or self.config.formation_heat_k:
                start_rates, middle_rates = self._rates(old, t), self._rates(mid, t + half)
            else:
                start_rates, middle_rates = rl, rr
            limit, target = self._guard(old, mid, start_rates, middle_rates, half)
            if math.isinf(limit):
                limit, target = self._guard(mid, end, middle_rates, final, half)
                limit += half
            lam_left, lam_right = self._channels(rl), self._channels(rr)
            h_left = half * lam_left
            exposure = h_left + half * lam_right
            arrivals = np.flatnonzero(exposure >= self.residual)
            for j in arrivals:
                at = (
                    self.residual[j] / lam_left[j]
                    if self.residual[j] <= h_left[j]
                    else half + (self.residual[j] - h_left[j]) / lam_right[j]
                )
                if at < limit:
                    limit, target = at, None

            changed = bool(bisecting or (truncated and witness is not None and upper > h)) and bool(
                arrivals.size
                or self._side_changed(old, mid, start_rates, middle_rates)
                or self._side_changed(mid, end, middle_rates, final)
            )
            if bisecting:
                if changed:
                    upper = h
                else:
                    lower = h
                if not changed or upper - lower > precision:
                    h = upper if upper - lower <= precision else lower + (upper - lower) / 2
                    self.rejected += 1
                    continue
            elif limit + 2e-12 < h:
                if target is not None:
                    side = target.value(old, start_rates) >= target.threshold
                    if (target.value(mid, middle_rates) >= target.threshold) != side or (
                        target.value(end, final) >= target.threshold
                    ) != side:
                        witness, upper = target, h
                h = min(h, max(1e-12, limit + 1e-12))
                truncated = True
                self.rejected += 1
                continue
            elif truncated and witness is not None and upper > h:
                initial = witness.value(old, start_rates)
                if (
                    initial == witness.value(mid, middle_rates) == witness.value(end, final)
                    and not changed
                ):
                    # The larger trial crossed, but both shortened increments rounded away.
                    # Retest every competing predicate and clock before committing the crossing.
                    lower, bisecting = h, True
                    h = upper if upper - lower <= precision else lower + (upper - lower) / 2
                    self.rejected += 1
                    continue
            error = max(
                _error(h * self._channels(rw), exposure, 1),
                _error(full.oxygen, end.oxygen, eco.K),
                _error(full.co2, end.co2, 280),
                *(_error(a, b, eco.K) for a, b in zip(_fields(full), _fields(end))),
            )
            if not math.isfinite(error):
                raise ArithmeticError("Nonfinite ecology step")
            if error > 1 and h > 2e-12:
                self.rejected += 1
                h /= 2
                truncated = bisecting = False
                upper = 0.0
                continue
            return Segment(
                h,
                self.nominal if truncated else min(self.ceiling, h * (2 if error < 0.25 else 1)),
                mid,
                end,
                exposure,
                final,
                start_rates,
                middle_rates,
                rl,
                rr,
            )
        raise ArithmeticError("Reference trajectory cannot advance")

    def _record(
        self,
        kind: str,
        cell: int = -1,
        trait: eco.Traits | None = None,
        parent: eco.Traits | None = None,
        amount: float = 0.0,
        age: float | None = None,
    ) -> None:
        self.events.append(
            (
                self.time if age is None else age,
                kind,
                cell,
                -1 if trait is None else trait.key,
                -1 if parent is None else parent.key,
                amount,
            )
        )

    def _credit(self, species: eco.Traits, i: int, mass: float) -> None:
        if species not in self.anchor.biomass and not any(
            t.group == species.group for t in self.anchor.biomass
        ):
            kind = "group-return" if species.group in self.seen_groups else "group-first"
            self.seen_groups.add(species.group)
            self._record(kind, amount=eco.GROUPS.index(species.group))
        b = self.anchor.biomass.setdefault(species, np.zeros(len(self.anchor.nutrient)))
        was_alive = b[i] >= eco.B_MIN
        b[i] += mass
        if not was_alive and b[i] >= eco.B_MIN:
            self._record("local-entry", i, species, amount=b[i])

    def species_survives(self, biomass: eco.FloatArray) -> bool:
        if self.rule == eco.RULE:
            return _world_biomass(biomass) >= eco.B_MIN
        return bool(np.any(biomass >= eco.B_MIN))

    def _cull(self) -> None:
        groups = {t.group for t in self.anchor.biomass}
        for t in sorted(self.anchor.biomass):
            b = self.anchor.biomass[t]
            if not self.species_survives(b):
                self.anchor.debris += b
                self._record("extinction", trait=t, amount=ordered_sum(b))
                del self.anchor.biomass[t]
        gone = groups - {t.group for t in self.anchor.biomass}
        for group in sorted(gone, key=eco.GROUPS.index):
            self._record("group-loss", amount=eco.GROUPS.index(group))

    def _choose(self, weights: Iterable[float], rng: Pcg32) -> int | None:
        options = [(i, float(v)) for i, v in enumerate(weights) if v > 0]
        if not options:
            return None
        mark = rng.uniform() * ordered_sum(v for _, v in options)
        acc = 0.0
        for i, value in options:
            acc += value
            if acc > mark:
                return i
        return options[-1][0]

    def _bud_parent(self, bud: eco.FloatArray, rng: Pcg32) -> tuple[int, int] | None:
        """Choose one region and one species, consuming one mark if any parent is eligible."""
        if self.rule in (eco.LEGACY_RULE, eco.MEMBRANE_RULE):
            selected = self._choose(bud.T.flat, rng)
            return None if selected is None else divmod(selected, len(bud))

        eligible = np.flatnonzero(np.any(bud > 0, axis=1))
        if len(eligible) == 0:
            return None
        position = rng.uniform() * len(eligible)
        rank = int(position)
        species = int(eligible[rank])
        # The fractional part is the region's mark within the selected species.
        sites = np.flatnonzero(bud[species] > 0)
        cumulative = np.cumsum(bud[species, sites])
        threshold = (position - rank) * cumulative[-1]
        site = int(np.searchsorted(cumulative, threshold, side="right"))
        return int(sites[min(site, len(sites) - 1)]), species

    def _fire(self, channel: int, r: eco.Rates) -> None:
        s, rng = self.anchor, self.rng[channel]
        if channel == 0:
            i = self._choose(r.origin, rng)
            if i is None:
                return
            t = eco.Traits(
                cell=int(rng.uniform() >= 0.5),
                temperature=int(np.clip(math.ceil(4 * r.thermal[i] - 0.5), 0, 4)),
            )
            mass = 2 * eco.B_MIN
            s.nutrient[i] -= mass
            s.charge[i] -= mass
            self._record("origin", i, t, amount=mass)
            self._credit(t, i, mass)
            if self.first_myr[0] < 0:
                self.first_myr[0] = self.time
        elif channel == 1:
            selected = self._bud_parent(r.bud, rng)
            if selected is None:
                return
            i, k = selected
            t = r.traits[k]
            patch = [i, *neighbors(self.config, i)]
            wet = np.asarray(r.env.wet)[patch] > 0
            ground = r.land[patch] > 0
            incident = r.env.light[i] * (1 - r.env.ice_fraction[i] - r.env.vapor_fraction[i])
            child = eco.mutation(
                t,
                rng,
                s.oxygen / (eco.K + s.oxygen),
                r.net[k, i],
                incident > 0,
                bool(s.debris[i] > 0),
                bool(np.any(~ground & wet)),
                bool(np.any(ground & wet)),
                bool(np.any(ground)),
                inherit_membrane=self.inherit_membrane,
                inherit_tissue_membrane=self.rule.startswith(eco.TISSUE_MEMBRANE_RULE),
                balanced_cell_form=self.rule.startswith(eco.BALANCED_CELL_RULE),
                tissue_oxygen_veto=not self.rule.startswith(eco.TISSUE_ORIGIN_RULE),
            )
            if child is not None:
                half = s.biomass[t][i] / 2
                mass = min(
                    s.biomass[t][i] - eco.B_MIN,
                    half + (t.young == 2) * t.cooperation / 4 * max(0, half - eco.B_MIN),
                )
                s.biomass[t][i] -= mass
                self._record("bud", i, child, t, mass)
                self._credit(child, i, mass)
        elif channel == 3:
            self._shock(r, rng)

    def _shock(self, rates: eco.Rates, rng: Pcg32) -> None:
        cfg, s = self.config, self.anchor
        impact = rng.uniform() * (1 + cfg.geological_activity) < 1
        epicenter = int(rng.uniform() * len(s.nutrient))
        severity = rng.uniform()
        self._record("impact" if impact else "volcanic", epicenter, amount=severity)

        def latitude(grid_row: int) -> float:
            return detmath.asin(-1 + (2 * grid_row + 1) / cfg.bands)

        row, col = divmod(epicenter, cfg.sectors)
        lat = latitude(row)
        for i in range(len(s.nutrient)):
            rr, cc = divmod(i, cfg.sectors)
            p = latitude(rr)
            cos = detmath.sin(p) * detmath.sin(lat) + detmath.cos(p) * detmath.cos(
                lat
            ) * detmath.cos((cc - col) * 2 * math.pi / cfg.sectors)
            distance = 0 if i == epicenter else detmath.acos(max(-1, min(1, cos)))
            damage = severity * max(0.0, 1 - distance / detmath.acos(1 - 2 * 0.015))
            if damage == 0:
                continue
            for t, b in sorted(s.biomass.items()):
                before = b[i]
                defense = (
                    1
                    + t.mobility(rates.land[i])
                    + t.organization
                    + (1 - t.size / 4) * (t.support == 4)
                    + (t.young == 1)
                )
                lost = damage * before / defense
                b[i] -= lost
                s.debris[i] += lost
                if before >= eco.B_MIN > b[i]:
                    self._record("local-loss", i, t, amount=lost)

    def _first(self, rates: eco.Rates) -> None:
        if self.first_myr[2] < 0 and self.anchor.oxygen >= eco.K:
            self.first_myr[2] = self.time
        for k, t in enumerate(rates.traits):
            viable = self.anchor.biomass[t] >= eco.B_MIN
            if (
                self.first_myr[1] < 0
                and t.energy == 1
                and not t.host
                and np.any(viable & (rates.assimilation[k] > 0))
            ):
                self.first_myr[1] = self.time
            if t.cell >= 2 and np.any(viable) and self.first_myr[t.cell + 1] < 0:
                self.first_myr[t.cell + 1] = self.time

    def _thaw(self, age: float, co2: float) -> None:
        if self.clear and self.first_clear < 0:
            self.first_clear = age
            self._record("first-clear-ocean", amount=co2 - 280, age=age)
        if 2 * self.clear > np.count_nonzero(self.ocean) and self.first_majority_clear < 0:
            self.first_majority_clear = age
            self._record("majority-clear-ocean", amount=co2 - 280, age=age)

    def _ice(
        self,
        a: eco.Rates,
        b: eco.Rates,
        start: float,
        duration: float,
        carbon_start: float,
        carbon_end: float,
    ) -> None:
        ta, tb = np.asarray(a.env.temperature_k), np.asarray(b.env.temperature_k)
        changing = np.flatnonzero(self.ocean & ((ta >= 279) != (tb >= 279)))
        crossings = sorted(((279 - ta[i]) / (tb[i] - ta[i]), int(i)) for i in changing)
        for k, (fraction, i) in enumerate(crossings):
            clear = tb[i] >= 279
            self.clear += 1 if clear else -1
            age = start + duration * fraction
            self._record("ocean-cleared" if clear else "ocean-iced", cell=i, age=age)
            if k + 1 == len(crossings) or crossings[k + 1][0] != fraction:
                self._thaw(age, carbon_start + (carbon_end - carbon_start) * fraction)

    def _food(self, r: eco.Rates) -> None:
        # Native shortage closures use the persisted population ID (numeric species key, then cell).
        for t, i in sorted(self.shortage_deficits, key=lambda pair: (pair[0].key, pair[1])):
            if (
                t in self.anchor.biomass
                and self.anchor.biomass[t][i] >= eco.B_MIN
                and r.net[r.traits.index(t), i] < 0
            ):
                continue
            self._record("shortage-end", i, t, amount=self.shortage_deficits.pop((t, i)))
        for k, t in enumerate(r.traits):
            for jj in np.flatnonzero(self.anchor.biomass[t] >= eco.B_MIN):
                i = int(jj)
                if r.net[k, i] < 0 and (t, i) not in self.shortage_deficits:
                    self.shortage_deficits[t, i] = 0
                    self._record("shortage-start", i, t, amount=r.net[k, i])
                elif (
                    self.first_fed_land < 0
                    and r.net[k, i] >= 0
                    and r.land[i]
                    and r.assimilation[k, i] > 0
                ):
                    self.first_fed_land = self.time
                    self._record("first-self-supporting-land", i, t, amount=r.assimilation[k, i])

    def _commit(self, p: Segment) -> None:
        h = 0.5 * p.length
        self._ice(p.start_rates, p.middle_rates, self.time, h, self.anchor.co2, p.middle.co2)
        self._ice(p.middle_rates, p.right_rates, self.time + h, h, p.middle.co2, p.end.co2)
        for t, i in self.shortage_deficits:
            k = p.left_flow.traits.index(t)
            self.shortage_deficits[t, i] -= h * (p.left_flow.net[k, i] + p.right_flow.net[k, i])
        prev, self.anchor = self.anchor, p.end
        self.time += p.length
        self.steps += 1
        self.nominal = p.next_step
        self.residual -= p.hazard
        self.exposures += p.hazard
        while self.boundaries and self.boundaries[0] <= self.time:
            self._record("moon-change")
            self.boundaries.pop(0)
        crossings: list[tuple[int, eco.Traits, bool]] = []
        for t in sorted(prev.biomass):
            had, has = prev.biomass[t] >= eco.B_MIN, self.anchor.biomass[t] >= eco.B_MIN
            crossings.extend((int(i), t, bool(has[i])) for i in np.flatnonzero(had != has))
        for i, t, entered in sorted(crossings):
            self._record(
                "local-entry" if entered else "local-loss", i, t, amount=self.anchor.biomass[t][i]
            )
        if (prev.oxygen >= eco.K) != (self.anchor.oxygen >= eco.K):
            self._record(
                "oxidant-rise" if self.anchor.oxygen >= eco.K else "oxidant-fall",
                amount=self.anchor.oxygen,
            )
        r = p.right_rates
        self._first(r)
        self._cull()
        tolerance = max(1e-12, self.time * math.ulp(1.0))
        for channel in range(4):
            if (
                p.hazard[channel] > 0
                and self.residual[channel] <= tolerance * p.hazard[channel] / p.length
            ):
                r = self._rates(self.anchor, self.time)
                self._fire(channel, r)
                self.residual[channel] = -detmath.log(self.rng[channel].uniform())
                self._cull()
                r = self._rates(self.anchor, self.time)
                self._first(r)
        if tuple(sorted(self.anchor.biomass)) != r.traits:
            r = self._rates(self.anchor, self.time)
        self._food(r)
        mass = (
            self.anchor.nutrient + self.anchor.debris + ordered_sum(self.anchor.biomass.values(), 0)
        )
        if not np.all(np.isfinite(mass)) or abs(float(np.mean(mass)) - eco.K) > 1e-9 * eco.K:
            raise ArithmeticError("Reference material budget failed")

    def advance_to(self, age_myr: float) -> eco.Stocks:
        if not self.age_myr <= age_myr <= 10000:
            raise ValueError("target must be at or after the current age and at most 10 Gyr")
        while self.time < age_myr:
            if self.pending is None:
                self.pending = self._prepare()
            p = self.pending
            if self.time + p.length > age_myr:
                f = (age_myr - self.time) / p.length
                self.current = (
                    _interpolate(self.anchor, p.middle, 2 * f)
                    if f <= 0.5
                    else _interpolate(p.middle, p.end, 2 * f - 1)
                )
                break
            self._commit(p)
            self.pending = None
        else:
            self.current = _interpolate(self.anchor, self.anchor, 0)
        self.age_myr = age_myr
        return self.current
