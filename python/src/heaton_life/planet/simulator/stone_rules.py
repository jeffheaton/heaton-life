"""Regional Planets ecology and its observers."""

from __future__ import annotations

import copy

import numpy as np

from .food_types import notify
from .tool_types import (
    Community,
    Ground,
    HunterForagingStep,
    Practice,
    StoneWedgeTrial,
    StoneWorkStep,
)


class StoneTrialState:
    def __init__(self, elevation, adjacent):
        self.species = 0
        self.region = 0
        self.can_experiment = False
        self.use_profitable_catch = False
        self.relief = None
        self.visiting_demand = None
        self.practices = None
        self.harvests = None
        size = len(elevation)
        self.relief = np.zeros(size)
        self.visiting_demand = np.zeros(size)
        self.practices = [
            [Practice() for _ in range(size)],
            [Practice() for _ in range(size)],
        ]
        self.harvests = [[None] * size, [None] * size]
        self.update_relief(elevation, adjacent)

    def update_relief(self, elevation, adjacent):
        for i, neighbors in enumerate(adjacent):
            self.relief[i] = max(abs(elevation[i] - elevation[neighbor]) for neighbor in neighbors)


class StoneRules:
    def set_stone_trial(
        self,
        can_experiment,
        species_id=0,
        region=(-1),
        persistent_crevices=True,
        profitable_catch_cue=True,
    ):
        if len(self.hunters) == 0:
            raise RuntimeError("The stone trial requires aquatic hunting species.")
        if species_id < 0:
            raise ValueError("species_id")
        if region < -1 or region >= self.region_count:
            raise ValueError("region")
        if self.stone_trial is None:
            self.stone_trial = StoneTrialState(self.elevation, self.neighbors)
        if persistent_crevices and self.crevices is None:
            self.initialize_crevices(self.stone_trial)
        if not persistent_crevices:
            self.crevices = None
        self.stone_trial.can_experiment = can_experiment
        self.stone_trial.use_profitable_catch = persistent_crevices and profitable_catch_cue
        self.stone_trial.species = species_id
        self.stone_trial.region = region

    def has_stone_practice(self, species_id, region):
        return self.current_stone_practice(species_id, region).functional_use_intervals >= 2

    def has_profitable_stone_practice(self, species_id, region):
        return self.current_stone_practice(species_id, region).profitable_intervals >= 2

    def current_stone_practice(self, species_id, region):
        if region < 0 or region >= self.region_count:
            raise ValueError("region")
        if self.stone_trial is not None and species_id > 0:
            for h in range(len(self.hunters)):
                if self.hunters[h].species_id == species_id and self.hunters[
                    h
                ].population.is_established(region):
                    return self.stone_trial.practices[h][region]
        if self.inheritance is not None and species_id > 0:
            for i in range(len(self.inheritance.wedge_practices)):
                plan_count = len(self.hunters) + len(self.diversity.animals)
                swimmer = self.inheritance.animals[
                    i // len(self.hunters) * plan_count + i % len(self.hunters)
                ]
                if swimmer.species_id == species_id and swimmer.population.is_established(region):
                    return self.inheritance.wedge_practices[i][region]
        return Practice()

    def stone_ground(self, state, i):
        ground = Ground(
            self.depth_at(i) if self.algal_rate[i] > 0 else 0,
            state.relief[i],
            self.region_count,
            self.available_grazer_prey(i),
        )
        if self.crevices is None:
            return ground
        reserve = self.crevices[i]
        # New sheltered biomass is present but becomes available to hunters next interval.
        protected_donor = reserve.mature_sheltered
        open_at_start = max(
            0,
            self.grazer_opening[i] - reserve.opening_sheltered + reserve.habitat_release,
        )
        return ground.with_prey(min(open_at_start, self.mobile_grazers(i)), protected_donor)

    def can_shape(self, trial, h, i):
        hunter = self.hunters[h]
        if (
            (not trial.can_experiment or not hunter.population.established[i])
            or (trial.species != 0 and trial.species != hunter.species_id)
        ) or (trial.region != -1 and trial.region != i):
            return False
        practice = trial.practices[h][i]
        return practice.instructor_plus_one > 0 or self.tries_independently(
            hunter.species_id, i, practice
        )

    def tries_independently(self, species_id, i, previous):
        if previous.profitable_intervals > 0:
            return True
        tick = int(self.year // 1000000)
        salt = (self.history_seed & 4294967295) * 1779033703 + 2773480762
        return self.route_draw(i, tick, species_id, salt) & 3 == 0

    def resolve_stone_ground(self, state, i, ground, first_resident, second_resident, visitors):
        if self.inheritance is not None:
            ground = ground.with_remaining_stones(self.inheritance.stones_shaped[i])
        first = Community(first_resident, first_resident * self.hunters[0].catch_rate[i])
        second = Community(second_resident, second_resident * self.hunters[1].catch_rate[i])
        previous_first = copy.copy(state.practices[0][i])
        previous_second = copy.copy(state.practices[1][i])
        meal = StoneWedgeTrial.resolve(
            ground,
            first,
            second,
            visitors,
            self.can_shape(state, 0, i),
            self.can_shape(state, 1, i),
            state.practices[0][i],
            state.practices[1][i],
            state.use_profitable_catch,
        )
        state.harvests[0][i] = meal.first
        state.harvests[1][i] = meal.second
        for h in range(len(self.hunters)):
            hunter = self.hunters[h]
            if hunter.population.stock[i] <= 0:
                continue
            harvest = state.harvests[h][i]
            if harvest.demonstrated_tool_use and self.first_tool_use_year < 0:
                self.first_tool_use_year = self.year
                self.first_tool_use_species_id = hunter.species_id
                self.first_tool_use_region = i
            if harvest.demonstrated_profitable_practice and self.first_profitable_practice_year < 0:
                self.first_profitable_practice_year = self.year
                self.first_profitable_practice_species_id = hunter.species_id
                self.first_profitable_practice_region = i
            if self.stone_worked:
                previous = previous_first if h == 0 else previous_second
                needed_lesson = (previous.instructor_plus_one > 0 and harvest.shaped > 0) and (
                    not (
                        previous.saw_blocked_food
                        or (state.use_profitable_catch and previous.previous_wedge_paid)
                    )
                    or not self.tries_independently(hunter.species_id, i, previous)
                )
                notify(
                    self.stone_worked,
                    StoneWorkStep(
                        self.year,
                        hunter.species_id,
                        hunter.population,
                        i,
                        ground,
                        harvest,
                        previous,
                        state.practices[h][i],
                        state.use_profitable_catch,
                        needed_lesson,
                    ),
                )
        return meal

    def feed_stone_hunters(self, trial):
        for i in range(self.region_count):
            ground = self.stone_ground(trial, i)
            for hunter in self.hunters:
                hunter.catch_rate[i] = hunter.attack_rate(
                    self.depth_at(i), ground.exposed_prey, self.region_count
                )
            meal = self.resolve_stone_ground(
                trial,
                i,
                ground,
                self.hunters[0].population.stock[i],
                self.hunters[1].population.stock[i],
                0,
            )
            self.debit_stone_meal(i, meal)
            for h in range(len(self.hunters)):
                hunter = self.hunters[h]
                stock = hunter.population.stock[i]
                harvest = trial.harvests[h][i]
                caught = harvest.ordinary_catch + harvest.sheltered_catch
                self.apply_hunter_catch(hunter, i, caught, 0, harvest.work_cost)
                self.update_hunter_site(hunter, i)
                if stock > 0:
                    notify(
                        self.foraged,
                        HunterForagingStep(
                            self.year, hunter, i, -1, False, -1, stock, caught, 0, 0, 0
                        ),
                    ) if self.foraged else None
                if hunter.population.stock[i] < self.viable_stock:
                    trial.practices[h][i].clear()
