"""Households seek relief in nearby towns or found new outposts from farm surpluses."""

from dataclasses import dataclass
from math import floor
from typing import TYPE_CHECKING, Any

from .civil_water import DRINKING_WATER_TARGET
from .distant_food import _RATION_TOLERANCE, _RELIEF_TARGET

if TYPE_CHECKING:
    from .animals import PlanetsAnimal
    from .food_types import AquaticHunter, FoodWebPopulation
    from .population import PopulationCohort
    from .societies import PlanetsSettlement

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

    @property
    def is_founding(self) -> bool:
        """True for a voluntary expedition to start a settlement."""
        return not self.food_short and not self.water_short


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
    from .settlement_livelihood import farm_outputs, local_capacity

    totals = farm_outputs(web)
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
            capacity = local_capacity(
                web, host, web.demography.settlement_capacity(web, host), totals
            )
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


def _straight_ahead(web: Any, origin: int, current: int) -> int:
    """Continue in the same cardinal direction, wrapping only across longitude."""
    if current // web.sectors == origin // web.sectors:
        return int(web.neighbors[current][0 if web.neighbors[origin][0] == current else 1])
    return current + (current - origin)


def _outpost_target(
    web: Any,
    home: "PlanetsSettlement",
    pop: "FoodWebPopulation",
    row: "PopulationCohort",
    hunter: "AquaticHunter | None",
    animal: "PlanetsAnimal | None",
    wet: bool,
    mass: float,
    upkeep: float,
) -> tuple[int, int, float]:
    """Prefer neighbors. Longer routes require freight, provisions and a navigable path."""
    slot = home.slot - home.region
    best, target, distance, cargo = 0.0, -1, 1, 0.0
    packed = 0.5 * mass * upkeep

    def consider(j: int, steps: int) -> bool:
        nonlocal best, target, distance, cargo
        feed = 0.0
        if (
            web.societies.at(slot + j) is not None
            or (pop.stock[j] > 0) != (row.counts[j] > 0)
            or (pop.stock[j] > 0 and (not wet or (row.share is not None and row.share[j] != 1)))
            or web.exposed[web.region_band[j]] <= 0
            or web.stone_trial.relief[j] <= 0
            or (web.depth_at(j) > 0) != wet
        ):
            return False
        net = outpost_return(web, hunter, animal, j)
        if net <= 0:
            return False
        if wet:
            if (
                web.depth_at(j) >= web.shelf_depth_km
                or not web.algae.established[j]
                or not web.grazers.established[j]
            ):
                return False
            prey = web.mobile_grazers(j)
            if prey <= 2 * web.founder_stock:
                return False
            if web.algae.stock[j] <= web.founder_stock:
                feed = (web.founder_stock - web.algae.stock[j] + web.viable_stock) / 0.8
                if (
                    web.algal_rate[j] <= web.algal_upkeep
                    or feed > 0.25 * mass / steps
                    or web.algae.stock[home.region] - feed < web.founder_stock
                ):
                    return False
            score = prey * net
        else:
            plants = web.shore.plants.population
            if not plants.established[j] or plants.stock[j] <= web.founder_stock:
                return False
            if web.founder_food_balance_at(web.diversity, animal, j) <= 0:
                return False
            score = plants.stock[j] * net / steps
        if score > best:
            best, target, distance, cargo = score, j, steps, feed
        return True

    neighbors = web.neighbors[home.region]
    for j in neighbors:
        consider(j, 1)
    level = home.current_level
    if target >= 0 or level < 3 or home.food_for_trade <= 0:
        return target, distance, cargo
    reach = 2 if level < 5 else 3 if level < 7 else 4 if level < 9 else 6
    if wet:
        # Search one connected ring at a time. Deep channels are transit, not farms.
        seen = {home.region}
        frontier = [home.region]
        for steps in range(1, reach + 1):
            if home.reserve - steps * packed < 0.12 * home.stock * upkeep:
                break
            ring = []
            for via in frontier:
                for j in web.neighbors[via]:
                    if j in seen:
                        continue
                    seen.add(j)
                    depth = web.depth_at(j)
                    if depth <= 0 or (level < 5 and depth > web.shelf_depth_km):
                        continue
                    ring.append(j)
                    if steps > 1:
                        consider(j, steps)
            if target >= 0 or not ring:
                break
            frontier = ring
        return target, distance, cargo
    for j in neighbors:
        if level < 5 and web.depth_at(j) > web.shelf_depth_km:
            continue
        via = home.region
        for steps in range(2, reach + 1):
            via, j = j, _straight_ahead(web, via, j)
            if not 0 <= j < web.region_count or j == home.region:
                break
            if consider(j, steps):
                break
    return target, distance, cargo


