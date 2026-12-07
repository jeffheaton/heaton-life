"""Shipment conservation, traversable civic infrastructure, and shared native famine replay."""

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from heaton_life.planet import PlanetsSession
from heaton_life.planet.simulator.societies import PlanetsSocieties

VECTOR = Path(__file__).resolve().parents[3] / "vectors/planets/distant-food/params.json"


def settlements(links, *, wet=()):
    neighbors = [[] for _ in range(max(max(edge) for edge in links) + 1)]
    for a, b in links:
        neighbors[a].append(b)
        neighbors[b].append(a)
    web = SimpleNamespace(
        year=0,
        neighbors=neighbors,
        depth_at=lambda region: 0.01 if region in wet else 0.0,
        demography=SimpleNamespace(inhabitants=lambda web, site: 1),
    )
    return PlanetsSocieties(len(neighbors), web)


def town(culture, region, food, *, works=0.1, level=4, civ="Valley", key=None, species=19):
    site = culture.add(region if key is None else key, region, species, "Birds", survey_name=civ)
    site.stock = 1.0
    site.household_food = food
    site.current_level = level
    site.industry.public_works = works
    return site


def test_equal_length_routes_use_the_wider_relay_and_keep_the_donor_fed():
    scene = settlements([(0, 1), (0, 2), (1, 3), (2, 3)])
    recipient = town(scene, 0, 0.15)
    narrow = town(scene, 1, 0.57, works=0.015)
    wide = town(scene, 2, 0.57, works=0.09)
    sender = town(scene, 3, 0.67)
    scene.dispatch_food_relief(1)
    scene.dispatch_food_relief(1)
    assert not scene.distant_food_relief
    scene.dispatch_food_relief(2)
    (load,) = scene.distant_food_relief
    assert load.route == (3, 2, 0)
    assert (load.first_need_year, load.first_delivery_year) == (1, 2)
    assert load.route_capacity == pytest.approx(0.09)
    assert load.food_sent == load.food_received == pytest.approx(0.07)
    assert sender.household_food == pytest.approx(0.60)
    assert recipient.household_food == pytest.approx(0.22)
    assert narrow.household_food == wide.household_food == 0.57
    assert not load.ration_met and load.first_delivery
    scene.dispatch_food_relief(3)
    assert len(scene.distant_food_relief) == 1
    # A shortage without a viable supplier stays open. Only actual recovery closes it.
    recipient.household_food = 0.56
    scene.dispatch_food_relief(4)
    closure = scene.distant_food_relief[-1]
    assert not closure.active and closure.ration_met
    assert closure.year == 4 and closure.food_sent == 0
    assert closure.route == load.route


@pytest.mark.parametrize("block", ["missing town", "foreign", "no works", "low tech", "water gap"])
def test_no_supply_through_an_ineligible_intermediate_region(block):
    scene = settlements([(0, 1), (1, 2)], wet=(1,) if block == "water gap" else ())
    town(scene, 0, 0.2)
    if block != "missing town":
        town(
            scene,
            1,
            0.56,
            civ="Foothills" if block == "foreign" else "Valley",
            works=0.0 if block == "no works" else 0.10,
            level=3 if block == "low tech" else 4,
        )
    town(scene, 2, 0.95)
    for year in range(1, 4):
        scene.dispatch_food_relief(year)
    assert not scene.distant_food_relief


def test_multiple_recipients_share_the_relay_capacity_and_local_supplies_act_first():
    scene = settlements([(0, 2), (1, 2), (2, 3)])
    a = town(scene, 0, 0.50)
    b = town(scene, 1, 0.38)
    relay = town(scene, 2, 0.58, works=0.06)
    donor = town(scene, 3, 1.0)
    scene.dispatch_food_relief(1)
    scene.dispatch_food_relief(2)
    loads = scene.distant_food_relief
    assert [(r.from_region, r.to_region) for r in loads] == [(3, 0), (3, 1)]
    assert [r.food_sent for r in loads] == pytest.approx([0.05, 0.01])
    assert donor.household_food == pytest.approx(0.94)
    assert (a.household_food, b.household_food) == pytest.approx((0.55, 0.39))
    a.household_food = 0.54
    relay.household_food = 0.82
    scene.dispatch_food_relief(3)
    assert a.household_food == pytest.approx(0.55)
    assert all(not r.active for r in scene.distant_food_relief if r.to_region == 0 and r.year == 3)
    assert any(r.to_region == 0 and r.year == 3 for r in scene.food_relief)


