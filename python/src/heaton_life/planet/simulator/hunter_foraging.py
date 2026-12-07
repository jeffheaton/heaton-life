"""Regional Planets ecology and its observers."""

from __future__ import annotations

import numpy as np

from .food_types import notify
from .tool_types import HunterForagingStep


class ForagingState:
    def __init__(self, regions, species):
        self.use_memory = False
        self.focal_species = 0
        self.focal_region = 0
        self.demand = np.zeros(regions)
        self.allocation = np.zeros(regions)
        self.routes = [None] * species
        for i in range(species):
            self.routes[i] = HunterRoutes(regions)


class HunterRoutes:
    def __init__(self, regions):
        self.direction = [0] * regions
        self.effort = np.zeros(regions)
        self.remembered = np.zeros(regions, dtype=bool)
        self.last_success = [0] * (regions * 4)
        self.experienced_return = np.zeros(regions * 4)

    def forget(self, region: int) -> None:
        local_routes = slice(4 * region, 4 * region + 4)
        self.last_success[local_routes] = [0] * 4
        self.experienced_return[local_routes] = 0.0


class HunterForagingRules:
    route_retention_steps = 12
    route_travel_per_effort = 0.024

    def set_foraging_memory(self, enabled, species_id=0, region=(-1)):
        if len(self.hunters) == 0:
            raise RuntimeError("Foraging requires aquatic hunting species.")
        if species_id < 0:
            raise ValueError("species_id")
        if region < -1 or region >= self.region_count:
            raise ValueError("region")
        if self.foraging is None:
            self.foraging = ForagingState(self.region_count, len(self.hunters))
        self.foraging.use_memory = enabled
        self.foraging.focal_species = species_id
        self.foraging.focal_region = region

    def feed_foraging_hunters(self, state):
        tick = int(self.year // 1000000)
        state.demand[:] = [0] * len(state.demand)
        if self.stone_trial is not None:
            self.stone_trial.visiting_demand[:] = [0] * len(self.stone_trial.visiting_demand)
        for i in range(self.region_count):
            prey = (
                self.available_grazer_prey(i)
                if self.stone_trial is None
                else self.stone_ground(self.stone_trial, i).exposed_prey
            )
            for hunter in self.hunters:
                hunter.catch_rate[i] = hunter.attack_rate(self.depth_at(i), prey, self.region_count)
        for h in range(len(self.hunters)):
            hunter = self.hunters[h]
            routes = state.routes[h]
            for home in range(self.region_count):
                stock = hunter.population.stock[home]
                if stock <= 0:
                    continue
                direction = -1
                remembered = False
                hungry = hunter.catch_rate[home] * self.grazing_yield < hunter.upkeep
                # Well-fed communities scout on one of every four steps. The scheduled step
                # in each block is independent of the route choice; food shortages override it.
                block = (tick - 1) // 4
                scout = (tick - 1) % 4 == self.route_draw(
                    home, block, hunter.species_id, 3518319157
                ) & 3
                if self.algal_rate[home] > 0 and (hungry or scout):
                    can_remember = (
                        state.use_memory
                        and (state.focal_species == 0 or state.focal_species == hunter.species_id)
                    ) and (state.focal_region == -1 or state.focal_region == home)
                    (_result, remembered) = self.choose_route(
                        hunter, routes, home, tick, can_remember
                    )
                    direction = _result
                effort = 0
                if direction >= 0:
                    # A hungry population searches farther afield. Both policies send exactly this share
                    # of their own opening biomass and pay the same round-trip cost, even on failed trips.
                    effort = stock * (0.45 if hungry else 0.15)
                    away = self.neighbors[home][direction]
                    request = effort * hunter.catch_rate[away]
                    state.demand[away] += request
                    if self.stone_trial is not None:
                        self.stone_trial.visiting_demand[away] += request
                state.demand[home] += (stock - effort) * hunter.catch_rate[home]
                routes.direction[home] = direction
                routes.effort[home] = effort
                routes.remembered[home] = remembered
        # Residents and visitors of both species compete against exactly one prey budget per destination.
        for i in range(self.region_count):
            prey = self.available_grazer_prey(i)
            if self.stone_trial is None:
                demand = state.demand[i]
                state.allocation[i] = prey / demand if demand > prey else 1
                self.debit_hunter_prey(i, min(prey, demand))
            else:
                meal = self.resolve_stone_ground(
                    self.stone_trial,
                    i,
                    self.stone_ground(self.stone_trial, i),
                    max(
                        0,
                        self.hunters[0].population.stock[i] - state.routes[0].effort[i],
                    ),
                    max(
                        0,
                        self.hunters[1].population.stock[i] - state.routes[1].effort[i],
                    ),
                    self.stone_trial.visiting_demand[i],
                )
                state.allocation[i] = meal.visitor_scale
                self.debit_stone_meal(i, meal)
        for h in range(len(self.hunters)):
            hunter = self.hunters[h]
            routes = state.routes[h]
            for home in range(self.region_count):
                self.update_hunter_site(hunter, home)
                stock = hunter.population.stock[home]
                if stock <= 0:
                    continue
                direction = routes.direction[home]
                effort = routes.effort[home]
                travel = self.route_travel_per_effort * effort
                local = (stock - effort) * hunter.catch_rate[home] * state.allocation[home]
                away = -1
                previous_visit = -1
                caught_away = 0
                if direction >= 0:
                    away = self.neighbors[home][direction]
                    caught_away = effort * hunter.catch_rate[away] * state.allocation[away]
                    edge = home * 4 + direction
                    if routes.last_success[edge] != 0:
                        previous_visit = routes.last_success[edge] * 1000000
                    net = self.grazing_yield * caught_away / effort - self.route_travel_per_effort
                    if net > hunter.upkeep:
                        routes.last_success[edge] = tick
                        routes.experienced_return[edge] = net
                    else:
                        routes.experienced_return[edge] *= 0.5
                stone_work = 0
                if self.stone_trial is not None:
                    harvest = self.stone_trial.harvests[h][home]
                    local = harvest.ordinary_catch + harvest.sheltered_catch
                    stone_work = harvest.work_cost
                self.apply_hunter_catch(hunter, home, local + caught_away, travel, stone_work)
                notify(
                    self.foraged,
                    HunterForagingStep(
                        self.year,
                        hunter,
                        home,
                        away,
                        routes.remembered[home],
                        previous_visit,
                        stock,
                        local,
                        caught_away,
                        effort,
                        travel,
                    ),
                ) if self.foraged else None
                # An immigrant arriving during dispersal cannot inherit a dead resident's route memory.
                if hunter.population.stock[home] < self.viable_stock:
                    routes.forget(home)
                    if self.stone_trial is not None:
                        self.stone_trial.practices[h][home].clear()
        if self.observe_wedge_contacts:
            self.observe_visiting_learners(self.stone_trial, state)

    @staticmethod
    def route_draw(home, time, species_id, salt):
        draw = (
            int(home) * 2654435769 + int(time) * 2246822507 + int(species_id) + int(salt)
            & 4294967295
        )
        draw ^= draw >> 16
        draw = draw * 2146121005 & 4294967295
        return draw ^ draw >> 15

    def choose_route(self, hunter, routes, home, tick, use_memory):
        remembered = False
        adjacent = self.neighbors[home]
        known = -1
        choices = 0
        best = 0
        for d in range(len(adjacent)):
            if self.algal_rate[adjacent[d]] <= 0:
                continue
            choices += 1
            edge = home * 4 + d
            age = tick - routes.last_success[edge]
            if (
                not use_memory or routes.last_success[edge] == 0
            ) or age > self.route_retention_steps:
                continue
            score = (
                routes.experienced_return[edge]
                * (self.route_retention_steps + 1 - age)
                / self.route_retention_steps
            )
            if score > best:
                best = score
                known = d
        if choices == 0:
            return (-1, remembered)
        # Stable exploratory choices depend on identity, location and time only. Route choices
        # never advance a founder's random stream or depend on unobserved prey in a neighboring cell.
        draw = self.route_draw(home, tick, hunter.species_id, 0)
        if known >= 0 and draw & 3 != 0:
            remembered = True
            return (known, remembered)
        choice = int((draw >> 2) % (choices & 4294967295))
        for d in range(len(adjacent)):
            if self.algal_rate[adjacent[d]] > 0:
                if choice == 0:
                    return (d, remembered)
                choice -= 1
        raise RuntimeError("A selected neighboring route disappeared during the feeding interval.")
