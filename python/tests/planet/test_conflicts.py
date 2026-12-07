"""War events, player time controls, and portable replay use the same history."""

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from heaton_life.planet import PlanetsSession
from heaton_life.planet.simulator.conflicts import CivilizationConflicts, _support
from heaton_life.planet.simulator.societies import PlanetsSocieties

SOURCE, TARGET, OUTSIDE = 5665, 5664, 5793


def dry_canal(seed):
    session = PlanetsSession.create("earth-modern", seed)
    session.apply_exchange("divert_freshwater", SOURCE, TARGET, percent=50)
    for region in (SOURCE, TARGET):
        session.set_water_relief(region, False)
    for region in (SOURCE, TARGET, OUTSIDE):
        session.trigger_disaster("megadrought", region)
    return session


def test_quiet_modern_earth_does_not_stop_the_clock_or_draw_for_war():
    session = PlanetsSession.create("earth-modern", 226)
    initial = session.world._conflicts.rng.state
    target = session.opening_year + 1000
    assert session.advance_to_next_war(target) is None
    assert session.age_years == target
    assert session.world.conflict_history == ()
    assert session.world._conflicts.rng.state == initial


def test_restored_session_stops_on_nuclear_escalation_and_matches_uninterrupted_history():
    session = dry_canal(226)
    start = session.opening_year
    target = start + 40
    notices = []
    session.world.conflict_observed.append(notices.append)
    war = session.advance_to_next_war(target)
    assert war and war.phase == "war" and war.year == session.age_years
    assert {war.first_region, war.second_region} == {SOURCE, TARGET}
    assert war.first_deaths > 0 and war.second_deaths > 0
    assert 0 < war.first_support_food <= war.first_food_lost
    assert 0 < war.second_support_food <= war.second_food_lost
    save = io.BytesIO()
    session.save(save)
    replay = PlanetsSession.load(io.BytesIO(save.getvalue()))
    assert replay.world.conflict_history == tuple(notices)
    escalation = replay.advance_to_next_war(target)
    assert escalation and escalation.phase == "nuclear" and escalation.year == replay.age_years
    assert all(
        event.phase == "war_year"
        for event in replay.world.conflict_history
        if war.year < event.year < escalation.year
    )
    disaster = next(d for d in replay.world.disasters.history if d.kind == "nuclear_war")
    assert disaster.automatic and disaster.year == escalation.year
    assert disaster.managed_food_after < disaster.managed_food_before
    assert disaster.working_links_after < disaster.working_links_before
    assert replay.world.action_history == session.world.action_history
    assert replay.advance_to_next_war(target) is None
    assert replay.age_years == target
    assert disaster.completed

    direct = dry_canal(226)
    direct.advance_to(target)
    for year in range(war.year + 1, target + 1):
        session.advance_to(year)
    for other in (session, replay):
        assert other.world.conflict_history == direct.world.conflict_history
        assert other.world.disasters.history == direct.world.disasters.history
        assert other.world.water_dispute_history == direct.world.water_dispute_history
        for region in (SOURCE, TARGET, OUTSIDE):
            assert other.inspect_region(region) == direct.inspect_region(region)
    assert tuple(notices) == session.world.conflict_history


def test_shared_conflict_histories_and_regional_censuses():
    path = Path(__file__).resolve().parents[3] / "vectors/planets/civilization-conflict/params.json"
    spec = json.loads(path.read_text())
    source, target, outside = spec["source"], spec["target"], spec["outside"]
    for case in spec["cases"]:
        session = PlanetsSession.create(spec["starter"], case["seed"])
        start = session.opening_year
        if case["canal"]:
            session.apply_exchange("divert_freshwater", source, target, percent=50)
        for region in (source, target):
            session.set_water_relief(region, case["domestic_relief"])
        for region in case["drought_centers"]:
            session.trigger_disaster("megadrought", region)
        stops = []
        while session.age_years < start + spec["end_year"]:
            stop = session.advance_to_next_war(start + spec["end_year"])
            if stop:
                assert stop.year == session.age_years
                stops.append(stop.year - start)
        assert stops == case["clock_stops"], case["name"]
        events = [
            {
                "year": e.year - start,
                "phase": e.phase,
                "reason": e.reason,
                "first_deaths": e.first_deaths,
                "second_deaths": e.second_deaths,
            }
            for e in session.world.conflict_history
        ]
        assert events == case["events"], case["name"]
        withdrawals = [
            {
                "year": e.year - start,
                "civ": e.withdrawing_civilization_id,
                "water_term": e.water_term,
            }
            for e in session.world.conflict_history
            if e.phase == "ceasefire" and e.withdrawing_civilization_id
        ]
        assert withdrawals == case["withdrawals"], case["name"]
        for term in withdrawals:
            final_claim = session.world.water_dispute_history[-1]
            assert final_claim.phase == "closed" and final_claim.control == "existing_diversion"
            if not term["water_term"]:
                continue
            decision = next(
                e
                for e in session.world.water_dispute_history
                if e.year - start == term["year"] and e.phase == "armistice"
            )
            if term["water_term"] == "upstream_drinking_first":
                assert (
                    decision.target_civilization_id == term["civ"] and decision.control == "shared"
                )
            else:
                assert (
                    decision.source_civilization_id == term["civ"]
                    and decision.control == "existing_diversion"
                )
        assert [
            session.inspect_region(r).intelligent_population for r in (source, target, outside)
        ] == case["populations"], case["name"]
        assert (
            sum(d.automatic and d.kind == "nuclear_war" for d in session.world.disasters.history)
            == case["nuclear_disasters"]
        ), case["name"]


