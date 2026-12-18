"""Food reserves and residents between major food-web updates."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from heaton_life.core import detmath

from ..summation import ordered_sum
from .habitat import MILLION, clamp

if TYPE_CHECKING:
    from .ecology import PlanetsEcology
    from .food_web import PlanetsFoodWeb
    from .societies import PlanetsSettlement


# Annual rates per thousand at low density and the yield of fully working farms.
# These are gameplay assumptions, shared by every species and planet.
_BIRTHS = (38, 38, 40, 43, 39, 38, 34, 32, 21, 13, 13)
_DEATHS = (37, 37, 38, 37, 34, 32, 21, 10, 8, 7, 7)
_DENSITY = (0, 0, 0, 12, 28, 60, 140, 320, 420, 450, 450)


def farm_outputs(web):
    """A region's productive area is shared, even across species and governments."""
    totals = {}
    for site in web.societies.settlements:
        if (
            site.current_level < 3
            or site.stock <= 0
            or site.productive_harvests < 2
            or site.trained_helpers <= 0
        ):
            continue
        surplus = site.managed_harvest - 0.15 * site.stock
        if surplus <= 0:
            continue
        _, hunter, animal = web.settlement_residents(site)
        aquatic = hunter is not None or (animal.is_inherited and animal.parent_slot == -1)
        if aquatic == (web.depth_at(site.region) > 0):
            totals[site.region] = totals.get(site.region, 0.0) + surplus
    return totals


def local_capacity(web, site, base, totals):
    total = totals.get(site.region, 0.0)
    if (
        total <= 0
        or site.current_level < 3
        or site.stock <= 0
        or site.productive_harvests < 2
        or site.trained_helpers <= 0
    ):
        return base
    surplus = site.managed_harvest - 0.15 * site.stock
    if surplus <= 0:
        return base
    _, hunter, animal = web.settlement_residents(site)
    aquatic = hunter is not None or (animal.is_inherited and animal.parent_slot == -1)
    if aquatic != (web.depth_at(site.region) > 0):
        return base
    size = hunter.body_size if hunter is not None else animal.body_size
    level = site.current_level if site.industry.power_consumed > 0 else min(6, site.current_level)
    level = max(level, site.retained_farm_level)
    if aquatic:
        share = surplus / max(0.10 * web.founder_stock, total)
    else:
        if web.diversity is None or web.shore is None:
            return base
        i = site.region
        # A tended crop can persist even where grazing has depleted wild plants.
        plants = web.shore.plants.population.stock[i] + (site.nursery if site.managed_crop else 0.0)
        cover = min(1.0, plants / web.founder_stock)
        light = web.diversity.warmth[i]
        productive = web.diversity.moisture[i] * light * web.exposed[web.region_band[i]] * cover
        share = productive * surplus / (total + 0.10 * web.founder_stock)
    area = web.cell_area_km2 * share
    services = 0.25 + 0.75 * min(1.0, site.industry.public_works / 0.1)
    return max(base, area * (2.5 / (1 + size * size / 1.5)) * _DENSITY[level] * services)


def vital_rates(web, site, residents, totals):
    if residents <= 0:
        return 0.0, 0.0, 0
    base = web.demography.settlement_capacity(web, site)
    limit = local_capacity(web, site, base, totals) * (0.50 + 0.85 * site.household_food)
    if limit <= 0:
        return 0.0, 0.0, 0
    b, d = _BIRTHS[site.current_level], _DEATHS[site.current_level]
    crowding = (b - d) * min(1.0, residents / limit)
    loss = 20 * max(0.0, 1 - limit / residents)
    return b - 0.60 * crowding, d + 0.40 * crowding + loss, math.floor(limit + 0.5)


def project_residents(opening, limit, level, elapsed):
    """Closed-form density regulation, with extra mortality above capacity."""
    if opening >= limit:
        return limit + (opening - limit) * detmath.exp(-elapsed / 50.0)
    rate = (_BIRTHS[level] - _DEATHS[level]) / 1000.0
    memory = detmath.exp(-elapsed * rate)
    return opening / (memory + (opening / limit) * (1 - memory))


