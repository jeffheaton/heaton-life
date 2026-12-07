"""Food, freshwater and annual drought mortality in the shared native Planets rules."""

import io
import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from heaton_life.planet import PlanetsSession
from heaton_life.planet.simulator.population import PlanetsDemography


def modern():
    return PlanetsSession.create("earth-modern", 58104)


def test_supplied_people_survive_and_an_isolated_pantry_shortfall_causes_food_deaths():
    session = modern()
    world, web = session.world, session.world.food_web
    site = next(s for s in web.societies.sites if s.region == 5665)
    year = session.opening_year + 1
    before = web.demography.inhabitants(web, site)
    # Isolate mortality from ordinary births, annual harvest, and other settlements' shipments.
    site.household_food = 0.25
    world.disasters._settlement_survival(world, year, {site.region})
    (first,) = web.societies.drought_survival
    assert first.freshwater_access > 0.40 and first.water_deaths == 0
    expected = math.floor(before * (1 - math.exp(-0.12 * (1 - 0.25 / 0.55))) + 0.5)
    assert first.population_before == before
    assert first.food_deaths == expected > 0
    assert first.population_after == web.demography.inhabitants(web, site) == before - expected
    site.household_food = 0.55
    world.disasters._settlement_survival(world, year, {site.region})
    assert len(web.societies.drought_survival) == 1
    world.disasters._settlement_survival(world, year + 1, {site.region})
    covered = web.societies.drought_survival[-1]
    assert covered.food_sufficiency == covered.water_sufficiency == 1.0
    assert covered.food_deaths == covered.water_deaths == 0
    assert covered.population_before == covered.population_after == first.population_after


def test_one_person_can_survive_a_small_drought_and_die_of_a_sustained_shortage():
    session = modern()
    world, web = session.world, session.world.food_web
    site = next(s for s in web.societies.sites if s.region == 5665)
    species_id, region = site.species_id, site.region
    pop = web.settlement_population(site)
    (cohort,) = web.demography.cohorts[pop]
    site.stock = pop.stock[region] = web.viable_stock / 10
    cohort.previous[region] = pop.stock[region]
    cohort.counts[region] = 1
    # Sufficient food protects a populated cell below the usual ecological cutoff.
    web.disturb_regions(session.opening_year + 1, {region: 1.0}, "megadrought", 0.01)
    assert web.demography.inhabitants(web, site) == 1 and pop.is_established(region)
    site.household_food = 0
    for elapsed in range(1, 7):
        world.disasters._settlement_survival(world, session.opening_year + elapsed, {region})
    samples = web.societies.drought_survival
    assert samples[0].population_after == 1 and samples[0].food_deaths == 0
    assert samples[-1].food_deaths == 1
    assert samples[-1].population_after == 0
    assert (samples[-1].year - session.opening_year) == 5
    assert not pop.is_established(region)
    assert all((s.region, s.species_id) != (region, species_id) for s in web.societies.sites)


def test_wild_and_settled_species_sharing_stock_pay_only_their_own_losses():
    class Pop:
        stock = np.array([100.0])

    pop = Pop()
    people, other = [
        SimpleNamespace(
            species_id=i, share=np.array([s]), counts=np.array([n]), previous=np.array([100.0])
        )
        for i, s, n in [(1, 0.40, 40), (2, 0.60, 120)]
    ]
    demography = PlanetsDemography()
    demography.cohorts[pop] = [people, other]
    demography.drought_exposure(pop, 0, {1}, 0.5)
    assert (people.counts[0], other.counts[0]) == (40, 60)
    assert (pop.stock[0] * people.share[0], pop.stock[0] * other.share[0]) == pytest.approx(
        (40, 30)
    )
    site = SimpleNamespace(region=0, species_id=1, stock=40.0, trained_helpers=8.0, apprentices=4.0)
    demography.lose_settled_residents(
        SimpleNamespace(settlement_population=lambda _: pop), site, 40, 10
    )
    assert (people.counts[0], other.counts[0]) == (30, 60)
    assert (pop.stock[0] * people.share[0], pop.stock[0] * other.share[0]) == pytest.approx(
        (30, 30)
    )
    assert site.stock == 30 and site.trained_helpers == 6 and site.apprentices == 3
    assert people.previous[0] == other.previous[0] == pop.stock[0]


def test_overlapping_droughts_assess_each_resident_once_and_replay_on_the_same_clock():
    session = modern()
    for region in (5664, 5665):
        session.trigger_disaster("megadrought", region)
    session.apply_exchange("open_trade_route", 6186, 5665, 3000021, 3000021, "food")
    year = session.opening_year
    session.advance_to(year + 12)
    web = session.world.food_web
    checks = [x for x in web.societies.drought_survival if x.region == 5665]
    assert [r.year for r in checks] == list(range(year + 1, year + 13))
    assert checks[0].water_deaths > 0 and checks[0].food_sufficiency == 1.0
    assert session.exchanges[0].deliveries == 12
    saved = io.BytesIO()
    session.save(saved)
    saved.seek(0)
    resumed = PlanetsSession.load(saved)
    for y in range(13, 21):
        resumed.advance_to(year + y)
    session.advance_to(year + 20)
    assert resumed.snapshot() == session.snapshot()
    assert resumed.world.food_web.societies.drought_survival == web.societies.drought_survival


