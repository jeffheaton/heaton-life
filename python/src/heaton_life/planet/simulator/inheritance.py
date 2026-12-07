"""Inherited body plans, juvenile development and the food used to teach a new skill."""

from __future__ import annotations

import math
from copy import copy
from dataclasses import dataclass

import numpy as np

from .animals import PlanetsAnimal
from .food_types import notify
from .tool_types import Community, Practice, StoneWedgeTrial, StoneWorkStep


@dataclass(slots=True)
class PlanetsInheritanceTrait:
    parent_capacity: int = 0
    capacity: int = 0
    year: int = 0
    region: int = 0
    founder_biomass: float = 0.0
    parent_stock_before: float = 0.0
    development_cost: float = 0.0
    food_paid: float = 0.0
    food_unlocked: float = 0.0


class PlanetsInheritance:
    def __init__(self, n, seed, swimmers, land):
        self.animals = []
        self.shelf_brood = np.zeros(n)
        self.stones_shaped = np.zeros(n)
        self.wedge_practices = []
        self.ensure_two_generations(n, seed, swimmers, land)

    def ensure_two_generations(self, n, seed, swimmers, land):
        plans = len(swimmers) + len(land)
        if len(self.animals) == 2 * plans:
            return
        existing = len(self.animals)
        practices = len(self.wedge_practices)
        self.animals.extend([0] * (2 * plans - len(self.animals)))
        self.wedge_practices.extend([0] * (2 * len(swimmers) - len(self.wedge_practices)))
        for i in range(practices, len(self.wedge_practices)):
            self.wedge_practices[i] = [Practice() for _ in range(n)]
        for slot in range(existing, len(self.animals)):
            index = len(land) + slot
            plan = slot % plans
            if plan < len(swimmers):
                a = swimmers[plan]
                self.animals[slot] = PlanetsAnimal(
                    index,
                    -1,
                    n,
                    seed,
                    a.group,
                    a.trait,
                    a.diet,
                    a.body_size,
                    0,
                    0,
                    0,
                    a.movement_fraction,
                    a.upkeep,
                    a.manipulation,
                    a.learning,
                )
            else:
                a = land[plan - len(swimmers)]
                self.animals[slot] = PlanetsAnimal(
                    index,
                    plan - len(swimmers),
                    n,
                    seed,
                    a.group,
                    a.trait,
                    a.diet,
                    a.body_size,
                    a.plant_diet,
                    a.moisture_tolerance,
                    a.cold_tolerance,
                    a.movement_rate,
                    a.upkeep,
                    a.manipulation,
                    a.learning,
                )

    @property
    def has_living_stock(self):
        for a in self.animals:
            if a.population.raw_occupied > 0:
                return True
        return False


