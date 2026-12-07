"""Food supplied to the inhabitants of one settlement, summed over member species."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from .demography import Civilization
    from .dynamics import SpeciesBiosphere

REQUIRED_YEARS = 500
MINIMUM_SURPLUS_FRACTION = 0.10


@dataclass
class CityFood:
    inhabited: bool = False
    supply: float = 0.0
    need: float = 0.0
    surplus_years: int = 0
    sources: dict[str, float] = field(default_factory=dict)

    @property
    def measured(self) -> bool:
        return self.need > 0

    @property
    def has_surplus(self) -> bool:
        return enough(self.supply, self.need)

    @property
    def sustained(self) -> bool:
        return self.has_surplus and self.surplus_years >= REQUIRED_YEARS


def enough(supply: float, need: float) -> bool:
    return need > 0 and supply >= need + need * MINIMUM_SURPLUS_FRACTION


def local_totals(
    bio: SpeciesBiosphere, civ: Civilization, cell: int, by_source: dict[str, float] | None = None
) -> tuple[bool, float, float]:
    from . import city_nutrition
    from .dynamics import ModeledSpecies

    inhabited = False
    supply = need = 0.0
    for identifier in civ.member_species:
        animal = cast(ModeledSpecies, bio.lineages[identifier - 1])
        population = animal.species.population
        if animal.extinct or population is None or population[cell] < 1:
            continue
        inhabited = True
        supply += city_nutrition.supply(animal, cell)
        need += city_nutrition.demand(animal, cell)
        if by_source is not None:
            for key, value in city_nutrition.sources(bio, animal, cell).items():
                by_source[key] = by_source.get(key, 0.0) + value
    return inhabited, supply, need


def for_region(bio: SpeciesBiosphere, civ: Civilization, cell: int) -> CityFood:
    result = CityFood()
    if civ.collapse_year >= 0 or cell not in civ.territory:
        return result
    result.inhabited, result.supply, result.need = local_totals(bio, civ, cell, result.sources)
    if civ.food_surplus_years is not None:
        result.surplus_years = civ.food_surplus_years[cell]
    return result


def initialize_city_food(civ: Civilization, cells: int) -> None:
    civ.food_observed_years = 0
    civ.food_surplus_years = [0] * cells


def account_food_interval(bio: SpeciesBiosphere, years: int) -> None:
    for civ in bio.civilizations:
        if civ.collapse_year >= 0:
            continue
        duration = civ.food_surplus_years
        assert duration is not None and civ.food_observed_years is not None
        civ.food_observed_years += years
        for cell in civ.territory:
            _, supply, need = local_totals(bio, civ, cell)
            if not enough(supply, need):
                duration[cell] = 0
            elif duration[cell] > 0:
                duration[cell] += years
            else:
                # One long average cannot establish a sustained food supply.
                duration[cell] = min(years, REQUIRED_YEARS // 2)


def next_check(civ: Civilization, year: int, end: int) -> int:
    if civ.food_surplus_years is None:
        return end
    observed = civ.food_observed_years
    assert observed is not None
    if observed < REQUIRED_YEARS:
        due = REQUIRED_YEARS // 2 if observed < REQUIRED_YEARS // 2 else REQUIRED_YEARS
        end = min(end, year + due - observed)
    for cell in civ.territory:
        duration = civ.food_surplus_years[cell]
        if 0 < duration < REQUIRED_YEARS:
            end = min(end, year + REQUIRED_YEARS - duration)
    return end
