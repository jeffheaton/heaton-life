"""Regional whole-animal headcounts carried alongside the food web's biomass stocks."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from heaton_life.core import detmath

from ..demography import GROUPS
from ..summation import ordered_sum
from .food_types import shore_grazer_id

_GENERATION_YEARS = dict(zip(GROUPS[6:], (1, 4, 3, 9, 4, 12), strict=True))


@dataclass(frozen=True)
class PlanetsPopulationSnapshot:
    species_id: int
    name: str
    group: str
    individuals: int
    intelligent: bool


def _rounded(values):
    return np.floor(values + 0.5).astype(np.int64)


def _distribute(total, weights):
    """Apportion a surveyed total exactly, resolving ties by regional index."""
    result = np.zeros(len(weights), dtype=np.int64)
    weight = ordered_sum(float(w) for w in weights)
    if total <= 0:
        return result
    if weight <= 0:
        raise ValueError("A surveyed population needs an occupied habitat.")
    shares = total * (np.asarray(weights) / weight)
    result[:] = np.floor(shares)
    remaining = total - int(result.sum())
    if remaining:
        order = np.argsort(-(shares - result), kind="stable")
        result[order[:remaining]] += 1
    return result


class PopulationCohort:
    def __init__(self, pop, species_id, name, group, size, survey=None):
        self.species_id = species_id
        self.group = group
        self.name = name
        self.intelligent = bool(survey and survey.intelligent)
        self.birth = pop.births
        self.previous = np.zeros_like(pop.stock)
        self.counts = np.zeros(len(pop.stock), dtype=np.int64)
        self.share = None
        self.scale = 1.0e12 / (size * size * size) if size > 0 else 0.0
        self.survey_stock = None
        self.template = survey
        self.surveyed = survey is not None

    def observe(self, region):
        count = int(self.counts.sum()) if region is None else int(self.counts[region])
        return PlanetsPopulationSnapshot(
            self.species_id, self.name, self.group, count, self.intelligent
        )

    def update(self, native, elapsed, shock=False, settled=()):
        stock = native if self.share is None else native * self.share
        if self.group not in _GENERATION_YEARS:
            return
        capacity = stock * self.scale
        counts = self.counts
        if shock:
            reduced = (self.previous > 0) & (native < self.previous)
            counts[reduced] = _rounded(counts[reduced] * (native[reduced] / self.previous[reduced]))
            counts[stock <= 0] = 0
        else:
            # Residents of continuing settlements have already evolved up to this date.
            keep = [i for i in settled if counts[i] > 0 and stock[i] > 0]
            retained = counts[keep]
            generation = 25 if self.intelligent else _GENERATION_YEARS[self.group]
            memory = detmath.exp(-elapsed / (4 * generation))
            if memory == 0:
                counts[:] = _rounded(capacity)
            else:
                occupied = (counts > 0) & (capacity > 0)
                next_counts = _rounded(capacity)
                n = counts[occupied]
                next_counts[occupied] = _rounded(
                    n / (memory + (n / capacity[occupied]) * (1 - memory))
                )
                counts[:] = next_counts
            counts[keep] = retained
        self.previous[:] = native


class PlanetsDemography:
    def __init__(self):
        self.cohorts = {}
        self.year = 0

    def seed_survey(self, pop, species_id, template, stock):
        cohort = PopulationCohort(pop, species_id, template.name, template.group, 0, template)
        cohort.survey_stock = np.array(stock, dtype=float)
        self.cohorts.setdefault(pop, []).append(cohort)

    def finish_survey(self, web, year):
        for body in web.impact_populations():
            pop = body.population
            rows = self.cohorts.get(pop)
            if not rows:
                continue
            initial = np.zeros(len(pop.stock))
            for row in rows:
                initial += row.survey_stock
            total = ordered_sum(float(x) for x in initial)
            for row in rows:
                template, stock = row.template, row.survey_stock
                if len(rows) > 1:
                    fraction = ordered_sum(float(x) for x in stock) / total if total else 0
                    row.share = np.divide(
                        stock, initial, out=np.full(len(stock), fraction), where=initial > 0
                    )
                local = pop.stock if row.share is None else pop.stock * row.share
                row.previous[:] = pop.stock
                row.survey_stock = row.template = None
                if body.producer:
                    continue
                total_stock = ordered_sum(float(x) for x in local)
                row.scale = (
                    template.individuals / total_stock
                    if template.individuals is not None and total_stock > 0
                    else 1e12 / (body.size * body.size * body.size)
                )
                if template.regional_individuals is not None:
                    row.counts[:] = _rounded(np.asarray(template.regional_individuals))
                    row.scale = np.divide(
                        row.counts,
                        local,
                        out=np.full(len(stock), row.scale),
                        where=(local > 0) & (row.counts > 0),
                    )
                elif template.individuals is not None:
                    row.counts[:] = _distribute(math.floor(template.individuals + 0.5), stock)
                else:
                    row.counts[:] = _rounded(local * row.scale)
        self.year = year

    @staticmethod
    def species_id(web, body):
        if body.hunter is not None:
            return body.hunter.species_id
        if body.animal is not None:
            return body.animal.species_id
        if body.population is web.grazers:
            return web.grazer_species_id
        return shore_grazer_id(body.population)

    def update(self, web, year, shock=False):
        if web.societies is None:
            return
        intelligent = set()
        settled = {}
        for site in web.societies.settlements:
            if site.peak_level >= 1 or site.current_level >= 1:
                intelligent.add(site.species_id)
                if not shock:
                    settled.setdefault(site.species_id, []).append(site.region)
        elapsed = max(0, year - self.year)
        for body in web.impact_populations():
            pop = body.population
            rows = self.cohorts.get(pop)
            if rows and rows[0].birth != pop.births:
                del self.cohorts[pop]
                rows = None
            if not pop.raw_occupied:
                self.cohorts.pop(pop, None)
                continue
            if body.producer and rows is None:
                continue
            if rows is None:
                species_id = self.species_id(web, body)
                rows = [
                    PopulationCohort(
                        pop, species_id, f"{body.group} #{species_id}", body.group, body.size
                    )
                ]
                self.cohorts[pop] = rows
            for row in rows:
                if row.species_id in intelligent:
                    row.intelligent = True
                row.update(
                    pop.stock,
                    elapsed,
                    shock,
                    settled.get(row.species_id, ()) if row.intelligent else (),
                )
        self.year = year
        if web.earthworks:
            web.finish_passages()

    def move(self, pop, source):
        for row in self.cohorts.get(pop, ()):
            for values in (row.previous, row.counts, row.share, row.scale):
                if isinstance(values, np.ndarray):
                    values[:] = values[source]

    def drought_exposure(self, pop, region, protected_species, raw_retained):
        """Apply wild losses without exposing the settled members of a shared stock."""
        rows = self.cohorts[pop]
        if len(rows) == 1:
            return
        total = ordered_sum(
            row.share[region] * (1.0 if row.species_id in protected_species else raw_retained)
            for row in rows
        )
        pop.stock[region] *= total
        for row in rows:
            sheltered = row.species_id in protected_species
            row.share[region] *= (1.0 if sheltered else raw_retained) / total
            if not sheltered:
                row.counts[region] = math.floor(row.counts[region] * raw_retained + 0.5)
            row.previous[region] = pop.stock[region]

    def lose_settled_residents(self, web, site, before, deaths):
        """Debit only this species' regional biomass and prevent a second shock debit."""
        if deaths <= 0:
            return
        region = site.region
        pop = web.settlement_population(site)
        rows = self.cohorts[pop]
        row = next(c for c in rows if c.species_id == site.species_id)
        retained = (before - deaths) / before
        row.counts[region] = before - deaths
        share = row.share[region] if row.share is not None else 1.0
        total_retained = retained if len(rows) == 1 else 1 - share * (1 - retained)
        pop.stock[region] *= total_retained
        for cohort in rows:
            if cohort.share is not None and total_retained > 0:
                cohort.share[region] *= (retained if cohort is row else 1.0) / total_retained
            cohort.previous[region] = pop.stock[region]
        site.stock *= retained
        site.trained_helpers *= retained
        site.apprentices *= retained

    def settlement_cohort(self, web, site):
        pop = web.settlement_population(site)
        row = next((r for r in self.cohorts.get(pop, ()) if r.species_id == site.species_id), None)
        return pop, row

    @staticmethod
    def _species_biomass(pop, row, region):
        share = row.share[region] if row.share is not None else 1.0
        return pop.stock[region] * share

    def settlement_capacity(self, web, site):
        pop, row = self.settlement_cohort(web, site)
        if row is None:
            return 0.0
        i = site.region
        scale = row.scale[i] if isinstance(row.scale, np.ndarray) else row.scale
        return self._species_biomass(pop, row, i) * scale

    def _move_biomass(self, pop, row, region, delta, *, founding):
        """Adjust local shares. Ordinary relief moves preserve existing plot capacities."""
        before = pop.stock[region]
        after = before + delta
        original = self._species_biomass(pop, row, region)
        if not founding:
            if not isinstance(row.scale, np.ndarray):
                row.scale = np.full(len(pop.stock), row.scale, dtype=float)
            capacity = original * row.scale[region]
        for other in self.cohorts[pop]:
            if other.share is not None:
                biomass = before * other.share[region] + (delta if other is row else 0.0)
                other.share[region] = biomass / after
            other.previous[region] = after
        pop.stock[region] = after
        remaining = original + delta
        if not founding and remaining > 0:
            row.scale[region] = capacity / remaining

    def move_settled_residents(self, web, source, target, people, *, founding=False):
        """Relocate whole residents with their own food, biomass and teaching staff."""
        origin, departing = self.settlement_cohort(web, source)
        destination, arriving = self.settlement_cohort(web, target)
        i, j = source.region, target.region
        fraction = people / int(departing.counts[i])
        biomass = self._species_biomass(origin, departing, i) * fraction
        site_mass = biomass if founding else source.stock * fraction
        food_from, food_to = source.household_food, target.household_food
        food = food_from * site_mass
        to_stock = target.stock
        self._move_biomass(origin, departing, i, -biomass, founding=founding)
        self._move_biomass(destination, arriving, j, biomass, founding=founding)
        if founding and isinstance(departing.scale, np.ndarray):
            # Preserve local capacity and bring the travelers' share from home.
            arriving.scale[j] = (
                (to_stock * arriving.scale[j] + biomass * departing.scale[i]) / (to_stock + biomass)
                if to_stock > 0
                else departing.scale[i]
            )
        departing.counts[i] -= people
        arriving.counts[j] += people
        helpers, apprentices = source.trained_helpers * fraction, source.apprentices * fraction
        source.trained_helpers -= helpers
        target.trained_helpers += helpers
        source.apprentices -= apprentices
        target.apprentices += apprentices
        source.stock -= site_mass
        target.stock += site_mass
        source.household_food = food_from
        target.household_food = (to_stock * food_to + food) / target.stock
        return biomass, food

    def populations(self, region=None, *, intelligent_only=False):
        rows = []
        for cohorts in self.cohorts.values():
            for cohort in cohorts:
                if cohort.group not in _GENERATION_YEARS or (
                    intelligent_only and not cohort.intelligent
                ):
                    continue
                row = cohort.observe(region)
                if row.individuals:
                    rows.append(row)
        return tuple(sorted(rows, key=lambda r: r.species_id))

    def count_species(self, receipt, region=None):
        for pop, rows in self.cohorts.items():
            if not rows or not rows[0].surveyed:
                continue
            present = pop.raw_occupied if region is None else pop.stock[region] > 0
            if present:
                old = receipt.groups[rows[0].group]
                old.living_species_before -= 1
                for row in rows:
                    fraction = row.share if row.share is not None else 1
                    occupied = (
                        np.any(pop.stock * fraction > 0)
                        if region is None
                        else pop.stock[region] * (row.share[region] if row.share is not None else 1)
                        > 0
                    )
                    if occupied:
                        receipt.groups[row.group].living_species_before += 1

    def inhabitants(self, web, site):
        for row in self.cohorts.get(web.settlement_population(site), ()):
            if row.species_id == site.species_id:
                return int(row.counts[site.region])
        return 0
