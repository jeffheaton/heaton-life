"""Conserved drinking water, settlement eligibility and cross-language replay."""

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from heaton_life.planet import PlanetsSession
from heaton_life.planet.simulator.civil_water import CivilWater
from heaton_life.planet.simulator.societies import PlanetsSocieties

VECTOR = Path(__file__).resolve().parents[3] / "vectors/planets/civil-water/params.json"


def village(web, slot, region, species=1, civilization="Valley", level=3):
    site = web.societies.add(slot, region, species, "Birds", survey_name=civilization)
    site.current_level = level
    site.stock = 1.0
    return site


def landscape(neighbors):
    web = SimpleNamespace(
        year=0,
        neighbors=neighbors,
        depth_at=lambda _: 0.0,
        demography=SimpleNamespace(inhabitants=lambda web, site: 1),
    )
    web.societies = PlanetsSocieties(len(neighbors), web)
    return web


def test_donors_share_real_water_within_their_civilization_and_close_when_need_ends():
    web = landscape([[2], [2], [0, 1, 2, 3, 4, 1], [2], [2]])
    village(web, 0, 0)
    village(web, 1, 1)
    village(web, 2, 2)
    village(web, 3, 3, civilization="Coast")
    village(web, 4, 4, level=2)
    # A second species at the richer donor does not create more water.
    village(web, 5, 1, species=2)
    planner = CivilWater()
    access = [0.5, 0.8, 0.12, 1.0, 1.0]
    seen = []
    web.societies.civil_water_transferred.append(seen.append)
    planner.plan(web, 1, access.__getitem__)
    planner.plan(web, 1, access.__getitem__)
    assert seen == []
    planner.plan(web, 2, access.__getitem__)
    assert [(r.from_region, r.to_region, r.from_species_id) for r in seen] == [(1, 2, 1), (0, 2, 1)]
    assert [r.amount for r in seen] == pytest.approx([0.20, 0.08])
    assert [r.source_after for r in seen] == pytest.approx([0.60, 0.42])
    assert seen[-1].target_after == pytest.approx(0.40)
    assert all(r.first_need_year == 1 and r.active for r in seen)
    for _ in range(2):
        assert planner.reflow(web, 2, access.__getitem__) == pytest.approx(
            {0: -0.08, 1: -0.20, 2: 0.28}
        )
    assert len(seen) == 2
    access[2] = 0.47
    assert planner.reflow(web, 3, access.__getitem__) == {}
    planner.plan(web, 3, access.__getitem__)
    planner.plan(web, 4, access.__getitem__)
    assert [(r.from_region, r.active, r.amount) for r in seen[2:]] == [(1, False, 0), (0, False, 0)]


def test_no_surplus_and_a_replacement_settlement_cannot_inherit_a_water_request():
    web = landscape([[1], [0]])
    village(web, 0, 0)
    receiver = village(web, 1, 1)
    planner = CivilWater()
    access = [0.40, 0.05]
    for year in (1, 2, 3):
        planner.plan(web, year, access.__getitem__)
    assert not web.societies.civil_water_transfers
    # After refill, the donor is held to its own minimum even with a very dry neighbor.
    access[0] = 0.45
    planner.plan(web, 4, access.__getitem__)
    first = web.societies.civil_water_transfers[-1]
    assert (first.year, first.first_need_year) == (4, 1)
    assert (first.amount, first.source_after, first.target_after) == pytest.approx(
        (0.05, 0.40, 0.10)
    )
    web.societies.remove(web.societies.sites.index(receiver))
    village(web, 1, 1, species=9)
    assert not planner.reflow(web, 4, access.__getitem__)
    planner.plan(web, 5, access.__getitem__)
    assert not web.societies.civil_water_transfers[-1].active
    planner.plan(web, 6, access.__getitem__)
    renewal = web.societies.civil_water_transfers[-1]
    assert (renewal.year, renewal.first_need_year, renewal.to_species_id) == (6, 5, 9)


