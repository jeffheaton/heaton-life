"""Ship stored food through inhabited settlements with working freight capacity."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .societies import PlanetsSettlement

_RELIEF_TARGET = 0.55
_DONOR_RESERVE = 0.60
_RATION_TOLERANCE = 1e-12
_MIN_CARGO = 1e-18
_MAX_DISTANCE = 6


@dataclass(frozen=True, slots=True)
class PlanetsDistantFoodRelief:
    year: int
    first_need_year: int
    first_delivery_year: int
    civilization_id: int
    from_region: int
    to_region: int
    from_species_id: int
    to_species_id: int
    food_sent: float
    food_received: float
    route: tuple[int, ...]
    route_capacity: float
    source_before: float
    source_after: float
    target_before: float
    target_after: float
    active: bool
    first_delivery: bool

    @property
    def distance(self):
        return len(self.route) - 1

    @property
    def ration_met(self):
        return bool(self.target_after >= _RELIEF_TARGET - _RATION_TOLERANCE)


@dataclass(slots=True)
class _Need:
    region: int
    year: int
    first_delivery_year: int = -1
    sender: object = None
    route: tuple[int, ...] = ()


def _capacity(site):
    return site.stock * min(0.10, site.industry.public_works)


def _eligible(web, site):
    return (
        site.current_level >= 4
        and site.stock > 0
        and site.industry.public_works > 0
        and web.demography.inhabitants(web, site) > 0
    )


def _radio(site: PlanetsSettlement) -> bool:
    return (
        site.current_level >= 8
        and site.industry.power_consumed > 0
        and site.industry.electronic_readings > 0
    )


def _choose_route(web, recipient, stations, capacity, early):
    """Choose one donor using the widest shortest inhabited route to each reachable cell."""
    missing = (_RELIEF_TARGET - recipient.household_food) * recipient.stock
    if missing <= _MIN_CARGO or capacity[recipient] <= _MIN_CARGO:
        return None
    start = recipient.region
    water = web.depth_at(start) > 0
    visited = {start}
    frontier = {start: ((recipient,), capacity[recipient])}
    best = None
    best_rank = None
    for distance in range(1, _MAX_DISTANCE + 1):
        # A donor may have two equally short approaches with different freight limits.
        # A complete distance layer must settle before choosing paths through its towns.
        approaches = {}
        for region in sorted(frontier):
            path, bottleneck = frontier[region]
            for other in web.neighbors[region]:
                if other in visited:
                    continue
                prior = approaches.get(other)
                if prior is None or bottleneck > prior[1]:
                    approaches[other] = (path, bottleneck)
        visited.update(approaches)
        frontier = {}
        for other in sorted(approaches):
            if (web.depth_at(other) > 0) != water:
                continue
            sites = stations.get((recipient.civilization_id, other))
            if not sites:
                continue
            path, bottleneck = approaches[other]
            if distance >= 2:
                for donor in sites:
                    if early and not _radio(donor):
                        continue
                    limit = min(bottleneck, capacity[donor])
                    export = (donor.household_food - _DONOR_RESERVE) * donor.stock
                    amount = min(missing, export, limit)
                    rank = (-amount, distance, other, donor.species_id)
                    if amount > _MIN_CARGO and (best_rank is None or rank < best_rank):
                        best_rank = rank
                        best = (path + (donor,), amount, limit)
            if distance < _MAX_DISTANCE:
                hub = min(sites, key=lambda site: (-capacity[site], site.species_id))
                if capacity[hub] > _MIN_CARGO:
                    frontier[other] = (path + (hub,), min(bottleneck, capacity[hub]))
        if not frontier:
            break
    return best


class DistantFood:
    def __init__(self):
        self.needs = {}

    @staticmethod
    def _close(culture, year, recipient, old):
        if old.sender is None:
            return
        web = culture._web
        sender = old.sender
        source = (
            sender.household_food
            if sender.region == old.route[0]
            and culture.at(sender.slot) is sender
            and web.demography.inhabitants(web, sender) > 0
            else 0.0
        )
        target = (
            recipient.household_food
            if recipient.region == old.region
            and culture.at(recipient.slot) is recipient
            and web.demography.inhabitants(web, recipient) > 0
            else 0.0
        )
        culture.record_distant_food(
            PlanetsDistantFoodRelief(
                year,
                old.year,
                old.first_delivery_year,
                recipient.civilization_id,
                old.route[0],
                old.region,
                sender.species_id,
                recipient.species_id,
                0.0,
                0.0,
                old.route,
                0.0,
                source,
                source,
                target,
                target,
                False,
                False,
            )
        )

    def dispatch(self, culture, year):
        web = culture._web
        needs = {}
        pending = []
        early = []
        for site in culture.sites:
            if site.household_food >= _RELIEF_TARGET - _RATION_TOLERANCE or not _eligible(
                web, site
            ):
                continue
            need = self.needs.get(site)
            if need is not None and need.region != site.region:
                self._close(culture, year, site, need)
                need = None
            if need is None:
                need = _Need(site.region, year)
            needs[site] = need
            if need.year < year:
                pending.append(site)
            elif _radio(site) and culture.spaceflight.has_service(site.civilization_id):
                early.append(site)

        for site in sorted(
            self.needs.keys() - needs.keys(), key=lambda site: (site.region, site.species_id)
        ):
            self._close(culture, year, site, self.needs[site])
        shipped = False
        if pending or early:
            stations, capacity = {}, {}
            for site in culture.sites:
                if _eligible(web, site):
                    stations.setdefault((site.civilization_id, site.region), []).append(site)
                    capacity[site] = _capacity(site)
            # A radio request cannot preempt previously confirmed freight.
            pending.sort(key=lambda s: (s.region, s.species_id))
            pending.extend(sorted(early, key=lambda s: (s.region, s.species_id)))
            for recipient in pending:
                immediate = needs[recipient].year == year
                choice = _choose_route(web, recipient, stations, capacity, immediate)
                if choice is None:
                    continue
                path, amount, limit = choice
                sender = path[-1]
                source, target = sender.household_food, recipient.household_food
                sender.household_food -= amount / sender.stock
                recipient.household_food += amount / recipient.stock
                for stop in path:
                    capacity[stop] -= amount
                need = needs[recipient]
                first = need.first_delivery_year < 0
                if first:
                    need.first_delivery_year = year
                need.sender = sender
                need.route = tuple(s.region for s in reversed(path))
                receipt = PlanetsDistantFoodRelief(
                    year,
                    need.year,
                    need.first_delivery_year,
                    recipient.civilization_id,
                    sender.region,
                    recipient.region,
                    sender.species_id,
                    recipient.species_id,
                    amount,
                    amount,
                    need.route,
                    limit,
                    source,
                    sender.household_food,
                    target,
                    recipient.household_food,
                    True,
                    first,
                )
                if immediate:
                    culture.spaceflight.record_use(year, "food", sender, recipient)
                culture.record_distant_food(receipt)
                shipped = True

        self.needs = needs
        return shipped
