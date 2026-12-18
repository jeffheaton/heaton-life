"""Bounded movement between ecological harvests. See spec/planets.md."""

from __future__ import annotations

from math import floor

import numpy as np

from .migration import _straight_ahead, found_outpost

RANGE_OFFSETS = (500, 1_000, 1_500, 2_000, 2_500, 3_000, 5_000, 10_000, 25_000, 50_000)


def _terrestrial_animals(web):
    if web.diversity is not None:
        yield from web.diversity.animals
    if web.inheritance is not None:
        yield from (a for a in web.inheritance.animals if a.parent_slot >= 0)


def has_range_sources(web) -> bool:
    if web is None or web.shore is None or not web.shore.plants.population.count:
        return False
    shore = web.shore
    productive = shore.plant_production >= web.viable_stock * 25
    return bool(
        np.any(shore.plants.population.established & productive)
        or any(a.population.count > 0 for a in _terrestrial_animals(web))
    )


def _renew_forage(web) -> bool:
    """Regrow surviving grazed plants once per patch before any new meals."""
    shore = web.shore
    pop = shore.plants.population
    sites = pop.established & shore.plants.suitable & (pop.stock < shore.forage_ceiling)
    grew = False
    for i in np.flatnonzero(sites).tolist():
        if i in web.plant_recovery or web.depth_at(i) > 0:
            continue
        gain = min(
            shore.forage_ceiling[i] - pop.stock[i],
            shore.forage_budget[i],
            pop.stock[i] * shore.forage_rate[i],
        )
        if gain > 0:
            pop.stock[i] += gain
            grew = True
    return grew


def _spread_plants(web) -> bool:
    shore = web.shore
    plants = shore.plants
    pop = plants.population
    moved = False
    donors = pop.established & plants.suitable & (shore.plant_production > 0)
    for i in np.flatnonzero(donors).tolist():
        offer = min(
            0.04 * shore.plant_production[i], web.founder_stock, pop.stock[i] - web.founder_stock
        )
        arrival = 0.98 * offer
        if arrival < web.viable_stock:
            continue
        target = -1
        for j in web.neighbors[i]:
            if not plants.suitable[j] or pop.stock[j] > 0 or web.depth_at(j) > 0:
                continue
            if target < 0 or web.diversity.moisture[j] > web.diversity.moisture[target]:
                target = j
        if target < 0:
            continue
        pop.stock[i] -= offer
        shore.plant_production[i] -= offer
        pop.local_growth[i] = max(0, pop.local_growth[i] - offer)
        if web.earthworks:
            web.observe_crossing_transfer(pop, i, target)
        pop.stock[target] = arrival
        pop.local_growth[target] = 0
        web.commit(pop, plants.loss, only_region=target)
        for observe in web.plant_dispersed:
            observe(web.year, i, target, offer, arrival)
        moved = True
    return moved


def _foraging_target(web, animal, slot, i, intelligent):
    """Choose a food surplus first, then favor less climbing, breaking ties by grid order."""
    plants = web.shore.plants.population
    best, target = 0.0, -1

    def consider(j):
        nonlocal best, target
        if (
            animal.population.stock[j] != 0
            or animal.suitability[j] <= 0
            or not plants.established[j]
            or plants.stock[j] <= web.founder_stock
            or web.depth_at(j) > 0
            or (web.societies is not None and web.societies.at(slot + j) is not None)
        ):
            return
        score = web.founder_food_balance_at(web.diversity, animal, j) / (
            1 + max(0, web.elevation[j] - web.elevation[i])
        )
        if score > best:
            best, target = score, j

    for j in web.neighbors[i]:
        consider(j)
    if target >= 0 or (animal.movement_rate < 0.20 and not intelligent):
        return target, 1
    for via in web.neighbors[i]:
        if animal.movement_rate < 0.20 and web.depth_at(via) > web.shelf_depth_km:
            continue
        j = _straight_ahead(web, i, via)
        if 0 <= j < web.region_count and j != i:
            consider(j)
    return target, 2


def _can_tend_forage(web, animal, slot, region):
    """An active neighboring farm can demonstrate how to tend a patch."""
    if web.societies is None:
        return False
    for neighbor in web.neighbors[region]:
        farm = web.societies.at(slot + neighbor)
        if (
            farm is not None
            and farm.species_id == animal.species_id
            and farm.current_level >= 3
            and farm.managed_crop
            and farm.nursery > 0
            and farm.managed_harvest > 0
            and farm.trained_helpers > 0
        ):
            return True
    return False


