"""The local food actually assimilated by animals, in material units per million years."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from .demography import GROUPS
from .summation import ordered_sum

if TYPE_CHECKING:
    from .dynamics import ModeledSpecies, SpeciesBiosphere


def initialize(bio: SpeciesBiosphere) -> None:
    bio.prey_composition = [0.0] * (len(bio.resource) * len(GROUPS))
    for lin in cast(list["ModeledSpecies"], bio.lineages):
        initialize_animal(lin)


def initialize_animal(animal: ModeledSpecies) -> None:
    if animal.species.population is not None:
        animal.species.food_rates = [0.0] * (3 * len(animal.biomass))


def eligible_partner(lin: ModeledSpecies, *, allow_extinct: bool = False) -> bool:
    return (
        (allow_extinct or not lin.extinct)
        and lin.species.group in ("Bacteria", "Algae", "Protists")
        and lin.trophic < 1
    )


def _rate(animal: ModeledSpecies, cell: int, block: int) -> float:
    if animal.extinct or animal.species.food_rates is None:
        return 0.0
    n = len(animal.biomass)
    if not 0 <= cell < n:
        raise ValueError("invalid nutrition region")
    return animal.species.food_rates[block * n + cell]


def supply(animal: ModeledSpecies, cell: int) -> float:
    return _rate(animal, cell, 0) + _rate(animal, cell, 1)


def demand(animal: ModeledSpecies, cell: int) -> float:
    return _rate(animal, cell, 2)


def sources(bio: SpeciesBiosphere, animal: ModeledSpecies, cell: int) -> dict[str, float]:
    result: dict[str, float] = {}
    if bio.prey_composition is None:
        return result
    if (partnership := _rate(animal, cell, 0)) > 0:
        result["Microbial partnership"] = partnership
    if (grazed := _rate(animal, cell, 1)) > 0:
        i = cell * len(GROUPS)
        local = bio.prey_composition[i : i + len(GROUPS)]
        total = ordered_sum(local)
        for group, amount in zip(GROUPS, local, strict=True):
            if amount > 0:
                result[group] = grazed * amount / total
    return result


class RegionalFoodWeb:
    def __init__(
        self, composition: list[float], living: list[ModeledSpecies], ecology: bool = False
    ):
        self.composition, self.living = composition, living
        self.group_exposure = [0.0] * len(GROUPS) if ecology else None
        self.groups = [GROUPS.index(lin.species.group) for lin in living]
        by_id = {lin.id: j for j, lin in enumerate(living)}
        self.animals = [lin.species.population is not None for lin in living]
        self.partners = [by_id.get(lin.species.food_partner or 0, -1) for lin in living]
        self.grazing_effort = [
            1.0 if animal and lin.species.food_partner is None else lin.trophic
            for animal, lin in zip(self.animals, living, strict=True)
        ]
        self.allocated_share = [0.0] * len(living)

    def measure_prey(self, cell: int) -> float:
        """Use the same pre-grazing weights as the actual material withdrawal."""
        offset = cell * len(GROUPS)
        self.composition[offset : offset + len(GROUPS)] = [0.0] * len(GROUPS)
        total = 0.0
        for lin, group in zip(self.living, self.groups, strict=True):
            available = lin.biomass[cell] * (1 - lin.trophic)
            total += available
            self.composition[offset + group] += available
        if self.group_exposure is not None:
            total = 0.0
            for g in range(len(GROUPS)):
                available = self.composition[offset + g]
                self.group_exposure[g] = 0.15 + 0.85 * available / (0.08 + available)
                self.composition[offset + g] = available * self.group_exposure[g]
                total += self.composition[offset + g]
        return total

    def prey_fraction(self, j: int) -> float:
        exposure = self.group_exposure[self.groups[j]] if self.group_exposure is not None else 1.0
        return (1 - self.living[j].trophic) * exposure

    def share_production(self, fixation: list[float]) -> None:
        # Remove all animal fixation first. Hosts may receive a share of one
        # partner's local production, apportioned among hosts by their requests.
        combined = [0.0] * len(self.living)
        requests = [0.0] * len(self.living)
        for j, animal in enumerate(self.animals):
            if animal:
                requests[j], fixation[j] = fixation[j], 0.0
                if self.partners[j] >= 0:
                    combined[self.partners[j]] += requests[j]
        for j, requested in enumerate(combined):
            if requested > 0:
                transfer = min(requested, 0.4 * fixation[j])
                self.allocated_share[j] = transfer / requested
                fixation[j] -= transfer
        for j, animal in enumerate(self.animals):
            if animal:
                p = self.partners[j]
                share = self.allocated_share[p] if p >= 0 and combined[p] > 0 else 0.0
                self.allocated_share[j] = share
                fixation[j] = requests[j] * share
