"""Territorial decisions, their resource flows, and portable replay use the same rules."""

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from solar_fixture import solar_config

from heaton_life.planet import PlanetsSession, list_starters
from heaton_life.planet.simulator.conflicts import CivilizationConflicts
from heaton_life.planet.simulator.societies import PlanetsSocieties


def communities(*, witness=False):
    culture = PlanetsSocieties(5)
    first = culture.add(0, 0, 10, "Birds")
    second = culture.add(1, 0, 11, "Mammals")
    for site, harvest, level, food in ((first, 0.14, 7, 0.77), (second, 0.055, 3, 0.54)):
        site.stock = 1
        site.current_level = site.peak_level = level
        site.managed_crop = True
        site.household_food = food
        site.managed_harvest = harvest
    if witness:
        third = culture.add(2, 0, 12, "Fish")
        third.stock = 1
        third.current_level = third.peak_level = 5
        third.household_food = 0.8
        third.managed_harvest = 0.081
        third.managed_crop = False
    # Hold demography fixed in this budget test so the only varied input is the third party.
    web = SimpleNamespace(
        societies=culture,
        neighbors=[()],
        demography=SimpleNamespace(
            inhabitants=lambda _web, _site: 100, lose_settled_residents=lambda *_: None
        ),
        depth_at=lambda _region: 0,
        shore=SimpleNamespace(plants=SimpleNamespace(population=SimpleNamespace(stock=[1]))),
    )
    world = SimpleNamespace(
        food_web=web,
        _water_disputes=SimpleNamespace(claims={}),
        exchanges=SimpleNamespace(history=[]),
        disasters=SimpleNamespace(active=[]),
        livelihood=SimpleNamespace(reset_after_conflict=lambda _year: None),
    )
    return world, first, second


def test_a_producing_neighbor_can_fund_a_guarantee_after_talks_failed():
    def evolve(witness):
        world, _, _ = communities(witness=witness)
        politics = CivilizationConflicts(2)
        politics.discover(world, 0)
        for year in range(1, 16):
            politics.step(world, year)
            politics.discover(world, year)
        return politics.history, world.food_web.societies

    alone, _ = evolve(False)
    conceded = next(e for e in alone if e.reason == "jurisdiction_conceded")
    failed = next(e for e in alone if e.reason == "administration_failed")
    assert conceded.controller_civilization_id == conceded.claimant_civilization_id != 0
    assert conceded.tribute == 0  # The losing settlement has no exportable food.
    assert conceded.administration_cost > 0
    assert failed.controller_civilization_id == 0
    assert failed.administration_cost > conceded.administration_cost
    assert {e.reason for e in alone} >= {"overlapping_claim", "failed_talks", "truce_held"}
    guaranteed, culture = evolve(True)
    by_reason = {e.reason: e for e in guaranteed}
    guarantee = by_reason["guarantee"]
    assert guarantee.year >= by_reason["failed_talks"].year + 2
    assert guarantee.year == by_reason["guaranteed_use"].year
    assert by_reason["truce_held"].territory_term == "charter"
    donor = culture.at(2)
    assert guarantee.guarantor_civilization_id == donor.civilization_id
    pledge = next(
        e
        for e in culture.food_relief
        if e.year == guarantee.year and e.from_civilization_id == donor.civilization_id
    )
    assert pledge.food_sent == pytest.approx(0.025)
    assert pledge.food_received == pledge.food_sent
    assert "jurisdiction_conceded" not in by_reason


@pytest.mark.parametrize("funded", [False, True])
def test_prosperous_residents_object_to_repeated_levies(funded):
    world, governor, community = communities()
    culture = world.food_web.societies
    politics = CivilizationConflicts(2)
    politics.discover(world, 0)
    for year in range(1, 12):
        if year >= 9:
            # An abundant new harvest lets both settlements afford the next review.
            governor.household_food, community.household_food = 0.8, 0.83
        if funded and year == 9:
            witness = culture.add(2, 0, 12, "Fish")
            witness.stock = 1
            witness.current_level = witness.peak_level = 5
            witness.household_food = 0.8
            witness.managed_harvest = 0.081
            witness.managed_crop = False
        politics.step(world, year)
        politics.discover(world, year)
        snapshot = politics.territory.snapshots()
        politics.discover(world, year)
        assert snapshot == politics.territory.snapshots()
    notices = {e.reason: e for e in politics.history}
    first = notices["jurisdiction_conceded"]
    assert first.controller_civilization_id == governor.civilization_id
    assert first.year == 8
    assert min(community.household_food, governor.household_food) >= 0.55
    if funded:
        hearing = notices["joint_control_restored"]
        assert (hearing.controller_civilization_id, hearing.guarantor_civilization_id) == (
            0,
            witness.civilization_id,
        )
        pledge = next(
            e
            for e in culture.food_relief
            if e.year == hearing.year and e.from_civilization_id == witness.civilization_id
        )
        assert pledge.to_civilization_id == community.civilization_id
        assert pledge.food_received == pytest.approx(0.025)
        assert "levy_challenged" not in notices
    else:
        hearing = notices["levy_challenged"]
        assert hearing.controller_civilization_id == governor.civilization_id
    assert hearing.year == 11
    assert hearing.claimant_civilization_id == community.civilization_id
    assert hearing.tribute == pytest.approx(0.15)  # Two actual payments of .075.
    assert hearing.public_signal == "sustained_levy"


