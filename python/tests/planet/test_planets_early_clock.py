"""The same paid demonstrations and food debits as PlanetsEarlyClockTests."""

import pytest
from solar_fixture import before_digital

from heaton_life.planet import PlanetsSession
from heaton_life.planet.simulator.animals import PlanetsDiversity
from heaton_life.planet.simulator.food_web import PlanetsFoodWeb
from heaton_life.planet.simulator.inheritance import PlanetsInheritanceTrait
from heaton_life.planet.simulator.societies import PlanetsSettlement


def test_longer_inherited_sequence_improves_copying_until_all_four_steps_fit():
    animal = PlanetsDiversity(1, 7, None).animals[0]
    animal.inheritance_trait = trait = PlanetsInheritanceTrait(capacity=2)
    short = PlanetsFoodWeb.invention_readiness(animal)
    trait.capacity = 4
    trained = PlanetsFoodWeb.invention_readiness(animal)
    assert 0 < short < trained < 1
    assert trained == 16 * short
    trait.capacity = 5
    assert PlanetsFoodWeb.invention_readiness(animal) == trained


@pytest.mark.parametrize(
    "seed,year,region,residents",
    [(20001, 946_000_000, 706, 10_345_214), (20003, 1_151_000_000, 757, 5_679_070)],
)
def test_second_trial_draws_down_food_then_pays_for_apprentices(seed, year, region, residents):
    session = PlanetsSession.create("solar-earth", seed)
    session.advance_to(year)
    web = session.world.food_web
    (site,) = web.societies.settlements
    assert site.region == region
    assert session.world.next_civilization_year == year + 1000
    session.advance_to(year + 999)
    assert site.working_tool_uses == 1 and site.current_level == 0
    assert not site.trained_helpers and not session.snapshot().intelligent_population
    food = web.grazers if web.depth_at(region) > 0 else web.shore.plants.population
    before = food.stock[region]
    session.advance_to(year + 1000)
    assert before - food.stock[region] == pytest.approx(site.tool_harvest, rel=1e-10)
    assert web.first_tool_use_year == year + 1000
    assert site.working_tool_uses == 2 and site.current_level == 1
    assert site.teaching_effort == 0.04 * site.trained_helpers > 0
    assert session.snapshot().intelligent_population == residents
    if food is web.grazers:
        assert web.has_profitable_stone_practice(site.species_id, region)
        assert web.first_profitable_practice_year == year + 1000
        # Living prey pay for two coordinated hunts. No algae remain for a pen.
        session.advance_to(year + 2000)
        assert site.successful_teams == site.current_level == 1
        before = food.stock[region]
        session.advance_to(year + 3000)
        assert site.successful_teams == site.current_level == 2
        assert 0.4 * site.cooperative_catch > site.cooperative_cost
        assert before - site.cooperative_catch == food.stock[region]
        assert site.nursery == 0
    else:
        assert site.reserve + site.teaching_effort == pytest.approx(
            0.4 * site.tool_harvest - 0.035 * site.tool_effort, rel=1e-10
        )
        session.advance_to(year + 3000)
        assert site.current_level == 2


def test_edible_nearshore_prey_can_support_tool_use_without_local_plants():
    session = PlanetsSession.create("solar-earth", 20024)
    # This coastal trial precedes the first Digital network on this world.
    session.advance_to(1_583_000_000)
    web = session.world.food_web
    site = next(s for s in web.societies.settlements if s.region == 501 and s.group == "Amphibians")
    assert web.depth_at(501) <= 0 < web.depth_at(502)
    assert not web.shore.plants.population.established[501]
    before = web.grazers.stock[502]
    session.advance_to(1_583_001_000)
    assert site.current_level == 1
    assert site.tool_harvest > 0
    assert before - site.tool_harvest == web.grazers.stock[502]
    session.advance_to(1_583_003_000)
    assert site.current_level == 2
    assert site.managed_harvest == 0


