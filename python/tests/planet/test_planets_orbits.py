"""Spaceflight follows industrial work, powered ground stations and dated replacement."""

import io
import json
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession
from heaton_life.planet.simulator.industry import PlanetsIndustry
from heaton_life.planet.simulator.societies import PlanetsSocieties

CASE = json.loads(
    (Path(__file__).resolve().parents[3] / "vectors/planets/orbits/params.json").read_text()
)


@pytest.mark.parametrize("case", CASE["cases"], ids=lambda c: c["starter"])
def test_orbital_lifecycle_in_both_native_libraries(case):
    session = PlanetsSession.create(case["starter"], case["seed"])
    assert session.replay_model == CASE["spec_version"]
    for step in case["steps"]:
        year = step["year"]
        session.advance_to(year)
        assert [
            [s.civilization_id, s.slot, s.region, s.launch_year, s.retirement_year, s.active]
            for s in session.satellites
        ] == step["satellites"]
        assert [
            [s.civilization_id, s.from_region, s.to_region, s.sent, s.received]
            for s in session.satellite_links
        ] == step["links"]
        assert all(link.year == year for link in session.satellite_links)
    assert [
        [e.year, e.civilization_id, e.phase, e.region] for e in session.satellite_history
    ] == case["events"]


def test_each_relay_era_ends_with_one_retirement_notice():
    culture, first = _spaceport()
    second = culture.add(1, 1, 1, "Birds", survey_name="A")
    second.stock = 1
    port = second.industry
    port.power_consumed = 0.0003
    port.computer_operations = port.packets_received = 1
    fleet = culture.spaceflight
    for year in (100, 126, 152, 153, 200, 201):
        first.industry._last_production_year = year
        fleet.refresh(year, culture.sites, [first])
    fleet.age(300)
    assert [(e.year, e.phase) for e in fleet.history] == [
        (100, "first_launch"),
        (124, "last_retired"),
        (153, "online"),
        (176, "offline"),
        (179, "last_retired"),
        (201, "restored"),
        (224, "offline"),
        (227, "last_retired"),
    ]


def test_orbital_renewal_matches_a_single_jump_and_reopen():
    split = PlanetsSession.create("earth-modern", 58104)
    jump = split.restart_from_formation()
    original = split.satellites
    assert len(original) == 48 and all(t.commissioned for t in original)
    for offset in (1, 23, 24, 26, 38, 100, 10_000):
        split.advance_to(split.opening_year + offset)
    jump.advance_to(split.age_years)
    save = io.BytesIO()
    split.save(save)
    reopened = PlanetsSession.load(io.BytesIO(save.getvalue()))
    for session in (jump, split, reopened):
        assert session.satellites == split.satellites
        assert session.satellite_links == split.satellite_links
        assert session.satellite_history == split.satellite_history
        assert all(e.phase == "survey" for e in session.satellite_history)
        assert len(session.satellites) == 48
        assert all(
            not t.commissioned and t.launch_year > session.opening_year for t in session.satellites
        )
        assert len(session.satellite_links) == 24
        assert all(k.sent and k.received for k in session.satellite_links)
    assert all(t.commissioned for t in original)


def test_outage_without_retirement_and_restoration():
    session = PlanetsSession.create("earth-modern", 58104)
    opening = session.satellites
    session.trigger_disaster("solar_storm", setting=2)
    assert len(session.satellites) == len(opening)
    # Most ground districts still have a receiver, but all lost two-way service.
    assert sum(s.active for s in session.satellites) == 40
    assert not session.satellite_links
    assert sum(e.phase == "offline" for e in session.satellite_history) == 6
    session.advance_to(session.opening_year + 1)
    assert len(session.satellite_links) == 20
    assert sum(e.phase == "restored" for e in session.satellite_history) == 5
    session.advance_to(session.opening_year + 8)
    assert len(session.satellite_links) == 24
    assert session.satellites == opening


def _spaceport():
    culture = PlanetsSocieties(3)
    home = culture.add(0, 0, 1, "Birds", survey_name="A")
    home.stock = home.trained_helpers = 1.0
    home.current_level = 9
    home.industry = shop = PlanetsIndustry.provision_precision_bench()
    shop._last_production_year = 100
    shop.machine_output = 0.002
    shop.electronic_readings = shop.computer_operations = shop.packets_received = 1
    shop.power_consumed = 0.0003
    return culture, home


