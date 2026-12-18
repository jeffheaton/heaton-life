"""Regional field observations preserve which discoveries were made and where."""

import json
import math
from pathlib import Path

import pytest
from solar_fixture import solar_config

from heaton_life.planet import PlanetConfig, PlanetsSession, config_from_dict, load_starter
from heaton_life.planet.simulator.food_web import PlanetsFoodWeb
from heaton_life.planet.simulator.inheritance import (
    PlanetsInheritance,
    PlanetsInheritanceTrait,
)


def test_ground_invertebrate_has_the_living_shore_grazer_as_parent() -> None:
    config = PlanetsSession.create("solar-earth", 20005).initial_conditions
    config.bands, config.sectors = 8, 16
    session = PlanetsSession.create(config, 20005)
    web = session.world.food_web
    births = []
    web.land_species_changed.append(births.append)
    session.advance_to(1_003_000_000)
    (birth,) = (e for e in births if e.kind == "founder" and e.group == "Invertebrates")
    assert (birth.species_id, birth.region, birth.parent_id) == (1_000_016, 56, 4_000_001)
    assert birth.parent_id == web.diversity.animals[0].parent_id
    assert any(p.species_id == birth.parent_id for p in session.snapshot().populations)


def test_surveyed_marine_grazer_uses_its_census_identity_only_for_its_own_origin() -> None:
    session = load_starter("earth-pangaea")
    web = session.world.food_web
    parent = next(p for p in session.snapshot().populations if p.name == "Seafloor bivalve")
    assert web.grazer_species_id == parent.species_id
    # A new founder arrives before the next census refresh.
    web.grazers.births += 1
    assert web.grazer_species_id == 4


def test_a_derived_animal_pays_for_the_founder_of_a_new_body_plan() -> None:
    config = solar_config()
    config.bands, config.sectors = 8, 16
    session = PlanetsSession.create(config, 20050, model=PlanetsSession.ORIGINAL_MODEL)
    web = session.world.food_web
    year = 2_094_000_000
    births = []

    def observe(birth):
        if birth.kind != "founder" or birth.inherited or web.inheritance is None:
            return
        parent = next((a for a in web.inheritance.animals if a.species_id == birth.parent_id), None)
        if parent is None:
            return
        child = next(a for a in web.diversity.animals if a.species_id == birth.species_id)
        assert parent.is_inherited
        assert (parent.group, child.group) == ("Reptiles", "Birds")
        assert child.parent_id == parent.species_id
        assert parent.population.stock[birth.donor_region] == (
            birth.parent_stock_before - birth.donor_debit
        )
        assert child.population.stock[birth.region] == birth.founder_biomass
        assert birth.donor_debit == birth.founder_biomass == 0.0001 / web.region_count
        births.append((birth.year, birth.donor_region, birth.region))

    web.land_species_changed.append(observe)
    session.advance_to(year)
    assert births == [(year, 77, 77)]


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


def test_workshop_delay_and_trade_follow_civilizations_of_the_same_species() -> None:
    session = load_starter("earth-modern")
    web = session.world.food_web
    culture = web.societies
    town = next(s for s in culture.settlements if s.region == 5665)
    neighbor = culture.site_in_region(town, 5664)
    assert neighbor is not None and neighbor.civilization_id != town.civilization_id

    # Only one side of the border funds another shift.
    town.paid_labor = town.paid_cargo = 0.01 * town.stock
    assert web.workshop_delay(town.civilization_id) == 1
    assert web.workshop_delay(neighbor.civilization_id) is None
    partners = []

    def observe_market(year, site):
        if site is town:
            partners.append(culture.site_in_region(town, neighbor.region))

    culture.trade_practice_observed.append(observe_market)
    working = [s for s in culture.settlements if s.civilization_id == town.civilization_id]
    web.work_between_harvests(session.opening_year + 1, 0.2, working)
    assert partners == [None]
    assert neighbor.current_level == 9
    assert culture.site_in_region(town, neighbor.region) is neighbor


