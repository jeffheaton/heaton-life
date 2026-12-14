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


@dataclass(slots=True)
class _SettlementInterval:
    site: PlanetsSettlement
    residents: np.ndarray
    opening_count: int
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
            intervals.append(
                _SettlementInterval(
                    site,
                    cohort.counts,
                    int(cohort.counts[region]),
                    capacity,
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
        people_memory = detmath.exp(-elapsed / 50.0)
        for interval in self.intervals:
            target = interval.food_target
            difference = interval.opening_food - target
            interval.site.household_food = target + difference * food_memory
            # Exact solution for a population approaching its changing food-supported capacity.
            count = interval.opening_count * people_memory + interval.capacity * (
                (0.50 + 0.85 * target) * (1 - people_memory)
                + 0.85 * difference * (people_memory - food_memory) / 9
            )
            interval.residents[interval.site.region] = math.floor(max(0.0, count) + 0.5)
