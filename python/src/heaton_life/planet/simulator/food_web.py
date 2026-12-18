"""The regional food web. Each update spends parental production, feeds, moves, and establishes populations."""

from __future__ import annotations

import numpy as np

from ..physics import neighbors
from ..terrain import DRIFT_PROFILE, DRIFT_PROFILES, RIFT_PROFILE
from .animals import AnimalRules, PlanetsLandEvent
from .aquatic import AquaticRules
from .craters import CraterTerrain
from .crossings import CrossingRules
from .drift import PlateDrift, PlateIsolation
from .food_events import FoodEvents
from .food_types import (
    AquaticHunter,
    AquaticSpeciesEvent,
    FoodWebEvent,
    FoodWebHabitat,
    FoodWebPopulation,
)
from .habitat import formation_flux
from .impact_web import ImpactRules
from .inheritance import InheritanceRules
from .land_community import LandCommunityRules
from .population import PlanetsDemography
from .seasonal import SeasonalRules
from .seaway import open_seaway
from .shore import ShoreRules
from .societies import PlanetsSettlement, SocietyRules
from .terrain import PlanetsTerrain
from .tools import ToolRules


class PlanetsFoodWeb(
    FoodEvents,
    CrossingRules,
    AquaticRules,
    ShoreRules,
    AnimalRules,
    InheritanceRules,
    LandCommunityRules,
    ToolRules,
    SocietyRules,
    SeasonalRules,
    ImpactRules,
):
    shelf_depth_km = 0.2
    algal_upkeep = 0.06
    grazer_upkeep = 0.08
    grazing_yield = 0.40
    band_count = 12

    def __init__(self, config, seed, aquatic_species=False):
        self.earthworks = {}
        self.refresh_diversions = None
        self.diverted_water = {}
        self.civil_drinking_water = {}
        self.crossing_history = []
        self.retired_crossings = []
        self.crossing_banks = set()
        self.crossing_donors = {}
        self.demography = PlanetsDemography()
        self.history_seed = seed
        self.sectors = config.sectors
        self.region_count = n = config.bands * config.sectors
        self.founder_stock = 0.00010 / n
        self.viable_stock = self.founder_stock * 0.01
        self.plant_recovery = {}
        self.has_plant_recovery_history = False
        self.initial_flux = formation_flux(config)
        self.brightening = 0.000095 * config.stellar_mass_solar * config.stellar_mass_solar
        self.terrain = PlanetsTerrain(config)
        self.crater_terrain = CraterTerrain(config)
        radius = self.crater_terrain.planet_radius_km
        self.cell_area_km2 = 4 * np.pi * radius * radius / n
        self.transport_local_routes = config.terrain_profile == DRIFT_PROFILE
        reference = config.plate_reference_water_km
        if reference is None:
            reference = config.water_inventory
        self.drift = (
            PlateDrift(config, self.terrain.elevation, self.terrain.waterline(reference))
            if config.terrain_profile in DRIFT_PROFILES
            else None
        )
        self.isolations: list[PlateIsolation] = []
        self.seaway_enabled = config.terrain_profile == RIFT_PROFILE
        self.seaway_steps = 0
        self.crust_sources = None
        self.elevation, self.light = self.terrain.elevation, self.terrain.light
        self.waterline = self.last_waterline = self.terrain.waterline(0.0)
        sine_lat = (2.0 * (np.arange(n) // self.sectors) + 1) / config.bands - 1
        self.region_band = np.minimum(11, (12 * np.abs(sine_lat)).astype(int))
        self.regions_per_band = np.bincount(self.region_band, minlength=12)
        self.neighbors = [neighbors(config, i) for i in range(n)]
        self._edge_source = np.array([i for i, cells in enumerate(self.neighbors) for _ in cells])
        self._edge_target = np.array([j for cells in self.neighbors for j in cells])
        self._degree = np.array([len(cells) for cells in self.neighbors])
        self.exposed = np.zeros(12)
        self.last_exposed = np.zeros(12)
        self.capacity, self.algal_rate, self.grazer_rate = (np.zeros(n) for _ in range(3))
        self.algal_sites, self.grazer_sites = np.zeros(n), np.zeros(n)
        self.algal_loss, self.grazer_loss = [None] * n, [None] * n
        self.algae = FoodWebPopulation(n, "Algae", seed, 451)
        self.grazers = FoodWebPopulation(n, "Invertebrates", seed, 452)
        self.hunters = (
            [AquaticHunter(n, seed, True), AquaticHunter(n, seed, False)] if aquatic_species else []
        )
        self.grazer_opening = np.zeros(n if aquatic_species else 0)
        self.grazer_surplus = np.zeros(n if aquatic_species else 0)
        self.native_metal_remaining = None
        self.shore = self.stone_trial = self.crevices = self.foraging = None
        self.diversity = self.inheritance = self.societies = self.seasonal_front = None
        self.teaching_enabled = self.encounter_limited_grazing = False
        self.year = 0
        self.first_tool_use_year = self.first_profitable_practice_year = -1
        self.first_tool_use_region = self.first_profitable_practice_region = -1
        self.first_tool_use_species_id = self.first_profitable_practice_species_id = 0
        for event in (
            "changed",
            "species_changed",
            "land_species_changed",
            "land_dispersed",
            "plant_dispersed",
            "fish_coast_observed",
            "fish_founding_decision",
            "spawning_trip",
            "foraged",
            "stone_worked",
            "wedge_lesson_offered",
            "shore_grazer_founding_checked",
        ):
            setattr(self, event, [])

    @classmethod
    def with_coastal_communities(cls, config, seed):
        web = cls(config, seed, aquatic_species=True)
        web.enable_shore_food_web()
        web.set_stone_trial(True)
        web.set_stone_teaching(True)
        web.enable_diversity()
        web.enable_societies()
        return web

    @property
    def formation_seed(self):
        return self.history_seed

    @property
    def grazer_species_id(self):
        rows = self.demography.cohorts.get(self.grazers, ())
        if len(rows) == 1 and rows[0].surveyed and rows[0].birth == self.grazers.births:
            return rows[0].species_id
        return 3 * (self.grazers.births - 1) + 1 if self.grazers.births else 0

    @property
    def has_living_stock(self):
        return (
            self.algae.raw_occupied + self.grazers.raw_occupied > 0
            or bool(self.shore and self.shore.has_living_stock)
            or bool(self.diversity and self.diversity.has_living_stock)
            or bool(self.inheritance and self.inheritance.has_living_stock)
            or any(h.population.raw_occupied > 0 for h in self.hunters)
        )

    def current_outage_power(self, outage) -> bool | None:
        """Read current metered service while this original settlement is monitored."""
        site: PlanetsSettlement | None = outage._original_site
        if site is None:
            return None
        return bool(
            self.societies is not None
            and self.societies.at(site.slot) is site
            and site.region == outage.region
            and site.industry.power_consumed > 0
            and self.demography.inhabitants(self, site) > 0
        )

    def depth_at(self, region):
        return max(0.0, self.waterline - self.elevation[region])

    def region_of_crust(self, original_region: int) -> int:
        """Current geographic cell occupied by a parcel of the opening terrain."""
        if type(original_region) is not int or not 0 <= original_region < self.region_count:
            raise ValueError("original_region must be a valid region index")
        if self.crust_sources is None:
            return original_region
        return int(np.flatnonzero(self.crust_sources == original_region)[0])

    def excavate_basin(self, region, kind, water_inventory):
        self.restore_natural_heights()
        self.crater_terrain.apply_means(self.elevation, -1)
        self.crater_terrain.add(region, kind)
        self.crater_terrain.apply_means(self.elevation)
        self.overlay_earthworks()  # Also rebuild the sorted water-budget heights.
        self.waterline = self.terrain.waterline(water_inventory)
        if self.stone_trial is not None:
            self.stone_trial.update_relief(self.elevation, self.neighbors)
        if self.earthworks:
            self.refresh_crossings()

    @classmethod
    def classify(cls, depth, surface):
        if depth <= 0:
            return FoodWebHabitat.LAND
        if surface <= 0:
            return FoodWebHabitat.ICE_OR_DRY
        return FoodWebHabitat.SHELF if depth <= cls.shelf_depth_km else FoodWebHabitat.OPEN_WATER

    def habitat_at(self, region):
        return self.classify(self.depth_at(region), self.exposed[self.region_band[region]])

    def tick(
        self,
        age_myr,
        climate,
        band_food,
        parent_bands,
        complex_production,
        tissue_production,
        unconsumed_supply_fraction,
        atmospheric_oxidant=0.0,
        surface_light=1.0,
        observation_year=None,
    ):
        self.year = age_myr * 1_000_000 if observation_year is None else observation_year
        land_split = (
            self.drift.advance(self, age_myr, climate.surface_water_inventory)
            if self.drift
            else None
        )
        if self.seaway_enabled and self.seaway_steps < 2:
            open_seaway(self, age_myr)
        if self.seasonal_front is not None:
            self.seasonal_front.open()
        self.begin_crevice_tick()
        self.last_exposed[:] = self.exposed
        self.exposed[:] = climate.band_surface_share
        self.last_waterline = self.waterline
        self.waterline = self.terrain.waterline(climate.surface_water_inventory)
        if self.earthworks:
            self.refresh_crossings()
        if self.refresh_diversions is not None:
            self.refresh_diversions(self.year)
        if not self.has_living_stock and complex_production <= 0 and tissue_production <= 0:
            self.reset_absent_parent(self.algae, False)
            self.reset_absent_parent(self.grazers, False)
            self.demography.update(self, self.year)
            return 0.0, 0.0

        flux = self.initial_flux * (1 + self.brightening * age_myr) * surface_light
        band = self.region_band
        parent_here = (parent_bands & (1 << band)) != 0
        surface = np.minimum(self.last_exposed[band], self.exposed[band])
        depth = min(self.last_waterline, self.waterline) - self.elevation
        nutrient = np.where(
            depth > 0,
            0.24 + 0.76 / (1 + np.maximum(0, depth) / self.shelf_depth_km),
            0.0,
        )
        sunlight = np.minimum(1.0, flux * self.light)
        share = np.where(parent_here, unconsumed_supply_fraction, 1.0)
        self.capacity[:] = (
            0.18
            * np.asarray(band_food)[band]
            / self.regions_per_band[band]
            * surface
            * share
            * nutrient
            * sunlight
        )
        wet = (depth > 0) & (surface > 0)
        self.algal_rate[:] = np.where(
            wet,
            0.65 * np.asarray(climate.band_productivity)[band] * nutrient * sunlight,
            0.0,
        )
        a = self.algae.stock
        self.grazer_rate[:] = np.where(wet, 0.72 * a / (a + 0.003 / self.region_count), 0.0)
        self.algal_sites[:] = np.where(
            parent_here
            & (self.capacity >= self.founder_stock)
            & (self.algal_rate > self.algal_upkeep),
            self.capacity,
            0.0,
        )
        self.grazer_sites[:] = np.where(
            parent_here
            & self.algae.established
            & (self.grazer_rate * self.grazing_yield > self.grazer_upkeep),
            a,
            0.0,
        )
        # Accumulate in cell order so a founder draw sees exactly the published weights.
        new_algae = self.choose_origin(
            self.algae,
            complex_production,
            self.algal_sites,
            np.cumsum(self.algal_sites)[-1],
        )
        new_grazer = self.choose_origin(
            self.grazers,
            tissue_production,
            self.grazer_sites,
            np.cumsum(self.grazer_sites)[-1],
        )
        if self.has_living_stock:
            self.feed()
            if self.hunters and (
                self.grazers.raw_occupied
                or any(h.population.raw_occupied for h in self.hunters)
                or (self.inheritance and self.inheritance.has_living_stock)
            ):
                self.advance_hunters()
            self.disperse(self.algae)
            self.disperse(self.grazers)
        algal_founding = self.deposit_founder(self.algae, new_algae)
        grazer_founding = self.deposit_founder(self.grazers, new_grazer)
        if new_grazer >= 0 and self.grazers.births > 1:
            for h in self.hunters:
                h.population.reset_opportunity()
        if self.shore is not None:
            self.advance_shore(
                self.shore,
                climate,
                band_food,
                parent_bands,
                unconsumed_supply_fraction,
                flux,
            )
        self.commit(self.algae, self.algal_loss)
        self.commit(self.grazers, self.grazer_loss)
        if self.societies is not None:
            self.finish_settlement_season(self.societies, atmospheric_oxidant)
        if land_split is not None:
            land_split.finish(self)
        self.demography.update(self, self.year)
        return algal_founding, grazer_founding

    @staticmethod
    def reset_absent_parent(population, has_parent):
        if not has_parent and population.had_parent:
            population.reset_opportunity()
        population.had_parent = has_parent

    def choose_origin(self, population, production, sites, weight):
        self.reset_absent_parent(population, production > 0)
        if population.raw_occupied or production < self.founder_stock or weight <= 0:
            return -1
        population.opportunity_left -= production
        return (
            -1
            if population.opportunity_left > 0
            else self.choose_weighted_site(population, sites, weight)
        )

    @staticmethod
    def choose_weighted_site_within(population, sites, weight):
        pick = population.random.uniform() * weight
        place, within = -1, 0.0
        for i in np.flatnonzero(np.asarray(sites) > 0):
            place, within = int(i), pick
            pick -= sites[i]
            if pick <= 0:
                break
        if place >= 0:
            within = min(within, sites[place])
        population.reset_opportunity()
        return place, within

    def choose_weighted_site(self, population, sites, weight):
        return self.choose_weighted_site_within(population, sites, weight)[0]

    def deposit_founder(self, population, region):
        if region < 0:
            return 0.0
        population.stock[region] += self.founder_stock
        population.births += 1
        self.emit(
            population,
            region,
            "founder",
            "A living parent produced a daughter in suitable water.",
        )
        return self.founder_stock

    @staticmethod
    def grazer_intake(food, demand, encounter_limited):
        if encounter_limited and demand > 0:
            return food * (demand / (food + demand))
        return min(food, demand)

    def feed(self):
        a, g = self.algae.stock, self.grazers.stock
        if self.hunters:
            self.grazer_opening[:] = g
            self.grazer_surplus.fill(0)
        if self.shore is not None:
            self.shore.algal_surplus[:] = 0.0
            self.shore.grazer_surplus[:] = 0.0
        for i in np.flatnonzero((a + g) != 0):
            algae, grazers = a[i], g[i]
            if self.algal_rate[i] <= 0:
                self.algal_loss[i] = self.grazer_loss[i] = (
                    "Water retreated from the region."
                    if self.depth_at(i) <= 0
                    else "No usable sunlit liquid remained for the interval."
                )
                if self.crevices is not None:
                    reserve = self.crevices[i]
                    reserve.habitat_release = reserve.sheltered
                    reserve.mature_sheltered = reserve.new_sheltered = reserve.access = 0.0
                a[i] = g[i] = 0.0
                continue
            grown = min(algae * self.algal_rate[i], self.capacity[i])
            eaten = self.grazer_intake(
                algae, grazers * self.grazer_rate[i], self.encounter_limited_grazing
            )
            growth = self.grazing_yield * eaten
            algal_cost = min(algae - eaten, algae * self.algal_upkeep)
            cost = grazers if eaten == 0 else grazers * self.grazer_upkeep
            closing = grazers + growth - cost
            if self.crevices is not None:
                closing = self.feed_crevice_grazers(i, growth, closing, eaten > 0)
                if eaten == 0:
                    cost = grazers - closing
            if self.hunters:
                self.grazer_surplus[i] = growth - cost
                if self.crevices is not None:
                    self.grazer_surplus[i] -= self.crevices[i].new_sheltered
            if self.shore is not None:
                self.shore.algal_surplus[i] = max(0.0, grown - eaten - algal_cost)
                self.shore.grazer_surplus[i] = max(0.0, growth - cost)
            a[i] = algae + grown - eaten - algal_cost
            g[i] = closing
            self.algae.local_growth[i] = max(
                0.0, self.algae.local_growth[i] + grown - algal_cost - eaten
            )
            self.grazers.local_growth[i] = max(0.0, self.grazers.local_growth[i] + growth - cost)
            if self.hunters:
                self.flower_or_spawn(
                    False,
                    i,
                    self.grazer_surplus[i],
                    self.algal_rate[i] / (0.20 + self.algal_rate[i]),
                    self.grazers,
                )
            if a[i] < self.viable_stock and algae > 0:
                survives = algae + grown - algae * self.algal_upkeep >= self.viable_stock
                self.algal_loss[i] = (
                    "Grazers removed algae faster than local growth replaced them."
                    if eaten > 0 and survives
                    else "Local algal production could no longer cover upkeep."
                )
            if g[i] < self.viable_stock and grazers > 0 and growth < cost:
                self.grazer_loss[i] = (
                    "Grazers had no algal food left in this region."
                    if eaten == 0
                    else "Algal food could no longer cover grazer upkeep."
                )

    def disperse(self, population, hunter=None, shore_species=None):
        if not population.count:
            return
        algae = population is self.algae
        stock = population.stock
        if population is self.grazers and self.crevices is not None:
            stock = np.maximum(
                0.0,
                stock - np.fromiter((c.sheltered for c in self.crevices), float, self.region_count),
            )
        if shore_species is not None:
            suitable = np.asarray(shore_species.suitable)
        elif hunter is not None:
            suitable = hunter.catch_rate * self.grazing_yield > hunter.upkeep
        elif algae:
            suitable = (self.algal_rate > self.algal_upkeep) & (self.capacity >= self.founder_stock)
        else:
            suitable = self.grazer_rate * self.grazing_yield > self.grazer_upkeep
        s, t = self._edge_source, self._edge_target
        flux = (
            (hunter.movement_fraction if hunter is not None else 0.04)
            / self._degree[s]
            * (stock[s] - stock[t])
        )
        accepted = (
            population.established[s]
            & (stock[s] >= self.viable_stock)
            & suitable[t]
            & (flux >= self.viable_stock)
        )
        s, t, flux = s[accepted], t[accepted], flux[accepted]
        if self.earthworks:
            centers = tuple(self.earthworks)
            watched = np.isin(s, centers) | np.isin(t, (*centers, *self.crossing_banks))
            for source, target in zip(s[watched], t[watched], strict=True):
                self.observe_crossing_transfer(population, int(source), int(target))
        movement = population.movement
        movement.fill(0)
        # Interleave the debit and credit for each directed edge in region and neighbor order.
        np.add.at(
            movement,
            np.column_stack((s, t)).ravel(),
            np.column_stack((-flux, flux)).ravel(),
        )
        if hunter is not None and self.observe_wedge_contacts:
            from .tool_types import WedgeContact

            for a, b, m in zip(s, t, flux):
                self.offer_wedge_lesson(hunter, int(a), int(b), WedgeContact.MIGRATION, m)
        causes = (
            shore_species.loss
            if shore_species is not None
            else hunter.loss
            if hunter is not None
            else self.algal_loss
            if algae
            else self.grazer_loss
        )
        low = (population.stock >= self.viable_stock) & (movement < 0)
        population.stock += movement
        for i in np.flatnonzero(low & (population.stock < self.viable_stock)):
            causes[i] = "Net dispersal to neighboring regions left too little biomass here."

    def commit(
        self,
        population,
        causes,
        track_failed_origin=False,
        land_animal=None,
        drought_refuges=(),
        only_region=None,
    ):
        previously_occupied = population.raw_occupied > 0
        stock = population.stock
        # A local arrival or feeding review must not allocate masks for the entire map.
        offset = 0 if only_region is None else only_region
        span = slice(None) if only_region is None else slice(offset, offset + 1)
        biomass = stock[span]
        present = population.present[span]
        active = (biomass > 0) | present
        dead = active & (biomass < self.viable_stock)
        for region in drought_refuges:
            if (only_region is None or region == only_region) and stock[region] > 0:
                dead[region - offset] = False
        new = active & ~dead & ~present
        establishes = (
            active
            & ~dead
            & ~population.established[span]
            & (biomass >= 2 * self.founder_stock)
            & (population.local_growth[span] >= self.founder_stock)
        )
        for local in np.flatnonzero(dead | new | establishes):
            i = local + offset
            if dead[local]:
                stock[i] = population.local_growth[i] = 0.0
                if population is self.grazers and self.crevices is not None:
                    c = self.crevices[i]
                    c.cutoff_loss = c.sheltered
                    c.mature_sheltered = c.new_sheltered = 0.0
                if track_failed_origin:
                    h = 0 if population is self.hunters[0].population else 1
                    if self.foraging is not None:
                        self.foraging.routes[h].forget(i)
                    if self.stone_trial is not None:
                        self.stone_trial.practices[h][i].clear()
                if not population.present[i]:
                    continue
                population.raw_occupied -= 1
                population.present[i] = False
                was_established = population.established[i]
                if was_established:
                    population.count -= 1
                population.established[i] = False
                self.emit(
                    population,
                    int(i),
                    "lost" if was_established else "failed",
                    causes[i],
                    land_animal,
                )
            else:
                if new[local]:
                    population.present[i] = True
                    population.raw_occupied += 1
                if establishes[local]:
                    population.established[i] = population.ever[i] = (
                        population.established_this_origin
                    ) = True
                    population.count += 1
                    if population.established_year < 0:
                        population.established_year = self.year
                    self.emit(
                        population,
                        int(i),
                        "established",
                        "Local feeding and reproduction sustained a population.",
                        land_animal,
                    )
        population.peak_count = max(population.peak_count, population.count)
        if not population.raw_occupied and (
            population.established_this_origin
            or ((track_failed_origin or land_animal is not None) and previously_occupied)
        ):
            population.established_this_origin = False
            population.global_losses += 1
            self.emit(
                population,
                -1,
                "global_loss",
                "The last occupied region lost this population.",
                land_animal,
            )

    def emit(self, population, region, kind, cause, land_animal=None):
        if land_animal is not None:
            if self.land_species_changed:
                event = PlanetsLandEvent(self.year, region, land_animal, kind)
                for observe in self.land_species_changed:
                    observe(event)
            return
        base = (
            population is self.algae
            or population is self.grazers
            or (
                self.shore is not None
                and population in (self.shore.plants.population, self.shore.grazers.population)
            )
        )
        observers = self.changed if base else self.species_changed
        if not observers:
            return
        previous = (
            self.classify(
                max(0.0, self.last_waterline - self.elevation[region]),
                self.last_exposed[self.region_band[region]],
            )
            if region >= 0
            else FoodWebHabitat.LAND
        )
        change = FoodWebEvent(
            self.year,
            region,
            population.group,
            kind,
            cause,
            self.habitat_at(region) if region >= 0 else FoodWebHabitat.LAND,
            previous,
            self.depth_at(region) if region >= 0 else 0.0,
            population.biomass_at(region) if region >= 0 else 0.0,
        )
        if not base:
            h = self.hunters[0] if population is self.hunters[0].population else self.hunters[1]
            change = AquaticSpeciesEvent(
                change, h.species_id, h.parent_id, h.name, h.group, h.trait
            )
        for observe in observers:
            observe(change)
