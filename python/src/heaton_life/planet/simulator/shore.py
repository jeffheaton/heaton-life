"""Regional Planets ecology and its observers."""

from __future__ import annotations

import math
from enum import Enum
from typing import TYPE_CHECKING

import numpy as np

from heaton_life.core import detmath

from ..random import Pcg32
from .food_types import FoodWebPopulation

if TYPE_CHECKING:
    from .societies import PlanetsSettlement, PlanetsSocieties


class ShoreDonorStatus(Enum):
    unavailable = 0
    low_surplus = 1
    low_stock = 2
    both_low = 3
    funded = 4


class ShoreSpecies:
    def __init__(self, count, group, seed, sequence):
        self.latest_parent_origin = 0
        self.parent_region = -1
        self.parent_origin = 0
        self.eligible_parent_production = 0.0
        self.population = FoodWebPopulation(count, group, seed, sequence)
        self.sites = np.zeros(count)
        self.suitable = np.zeros(count, dtype=bool)
        self.loss = [None] * count


class ShoreFoodWeb:
    def __init__(self, count, seed):
        self.plant_growth = 0.0
        self.seed_wind = Pcg32(seed, 483)
        self.plant_production = np.zeros(count)
        self.field_budget = np.zeros(count)
        self.forage_ceiling = np.zeros(count)
        self.tended = np.zeros(count, dtype=bool)
        self.forage_rate = np.zeros(count)
        self.forage_budget = np.zeros(count)
        self.plants_eaten = 0.0
        self.encounter_limited_grazing = True
        self.plants = ShoreSpecies(count, "Plants", seed, 481)
        self.grazers = ShoreSpecies(count, "Shore grazers", seed, 482)
        self.algal_surplus = np.zeros(count)
        self.grazer_surplus = np.zeros(count)

    @property
    def has_living_stock(self):
        return self.plants.population.raw_occupied + self.grazers.population.raw_occupied > 0