def _raise_foragers(web, animal, row, slot) -> bool:
    """New arrivals must pay for upkeep and young from actual exposed forage."""
    plants = web.shore.plants.population
    pop = animal.population
    grew = False
    occupied = pop.present & ~pop.established & plants.established & (animal.suitability > 0)
    for i in np.flatnonzero(occupied).tolist():
        if (
            row.counts[i] < 2
            or web.depth_at(i) > 0
            or (row.share is not None and row.share[i] != 1)
            or (web.societies is not None and web.societies.at(slot + i) is not None)
        ):
            continue
        stock = pop.stock[i]
        upkeep = (animal.upkeep + animal.added_development_cost) * stock
        food = plants.stock[i]
        habitat = web.land_habitat(animal, web.diversity.moisture[i], web.diversity.warmth[i])
        intake, _ = web.feeding_rates(animal, habitat, food / (food + 4 * web.founder_stock), 0)
        net = web.grazing_yield * intake * stock - upkeep
        tend = net > 0 and _can_tend_forage(web, animal, slot, i)
        budget = min((0.22 if tend else 0.10) * food, food - web.founder_stock)
        growth = min(2 * web.founder_stock, 96 * net, budget * web.grazing_yield - upkeep)
        if growth <= 0:
            continue
        meal = (growth + upkeep) / web.grazing_yield
        scale = row.scale[i] if isinstance(row.scale, np.ndarray) else row.scale
        births = floor(growth * scale + 0.5)
        if births <= 0:
            continue
        if tend:
            web.shore.forage_ceiling[i] = max(web.shore.forage_ceiling[i], plants.stock[i])
        plants.stock[i] -= meal
        plants.local_growth[i] = max(0, plants.local_growth[i] - meal)
        pop.stock[i] += growth
        pop.local_growth[i] += growth
        row.counts[i] += births
        row.previous[i] = pop.stock[i]
        web.commit(pop, web.shore.grazers.loss, land_animal=animal, only_region=i)
        grew = True
    return grew


def _spread_animal(web, animal, row):
    """Foragers take their bodies and local density with them, without founding a town."""
    plants = web.shore.plants.population
    pop = animal.population
    slot = animal.culture_slot * web.region_count
    moved = _raise_foragers(web, animal, row, slot)
    households = False
    for i in np.flatnonzero(pop.established & (animal.suitability > 0)).tolist():
        people = int(row.counts[i])
        if (
            people < 2
            or pop.stock[i] <= web.founder_stock
            or web.depth_at(i) > 0
            or (row.share is not None and row.share[i] != 1)
        ):
            continue
        home = web.societies.at(slot + i) if web.societies is not None else None
        if home is not None and (home.species_id != animal.species_id or home.local_level >= 3):
            continue
        intelligent = row.intelligent or (home is not None and home.peak_level >= 1)
        target, distance = _foraging_target(web, animal, slot, i, intelligent)
        if (
            target < 0
            or row.counts[target] != 0
            or (row.share is not None and row.share[target] != 1)
        ):
            continue
        mobility = min(0.16, animal.movement_rate * (1.0 if intelligent else 0.5))
        count = floor(people * mobility / distance)
        if count < 2:
            continue
        part = count / people
        mass = pop.stock[i] * part
        cost = mass * animal.upkeep * distance / web.grazing_yield
        if (
            mass < web.viable_stock
            or pop.stock[i] - mass < web.founder_stock
            or plants.stock[target] - web.founder_stock < cost
        ):
            continue
        plants.stock[target] -= cost
        plants.local_growth[target] = max(0, plants.local_growth[target] - cost)
        pop.stock[i] -= mass
        pop.local_growth[i] = max(0, pop.local_growth[i] - mass)
        if distance == 1 and web.earthworks:
            web.observe_crossing_transfer(pop, i, target)
        pop.stock[target] = mass
        pop.local_growth[target] = 0
        row.counts[i] -= count
        row.counts[target] = count
        row.previous[i] = pop.stock[i]
        row.previous[target] = mass
        if isinstance(row.scale, np.ndarray):
            row.scale[target] = row.scale[i]
        if home is not None:
            home.stock *= 1 - part
            home.trained_helpers *= 1 - part
            home.apprentices *= 1 - part
            households = True
        web.commit(pop, web.shore.grazers.loss, land_animal=animal, only_region=target)
        for observe in web.land_dispersed:
            observe(web.year, animal.species_id, i, target, mass)
        moved = True
    return moved, households


def expand_ranges(web, year: int) -> tuple[bool, bool]:
    """Return whether anything moved, and whether a household projection must restart."""
    if web.shore is None or web.diversity is None:
        return False, False
    harvest = web.year
    web.year = year
    try:
        moved = _renew_forage(web)
        moved |= _spread_plants(web)
        households = False
        for animal in _terrestrial_animals(web):
            if not animal.population.count:
                continue
            rows = web.demography.cohorts.get(animal.population, ())
            if len(rows) != 1 or rows[0].species_id != animal.species_id:
                continue
            changed, settled = _spread_animal(web, animal, rows[0])
            moved |= changed
            households |= settled
        if web.societies is not None:
            sites = tuple(web.societies.settlements)
            for home in sites:
                if home.current_level >= 3:
                    found_outpost(web, home)
            if len(web.societies.settlements) != len(sites):
                moved = households = True
        if web.earthworks or web.retired_crossings:
            web.finish_passages()
        return moved, households
    finally:
        web.year = harvest
