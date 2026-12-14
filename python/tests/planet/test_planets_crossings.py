"""Observed routes across real edits, local establishment and portable geometry."""

import io
import json
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from solar_fixture import solar_session

from heaton_life.planet import PlanetsSession

VECTOR = Path(__file__).resolve().parents[3] / "vectors/planets/coastal-crossings/params.json"


def saved(world):
    stream = io.BytesIO()
    world.save(stream)
    return stream.getvalue()


@pytest.fixture(scope="module")
def living_coasts():
    case = json.loads(VECTOR.read_text())
    world = solar_session(case["seed"], starter=case["starter"])
    ages = {example["year"] for example in case["cases"]}
    coasts = {}
    for year in sorted(ages | {1_098_000_000}):
        world.advance_to(year)
        coasts[year] = deepcopy(world)
    return coasts


def test_shared_crossings_follow_actual_transfer_and_local_reproduction(living_coasts):
    case = json.loads(VECTOR.read_text())
    for example in case["cases"]:
        world = deepcopy(living_coasts[example["year"]])
        center = example["region"]
        before = world.observe_surface()
        preview = world.preview_crossing(example["kind"], center)
        assert preview.valid
        assert (preview.bank_a, preview.bank_b) == (
            example["bank_a"],
            example["bank_b"],
        )
        assert world.crossings == ()
        action = world.apply_crossing(example["kind"], center)
        assert action.before == before.elevation_km[center]
        assert action.after == preview.elevation_after_km
        after = world.observe_surface()
        assert after.elevation_km[center] == action.after
        assert np.count_nonzero(np.asarray(before.elevation_km) != after.elevation_km) == 1
        assert sum(after.water_depth_km) == pytest.approx(sum(before.water_depth_km), rel=1e-11)
        assert world.crossings[0].entries == ()
        if center == 511:
            # Both banks already have plants. The new bridge cannot claim this colony.
            plants = world.world.food_web.shore.plants.population
            assert plants.stock[preview.bank_a] > 0 and plants.stock[preview.bank_b] > 0
            assert not example["arrivals"]
        else:
            first = example["arrivals"][0]["year"]
            world.advance_to(first - 1)
            assert world.crossings[0].entries == ()
            world.advance_to(first)
            assert world.crossings[0].entries[0].established_year == -1
        world.advance_to(example["through"])
        (watch,) = world.crossings
        assert len(watch.entries) == len(example["arrivals"])
        assert [
            {k: getattr(e, k) for k in example["arrivals"][0]} for e in watch.entries
        ] == example["arrivals"]
        assert world.observe_surface().elevation_km[center] == action.after
        assert world.natural_elevation_km(center) != action.after


@pytest.mark.parametrize("kind", ["land_bridge", "sea_channel"])
def test_preview_search_and_rewind_preserve_the_world(kind):
    world = PlanetsSession.create("earth-modern", 58104)
    shape = world.observe_surface().elevation_km
    water = world.surface_water_inventory
    untouched = saved(world)
    center = world.find_crossing(kind, 0)
    assert center >= 0 and world.find_crossing(kind, center) == center
    preview = world.preview_crossing(kind, center)
    assert preview.valid and saved(world) == untouched
    opposite = "sea_channel" if kind == "land_bridge" else "land_bridge"
    assert not world.preview_crossing(opposite, center).valid
    with pytest.raises(ValueError):
        world.apply_crossing(opposite, center)
    with pytest.raises(ValueError):
        world.find_crossing("other-kind", center)
    with pytest.raises(ValueError):
        world.apply_crossing(kind, -1)
    assert saved(world) == untouched
    year = world.age_years
    world.apply_crossing(kind, center)
    assert world.surface_water_inventory == water
    assert world.natural_elevation_km(center) == shape[center]
    data = saved(world)
    wire = json.loads(data)
    assert wire["actions"] == [{"year": year, "kind": kind, "region": center}]
    assert wire["format"] == PlanetsSession.INTERVENTION_SAVE_FORMAT
    world.advance_to(year + 100)
    resumed = PlanetsSession.load(io.BytesIO(data))
    resumed.advance_to(year + 100)
    assert saved(resumed) == saved(world)
    assert resumed.observe_surface() == world.observe_surface()
    assert resumed.crossings == world.crossings
    before = world.replay_to(year, include_actions_at_year=False)
    assert before.crossings == ()
    assert before.observe_surface().elevation_km == shape
    wire["actions"][0]["percent"] = 25
    with pytest.raises(ValueError):
        PlanetsSession.load(io.BytesIO(json.dumps(wire).encode()))


