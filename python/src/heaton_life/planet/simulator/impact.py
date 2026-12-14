"""Annual impact forcing, its before/after census, and effects on ancestral biomass."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from heaton_life.core import detmath

from ..asteroid import WINTER_YEARS
from ..random import Pcg32
from ..summation import ordered_sum
from .habitat import MILLION
from .microbes import FOUNDER

if TYPE_CHECKING:
    from .ecology import PlanetsEcology


@dataclass(frozen=True, slots=True)
class PlanetsBiosphereSample:
    """Dated census of biomass, living species, and intelligent individuals."""

    year: int
    biomass: float
    living_species: int
    microbial_carbon_metric_tons: float = 0.0
    intelligent_population: int = 0
    first_intelligent_group: str = ""
    first_intelligent_year: int = -1


# One shared reporting scale. The survey calibration and its uncertainty are in spec/planets.md.
_MICROBIAL_CARBON_TONS_PER_UNIT = 77e9 / 0.026245996719751606


@dataclass
class PlanetsImpactGroup:
    biomass_before: float = 0.0
    biomass_after: float = 0.0
    living_species_before: int = 0
    living_species_after: int = 0


@dataclass
class PlanetsImpactReport:
    year: int = 0
    region: int = -1
    sunlight_fraction: float = 0.0
    atmospheric_pressure_bar: float = 0.0
    initial_optical_depth: float = 0.0
    biomass_before: float = 0.0
    biomass_after: float = 0.0
    living_species_before: int = 0
    living_species_after: int = 0
    settlements_before: int = 0
    settlements_after: int = 0
    working_links_before: int = 0
    working_links_after: int = 0
    managed_food_before: float = 0.0
    managed_food_after: float = 0.0
    groups: dict[str, PlanetsImpactGroup] = field(default_factory=dict)

    def observe(self, group: str, stock: float, after: bool, named_species: bool = True) -> None:
        if group not in self.groups:
            self.groups[group] = PlanetsImpactGroup()
        row = self.groups[group]
        living = int(stock > 0 and named_species)
        if after:
            self.biomass_after += stock
            row.biomass_after += stock
            self.living_species_after += living
            row.living_species_after += living
        else:
            self.biomass_before += stock
            row.biomass_before += stock
            self.living_species_before += living
            row.living_species_before += living


class PlanetsImpacts:
    def __init__(self) -> None:
        self.history: list[PlanetsImpactReport] = []
        self.last_winter_year = 0
        self.uncounted_shade_years = 0.0

    def transmission(self, year: float) -> float:
        optical_depth = 0.0
        for event in reversed(self.history):
            age = year - event.year
            if age >= WINTER_YEARS:
                break
            if age >= 0:
                optical_depth += (
                    event.initial_optical_depth * detmath.exp(-age / 2.5) * (1 - age / WINTER_YEARS)
                )
        return detmath.exp(-optical_depth)

    def cooling(self, year: float) -> float:
        thermal = 0.0
        for event in reversed(self.history):
            age = year - event.year
            if age >= WINTER_YEARS:
                break
            if age >= 0:
                response = (
                    (1 - detmath.exp(-age)) * detmath.exp(-age / 7) * (1 - age / WINTER_YEARS)
                )
                thermal += event.initial_optical_depth / 6 * response
        return 25 * (1 - detmath.exp(-1.25 * thermal))

    def close_light_budget(self, additional_shade_years: float = 0.0) -> float:
        light = 1 - min(1, (additional_shade_years + self.uncounted_shade_years) / MILLION)
        self.uncounted_shade_years = 0.0
        return light

    def advance_winter(self, world: PlanetsEcology, through: int) -> None:
        if not self.history:
            return
        end = min(through, self.history[-1].year + WINTER_YEARS)
        while self.last_winter_year < end:
            start = self.last_winter_year
            self.last_winter_year += 1
            shade_years = (
                1
                - (
                    self.transmission(start)
                    + 4 * self.transmission(start + 0.5)
                    + self.transmission(start + 1)
                )
                / 6
            )
            self.uncounted_shade_years += shade_years
            world.livelihood.advance(world, start + 1)
            _disturb_basal(world, shade_years, False, start + 1)
            if world.food_web is not None:
                world.food_web.disturb_by_impact(
                    start + 1,
                    -1,
                    shade_years,
                    False,
                    self.cooling(start + 0.5),
                    clear_year=self.history[-1].year + WINTER_YEARS,
                )

            world.livelihood.reset(start + 1)
            world._maintain_networks(start + 1)
            world._record_biosphere(start + 1)

    def strike(self, world: PlanetsEcology, region: int) -> PlanetsImpactReport:
        web = world.food_web
        if region < -1 or (region >= 0 and (web is None or region >= web.region_count)):
            raise ValueError("Impact region is outside this world")
        if region < 0 and web is not None:
            draw = Pcg32(web.formation_seed + world.age_years, 29009 + len(self.history) * 2)
            region = int(draw.uniform() * web.region_count)
        receipt = PlanetsImpactReport(year=world.age_years, region=region)
        census(world, receipt, False)
        pressure = world.habitat.pressure_at(world.age_years / MILLION)
        receipt.atmospheric_pressure_bar = pressure
        receipt.initial_optical_depth = 6 * min(1.0, 1.1 * pressure / (0.1 + pressure))
        self.last_winter_year = world.age_years
        self.history.append(receipt)
        receipt.sunlight_fraction = self.transmission(world.age_years)
        _disturb_basal(world, 0.025, True, world.age_years)
        if web is not None:
            web.hold_plant_recovery(world.age_years + WINTER_YEARS)
            web.disturb_by_impact(
                world.age_years, region, 1, True, clear_year=world.age_years + WINTER_YEARS
            )
            web.excavate_basin(region, "impact", world.surface_water_inventory)
        census(world, receipt, True)
        world._record_biosphere(world.age_years)
        return receipt


def _disturb_basal(world: PlanetsEcology, exposure: float, blast: bool, year: int) -> None:
    wet = detmath.exp(-exposure * (0.6 if blast else 0.16))
    m = world.microbes
    if m is None:
        world.microbe *= wet
    else:
        named = m.bacteria.stock + m.archaea.stock
        m.bacteria.stock *= wet
        m.archaea.stock *= detmath.exp(-exposure * (0.4 if blast else 0.035))
        m.protists.stock *= detmath.exp(-exposure * (0.7 if blast else 0.22))
        m.fungi.stock *= detmath.exp(-exposure * (0.6 if blast else 0.07))
        for population in m.populations:
            population.check(year)
        world.microbe = m.bacteria.stock + m.archaea.stock if named > 0 else world.microbe * wet
    world.compartment *= wet
    tissue = detmath.exp(-exposure * (0.65 if blast else 0.23))
    world.feeders *= tissue
    world.supports *= tissue


def _census_ancestral(world: PlanetsEcology, receipt: PlanetsImpactReport, after: bool) -> None:
    m = world.microbes
    if m is None:
        receipt.observe("Unclassified microbes", world.microbe, after, False)
    else:
        for group, population in zip(("Bacteria", "Archaea", "Protists", "Fungi"), m.populations):
            receipt.observe(group, population.stock, after)
        unnamed = max(0.0, world.microbe - m.bacteria.stock - m.archaea.stock)
        if unnamed > FOUNDER * 0.01:
            receipt.observe("Unclassified microbes", unnamed, after, False)
    receipt.observe("Unclassified complex cells", world.compartment, after, False)
    receipt.observe("Unclassified multicellular life", world.feeders + world.supports, after, False)


def census(world: PlanetsEcology, receipt: PlanetsImpactReport, after: bool) -> None:
    _census_ancestral(world, receipt, after)
    if world.food_web is not None:
        world.food_web.census_impact(receipt, after)


def sample_biosphere(
    world: PlanetsEcology, year: int, previous: PlanetsBiosphereSample | None = None
) -> PlanetsBiosphereSample:
    receipt = PlanetsImpactReport()
    _census_ancestral(world, receipt, False)
    web = world.food_web
    if web is not None and web.has_living_stock:
        web.census_populations(receipt, False)
        web.demography.count_species(receipt)
    species = ordered_sum(group.living_species_before for group in receipt.groups.values())
    prokaryotes = ordered_sum(
        receipt.groups[group].biomass_before
        for group in ("Bacteria", "Archaea", "Unclassified microbes")
        if group in receipt.groups
    )
    people = web.demography.populations(intelligent_only=True) if web is not None else ()
    first_group = previous.first_intelligent_group if previous is not None else ""
    first_year = previous.first_intelligent_year if previous is not None else -1
    if first_year < 0 and people:
        # Demographic observations are ordered by stable species ID.
        first_group, first_year = people[0].group, year
    return PlanetsBiosphereSample(
        year,
        float(receipt.biomass_before),
        species,
        prokaryotes * _MICROBIAL_CARBON_TONS_PER_UNIT,
        ordered_sum(row.individuals for row in people),
        first_group,
        first_year,
    )
