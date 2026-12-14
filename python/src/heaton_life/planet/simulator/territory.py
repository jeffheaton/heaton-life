"""Territorial agreements where two inhabited communities work or exchange goods."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..physics import MAX_AGE
from ..random import Pcg32

if TYPE_CHECKING:
    from .conflicts import CivilizationConflicts, _Episode
    from .societies import PlanetsSettlement


@dataclass(frozen=True, slots=True)
class PlanetsTerritory:
    """Current joint or exclusive rights. Resident civilization memberships are separate."""

    region: int
    first_civilization_id: int
    second_civilization_id: int
    claimant_civilization_id: int
    controller_civilization_id: int
    guarantor_civilization_id: int
    term: str
    leadership: str
    public_signal: str
    trust: int
    grievance: int
    tribute: float
    administration_cost: float
    last_year: int


@dataclass(slots=True)
class _Territory:
    region: int
    a: PlanetsSettlement
    b: PlanetsSettlement
    last: int
    reviewed: int = -1
    guard_until: int = -1
    last_freight: int = -1
    last_levy_year: int = -1
    next_review: int = MAX_AGE + 1
    reviews_left: int = 0
    material_levies: int = 0
    petition_heard: bool = False
    joint_claim: bool = False
    claimant_id: int = 0
    controller_id: int = 0
    guarantor_id: int = 0
    trust: int = 0
    grievance: int = 0
    deliveries: int = 0
    previous_a: int = 0
    previous_b: int = 0
    tribute: float = 0
    administration_cost: float = 0
    share: float = 0
    harvest_a: float = 0
    harvest_b: float = 0
    opening_a: float = 0
    opening_b: float = 0
    term: str = "shared_use"
    leadership: str = "pragmatic"
    public_signal: str = "stable_exchange"

    @property
    def parties(self) -> tuple[int, int]:
        return self.a.civilization_id, self.b.civilization_id

    def party(self, identity: int) -> PlanetsSettlement:
        return self.a if identity == self.a.civilization_id else self.b

    def other(self, identity: int) -> PlanetsSettlement:
        return self.b if identity == self.a.civilization_id else self.a

    def matches(self, a: PlanetsSettlement, b: PlanetsSettlement) -> bool:
        return self.a is a and self.b is b or self.a is b and self.b is a

    def snapshot(self) -> PlanetsTerritory:
        return PlanetsTerritory(
            self.region,
            *self.parties,
            self.claimant_id,
            self.controller_id,
            self.guarantor_id,
            self.term,
            self.leadership,
            self.public_signal,
            self.trust,
            self.grievance,
            self.tribute,
            self.administration_cost,
            self.last,
        )


def _eligible(web: Any, site: PlanetsSettlement) -> bool:
    return site.current_level >= 3 and site.stock > 0 and web.demography.inhabitants(web, site) > 0


def _standing(site: PlanetsSettlement) -> int:
    reserves = -1 if site.household_food < 0.42 else int(site.household_food >= 0.68)
    return reserves + int(site.current_level >= 6) - int(site.peak_level - site.current_level >= 2)


def _delivery(
    source: PlanetsSettlement, target: PlanetsSettlement, offer: float, floor: float
) -> float:
    return min(
        offer,
        max(0, source.household_food - floor) * source.stock,
        max(0, 1 - target.household_food) * target.stock,
    )


def _nearby_emergency(world: Any, region: int) -> bool:
    return any(
        region in event.footprint or event.report.kind in ("nuclear_war", "solar_storm")
        for event in world.disasters.active
    )


def _civic_draw(seed: int, year: int, identity: int, place: int, salt: int) -> int:
    """A new civic generation every 25 years. Separate keys preserve ecological draws."""
    mask = (1 << 32) - 1
    value = (
        seed * 0x9E3779B9
        ^ (year // 25) * 0x85EBCA6B
        ^ identity * 0xC2B2AE35
        ^ place * 0x27D4EB2F
        ^ salt
    ) & mask
    return Pcg32(value, 448).next_word()


def _council(seed: int, r: _Territory, site: PlanetsSettlement, year: int) -> str:
    inclination = _civic_draw(seed, year, site.civilization_id, 0, 41) % 5 - 2
    upheaval = (
        site.peak_level - site.current_level >= 2 or site.household_food < 0.45 or r.grievance > 0
    )
    if inclination >= 1 and upheaval and r.trust <= 0:
        return "coercive"
    if inclination >= 1 and r.trust < 2:
        return "assertive"
    if inclination < 0 or r.trust >= 2:
        return "conciliatory"
    return "pragmatic"


class TerritorialRights:
    """Track actual shared sites, with at most one administration at each site."""

    def __init__(self, seed: int, conflicts: CivilizationConflicts) -> None:
        self.seed = seed
        self.conflicts = conflicts
        self.regions: dict[int, _Territory] = {}
        self.administrations: dict[int, int] = {}
        self.last_costly_conflict: dict[int, int] = {}
        self.next_review = MAX_AGE + 1

    def snapshots(self) -> tuple[PlanetsTerritory, ...]:
        return tuple(
            self.regions[key].snapshot()
            for key in sorted(self.regions)
            if self.regions[key].term != "shared_use"
        )

    def _control(self, r: _Territory, identity: int) -> None:
        if r.controller_id == identity:
            return
        if r.controller_id:
            self.administrations[r.controller_id] -= 1
        r.controller_id = identity
        if identity:
            self.administrations[identity] = self.administrations.get(identity, 0) + 1

    @staticmethod
    def _episode(year: int, r: _Territory) -> _Episode:
        from .conflicts import _Episode

        return _Episode(year, year, "territory", r.a, r.b, (r.a.region, r.b.region), territory=r)

    def _notice(self, year: int, r: _Territory, phase: str, reason: str) -> None:
        r.last = year
        self.conflicts._publish(self._episode(year, r), year, phase, reason)

    def _maintain(self, r: _Territory, year: int) -> bool:
        """Charge the controller first, then transfer only food the other community can spare."""
        if r.last_levy_year == year:
            return False
        r.last_levy_year = year
        governor, resident = r.party(r.controller_id), r.other(r.controller_id)
        due = (0.014 + 0.014 * self.administrations[r.controller_id]) * resident.stock
        paid = min(due, max(0, governor.household_food - 0.46) * governor.stock)
        governor.household_food -= paid / governor.stock
        r.administration_cost += paid
        if paid < 0.999999 * due:
            self._control(r, 0)
            r.term = "restored"
            r.trust = 0
            r.grievance = 1
            self._notice(year, r, "settlement", "administration_failed")
            return paid > 0
        amount = _delivery(resident, governor, 0.075 * resident.stock, 0.42)
        if amount > 0:
            resident.household_food -= amount / resident.stock
            governor.household_food += amount / governor.stock
            r.tribute += amount
        r.material_levies = min(2, r.material_levies + 1) if amount >= 0.04 * resident.stock else 0
        return True

    def _charter(self, web: Any, r: _Territory, year: int) -> bool:
        """Integration lets one district draw on the other's reserve when local food is short."""
        donor, receiver = r.a, r.b
        if receiver.household_food > donor.household_food:
            donor, receiver = receiver, donor
        pool = r.term == "integration"
        if pool and receiver.household_food < 0.55:
            offered = min((0.55 - receiver.household_food) * receiver.stock, 0.12 * donor.stock)
        else:
            offered = min(donor.stock, receiver.stock) * min(
                0.03, 0.5 * (donor.household_food - receiver.household_food)
            )
        amount = _delivery(donor, receiver, offered, 0.47 if pool else 0.55)
        if amount <= 0:
            return False
        web.societies.transfer_food(year, donor, receiver, amount)
        return True

    def _guarantor(
        self, web: Any, r: _Territory, year: int, witnesses: Iterable[PlanetsSettlement]
    ) -> bool:
        recipient = r.party(r.claimant_id) if r.joint_claim else r.other(r.claimant_id)
        for third in witnesses:
            if (
                third.civilization_id in r.parties
                or third.current_level < 3
                or third.household_food <= 0.58
                or third.stock <= 0
                or third.managed_harvest + third.cooperative_catch <= 0
            ):
                continue
            pledge = min(recipient.stock, third.stock) * 0.025
            amount = _delivery(third, recipient, pledge, 0.55)
            if amount < 0.5 * pledge:
                continue
            web.societies.transfer_food(year, third, recipient, amount)
            r.guarantor_id = third.civilization_id
            r.guard_until = year + 25
            self._notice(year, r, "agreement", "guarantee")
            return True
        return False

    def _restore_joint_authority(self, r: _Territory, year: int) -> None:
        self._control(r, 0)
        r.term = "charter"
        r.trust = max(1, r.trust)
        r.joint_claim = False
        self._notice(year, r, "settlement", "joint_control_restored")

    def _review_exclusive(
        self, web: Any, r: _Territory, year: int, witnesses: Iterable[PlanetsSettlement]
    ) -> bool:
        """Hearing a challenge once per tenure makes repeated levies a political cost."""
        if r.last_levy_year == year:
            return False
        incumbent, community = r.party(r.controller_id), r.other(r.controller_id)
        if (
            r.material_levies < 2
            or r.petition_heard
            or community.household_food < 0.55
            or incumbent.household_food < 0.55
            or r.parties in self.conflicts.active
            or r.parties in self.conflicts.held
        ):
            return self._maintain(r, year)
        r.petition_heard = r.joint_claim = True
        r.claimant_id = community.civilization_id
        r.public_signal = "sustained_levy"
        r.leadership = _council(self.seed, r, incumbent, year)
        guarantee = self._guarantor(web, r, year, witnesses)
        if (
            guarantee
            or r.leadership == "conciliatory"
            or r.leadership == "pragmatic"
            and (r.tribute <= r.administration_cost or self.administrations[r.controller_id] > 1)
        ):
            self._restore_joint_authority(r, year)
            return guarantee
        r.grievance = min(3, r.grievance + 1)
        r.term = "contested"
        r.opening_a, r.opening_b = r.a.household_food, r.b.household_food
        r.last = year
        episode = self._episode(year, r)
        self.conflicts.active[r.parties] = episode
        self.conflicts.last_year = year
        self.conflicts._publish(episode, year, "dispute", "levy_challenged")
        return False

    def _review(
        self,
        world: Any,
        r: _Territory,
        year: int,
        route: bool,
        freight: int,
        witnesses: Iterable[PlanetsSettlement],
    ) -> bool:
        if r.reviewed == year:
            return False
        fresh = r.reviewed < 0
        arrived = route and freight > r.last_freight
        if route:
            r.last_freight = max(r.last_freight, freight)
        previous_review = r.reviewed
        recent = not fresh and year - previous_review <= 75
        a, b = _standing(r.a), _standing(r.b)
        ah, bh = (
            r.a.managed_harvest + r.a.cooperative_catch,
            r.b.managed_harvest + r.b.cooperative_catch,
        )
        share = ah / (ah + bh) if ah + bh > 0 else 0.5
        displaced_a = (
            recent and r.share - share >= 0.25 and ah < 0.80 * r.harvest_a and bh > r.harvest_b
        )
        displaced_b = (
            recent and share - r.share >= 0.25 and bh < 0.80 * r.harvest_b and ah > r.harvest_a
        )
        fell_a = recent and r.previous_a - a >= 1
        fell_b = recent and r.previous_b - b >= 1
        # A previous census can be millions of years old. Its conditions are no longer a recent shock.
        if not fresh and not recent:
            r.trust = r.grievance = 0
        if year > r.guard_until:
            r.guarantor_id = 0
        r.reviewed = year
        r.previous_a = a
        r.previous_b = b
        r.share = share
        r.harvest_a, r.harvest_b = ah, bh
        if r.term == "contested":
            return False
        if r.controller_id:
            return self._review_exclusive(world.food_web, r, year, witnesses)
        claimant = r.a if displaced_a else r.b if displaced_b else r.a if a >= b else r.b
        other = r.other(claimant.civilization_id)
        service_gap = (
            abs(r.a.current_level - r.b.current_level) >= 2
            and other.peak_level - other.current_level >= 2
        )
        conflict_year = self.last_costly_conflict.get(other.civilization_id)
        costly_conflict = (
            conflict_year is not None
            and conflict_year > previous_review
            and year - conflict_year <= 25
        )
        exhausted = (
            costly_conflict
            or other.household_food < 0.46
            and other.peak_level > other.current_level
        )
        high_use, low_use = sorted((ah / r.a.stock, bh / r.b.stock), reverse=True)
        contested_now = (
            not route
            and high_use >= 0.12
            and low_use <= 0.075
            and high_use >= 2.5 * low_use
            and min(r.a.household_food, r.b.household_food)
            < 0.55
            <= max(r.a.household_food, r.b.household_food)
        )
        danger = _nearby_emergency(world, other.region) and (
            fell_a or fell_b or fresh and abs(a - b) >= 1
        )
        pressure = (
            displaced_a
            or displaced_b
            or danger
            or costly_conflict
            or ((fell_a or fell_b) and service_gap)
            or (fresh and contested_now)
        )
        r.leadership = _council(self.seed, r, claimant, year)
        if r.parties in self.conflicts.active or r.parties in self.conflicts.held:
            return False
        charter = r.term in ("charter", "integration")
        holdings = self.administrations.get(claimant.civilization_id, 0)
        cost = (0.014 + 0.014 * (holdings + 1)) * other.stock
        revenue = _delivery(other, claimant, 0.075 * other.stock, 0.42)
        viable = max(0, claimant.household_food - 0.46) * claimant.stock >= cost and revenue > cost
        if pressure and viable and claimant.household_food > 0.48 and r.guarantor_id == 0:
            noise = _civic_draw(self.seed, year, claimant.civilization_id, r.region, 73) % 3 - 1
            visible = min(2, max(-2, (a - b if claimant is r.a else b - a) + noise))
            impulse = (
                {"coercive": 2, "assertive": 1, "conciliatory": -1, "pragmatic": 0}[r.leadership]
                + 2 * int(displaced_a or displaced_b)
                + visible
                + min(2, r.grievance)
                - r.trust
                - holdings
                - int(charter)
            )
            if impulse >= 2:
                r.claimant_id = claimant.civilization_id
                if noise and visible <= 0:
                    r.public_signal = "uncertain_report"
                elif displaced_a or displaced_b:
                    r.public_signal = "harvest_shift"
                elif danger:
                    r.public_signal = "public_disruption"
                elif exhausted:
                    r.public_signal = "exhausted"
                elif service_gap:
                    r.public_signal = "unequal_services"
                elif contested_now:
                    r.public_signal = "unequal_access"
                else:
                    r.public_signal = "divided_authority"
                if charter:
                    r.grievance = min(3, r.grievance + 1)
                    r.trust = max(-2, r.trust - 2)
                r.term = "contested"
                r.opening_a, r.opening_b = r.a.household_food, r.b.household_food
                r.last = year
                episode = self._episode(year, r)
                self.conflicts.active[r.parties] = episode
                self.conflicts.last_year = year
                self.conflicts._publish(
                    episode,
                    year,
                    "dispute",
                    "charter_breached" if charter else "overlapping_claim",
                )
                return (charter or holdings > 0) and self._guarantor(
                    world.food_web, r, year, witnesses
                )
        if not charter and (route or min(r.a.household_food, r.b.household_food) >= 0.55):
            r.term = "charter"
            r.trust = 1
            r.public_signal = "stable_exchange"
            r.claimant_id = 0
            self._notice(year, r, "agreement", "charter_signed")
            return self._charter(world.food_web, r, year)
        if charter:
            exchange = self._charter(world.food_web, r, year)
            if exchange or arrived:
                r.deliveries += 1
                r.trust = min(3, r.trust + 1)
                r.grievance = max(0, r.grievance - 1)
                if (
                    r.deliveries >= 3
                    and r.term == "charter"
                    and min(r.a.current_level, r.b.current_level) >= 4
                ):
                    r.term = "integration"
                    self._notice(year, r, "agreement", "integrated")
            return exchange
        return False

    def mediate(self, world: Any, e: _Episode, year: int) -> str | None:
        r = e.territory
        assert r is not None
        if e.war_years < 2:
            return None
        web = world.food_web
        witnesses = sorted(
            (s for s in web.societies.settlements if s.region == r.region and _eligible(web, s)),
            key=lambda s: (s.region, s.civilization_id, s.species_id),
        )
        if self._guarantor(web, r, year, witnesses):
            return "guaranteed_use"
        if r.a.household_food < r.opening_a + 0.08 and r.b.household_food < r.opening_b + 0.08:
            return None
        if r.leadership == "coercive" and r.trust <= 0 and r.grievance > 0:
            return None
        return "supplies_restored" if self._charter(web, r, year) else None

    def review_titles(self, world: Any, year: int) -> None:
        """Only an existing, paid title can get follow-up hearings between harvests."""
        if year != self.next_review:
            return
        self.next_review = MAX_AGE + 1
        web = world.food_web
        changed = False
        for region, r in sorted(self.regions.items()):
            if not r.controller_id or r.petition_heard:
                continue
            if r.next_review == year:
                r.reviews_left -= 1
                r.next_review = year + 10 if r.reviews_left else MAX_AGE + 1
                if not all(
                    web.societies.at(s.slot) is s
                    and _eligible(web, s)
                    and not web.societies.administration_changed(s.civilization_id, r.last)
                    for s in (r.a, r.b)
                ):
                    self._control(r, 0)
                    del self.regions[region]
                    r.term = "restored"
                    self._notice(year, r, "settlement", "access_ended")
                    continue
                witnesses = sorted(
                    (
                        s
                        for s in web.societies.settlements
                        if s.region == region and _eligible(web, s)
                    ),
                    key=lambda s: (s.civilization_id, s.species_id),
                )
                changed |= self._review_exclusive(web, r, year, witnesses)
            if r.controller_id and not r.petition_heard:
                self.next_review = min(self.next_review, r.next_review)
        if changed:
            world.livelihood.reset_after_conflict(year)

    def discover(self, world: Any, year: int, regions: set[int] | None) -> None:
        web = world.food_web

        local: dict[int, list[PlanetsSettlement]] = {}
        for s in web.societies.settlements:
            if (regions is None or s.region in regions) and _eligible(web, s):
                local.setdefault(s.region, []).append(s)
        contacts: dict[int, tuple[PlanetsSettlement, PlanetsSettlement, bool, int]] = {}

        def consider_route(
            region: int, a: PlanetsSettlement, b: PlanetsSettlement, freight: int
        ) -> None:
            selected = contacts.get(region)
            if selected is not None:
                incumbent = self.regions.get(region)
                if (
                    incumbent is None
                    or incumbent.matches(selected[0], selected[1])
                    or not incumbent.matches(a, b)
                ):
                    return
            contacts[region] = a, b, True, freight

        for region, group in sorted(local.items()):
            group.sort(key=lambda s: (s.region, s.civilization_id, s.species_id))
            incumbent = self.regions.get(region)
            best = -1.0
            for i, a in enumerate(group):
                for b in group[i + 1 :]:
                    harvest_a = a.managed_harvest + a.cooperative_catch
                    harvest_b = b.managed_harvest + b.cooperative_catch
                    if (
                        a.civilization_id == b.civilization_id
                        or a.managed_crop != b.managed_crop
                        or harvest_a < 0.04 * a.stock
                        or harvest_b < 0.04 * b.stock
                    ):
                        continue
                    holding = incumbent is not None and incumbent.matches(a, b)
                    stake = float("inf") if holding else min(harvest_a, harvest_b)
                    if stake > best:
                        contacts[region] = a, b, False, -1
                        best = stake
        for region in sorted(local):
            group = local[region]
            for s in group:
                reach = s.seasonal_route
                if (
                    reach < 0
                    or year - s.seasonal_demonstration > 75
                    or reach not in local
                    or reach not in web.neighbors[s.region]
                ):
                    continue
                for other in local[reach]:
                    if (
                        other.civilization_id != s.civilization_id
                        and s.last_paid_front == reach
                        and other.managed_harvest + other.cooperative_catch > 0
                    ):
                        consider_route(reach, s, other, s.seasonal_demonstration)
        for project in world.exchanges.history:
            watch = project.watch
            source, target = project.source, project.target
            if (
                watch.active
                and watch.deliveries
                and year - project.last_delivery_year <= 75
                and watch.action.kind == "open_trade_route"
                and source
                and target
                and source.civilization_id != target.civilization_id
                and _eligible(web, source)
                and _eligible(web, target)
                and target.region in local
                and target.region in web.neighbors[source.region]
            ):
                consider_route(target.region, source, target, project.last_delivery_year)
        for region, old in sorted(self.regions.items()):
            if regions is not None and region not in regions:
                continue
            contact = contacts.get(region)
            if (
                contact
                and old.matches(contact[0], contact[1])
                and (
                    old.term == "shared_use"
                    or not any(
                        web.societies.administration_changed(c, old.last) for c in old.parties
                    )
                )
            ):
                continue
            if old.term == "contested":
                continue
            self._control(old, 0)
            del self.regions[region]
            if old.term != "shared_use":
                old.term = "restored"
                self._notice(year, old, "settlement", "access_ended")
        changed = False
        for region, (a, b, route, freight) in sorted(contacts.items()):
            if region not in self.regions:
                if a.civilization_id > b.civilization_id:
                    a, b = b, a
                self.regions[region] = _Territory(region, a, b, year)
            changed |= self._review(
                world, self.regions[region], year, route, freight, local.get(region, ())
            )
        if changed:
            world.livelihood.reset_after_conflict(year)

    def settle(self, e: _Episode, year: int, reason: str) -> bool:
        r = e.territory
        assert r is not None
        if r.joint_claim:
            if reason == "provisions_exhausted" and e.withdrew == r.claimant_id:
                r.term = "exclusive"
                r.joint_claim = False
                self._notice(year, r, "settlement", "jurisdiction_retained")
            elif reason in ("capacity_lost", "settlement_lost"):
                self._control(r, 0)
                r.term = "restored"
                r.joint_claim = False
                self._notice(year, r, "settlement", "access_ended")
            else:
                self._restore_joint_authority(r, year)
            return False
        conquest = (
            e.war_years > 0 and reason == "provisions_exhausted" and e.withdrew != r.claimant_id
        )
        r.last = year
        if conquest:
            self._control(r, r.claimant_id)
            r.material_levies = 0
            r.petition_heard = False
            r.term = "exclusive"
            r.trust = -1
            r.grievance = min(3, r.grievance + 1)
            self._maintain(r, year)
            if r.controller_id:
                r.reviews_left = 3
                r.next_review = year + 10
                self.next_review = min(self.next_review, r.next_review)
                self._notice(year, r, "settlement", "jurisdiction_conceded")
        else:
            r.term = "restored" if reason in ("settlement_lost", "capacity_lost") else "charter"
            r.trust = min(3, r.trust + 1)
        return conquest
