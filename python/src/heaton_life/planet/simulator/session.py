"""A complete Planets world with detached observations and a portable replay recipe."""

from __future__ import annotations

import gzip
import json
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, BinaryIO

from .. import checkpoints
from ..demography import GROUPS
from ..engine import _config_record, config_from_dict
from ..physics import MAX_AGE, Environment, PlanetConfig, _sample_orbit, _surface_film_km, validate
from ..starters import list_starters
from ..summation import ordered_sum
from .adjustments import (
    CLIMATE_CHANGES,
    GIFT_KINDS,
    InterventionUnavailable,
    PlanetsIntervention,
    PlanetsWaterPreview,
    give_supplies,
    valid_recipient,
    validate_percent,
)
from .conflicts import PlanetsConflictEvent
from .craters import PlanetsImpactCrater
from .crossings import CROSSING_KINDS, PlanetsCrossingPreview, PlanetsCrossingWatch
from .disasters import DISASTER_KINDS, REGIONAL_DISASTERS, PlanetsDisasterReport
from .ecology import PlanetsEcology, PlanetsUnavailableAction, PlayerAction, RecordedCommand
from .exchanges import (
    EXCHANGE_KINDS,
    PlanetsExchangePreview,
    PlanetsExchangeWatch,
    _knows,
    validate_exchange,
)
from .habitat import clamp
from .impact import PlanetsImpactReport, census
from .migration import short_of_drinking_water, short_of_food
from .orbits import (
    PlanetsSatellite,
    PlanetsSatelliteBenefit,
    PlanetsSatelliteEvent,
    PlanetsSatelliteLink,
)
from .population import PlanetsPopulationSnapshot
from .power_outages import PlanetsRecoveryLink
from .settlement_livelihood import farm_outputs, vital_rates
from .societies import PlanetsCivilization, PlanetsCivilizationLevels, PlanetsCivilizationResidents
from .survey import open_survey

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .food_web import PlanetsFoodWeb
    from .impact_web import ImpactPopulation


@dataclass(frozen=True)
class PlanetsGroupSnapshot:
    group: str
    living_species: int
    biomass: float
    individuals: int | None
    intelligent_population: int


@dataclass(frozen=True)
class PlanetsSettlementSnapshot:
    region: int
    species_id: int
    group: str
    current_level: int
    peak_level: int
    inhabitants: int
    power_consumed: float
    standing_works: float
    food_inventory: float = 0.0
    ore_inventory: float = 0.0
    spare_parts: float = 0.0
    can_teach_toolmaking: bool = False
    can_teach_farming: bool = False
    civilization_id: int = 0
    civilization_name: str = ""
    civic_population: tuple[PlanetsCivilizationResidents, ...] = ()
    knowledge_level: int = 0
    planetary_readiness: float = 0.0
    planetary_link_ready: bool = False
    founded_by_migrants: bool = False
    births_per_thousand: float = 0.0
    deaths_per_thousand: float = 0.0
    carrying_capacity: int = 0
    coordinated_links: int = 0
    coordinated_reach: int = 0

    @property
    def food_short(self) -> bool:
        """Whether the current household food reserve is below basic rations."""
        return short_of_food(self.food_inventory)


@dataclass(frozen=True)
class PlanetsSnapshot:
    age_years: int
    bands: int
    sectors: int
    current_level: int
    peak_level: int
    working_digital_links: int
    impact_count: int
    biomass: float
    groups: tuple[PlanetsGroupSnapshot, ...]
    settlements: tuple[PlanetsSettlementSnapshot, ...]
    populations: tuple[PlanetsPopulationSnapshot, ...]
    civilizations: tuple[PlanetsCivilization, ...] = ()
    recovery_links: tuple[PlanetsRecoveryLink, ...] = ()
    civilization_levels: tuple[PlanetsCivilizationLevels, ...] = ()

    @property
    def knowledge_level(self) -> int:
        return max((row.knowledge_level for row in self.civilization_levels), default=0)

    @property
    def animal_population(self) -> int:
        return ordered_sum(p.individuals for p in self.populations)

    @property
    def intelligent_population(self) -> int:
        return ordered_sum(p.individuals for p in self.populations if p.intelligent)

    @property
    def region_count(self) -> int:
        return self.bands * self.sectors


@dataclass(frozen=True)
class PlanetsRegionSnapshot:
    region: int
    habitat: str
    depth_km: float
    groups: tuple[PlanetsGroupSnapshot, ...]
    settlements: tuple[PlanetsSettlementSnapshot, ...]
    populations: tuple[PlanetsPopulationSnapshot, ...]

    @property
    def animal_population(self) -> int:
        return ordered_sum(p.individuals for p in self.populations)

    @property
    def intelligent_population(self) -> int:
        return ordered_sum(p.individuals for p in self.populations if p.intelligent)


def _groups(
    receipt: PlanetsImpactReport, populations: tuple[PlanetsPopulationSnapshot, ...]
) -> tuple[PlanetsGroupSnapshot, ...]:
    rows = []
    for group in GROUPS:
        row = receipt.groups.get(group)
        rows.append(
            PlanetsGroupSnapshot(
                group,
                row.living_species_before if row else 0,
                row.biomass_before if row else 0.0,
                ordered_sum(p.individuals for p in populations if p.group == group)
                if group in GROUPS[6:]
                else None,
                ordered_sum(
                    p.individuals for p in populations if p.group == group and p.intelligent
                ),
            )
        )
    return tuple(rows)


def _settlements(
    web: PlanetsFoodWeb, year: int, region: int | None = None
) -> tuple[PlanetsSettlementSnapshot, ...]:
    totals = farm_outputs(web)
    return tuple(
        PlanetsSettlementSnapshot(
            site.region,
            site.species_id,
            site.group,
            site.current_level,
            site.peak_level,
            (residents := web.demography.inhabitants(web, site)),
            site.industry.power_consumed,
            site.industry.public_works,
            site.household_food,
            site.industry.ore_inventory,
            site.industry.maintenance.spare_parts if site.industry.maintenance else 0.0,
            _knows(site, "toolmaking"),
            _knows(site, "farming"),
            site.civilization_id,
            site.civilization_name,
            site.civic_population_at(residents),
            site.knowledge_at(year) if residents > 0 else 0,
            site.planetary_readiness,
            site.planetary_link_ready,
            site.founded_by_migrants,
            *vital_rates(web, site, residents, totals),
            site.coordinated_links,
            site.coordinated_reach,
        )
        for site in web.societies.settlements
        if region is None or site.region == region
    )