def test_integration_pools_food_and_does_not_count_the_same_delivery_twice():
    world, first, second = communities()
    first.managed_harvest = second.managed_harvest = 0.12
    first.current_level = second.current_level = 4
    first.peak_level = second.peak_level = 4
    first.household_food = 0.9
    second.household_food = 0.61
    politics = CivilizationConflicts(4)
    for year in range(4):
        politics.discover(world, year)
        politics.discover(world, year)
    agreements = [e for e in politics.history if e.phase == "agreement"]
    assert [(e.reason, e.year) for e in agreements] == [("charter_signed", 0), ("integrated", 3)]
    assert agreements[0].territory_term == "charter"
    first.household_food, second.household_food = 0.61, 0.35
    before = first.household_food + second.household_food
    politics.discover(world, 4)
    shipment = world.food_web.societies.food_relief[-1]
    assert shipment.year == 4 and shipment.food_received == pytest.approx(0.12)
    assert first.household_food + second.household_food == pytest.approx(before)
    assert politics.territory.snapshots()[0].term == "integration"


@pytest.mark.parametrize(
    "source_model", ["planets-coastal/15", "planets-coastal/15-original-weathering"]
)
def test_v15_replays_with_current_politics_and_its_original_weathering(source_model):
    model = (
        PlanetsSession.ORIGINAL_MODEL
        if source_model.endswith("original-weathering")
        else PlanetsSession.MODEL
    )
    original = PlanetsSession.create("earth-modern", 226, model=model)
    for region in (5665, 5664):
        original.set_water_relief(region, False)
    original.apply_exchange("divert_freshwater", 5665, 5664, percent=50)
    for region in (5665, 5664, 5793):
        original.trigger_disaster("megadrought", region)
    original.advance_to(original.age_years + 15)
    output = io.BytesIO()
    original.save(output)
    record = json.loads(output.getvalue())
    record["model"] = source_model
    migrated = PlanetsSession.load(io.BytesIO(json.dumps(record).encode("utf-8")))
    assert migrated.upgraded_from_model == source_model
    assert migrated.replay_model == model
    assert migrated.world.territories == original.world.territories
    assert migrated.world.conflict_history == original.world.conflict_history
    assert migrated.inspect_region(5665) == original.inspect_region(5665)


def test_territorial_politics_matches_shared_world_vector():
    rules = json.loads(
        (
            Path(__file__).resolve().parents[3] / "vectors/planets/territorial-politics/params.json"
        ).read_text()
    )
    source, target, outside = rules["source"], rules["target"], rules["outside"]
    for case in rules["cases"]:
        session = PlanetsSession.create(rules["starter"], rules["seed"])
        start = session.age_years
        if case["drought"]:
            for region in (source, target):
                session.set_water_relief(region, False)
            session.apply_exchange("divert_freshwater", source, target, percent=50)
            if case["trade"]:
                session.apply_exchange(
                    "open_trade_route", target, source, 3000021, 3000021, option="food"
                )
            for region in (source, target, outside):
                session.trigger_disaster("megadrought", region)
        session.advance_to(start + rules["duration"])
        events = [
            {
                "year": e.year - start,
                "phase": e.phase,
                "reason": e.reason,
                "region": e.territory_region,
                "term": e.territory_term,
                "claimant": e.claimant_civilization_id,
                "controller": e.controller_civilization_id,
                "guarantor": e.guarantor_civilization_id,
            }
            for e in session.world.conflict_history
            if e.cause == "territory"
        ]
        assert events == case["events"], case["name"]
        rights = [
            {
                "region": e.region,
                "term": e.term,
                "claimant": e.claimant_civilization_id,
                "controller": e.controller_civilization_id,
                "guarantor": e.guarantor_civilization_id,
                "trust": e.trust,
                "grievance": e.grievance,
            }
            for e in session.world.territories
        ]
        assert rights == case["rights"], case["name"]
        assert [
            session.inspect_region(i).intelligent_population for i in (source, target, outside)
        ] == case["populations"], case["name"]


