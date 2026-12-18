"""The auroral display and city lights follow the native storm and settlement histories."""

import io
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from heaton_life.planet import PlanetConfig, PlanetsSession

CASE = json.loads(
    (Path(__file__).resolve().parents[3] / "vectors/planets/solar-storm-grid/params.json").read_text()
)


def test_modern_earth_outage_and_recovery_match_shared_vector():
    session = PlanetsSession.create(CASE["scenario"], CASE["seed"])
    sites = session.world.food_web.societies.settlements
    powered = {
        (site.region, site.species_id): site.industry.power_consumed
        for site in sites if site.industry.power_consumed > 0
    }
    report = session.trigger_disaster("solar_storm", setting=CASE["severity"])
    storm = report.solar_storm
    assert (report.year, report.end_year) == (CASE["year"], CASE["end_year"])
    assert report.affected_regions == CASE["affected_regions"]
    assert len(storm.settlements) == CASE["settlement_count"]
    assert {(s.region, s.species_id): s.power_before for s in storm.settlements} == powered
    assert [storm.aurora_strength_at(report.year + t) for t in (-1, 0, 1, 2, 3)] == pytest.approx(
        CASE["aurora_strength"]
    )
    for expected in CASE["observations"]:
        year = report.year + expected["offset"]
        session.advance_to(year)
        census = session.snapshot()
        assert sum(s.power_consumed > 0 for s in census.settlements) == expected["powered"]
        assert census.working_digital_links == expected["working_links"]
        assert sum(link.online for link in census.recovery_links) == expected["working_links"]
        assert sum(
            r.count for r in session.satellite_benefits if r.kind == "repair"
        ) == expected["repair_dispatches"]
    assert 0 < CASE["observations"][0]["powered"] < len(powered)
    assert CASE["observations"][1]["working_links"] > 0
    samples = {s.region: asdict(s) for s in storm.settlements}
    for expected in CASE["sample_settlements"]:
        observed = samples[expected["region"]]
        assert {k: observed[k] for k in expected if k != "power_before"} == {
            k: v for k, v in expected.items() if k != "power_before"
        }
        assert observed["power_before"] == pytest.approx(expected["power_before"], rel=1e-12)
    assert [report.working_links_before, report.working_links_after, report.working_links_at_end] == CASE["working_links"]



def test_digital_observer_dates_loss_and_recovery_in_a_long_advance():
    session = PlanetsSession.create(CASE["scenario"], CASE["seed"])
    first = session.world.food_web.first_working_digital_site()
    assert first is not None
    transitions = []
    online = True

    def observe(year, site):
        nonlocal online
        if online != (site is not None):
            online = site is not None
            transitions.append((year, online))
        if site is not None:
            assert site.industry.last_packet_peer > site.region

    session.world.digital_network_observed.append(observe)
    storm = session.trigger_disaster("solar_storm", setting=CASE["severity"])
    session.advance_to(storm.year + 10)
    assert transitions == [(storm.year, False), (storm.year + 1, True)]


def test_grid_repair_spends_only_surplus_and_runs_once_per_year():
    session = PlanetsSession.create(CASE["scenario"], CASE["seed"])
    storm = session.trigger_disaster("solar_storm", setting=2)
    site = next(s for s in session.world.food_web.societies.settlements
                if s.industry.grid_repair_work > 0.01)
    shop = site.industry
    balance = shop.grid_repair_work
    ore = shop.ore_inventory
    site.household_food = 0
    shop.repair_grid(site, storm.year + 1)
    assert shop.grid_repair_work == balance and shop.ore_inventory == ore
    site.household_food = 1
    shop.repair_grid(site, storm.year + 2)
    work = balance - shop.grid_repair_work
    assert 0 < work <= 0.005 + 1e-15
    assert 1 - site.household_food == pytest.approx(0.25 * work)
    assert ore - shop.ore_inventory == pytest.approx(0.25 * work)
    shop.repair_grid(site, storm.year + 2)
    assert balance - shop.grid_repair_work == work


def test_impact_during_the_outage_keeps_damaged_settlements_dark():
    session = PlanetsSession.create(CASE["scenario"], CASE["seed"])
    report = session.trigger_disaster("solar_storm", setting=CASE["severity"])
    session.trigger_asteroid_impact(CASE["region"])
    session.advance_to(report.end_year + 3)
    powered_now = {
        (s.region, s.species_id) for s in session.world.food_web.societies.settlements
        if s.industry.power_consumed > 0
    }
    meter = report.solar_storm.settlements
    restored = {(s.region, s.species_id) for s in meter if s.is_powered_at(session.age_years)}
    assert restored == powered_now
    assert 0 < len(restored) < len(meter)
    assert any(s.region == CASE["region"] and not s.is_powered_at(session.age_years) for s in meter)


def test_replay_and_save_keep_real_outages_and_do_not_relight_the_past():
    session = PlanetsSession.create(CASE["scenario"], CASE["seed"])
    report = session.trigger_disaster("solar_storm", setting=CASE["severity"])
    session.advance_to(report.end_year + 4)
    stream = io.BytesIO()
    session.save(stream)
    reopened = PlanetsSession.load(io.BytesIO(stream.getvalue()))
    assert reopened.world.disaster_history[-1].solar_storm == report.solar_storm
    during = reopened.replay_to(report.year + 1)
    assert all(s.restored_year is None or s.restored_year <= during.age_years
               for s in during.world.disaster_history[-1].solar_storm.settlements)
    during.advance_to(session.age_years)
    assert during.world.disaster_history[-1].solar_storm == report.solar_storm
    assert not reopened.replay_to(report.year, include_actions_at_year=False).world.disaster_history


@pytest.mark.parametrize("setting,profile", [(0, [0.5]), (1, [0.75]), (2, [1])])
def test_storm_aurora_on_a_lifeless_planet_with_no_grid(setting, profile):
    session = PlanetsSession.create(PlanetConfig(bands=4, sectors=8), seed=59)
    report = session.trigger_disaster("solar_storm", setting=setting)
    storm = report.solar_storm
    pressure = session.world.habitat.pressure_at(0)
    retained = min(1, 1.1 * pressure / (0.1 + pressure))
    assert not storm.settlements and report.affected_regions == 0
    assert storm.aurora_strength_at(storm.year - 1) == storm.aurora_strength_at(storm.end_year) == 0
    assert [storm.aurora_strength_at(storm.year + i) for i in range(len(profile))] == pytest.approx(
        [retained * strength for strength in profile]
    )