@dataclass(slots=True)
class _SettlementInterval:
    site: PlanetsSettlement
    residents: np.ndarray
    opening_count: float
    level: int
    capacity: float
    opening_food: float
    food_target: float


class SettlementLivelihood:
    """Re-evaluate from a physical change so observer step sizes cannot change the outcome."""

    def __init__(self) -> None:
        self.review_water_reserves: Callable[[int, bool], None] | None = None
        self.review_water_agreements: Callable[[int], None] | None = None
        self.start_year = 0
        self.refresh_diversions = None
        self.intervals: list[_SettlementInterval] | None = None

    def reset_projection(self, year: int) -> None:
        """Start a new food and population projection after a household pays for work."""
        self.start_year = year
        self.intervals = None

    reset_after_conflict = reset_projection

    def reset(self, year: int, *, assess_reserves: bool = False) -> None:
        if self.refresh_diversions is not None:
            self.refresh_diversions(year)
        if self.review_water_agreements is not None:
            self.review_water_agreements(year)
        if self.review_water_reserves is not None:
            self.review_water_reserves(year, assess_reserves)
        self.reset_projection(year)

    def _capture(self, web: PlanetsFoodWeb, light_fraction: float) -> list[_SettlementInterval]:
        intervals = []
        if web.societies is None:
            return intervals
        totals = farm_outputs(web)
        brightening = 1 + web.brightening * (web.year // MILLION)
        for site in web.societies.settlements:
            pop, hunter, animal = web.settlement_residents(site)
            region = site.region
            if site.stock <= 0 or pop.stock[region] <= 0:
                continue
            cohort = next(
                (c for c in web.demography.cohorts.get(pop, ()) if c.species_id == site.species_id),
                None,
            )
            if cohort is None or cohort.counts[region] <= 0:
                continue
            scale = cohort.scale[region] if isinstance(cohort.scale, np.ndarray) else cohort.scale
            share = cohort.share[region] if cohort.share is not None else 1.0
            capacity = pop.stock[region] * share * scale
            harvest = clamp((site.managed_harvest + site.cooperative_catch) / (0.30 * site.stock))
            sunshine = clamp(
                web.light[region]
                * web.initial_flux
                * brightening
                * web.exposed[web.region_band[region]]
                * light_fraction
            )
            neighbors = web.neighbors[region]
            wet = ordered_sum(web.depth_at(n) > 0 for n in neighbors) / len(neighbors)
            aquatic = hunter is not None or (animal.is_inherited and animal.parent_slot == -1)
            suitable = aquatic == (web.depth_at(region) > 0)
            support = (1 if suitable else 0.25) * (
                0.20 + 0.40 * harvest + 0.25 * sunshine + 0.15 * wet
            )
            if region in web.diverted_water and web.depth_at(region) <= 0:
                support = clamp(support + 0.25 * web.diverted_water[region])
            opening = int(cohort.counts[region])
            fraction = site.resident_fraction if site.projected_residents == opening else 0.0
            intervals.append(
                _SettlementInterval(
                    site,
                    cohort.counts,
                    opening + fraction,
                    site.current_level,
                    local_capacity(web, site, capacity, totals),
                    site.household_food,
                    support,
                )
            )
        return intervals

    def advance(self, world: PlanetsEcology, through: int) -> None:
        web = world.food_web
        if web is None or web.societies is None or not web.societies.settlements:
            return
        start = max(self.start_year, web.year)
        elapsed = through - start
        if elapsed <= 0:
            return
        if self.intervals is None:
            self.intervals = self._capture(
                web, world.impacts.transmission(start) * world.disasters.transmission(start)
            )
        food_memory = detmath.exp(-elapsed / 5.0)
        mean_memory = (1 - food_memory) * 5 / elapsed
        for interval in self.intervals:
            target = interval.food_target
            difference = interval.opening_food - target
            interval.site.household_food = target + difference * food_memory
            mean_food = target + difference * mean_memory
            limit = interval.capacity * (0.50 + 0.85 * mean_food)
            count = project_residents(interval.opening_count, limit, interval.level, elapsed)
            site = interval.site
            site.projected_residents = math.floor(max(0.0, count) + 0.5)
            site.resident_fraction = count - site.projected_residents
            interval.residents[site.region] = site.projected_residents