def test_independently_evolved_settlements_fight_over_the_same_harvest():
    config = next(s.config for s in list_starters() if s.id == "solar-earth")
    config.bands, config.sectors = 8, 16
    session = PlanetsSession.create(config, 29924)
    outbreak = session.advance_to_next_war(4_540_000_000)
    assert outbreak is not None
    assert outbreak.cause == "territory"
    assert outbreak.public_signal == "unequal_access"
    assert outbreak.phase == "war"
    assert session.age_years == 2_692_000_005
    assert outbreak.first_region == outbreak.second_region == 24
    sites = session.world.food_web.societies.settlements
    pair = (outbreak.first_civilization_id, outbreak.second_civilization_id)
    first, second = (
        next(s for s in sites if s.region == outbreak.first_region and s.civilization_id == civ)
        for civ in pair
    )
    assert pair == (5, 8)
    assert (first.current_level, second.current_level) == (3, 3)
    assert first.managed_crop == second.managed_crop
    a = (first.managed_harvest + first.cooperative_catch) / first.stock
    b = (second.managed_harvest + second.cooperative_catch) / second.stock
    assert min(a, b) > 0 and max(a, b) > 2 * min(a, b)
    session.advance_to(session.age_years + 20)
    (end,) = (
        e
        for e in session.world.conflict_history
        if e.started_year == outbreak.started_year
        and (e.first_civilization_id, e.second_civilization_id) == pair
        and e.phase == "ceasefire"
    )
    assert end.year == outbreak.year + 4
    assert (end.reason, end.territory_term) == ("provisions_exhausted", "charter")
    assert end.withdrawing_civilization_id == first.civilization_id
    assert (end.first_deaths, end.second_deaths) == (66_612, 16_653)
    assert any(
        e.year == end.year + 3
        and e.started_year == outbreak.started_year
        and (e.first_civilization_id, e.second_civilization_id) == pair
        and (e.phase, e.reason, e.territory_term) == ("peace", "truce_held", "charter")
        for e in session.world.conflict_history
    )
    assert end.first_food_lost > 0 and end.second_food_lost > 0
    assert end.first_deaths > 0 and end.second_deaths > 0
    assert not session.world.action_history


def test_generated_territory_loses_and_regains_joint_government():
    case = json.loads(
        (
            Path(__file__).resolve().parents[3] / "vectors/planets/territorial-politics/params.json"
        ).read_text()
    )["generated"]
    config = solar_config(case["starter"])
    config.bands, config.sectors = case["bands"], case["sectors"]
    session = PlanetsSession.create(config, case["seed"])
    shift = case["harvest_shift"]
    session.advance_to(shift["year"])
    # Both settlements and their charter arose unaided. For one dim year, give the
    # community with depleted stores a greater share of the same total harvest.
    (right,) = (r for r in session.world.territories if r.region == case["region"])
    assert right.term == "charter" and right.controller_civilization_id == 0
    sites = session.world.food_web.societies.settlements
    first, second = (
        next(s for s in sites if s.region == case["region"] and s.civilization_id == civ)
        for civ in (case["first"], case["second"])
    )
    first_harvest, second_harvest = first.managed_harvest, second.managed_harvest
    assert first_harvest > 0 and second_harvest > 0
    first.household_food = shift["first_food"]
    moved = second_harvest * shift["second_to_first"]
    first.managed_harvest += moved
    second.managed_harvest -= moved
    session.adjust_sunlight(shift["sunlight_percent"], 1)
    session.advance_to(shift["year"] + 1)
    first.managed_harvest, second.managed_harvest = first_harvest, second_harvest
    session.advance_to(case["end"])
    events = [
        {
            "year": e.year,
            "phase": e.phase,
            "reason": e.reason,
            "term": e.territory_term,
            "claimant": e.claimant_civilization_id,
            "controller": e.controller_civilization_id,
        }
        for e in session.world.conflict_history
        if e.cause == "territory"
        and e.territory_region == case["region"]
        and (e.first_civilization_id, e.second_civilization_id) == (case["first"], case["second"])
    ]
    assert events == case["events"]
    assert any(event["reason"] == "charter_breached" for event in events)
    assert any(event["phase"] == "war" for event in events)
    assert any(event["term"] == "exclusive" for event in events)
    title, challenge, hearing = (
        next(
            e
            for e in session.world.conflict_history
            if e.territory_region == case["region"]
            and (e.first_civilization_id, e.second_civilization_id)
            == (case["first"], case["second"])
            and e.year >= events[0]["year"]
            and e.reason == reason
        )
        for reason in ("jurisdiction_conceded", "levy_challenged", "joint_control_restored")
    )
    assert challenge.year - title.year == 20
    assert hearing.year - challenge.year == 5
    assert challenge.public_signal == "sustained_levy"
    assert hearing.tribute > title.tribute
    assert hearing.administration_cost > title.administration_cost > 0
    assert hearing.public_signal == "sustained_levy"
    (right,) = (r for r in session.world.territories if r.region == case["region"])
    assert right.term == "charter"
    assert right.controller_civilization_id == 0


def test_charter_can_break_after_a_witnessed_harvest_shift():
    def review(year, shifted):
        world, first, second = communities()
        first.household_food, second.household_food = 0.66, 0.73
        first.managed_harvest, second.managed_harvest = 0.16, 0.08
        politics = CivilizationConflicts(2)
        politics.discover(world, 0)
        if shifted:
            first.managed_harvest, second.managed_harvest = 0.054, 0.20
        politics.discover(world, year)
        return [(e.reason, e.trust, e.grievance) for e in politics.history]

    charter = [("charter_signed", 1, 0)]
    assert review(1, False) == charter
    assert review(1, True) == [*charter, ("charter_breached", -1, 1)]
    assert review(1_000_000, True) == charter