def test_a_lone_settlement_can_request_water_when_a_new_neighbor_arrives():
    web = landscape([[1], [0]])
    village(web, 0, 0)
    planner = CivilWater()
    access = [0.22, 0.75]
    planner.plan(web, 1, access.__getitem__)
    village(web, 1, 1)
    planner.plan(web, 2, access.__getitem__)
    (gift,) = web.societies.civil_water_transfers
    assert (gift.from_region, gift.to_region, gift.first_need_year, gift.year) == (1, 0, 1, 2)
    assert gift.amount == pytest.approx(0.18)


def test_manual_irrigation_has_priority_while_watch_reports_total_drinking_access():
    session = PlanetsSession.create("earth-modern", 58104)
    session.trigger_disaster("megadrought", 5665)
    session.advance_to(session.opening_year + 2)
    web = session.world.food_web
    before = session.observe_surface().wet
    source, target = 5537, 5665
    assert before[target] == pytest.approx(0.40)
    # Manual work has first claim on the underlying supply, including water previously exported.
    session.apply_exchange("divert_freshwater", source, target, percent=25)
    (channel,) = session.exchanges
    assert channel.source_water_before == pytest.approx(before[source])
    assert channel.target_water_before == pytest.approx(before[target])
    assert channel.amount == pytest.approx(0.25 * (before[source] + channel.amount))
    assert web.diverted_water[target] == pytest.approx(channel.amount)
    assert channel.target_water == pytest.approx(0.40)
    assert 0 < web.civil_drinking_water[target] < channel.amount


@pytest.mark.parametrize("food_route", [False, True])
def test_independent_water_projects_and_both_censuses_match_portable_history(food_route):
    case = json.loads(VECTOR.read_text())
    s = PlanetsSession.create(case["starter"], case["seed"])
    target, species = case["region"], case["species_id"]
    s.trigger_disaster("megadrought", target)
    if food_route:
        s.apply_exchange(
            "open_trade_route", case["food_supplier"], target, species, species, "food"
        )
    records = []
    web = s.world.food_web
    web.societies.civil_water_transferred.append(records.append)
    site = next(site for site in web.societies.sites if site.region == target)
    for sample in case["observations"]:
        year = sample["year"]
        s.advance_to(s.opening_year + year)
        census = web.demography.inhabitants(web, site)
        assert census == sample["food_route_residents" if food_route else "drought_residents"]
        if year in (1, 2):
            assert s.is_drinking_water_short(target) == (year == 1)
        snapshot, = s.inspect_region(target).settlements
        assert snapshot.food_short == (snapshot.food_inventory < 0.55 - 1e-12)
        if year == 2:
            assert not web.diverted_water  # No irrigation was requested in either replay.
            assert web.civil_drinking_water[target] > 0
            assert s.observe_surface().wet[target] == pytest.approx(0.40)
    flows = [r for r in records if r.to_region == target]
    assert len(flows) == len(case["flows"])
    for record, expected in zip(flows, case["flows"], strict=True):
        assert record.first_need_year == s.opening_year + case["first_need"]
        assert record.year == s.opening_year + expected["year"]
        assert record.from_species_id == record.to_species_id == species
        for key in ("from_region", "to_region", "civilization_id", "active"):
            assert getattr(record, key) == expected[key]
        for key in ("amount", "source_before", "source_after", "target_before", "target_after"):
            assert getattr(record, key) == pytest.approx(expected[key], rel=0, abs=1e-13)


@pytest.mark.parametrize(
    "old,expected",
    [
        ("planets-coastal/6", PlanetsSession.MODEL),
        ("planets-coastal/6-original-weathering", PlanetsSession.ORIGINAL_MODEL),
    ],
)
def test_prior_saves_reconstruct_pending_requests_and_working_diversions(old, expected):
    original = PlanetsSession.create("earth-modern", 58104, model=expected)
    original.trigger_disaster("megadrought", 5665)
    saved = io.BytesIO()
    original.advance_to(original.opening_year + 2)
    original.save(saved)
    record = json.loads(saved.getvalue())
    record["model"] = old
    replay = PlanetsSession.load(io.BytesIO(json.dumps(record).encode()))
    assert replay.replay_model == expected and replay.upgraded_from_model == old
    for session in (original, replay):
        session.advance_to(session.opening_year + 12)
    assert (
        replay.world.food_web.societies.civil_water_transfers
        == original.world.food_web.societies.civil_water_transfers
    )
    assert replay.snapshot() == original.snapshot()
