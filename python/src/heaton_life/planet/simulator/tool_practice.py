"""A second paid tool trial on the local clock."""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING, Protocol, cast

from .tool_types import Community, Ground, Practice, StoneWedgeTrial

if TYPE_CHECKING:
    from .animals import PlanetsAnimal, PlanetsDiversity
    from .food_types import AquaticHunter, FoodWebPopulation
    from .inheritance import PlanetsInheritance
    from .population import PlanetsDemography
    from .societies import PlanetsSettlement
    from .stone_rules import StoneTrialState
    from .tool_types import CreviceStockStep, Meal

    class _PracticeWeb(Protocol):
        # Supplied by the regional food web and its existing mixins.
        region_count: int
        year: int
        founder_stock: float
        viable_stock: float
        grazing_yield: float
        grazers: FoodWebPopulation
        algae: FoodWebPopulation
        crevices: list[CreviceStockStep] | None
        stone_trial: StoneTrialState | None
        hunters: list[AquaticHunter]
        diversity: PlanetsDiversity | None
        inheritance: PlanetsInheritance | None
        demography: PlanetsDemography
        first_tool_use_year: int
        first_profitable_practice_year: int
        first_profitable_practice_region: int
        first_profitable_practice_species_id: int
        first_tool_use_region: int
        first_tool_use_species_id: int

        def depth_at(self, region: int) -> float: ...
        def available_grazer_prey(self, region: int) -> float: ...
        def debit_hunter_prey(self, region: int, removed: float) -> None: ...
        def debit_stone_meal(self, region: int, meal: Meal) -> None: ...
        def settlement_residents(
            self, site: PlanetsSettlement
        ) -> tuple[FoodWebPopulation, AquaticHunter | None, PlanetsAnimal | None]: ...


class ToolPractice:
    def paired_catch(
        self, region: int, stock: float, instructors: float, leave: float
    ) -> tuple[float, float]:
        web = cast("_PracticeWeb", self)
        if instructors < 0.002 * stock or web.crevices is None:
            return 0, 0
        pool = web.crevices[region]
        prey = min(web.grazers.stock[region] - leave, pool.mature_sheltered)
        if prey <= 0 or pool.access <= 0:
            return 0, 0
        # One worker flushes the grazer and another catches it.
        team = min(0.12 * stock, 2 * instructors)
        caught = min(prey, team * pool.access * prey / (prey + 0.0003 / web.region_count))
        return caught, 0.035 * team

    def work_shelf_team(self, site: PlanetsSettlement, ration: float) -> None:
        web = cast("_PracticeWeb", self)
        i = site.region
        caught, cost = self.paired_catch(i, site.stock, site.trained_helpers, web.founder_stock)
        surplus = web.grazing_yield * caught - cost
        if surplus <= 0:
            return
        assert web.crevices is not None
        web.crevices[i].mature_sheltered -= caught
        web.debit_hunter_prey(i, caught)
        site.cooperative_catch = caught
        site.cooperative_cost = cost
        site.successful_teams = min(2, site.successful_teams + 1)
        if site.successful_teams >= 2:
            site.local_level = 2
            if web.algae.established[i] and web.algae.stock[i] > web.viable_stock:
                site.broodstock_added = min(0.3 * caught, surplus / web.grazing_yield)
                site.nursery += site.broodstock_added
                surplus -= web.grazing_yield * site.broodstock_added
        site.reserve = min(3 * ration, site.reserve + surplus)

    def repeat_wedge(
        self,
        site: PlanetsSettlement,
        hunter: AquaticHunter | None,
        animal: PlanetsAnimal | None,
        ration: float,
        *,
        instructor: bool = False,
    ) -> None:
        web = cast("_PracticeWeb", self)
        i = site.region
        trial = web.stone_trial
        assert trial is not None
        if (
            web.crevices is None
            or not trial.can_experiment
            or not trial.use_profitable_catch
            or trial.species not in (0, site.species_id)
            or trial.region not in (-1, i)
        ):
            return
        prey = min(
            web.crevices[i].mature_sheltered, web.available_grazer_prey(i) - web.founder_stock
        )
        if prey <= 0:
            return
        assert trial.relief is not None and trial.practices is not None
        slot = site.slot // web.region_count
        if hunter is not None:
            practices = trial.practices[slot]
        else:
            assert web.diversity is not None and web.inheritance is not None
            plans = len(web.hunters) + len(web.diversity.animals)
            practices = web.inheritance.wedge_practices[
                (slot // plans - 1) * len(web.hunters) + slot % plans
            ]
        practice = copy.copy(practices[i])
        if instructor:
            # Immigrants have used a wedge at home, but must earn a local meal to teach it.
            practice.instructor_plus_one = i + 1
            practice.functional_use_intervals = 1
            practice.profitable_intervals = 1
        elif practice.functional_use_intervals != 1 or not practice.previous_wedge_paid:
            return
        ground = Ground(web.depth_at(i), trial.relief[i], web.region_count, prey)
        meal = StoneWedgeTrial.resolve(
            ground.with_prey(0, prey),
            Community(site.stock, 0),
            Community(0, 0),
            0,
            True,
            False,
            practice,
            Practice(),
        )
        tool = meal.first
        if not tool.demonstrated_profitable_practice:
            return
        practices[i] = practice
        web.debit_stone_meal(i, meal)
        if web.first_profitable_practice_year < 0:
            web.first_profitable_practice_year = web.year
            web.first_profitable_practice_species_id = site.species_id
            web.first_profitable_practice_region = i
        teacher = hunter if hunter is not None else animal
        assert teacher is not None
        learning = teacher.learning
        self.teach_tool(site, ration, learning, tool.shaped, tool.sheltered_catch, tool.net_gain)

    def teach_tool(
        self,
        site: PlanetsSettlement,
        ration: float,
        learning: float,
        effort: float,
        food: float,
        net: float,
    ) -> None:
        web = cast("_PracticeWeb", self)
        site.tool_effort = effort
        site.tool_harvest = food
        site.working_tool_uses = 2
        site.local_level = 1
        if web.first_tool_use_year < 0:
            web.first_tool_use_year = web.year
            web.first_tool_use_region = site.region
            web.first_tool_use_species_id = site.species_id
        pop, _, _ = web.settlement_residents(site)
        for row in web.demography.cohorts.get(pop, ()):
            if row.species_id == site.species_id:
                row.intelligent = True
        site.apprentices = min(effort * learning, 0.25 * net / 0.04)
        site.teaching_effort = 0.04 * site.apprentices
        site.trained_helpers += site.apprentices
        site.reserve = min(3 * ration, site.reserve + net - site.teaching_effort)