class InheritanceRules:
    @staticmethod
    def development_cost(body_size, extra_steps):
        return 0.01 * extra_steps * (1 + 0.22 / math.sqrt(body_size))

    @staticmethod
    def charge_development(animal, stock, gain):
        trait = animal.inheritance_trait
        if trait is None:
            return gain
        paid = min(max(0, stock + gain), stock * trait.development_cost)
        trait.food_paid += paid
        return gain - paid

    def sequence_meal(self, animal, access, food, workers):
        steps = animal.sequence_capacity - animal.basal_capacity
        work = 0.14 * steps * animal.manipulation * access * workers
        return self.grazer_intake(0.18 * food, work * food / (food + 4 * self.founder_stock), True)

    def advance_inheritance(self, land):
        if self.inheritance is None:
            if (
                not land.has_living_stock and self.hunters[0].population.count == 0
            ) and self.hunters[1].population.count == 0:
                return
            self.inheritance = PlanetsInheritance(
                self.region_count, self.history_seed, self.hunters, land.animals
            )
        self.inheritance.ensure_two_generations(
            self.region_count, self.history_seed, self.hunters, land.animals
        )
        plans = len(self.hunters) + len(land.animals)
        for slot in range(len(self.inheritance.animals)):
            daughter = self.inheritance.animals[slot]
            if daughter.population.raw_occupied > 0:
                continue
            plan = slot % plans
            hunter = self.hunters[plan] if slot == plan and plan < len(self.hunters) else None
            relative = (
                self.inheritance.animals[plan]
                if slot >= plans
                else land.animals[plan - len(self.hunters)]
                if hunter is None
                else None
            )
            parent = hunter.population if hunter is not None else relative.population
            if parent.count == 0:
                continue
            offspring = (
                relative.reproduction
                if hunter is None
                else self.inheritance.shelf_brood
                if hunter.shelf
                else land.fish_reproduction
            )
            parent_capacity = (
                relative.sequence_capacity if relative is not None else daughter.basal_capacity
            )
            self.bud_learner(
                daughter,
                parent,
                hunter.species_id if hunter is not None else relative.species_id,
                parent_capacity,
                offspring,
                slot,
                plans,
            )

    def feed_inherited_swimmers(self, ancestors_fed):
        state = self.inheritance
        if state is None:
            return
        plans = len(self.hunters) + len(self.diversity.animals)
        generations = len(state.animals) // plans
        first = int(self.year // 1000000 // 2 % generations)
        for g in range(generations):
            for h in range(len(self.hunters)):
                generation = (first + g) % generations
                animal = state.animals[generation * plans + h]
                if animal.population.raw_occupied > 0:
                    self.feed_inherited_swimmer(
                        animal,
                        self.hunters[h],
                        generation * len(self.hunters) + h,
                        ancestors_fed,
                    )

    def bud_learner(self, daughter, parent, parent_id, parent_capacity, offspring, slot, plans):
        pop = daughter.population
        total = 0
        for i in range(self.region_count):
            available = (
                min(0.25 * parent.stock[i], offspring[i])
                if parent.established[i] and parent.stock[i] >= 2 * self.founder_stock
                else 0
            )
            daughter.sites[i] = available
            total += available
        if total <= 0:
            return
        # Throughput of actual viable broods determines mutation opportunities. A new
        # independent waiting draw is taken after every birth, including failed daughters.
        pop.opportunity_left -= total / (240 * self.founder_stock)
        if pop.opportunity_left > 0:
            return
        region = self.choose_weighted_site(pop, daughter.sites, total)
        capacity_difference = parent_capacity - daughter.basal_capacity
        extra = 2 if pop.random.uniform() < 0.2 else 1
        daughter.inheritance_trait = PlanetsInheritanceTrait(
            year=self.year,
            region=region,
            parent_capacity=parent_capacity,
            capacity=parent_capacity + extra,
            development_cost=self.development_cost(daughter.body_size, capacity_difference + extra),
            parent_stock_before=parent.stock[region],
            founder_biomass=self.founder_stock,
        )
        parent.stock[region] -= self.founder_stock
        parent.local_growth[region] = max(0, parent.local_growth[region] - self.founder_stock)
        offspring[region] = max(0, offspring[region] - self.founder_stock)
        plan = slot % plans
        if plan < len(self.hunters):
            for practice in self.inheritance.wedge_practices[
                (((slot // plans) * len(self.hunters)) + plan)
            ]:
                practice.clear()
        daughter.parent_id = parent_id
        pop.births += 1
        daughter.species_id = 2000000 + 16 * pop.births + slot
        pop.stock[region] = self.founder_stock
        pop.local_growth[region] = 0
        pop.reset_opportunity()
        self.emit(
            pop,
            region,
            "founder",
            "A brood with longer juvenile development separated from its parent population.",
            daughter,
        )
        self.commit(pop, self.shore.grazers.loss, land_animal=daughter)

    def feed_inherited_swimmer(self, animal, body, h, ancestors_fed):
        pop = animal.population
        trial = self.stone_trial
        practices = self.inheritance.wedge_practices[h]
        for i in range(self.region_count):
            animal.reproduction[i] = 0
            used = trial.harvests[0][i].shaped + trial.harvests[1][i].shaped if ancestors_fed else 0
            ground = self.stone_ground(trial, i).with_remaining_stones(
                used + self.inheritance.stones_shaped[i]
            )
            access = body.attack_rate(self.depth_at(i), ground.exposed_prey, self.region_count)
            animal.suitability[i] = (
                self.grazing_yield * access - animal.upkeep - animal.added_development_cost
            )
            stock = pop.stock[i]
            if stock <= 0:
                practices[i].clear()
                continue
            previous = copy(practices[i]) if self.stone_worked else practices[i]
            independent = self.tries_independently(animal.species_id, i, previous)
            can_try = (
                (
                    (trial.can_experiment and pop.established[i])
                    and (previous.instructor_plus_one != 0 or independent)
                )
                and (trial.species == 0 or trial.species == animal.species_id)
            ) and (trial.region < 0 or trial.region == i)
            resident = Community(stock, stock * access)
            vacant = Practice()
            meal = StoneWedgeTrial.resolve(
                ground,
                resident,
                Community(0.0, 0.0),
                0,
                can_try,
                False,
                practices[i],
                vacant,
                trial.use_profitable_catch,
            )
            tool = meal.first
            self.inheritance.stones_shaped[i] += tool.shaped
            self.debit_stone_meal(i, meal)
            # A practiced sequence can use the shaped stone to extract additional prey.
            # The community must make its own wedge and catch a sheltered animal first.
            extra = 0
            if tool.sheltered_catch > 0 and self.crevices is not None:
                pool = self.crevices[i]
                difficult = min(self.grazers.stock[i], pool.mature_sheltered)
                extra = self.sequence_meal(animal, ground.access, difficult, tool.shaped)
                pool.mature_sheltered -= extra
                pool.taken_by_tools += extra
                self.debit_hunter_prey(i, extra)
                animal.inheritance_trait.food_unlocked += extra
            caught = tool.ordinary_catch + tool.sheltered_catch + extra
            gain = (
                self.grazing_yield * caught - stock * animal.upkeep - tool.work_cost
                if caught > 0
                else -stock
            )
            gain = self.feed_aquatic_settlement(
                self.societies,
                animal.culture_slot,
                animal.species_id,
                animal.group,
                pop,
                animal.upkeep,
                i,
                stock,
                caught,
                tool.work_cost,
                gain,
                practices[i],
                tool,
            )
            gain = self.charge_development(animal, stock, gain)
            if tool.demonstrated_tool_use and self.first_tool_use_year < 0:
                self.first_tool_use_year = self.year
                self.first_tool_use_region = i
                self.first_tool_use_species_id = animal.species_id
            if tool.demonstrated_profitable_practice and self.first_profitable_practice_year < 0:
                self.first_profitable_practice_year = self.year
                self.first_profitable_practice_region = i
                self.first_profitable_practice_species_id = animal.species_id
            if self.stone_worked:
                needed_lesson = (previous.instructor_plus_one > 0 and tool.shaped > 0) and (
                    not independent
                    or not (
                        previous.saw_blocked_food
                        or (trial.use_profitable_catch and previous.previous_wedge_paid)
                    )
                )
                notify(
                    self.stone_worked,
                    StoneWorkStep(
                        self.year,
                        animal.species_id,
                        pop,
                        i,
                        ground,
                        tool,
                        previous,
                        practices[i],
                        trial.use_profitable_catch,
                        needed_lesson,
                    ),
                )
            pop.stock[i] = max(0, stock + gain)
            pop.local_growth[i] = max(0, pop.local_growth[i] + gain)
            animal.reproduction[i] = self.reproductive_output(gain, stock * animal.upkeep)
            if pop.stock[i] < self.viable_stock:
                practices[i].clear()
        if pop.count > 0:
            self.disperse_land(animal, aquatic=True)
        self.commit(pop, body.loss, land_animal=animal)

    @property
    def inherited_animals(self):
        return self.inheritance.animals if self.inheritance is not None else []