def test_equal_access_or_no_crop_stays_peaceful_and_real_sharing_settles_a_claim():
    culture = PlanetsSocieties(4)
    donor = culture.add(0, 0, 2, "Birds")
    neighbor = culture.add(1, 0, 3, "Mammals")
    for site in (donor, neighbor):
        site.current_level = 3
        site.managed_crop = True
        site.stock = 1.0
        site.managed_harvest = 0.12
    donor.household_food, neighbor.household_food = 0.54, 0.44
    crop = SimpleNamespace(stock=[0.0])
    web = SimpleNamespace(
        societies=culture,
        demography=SimpleNamespace(inhabitants=lambda _w, _s: 500),
        depth_at=lambda _r: 0.0,
        shore=SimpleNamespace(plants=SimpleNamespace(population=crop)),
    )
    world = SimpleNamespace(
        food_web=web,
        _water_disputes=SimpleNamespace(claims={}),
        exchanges=SimpleNamespace(history=[]),
        disasters=SimpleNamespace(active=[]),
    )
    politics = CivilizationConflicts(1)

    politics.discover(world, 1)
    crop.stock[0] = 1.0
    politics.discover(world, 2)
    assert politics.history == []  # Hungry neighbors with equal harvests.
    neighbor.managed_harvest = 0.04
    crop.stock[0] = 0.0
    politics.discover(world, 3)
    assert politics.history == []  # No crop left for either side to claim.
    crop.stock[0] = 1.0
    politics.discover(world, 4)
    assert politics.history[-1].reason == "unequal_harvest"
    before = donor.household_food, neighbor.household_food
    assert politics.step(world, 5)
    peace = politics.history[-1]
    assert (peace.phase, peace.reason, peace.sharing_civilization_id) == (
        "peace",
        "food_shared",
        donor.civilization_id,
    )
    assert peace.first_deaths == peace.second_deaths == 0
    assert peace.shared_food > 0
    shipment = culture.food_relief[-1]
    assert shipment.from_civilization_id == donor.civilization_id
    assert shipment.to_civilization_id == neighbor.civilization_id
    assert shipment.food_received == shipment.food_sent == peace.shared_food
    assert (before[0] - donor.household_food) * donor.stock == pytest.approx(peace.shared_food)
    assert (neighbor.household_food - before[1]) * neighbor.stock == pytest.approx(
        peace.shared_food
    )


def test_only_a_reachable_home_settlement_can_supply_a_conflict():
    culture = PlanetsSocieties(4)
    contested = culture.add(0, 0, 2, "Birds")
    remote = culture.add(2, 2, 2, "Birds", founder=contested)
    local = culture.add(1, 1, 2, "Birds", founder=contested)
    for site in (contested, remote, local):
        site.stock, site.current_level, site.household_food = 1, 3, 0.9
    remote.stock = 100
    web = SimpleNamespace(
        societies=culture,
        neighbors=[(1,), (0, 2), (1,)],
        demography=SimpleNamespace(inhabitants=lambda _w, _s: 500),
    )
    supply, sender = _support(web, contested)
    assert sender is local
    assert supply == pytest.approx(0.04)
    local.current_level = 0
    assert _support(web, contested) == (0, None)
