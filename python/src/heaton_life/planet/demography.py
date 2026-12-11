"""Species habitats and regional cohorts for the species-bearing model."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from math import floor
from typing import TYPE_CHECKING

from heaton_life.core.detmath import exp, log

from .foraging import ForagingPractice
from .physics import Environment, PlanetConfig, neighbors
from .summation import ordered_sum

if TYPE_CHECKING:
    from .dynamics import Biosphere, SpeciesBiosphere
    from .dynamics import ModeledSpecies as Lineage

GROUPS = (
    "Bacteria",
    "Archaea",
    "Protists",
    "Algae",
    "Fungi",
    "Plants",
    "Invertebrates",
    "Fish",
    "Amphibians",
    "Reptiles",
    "Birds",
    "Mammals",
)
# These are model abundances per planetary mean biomass unit. Dated openings may
# supply a regional survey total, calibrated once at the observed opening.
ANIMAL_SCALE = dict(zip(GROUPS[6:], (1e15, 1e12, 1e11, 1e10, 1e11, 1e10), strict=True))
_GENERATION = dict(zip(GROUPS[6:], (1, 4, 3, 9, 4, 12), strict=True))


SURVEY_CAPABILITIES = (
    "toolmaking",
    "cooperative_work",
    "managed_food",
    "urban_trade",
    "public_works",
    "experimental_science",
    "powered_industry",
    "precision_electronics",
    "networked_computing",
    "planetary_management",
)


def _square(x: float) -> float:
    """x * x: one rounding, the same on every platform (x ** 2 goes through libm pow)."""
    return x * x


def valid_survey_capabilities(values: object) -> bool:
    return (
        isinstance(values, list)
        and bool(values)
        and all(x in SURVEY_CAPABILITIES for x in values)
        and len(set(values)) == len(values)
    )


@dataclass
class SpeciesRecord:
    name: str
    group: str
    habit: str
    population: list[float] | None = None
    capacity_scale: float = 0.0
    regional_capacity_scale: list[float] | None = None
    births: float = 0.0
    deaths: float = 0.0
    migrants: float = 0.0
    intelligent_year: int = -1
    intelligent_cell: int = -1
    learning_since: int = -1
    divergence: float = 0.0
    society_since: int = -1
    food_rates: list[float] | None = None
    food_partner: int | None = None
    foraging: ForagingPractice | None = None


@dataclass
class Civilization:
    id: int
    founder_species: int
    home_cell: int
    name: str
    stage: str
    peak_stage: str
    founding_year: int
    advanced_year: int = -1
    collapse_year: int = -1
    stressed_since: int = -1
    food_observed_years: int | None = None
    food_surplus_years: list[int] | None = None
    territory: list[int] = field(default_factory=list)
    standing: list[float] = field(default_factory=list)
    buried: list[float] = field(default_factory=list)
    member_species: list[int] = field(default_factory=list)
    surveyed_capabilities: list[str] | None = None

    @property
    def surveyed_technology_level(self) -> int:
        capabilities = self.surveyed_capabilities or []
        return next(
            (i for i, evidence in enumerate(SURVEY_CAPABILITIES) if evidence not in capabilities),
            len(SURVEY_CAPABILITIES),
        )


@lru_cache(maxsize=32)
def adjacency(bands: int, sectors: int) -> tuple[tuple[int, ...], ...]:
    cfg = PlanetConfig(bands=bands, sectors=sectors)
    return tuple(tuple(neighbors(cfg, c)) for c in range(bands * sectors))


def habitats(cfg: PlanetConfig, env: Environment) -> dict[str, list[float]]:
    """Liquid aquatic habitat, available terrestrial moisture and breeding shores."""
    n = cfg.bands * cfg.sectors
    film = min(0.005, 0.1 * cfg.water_inventory)
    depth = [max(0.0, d - film) for d in env.water_depth_km]
    water = [d > 0.0001 for d in depth]
    coast = adjacency(cfg.bands, cfg.sectors)
    marine, land, shore, any_habitat = [], [], [], []
    for i in range(n):
        moisture = env.wet[i]
        sea = moisture if water[i] else 0.0
        ground = 0.0 if water[i] else min(1.0, 5 * moisture)
        if water[i]:
            edge = sea if depth[i] <= 0.25 or any(not water[j] for j in coast[i]) else 0.0
        else:
            edge = ground if any(water[j] for j in coast[i]) else 0.0
        marine.append(sea)
        land.append(ground)
        shore.append(edge)
        any_habitat.append(max(sea, ground))
    return {"marine": marine, "land": land, "shore": shore, "any": any_habitat}


def capacity_weights(lin: Lineage, env: Environment, habitat: list[float]) -> list[float]:
    """Unit carrying capacity integrates biomass density over equal-area regions."""
    return [
        b * h * max(0.0, 1 - _square((t - lin.optimum_k) / 40))
        for b, h, t in zip(lin.biomass, habitat, env.temperature_k, strict=True)
    ]


def initialize_population(
    lin: Lineage,
    env: Environment,
    habitat: list[float],
    individuals: float | None,
    regional_individuals: list[float] | None = None,
) -> None:
    s = lin.species
    if s is None or s.group not in ANIMAL_SCALE:
        return
    weights = capacity_weights(lin, env, habitat)
    total = ordered_sum(weights)
    if individuals is not None and individuals > 0 and total <= 0:
        raise ValueError("opening animal population needs a viable occupied region")
    n = len(weights)
    s.capacity_scale = (
        individuals * n / total if individuals is not None and total > 0 else ANIMAL_SCALE[s.group]
    )
    if regional_individuals is None:
        s.population = [w * s.capacity_scale / n for w in weights]
    else:
        s.regional_capacity_scale = [
            count * n / weight if count > 0 and weight > 0 else s.capacity_scale
            for count, weight in zip(regional_individuals, weights, strict=True)
        ]
        s.population = list(regional_individuals)


def advance_population(
    cfg: PlanetConfig,
    bio: Biosphere,
    lin: Lineage,
    env: Environment,
    habitat: list[float],
    years: int,
    ecology: bool = False,
) -> str | None:
    """Advance actual regional counts with simultaneous migration and density regulation."""
    s = lin.species
    if s is None or s.population is None:
        return None
    population = s.population
    n = len(population)
    if lin.extinct:
        s.deaths += ordered_sum(population)
        s.population = [0.0] * n
        return "biomass"
    generation = 25 if s.intelligent_year >= 0 else _GENERATION[s.group]
    scale = s.capacity_scale / n
    weights = capacity_weights(lin, env, habitat)
    capacity = (
        [w * scale for w in weights]
        if s.regional_capacity_scale is None
        else [w * (value / n) for w, value in zip(weights, s.regional_capacity_scale, strict=True)]
    )
    # Preserve the limiting input at occupied source cells before simultaneous movement.
    occupied = [i for i, p in enumerate(population) if p > 0]
    source_habitat = any(habitat[i] > 0 for i in occupied)
    compatible = any(
        habitat[i] > 0 and abs(env.temperature_k[i] - lin.optimum_k) < 40 for i in occupied
    )
    room = [(k - p) / k if k > 0 else -1.0 for k, p in zip(capacity, population, strict=True)]
    move_fraction = 0.2 * (1 - exp(-years / (8 * generation)))
    arrivals = [0.0] * n
    coast = adjacency(cfg.bands, cfg.sectors)
    for i, p in enumerate(population):
        if p <= 0:
            continue
        best = -1
        headroom = max(0.0, room[i])
        for j in coast[i]:
            if room[j] > headroom:
                best, headroom = j, room[j]
        fly = ecology and s.group == "Birds"
        if fly:
            for barrier in coast[i]:
                if habitat[barrier] <= 0:
                    for j in coast[barrier]:
                        if room[j] > headroom:
                            best, headroom = j, room[j]
        if best >= 0:
            # A destination has at most four donors. Reserve space independently
            # for each, using the same pre-migration populations throughout.
            moved = min(
                p * move_fraction * min(1.0, headroom - room[i]),
                (capacity[best] - population[best]) * (1 / 16 if fly else 0.25),
            )
            arrivals[best] += moved
            arrivals[i] -= moved
            s.migrants += moved

    survival = exp(-years / generation)
    relaxation = exp(-years / (4 * generation))
    for i, k in enumerate(capacity):
        start = population[i] + arrivals[i]
        if start <= 0:
            population[i] = 0.0
            continue
        if k <= 0:
            end = start * survival
            replacements = 0.0
        else:
            # Exact logistic endpoint at constant local capacity, including turns
            # far longer than a generation. No offspring arise in an empty cell.
            end = start / (relaxation + (start / k) * (1 - relaxation))
            # Under viable conditions an individual lives three generation intervals on average.
            replacements = min(start, end) * years / (3 * generation)
        s.births += replacements + max(0.0, end - start)
        s.deaths += replacements + max(0.0, start - end)
        population[i] = end
    if ordered_sum(population) < 0.5:
        s.deaths += ordered_sum(population)
        s.population = [0.0] * n
        for i, mass in enumerate(lin.biomass):
            bio.resource[i] += mass
            lin.biomass[i] = 0.0
        lin.extinct = True
        if not source_habitat:
            return "habitat"
        return "carrying_capacity" if compatible else "temperature"
    return None


def dry_boundary(bio: SpeciesBiosphere, year: int, end: int) -> int:
    """A dry planet loses the last half-person cohort at a predictable integer year."""
    from .dynamics import ModeledSpecies

    for lin in bio.lineages:
        if not isinstance(lin, ModeledSpecies) or lin.extinct or lin.species.population is None:
            continue
        p = ordered_sum(lin.species.population)
        generation = 25 if lin.species.intelligent_year >= 0 else _GENERATION[lin.species.group]
        due = 1 if p < 0.5 else floor(generation * log(2 * p)) + 1
        end = min(end, year + due)
    return end
