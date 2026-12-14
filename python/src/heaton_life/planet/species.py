"""Bounded species inventories, inherited ecological strategies and their histories."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from math import floor
from typing import cast

from . import city_nutrition, demography, dynamics
from .demography import ANIMAL_SCALE, SpeciesRecord
from .physics import Environment, PlanetConfig, SpeciesTemplate
from .player_actions import pulse_footprint
from .summation import ordered_sum
from .types import InhabitantDifference


def populate(
    cfg: PlanetConfig,
    bio: dynamics.SpeciesBiosphere,
    env: Environment,
    *,
    land_growth: list[float | None] | None = None,
) -> None:
    from .societies import opening_society

    opening = cfg.opening
    assert opening is not None
    templates = (
        opening.species
        if opening.species is not None
        else [
            SpeciesTemplate("Photosynthetic microbes", "Bacteria", "producer"),
            SpeciesTemplate("Grazing protists", "Protists", "consumer"),
            SpeciesTemplate(
                "Settled mammals",
                "Mammals",
                "settlement",
                intelligent=True,
                society="Opening settlements",
            ),
        ]
    )
    stocks = {}
    sources = iter(bio.lineages)
    for key, original in (
        ("producer", opening.producer_biomass),
        ("consumer", opening.consumer_biomass),
        ("settlement", opening.settlement_density),
    ):
        if original is not None and any(original):
            stocks[key] = cast(dynamics.FeedingLineage, next(sources))
    bio.lineages.clear()
    n = len(bio.resource)
    habitat = demography.habitats(cfg, env)
    coast = demography.adjacency(cfg.bands, cfg.sectors)

    def opening_weight(t: SpeciesTemplate, i: int) -> float:
        if (
            t.stock == "settlement"
            and t.habit == "land"
            and t.regional_individuals
            and t.regional_individuals[i] > 0
            and env.water_depth_km[i] <= min(0.005, 0.1 * cfg.water_inventory) + 0.0001
        ):
            return t.weight
        if t.opening_distribution == "settled_land" and not (
            opening.settlement_density and opening.settlement_density[i] > 0
        ):
            return 0.0
        weight = habitat[t.habit][i]
        # The provisional water film may be frozen even when the surveyed land is warm.
        if (
            land_growth is not None
            and not weight
            and land_growth[i]
            and (t.group == "Plants" or t.group in ANIMAL_SCALE)
            and (
                t.habit in ("any", "land")
                or (t.habit == "shore" and any(land_growth[j] is None for j in coast[i]))
            )
        ):
            return t.weight
        return t.weight * weight

    for key, source in stocks.items():
        entries = [t for t in templates if t.stock == key]
        if not entries:
            raise ValueError("Missing species for populated opening stock " + key)
        weights = [0.0] * n
        for t in entries:
            for i in range(n):
                weights[i] += opening_weight(t, i)
        for i, w in enumerate(weights):
            if w == 0 and source.biomass[i] > 0:
                bio.resource[i] += source.biomass[i] + source.standing_built[i]
                bio.infrastructure[i] -= source.standing_built[i]
                if key == "settlement":
                    bio.construction_flux[i] = 0.0
                    bio.knowledge[i] = 0.0
        for t in entries:
            lin = dynamics.ModeledSpecies(
                **deepcopy(vars(source)), species=SpeciesRecord(t.name, t.group, t.habit)
            )
            lin.id = len(bio.lineages) + 1
            for i in range(n):
                share = opening_weight(t, i) / weights[i] if weights[i] > 0 else 0.0
                # Leave other species' allocations alone when this share cannot grow.
                if (
                    land_growth is not None
                    and land_growth[i] == 0
                    and (t.group == "Plants" or t.group in ANIMAL_SCALE)
                    and not (t.regional_individuals and t.regional_individuals[i] > 0)
                ):
                    bio.resource[i] += (lin.biomass[i] + lin.standing_built[i]) * share
                    bio.infrastructure[i] -= lin.standing_built[i] * share
                    share = 0.0
                lin.biomass[i] *= share
                lin.standing_built[i] *= share
            site = max(range(n), key=lin.biomass.__getitem__)
            if lin.biomass[site] <= 0:
                continue
            lin.birth_cell = site
            bio.lineages.append(lin)
            demography.initialize_population(
                lin, env, habitat[t.habit], t.individuals, t.regional_individuals
            )
            if bio.prey_composition is not None:
                city_nutrition.initialize_animal(lin)
            if t.intelligent:
                lin.species.intelligent_year, lin.species.intelligent_cell = opening.age_years, site
                if t.society:
                    opening_society(bio, lin, t.society, opening.age_years, t.society_capabilities)


def diverged(parent: dynamics.ModeledSpecies, axis: int, draws: list[float], year: int) -> bool:
    s = parent.species
    s.divergence += abs(2 * draws[3] - 1) * (0.4 if axis == 0 else 0.42)
    if year - parent.birth_year < 250_000 or s.divergence < 0.28:
        return False
    s.divergence = 0.0
    return True


def child_group(group: str, roll: float, sea: bool, damp: bool, coast: bool) -> str:
    if roll < 0.30:
        return group
    if group in ("Bacteria", "Archaea") and damp:
        return "Protists"
    if group == "Protists":
        return ("Algae" if sea else "Fungi") if roll < 0.65 else "Invertebrates"
    if group == "Algae" and (not sea or coast):
        return "Plants"
    if group == "Invertebrates" and sea:
        return "Fish"
    if group == "Fish" and damp and (not sea or coast):
        return "Amphibians"
    if group == "Amphibians" and (not sea or coast):
        return "Reptiles"
    if group == "Reptiles" and not sea:
        return "Birds" if roll < 0.65 else "Mammals"
    return group


def identify(
    cfg: PlanetConfig,
    bio: dynamics.SpeciesBiosphere,
    env: Environment,
    child: dynamics.FeedingLineage,
    draws: list[float],
    ecology: bool = False,
) -> dynamics.ModeledSpecies:
    cell = child.birth_cell
    previous = (
        cast(dynamics.ModeledSpecies, bio.lineages[child.parent_id - 1]).species
        if child.parent_id
        else None
    )
    film = min(0.005, 0.1 * cfg.water_inventory)
    sea = env.water_depth_km[cell] - film > 0.0001
    coast = any(
        (env.water_depth_km[i] - film > 0.0001) != sea
        for i in demography.adjacency(cfg.bands, cfg.sectors)[cell]
    )
    group = (
        ("Bacteria" if draws[2] < 0.5 else "Archaea")
        if previous is None
        else child_group(previous.group, draws[3], sea, env.wet[cell] > 0.05, coast)
    )
    if previous and group == previous.group:
        habit = previous.habit
    elif ecology and group == "Invertebrates":
        habit = "shore" if coast else "marine" if sea else "land"
    elif group in ("Fish", "Algae"):
        habit = "marine"
    elif group == "Amphibians":
        habit = "shore"
    elif group in ("Mammals", "Birds", "Reptiles", "Plants", "Fungi"):
        habit = "land"
    else:
        habit = "any"
    labels = (
        "Bacterial",
        "Archaeal",
        "Protist",
        "Algal",
        "Fungal",
        "Plant",
        "Invertebrate",
        "Fish",
        "Amphibian",
        "Reptile",
        "Bird",
        "Mammal",
    )
    s = SpeciesRecord(f"{labels[demography.GROUPS.index(group)]} species {child.id}", group, habit)
    if previous and group != previous.group:
        if group in ("Algae", "Plants"):
            child.trophic = 0.05
        elif group in ("Fungi", "Protists"):
            child.trophic = 0.35
        elif group in ANIMAL_SCALE:
            child.trophic = max(0.55, child.trophic)
            if previous.group not in ANIMAL_SCALE:
                child.learning = (
                    min(0.20, child.learning)
                    if ecology
                    else max(child.learning, 0.16 + 0.42 * draws[2])
                )
    lin = dynamics.ModeledSpecies(**vars(child), species=s)
    if previous and previous.population is not None:
        s.capacity_scale = (
            ANIMAL_SCALE[group] if ecology and previous.group != group else previous.capacity_scale
        )
        if group == previous.group and previous.regional_capacity_scale is not None:
            s.regional_capacity_scale = previous.regional_capacity_scale.copy()
        s.population = [0.0] * len(child.biomass)
        for site, overlap in pulse_footprint(cfg.bands, cfg.sectors, cell):
            s.population[site] = previous.population[site] * 0.07 * overlap
            previous.population[site] -= s.population[site]
            if previous.population[site] < 1 and previous.foraging is not None:
                previous.foraging.skill[site] = 0.0
        if previous.intelligent_year >= 0:
            s.intelligent_year, s.intelligent_cell = child.birth_year, cell
    elif group in ANIMAL_SCALE:
        demography.initialize_population(lin, env, demography.habitats(cfg, env)[habit], None)
    if bio.prey_composition is not None and s.population is not None:
        city_nutrition.initialize_animal(lin)
        s.food_partner = previous.food_partner if previous else None
        if s.food_partner is None and draws[0] < 0.25:
            eligible = (
                candidate
                for candidate in cast(list[dynamics.ModeledSpecies], bio.lineages)
                if city_nutrition.eligible_partner(candidate) and candidate.biomass[cell] > 0
            )
            partner = max(eligible, key=lambda candidate: candidate.biomass[cell], default=None)
            s.food_partner = partner.id if partner else None
    return lin


def total_population(bio: dynamics.SpeciesBiosphere, intelligent: bool = True) -> float:
    """Sum fractional regional cohorts before rounding. Includes people outside societies."""
    return ordered_sum(
        ordered_sum(lin.species.population)
        for lin in cast(list[dynamics.ModeledSpecies], bio.lineages)
        if not lin.extinct
        and lin.species.population is not None
        and (not intelligent or lin.species.intelligent_year >= 0)
    )


@dataclass
class _Inhabitant:
    kind: str
    label: str
    status: str
    regions: list[int]
    population: float | None
    biomass: float | None = None
    intelligent_year: int | None = None
    advanced_year: int | None = None


def _origin_key(parent: str, year: int, cell: int, group: str) -> str:
    # The wire length counts UTF-16 code units in both supported engines.
    length = len(parent.encode("utf-16-le", errors="surrogatepass")) // 2
    return f"{length}:{parent}/{year}/{cell}/{group}"


def species_identity_keys(
    biosphere: dynamics.Biosphere, opening_year: int, has_survey: bool
) -> list[str]:
    """Portable origin keys in species ID order, including extinct species."""
    if not isinstance(biosphere, dynamics.SpeciesBiosphere):
        return []
    keys: list[str] = []
    for lin in cast(list[dynamics.ModeledSpecies], biosphere.lineages):
        surveyed = has_survey and not lin.parent_id and lin.birth_year == opening_year
        if surveyed:
            parent = "survey:" + lin.species.name
        else:
            parent = keys[lin.parent_id - 1] if lin.parent_id else "origin"
        keys.append(
            _origin_key(
                parent, lin.birth_year, -1 if surveyed else lin.birth_cell, lin.species.group
            )
        )
    return keys


def _observations(
    bio: dynamics.SpeciesBiosphere, opening_year: int | None
) -> dict[tuple[str, str], _Inhabitant]:
    result: dict[tuple[str, str], _Inhabitant] = {}
    origins = species_identity_keys(bio, opening_year or 0, opening_year is not None)
    for lin in cast(list[dynamics.ModeledSpecies], bio.lineages):
        s = lin.species
        identity = origins[lin.id - 1]
        state = "extinct" if lin.extinct else "intelligent" if s.intelligent_year >= 0 else "living"
        population = ordered_sum(s.population) if s.population is not None else None
        regions = (
            [i for i, p in enumerate(s.population) if p >= 0.5]
            if s.population is not None
            else [i for i, mass in enumerate(lin.biomass) if mass >= 1e-8]
        )
        result[("species", identity)] = _Inhabitant(
            "species",
            s.name,
            state,
            regions,
            population,
            ordered_sum(lin.biomass) / len(lin.biomass),
            s.intelligent_year if s.intelligent_year >= 0 else None,
        )
    for civ in bio.civilizations:
        surveyed = civ.founding_year == opening_year
        identity = _origin_key(
            origins[civ.founder_species - 1],
            civ.founding_year,
            -1 if surveyed else civ.home_cell,
            civ.name if surveyed else "",
        )
        members = (
            cast(dynamics.ModeledSpecies, bio.lineages[j - 1]).species.population
            for j in civ.member_species
        )
        population = (
            0.0
            if civ.collapse_year >= 0
            else ordered_sum(ordered_sum(p[i] for i in civ.territory) for p in members if p)
        )
        result[("society", identity)] = _Inhabitant(
            "society",
            civ.name,
            civ.stage,
            civ.territory[:],
            population,
            advanced_year=civ.advanced_year if civ.advanced_year >= 0 else None,
        )
    return result


def _same(a: _Inhabitant, b: _Inhabitant) -> bool:
    if (a.status, a.intelligent_year, a.advanced_year, a.regions) != (
        b.status,
        b.intelligent_year,
        b.advanced_year,
        b.regions,
    ):
        return False
    if a.population is not None and b.population is not None:
        return floor(a.population + 0.5) == floor(b.population + 0.5)
    x, y = a.biomass or 0.0, b.biomass or 0.0
    return a.population == b.population and abs(x - y) <= 1e-12 * max(1.0, x, y)


def compare_inhabitants(
    played: dynamics.SpeciesBiosphere,
    alternative: dynamics.SpeciesBiosphere,
    opening_year: int | None,
    alternative_opening: int | None,
) -> list[InhabitantDifference]:
    """Match histories by ancestry and emergence rather than by locally allocated IDs."""
    left, right = (
        _observations(played, opening_year),
        _observations(alternative, alternative_opening),
    )
    results: list[InhabitantDifference] = []
    absent = _Inhabitant("", "", "absent", [], None)
    for key in dict.fromkeys((*left, *right)):
        a, b = left.get(key, absent), right.get(key, absent)
        if _same(a, b):
            continue
        entry = a if a is not absent else b
        results.append(
            {
                "kind": entry.kind,
                "identity": key[1],
                "label": entry.label,
                "played": a.status,
                "alternative": b.status,
                "played_regions": a.regions,
                "alternative_regions": b.regions,
                "played_population": a.population,
                "alternative_population": b.population,
                "played_biomass": a.biomass,
                "alternative_biomass": b.biomass,
                "played_intelligent_year": a.intelligent_year,
                "alternative_intelligent_year": b.intelligent_year,
                "played_advanced_year": a.advanced_year,
                "alternative_advanced_year": b.advanced_year,
            }
        )
    return results