def is_swimmer(hunter: "AquaticHunter | None", animal: "PlanetsAnimal | None") -> bool:
    """A swimmer can also be an inherited descendant of an aquatic hunter."""
    return hunter is not None or (
        animal is not None and animal.is_inherited and animal.parent_slot == -1
    )


def outpost_return(
    web: Any, hunter: "AquaticHunter | None", animal: "PlanetsAnimal | None", region: int
) -> float:
    """Use the existing food web's local net hunting or grazing return."""
    if hunter is not None:
        return float(hunter.catch_rate[region] * web.grazing_yield - hunter.upkeep)
    assert animal is not None
    return float(animal.suitability[region])


def found_outpost(web: Any, home: "PlanetsSettlement") -> None:
    """Fund one colony from existing households after this round's local farm missions."""
    i = home.region
    if (
        home.current_level < 3
        or home.local_level < 3
        or home.stock <= 2 * web.founder_stock
        or home.nursery <= 0
        or home.trained_helpers <= 0
        or home.managed_harvest <= 0
        or home.household_food < _RELIEF_TARGET
        or (home.last_departure_year >= 0 and web.year - home.last_departure_year < 100)
    ):
        return
    pop, hunter, animal = web.settlement_residents(home)
    body = hunter if hunter is not None else animal
    wet = is_swimmer(hunter, animal)
    if not pop.established[i] or home.species_id != body.species_id or (web.depth_at(i) > 0) != wet:
        return
    _, row = web.demography.settlement_cohort(web, home)
    if row is None:
        return
    residents = int(row.counts[i])
    count = floor(residents * min(0.08, (home.stock - 2 * web.founder_stock) / home.stock))
    if count < 2:
        return
    mass = web.demography._species_biomass(pop, row, i) * (count / residents)
    seed = min(0.10 * home.nursery, 0.50 * mass)
    if mass < 0.05 * web.founder_stock or seed <= web.viable_stock:
        return
    packed = 0.5 * mass * body.upkeep
    target, distance, cargo = _outpost_target(
        web, home, pop, row, hunter, animal, wet, mass, body.upkeep
    )
    if target < 0 or home.reserve - distance * packed < 0.12 * home.stock * body.upkeep:
        return

    if distance == 1 and web.earthworks:
        web.observe_crossing_transfer(pop, i, target)
    away = web.societies.add(
        home.slot - i + target, target, home.species_id, home.group, founder=home
    )
    home.last_departure_year = web.year
    home.nursery -= seed
    home.reserve -= distance * packed
    if cargo > 0:
        web.algae.stock[i] -= cargo
        web.algae.local_growth[i] = max(0, web.algae.local_growth[i] - cargo)
        if web.shore is not None:
            web.shore.algal_surplus[i] = max(0, web.shore.algal_surplus[i] - cargo)
        away.founding_feed = 0.8 * cargo
        away.feed_rounds = 2
    locals_before = int(row.counts[target])
    away.stock = pop.stock[target]
    away.household_food = 0.0
    away.reserve = 0.80 * packed
    away.nursery = 0.85 * seed
    away.managed_crop = home.managed_crop
    away.founded_by_migrants = True
    away.working_tool_uses = 1
    home.move_civic_residents(away, residents, locals_before, count)
    mass, food = web.demography.move_settled_residents(web, home, away, count, founding=True)
    # An arrival is presence, never proof of local reproduction.
    pop.local_growth[i] = max(0, pop.local_growth[i] - mass)
    if not locals_before:
        pop.local_growth[target] = 0
        losses = hunter.loss if hunter is not None else web.shore.grazers.loss
        web.commit(pop, losses, land_animal=animal, only_region=target)
    web.societies.record_migration(
        PlanetsSettlementMigration(
            web.year,
            web.year,
            i,
            target,
            home.civilization_id,
            away.civilization_id,
            home.species_id,
            count,
            False,
            False,
            residents,
            residents - count,
            locals_before,
            locals_before + count,
            home.household_food,
            0,
            0,
            away.household_food,
            0,
            count,
            mass,
            food,
        )
    )