def test_workshop_spends_available_surplus_once_and_ignores_rounding_dust() -> None:
    session = load_starter("earth-modern")
    web = session.world.food_web
    site = next(
        s
        for s in web.societies.settlements
        if s.current_level >= 3 and web.demography.inhabitants(web, s) > 0
    )
    animal = next(a for a in web.diversity.animals if a.species_id == site.species_id)
    ration = site.stock * animal.upkeep
    floor = 0.12 * ration
    # Isolate payroll from new farm income. Use the previous yield as evidence of farming.
    for farm in web.societies.settlements:
        farm.nursery = farm.trained_helpers = 0
    site.paid_labor = site.paid_cargo = 0.25 * ration
    site.household_food = 0.60
    site.reserve = math.nextafter(floor, math.inf)
    assert web.workshop_delay(site.civilization_id) is None

    # Serve two shifts from the same 0.30 surplus. A half-ration request
    # receives 0.15 each time, leaving the household and farm floors intact.
    assert site.current_level == 9
    site.household_food = 0.60 + 0.10 * animal.upkeep
    site.reserve = floor + 0.20 * ration
    assert web.workshop_delay(site.civilization_id) == 1
    web.work_between_harvests(session.opening_year + 1, 0.2, web.societies.settlements)
    assert web.year == session.opening_year
    assert math.isclose(site.household_food, 0.60, rel_tol=1e-12)
    assert math.isclose(site.reserve, floor + 0.15 * ration, rel_tol=1e-12)
    assert math.isclose(site.labor, 0.075, rel_tol=1e-12)
    assert math.isclose(site.food_for_trade, 0.075, rel_tol=1e-12)
    assert web.workshop_delay(site.civilization_id) is not None
    web.work_between_harvests(session.opening_year + 2, 0.2, web.societies.settlements)
    assert math.isclose(site.reserve, floor, rel_tol=1e-12)
    assert math.isclose(site.labor, 0.075, rel_tol=1e-12)
    assert math.isclose(site.food_for_trade, 0.075, rel_tol=1e-12)
    assert web.workshop_delay(site.civilization_id) is None


def test_hunting_and_workshop_orders_respect_the_regional_food_budget() -> None:
    path = Path(__file__).resolve().parents[3] / "vectors/planets/mature-sheltered-prey/params.json"
    case = json.loads(path.read_text())
    survey = config_from_dict(json.loads(path.with_name("pangaea-8x16.json").read_text()))
    session = PlanetsSession.create(survey, case["seed"])
    for row in case["checks"]:
        session.advance_to(session.opening_year + row["elapsed_myr"] * 1_000_000)
        site = next(
            s
            for s in session.world.food_web.societies.settlements
            if s.region == row["region"] and s.species_id == case["fish_species_id"]
        )
        # A trained team cannot hunt the newly sheltered fraction twice.
        pool = session.world.food_web.crevice_stock_at(site.region)
        assert site.group == "Fish" and site.working_tool_uses >= 2
        assert site.trained_helpers > 0.002 * site.stock
        assert pool.taken_by_tools > 0 and pool.new_sheltered > 0
        assert pool.mature_sheltered == 0
        assert site.cooperative_catch == site.cooperative_cost == 0
        assert session.snapshot().intelligent_population == row["intelligent_population"]


@pytest.mark.parametrize(
    "scenario", ["survey_workshops", pytest.param("workshops", marks=pytest.mark.slow)]
)
def test_mixed_harvest_and_exhausted_freight(scenario: str) -> None:
    path = Path(__file__).resolve().parents[3] / "vectors/planets/mature-sheltered-prey/params.json"
    case = json.loads(path.read_text())[scenario]
    if scenario == "survey_workshops":
        survey = config_from_dict(json.loads(path.with_name("pangaea-8x16.json").read_text()))
        session = PlanetsSession.create(survey, case["seed"])
    else:
        session = load_starter(case["starter"], seed=case["seed"])
    batch = case["food_press"]
    session.advance_to(session.opening_year + batch["elapsed_years"])
    site = next(
        site
        for site in session.world.food_web.societies.settlements
        if site.region == batch["region"] and site.species_id == batch["species_id"]
    )
    assert site.food_press.paid_work > 0 and site.food_press.paid_material > 0
    assert site.food_press.paid_power > 0
    assert 0 < site.food_press.working_batches <= site.food_press.orders
    assert site.food_press.last_plant_meal > 0
    assert site.food_press.last_prey_meal > 0

    cargo = case["exhausted_freight"]
    session.advance_to(session.opening_year + cargo["elapsed_years"])
    buyer = next(
        site
        for site in session.world.food_web.societies.settlements
        if site.region == cargo["region"] and site.species_id == cargo["species_id"]
    )
    assert buyer.industry.physical_trades > 0
    assert buyer.industry.unfilled_conductor_order > 0
    assert buyer.industry.metalworking.conductor_mass == 0
    session.advance_to(session.opening_year + cargo["later_myr"] * 1_000_000)
    assert session.snapshot().intelligent_population == cargo["intelligent_population"]
