"""Living plants can seed distant land without bypassing local establishment."""

import io
import json
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession


def test_arrivals_and_local_establishment_match_after_reopening():
    path = Path(__file__).resolve().parents[3] / "vectors/planets/seed-dispersal/params.json"
    case = json.loads(path.read_text())
    world = PlanetsSession.create(case["starter"], case["seed"])
    observed = []
    world.world.food_web.plant_dispersed.append(lambda *args: observed.append(args))
    world.advance_to(case["save_year"])
    assert len(observed) == 1
    save = io.BytesIO()
    world.save(save)
    reopened = PlanetsSession.load(io.BytesIO(save.getvalue()))
    replay = observed.copy()
    reopened.world.food_web.plant_dispersed.append(lambda *args: replay.append(args))
    for session in (world, reopened):
        plants = session.world.food_web.shore.plants.population
        session.advance_to(case["established_year"] - 1_000_000)
        assert plants.biomass_at(case["target"]) > 0
        assert not plants.is_established(case["target"])
        session.advance_to(case["established_year"])
        assert plants.is_established(case["target"])
    assert replay == observed
    for arrival, row in zip(observed, case["flights"], strict=True):
        assert arrival[:3] == (row["year"], row["source"], row["target"])
        assert arrival[3:] == pytest.approx((row["spent"], row["received"]), rel=1e-12, abs=0)


@pytest.mark.parametrize("mode", ["land", "unsuitable", "occupied", "neighbor", "reserve", "no_gain"])
def test_only_valid_flights_spend_surplus(mode):
    # The first trial on this stream selects cell 195. Isolate one source.
    web = PlanetsSession.create("solar-earth", 13).world.food_web
    shore, unit = web.shore, web.founder_stock
    pop = shore.plants.population
    source, target = (194 if mode == "neighbor" else 620), 195
    shore.plants.suitable[source] = True
    shore.plants.suitable[target] = mode != "unsuitable"
    pop.count = pop.raw_occupied = 1
    pop.established[source] = pop.present[source] = True
    pop.stock[source] = unit if mode == "reserve" else 4 * unit
    pop.stock[target] = unit if mode == "occupied" else 0
    pop.local_growth[source] = unit
    shore.plant_production[source] = 0 if mode == "no_gain" else 10 * unit
    start, previous = pop.stock[source], pop.stock[target]
    growth = shore.plant_production[source]
    web.disperse_seeds(shore)
    spent = 0.04 * growth if mode == "land" else 0
    assert pop.stock[source] == start - spent
    assert shore.plant_production[source] == growth - spent
    assert pop.local_growth[source] == unit - spent
    if spent:
        assert web.viable_stock <= pop.stock[target] < spent
    else:
        assert pop.stock[target] == previous
    assert pop.local_growth[target] == 0
    assert not pop.established[target]