def test_delayed_geological_food_route_delivers_once_before_a_drought_census():
    session = modern()
    session.apply_exchange("open_trade_route", 6186, 5665, 3000021, 3000021, "food")
    exchanges, world = session.world.exchanges, session.world
    after_short_schedule = session.opening_year + 1001
    exchanges.deliver_ordered_food(world, after_short_schedule, production_tick=False)
    assert session.exchanges[0].deliveries == 0
    exchanges.deliver_ordered_food(world, after_short_schedule, production_tick=True)
    assert session.exchanges[0].deliveries == 1
    exchanges.after_ecology(world, after_short_schedule)
    assert session.exchanges[0].deliveries == 1


VECTOR = Path(__file__).resolve().parents[3] / "vectors/planets/drought-survival/params.json"


@pytest.mark.parametrize("scenario_index", [0, 1, 2])
def test_annual_drought_balance_matches_both_ports(scenario_index):
    case = json.loads(VECTOR.read_text())
    run = case["scenarios"][scenario_index]
    session = PlanetsSession.create(case["starter"], case["seed"])
    target = case["target"]
    (site,) = session.inspect_region(target).settlements
    species = site.species_id
    session.trigger_disaster("megadrought", target)
    if run["food_route"]:
        session.apply_exchange(
            "open_trade_route", case["supplier"], target, species, species, "food"
        )
    if run["freshwater_diversion"]:
        session.apply_exchange(
            "divert_freshwater",
            case["water_source"],
            target,
            percent=case["water_diversion_percent"],
        )
    census = []
    session.world.food_web.societies.drought_survival_observed.append(census.append)
    session.advance_to(session.opening_year + case["famine_years"])
    reports = {r.year - session.opening_year: r for r in census if r.region == target}
    assert len(reports) == case["famine_years"]
    assert sum(r.food_deaths for r in reports.values()) == run["total_food_deaths"]
    assert sum(r.water_deaths for r in reports.values()) == run["total_water_deaths"]
    for sample in run["observations"]:
        result = reports[sample["year"]]
        for key in ("population_before", "food_deaths", "water_deaths", "population_after"):
            assert getattr(result, key) == sample[key]
        for attr, key in (
            ("food_reserve", "reserve_at_survival"),
            ("freshwater_access", "drinkable_water_access"),
            ("food_sufficiency", "food_sufficiency"),
            ("water_sufficiency", "water_sufficiency"),
        ):
            assert getattr(result, attr) == pytest.approx(sample[key], abs=1e-13)


def test_controlled_shortages_match_both_ports():
    case = json.loads(VECTOR.read_text())
    for row in case["controlled_needs"]:
        session = modern()
        world, web = session.world, session.world.food_web
        site = next(s for s in web.societies.sites if s.region == case["target"])
        (households,) = web.demography.cohorts[web.settlement_population(site)]
        households.counts[site.region] = row["residents"]
        site.household_food = row["pantry"]
        band = web.region_band[site.region]
        world.habitat.band_habitat[band] = row["freshwater"]
        world.habitat.band_surface_share[band] = 1
        world.disasters._settlement_survival(world, session.opening_year + 1, {site.region})
        (reading,) = web.societies.drought_survival
        assert (reading.food_deaths, reading.water_deaths) == (
            row["food_deaths"],
            row["water_deaths"],
        )
        assert (
            reading.population_after == row["residents"] - row["food_deaths"] - row["water_deaths"]
        )


@pytest.mark.parametrize(
    "old,expected",
    [
        ("planets-coastal/5", PlanetsSession.MODEL),
        ("planets-coastal/5-original-weathering", PlanetsSession.ORIGINAL_MODEL),
    ],
)
def test_previous_models_replay_drought_using_the_current_survival_rule(old, expected):
    original = PlanetsSession.create("earth-modern", 58104, model=expected)
    original.trigger_disaster("megadrought", 5665)
    original.advance_to(original.opening_year + 1)
    saved = io.BytesIO()
    original.save(saved)
    record = json.loads(saved.getvalue())
    record["model"] = old
    loaded = PlanetsSession.load(io.BytesIO(json.dumps(record).encode()))
    assert loaded.upgraded_from_model == old and loaded.replay_model == expected
    assert loaded.snapshot() == original.snapshot()
    assert (
        loaded.world.food_web.societies.drought_survival
        == original.world.food_web.societies.drought_survival
    )
