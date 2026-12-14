"""Regional Planets ecology and its observers."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from enum import Enum


class Ground:
    def with_prey(self, exposed: float, sheltered: float) -> Ground:
        ground = copy.copy(self)
        ground.exposed_prey = exposed
        ground.sheltered_prey = sheltered
        return ground

    def with_remaining_stones(self, used: float) -> Ground:
        ground = copy.copy(self)
        ground.stone_capacity = max(0.0, self.stone_capacity - used)
        return ground

    def __init__(
        self, water_depth_km: float, neighborhood_relief_km: float, region_count: int, prey: float
    ) -> None:
        self.access = 0.0
        self.exposed_prey = 0.0
        self.sheltered_prey = 0.0
        self.stone_capacity = 0.0
        # Coarse depth and relief are proxies for a reachable, rough seafloor.
        # This does not imply the terrain data measured pebbles or crevices.
        self.area_units = region_count
        shallow = max(0, 1 - water_depth_km / 0.2) if water_depth_km > 0 else 0
        relief = max(0, neighborhood_relief_km)
        self.access = shallow * relief / (relief + 0.25)
        self.sheltered_prey = prey * (0.6 * self.access)
        self.exposed_prey = prey - self.sheltered_prey
        # Loose pieces available to this community over a full interval, expressed
        # as the amount of handler biomass they can equip with replaceable wedges.
        self.stone_capacity = 0.003 * self.access / region_count

    @property
    def shelter_fraction(self) -> float:
        return 0.6 * self.access


class Practice:
    def __init__(self) -> None:
        self.saw_blocked_food = False
        self.previous_wedge_paid = False
        self.functional_use_intervals = 0
        self.profitable_intervals = 0
        self.instructor_plus_one = 0

    def clear(self):
        self.__init__()


class Community:
    def __init__(self, resident_effort: float, open_demand: float) -> None:
        self.resident_effort = resident_effort
        self.open_demand = open_demand


class Harvest:
    def __init__(
        self,
        ordinary_catch: float,
        shaped: float,
        sheltered_catch: float,
        counterfactual_catch: float,
        previous: Practice,
    ) -> None:
        self.demonstrated_tool_use = False
        self.demonstrated_profitable_practice = False
        self.ordinary_catch = ordinary_catch
        self.counterfactual_catch = counterfactual_catch
        self.shaped = shaped
        self.work_cost = StoneWedgeTrial.shaping_cost * shaped
        self.sheltered_catch = sheltered_catch
        # Marginal payoff against ordinary hunting by all consumers on this same donor
        # in this exact state; the matched full-history experiment estimates lasting effects.
        self.net_gain = (
            StoneWedgeTrial.feeding_yield
            * (ordinary_catch + sheltered_catch - counterfactual_catch)
            - self.work_cost
        )
        functional = shaped > 0 and sheltered_catch > 0
        self.demonstrated_tool_use = functional and previous.functional_use_intervals == 1
        self.demonstrated_profitable_practice = (
            functional and self.net_gain > 0
        ) and previous.profitable_intervals == 1


class Meal:
    def __init__(
        self,
        first: Harvest,
        second: Harvest,
        visitor_scale: float,
        visitors: float,
        sheltered_taken: float,
    ) -> None:
        self.first = first
        self.second = second
        self.visitor_scale = visitor_scale
        self.sheltered_taken = sheltered_taken
        self.removed = (
            visitors * visitor_scale
            + first.ordinary_catch
            + second.ordinary_catch
            + sheltered_taken
        )


class StoneWedgeTrial:
    feeding_yield = 0.4
    handling_share = 0.25
    shaping_cost = 0.025

    @staticmethod
    def share(available: float, requested: float) -> float:
        return available / requested if requested > available else 1

    @staticmethod
    def stone_request(
        community: Community,
        practice: Practice,
        ground: Ground,
        enabled: bool,
        use_profitable_catch: bool,
    ) -> float:
        return (
            StoneWedgeTrial.handling_share * community.resident_effort
            if (
                (
                    enabled
                    and (
                        (practice.instructor_plus_one > 0 or practice.saw_blocked_food)
                        or (use_profitable_catch and practice.previous_wedge_paid)
                    )
                )
                and ground.access > 0
            )
            and ground.sheltered_prey > 0
            else 0
        )

    @staticmethod
    def open_request(community: Community, shaping: float) -> float:
        return (
            community.open_demand * (1 - shaping / community.resident_effort)
            if community.resident_effort > 0
            else 0
        )

    @staticmethod
    def wedge_request(ground: Ground, shaping: float) -> float:
        # Only prey actually sheltered here can be dislodged by a newly shaped wedge.
        density = ground.sheltered_prey * ground.area_units
        return shaping * 0.9 * ground.access * density / (0.0006 + density)

    @staticmethod
    def finish(
        practice: Practice,
        community: Community,
        ground: Ground,
        open_catch: float,
        shaping: float,
        extra: float,
        ordinary_scale: float,
    ) -> Harvest:
        outcome = Harvest(
            open_catch, shaping, extra, community.open_demand * ordinary_scale, practice
        )
        # A tool can do its job yet cost more to use than the food it adds. Keep the evidence distinct.
        if (shaping > 0 and extra > 0) and practice.functional_use_intervals < 2:
            practice.functional_use_intervals += 1
        # A profitable meal is a fresh cue for the next interval at this site. Overwriting
        # the cue here also forgets it after a missed, empty, or unprofitable attempt.
        practice.instructor_plus_one = 0
        practice.previous_wedge_paid = (shaping > 0 and extra > 0) and outcome.net_gain > 0
        if practice.previous_wedge_paid and practice.profitable_intervals < 2:
            practice.profitable_intervals += 1
        # Ordinary foraging provides a separate cue when it encounters sheltered prey.
        practice.saw_blocked_food = ground.sheltered_prey > 0 and community.open_demand > 0
        return outcome

    @staticmethod
    def resolve(
        ground: Ground,
        first: Community,
        second: Community,
        visiting_open_demand: float,
        first_can_try: bool,
        second_can_try: bool,
        first_practice: Practice,
        second_practice: Practice,
        use_profitable_catch: bool = True,
    ) -> Meal:
        ordinary_scale = StoneWedgeTrial.share(
            ground.exposed_prey,
            first.open_demand + second.open_demand + visiting_open_demand,
        )
        shape_a = StoneWedgeTrial.stone_request(
            first, first_practice, ground, first_can_try, use_profitable_catch
        )
        shape_b = StoneWedgeTrial.stone_request(
            second, second_practice, ground, second_can_try, use_profitable_catch
        )
        stones = StoneWedgeTrial.share(ground.stone_capacity, shape_a + shape_b)
        shape_a *= stones
        shape_b *= stones
        open_a = StoneWedgeTrial.open_request(first, shape_a)
        open_b = StoneWedgeTrial.open_request(second, shape_b)
        open_scale = StoneWedgeTrial.share(
            ground.exposed_prey, open_a + open_b + visiting_open_demand
        )
        wedge_a = StoneWedgeTrial.wedge_request(ground, shape_a)
        wedge_b = StoneWedgeTrial.wedge_request(ground, shape_b)
        requested = wedge_a + wedge_b
        sheltered_scale = StoneWedgeTrial.share(ground.sheltered_prey, requested)
        return Meal(
            StoneWedgeTrial.finish(
                first_practice,
                first,
                ground,
                open_a * open_scale,
                shape_a,
                wedge_a * sheltered_scale,
                ordinary_scale,
            ),
            StoneWedgeTrial.finish(
                second_practice,
                second,
                ground,
                open_b * open_scale,
                shape_b,
                wedge_b * sheltered_scale,
                ordinary_scale,
            ),
            open_scale,
            visiting_open_demand,
            min(ground.sheltered_prey, requested),
        )


class StoneWorkStep:
    def lesson_enabled_attempt(self):
        return self.needed_lesson

    def wedge_instructor_region(self):
        return self.instructor_plus_one - 1

    def has_profitable_catch_cue(self):
        return self.profitable_catch_cue

    def __init__(
        self,
        year,
        species_id,
        population,
        region,
        ground,
        harvest,
        previous,
        practice,
        use_profitable_catch,
        lesson_enabled_attempt,
    ):
        self.year = year
        self.species_id = species_id
        self.region = region
        self.established_at_start = population.established[region]
        self.opening_stock = population.stock[region]
        self.ground_access = ground.access
        self.stone_capacity = ground.stone_capacity
        self.exposed_prey = ground.exposed_prey
        self.sheltered_prey = ground.sheltered_prey
        self.ordinary_catch = harvest.ordinary_catch
        self.counterfactual_catch = harvest.counterfactual_catch
        self.tool_effort = harvest.shaped
        self.work_cost = harvest.work_cost
        self.tool_catch = harvest.sheltered_catch
        self.net_gain = harvest.net_gain
        self.saw_blocked_food_previously = previous.saw_blocked_food
        self.instructor_plus_one = previous.instructor_plus_one
        self.needed_lesson = lesson_enabled_attempt
        self.profitable_catch_cue = use_profitable_catch and previous.previous_wedge_paid
        self.functional_use_intervals = practice.functional_use_intervals
        self.profitable_intervals = practice.profitable_intervals
        self.demonstrated_tool_use = harvest.demonstrated_tool_use
        self.demonstrated_profitable_practice = harvest.demonstrated_profitable_practice

    @property
    def eligible_ground(self):
        return self.ground_access > 0

    @property
    def shaped(self):
        return self.tool_effort > 0


class HunterForagingStep:
    def __init__(
        self,
        year,
        hunter,
        region,
        destination,
        used_memory,
        previous_visit,
        opening_stock,
        local_catch,
        away_catch,
        away_effort,
        travel_cost,
    ):
        self.year = year
        self.species_id = hunter.species_id
        self.region = region
        self.destination = destination
        self.used_memory = used_memory
        self.established_at_start = hunter.population.established[region]
        self.last_successful_visit_year = previous_visit
        self.opening_stock = opening_stock
        self.stock_after_feeding = hunter.population.stock[region]
        self.local_catch = local_catch
        self.away_catch = away_catch
        self.away_effort = away_effort
        self.travel_cost = travel_cost


class WedgeLesson:
    def __init__(self, year, species_id, teacher, learner, contact, mass, taught):
        self.year = year
        self.species_id = species_id
        self.teacher_region = teacher
        self.learner_region = learner
        self.contact = contact
        self.traveling_biomass = mass
        self.taught = taught


@dataclass(slots=True)
class CreviceStockStep:
    opening_sheltered: float = 0.0
    maintenance_loss: float = 0.0
    habitat_release: float = 0.0
    new_sheltered: float = 0.0
    taken_by_tools: float = 0.0
    cutoff_loss: float = 0.0
    mature_sheltered: float = 0.0
    exposed: float = 0.0
    access: float = 0.0

    @property
    def sheltered(self) -> float:
        return self.mature_sheltered + self.new_sheltered


class WedgeContact(str, Enum):
    MIGRATION = "Migration"
    FORAGING_VISIT = "ForagingVisit"
