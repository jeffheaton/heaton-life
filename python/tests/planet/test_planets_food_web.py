"""Regional field observations preserve which discoveries were made and where."""

import json
from pathlib import Path

from heaton_life.planet import PlanetConfig, load_starter
from heaton_life.planet.simulator.food_web import PlanetsFoodWeb
from heaton_life.planet.simulator.inheritance import (
    PlanetsInheritance,
    PlanetsInheritanceTrait,
)


def test_inherited_swimmer_reports_the_lesson_that_enabled_its_first_wedge() -> None:
    web = PlanetsFoodWeb.with_coastal_communities(PlanetConfig(bands=2, sectors=4), 7)
    web.inheritance = PlanetsInheritance(
        web.region_count, web.history_seed, web.hunters, web.diversity.animals
    )
    child = web.inheritance.animals[0]
    child.species_id = 2000016
    child.inheritance_trait = PlanetsInheritanceTrait(capacity=child.basal_capacity + 1)
    region = 0
    web.algal_rate[region] = 1
    web.waterline = web.elevation[region] + 0.02
    web.grazer_opening[region] = web.grazers.stock[region] = 0.001
    web.crevices[region].mature_sheltered = 0.0004
    web.crevices[region].opening_sheltered = 0.0004
    child.population.stock[region] = 0.0003
    child.population.established[region] = True
    practice = web.inheritance.wedge_practices[0][region]
    practice.instructor_plus_one = 2
    reports = []
    web.stone_worked.append(reports.append)

    web.feed_inherited_swimmer(child, web.hunters[0], 0, ancestors_fed=False)

    (step,) = reports
    assert step.species_id == child.species_id
    assert step.region == region
    assert step.shaped and step.tool_catch > 0
    assert step.instructor_plus_one == 2 and step.needed_lesson
    assert not step.saw_blocked_food_previously
    assert step.functional_use_intervals == 1
    assert practice.instructor_plus_one == 0 and practice.saw_blocked_food


def test_hunters_forget_only_the_lost_regions_routes() -> None:
    web = PlanetsFoodWeb.with_coastal_communities(PlanetConfig(bands=2, sectors=4), 7)
    web.set_foraging_memory(True)
    hunter = web.hunters[0]
    routes = web.foraging.routes[0]
    routes.last_success[:12] = [23] * 12
    routes.experienced_return[:12] = 0.17
    region = 1
    hunter.population.present[region] = hunter.population.established[region] = True
    hunter.population.raw_occupied = hunter.population.count = 1

    web.commit(hunter.population, hunter.loss, track_failed_origin=True)

    assert routes.last_success[:12] == [23] * 4 + [0] * 4 + [23] * 4
    assert list(routes.experienced_return[:12]) == [0.17] * 4 + [0.0] * 4 + [0.17] * 4


def test_hunting_and_workshop_orders_respect_the_regional_food_budget() -> None:
    path = Path(__file__).resolve().parents[3] / "vectors/planets/mature-sheltered-prey/params.json"
    case = json.loads(path.read_text())
    session = load_starter(case["starter"], seed=case["seed"])
    for row in case["checks"]:
        session.advance_to(session.opening_year + row["elapsed_myr"] * 1_000_000)
        site = next(
            s
            for s in session.world.food_web.societies.settlements
            if s.region == row["region"] and s.species_id == case["fish_species_id"]
        )
        assert site.cooperative_catch == site.cooperative_cost == 0
        assert session.snapshot().intelligent_population == row["intelligent_population"]

    batch = case["food_press"]
    session.advance_to(session.opening_year + batch["elapsed_myr"] * 1_000_000)
    site = next(
        site
        for site in session.world.food_web.societies.settlements
        if site.region == batch["region"] and site.species_id == batch["species_id"]
    )
    assert site.food_press.last_plant_meal > 0
    assert site.food_press.last_prey_meal > 0

    cargo = case["exhausted_freight"]
    session.advance_to(session.opening_year + cargo["elapsed_myr"] * 1_000_000)
    buyer = next(
        site
        for site in session.world.food_web.societies.settlements
        if site.region == cargo["region"] and site.species_id == cargo["species_id"]
    )
    assert buyer.industry.metalworking.conductor_mass == 0
    session.advance_to(session.opening_year + cargo["later_myr"] * 1_000_000)
    assert session.snapshot().intelligent_population == cargo["intelligent_population"]