def test_reviews_stop_at_the_farm_lapse_then_the_rebuilding_attempt():
    session = before_digital()
    world = session.world
    digital = 1_312_009_989
    assert world.next_civilization_review_year is None
    session.advance_to(digital - 1)
    assert world.next_civilization_review_year is None  # Active research.
    assert session.snapshot().working_digital_links == 0
    session.advance_to(digital)
    assert list(world.food_web.working_digital_pairs()) == [(694, 695)]
    # Five pairs carry messages, two have both backups.
    session.advance_to(digital + 31)
    snapshot = session.snapshot()
    assert snapshot.current_level == 9
    assert snapshot.working_digital_links == 5
    assert sum(site.planetary_link_ready for site in snapshot.settlements) == 4
    session.advance_to(digital + 33)
    assert sum(site.current_level == 10 for site in session.snapshot().settlements) == 6

    # Three pairs survive. Two can maintain backups but can no longer coordinate.
    session.advance_to(digital + 241)
    assert session.snapshot().working_digital_links == 3
    assert sorted(
        site.region
        for site in session.snapshot().settlements
        if site.coordinated_links == 1 and site.coordinated_reach == 1 and site.current_level == 9
    ) == [649, 691, 697, 739]
    session.advance_to(digital + 454)
    assert session.snapshot().working_digital_links == 2
    assert session.snapshot().current_level == 9
    session.advance_to(digital + 455)
    assert session.snapshot().current_level == 9
    assert list(world.food_web.working_digital_pairs()) == [(449, 450)]
    session.advance_to(digital + 670)
    assert world.next_civilization_review_year is None  # The last pair is still working.
    session.advance_to(digital + 671)
    assert world.next_civilization_year == digital + 6_040
    assert world.next_civilization_review_year == digital + 3_085
    session.advance_to(digital + 3_085)
    assert world.next_civilization_review_year == digital + 5_940
    session.advance_to(digital + 5_940)
    assert session.snapshot().current_level == 2
    assert world.next_civilization_review_year == digital + 6_040
    session.advance_to(digital + 6_040)
    assert world.next_civilization_review_year is None
    assert world.next_civilization_year == digital + 6_140

    # Replanting restores a real, staffed network under a new administration.
    session.advance_to(digital + 6_711)
    assert session.snapshot().working_digital_links == 4
    session.advance_to(digital + 7_711)
    assert session.snapshot().working_digital_links == 4
    assert any(
        site.renewal_surplus > 0
        and site._farm_lapse > session.age_years
        and site.industry._last_exchange_year == session.age_years
        for site in world.food_web.societies.settlements
    )


def test_local_succession_uses_only_funded_cohorts_and_charges_them_once():
    town = PlanetsSettlement(0, 0, 1, "Birds", None)
    town.stock = 1.0
    town.trained_helpers = 0.1
    town.current_level = town.peak_level = 4
    town.nursery = town.managed_harvest = town.labor = 0.1
    town.reserve = 0.2
    town.apprentices = 0.01
    town.teaching_effort = 0.0004
    town.renew_farming(500)
    assert town.farm_endowment() == (0, 0)
    assert town.lose_farming(town._farm_lapse) == 2
    town.current_level = 4
    town.labor = 0.1
    town.renew_farming(10000)
    years, cost = town.farm_endowment()
    assert years > 0 and 0 < cost <= 0.04 * town.apprentices
    due = town._farm_lapse
    town.labor = 0
    town.renew_farming(due - 1)
    assert town._farm_lapse == due
    assert town.lose_farming(due) == 3
    assert town.reserve == 0.2 - cost
    assert town._farm_lapse == due + years
    town.current_level = 3
    assert town.lose_farming(due + years) == 2
    assert town.reserve == 0.2 - cost
    assert town._farm_lapse is None


def test_a_lost_crop_prevents_the_demonstration_and_closes_the_attempt():
    session = PlanetsSession.create("solar-earth", 20003)
    session.advance_to(1_151_000_000)
    web = session.world.food_web
    (site,) = web.societies.settlements
    web.shore.plants.population.stock[site.region] = 0
    session.advance_to(1_151_001_000)
    assert not site.repeat_tool_due and not site.trained_helpers
    assert site.working_tool_uses == 1 and site.current_level == 0
    assert web.first_tool_use_year == -1
    assert session.world.next_civilization_year == 2**63 - 1
