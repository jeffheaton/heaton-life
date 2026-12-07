"""Civilizations respond to unresolved local claims through talks, conflict, and ceasefire."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..random import Pcg32
from .distant_food import _RELIEF_TARGET as _RATION
from .territory import TerritorialRights

if TYPE_CHECKING:
    from .societies import PlanetsSettlement
    from .territory import _Territory
    from .water_disputes import _Claim

_RESERVE = 0.36
_WAR_RATION = 0.04


@dataclass(frozen=True, slots=True)
class PlanetsConflictEvent:
    """A dated decision with cumulative losses and transfers for this pair and dispute."""

    year: int
    started_year: int
    phase: str
    reason: str
    cause: str
    first_civilization_id: int
    second_civilization_id: int
    first_region: int
    second_region: int
    pressure_years: int
    first_deaths: int
    second_deaths: int
    first_food_lost: float
    second_food_lost: float
    first_support_food: float
    second_support_food: float
    withdrawing_civilization_id: int
    sharing_civilization_id: int
    shared_food: float
    water_term: str
    territory_region: int = -1
    claimant_civilization_id: int = 0
    controller_civilization_id: int = 0
    guarantor_civilization_id: int = 0
    territory_term: str = ""
    leadership: str = ""
    public_signal: str = ""
    trust: int = 0
    grievance: int = 0
    tribute: float = 0.0
    administration_cost: float = 0.0


@dataclass(slots=True)
class _Episode:
    start: int
    last: int
    cause: str
    first: PlanetsSettlement
    second: PlanetsSettlement
    regions: tuple[int, int]
    claim: _Claim | None = None
    phase: str = "dispute"
    pressure: int = 1
    war_years: int = 0
    truce: int = -1
    first_deaths: int = 0
    second_deaths: int = 0
    first_food: float = 0.0
    second_food: float = 0.0
    first_support: float = 0.0
    second_support: float = 0.0
    first_commitment: float = 0.0
    second_commitment: float = 0.0
    withdrew: int = 0
    shared_by: int = 0
    shared: float = 0.0
    water_term: str = ""
    territory: _Territory | None = None

    def receipt(self, year: int, phase: str, reason: str) -> PlanetsConflictEvent:
        t = self.territory
        return PlanetsConflictEvent(
            year,
            self.start,
            phase,
            reason,
            self.cause,
            self.first.civilization_id,
            self.second.civilization_id,
            *self.regions,
            self.pressure,
            self.first_deaths,
            self.second_deaths,
            self.first_food,
            self.second_food,
            self.first_support,
            self.second_support,
            self.withdrew,
            self.shared_by,
            self.shared,
            self.water_term,
            territory_region=-1 if t is None else t.region,
            claimant_civilization_id=0 if t is None else t.claimant_id,
            controller_civilization_id=0 if t is None else t.controller_id,
            guarantor_civilization_id=0 if t is None else t.guarantor_id,
            territory_term="" if t is None else t.term,
            leadership="" if t is None else t.leadership,
            public_signal="" if t is None else t.public_signal,
            trust=0 if t is None else t.trust,
            grievance=0 if t is None else t.grievance,
            tribute=0.0 if t is None else t.tribute,
            administration_cost=0.0 if t is None else t.administration_cost,
        )


def _present(web: Any, s: PlanetsSettlement) -> bool:
    return bool(
        s.stock > 0 and web.societies.at(s.slot) is s and web.demography.inhabitants(web, s) > 0
    )


def _harvest(web: Any, a: PlanetsSettlement, b: PlanetsSettlement) -> bool:
    if (
        a.region != b.region
        or a.managed_crop != b.managed_crop
        or a.household_food >= _RATION
        or b.household_food >= _RATION
    ):
        return False
    harvest = a.managed_harvest + b.managed_harvest
    if not 0 < harvest < 0.30 * (a.stock + b.stock):
        return False
    if min(a.stock, b.stock) <= 0:
        return False
    high, low = _harvesters(a, b)
    high_yield = high.managed_harvest / high.stock
    low_yield = low.managed_harvest / low.stock
    if (
        low_yield < 0.01
        or high_yield < 0.09
        or high_yield < 2 * low_yield
        or high.household_food - low.household_food < 0.025
    ):
        return False
    region = a.region
    if web.depth_at(region) > 0:
        return bool(web.algae.stock[region] > 0)
    return bool(web.shore is not None and web.shore.plants.population.stock[region] > 0)


def _harvesters(
    a: PlanetsSettlement, b: PlanetsSettlement
) -> tuple[PlanetsSettlement, PlanetsSettlement]:
    return (a, b) if a.managed_harvest / a.stock >= b.managed_harvest / b.stock else (b, a)


def _share_harvest(web: Any, e: _Episode, year: int) -> bool:
    donor, receiver = _harvesters(e.first, e.second)
    need = (_RATION - receiver.household_food) * receiver.stock
    amount = min((donor.household_food - 0.50) * donor.stock, 0.5 * need)
    if need <= 0 or amount < 0.25 * need:
        return False
    web.societies.transfer_food(year, donor, receiver, amount)
    e.shared_by = donor.civilization_id
    e.shared = amount
    return True


def _resolution(web: Any, e: _Episode) -> str | None:
    if (e.first.region, e.second.region) != e.regions or not (
        _present(web, e.first) and _present(web, e.second)
    ):
        return "settlement_lost"
    if min(e.first.current_level, e.second.current_level) < 3:
        return "capacity_lost"
    if e.territory is not None:
        r = e.territory
        return "guaranteed_use" if r.guarantor_id and e.last <= r.guard_until else None
    if e.claim is None:
        if _harvest(web, e.first, e.second):
            return None
        return (
            "food_recovered"
            if max(e.first.household_food, e.second.household_food) >= _RATION
            else "access_changed"
        )
    if e.claim.phase == "conflict" and e.claim.project.water_control == "contested":
        return None
    return "shared_access" if e.claim.project.water_control == "shared" else "water_restored"


def _support(
    web: Any, site: PlanetsSettlement, years: int = 1
) -> tuple[float, PlanetsSettlement | None]:
    best = 0.0
    donor = None
    neighbors = web.neighbors[site.region]
    for other in web.societies.sites:
        if (
            other.region == site.region
            or other.region not in neighbors
            or other.civilization_id != site.civilization_id
            or other.stock <= 0
            or other.current_level < 1
            or other.household_food <= _RATION
        ):
            continue
        stock = (other.household_food - _RATION) * other.stock
        freight = years * (0.04 * min(site.stock, other.stock))
        usable = min(stock, freight)
        preferred = (
            usable > best
            or usable == best
            and donor is not None
            and (other.region, other.species_id) < (donor.region, donor.species_id)
        )
        if preferred and web.demography.inhabitants(web, other) > 0:
            best, donor = usable, other
    return best, donor


def _available(web: Any, site: PlanetsSettlement, *, opening: bool) -> float:
    spare, _ = _support(web, site, 6 if opening else 1)
    return site.stock * max(0.0, site.household_food - _RESERVE) + min(
        (0.12 if opening else 0.02) * site.stock, spare
    )


def _withdrawing(e: _Episode, budget_a: float, budget_b: float, minimum_years: int) -> int:
    cover_a = budget_a / (_WAR_RATION * e.first.stock)
    cover_b = budget_b / (_WAR_RATION * e.second.stock)
    if min(cover_a, cover_b) >= minimum_years:
        return 0
    return e.first.civilization_id if cover_a <= cover_b else e.second.civilization_id


def _pay(
    web: Any, site: PlanetsSettlement, war: bool, before: int, smaller: int
) -> tuple[int, float, float]:
    cost = (
        min(
            max(0.0, site.household_food - _RESERVE),
            max(_WAR_RATION, 0.07 * site.household_food),
        )
        if war
        else 0.02 * site.household_food
    )
    lost = cost * site.stock
    site.household_food -= cost
    support = 0.0
    if war:
        spare, donor = _support(web, site)
        if donor is not None:
            support = min(0.02 * site.stock, spare)
            donor.household_food -= support / donor.stock
            lost += support
    engaged = min(before, 4.0 * smaller)
    deaths = math.floor(engaged * (0.004 if war else 0.001) + 0.5)
    if deaths:
        web.demography.lose_settled_residents(web, site, before, deaths)
    return deaths, lost, support


class CivilizationConflicts:
    def __init__(self, seed: int) -> None:
        self.rng = Pcg32(seed, 447)
        self.territory = TerritorialRights(seed, self)
        self.last_year = 0
        self.active: dict[tuple[int, int], _Episode] = {}
        self.held: dict[tuple[int, int], _Episode] = {}
        self.history: list[PlanetsConflictEvent] = []
        self.observed: list[Callable[[PlanetsConflictEvent], None]] = []

    def _publish(self, e: _Episode, year: int, phase: str, reason: str) -> None:
        if phase == "ceasefire":
            for site, spent in ((e.first, e.first_food), (e.second, e.second_food)):
                if spent > 0.025 * site.stock and spent > 0:
                    self.territory.last_costly_conflict[site.civilization_id] = year
        receipt = e.receipt(year, phase, reason)
        self.history.append(receipt)
        for callback in self.observed:
            callback(receipt)

    def _cease(self, e: _Episode, year: int, reason: str) -> None:
        if e.territory is not None:
            self.territory.settle(e, year, reason)
        e.phase = "ceasefire"
        e.truce = year
        self._publish(e, year, e.phase, reason)

    def step(self, world: Any, year: int) -> bool:
        """Assess only existing disputes. Return whether household supplies changed."""
        web = world.food_web
        if self.active:
            self.last_year = year
        changed = False
        for key in sorted(self.active):
            e = self.active[key]
            if e.last >= year:
                continue
            e.last = year
            resolved = _resolution(web, e)
            if e.phase == "ceasefire":
                if resolved in ("settlement_lost", "capacity_lost") or year - e.truce >= 3:
                    self._publish(
                        e,
                        year,
                        "peace",
                        resolved
                        if resolved in ("settlement_lost", "capacity_lost")
                        else "truce_held",
                    )
                    if resolved is None and e.territory is None:
                        self.held[key] = e
                    del self.active[key]
                continue
            if resolved is None and e.territory is not None and e.phase == "war":
                resolved = self.territory.mediate(world, e, year)
                changed |= resolved is not None
            if resolved is not None:
                if e.phase == "dispute" or resolved in (
                    "settlement_lost",
                    "capacity_lost",
                ):
                    if e.territory is not None:
                        self.territory.settle(e, year, resolved)
                    self._publish(e, year, "peace", resolved)
                    del self.active[key]
                else:
                    self._cease(e, year, resolved)
                continue
            if e.phase == "dispute" and e.cause == "harvest" and _share_harvest(web, e, year):
                self._publish(e, year, "peace", "food_shared")
                self.held[key] = e
                del self.active[key]
                changed = True
                continue
            e.pressure += 1
            if e.phase == "war":
                first_budget = min(e.first_commitment, _available(web, e.first, opening=False))
                second_budget = min(e.second_commitment, _available(web, e.second, opening=False))
                e.withdrew = _withdrawing(e, first_budget, second_budget, 1)
                if e.withdrew:
                    if e.claim is not None:
                        e.water_term = world._water_disputes.accept_armistice(
                            world, year, e.claim, e.withdrew
                        )
                        changed = True
                    if e.territory is not None:
                        changed = True
                    self._cease(e, year, "provisions_exhausted")
                    continue
            phase, reason = "", ""
            if e.pressure == 3:
                e.phase = phase = "clash"
                reason = "persistent_claim"
            elif e.pressure == 6:
                e.first_commitment = _available(web, e.first, opening=True)
                e.second_commitment = _available(web, e.second, opening=True)
                e.withdrew = _withdrawing(e, e.first_commitment, e.second_commitment, 2)
                if e.withdrew:
                    self._cease(e, year, "insufficient_provisions")
                    continue
                truce = 0.45
                if e.territory is not None:
                    r = e.territory
                    style = (
                        0.16
                        if r.leadership == "conciliatory"
                        else -0.16
                        if r.leadership == "coercive"
                        else 0.0
                    )
                    truce = min(
                        0.90,
                        max(0.12, 0.55 + 0.10 * r.trust - 0.08 * r.grievance + style),
                    )
                if self.rng.uniform() < truce:
                    self._cease(e, year, "negotiated")
                    continue
                e.phase = phase = "war"
                reason = "failed_talks"
            if e.phase not in ("clash", "war"):
                continue
            war = e.phase == "war"
            residents_a = web.demography.inhabitants(web, e.first)
            residents_b = web.demography.inhabitants(web, e.second)
            smaller = min(residents_a, residents_b)
            deaths, first_food, support = _pay(web, e.first, war, residents_a, smaller)
            e.first_deaths += deaths
            e.first_food += first_food
            e.first_support += support
            deaths, second_food, support = _pay(web, e.second, war, residents_b, smaller)
            e.second_deaths += deaths
            e.second_food += second_food
            e.second_support += support
            changed = True
            if war:
                e.first_commitment -= first_food
                e.second_commitment -= second_food
                e.war_years += 1
                if (
                    e.war_years == 4
                    and min(e.first.current_level, e.second.current_level) >= 8
                    and world.disasters.can_escalate_nuclear(world, year)
                    and self.rng.uniform() < 0.01
                ):
                    world.disasters.trigger(world, "nuclear_war", -1, year=year)
                    self._publish(e, year, "nuclear", "prolonged_war")
                    self._cease(e, year, "nuclear_exhaustion")
                    continue
                if not phase:
                    phase, reason = "war_year", "continuing_claim"
            if phase:
                self._publish(e, year, phase, reason)
        return changed

    def discover(self, world: Any, year: int, regions: set[int] | None = None) -> None:
        web = world.food_web
        if web is None or web.societies is None or len(web.societies.civilizations) < 2:
            return
        for key, e in tuple(self.held.items()):
            if _resolution(web, e) is not None:
                del self.held[key]
        candidates: dict[
            tuple[int, int],
            tuple[
                tuple[bool, int, int, int, int],
                PlanetsSettlement,
                PlanetsSettlement,
                _Claim | None,
            ],
        ] = {}

        def offer(a: PlanetsSettlement, b: PlanetsSettlement, claim: _Claim | None = None) -> None:
            if (
                a.current_level < 3
                or b.current_level < 3
                or not (_present(web, a) and _present(web, b))
            ):
                return
            if a.civilization_id > b.civilization_id:
                a, b = b, a
            key = (a.civilization_id, b.civilization_id)
            if key in self.active or key in self.held or key[0] == key[1]:
                return
            rank = (claim is None, a.region, b.region, a.species_id, b.species_id)
            if key not in candidates or rank < candidates[key][0]:
                candidates[key] = (rank, a, b, claim)

        for claim in world._water_disputes.claims.values():
            if claim.phase == "conflict" and claim.project.water_control == "contested":
                offer(claim.source, claim.target, claim)
        local: dict[int, list[PlanetsSettlement]] = {}
        for site in web.societies.sites:
            if (
                (regions is None or site.region in regions)
                and site.current_level >= 3
                and site.stock > 0
                and site.household_food < _RATION
            ):
                for other in local.setdefault(site.region, []):
                    if _harvest(web, other, site):
                        offer(other, site)
                local[site.region].append(site)
        for key, (_, a, b, claim) in sorted(candidates.items()):
            e = _Episode(
                year,
                year,
                "canal" if claim is not None else "harvest",
                a,
                b,
                (a.region, b.region),
                claim,
            )
            self.active[key] = e
            self._publish(
                e,
                year,
                "dispute",
                "contested_water" if claim is not None else "unequal_harvest",
            )
        if self.active:
            self.last_year = year
        self.territory.discover(world, year, regions)
