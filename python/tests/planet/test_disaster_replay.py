"""Check the portable player-action sequence, including a mixed same-year replay."""

import io
import json
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession

VECTOR = Path(__file__).resolve().parents[3] / "vectors/planets/player-disasters/params.json"


def save(session):
    stream = io.BytesIO()
    session.save(stream)
    return stream.getvalue()


def test_mixed_actions_match_shared_vector_and_resume_after_reopening():
    case = json.loads(VECTOR.read_text())
    session = PlanetsSession.create(case["starter"], case["seed"])
    opening = session.opening_year
    for action in case["actions"]:
        session.advance_to(opening + action["offset"])
        region = action["requested_region"]
        report = (
            session.trigger_asteroid_impact(region)
            if action["kind"] == "chicxulub_impact"
            else session.trigger_disaster(action["kind"], region)
        )
        assert report.region == action["resolved_region"]
    wire = save(session)
    record = json.loads(wire)
    assert record["format"] == PlanetsSession.ACTION_SAVE_FORMAT and "impacts" not in record
    assert [a["kind"] for a in record["actions"]] == [a["kind"] for a in case["actions"]]
    reopened = PlanetsSession.load(io.BytesIO(wire))
    assert save(reopened) == wire
    before = reopened.replay_to(opening, include_actions_at_year=False)
    assert before.snapshot().working_digital_links > 0 and not before.world.action_history
    first_day = reopened.replay_to(opening)
    assert len(first_day.world.action_history) == 3
    assert first_day.snapshot().working_digital_links == 0
    for row in case["observations"]:
        age = opening + row["offset"]
        session.advance_to(age)
        while reopened.age_years < age:
            reopened.advance_to(reopened.age_years + 1)
        snap = session.snapshot()
        assert snap == reopened.snapshot()
        assert snap.current_level == row["level"] and snap.working_digital_links == row["links"]
        assert sum(g.living_species for g in snap.groups) == row["species"]
        assert snap.intelligent_population == row["residents"]
        assert snap.biomass == pytest.approx(row["biomass"], rel=1e-9)
    assert all(r.completed for r in reopened.world.disaster_history)
    assert reopened.world.disaster_history == session.world.disaster_history


def test_pre_climatology_save_keeps_its_original_polar_coast_on_load():
    case = json.loads(VECTOR.read_text())
    opened = PlanetsSession.create(case["starter"], case["seed"])
    record = json.loads(save(opened))
    del record["config"]["opening"]["regional_temperature_k"]
    # Earlier saves contain their original terrain and global baseline. Region 1
    # was a liquid coast in those worlds and was saved as the resolved wave site.
    old = PlanetsSession.load(io.BytesIO(json.dumps(record).encode()))
    assert old.trigger_disaster("tsunami").region == 1
    reopened = PlanetsSession.load(io.BytesIO(save(old)))
    assert reopened.world.disaster_history == old.world.disaster_history
    assert reopened.observe_surface() == old.observe_surface()


def test_rejects_malformed_and_targeted_global_actions():
    session = PlanetsSession.create("solar-earth", 3)
    session.trigger_disaster("solar_storm")
    recipe = json.loads(save(session))
    for changes in ({"kind": "unknown"}, {"region": 0}, {"year": 1}, {"kind": "chicxulub_impact"}):
        action = recipe["actions"][0] | changes
        with pytest.raises(ValueError):
            PlanetsSession.load(io.BytesIO(json.dumps(recipe | {"actions": [action]}).encode()))
    with pytest.raises(ValueError):
        PlanetsSession.load(io.BytesIO(json.dumps(recipe | {"impacts": []}).encode()))


SETTINGS_VECTOR = VECTOR.parents[1] / "player-disaster-settings" / "params.json"


def test_configured_disasters_match_shared_cases():
    case = json.loads(SETTINGS_VECTOR.read_text())
    for row in case["cases"]:
        session = PlanetsSession.create(case["starter"], case["seed"])
        event = session.trigger_disaster(row["kind"], row["requested_region"], row["setting"])
        assert event.setting == row["setting"]
        assert event.region == row["resolved_region"]
        assert event.end_year - event.year == row["duration_years"]
        assert event.affected_regions == row["affected_regions"]
        assert event.managed_food_after == pytest.approx(row["managed_food_after"], rel=1e-9)
        assert event.working_links_after == row["links_after"]
        session.advance_to(event.end_year)
        assert event.completed
        assert event.managed_food_at_end == pytest.approx(row["managed_food_at_end"], rel=1e-9)
        assert event.working_links_at_end == row["links_at_end"]


def test_configured_recipe_rewinds_reopens_and_rejects_malformed_settings():
    session = PlanetsSession.create("solar-earth", 23)
    session.trigger_disaster("solar_storm", setting=2)
    session.trigger_asteroid_impact(7)
    session.trigger_disaster("explosive_eruption", 5)
    session.advance_to(2)
    wire = save(session)
    record = json.loads(wire)
    assert record["format"] == PlanetsSession.CONFIGURED_SAVE_FORMAT
    first, impact, eruption = record["actions"]
    assert first["setting"] == 2 and "setting" not in impact and "setting" not in eruption
    reopened = PlanetsSession.load(io.BytesIO(wire))
    assert save(reopened) == wire
    assert reopened.replay_to(0, include_actions_at_year=False).world.action_history == []
    assert reopened.replay_to(0).world.disaster_history[0].end_year == 1
    session.advance_to(20)
    for age in range(3, 21):
        reopened.advance_to(age)
    assert reopened.world.disaster_history == session.world.disaster_history
    assert reopened.snapshot() == session.snapshot()
    for fmt, actions in (
        (PlanetsSession.ACTION_SAVE_FORMAT, [first]),
        (PlanetsSession.CONFIGURED_SAVE_FORMAT, [first | {"setting": True}]),
        (PlanetsSession.CONFIGURED_SAVE_FORMAT, [first | {"setting": 3}]),
        (PlanetsSession.CONFIGURED_SAVE_FORMAT, [first | {"setting": 0}]),
        (PlanetsSession.CONFIGURED_SAVE_FORMAT, [first, impact | {"setting": 0}]),
        (PlanetsSession.CONFIGURED_SAVE_FORMAT, [first | {"setting": 0.5}]),
    ):
        with pytest.raises(ValueError):
            PlanetsSession.load(
                io.BytesIO(json.dumps(record | {"format": fmt, "actions": actions}).encode())
            )
    normalized = record | {"actions": [first, impact, eruption | {"setting": 0}]}
    assert save(PlanetsSession.load(io.BytesIO(json.dumps(normalized).encode()))) == wire
