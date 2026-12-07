"""Political histories, regional membership and ownership of surviving works."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from typing import TYPE_CHECKING, cast

from .city_food import REQUIRED_YEARS, initialize_city_food, next_check
from .city_nutrition import demand, supply
from .demography import Civilization, adjacency

if TYPE_CHECKING:
    from .dynamics import ModeledSpecies, SpeciesBiosphere
    from .physics import PlanetConfig


def new_society(
    bio: SpeciesBiosphere, lin: ModeledSpecies, home: int, name: str, year: int
) -> Civilization:
    n = len(bio.resource)
    society = Civilization(
        id=len(bio.civilizations) + 1,
        founder_species=lin.id,
        home_cell=home,
        name=name,
        stage="building",
        peak_stage="building",
        founding_year=year,
        member_species=[lin.id],
        standing=[0.0] * n,
        buried=[0.0] * n,
        territory=[home],
    )
    if getattr(bio, "prey_composition", None) is not None:
        initialize_city_food(society, n)
    bio.civilizations.append(society)
    return society


def opening_society(bio: SpeciesBiosphere, lin: ModeledSpecies, name: str, year: int,
                    capabilities: list[str] | None = None) -> None:
    civ = next((c for c in bio.civilizations if c.name == name and c.founding_year == year), None)
    if civ is None:
        civ = new_society(bio, lin, lin.birth_cell, name, year)
        civ.stage = civ.peak_stage = "advanced"
        civ.advanced_year = year
    else:
        civ.member_species.append(lin.id)
    if capabilities:
        civ.surveyed_capabilities = list(dict.fromkeys([*(civ.surveyed_capabilities or []), *capabilities]))
    territory = set(civ.territory)
    pop = lin.species.population
    assert pop is not None
    for i, count in enumerate(pop):
        if count >= 1 and lin.standing_built[i] > 0:
            territory.add(i)
            civ.standing[i] += lin.standing_built[i]
    civ.territory = sorted(territory)


def inherit(bio: SpeciesBiosphere, parent_id: int, child: ModeledSpecies) -> None:
    if child.species.intelligent_year >= 0:
        for civ in bio.civilizations:
            if (
                civ.collapse_year < 0
                and parent_id in civ.member_species
                and child.birth_cell in civ.territory
            ):
                civ.member_species.append(child.id)


def decay_works(bio: SpeciesBiosphere, decay: float, erosion: float) -> None:
    for civ in bio.civilizations:
        for i, previous in enumerate(civ.standing):
            rubble = previous * decay
            civ.standing[i] -= rubble
            civ.buried[i] += 0.2 * rubble - erosion * civ.buried[i]


def owners(bio: SpeciesBiosphere) -> dict[int, list[Civilization | None]]:
    claims: dict[int, list[Civilization | None]] = {}
    for civ in bio.civilizations:
        if civ.collapse_year >= 0:
            continue
        for member in civ.member_species:
            if member not in claims:
                claims[member] = [None] * len(bio.resource)
            for cell in civ.territory:
                claims[member][cell] = civ
    return claims


def building(bio: SpeciesBiosphere, lin: ModeledSpecies, i: int) -> bool:
    pop = lin.species.population
    return (
        pop is not None
        and pop[i] >= 100
        and bio.knowledge[i] >= 0.12
        and lin.standing_built[i] >= max(1e-12, 0.01 * lin.biomass[i])
        and bio.construction_flux[i] > 0
    )


def observe(
    config: PlanetConfig,
    bio: SpeciesBiosphere,
    year: int,
    record: Callable[[str, int, int, str | None], object],
    ecology: bool = False,
) -> None:
    from .dynamics import ModeledSpecies

    n = len(bio.resource)
    neighbors = adjacency(config.bands, config.sectors)
    claims = owners(bio)
    for lin in cast(list[ModeledSpecies], bio.lineages):
        s = lin.species
        if lin.extinct or s.population is None:
            continue
        if s.intelligent_year < 0:
            site = max(
                (
                    i
                    for i, p in enumerate(s.population)
                    if lin.learning >= 0.4 and p >= 1000 and bio.knowledge[i] >= 0.12
                    and (not ecology or 0 < demand(lin, i) <= supply(lin, i))
                ),
                key=s.population.__getitem__,
                default=-1,
            )
            if site < 0:
                s.learning_since = -1
                continue
            if s.learning_since < 0:
                s.learning_since = year
            if year - s.learning_since < 100_000:
                continue
            s.intelligent_year, s.intelligent_cell = year, site
            record("species_intelligent", lin.id, site, None)
        if lin.id not in claims:
            claims[lin.id] = [None] * n
        cells = claims[lin.id]
        active = [
            c for c in bio.civilizations if c.collapse_year < 0 and c.founder_species == lin.id
        ]
        for civ in active:
            found = set(civ.territory)
            frontier = deque(civ.territory)
            while frontier:
                for i in neighbors[frontier.popleft()]:
                    if (
                        cells[i] is None
                        and i not in found
                        and building(bio, lin, i)
                        and all(claims[m][i] is None for m in civ.member_species)
                    ):
                        found.add(i)
                        for member in civ.member_species:
                            claims[member][i] = civ
                        frontier.append(i)
            if len(found) != len(civ.territory):
                civ.territory = sorted(found)
        home = max(
            (i for i in range(n) if cells[i] is None and building(bio, lin, i)),
            key=s.population.__getitem__,
            default=-1,
        )
        if home < 0 or len(active) >= 8:
            s.society_since = -1
        elif s.society_since < 0:
            s.society_since = year
        elif year - s.society_since >= 500:
            civ = new_society(
                bio, lin, home, f"{s.name} society {len(bio.civilizations) + 1}", year
            )
            cells[home] = civ
            s.society_since = -1
            record("society_founded", civ.id, home, None)

    for civ in bio.civilizations:
        if civ.collapse_year >= 0:
            continue
        viable = skilled = False
        fed_city = -1
        for member in civ.member_species:
            lin = cast(ModeledSpecies, bio.lineages[member - 1])
            if lin.extinct:
                continue
            for i in civ.territory:
                if building(bio, lin, i):
                    viable = True
                    if bio.knowledge[i] >= 0.25 and lin.standing_built[i] >= max(
                        1e-11, 0.08 * lin.biomass[i]
                    ):
                        skilled = True
                        if (
                            fed_city < 0 and civ.food_surplus_years is not None
                            and civ.food_surplus_years[i] >= REQUIRED_YEARS
                        ):
                            fed_city = i
        if not viable:
            if (
                civ.stage == "advanced" and civ.food_observed_years is not None
                and civ.food_observed_years >= REQUIRED_YEARS and civ.food_surplus_years is not None
                and not any(civ.food_surplus_years[i] >= REQUIRED_YEARS for i in civ.territory)
            ):
                civ.stage = "established"
            if civ.stressed_since < 0:
                civ.stressed_since = year
            if year - civ.stressed_since >= 500:
                civ.stage, civ.collapse_year = "collapsed", year
                record("society_collapsed", civ.id, civ.home_cell, collapse_cause(bio, civ))
        else:
            civ.stressed_since = -1
            age = year - civ.founding_year
            uses_food = civ.food_surplus_years is not None
            previous = civ.stage
            calibrating = (
                previous == "advanced" and civ.food_observed_years is not None
                and civ.food_observed_years < REQUIRED_YEARS
            )
            fed = not uses_food or fed_city >= 0 or calibrating
            otherwise_qualified = skilled and (age >= 2000 or civ.advanced_year >= 0)
            stage = (
                "advanced" if otherwise_qualified and fed
                else "established" if age >= 500 or (uses_food and civ.advanced_year >= 0)
                else "building"
            )
            if previous == "advanced" and otherwise_qualified and not fed:
                record("society_food_shortfall", civ.id, civ.home_cell, "food_surplus")
            civ.stage = stage
            if stage == "advanced" and civ.advanced_year < 0:
                civ.advanced_year = year
                record("society_advanced", civ.id, fed_city if fed_city >= 0 else civ.home_cell,
                       "steady_food" if uses_food else None)
            elif uses_food and stage == "advanced" and previous != "advanced":
                record("society_advanced_again", civ.id, fed_city, "steady_food")
            if stage == "advanced" or (stage == "established" and civ.peak_stage == "building"):
                civ.peak_stage = stage


def next_boundary(bio: SpeciesBiosphere, year: int, end: int, *, check_food: bool = True) -> int:
    from .dynamics import ModeledSpecies

    dates = [end]
    for lin in cast(list[ModeledSpecies], bio.lineages):
        s = lin.species
        if lin.extinct:
            continue
        if s.intelligent_year < 0 and s.learning_since >= 0:
            dates.append(s.learning_since + 100_000)
        if s.society_since >= 0:
            dates.append(s.society_since + 500)
    for civ in bio.civilizations:
        if civ.collapse_year >= 0:
            continue
        if check_food:
            dates.append(next_check(civ, year, end))
        if civ.stressed_since >= 0:
            dates.append(civ.stressed_since + 500)
        if civ.peak_stage != "advanced":
            dates.extend((civ.founding_year + 500, civ.founding_year + 2000))
    return min(d for d in dates if d > year)


def collapse_cause(bio: SpeciesBiosphere, civ: Civilization) -> str:
    from .dynamics import ModeledSpecies

    residents = educated = standing = False
    for identifier in civ.member_species:
        lin = cast(ModeledSpecies, bio.lineages[identifier - 1])
        cohort = lin.species.population
        if lin.extinct or cohort is None:
            continue
        for i in civ.territory:
            if cohort[i] >= 100:
                residents = True
                if bio.knowledge[i] >= 0.12:
                    educated = True
                    standing |= lin.standing_built[i] >= max(1e-12, 0.01 * lin.biomass[i])
    if standing:
        return "construction"
    if educated:
        return "standing_works"
    return "knowledge" if residents else "population"