def _integer(value: object, low: int, high: int, name: str) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Invalid Planets {name}")
    return value


class PlanetsSession:
    """A generated or surveyed world with its own initial conditions and random streams."""

    MODEL = "planets-coastal/58"
    ORIGINAL_MODEL = "planets-coastal/58-original-weathering"
    _BEFORE_RECURRING_RECOVERY = "planets-coastal/57"
    _BEFORE_RECURRING_RECOVERY_ORIGINAL = "planets-coastal/57-original-weathering"
    _BEFORE_SATELLITE_AID = "planets-coastal/56"
    _BEFORE_SATELLITE_AID_ORIGINAL = "planets-coastal/56-original-weathering"
    _BEFORE_SPACEFLIGHT = "planets-coastal/55"
    _BEFORE_SPACEFLIGHT_ORIGINAL = "planets-coastal/55-original-weathering"
    _BEFORE_REMOTE_SEATS = "planets-coastal/54"
    _BEFORE_REMOTE_SEATS_ORIGINAL = "planets-coastal/54-original-weathering"
    _BEFORE_SHORE_SMELTING = "planets-coastal/53"
    _BEFORE_SHORE_SMELTING_ORIGINAL = "planets-coastal/53-original-weathering"
    _BEFORE_WATER_ROUTES = "planets-coastal/52"
    _BEFORE_WATER_ROUTES_ORIGINAL = "planets-coastal/52-original-weathering"
    _BEFORE_SHORE_KILNS = "planets-coastal/51"
    _BEFORE_SHORE_KILNS_ORIGINAL = "planets-coastal/51-original-weathering"
    _BEFORE_FORAGE_BALANCE = "planets-coastal/50"
    _BEFORE_FORAGE_BALANCE_ORIGINAL = "planets-coastal/50-original-weathering"
    _BEFORE_LOCAL_REPLANTING = "planets-coastal/49"
    _BEFORE_LOCAL_REPLANTING_ORIGINAL = "planets-coastal/49-original-weathering"
    _BEFORE_FARM_EXPANSION = "planets-coastal/48"
    _BEFORE_FARM_EXPANSION_ORIGINAL = "planets-coastal/48-original-weathering"
    _BEFORE_COORDINATION = "planets-coastal/47"
    _BEFORE_COORDINATION_ORIGINAL = "planets-coastal/47-original-weathering"
    _BEFORE_DEMOGRAPHICS = "planets-coastal/46"
    _BEFORE_DEMOGRAPHICS_ORIGINAL = "planets-coastal/46-original-weathering"
    _BEFORE_SHARED_HARVEST = "planets-coastal/45"
    _BEFORE_SHARED_HARVEST_ORIGINAL = "planets-coastal/45-original-weathering"
    _BEFORE_FORAGE = "planets-coastal/44"
    _BEFORE_FORAGE_ORIGINAL = "planets-coastal/44-original-weathering"
    _BEFORE_RANGE = "planets-coastal/43"
    _BEFORE_RANGE_ORIGINAL = "planets-coastal/43-original-weathering"
    _BEFORE_COLONIZATION = "planets-coastal/42"
    _BEFORE_COLONIZATION_ORIGINAL = "planets-coastal/42-original-weathering"
    _BEFORE_RENEWAL = "planets-coastal/41"
    _BEFORE_RENEWAL_ORIGINAL = "planets-coastal/41-original-weathering"
    _BEFORE_SUCCESSION = "planets-coastal/40"
    _BEFORE_SUCCESSION_ORIGINAL = "planets-coastal/40-original-weathering"
    _BEFORE_UPKEEP = "planets-coastal/39"
    _BEFORE_UPKEEP_ORIGINAL = "planets-coastal/39-original-weathering"
    _BEFORE_PROSPECTING = "planets-coastal/38"
    _BEFORE_PROSPECTING_ORIGINAL = "planets-coastal/38-original-weathering"
    _BEFORE_SCIENCE_INVESTMENT = "planets-coastal/37"
    _BEFORE_SCIENCE_INVESTMENT_ORIGINAL = "planets-coastal/37-original-weathering"
    _BEFORE_RECEIPTS = "planets-coastal/36"
    _BEFORE_RECEIPTS_ORIGINAL = "planets-coastal/36-original-weathering"
    _BEFORE_KNOWLEDGE = "planets-coastal/35"
    _BEFORE_WORKSHOP_TIMING = "planets-coastal/34"
    _BEFORE_KNOWLEDGE_ORIGINAL = "planets-coastal/35-original-weathering"
    _BEFORE_WORKSHOP_TIMING_ORIGINAL = "planets-coastal/34-original-weathering"
    _BEFORE_SCIENTIFIC_EXCHANGE = "planets-coastal/33"
    _BEFORE_SCIENTIFIC_EXCHANGE_ORIGINAL = "planets-coastal/33-original-weathering"
    _BEFORE_EDUCATION = "planets-coastal/32"
    _BEFORE_EDUCATION_ORIGINAL = "planets-coastal/32-original-weathering"
    _BEFORE_CIVILIZATION_CLOCK = "planets-coastal/31"
    _BEFORE_CIVILIZATION_CLOCK_ORIGINAL = "planets-coastal/31-original-weathering"
    _BEFORE_PLANT_DISPERSAL = "planets-coastal/30"
    _BEFORE_PLANT_DISPERSAL_ORIGINAL = "planets-coastal/30-original-weathering"
    _BEFORE_SURVEY_HABITATS = "planets-coastal/29"
    _BEFORE_SURVEY_HABITATS_ORIGINAL = "planets-coastal/29-original-weathering"
    _BEFORE_DETERMINISTIC_MATH = "planets-coastal/28"
    _BEFORE_DETERMINISTIC_MATH_ORIGINAL = "planets-coastal/28-original-weathering"
    _BEFORE_REGIONAL_BUDGETS = "planets-coastal/27"
    _BEFORE_REGIONAL_BUDGETS_ORIGINAL = "planets-coastal/27-original-weathering"
    _BEFORE_PLANT_RECOVERY = "planets-coastal/26"
    _BEFORE_PLANT_RECOVERY_ORIGINAL = "planets-coastal/26-original-weathering"
    _BEFORE_SOLAR_REPAIR = "planets-coastal/25"
    _BEFORE_SOLAR_REPAIR_ORIGINAL = "planets-coastal/25-original-weathering"
    _BEFORE_NEIGHBOR_RECHECK = "planets-coastal/24"
    _BEFORE_NEIGHBOR_RECHECK_ORIGINAL = "planets-coastal/24-original-weathering"
    _BEFORE_TERMINAL_RESERVE = "planets-coastal/23"
    _BEFORE_TERMINAL_RESERVE_ORIGINAL = "planets-coastal/23-original-weathering"
    _BEFORE_LONGER_CONTACT_TRADE = "planets-coastal/22"
    _BEFORE_LONGER_CONTACT_TRADE_ORIGINAL = "planets-coastal/22-original-weathering"
    _BEFORE_CONTACT_PRODUCTION = "planets-coastal/21"
    _BEFORE_CONTACT_PRODUCTION_ORIGINAL = "planets-coastal/21-original-weathering"
    _BEFORE_GRID_RECOVERY = "planets-coastal/20"
    _BEFORE_GRID_RECOVERY_ORIGINAL = "planets-coastal/20-original-weathering"
    _PREVIOUS_CALDERA = "planets-coastal/19"
    _PREVIOUS_ORIGINAL_CALDERA = "planets-coastal/19-original-weathering"
    _PREVIOUS_UNEVEN_RIM = "planets-coastal/18"
    _PREVIOUS_ORIGINAL_UNEVEN_RIM = "planets-coastal/18-original-weathering"
    _PREVIOUS_CRATER = "planets-coastal/17"
    _PREVIOUS_ORIGINAL_CRATER = "planets-coastal/17-original-weathering"
    _PREVIOUS_TERRITORY = "planets-coastal/16"
    _PREVIOUS_ORIGINAL_TERRITORY = "planets-coastal/16-original-weathering"
    _PREVIOUS_CONFLICT = "planets-coastal/15"
    _PREVIOUS_ORIGINAL_CONFLICT = "planets-coastal/15-original-weathering"
    _PREVIOUS_RESERVES = "planets-coastal/14"
    _PREVIOUS_ORIGINAL_RESERVES = "planets-coastal/14-original-weathering"
    _PREVIOUS_STANDING = "planets-coastal/13"
    _PREVIOUS_ORIGINAL_STANDING = "planets-coastal/13-original-weathering"
    _PREVIOUS_OUTSIDE = "planets-coastal/12"
    _PREVIOUS_ORIGINAL_OUTSIDE = "planets-coastal/12-original-weathering"
    _PREVIOUS_REQUESTS = "planets-coastal/11"
    _PREVIOUS_ORIGINAL_REQUESTS = "planets-coastal/11-original-weathering"
    _PREVIOUS_DISPUTES = "planets-coastal/10"
    _PREVIOUS_ORIGINAL_DISPUTES = "planets-coastal/10-original-weathering"
    _PREVIOUS_MIGRATION = "planets-coastal/9"
    _PREVIOUS_ORIGINAL_MIGRATION = "planets-coastal/9-original-weathering"
    _PREVIOUS_DISTANT_FOOD = "planets-coastal/8"
    _PREVIOUS_ORIGINAL_DISTANT_FOOD = "planets-coastal/8-original-weathering"
    _PREVIOUS_DRINKING = "planets-coastal/7"
    _PREVIOUS_ORIGINAL_DRINKING = "planets-coastal/7-original-weathering"
    _PREVIOUS_CIVIL_WATER = "planets-coastal/6"
    _PREVIOUS_ORIGINAL_CIVIL_WATER = "planets-coastal/6-original-weathering"
    _PREVIOUS_DROUGHT = "planets-coastal/5"
    _PREVIOUS_ORIGINAL_DROUGHT = "planets-coastal/5-original-weathering"
    _PREVIOUS_RELIEF = "planets-coastal/4"
    _PREVIOUS_ORIGINAL_RELIEF = "planets-coastal/4-original-weathering"
    _PREVIOUS_CENSUS = "planets-coastal/3"
    _PREVIOUS_ORIGINAL_CENSUS = "planets-coastal/3-original-weathering"
    _UNAVAILABLE = "Recipient or intervention unavailable under updated rules."
    _PREVIOUS_MODEL = "planets-coastal/2"
    _PREVIOUS_ORIGINAL_MODEL = "planets-coastal/1"
    MAX_REPLAY_BYTES = checkpoints.MAX_REPLAY_BYTES
    MAX_REPLAY_DEPTH = checkpoints.MAX_REPLAY_DEPTH
    SAVE_FORMAT = "heaton-planets-replay/1"
    ACTION_SAVE_FORMAT = "heaton-planets-replay/2"
    CONFIGURED_SAVE_FORMAT = "heaton-planets-replay/3"
    INTERVENTION_SAVE_FORMAT = "heaton-planets-replay/4"

    def __init__(
        self, config: PlanetConfig, seed: int, *, model: str = MODEL, _starter_id: str | None = ""
    ) -> None:
        from .food_web import PlanetsFoodWeb

        _integer(seed, -(2**31), 2**31 - 1, "seed")
        validate(config)
        self._config = deepcopy(config)
        self._seed = seed
        self._starter_id = _starter_id
        self.upgraded_from_model: str | None = None
        if model not in (self.MODEL, self.ORIGINAL_MODEL):
            raise ValueError("Unsupported Planets model")
        self._model = model
        self._web = PlanetsFoodWeb.with_coastal_communities(self._config, seed)
        self._world = PlanetsEcology(
            self._config,
            seed,
            food_web=self._web,
            microbes=True,
            legacy_carbon=model == self.ORIGINAL_MODEL,
        )

        if self._config.opening is not None:
            open_survey(self._world, self._config)

    @property
    def initial_conditions(self) -> PlanetConfig:
        """Return a detached copy of the terrain, opening survey and planetary inputs."""
        return deepcopy(self._config)

    @property
    def opening_year(self) -> int:
        return self._config.opening.age_years if self._config.opening else 0

    @classmethod
    def create(cls, config: PlanetConfig | str, seed: int, *, model: str = MODEL) -> PlanetsSession:
        if isinstance(config, str):
            for starter in list_starters():
                if starter.id == config:
                    return cls(starter.config, seed, model=model, _starter_id=starter.id)
            raise ValueError(f"Unknown planet starter {config!r}")
        return cls(config, seed, model=model)

    @property
    def world(self) -> PlanetsEcology:
        return self._world

    @property
    def age_years(self) -> int:
        return self.world.age_years

    @property
    def seed(self) -> int:
        return self._seed

    @property
    def starter_id(self) -> str | None:
        """Return the catalog ID, an empty string for custom worlds, or None for older saves."""
        return self._starter_id

    @property
    def replay_model(self) -> str:
        return self._model

    def restart_from_formation(self) -> PlanetsSession:
        """Start over with the same rules, seed and initial conditions, before any interventions."""
        return type(self)(self._config, self.seed, model=self._model, _starter_id=self._starter_id)

    def advance_to(self, age_years: int) -> None:
        """Advance in years from formation, preserving the order of seasonal updates."""
        self.world.advance_to(age_years)

    def advance_to_next_war(self, age_years: int) -> PlanetsConflictEvent | None:
        """Stop on the exact year of a new war, returning its declaration or nuclear escalation."""
        return self.world.advance_to_next_war(age_years)

    def trigger_asteroid_impact(self, region: int = -1) -> PlanetsImpactReport:
        _integer(region, -1, self._web.region_count - 1, "impact region")
        return self.world.trigger_asteroid_impact(region)

    def trigger_disaster(
        self, kind: str, region: int = -1, setting: int = 0
    ) -> PlanetsDisasterReport:
        _integer(region, -1, self._web.region_count - 1, "disaster region")
        return self.world.trigger_disaster(kind, region, setting)

    @property
    def sunlight_multiplier(self) -> float:
        return self.world.sunlight_multiplier

    @property
    def surface_water_inventory(self) -> float:
        return self.world.surface_water_inventory

    def adjust_sunlight(self, percent: int, duration_years: int = 0) -> PlanetsIntervention:
        """Change incoming stellar light. A timed change returns to the last permanent setting."""
        return self.world.adjust_sunlight(percent, duration_years)

    def preview_water(self, percent: int) -> PlanetsWaterPreview:
        """Return hypothetical inventory, sea level, and flooded cell counts at this age."""
        before = self.world.surface_water_inventory
        after = self.world.water_target(percent)
        web = self._web
        level = web.terrain.waterline(after)
        flooded = (web.elevation >= web.waterline) & (web.elevation < level)
        exposed = (web.elevation < web.waterline) & (web.elevation >= level)
        return PlanetsWaterPreview(
            before, after, web.waterline, level, int(flooded.sum()), int(exposed.sum())
        )

    def adjust_water(self, percent: int) -> PlanetsIntervention:
        """Change the planet's present water and immediately update its sea level."""
        return self.world.adjust_water(percent)

    def set_water_relief(self, region: int, accept: bool) -> PlanetsIntervention:
        """Accept or decline the civilization's emergency drinking-water deliveries to a region."""
        _integer(region, 0, self._web.region_count - 1, "region")
        if type(accept) is not bool:
            raise ValueError("Expected a boolean water relief policy")
        civil = self.world.exchanges.civil_water
        previous = region not in civil.declined_regions
        if accept:
            civil.declined_regions.discard(region)
        else:
            civil.declined_regions.add(region)
        if previous != accept and civil.links:
            self.world.exchanges.refresh_water(self.world, self.age_years)
        if previous != accept:
            self.world._reserves.sync(self.world, self.age_years)
        action = PlanetsIntervention(
            self.age_years,
            "set_water_relief",
            region,
            100 if accept else 0,
            None,
            float(previous),
            float(accept),
        )
        self.world.action_history.append(action)
        return action

    def preview_crossing(self, kind: str, region: int) -> PlanetsCrossingPreview:
        """Preview two opposite banks and the coastline at conserved water volume."""
        return self._web.preview_crossing(kind, region, self.surface_water_inventory)

    def find_crossing(self, kind: str, near_region: int) -> int:
        """Return the nearest feasible crossing by grid distance, or -1."""
        return self._web.find_crossing(kind, near_region, self.surface_water_inventory)

    def apply_crossing(self, kind: str, region: int) -> PlanetsIntervention:
        """Apply a player-built land bridge or sea channel and begin watching both banks."""
        preview = self.preview_crossing(kind, region)
        self._web.build_crossing(preview, self.age_years)
        self.world.livelihood.reset(self.age_years)
        self.world._schedule_census()
        action = PlanetsIntervention(
            self.age_years,
            kind,
            region,
            0,
            None,
            preview.elevation_before_km,
            preview.elevation_after_km,
        )
        self.world.action_history.append(action)
        return action

    def teaching_skills(self, species_id: int, region: int) -> tuple[str, ...]:
        """Return skills practiced by local teachers in this inhabited settlement."""
        return self.world.exchanges.teaching_skills(self.world, species_id, region)

    def preview_exchange(
        self,
        kind: str,
        source_region: int,
        target_region: int,
        source_species: int = 0,
        target_species: int = 0,
        option: str = "",
        percent: int = 0,
    ) -> PlanetsExchangePreview:
        """Check eligibility for a teaching visit, trade route, or local water diversion."""
        return self.world.exchanges.preview(
            self.world,
            kind,
            source_region,
            target_region,
            source_species,
            target_species,
            option,
            percent,
        )

    def apply_exchange(
        self,
        kind: str,
        source_region: int,
        target_region: int,
        source_species: int = 0,
        target_species: int = 0,
        option: str = "",
        percent: int = 0,
    ) -> PlanetsIntervention:
        """Apply an exchange to the specified regions and keep its replayable command."""
        return self.world.exchanges.apply(
            self.world,
            kind,
            source_region,
            target_region,
            source_species,
            target_species,
            option,
            percent,
        )

    @property
    def exchanges(self) -> tuple[PlanetsExchangeWatch, ...]:
        """Current detached observations in command order."""
        return self.world.exchanges.observe(self.world)

    @property
    def craters(self) -> tuple[PlanetsImpactCrater, ...]:
        """Impact basins and volcanic calderas on the current crust, in chronological order."""
        return tuple(self._web.crater_terrain.craters)

    def crater_mean_relief_km(self, region: int) -> float:
        """Area-averaged impact and caldera relief already included in the region's elevation."""
        _integer(region, 0, self._web.region_count - 1, "region")
        return self._web.crater_terrain.regional_means.get(region, 0.0)

    def natural_elevation_km(self, region: int) -> float:
        """Measure the current natural terrain beneath any earthwork in this region."""
        _integer(region, 0, self._web.region_count - 1, "region")
        work = self._web.earthworks.get(region)
        return float(self._web.elevation[region]) if work is None else work.natural_height

    @property
    def crossings(self) -> tuple[PlanetsCrossingWatch, ...]:
        """Detached histories of species transfers and local establishment after an earthwork."""
        return tuple(watch.observe() for watch in self._web.crossing_history)

    def give_settlement_supplies(
        self,
        species_id: int,
        region: int,
        resource: str,
        percent: int,
        recipient_name: str | None = None,
    ) -> PlanetsIntervention:
        """Deliver an addition measured as a percentage of the settlement's storage capacity."""
        receipt = give_supplies(
            self.world, species_id, region, "gift_" + resource, percent, recipient_name
        )
        self.world.action_history.append(receipt)
        self.world._schedule_census()
        return receipt

    def replay_to(self, year: int, *, include_actions_at_year: bool = True) -> PlanetsSession:
        """Reconstruct an earlier age, optionally stopping before actions submitted at that age."""
        _integer(year, self.opening_year, self.age_years, "rewind year")
        fresh = self.restart_from_formation()
        fresh._apply_history(self.world.action_history, year, include_actions_at_year)
        return fresh

    def _apply_history(
        self, actions: list[PlayerAction], through: int, include_end: bool, *, migrate: bool = False
    ) -> None:
        for action in actions:
            year, kind, region = action[:3]
            if year > through or (year == through and not include_end):
                break
            self.advance_to(year)
            if isinstance(action, PlanetsUnavailableAction):
                self.world.action_history.append(action)
                continue
            try:
                self._replay_action(action)
            except InterventionUnavailable:
                if not migrate:
                    raise
                self.world.action_history.append(
                    PlanetsUnavailableAction(year, kind, region, action, self._UNAVAILABLE)
                )
        self.advance_to(through)

    def _replay_action(self, action: RecordedCommand) -> None:
        _, kind, region = action[:3]
        if isinstance(action, PlanetsIntervention):
            if kind == "adjust_sunlight":
                self.adjust_sunlight(action.percent, action.duration_years)
            elif kind == "adjust_water":
                self.adjust_water(action.percent)
            elif kind == "set_water_relief":
                self.set_water_relief(region, action.percent == 100)
            elif kind in EXCHANGE_KINDS:
                self.apply_exchange(
                    kind,
                    region,
                    action.target_region,
                    action.species_id or 0,
                    action.target_species_id or 0,
                    action.option,
                    action.percent,
                )
            elif kind in CROSSING_KINDS:
                self.apply_crossing(kind, region)
            else:
                self.give_settlement_supplies(
                    action.species_id,
                    region,
                    kind.removeprefix("gift_"),
                    action.percent,
                    action.recipient_name,
                )
        elif kind == "chicxulub_impact":
            self.trigger_asteroid_impact(region)
        else:
            self.trigger_disaster(kind, region, action[3] if len(action) == 4 else 0)

    @property
    def satellites(self) -> tuple[PlanetsSatellite, ...]:
        """Operating and silent spacecraft currently in orbit."""
        return self._web.societies.spaceflight.satellites

    @property
    def satellite_links(self) -> tuple[PlanetsSatelliteLink, ...]:
        """Current two-way orbital inventory messages between ground stations."""
        culture = self._web.societies
        return culture.spaceflight.links(self.age_years, culture.settlements)

    @property
    def satellite_benefits(self) -> tuple[PlanetsSatelliteBenefit, ...]:
        """Completed satellite-assisted actions by civilization and kind."""
        return self._web.societies.spaceflight.benefits

    @property
    def satellite_history(self) -> tuple[PlanetsSatelliteEvent, ...]:
        """First and latest milestones in the planet's orbital history."""
        return self._web.societies.spaceflight.history

    def snapshot(self) -> PlanetsSnapshot:
        """Capture the current clock, groups, populated settlements and technology."""
        receipt = PlanetsImpactReport()
        census(self.world, receipt, False)
        web = self._web
        web.demography.count_species(receipt)
        populations = web.demography.populations()
        settlements = _settlements(web, self.age_years)
        levels = web.societies.observe_levels(settlements)
        return PlanetsSnapshot(
            self.age_years,
            web.region_count // web.sectors,
            web.sectors,
            max((row.current_level for row in levels), default=0),
            web.societies.peak_level,
            receipt.working_links_before,
            len(self.world.impacts.history),
            receipt.biomass_before,
            _groups(receipt, populations),
            settlements,
            populations,
            web.societies.civilizations,
            self.world.disasters.recovery_links(),
            levels,
        )

    def observe_surface(self) -> Environment:
        """Capture the current terrain, water, and climate in each equal-area region."""
        web, config = self._web, self._config
        habitat, impacts = self.world.habitat, self.world.impacts
        period, moons, tide = _sample_orbit(config, self.age_years)
        disasters = self.world.disasters
        cooling = impacts.cooling(self.age_years) + disasters.cooling(self.age_years)
        flux = habitat.flux * (1 + web.brightening * habitat.sampled_tick)
        transmission = (
            flux
            * self.world.sunlight_multiplier
            * impacts.transmission(self.age_years)
            * disasters.transmission(self.age_years)
        )
        temperatures = [
            habitat.sample_temperature
            + habitat.temperature_offsets[band]
            + (
                habitat.measured_terrain_temperature[i]
                if habitat.measured_terrain_temperature is not None
                else 0
            )
            - cooling
            for i, band in enumerate(web.region_band)
        ]
        depths = [float(web.depth_at(i)) for i in range(web.region_count)]
        water_delta = self.world.exchanges.water_deltas(self.world, self.age_years)
        return Environment(
            temperature_k=temperatures,
            wet=[
                habitat.band_habitat[b]
                * habitat.band_surface_share[b]
                * disasters.wetness(i, self.age_years)
                + water_delta.get(i, 0.0)
                for i, b in enumerate(web.region_band)
            ],
            light=(web.light * transmission).tolist(),
            mixing=[1 + (d / (0.02 + d)) * tide / (1 + tide) for d in depths],
            elevation_km=web.elevation.tolist(),
            water_depth_km=depths,
            ice_fraction=[clamp((273.15 - t) / 22) for t in temperatures],
            vapor_fraction=[
                clamp((t - habitat.sample_boiling_point + 5) / 5) for t in temperatures
            ],
            planet_period_days=period,
            moons=moons,
            land_water_film_km=_surface_film_km(habitat.surface_water_inventory),
        )

    def is_drinking_water_short(self, region: int) -> bool:
        """Whether regional drinking water falls short of basic needs after diversions."""
        _integer(region, 0, self._web.region_count - 1, "region")
        return short_of_drinking_water(self.world._available_freshwater(region, self.age_years))

    def inspect_region(self, region: int) -> PlanetsRegionSnapshot:
        """Capture populations resolved to this simulation cell, its habitat and settlements."""
        web = self._web
        _integer(region, 0, web.region_count - 1, "region")
        return self._inspect_region(
            region, web.impact_populations(), _settlements(web, self.age_years, region)
        )

    def inspect_regions(self) -> tuple[PlanetsRegionSnapshot, ...]:
        """Capture all regional observations at the current age in grid order."""
        web = self._web
        bodies = tuple(web.impact_populations())
        by_region: dict[int, list[PlanetsSettlementSnapshot]] = {}
        for site in _settlements(web, self.age_years):
            by_region.setdefault(site.region, []).append(site)
        return tuple(
            self._inspect_region(region, bodies, tuple(by_region.get(region, ())))
            for region in range(web.region_count)
        )

    def _inspect_region(
        self,
        region: int,
        bodies: Iterable[ImpactPopulation],
        sites: tuple[PlanetsSettlementSnapshot, ...],
    ) -> PlanetsRegionSnapshot:
        web = self._web
        receipt = PlanetsImpactReport()
        for body in bodies:
            receipt.observe(body.group, body.population.biomass_at(region), False)
        web.demography.count_species(receipt, region)
        populations = web.demography.populations(region)
        return PlanetsRegionSnapshot(
            region,
            web.habitat_at(region),
            web.depth_at(region),
            _groups(receipt, populations),
            sites,
            populations,
        )

    def save(self, destination: BinaryIO | Path | str) -> None:
        """Save the starting conditions, clock and ordered interventions as portable UTF-8 JSON."""
        actions = self.world.action_history
        named = any(
            action[1] != "chicxulub_impact" or isinstance(action, PlanetsUnavailableAction)
            for action in actions
        )
        save_format = self.ACTION_SAVE_FORMAT if named else self.SAVE_FORMAT
        if any(
            isinstance(action, (PlanetsIntervention, PlanetsUnavailableAction))
            for action in actions
        ):
            save_format = self.INTERVENTION_SAVE_FORMAT
        elif any(len(action) == 4 for action in actions):
            save_format = self.CONFIGURED_SAVE_FORMAT
        recipe = {
            "format": save_format,
            "model": self._model,
            "config": _config_record(self._config),
            "seed": self.seed,
            "age_years": self.age_years,
        }
        if named:
            entries = []
            for action in actions:
                year, kind, region = action[:3]
                entry = {"year": year, "region": region, "kind": kind}
                if isinstance(action, PlanetsUnavailableAction):
                    entry["unavailable"] = action.unavailable_reason
                    action = action.original
                if isinstance(action, PlanetsIntervention):
                    if kind in EXCHANGE_KINDS:
                        entry["target_region"] = action.target_region
                        if action.option:
                            entry["option"] = action.option
                        if action.target_species_id is not None:
                            entry["target_species_id"] = action.target_species_id
                    if kind not in CROSSING_KINDS + EXCHANGE_KINDS or kind == "divert_freshwater":
                        entry["percent"] = action.percent
                    if action.species_id is not None:
                        entry["species_id"] = action.species_id
                    if action.duration_years:
                        entry["duration_years"] = action.duration_years
                    if action.recipient_name is not None:
                        entry["recipient_name"] = action.recipient_name
                elif len(action) == 4:
                    entry["setting"] = action[3]
                entries.append(entry)
            recipe["actions"] = entries
        else:
            recipe["impacts"] = [{"year": a[0], "region": a[2]} for a in actions]
        if self._starter_id is not None:
            recipe["starter_id"] = self._starter_id
        data = json.dumps(
            recipe, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode()
        if len(data) > self.MAX_REPLAY_BYTES:
            raise ValueError(checkpoints._REPLAY_TOO_LARGE)
        if isinstance(destination, (Path, str)):
            target = Path(destination)
            if target.suffix.lower() == ".gz":
                data = gzip.compress(data, mtime=0)
            staging: Path | None = None
            try:
                with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
                    staging = Path(stream.name)
                    stream.write(data)
                staging.replace(target)
            finally:
                if staging is not None:
                    staging.unlink(missing_ok=True)
        else:
            destination.write(data)

    @classmethod
    def load(cls, source: BinaryIO | Path | str) -> PlanetsSession:
        """Reconstruct a session by replaying its seed and interventions to the saved age."""
        if isinstance(source, (Path, str)):
            with Path(source).open("rb") as stream:
                data = checkpoints._read_replay(stream)
        else:
            data = checkpoints._read_replay(source)
        return cls._from_recipe(checkpoints._replay_record(data))

    @classmethod
    def _from_recipe(cls, record: object) -> PlanetsSession:
        if isinstance(record, dict) and "schema" in record and "format" not in record:
            raise ValueError("Archived research checkpoint. Open it with the research command.")
        adjusted = isinstance(record, dict) and record.get("format") == cls.INTERVENTION_SAVE_FORMAT
        configured = adjusted or (
            isinstance(record, dict) and record.get("format") == cls.CONFIGURED_SAVE_FORMAT
        )
        named = configured or (
            isinstance(record, dict) and record.get("format") == cls.ACTION_SAVE_FORMAT
        )
        entries = "actions" if named else "impacts"
        if not isinstance(record, dict) or record.keys() - {"starter_id"} != {
            "format",
            "model",
            "config",
            "seed",
            "age_years",
            entries,
        }:
            raise ValueError("Invalid Planets replay fields")
        starter_id = record.get("starter_id")
        if "starter_id" in record and not isinstance(starter_id, str):
            raise ValueError("Invalid Planets starter_id")
        source_model = record["model"]
        current_models = (cls.MODEL, cls.ORIGINAL_MODEL)
        previous_models = (
            cls._BEFORE_RECURRING_RECOVERY,
            cls._BEFORE_RECURRING_RECOVERY_ORIGINAL,
            cls._BEFORE_SATELLITE_AID,
            cls._BEFORE_SATELLITE_AID_ORIGINAL,
            cls._BEFORE_SPACEFLIGHT,
            cls._BEFORE_SPACEFLIGHT_ORIGINAL,
            cls._BEFORE_REMOTE_SEATS,
            cls._BEFORE_REMOTE_SEATS_ORIGINAL,
            cls._BEFORE_SHORE_SMELTING,
            cls._BEFORE_SHORE_SMELTING_ORIGINAL,
            cls._BEFORE_WATER_ROUTES,
            cls._BEFORE_WATER_ROUTES_ORIGINAL,
            cls._BEFORE_SHORE_KILNS,
            cls._BEFORE_SHORE_KILNS_ORIGINAL,
            cls._BEFORE_FORAGE_BALANCE,
            cls._BEFORE_FORAGE_BALANCE_ORIGINAL,
            cls._BEFORE_LOCAL_REPLANTING,
            cls._BEFORE_LOCAL_REPLANTING_ORIGINAL,
            cls._BEFORE_FARM_EXPANSION,
            cls._BEFORE_FARM_EXPANSION_ORIGINAL,
            cls._BEFORE_COORDINATION,
            cls._BEFORE_COORDINATION_ORIGINAL,
            cls._BEFORE_DEMOGRAPHICS,
            cls._BEFORE_DEMOGRAPHICS_ORIGINAL,
            cls._BEFORE_SHARED_HARVEST,
            cls._BEFORE_SHARED_HARVEST_ORIGINAL,
            cls._BEFORE_FORAGE,
            cls._BEFORE_FORAGE_ORIGINAL,
            cls._BEFORE_RANGE,
            cls._BEFORE_RANGE_ORIGINAL,
            cls._BEFORE_COLONIZATION,
            cls._BEFORE_COLONIZATION_ORIGINAL,
            cls._BEFORE_RENEWAL,
            cls._BEFORE_RENEWAL_ORIGINAL,
            cls._BEFORE_SUCCESSION,
            cls._BEFORE_SUCCESSION_ORIGINAL,
            cls._BEFORE_UPKEEP,
            cls._BEFORE_UPKEEP_ORIGINAL,
            cls._BEFORE_PROSPECTING,
            cls._BEFORE_PROSPECTING_ORIGINAL,
            cls._BEFORE_SCIENCE_INVESTMENT,
            cls._BEFORE_SCIENCE_INVESTMENT_ORIGINAL,
            cls._BEFORE_RECEIPTS,
            cls._BEFORE_RECEIPTS_ORIGINAL,
            cls._BEFORE_KNOWLEDGE,
            cls._BEFORE_WORKSHOP_TIMING,
            cls._BEFORE_KNOWLEDGE_ORIGINAL,
            cls._BEFORE_WORKSHOP_TIMING_ORIGINAL,
            cls._BEFORE_SCIENTIFIC_EXCHANGE,
            cls._BEFORE_SCIENTIFIC_EXCHANGE_ORIGINAL,
            cls._BEFORE_EDUCATION,
            cls._BEFORE_EDUCATION_ORIGINAL,
            cls._BEFORE_CIVILIZATION_CLOCK,
            cls._BEFORE_CIVILIZATION_CLOCK_ORIGINAL,
            cls._BEFORE_PLANT_DISPERSAL,
            cls._BEFORE_PLANT_DISPERSAL_ORIGINAL,
            cls._BEFORE_SURVEY_HABITATS,
            cls._BEFORE_SURVEY_HABITATS_ORIGINAL,
            cls._BEFORE_DETERMINISTIC_MATH,
            cls._BEFORE_DETERMINISTIC_MATH_ORIGINAL,
            cls._BEFORE_REGIONAL_BUDGETS,
            cls._BEFORE_REGIONAL_BUDGETS_ORIGINAL,
            cls._BEFORE_PLANT_RECOVERY,
            cls._BEFORE_PLANT_RECOVERY_ORIGINAL,
            cls._BEFORE_SOLAR_REPAIR,
            cls._BEFORE_SOLAR_REPAIR_ORIGINAL,
            cls._BEFORE_NEIGHBOR_RECHECK,
            cls._BEFORE_NEIGHBOR_RECHECK_ORIGINAL,
            cls._BEFORE_TERMINAL_RESERVE,
            cls._BEFORE_TERMINAL_RESERVE_ORIGINAL,
            cls._BEFORE_LONGER_CONTACT_TRADE,
            cls._BEFORE_LONGER_CONTACT_TRADE_ORIGINAL,
            cls._BEFORE_CONTACT_PRODUCTION,
            cls._BEFORE_CONTACT_PRODUCTION_ORIGINAL,
            cls._BEFORE_GRID_RECOVERY,
            cls._BEFORE_GRID_RECOVERY_ORIGINAL,
            cls._PREVIOUS_CALDERA,
            cls._PREVIOUS_ORIGINAL_CALDERA,
            cls._PREVIOUS_UNEVEN_RIM,
            cls._PREVIOUS_ORIGINAL_UNEVEN_RIM,
            cls._PREVIOUS_CRATER,
            cls._PREVIOUS_ORIGINAL_CRATER,
            cls._PREVIOUS_TERRITORY,
            cls._PREVIOUS_ORIGINAL_TERRITORY,
            cls._PREVIOUS_CONFLICT,
            cls._PREVIOUS_ORIGINAL_CONFLICT,
            cls._PREVIOUS_RESERVES,
            cls._PREVIOUS_ORIGINAL_RESERVES,
            cls._PREVIOUS_STANDING,
            cls._PREVIOUS_ORIGINAL_STANDING,
            cls._PREVIOUS_OUTSIDE,
            cls._PREVIOUS_ORIGINAL_OUTSIDE,
            cls._PREVIOUS_REQUESTS,
            cls._PREVIOUS_ORIGINAL_REQUESTS,
            cls._PREVIOUS_DISPUTES,
            cls._PREVIOUS_ORIGINAL_DISPUTES,
            cls._PREVIOUS_MIGRATION,
            cls._PREVIOUS_ORIGINAL_MIGRATION,
            cls._PREVIOUS_DISTANT_FOOD,
            cls._PREVIOUS_ORIGINAL_DISTANT_FOOD,
            cls._PREVIOUS_DRINKING,
            cls._PREVIOUS_ORIGINAL_DRINKING,
            cls._PREVIOUS_CIVIL_WATER,
            cls._PREVIOUS_ORIGINAL_CIVIL_WATER,
            cls._PREVIOUS_DROUGHT,
            cls._PREVIOUS_ORIGINAL_DROUGHT,
            cls._PREVIOUS_RELIEF,
            cls._PREVIOUS_ORIGINAL_RELIEF,
        )
        census_models = (cls._PREVIOUS_CENSUS, cls._PREVIOUS_ORIGINAL_CENSUS)
        modern_formats = (
            cls.SAVE_FORMAT,
            cls.ACTION_SAVE_FORMAT,
            cls.CONFIGURED_SAVE_FORMAT,
            cls.INTERVENTION_SAVE_FORMAT,
        )
        if not (
            (
                record["format"] in modern_formats
                and source_model in current_models + previous_models + census_models
            )
            or (
                record["format"] == cls.SAVE_FORMAT
                and source_model in (cls._PREVIOUS_MODEL, cls._PREVIOUS_ORIGINAL_MODEL)
            )
            or (record["format"], source_model)
            == ("heaton-formation-replay/1", "formation-coastal/1")
        ):
            raise ValueError("Unsupported Planets replay format or model")
        age = _integer(record["age_years"], 0, MAX_AGE, "replay age")
        seed = _integer(record["seed"], -(2**31), 2**31 - 1, "seed")
        if not isinstance(record["config"], dict) or not isinstance(record[entries], list):
            raise ValueError("Invalid Planets replay conditions or impacts")  # noqa: TRY004 - invalid wire data
        config = config_from_dict(record["config"])
        previous = config.opening.age_years if config.opening else 0
        if age < previous:
            raise ValueError("A replay cannot precede its opening survey.")
        actions: list[PlayerAction] = []
        fields = {"year", "region", "kind"} if named else {"year", "region"}
        for item in record[entries]:
            if not isinstance(item, dict):
                raise ValueError("Invalid Planets intervention record")  # noqa: TRY004 - invalid wire data
            unavailable = "unavailable" in item
            if unavailable:
                if (
                    not adjusted
                    or item.get("kind", "chicxulub_impact") == "chicxulub_impact"
                    or source_model not in current_models + previous_models
                    or item["unavailable"] != cls._UNAVAILABLE
                ):
                    raise ValueError("Invalid unavailable intervention")
                item = {key: value for key, value in item.items() if key != "unavailable"}
            kind = item.get("kind", "chicxulub_impact")
            if adjusted and kind in EXCHANGE_KINDS:
                water = kind == "divert_freshwater"
                expected = (
                    {"target_region", "percent"}
                    if water
                    else {"target_region", "option", "species_id", "target_species_id"}
                )
                if set(item) != fields | expected:
                    raise ValueError("Invalid exchange fields")
                previous = _integer(item["year"], previous, age, "intervention date")
                source, target = item["region"], item["target_region"]
                species, peer = item.get("species_id", 0), item.get("target_species_id", 0)
                option, percent = item.get("option", ""), item.get("percent", 0)
                validate_exchange(
                    kind,
                    source,
                    target,
                    species,
                    peer,
                    option,
                    percent,
                    config.bands * config.sectors,
                )
                command = PlanetsIntervention(
                    previous,
                    kind,
                    source,
                    percent,
                    species or None,
                    target_region=target,
                    target_species_id=peer or None,
                    option=option,
                )
                actions.append(
                    PlanetsUnavailableAction(previous, kind, source, command, cls._UNAVAILABLE)
                    if unavailable
                    else command
                )
                continue
            if adjusted and kind in CROSSING_KINDS:
                if set(item) != fields:
                    raise ValueError("Invalid habitat crossing record")
                previous = _integer(item["year"], previous, age, "intervention date")
                region = _integer(item["region"], 0, config.bands * config.sectors - 1, "region")
                crossing = PlanetsIntervention(previous, kind, region, 0, None)
                actions.append(
                    PlanetsUnavailableAction(previous, kind, region, crossing, cls._UNAVAILABLE)
                    if unavailable
                    else crossing
                )
                continue
            if adjusted and (
                kind in CLIMATE_CHANGES or kind in GIFT_KINDS or kind == "set_water_relief"
            ):
                gift = kind in GIFT_KINDS
                required = fields | ({"percent", "species_id"} if gift else {"percent"})
                optional = (
                    {"recipient_name"}
                    if gift
                    else {"duration_years"}
                    if kind == "adjust_sunlight"
                    else set()
                )
                if not required <= item.keys() <= required | optional:
                    raise ValueError("Invalid Planets adjustment record")
                previous = _integer(item["year"], previous, age, "intervention date")
                region = _integer(
                    item["region"],
                    0 if gift or kind == "set_water_relief" else -1,
                    config.bands * config.sectors - 1 if gift or kind == "set_water_relief" else -1,
                    "region",
                )
                species_id = _integer(item["species_id"], 1, 2**31 - 1, "species") if gift else None
                if kind == "set_water_relief":
                    if type(item["percent"]) is not int or item["percent"] not in (0, 100):
                        raise ValueError("Invalid drinking-water relief policy")
                else:
                    validate_percent(kind, item["percent"])
                duration = (
                    _integer(item["duration_years"], 1, MAX_AGE - previous, "duration")
                    if "duration_years" in item
                    else 0
                )
                name = item.get("recipient_name")
                if "recipient_name" in item and not valid_recipient(name):
                    raise ValueError("Invalid gift recipient name")
                command = PlanetsIntervention(
                    previous,
                    kind,
                    region,
                    item["percent"],
                    species_id,
                    duration_years=duration,
                    recipient_name=name,
                )
                actions.append(
                    PlanetsUnavailableAction(previous, kind, region, command, cls._UNAVAILABLE)
                    if unavailable
                    else command
                )
                continue
            has_setting = "setting" in item
            allowed = fields | {"setting"} if configured and has_setting else fields
            if set(item) != allowed or (has_setting and item.get("kind") == "chicxulub_impact"):
                raise ValueError("Invalid Planets intervention record")
            setting = _integer(item.get("setting", 0), 0, 2, "disaster setting")
            kind = item.get("kind", "chicxulub_impact")
            if not isinstance(kind, str) or (
                kind != "chicxulub_impact" and kind not in DISASTER_KINDS
            ):
                raise ValueError("Unknown Planets intervention")
            previous = _integer(item["year"], previous, age, "intervention date")
            regional = kind == "chicxulub_impact" or kind in REGIONAL_DISASTERS
            region = _integer(
                item["region"],
                0 if regional else -1,
                config.bands * config.sectors - 1 if regional else -1,
                "intervention region",
            )
            action = (previous, kind, region)
            command = (*action, setting) if setting else action
            actions.append(
                PlanetsUnavailableAction(previous, kind, region, command, cls._UNAVAILABLE)
                if unavailable
                else command
            )
        if adjusted and not any(
            isinstance(action, (PlanetsIntervention, PlanetsUnavailableAction))
            for action in actions
        ):
            raise ValueError("Intervention replay requires a planetary change or settlement gift")
        if configured and not adjusted and not any(len(action) == 4 for action in actions):
            raise ValueError("Configured Planets replay requires a nondefault disaster setting")
        # Both version 1 IDs use original weathering without the suffix.
        original_weathering = source_model in (
            cls._PREVIOUS_ORIGINAL_MODEL,
            "formation-coastal/1",
        ) or source_model.endswith("-original-weathering")
        model = cls.ORIGINAL_MODEL if original_weathering else cls.MODEL
        session = cls(config, seed, model=model, _starter_id=starter_id)
        if model != source_model:
            session.upgraded_from_model = source_model
        session._apply_history(actions, age, True, migrate=model != source_model)
        return session
