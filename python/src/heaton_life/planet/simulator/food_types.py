"""Regional Planets populations, habitat labels and finite-resource geography."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from heaton_life.core import detmath

from ..random import Pcg32


class FoodWebHabitat(str, Enum):
    LAND = "Land"
    ICE_OR_DRY = "IceOrDry"
    SHELF = "Shelf"
    OPEN_WATER = "OpenWater"


@dataclass(frozen=True, slots=True)
class FoodWebEvent:
    year: int
    region: int
    group: str
    kind: str
    cause: str | None
    habitat: FoodWebHabitat
    previous_habitat: FoodWebHabitat
    depth_km: float
    biomass: float


@dataclass(frozen=True, slots=True)
class AquaticSpeciesEvent:
    change: FoodWebEvent
    species_id: int
    parent_id: int
    name: str
    group: str
    trait: str


def shore_grazer_id(population: FoodWebPopulation) -> int:
    """One identity for a shore grazer in both the census and its offspring's ancestry."""
    return 4_000_000 + population.births


class FoodWebPopulation:
    def __init__(self, count: int, group: str, seed: int, sequence: int):
        self.group = group
        self.stock = np.zeros(count)
        self.local_growth = np.zeros(count)
        self.movement = np.zeros(count)
        self.present = np.zeros(count, dtype=bool)
        self.established = np.zeros(count, dtype=bool)
        self.ever = np.zeros(count, dtype=bool)
        self.random = Pcg32(seed, sequence)
        self.had_parent = self.established_this_origin = False
        self.raw_occupied = self.count = self.peak_count = self.births = self.global_losses = 0
        self.established_year = -1
        self.reset_opportunity()

    def reset_opportunity(self) -> None:
        self.opportunity_left = -detmath.log(self.random.uniform())

    def biomass_at(self, region: int) -> float:
        return float(self.stock[region])

    def is_established(self, region: int) -> bool:
        return bool(self.established[region])

    def ever_established(self, region: int) -> bool:
        return bool(self.ever[region])


class AquaticHunter:
    def __init__(self, regions: int, seed: int, shelf: bool):
        self.shelf = shelf
        self.name = "Shelf forager" if shelf else "Open-water hunter"
        self.group = "Invertebrates" if shelf else "Fish"
        self.trait = (
            "Grasping limbs for collecting grazers near the shallow seafloor"
            if shelf
            else "An internal skeleton and sustained swimming in open water"
        )
        self.diet = "Algae-eating invertebrate grazers"
        self.upkeep = 0.05 if shelf else 0.065
        self.movement_fraction = 0.035 if shelf else 0.10
        self.body_size = 0.35 if shelf else 0.85
        self.manipulation = 0.78 if shelf else 0.50
        self.learning = 0.57 if shelf else 0.60
        self.population = FoodWebPopulation(regions, self.name, seed, 453 if shelf else 454)
        self.sites = np.zeros(regions)
        self.loss = [None] * regions
        self.catch_rate = np.zeros(regions)
        self.parent_id = self.species_id = 0
        self.total_prey_eaten = 0.0

    def attack_rate(self, depth_km: float, prey_biomass: float, region_count: int) -> float:
        if depth_km <= 0 or prey_biomass <= 0:
            return 0.0
        shelf_access = 1 / (1 + depth_km / 0.2)
        hunting_rate = (
            0.70 * shelf_access if self.shelf else 0.62 * (0.40 + 0.60 * (1 - shelf_access))
        )
        return hunting_rate * prey_biomass / (prey_biomass + 0.0006 / region_count)


def notify(subscribers, *args):
    for callback in tuple(subscribers):
        callback(*args)
