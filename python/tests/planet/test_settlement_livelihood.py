"""Shared short-clock census, pantry observations, and replay compatibility."""

import io
import json
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession

VECTOR = Path(__file__).resolve().parents[3] / "vectors/planets/settlement-livelihood/params.json"


def saved(session):
    stream = io.BytesIO()
    session.save(stream)
    return stream.getvalue()


@pytest.mark.parametrize("side", ("control", "changed"))
def test_household_census_matches_shared_measurements(side):
    case = json.loads(VECTOR.read_text())
    session = PlanetsSession.create(case["starter"], case["seed"])
    if side == "changed":
        session.adjust_water(case["water_change_percent"])
    for row in case["observations"]:
        year = case["opening_year"] + row["elapsed_years"]
        session.advance_to(year)
        snapshot = session.snapshot()
        site = next(
            s
            for s in snapshot.settlements
            if s.region == case["region"] and s.species_id == case["species_id"]
        )
        assert snapshot.intelligent_population == row[side + "_population"]
        assert (
            snapshot.intelligent_population
            == session.world.biosphere_history[-1].intelligent_population
        )
        assert site.food_inventory == pytest.approx(row[side + "_food"], abs=1e-12)
        assert site.inhabitants == row[side + "_residents"]
        assert site in session.inspect_region(site.region).settlements
    assert [sample.year - session.opening_year for sample in session.world.biosphere_history] == [
        0,
        1,
        10,
        100,
        1000,
    ]
    replay = PlanetsSession.load(io.BytesIO(saved(session)))
    assert replay.snapshot() == session.snapshot()
    assert replay.world.biosphere_history == session.world.biosphere_history
    rewind = session.replay_to(case["opening_year"] + 10)
    assert rewind.snapshot().intelligent_population == case["observations"][2][side + "_population"]
    rewind.advance_to(session.age_years)
    assert rewind.snapshot() == session.snapshot()


def test_only_migration_retains_an_unavailable_intervention():
    s = PlanetsSession.create("earth-modern", 58104)
    s.give_settlement_supplies(3000021, 6186, "ore", 1)
    record = json.loads(saved(s))
    record["actions"][0]["species_id"] = 1

    def read(rec):
        return PlanetsSession.load(io.BytesIO(json.dumps(rec).encode()))

    with pytest.raises(ValueError):
        read(record)
    migrated = read(record | {"model": "planets-coastal/3"})
    assert migrated.upgraded_from_model == "planets-coastal/3"
    now = json.loads(saved(migrated))
    assert now["model"] == PlanetsSession.MODEL
    assert now["actions"][0] == record["actions"][0] | {
        "unavailable": "Recipient or intervention unavailable under updated rules."
    }
    assert saved(migrated.replay_to(s.opening_year)) == saved(migrated)
    assert saved(read(now)) == saved(migrated)
    invalid = dict(now, actions=[now["actions"][0] | {"percent": 500}])
    with pytest.raises(ValueError):
        read(invalid)
    for model in ("planets-coastal/3-original-weathering", "planets-coastal/1"):
        old = json.loads(saved(PlanetsSession.create("solar-earth", 9)))
        old["model"] = model
        assert json.loads(saved(read(old)))["model"] == PlanetsSession.ORIGINAL_MODEL


def test_food_gift_feeds_households_without_changing_factory_stocks():
    session = PlanetsSession.create("earth-modern", 58104)
    region, species = 6186, 3000021
    site = next(s for s in session.world.food_web.societies.settlements if s.region == region)
    stock = site.industry.food_inventory
    session.advance_to(session.opening_year + 3)
    before = session.snapshot().intelligent_population
    gift = session.give_settlement_supplies(species, region, "food", 7)
    assert gift.after == pytest.approx(gift.before + 0.07)
    assert site.industry.food_inventory == stock
    assert session.snapshot().intelligent_population == before
    session.advance_to(session.opening_year + 15)
    assert [sample.year - session.opening_year for sample in session.world.biosphere_history] == [
        0,
        1,
        3,
        4,
        13,
        15,
    ]
    assert (
        session.world.biosphere_history
        == PlanetsSession.load(io.BytesIO(saved(session))).world.biosphere_history
    )


def test_new_site_uses_ecological_founder_census_until_it_has_working_tools():
    session = PlanetsSession.create("earth-modern", 58104)
    web = session.world.food_web
    site = next(s for s in web.societies.settlements if s.region == 6186)
    native = web.settlement_population(site)
    cohort = next(c for c in web.demography.cohorts[native] if c.species_id == site.species_id)
    site.current_level = site.peak_level = 0
    assert cohort.intelligent
    surveyed = int(cohort.counts[site.region])
    cohort.counts[site.region] = 1
    web.demography.update(web, web.year + 1_000_000)
    assert cohort.counts[site.region] == surveyed
