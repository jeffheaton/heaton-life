"""Primary metabolisms, microscopic grazers and decomposers share one food budget."""

from __future__ import annotations

from dataclasses import dataclass

from heaton_life.core import detmath

from ..random import Pcg32

FOUNDER = 1e-7


@dataclass
class PlanetsMicrobialPopulation:
    stock: float = 0.0
    founded_year: int = -1
    established_year: int = -1
    established: bool = False

    def found(self, year: int) -> None:
        self.stock = FOUNDER
        self.established = False
        if self.founded_year < 0:
            self.founded_year = year

    def check(self, year: int) -> None:
        if self.stock < FOUNDER * 0.01:
            self.stock = 0.0
            self.established = False
        elif self.stock >= 2 * FOUNDER:
            self.established = True
            if self.established_year < 0:
                self.established_year = year


def _share(first: float, second: float) -> float:
    return first / (first + second) if first + second > 0 else 0.0


class PlanetsMicrobialWeb:
    def __init__(self, seed: int) -> None:
        self.bacteria, self.archaea, self.protists, self.fungi = (
            PlanetsMicrobialPopulation() for _ in range(4)
        )
        self.populations = (self.bacteria, self.archaea, self.protists, self.fungi)
        self.random = Pcg32(seed, 495)
        self.alternate_wait, self.grazer_wait, self.decomposer_wait = (
            self._draw() for _ in range(3)
        )
        self.litter = 0.0

    def _draw(self) -> float:
        return -detmath.log(self.random.uniform())

    def start(self, year: int, surface_share: float) -> None:
        population = self.bacteria if self.random.uniform() < surface_share else self.archaea
        population.found(year)

    def retain_habitat(self, fraction: float, year: int) -> None:
        for population in self.populations:
            population.stock *= fraction
            population.check(year)
        self.litter *= fraction

    def partition_primary(self, total: float) -> None:
        current = self.bacteria.stock + self.archaea.stock
        if current > 0 and current != total:
            self.bacteria.stock = total * (self.bacteria.stock / current)
            self.archaea.stock = max(0.0, total - self.bacteria.stock)

    def _bud(
        self,
        wait: float,
        production: float,
        parent: float,
        daughter: PlanetsMicrobialPopulation,
        year: int,
    ) -> tuple[float, float]:
        if daughter.stock > 0 or parent < 4 * FOUNDER or production <= 0:
            return wait, parent
        wait -= production
        if wait > 0:
            return wait, parent
        daughter.found(year)
        return self._draw(), parent - FOUNDER

    def feed(
        self,
        year: int,
        opening: float,
        basic_meal: float,
        complex_meal: float,
        sun: float,
        reproducing_complex: bool,
        complex_stock: float,
        tissue: float,
    ) -> tuple[float, float]:
        if self.bacteria.stock + self.archaea.stock <= 0 and opening > 0:
            next_stock = opening * (1 - 0.04) + basic_meal
            return (next_stock if next_stock >= FOUNDER * 0.01 else 0.0), complex_stock
        self.partition_primary(opening)
        bacteria, archaea = self.bacteria.stock, self.archaea.stock
        bacterial_meal = basic_meal * (
            sun * _share(bacteria, 0.18 * archaea) + (1 - sun) * _share(0.18 * bacteria, archaea)
        )
        archaeal_meal = basic_meal - bacterial_meal
        self.bacteria.stock = 0.96 * bacteria + bacterial_meal
        self.archaea.stock = 0.96 * archaea + archaeal_meal
        if archaea == 0 and bacteria > 0:
            self.alternate_wait, self.bacteria.stock = self._bud(
                self.alternate_wait,
                bacterial_meal * (1 - sun),
                self.bacteria.stock,
                self.archaea,
                year,
            )
        elif bacteria == 0 and archaea > 0:
            self.alternate_wait, self.archaea.stock = self._bud(
                self.alternate_wait,
                archaeal_meal * sun,
                self.archaea.stock,
                self.bacteria,
                year,
            )

        self.litter = 0.72 * self.litter + 0.25 * (0.04 * opening + 0.09 * tissue)
        prey = self.bacteria.stock + self.archaea.stock
        if reproducing_complex:
            self.grazer_wait, complex_stock = self._bud(
                self.grazer_wait,
                complex_meal * prey / (0.001 + prey),
                complex_stock,
                self.protists,
                year,
            )
            self.decomposer_wait, complex_stock = self._bud(
                self.decomposer_wait,
                complex_meal * self.litter / (0.0005 + self.litter),
                complex_stock,
                self.fungi,
                year,
            )
        self.litter += 0.25 * 0.075 * complex_stock
        eaten = min(0.012 * prey, self.protists.stock * 0.62 * prey / (0.0003 + prey))
        bacterial_loss = eaten * _share(self.bacteria.stock, self.archaea.stock)
        self.bacteria.stock -= bacterial_loss
        self.archaea.stock -= eaten - bacterial_loss
        decomposed = min(
            self.litter, self.fungi.stock * 0.52 * self.litter / (0.00004 + self.litter)
        )
        self.litter -= decomposed
        self.protists.stock = 0.91 * self.protists.stock + 0.40 * eaten
        self.fungi.stock = 0.925 * self.fungi.stock + 0.42 * decomposed
        for population in self.populations:
            population.check(year)
        return self.bacteria.stock + self.archaea.stock, complex_stock