@pytest.mark.parametrize("distance", [6, 7])
def test_supply_range_is_measured_along_the_inhabited_route(distance):
    scene = settlements([(i, i + 1) for i in range(distance)], wet=range(distance + 1))
    town(scene, 0, 0.4)
    for i in range(1, distance):
        town(scene, i, 0.55)
    town(scene, distance, 0.80)
    scene.dispatch_food_relief(1)
    scene.dispatch_food_relief(2)
    assert bool(scene.distant_food_relief) == (distance == 6)


def test_complete_drought_without_manual_trade_matches_shared_native_vector():
    c = json.loads(VECTOR.read_text())
    session = PlanetsSession.create(c["starter"], c["seed"])
    year = session.opening_year
    target = c["region"]
    session.trigger_disaster("megadrought", target)
    culture = session.world.food_web.societies
    receipts, deaths = [], []
    culture.distant_food_relief_observed.append(receipts.append)
    culture.drought_survival_observed.append(deaths.append)
    for obs in c["observations"]:
        session.advance_to(year + obs["year"])
        (district,) = session.inspect_region(target).settlements
        assert district.inhabitants == obs["inhabitants"]
        assert district.food_inventory == pytest.approx(obs["food"], abs=1e-13)
    assert session.age_years == year + c["duration"]
    assert not session.exchanges
    target_deaths = [row for row in deaths if row.region == target]
    assert sum(r.food_deaths for r in target_deaths) == c["food_deaths"]
    assert sum(r.water_deaths for r in target_deaths) == c["water_deaths"]
    rows = [r for r in receipts if r.to_region == target]
    for actual, expected in zip(rows, c["receipts"], strict=True):
        for key, value in expected.items():
            observed = getattr(actual, key)
            if key in ("year", "first_need_year", "first_delivery_year"):
                assert observed - year == value
            elif key == "route":
                assert observed == tuple(value)
            elif isinstance(value, float):
                assert observed == pytest.approx(value, rel=1e-13, abs=1e-19)
            else:
                assert observed == value
    assert all(actor.civilization_id == rows[0].civilization_id for actor in rows)


@pytest.mark.parametrize(
    "prior,model,offset",
    [
        ("planets-coastal/7", PlanetsSession.MODEL, 9),
        ("planets-coastal/7-original-weathering", PlanetsSession.ORIGINAL_MODEL, 11),
    ],
)
def test_pending_and_active_civic_relief_reconstruct_after_save_or_rewind(prior, model, offset):
    original = PlanetsSession.create("earth-modern", 58104, model=model)
    original.trigger_disaster("megadrought", 5665)
    start = original.opening_year
    original.advance_to(start + offset)
    saved = io.BytesIO()
    original.save(saved)
    recipe = json.loads(saved.getvalue())
    assert not any(a["kind"] == "open_trade_route" for a in recipe["actions"])
    recipe["model"] = prior
    resumed = PlanetsSession.load(io.BytesIO(json.dumps(recipe).encode()))
    assert resumed.upgraded_from_model == prior and resumed.replay_model == model
    original.advance_to(start + 40)
    rewind = original.replay_to(start + offset)
    for current in (resumed, rewind):
        current.advance_to(start + 40)
        assert current.snapshot() == original.snapshot()
        assert (
            current.world.food_web.societies.distant_food_relief
            == original.world.food_web.societies.distant_food_relief
        )