def test_neither_neighbors_nor_established_status_alone_prove_a_crossing():
    world = PlanetsSession.create("earth-modern", 58104)
    r = world.find_crossing("sea_channel", 304)
    world.apply_crossing("sea_channel", r)
    web = world.world.food_web
    (watch,) = world.crossings
    a, b = watch.bank_a, watch.bank_b
    pop = web.algae
    original = web.earthworks[r].watch
    pop.present[[a, r, b]] = True, False, False
    pop.stock[[a, r, b]] = 4 * web.founder_stock, 0, 0
    web.observe_crossing_transfer(pop, a, r)
    web.observe_crossing_transfer(pop, r, b)
    pop.present[r] = True
    web.finish_passages()
    assert original.entries == []
    # Both banks now have algae via other routes. Observing standing stock does not prove transit.
    pop.present[b] = pop.established[b] = True
    web.observe_crossing_transfer(pop, r, b)
    web.finish_passages()
    assert original.entries == []
    world.adjust_water(-100)
    assert not world.crossings[0].open


@pytest.mark.parametrize("outside_donor", [False, True])
def test_far_bank_colony_can_establish_after_the_crossing_is_replaced(outside_donor):
    world = PlanetsSession.create("earth-modern", 58104)
    center, a, b = 3121, 3120, 3122
    world.apply_crossing("land_bridge", center)
    web = world.world.food_web
    pop = web.shore.plants.population
    pop.present[[a, center, b]] = True, False, False
    pop.established[[a, center, b]] = True, False, False
    pop.stock[[a, center, b]] = 5 * web.founder_stock, 0, 0
    web.observe_crossing_transfer(pop, a, center)
    pop.present[center] = True
    web.finish_passages()
    web.year += 1_000_000
    web.observe_crossing_transfer(pop, center, b)
    pop.present[b] = True
    web.finish_passages()
    (arrived,) = world.crossings[0].entries
    assert arrived.established_year == -1
    world.apply_crossing("sea_channel", center)
    assert not world.crossings[0].open
    web.year += 1_000_000
    if outside_donor:
        web.observe_crossing_transfer(pop, b + web.sectors, b)
    pop.established[b] = True
    web.finish_passages()
    (arrived,) = world.crossings[0].entries
    assert arrived.established_year == (-1 if outside_donor else web.year)


@pytest.mark.parametrize("close_with, established", [("bridge", 28), ("water", 29)])
def test_establishment_continues_after_a_real_channel_closes(
    living_coasts, close_with, established
):
    world = deepcopy(living_coasts[1_750_000_000])
    opening = world.age_years
    world.apply_crossing("sea_channel", 325)
    if close_with == "bridge":
        world.advance_to(opening + 27_000_000)
        assert world.crossings[0].open
        world.apply_crossing("land_bridge", 325)
    else:
        world.advance_to(opening + 25_000_000)
        assert world.crossings[0].open
        world.adjust_water(-18)
    assert not world.crossings[0].open
    establishment = opening + established * 1_000_000
    world.advance_to(establishment - 1)
    assert world.crossings[0].entries[0].established_year == -1
    world.advance_to(establishment)
    assert not world.crossings[0].open
    assert world.crossings[0].entries[0].established_year == establishment
    world.advance_to(establishment + 5_000_000)
    retired = world.crossings[0]
    found = next(entry for entry in retired.entries if entry.species_id == 1)
    assert found.year == opening + 16_000_000
    assert found.established_year == establishment


@pytest.mark.parametrize("delay, arrivals, first", [(0, {675, 722}, 4), (1, {675}, 4)])
def test_two_bridges_supplying_one_colony_cannot_identify_its_founder(
    living_coasts, delay, arrivals, first
):
    world = deepcopy(living_coasts[1_098_000_000])
    opening = world.age_years
    world.apply_crossing("land_bridge", 675)
    world.advance_to(opening + delay * 1_000_000)
    world.apply_crossing("land_bridge", 722)
    world.advance_to(opening + 30_000_000)
    assert world.world.food_web.shore.plants.population.established[674]
    world.advance_to(opening + 45_000_000)
    found = {
        watch.region: entry
        for watch in world.crossings
        for entry in watch.entries
        if entry.to_region == 674 and entry.group == "Plants"
    }
    assert found.keys() == arrivals
    for entry in found.values():
        assert entry.year == opening + first * 1_000_000
        assert entry.established_year == -1