class ShoreRules:
    if TYPE_CHECKING:
        societies: PlanetsSocieties | None

        def can_cultivate_seed(
            self, site: PlanetsSettlement, stock: float | None = None
        ) -> bool: ...

    def enable_shore_food_web(self):
        if self.shore is None:
            self.shore = ShoreFoodWeb(self.region_count, self.history_seed)
        return self.shore

    def update_land_climate(self, i, climate, flux):
        """Size up growing conditions without advancing either food web."""
        moisture = self.shore_moisture(i)
        band = self.region_band[i]
        if self.diversity is not None:
            # Evaporation above exposed seas supplies regional rainfall as well as wet banks.
            # Higher ground receives less usable surface water. Inland vegetation still
            # requires light, locally available primary production, and a living propagule.
            height = self.elevation[i] - max(self.waterline, self.last_waterline)
            surface = min(self.exposed[band], self.last_exposed[band])
            rain = (
                surface
                * min(1, climate.surface_water_inventory / 0.15)
                * (0.3 + 0.25 * self.light[i])
                / (1 + 0.4 * height)
                if height >= 0
                else 0
            )
            moisture = max(moisture, rain)
            self.diversity.warmth[i] = min(1, self.light[i] * flux)
        if self.diverted_water and i in self.diverted_water:
            moisture = min(1.0, max(0.0, moisture + self.diverted_water[i]))
        if self.diversity is not None:
            self.diversity.moisture[i] = moisture
        return moisture

    def advance_shore(
        self, shore, climate, band_food, parent_bands, unconsumed_supply_fraction, flux
    ):
        plants = shore.plants
        grazers = shore.grazers
        shore.plant_production.fill(0)
        for i in range(self.region_count):
            band = self.region_band[i]
            moisture = self.update_land_climate(i, climate, flux)
            if self.diversity is not None:
                self.diversity.shore_reproduction[i] = 0
            sun = min(1, flux * self.light[i])
            share = 1 if parent_bands & 1 << band == 0 else unconsumed_supply_fraction
            # Spend only the unused regional primary-production allowance. This location must
            # remain above water, so no aquatic producer can spend the same region's allowance.
            budget = 0.18 * band_food[band] / self.regions_per_band[band] * share * moisture * sun
            rate = 0.65 * climate.band_productivity[band] * moisture * sun
            plants.suitable[i] = budget >= self.founder_stock and rate > self.algal_upkeep
            p = plants.population.stock[i]
            g = grazers.population.stock[i]
            graze_rate = 0.72 * p / (p + 0.003 / self.region_count) if moisture > 0 else 0
            grazers.suitable[i] = (
                plants.population.established[i]
                and graze_rate * self.grazing_yield > self.grazer_upkeep
            )
            # A cultivated field can outlast the wild food web in this region.
            shore.field_budget[i] = budget
            shore.forage_ceiling[i] = 0.0
            if p + g == 0:
                continue
            if moisture <= 0:
                plants.population.stock[i] = grazers.population.stock[i] = 0
                plants.loss[i] = grazers.loss[i] = "This region lost its moist, exposed shoreline."
                continue
            grown = min(p * rate, budget)
            # All tended fields share the production unused by wild vegetation this season.
            shore.field_budget[i] -= grown
            eaten = self.grazer_intake(p, g * graze_rate, shore.encounter_limited_grazing)
            plant_cost = min(p - eaten, p * self.algal_upkeep)
            shore.forage_rate[i] = rate - self.algal_upkeep
            shore.forage_budget[i] = budget
            plant_gain = grown - eaten - plant_cost
            grazer_gain = self.grazing_yield * eaten - self.grazer_upkeep * g if eaten > 0 else -g
            plants.population.stock[i] = p + plant_gain
            grazers.population.stock[i] = g + grazer_gain
            if self.diversity is not None:
                self.diversity.shore_reproduction[i] = self.reproductive_output(
                    grazer_gain, g * self.grazer_upkeep
                )
            shore.plant_production[i] = max(0, plant_gain)
            plants.population.local_growth[i] = max(
                0, plants.population.local_growth[i] + plant_gain
            )
            grazers.population.local_growth[i] = max(
                0, grazers.population.local_growth[i] + grazer_gain
            )
            self.flower_or_spawn(True, i, plant_gain, moisture, plants.population)
            shore.plant_growth += grown
            shore.plants_eaten += eaten
            if plants.population.stock[i] < self.viable_stock:
                plants.loss[i] = (
                    "Shore grazers consumed the remaining plant cover."
                    if eaten > 0 and p + grown - p * self.algal_upkeep >= self.viable_stock
                    else "Plant growth fell below maintenance."
                )
            if grazers.population.stock[i] < self.viable_stock:
                grazers.loss[i] = (
                    "The plant meal could not cover upkeep."
                    if eaten > 0
                    else "No shore plants remained to eat."
                )
        self.disperse(plants.population, shore_species=plants)
        self.disperse(grazers.population, shore_species=grazers)
        self.found_on_shore(plants, self.algae, shore.algal_surplus)
        self.found_on_shore(
            grazers,
            self.grazers,
            shore.grazer_surplus if len(self.hunters) == 0 else self.grazer_surplus,
        )
        if self.diversity is not None:
            shore.tended.fill(False)
            if self.societies is not None:
                for site in self.societies.settlements:
                    if self.can_cultivate_seed(site):
                        shore.tended[site.region] = True
            self.advance_land(shore, self.diversity)
            if self.societies is not None:
                self.advance_inheritance(self.diversity)
        self.disperse_seeds(shore)
        self.commit(plants.population, plants.loss)
        self.commit(grazers.population, grazers.loss)

    def disperse_seeds(self, shore):
        """Transport surplus seeds or spores after all local meals. See spec/planets.md."""
        plants = shore.plants
        pop = plants.population
        if not pop.count:
            return
        rng = shore.seed_wind
        rows = self.region_count // self.sectors
        donors = np.flatnonzero(pop.established & plants.suitable & (shore.plant_production > 0))
        for source in donors.tolist():
            offer = min(
                0.04 * shore.plant_production[source],
                self.founder_stock,
                pop.stock[source] - self.founder_stock,
            )
            if offer < self.viable_stock or rng.uniform() >= 1 / 16:
                continue
            target = int(rng.uniform() * self.region_count)
            if (
                not plants.suitable[target]
                or pop.stock[target] > 0
                or target in self.neighbors[source]
            ):
                continue
            # Equal-area rows are uniform in sine of latitude. Cosine wraps the seam.
            y1 = (2 * (source // self.sectors) + 1) / rows - 1
            y2 = (2 * (target // self.sectors) + 1) / rows - 1
            longitude = (
                2 * math.pi * abs(source % self.sectors - target % self.sectors) / self.sectors
            )
            radial = math.sqrt(1 - y1 * y1) * math.sqrt(1 - y2 * y2)
            chord_sq = max(0, 2 - 2 * (y1 * y2 + radial * detmath.cos(longitude)))
            arrival = offer / (1 + 4 * chord_sq)
            if arrival < self.viable_stock:
                continue
            pop.stock[source] -= offer
            shore.plant_production[source] -= offer
            pop.local_growth[source] = max(0, pop.local_growth[source] - offer)
            # An airborne arrival cannot establish that migrants used a land bridge.
            if self.earthworks:
                self.observe_crossing_transfer(pop, source, target)
            pop.stock[target] = arrival
            for observe in self.plant_dispersed:
                observe(self.year, source, target, offer, arrival)

    def shore_moisture(self, region):
        if self.elevation[region] < max(self.last_waterline, self.waterline):
            return 0
        band = self.region_band[region]
        surface = min(self.last_exposed[band], self.exposed[band])
        if surface <= 0:
            return 0
        for neighbor in self.neighbors[region]:
            if self.algal_rate[neighbor] > 0:
                # Adjacency to usable liquid supplies moisture to low banks most readily.
                height = self.elevation[region] - min(self.last_waterline, self.waterline)
                return surface * self.shelf_depth_km / (self.shelf_depth_km + height)
        return 0

    def shore_innovation_cost(self, parent):
        return self.hunting_innovation_biomass

    def assess_shore_donor(self, branch, parent, region, surplus, include_shortfalls=False):
        if not parent.established[region]:
            return ShoreDonorStatus.unavailable
        has_surplus = surplus >= self.founder_stock
        stock = self.mobile_grazers(region) if parent == self.grazers else parent.stock[region]
        has_stock = stock >= 2 * self.founder_stock
        if not include_shortfalls and (not (has_surplus and has_stock)):
            return ShoreDonorStatus.unavailable
        for neighbor in self.neighbors[region]:
            if not branch.suitable[neighbor]:
                continue
            if has_surplus:
                return ShoreDonorStatus.funded if has_stock else ShoreDonorStatus.low_stock
            return ShoreDonorStatus.low_surplus if has_stock else ShoreDonorStatus.both_low
        return ShoreDonorStatus.unavailable

    def found_on_shore(self, branch, parent, surplus):
        child = branch.population
        can_found = child.raw_occupied == 0 and parent.count > 0
        if can_found and branch.latest_parent_origin != parent.births:
            if branch.latest_parent_origin != 0:
                child.reset_opportunity()
            branch.latest_parent_origin = parent.births
        if parent == self.grazers and self.shore_grazer_founding_checked:
            self.observe_shore_founder(branch, parent, surplus)
        if not can_found:
            return
        opportunities = 0
        for i in range(self.region_count):
            weight = (
                surplus[i]
                if self.assess_shore_donor(branch, parent, i, surplus[i]) == ShoreDonorStatus.funded
                else 0
            )
            branch.sites[i] = weight
            opportunities += weight
        if opportunities <= 0:
            return
        branch.eligible_parent_production += opportunities
        # A foray onto a neighboring edible bank reuses the feeding apparatus of a living
        # grazer. Count viable exploratory broods produced at the water margin, then charge
        # the actual colonists against the selected donor, as for other origins.
        child.opportunity_left -= opportunities / self.shore_innovation_cost(parent)
        if child.opportunity_left > 0:
            return
        donor = self.choose_weighted_site(child, branch.sites, opportunities)
        # Split a single donor's opportunity equally among accessible neighboring land cells.
        choices = 0
        for target in self.neighbors[donor]:
            if branch.suitable[target]:
                choices += 1
        pick = int(child.random.uniform() * choices)
        for target in self.neighbors[donor]:
            if not branch.suitable[target]:
                continue
            if pick:
                pick -= 1
                continue
            parent.stock[donor] -= self.founder_stock
            parent.local_growth[donor] = max(0, parent.local_growth[donor] - self.founder_stock)
            surplus[donor] -= self.founder_stock
            child.stock[target] += self.founder_stock
            child.births += 1
            branch.parent_region = donor
            branch.parent_origin = parent.births
            self.emit(
                child,
                target,
                "founder",
                "Neighboring aquatic algae produced a shore plant founder."
                if parent == self.algae
                else "Neighboring aquatic grazers produced a plant-eating shore founder.",
            )
            return