@pytest.mark.parametrize(
    "attribute,missing",
    [
        ("_last_production_year", 99),
        ("_electricity", 0.00009),
        ("machine_output", 0.00099),
        ("electronic_readings", 0),
        ("refined_material", 0.007),
        ("_labor", 0.00199),
        ("_food", 0.001),
        ("_food_for_sale", 0.0599),
    ],
)
def test_missing_one_input_never_partially_charges_a_launch(attribute, missing):
    culture, site = _spaceport()
    shop = site.industry
    setattr(shop, attribute, missing)
    before = vars(shop).copy()
    culture.spaceflight.refresh(100, [site], [site])
    assert not culture.spaceflight.satellites
    assert not culture.spaceflight.history
    assert before == vars(shop)


def test_one_order_per_government_per_shift_and_dark_spacecraft_survive_ground_loss():
    culture, site = _spaceport()
    fleet, shop = culture.spaceflight, site.industry
    before = shop.available_power, shop.available_fitting_labor
    for _ in range(2):
        fleet.refresh(100, [site], [site])
    assert len(fleet.satellites) == 1
    assert shop.available_power == before[0] - 0.0001
    assert shop.available_fitting_labor == before[1] - 0.002
    assert shop.power_consumed == 0.0003
    shop._last_production_year = 101
    site.current_level = 8
    fleet.refresh(101, [site], [site])
    assert len(fleet.satellites) == 1
    shop._last_production_year = 102
    site.current_level = 9
    fleet.refresh(102, [site], [site])
    assert len(fleet.satellites) == 2
    assert not fleet.links(102, [site])
    fleet.refresh(103, [])
    assert len(fleet.satellites) == 2 and not any(k.active for k in fleet.satellites)
    fleet.age(124)
    assert [k.slot for k in fleet.satellites] == [1]
    fleet.age(1_000_000)
    assert not fleet.satellites
    assert [(k.year, k.phase) for k in fleet.history] == [
        (100, "first_launch"),
        (128, "last_retired"),
    ]


def test_event_history_retains_both_ends_and_stable_ties():
    culture, first = _spaceport()
    second = culture.add(1, 1, 1, "Birds", survey_name="A")
    second.stock = second.trained_helpers = 1.0
    second.industry.power_consumed = 0.0003
    second.industry.computer_operations = 1
    assert first.civilization_id == second.civilization_id
    fleet = culture.spaceflight
    for year in range(100, 800):
        first.industry = PlanetsIndustry.provision_precision_bench()
        shop = first.industry
        shop._last_production_year = year
        shop.machine_output = 0.002
        shop.power_consumed = 0.0003
        shop.electronic_readings = shop.computer_operations = shop.packets_received = 1
        second.industry.packets_received = year % 2
        fleet.refresh(year, culture.sites, [first])
    assert len(fleet.history) == 512
    assert fleet.history[0].phase == "first_launch"
    assert fleet.history[1].phase == "online"
    assert fleet.history[-1].year == 799
    assert fleet.history[-1].phase == "restored"
    assert all(a.year <= b.year for a, b in zip(fleet.history, fleet.history[1:]))


ASSISTANCE = json.loads(
    (
        Path(__file__).resolve().parents[3] / "vectors/planets/satellite-coordination/params.json"
    ).read_text()
)


@pytest.mark.parametrize("case", ASSISTANCE["cases"], ids=lambda c: c["scenario"])
def test_paid_assistance_and_replay_match_both_native_libraries(case):
    world = PlanetsSession.create(case["starter"], case["seed"])
    assert world.replay_model == ASSISTANCE["spec_version"]
    if case["disaster"]:
        world.trigger_disaster(case["disaster"], case["region"], case["setting"])
    for step in case["checks"]:
        world.advance_to(world.opening_year + step["offset"])
        assert world.snapshot().working_digital_links == step["links"]
        assert [
            [
                a.civilization_id,
                a.kind,
                a.count,
                a.first_year,
                a.first_from,
                a.first_to,
                a.year,
                a.from_region,
                a.to_region,
            ]
            for a in world.satellite_benefits
        ] == step["actions"]
    save = io.BytesIO()
    world.save(save)
    replay = PlanetsSession.load(io.BytesIO(save.getvalue()))
    assert replay.satellite_benefits == world.satellite_benefits
