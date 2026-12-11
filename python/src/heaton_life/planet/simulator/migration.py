"""Households relocate to occupied neighboring settlements after aid leaves a persistent shortage."""

from dataclasses import dataclass
from math import floor

from .civil_water import DRINKING_WATER_TARGET
from .distant_food import _RATION_TOLERANCE, _RELIEF_TARGET

_GENERATION = 25


def short_of_food(pantry: float) -> bool:
    return pantry < _RELIEF_TARGET - _RATION_TOLERANCE


def short_of_drinking_water(access: float) -> bool:
    return access < DRINKING_WATER_TARGET - _RATION_TOLERANCE


@dataclass(frozen=True, slots=True)
class PlanetsSettlementMigration:
    year: int
    first_need_year: int
    from_region: int
    to_region: int
    from_civilization_id: int
    to_civilization_id: int
    species_id: int
    individuals: int
    food_short: bool
    water_short: bool
    source_before: int
    source_after: int
    target_before: int
    target_after: int
    source_food: float
    source_water: float
    target_food_before: float
    target_food_after: float
    target_water: float
    host_capacity_before: int
    biomass_moved: float
    food_carried: float


@dataclass(slots=True)
class _Shortage:
    region: int
    year: int
    food_since: int
    water_since: int


def _places(capacity, food, water, residents):
    supported = capacity * min(0.50 + 0.85 * food, water / DRINKING_WATER_TARGET)
    return max(0, floor(supported) - residents)


def _admission(origin, people, target, slots, capacity, water, residents, willing):
    pantry = target.household_food
    available = min(slots, _places(capacity, pantry, water, residents))
    accepted = min(willing, available)
    if accepted == 0 or origin.household_food >= pantry:
        return accepted, available
    site_mass = origin.stock / people
    if origin.household_food < _RELIEF_TARGET:
        max_mass = (
            max(0.0, pantry - _RELIEF_TARGET)
            * target.stock
            / (_RELIEF_TARGET - origin.household_food)
        )
        accepted = min(accepted, floor(max_mass / site_mass))
    # People bring their actual provisions. Check capacity using the pantry after they arrive.
    lo, hi = 0, accepted
    while lo < hi:
        n = (lo + hi + 1) // 2
        mass = origin.stock * (n / people)
        blended = (pantry * target.stock + origin.household_food * mass) / (target.stock + mass)
        if (
            blended >= _RELIEF_TARGET - _RATION_TOLERANCE
            and _places(capacity, blended, water, residents) >= n
        ):
            lo = n
        else:
            hi = n - 1
    return lo, available


def relocate_households(culture, year, affected, freshwater):
    web = culture._web
    sites = culture.sites
    ready = []
    local_water = {}

    def water(region):
        if region not in local_water:
            local_water[region] = freshwater(region)
        return local_water[region]

    for site in sites:
        if site.last_migration_assessment == year or (
            affected is not None and site.region not in affected
        ):
            continue
        site.last_migration_assessment = year
        wet = water(site.region)
        food_short = short_of_food(site.household_food)
        water_short = short_of_drinking_water(wet)
        if not (food_short or water_short) or site.current_level <= 0 or site.stock <= 0:
            site.migration_shortage = None
            continue
        people = web.demography.inhabitants(web, site)
        if people <= 0:
            site.migration_shortage = None
            continue
        old = site.migration_shortage
        if old is not None and (site.region != old.region or year - old.year > _GENERATION):
            old = None
        food_since = (
            old.food_since
            if food_short and old and old.food_since >= 0
            else (year if food_short else -1)
        )
        water_since = (
            old.water_since
            if water_short and old and old.water_since >= 0
            else (year if water_short else -1)
        )
        site.migration_shortage = _Shortage(site.region, year, food_since, water_since)
        food = 0 <= food_since < year
        drink = 0 <= water_since < year
        if not (food or drink):
            continue
        deficit = max(
            1 - site.household_food / _RELIEF_TARGET if food else 0,
            1 - wet / DRINKING_WATER_TARGET if drink else 0,
        )
        willing = max(0, min(people - 1, floor(0.10 * deficit * people)))
        if willing:
            onset = min(v for v in (food_since, water_since) if 0 <= v < year)
            ready.append((site, people, willing, onset, food, drink))
    if not ready:
        return False
    hosts = {}
    budgets = {}
    for site in sites:
        if (
            site.current_level <= 0
            or site.stock <= 0
            or site.household_food < _RELIEF_TARGET - _RATION_TOLERANCE
        ):
            continue
        if web.demography.inhabitants(web, site) > 0:
            hosts[(site.region, site.species_id)] = site
    moved = False
    for source, people, willing, onset, food, drink in sorted(
        ready, key=lambda v: (v[0].region, v[0].species_id)
    ):
        best = None
        best_rank = None
        for neighbor in set(web.neighbors[source.region]) - {source.region}:
            if (web.depth_at(neighbor) > 0) != (web.depth_at(source.region) > 0):
                continue
            host = hosts.get((neighbor, source.species_id))
            if host is None or web.settlement_population(host) is not web.settlement_population(
                source
            ):
                continue
            wet = water(neighbor)
            if wet < DRINKING_WATER_TARGET - _RATION_TOLERANCE:
                continue
            remaining = web.demography.inhabitants(web, host)
            capacity = web.demography.settlement_capacity(web, host)
            free = budgets.setdefault(host, _places(capacity, host.household_food, wet, remaining))
            accept, available = _admission(
                source, people, host, free, capacity, wet, remaining, willing
            )
            rank = (host.civilization_id != source.civilization_id, -accept, neighbor)
            if accept and (best_rank is None or rank < best_rank):
                best = host, accept, available, remaining
                best_rank = rank
        if best is None:
            continue
        host, count, available, residents = best
        before_food = host.household_food
        source.move_civic_residents(host, people, residents, count)
        biomass, pantry = web.demography.move_settled_residents(web, source, host, count)
        budgets[host] -= count
        culture.record_migration(
            PlanetsSettlementMigration(
                year,
                onset,
                source.region,
                host.region,
                source.civilization_id,
                host.civilization_id,
                source.species_id,
                count,
                food,
                drink,
                people,
                people - count,
                residents,
                residents + count,
                source.household_food,
                water(source.region),
                before_food,
                host.household_food,
                water(host.region),
                available,
                biomass,
                pantry,
            )
        )
        moved = True
    return moved
