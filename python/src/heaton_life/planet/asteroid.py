"""A regional impact and short, sun-blocking dust plume for the reversible planet engine."""

import math

from heaton_life.core import detmath

from .dynamics import (
    Biosphere,
    ContributingLineage,
    Lineage,
    ModeledSpecies,
    ObservedBiosphere,
    SpeciesBiosphere,
)
from .physics import Environment, PlanetConfig
from .summation import ordered_sum
from .types import WorldEvent

WINTER_YEARS = 20


def active(impacts: list[WorldEvent], year: float) -> bool:
    return bool(impacts) and 0 <= year - impacts[-1]["year"] < WINTER_YEARS


def forcing(impacts: list[WorldEvent], year: float) -> tuple[float, float]:
    opacity = thermal = 0.0
    for event in reversed(impacts):
        age = year - event["year"]
        if age >= WINTER_YEARS:
            break
        if age >= 0:
            tail = 1 - age / WINTER_YEARS
            opacity += 6 * detmath.exp(-age / 2.5) * tail
            thermal += (1 - detmath.exp(-age)) * detmath.exp(-age / 7) * tail
    return detmath.exp(-opacity), 25 * (1 - detmath.exp(-1.25 * thermal))


def standing_food(state: Biosphere) -> list[float]:
    stock = [0.0] * len(state.resource)
    for lineage in state.lineages:
        if not lineage.extinct:
            for i, mass in enumerate(lineage.biomass):
                stock[i] += mass
    return stock


def animal_count(state: Biosphere) -> float | None:
    counts = [
        ordered_sum(lineage.species.population)
        for lineage in state.lineages
        if isinstance(lineage, ModeledSpecies) and lineage.species.population is not None
    ]
    return ordered_sum(counts) if counts else None


def _remove_stock(state: Biosphere, lineage: Lineage, i: int, retained: float) -> None:
    original = lineage.biomass[i]
    lineage.biomass[i] *= retained
    state.resource[i] += original - lineage.biomass[i]
    if isinstance(lineage, ModeledSpecies) and lineage.species.population is not None:
        species = lineage.species
        population = species.population
        assert population is not None
        people = population[i]
        population[i] *= retained
        species.deaths += people - population[i]
        if population[i] < 1 and species.foraging is not None:
            species.foraging.skill[i] = 0.0


def _refuge(env: Environment, i: int) -> float:
    depth = env.water_depth_km[i]
    return depth / (depth + 0.12)


def strike(cfg: PlanetConfig, state: Biosphere, env: Environment, cell: int) -> None:
    center_row, center_col = divmod(cell, cfg.sectors)
    center_sin = (2 * center_row + 1) / cfg.bands - 1
    center_cos = math.sqrt(1 - center_sin * center_sin)
    for i in range(len(state.resource)):
        row, col = divmod(i, cfg.sectors)
        lat_sin = (2 * row + 1) / cfg.bands - 1
        lon = (2 * math.pi / cfg.sectors) * (col - center_col)
        dot = center_sin * lat_sin + center_cos * math.sqrt(1 - lat_sin * lat_sin) * detmath.cos(
            lon
        )
        angle = detmath.acos(max(-1.0, min(1.0, dot)))
        shock = 0.97 * detmath.exp(-0.5 * angle * angle / (0.13 * 0.13))
        retained = 1 - shock * (1 - 0.45 * _refuge(env, i))
        for lineage in state.lineages:
            if not lineage.extinct:
                _remove_stock(state, lineage, i, retained)
            if isinstance(lineage, ContributingLineage):
                buried = lineage.standing_built[i] * shock
                lineage.standing_built[i] -= buried
                lineage.buried_built[i] += buried
        rubble = state.infrastructure[i] * shock
        state.infrastructure[i] -= rubble
        state.trace[i] += rubble
        state.construction_flux[i] *= 1 - shock
        if isinstance(state, ObservedBiosphere):
            state.communication_works[i] *= 1 - shock
        if isinstance(state, SpeciesBiosphere):
            for society in state.civilizations:
                buried = society.standing[i] * shock
                society.standing[i] -= buried
                society.buried[i] += buried


def winter(
    state: Biosphere,
    env: Environment,
    impacts: list[WorldEvent],
    start: int,
    end: int,
    cutoffs: set[int] | None,
) -> None:
    light, cooling = forcing(impacts, start + 0.5 * (end - start))
    stock = standing_food(state)
    reference = impacts[-1]["impact_food_before"]
    for event in reversed(impacts[:-1]):
        if start - event["year"] >= WINTER_YEARS:
            break
        reference = [max(x, y) for x, y in zip(reference, event["impact_food_before"], strict=True)]
    for lineage in state.lineages:
        if lineage.extinct:
            continue
        before_mass = after_mass = before_count = after_count = 0.0
        species = lineage.species if isinstance(lineage, ModeledSpecies) else None
        population = species.population if species else None
        rates = species.food_rates if species else None
        for i, mass in enumerate(lineage.biomass):
            people = population[i] if population is not None else 0.0
            if mass <= 0 and people <= 0:
                continue
            primary = 1 - lineage.trophic
            if rates is not None and rates[i] + rates[len(stock) + i] > 0:
                primary = rates[i] / (rates[i] + rates[len(stock) + i])
            missing_food = max(0.0, 1 - stock[i] / reference[i]) if reference[i] > 0 else 0.0
            cold = min(cooling / 20, max(0.0, (lineage.optimum_k - env.temperature_k[i]) / 30))
            hunger = primary * (1 - light) + (1 - primary) * missing_food
            hazard = 0.52 * hunger + 0.18 * cold * (1 - 0.7 * _refuge(env, i))
            before_mass += mass
            before_count += people
            _remove_stock(state, lineage, i, detmath.exp(-hazard * (end - start)))
            after_mass += lineage.biomass[i]
            after_count += population[i] if population is not None else 0.0
        if cutoffs is not None and (
            after_mass < 1e-8 * len(stock) <= before_mass or after_count < 0.5 <= before_count
        ):
            cutoffs.add(lineage.id)
