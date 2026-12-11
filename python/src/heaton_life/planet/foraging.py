"""Acquisition, neighbor teaching, and measured food recovery for animal populations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from heaton_life.core.detmath import exp

if TYPE_CHECKING:
    from .dynamics import ModeledSpecies


@dataclass
class ForagingPractice:
    skill: list[float]
    learned_year: list[int]
    source_cell: list[int]
    shortage_year: list[int]
    unaided_ratio: list[float]
    aided_ratio: list[float]
    shortage_population_before: list[float]
    shortage_population_after: list[float]

    @classmethod
    def empty(cls, size: int) -> ForagingPractice:
        return cls(
            skill=[0.0] * size,
            learned_year=[-1] * size,
            source_cell=[-1] * size,
            shortage_year=[-1] * size,
            unaided_ratio=[0.0] * size,
            aided_ratio=[0.0] * size,
            shortage_population_before=[0.0] * size,
            shortage_population_after=[0.0] * size,
        )

    def food_adjustment(
        self,
        cell: int,
        population: float,
        primary: float,
        grazed: float,
        demand: float,
        end_year: int,
        recovery: bool,
        record: bool = True,
    ) -> float:
        """Net edible material recovered from prey that was already collected."""
        if population < 1:
            return 0.0
        proficiency = self.skill[cell]
        cost = 0.015 * proficiency * grazed
        base = primary + grazed - cost
        bonus = min(max(0.0, demand - base), 0.30 * proficiency * grazed) if recovery else 0.0
        if record and demand > 0 and base < demand:
            self.shortage_year[cell] = end_year
            self.shortage_population_before[cell] = population
            self.unaided_ratio[cell] = base / demand
            self.aided_ratio[cell] = (base + bonus) / demand
        return bonus - cost

    def advance(
        self,
        animal: ModeledSpecies,
        habitat: list[float],
        adjacent: tuple[tuple[int, ...], ...],
        years: int,
        end_year: int,
        variant: str,
        record: bool = True,
    ) -> None:
        population = animal.species.population
        rates = animal.species.food_rates
        assert population is not None and rates is not None
        previous = self.skill[:]
        size = len(previous)
        decay = exp(-years / 6000)
        intrinsic_rate = 0.00004 + 0.00016 * animal.learning
        permit_teaching = variant not in ("no_exchange", "two_uses_no_exchange")
        for cell, neighbors in enumerate(adjacent):
            count = population[cell]
            supply = rates[cell] + rates[size + cell]
            if count < 1:
                self.skill[cell] = 0.0
                continue
            if count < 10 or habitat[cell] <= 0 or supply <= 0 or variant == "no_learning":
                self.skill[cell] = previous[cell] * decay
                continue
            peak = True
            teacher = -1
            for other in neighbors:
                if population[other] < 10 or habitat[other] <= 0:
                    continue
                if population[other] > count or (population[other] == count and other < cell):
                    peak = False
                if (
                    permit_teaching
                    and previous[other] >= 0.5
                    and (
                        teacher < 0
                        or previous[other] > previous[teacher]
                        or (previous[other] == previous[teacher] and other < teacher)
                    )
                ):
                    teacher = other
            rate = intrinsic_rate if peak or previous[cell] >= 0.5 else 0.0
            if teacher >= 0 and 0.00055 * previous[teacher] > rate:
                rate = 0.00055 * previous[teacher]
            else:
                teacher = -1
            if rate <= 0:
                continue
            demand = rates[2 * size + cell]
            contact = count / (count + 100) * (min(1.0, supply / demand) if demand > 0 else 1.0)
            self.skill[cell] = 1 - (1 - previous[cell]) * exp(-years * contact * rate)
            if record and self.skill[cell] >= 0.5 and self.learned_year[cell] < 0:
                self.learned_year[cell] = end_year
                self.source_cell[cell] = teacher
