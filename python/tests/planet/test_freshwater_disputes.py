"""A contested diversion changes actual deliveries and the events reconstruct from a save."""

import io
import json
from dataclasses import replace
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession, list_starters

SOURCE, TARGET = 5665, 5664


def disputed_canal():
    session = PlanetsSession.create("earth-modern", 58104)
    session.apply_exchange("divert_freshwater", SOURCE, TARGET, percent=25)
    session.trigger_disaster("megadrought", SOURCE, setting=1)
    session.trigger_disaster("megadrought", TARGET, setting=1)
    return session


def test_independent_counters_and_portable_mid_dispute_replay():
    session = disputed_canal()
    year0 = session.opening_year
    web = session.world.food_web
    losses, moves, observations = [], [], []
    web.societies.drought_survival_observed.append(losses.append)
    web.societies.residents_migrated.append(moves.append)
    session.world.water_dispute_observed.append(observations.append)
    session.advance_to(year0 + 2)
    saved = io.BytesIO()
    session.save(saved)
    replay = PlanetsSession.load(io.BytesIO(saved.getvalue()))
    assert replay.world.water_dispute_history == tuple(observations)
    for year in range(3, 21):
        session.advance_to(year0 + year)
    replay.advance_to(year0 + 20)
    assert replay.world.water_dispute_history == session.world.water_dispute_history
    assert replay.inspect_region(SOURCE) == session.inspect_region(SOURCE)
    assert replay.inspect_region(TARGET) == session.inspect_region(TARGET)
    assert tuple(observations) == session.world.water_dispute_history
    assert observations[0].phase == "claim"
    assert observations[-1].phase == "closed"
    assert observations[-1].reason == "drought_ended"
    for event in observations:
        parties = {
            (SOURCE, event.source_civilization_id),
            (TARGET, event.target_civilization_id),
        }
        assert event.deaths == sum(
            r.food_deaths + r.water_deaths
            for r in losses
            if event.started_year <= r.year <= event.year
            and (r.region, r.civilization_id) in parties
        )
        assert event.moved_out == sum(
            r.individuals
            for r in moves
            if event.started_year <= r.year <= event.year
            and (r.from_region, r.from_civilization_id) in parties
        )
        assert event.moved_in == sum(
            r.individuals
            for r in moves
            if event.started_year <= r.year <= event.year
            and (r.to_region, r.to_civilization_id) in parties
        )


@pytest.mark.parametrize("model", [PlanetsSession.MODEL, PlanetsSession.ORIGINAL_MODEL])
@pytest.mark.parametrize("old_version", [9, 11, 12])
def test_previous_recipe_observes_current_water_rules(model, old_version):
    session = PlanetsSession.create("earth-modern", 58104, model=model)
    session.apply_exchange("divert_freshwater", SOURCE, TARGET, percent=25)
    session.trigger_disaster("megadrought", SOURCE)
    session.advance_to(session.opening_year + 2)
    saved = io.BytesIO()
    session.save(saved)
    recipe = json.loads(saved.getvalue())
    recipe["model"] = model.replace(PlanetsSession.MODEL, f"planets-coastal/{old_version}")
    replay = PlanetsSession.load(io.BytesIO(json.dumps(recipe).encode()))
    assert replay.upgraded_from_model == recipe["model"] and replay.replay_model == model
    assert replay.world.water_dispute_history == session.world.water_dispute_history
    assert replay.world.water_dispute_history


def test_same_civilization_channel_has_no_border_dispute():
    session = PlanetsSession.create("earth-modern", 58104)
    session.apply_exchange("divert_freshwater", SOURCE, 5537, percent=25)
    session.trigger_disaster("megadrought", SOURCE)
    session.advance_to(session.opening_year + 3)
    assert not session.world.water_dispute_history


def test_shared_cases_match_the_decisions_and_the_observed_resident_counts():
    vector = Path(__file__).resolve().parents[3] / "vectors/planets/freshwater-disputes/params.json"
    spec = json.loads(vector.read_text())
    source, target = spec["source"], spec["target"]
    for case in spec["cases"]:
        cfg = next(starter.config for starter in list_starters() if starter.id == spec["starter"])
        session = PlanetsSession.create(replace(cfg, water_reserve_years=spec["water_reserve_years"]), spec["seed"])
        year0 = session.opening_year
        losses, moves = [], []
        culture = session.world.food_web.societies
        culture.drought_survival_observed.append(losses.append)
        culture.residents_migrated.append(moves.append)
        session.apply_exchange(
            "divert_freshwater", source, target, percent=spec["diversion_percent"]
        )
        for region in (source, target):
            session.set_water_relief(region, case["relief"])
        for region in case["drought_centers"]:
            session.trigger_disaster("megadrought", region)
        for row in case["regions"]:
            assert session.inspect_region(row["region"]).intelligent_population == row["opening"]
        session.advance_to(year0 + spec["duration"])
        assert [
            {"year": e.year - year0, "phase": e.phase, "reason": e.reason, "control": e.control}
            for e in session.world.water_dispute_history
        ] == [
            {key: d[key] for key in ("year", "phase", "reason", "control")}
            for d in case["decisions"]
        ], case["name"]
        if "outside_requests" in case:
            requests = [
                {
                    "year": e.year - year0,
                    "phase": e.phase,
                    "reason": e.reason,
                    "requester": e.requester_region,
                    "neighbor": e.neighbor_region,
                    "delivered": e.delivered,
                }
                for e in session.world.water_request_history
                if e.requester_region in (source, target) and e.neighbor_region >= 0
            ]
            assert requests == case["outside_requests"]
            for event, expected in zip(
                session.world.water_dispute_history, case["decisions"], strict=True
            ):
                assert event.source_outside_region == expected["source_outside_region"]
                assert event.source_outside_water == pytest.approx(
                    expected["source_outside_water"], abs=1e-12
                )
        for row in case["regions"]:
            region = row["region"]
            assert session.inspect_region(region).intelligent_population == row["closing"]
            assert sum(r.food_deaths for r in losses if r.region == region) == row["food_deaths"]
            assert sum(r.water_deaths for r in losses if r.region == region) == row["water_deaths"]
            assert sum(r.individuals for r in moves if r.from_region == region) == row["moved_out"]
            assert sum(r.individuals for r in moves if r.to_region == region) == row["moved_in"]


@pytest.mark.parametrize("dry_donor", [False, True])
def test_canal_votes_use_delivered_water_and_replay_from_dispute(dry_donor):
    session = PlanetsSession.create("earth-modern", 58104)
    session.apply_exchange("divert_freshwater", SOURCE, TARGET, percent=50)
    for region in (SOURCE, TARGET):
        session.set_water_relief(region, False)
    for region in (SOURCE, TARGET, 5793) if dry_donor else (SOURCE, TARGET):
        session.trigger_disaster("megadrought", region)
    year0 = session.opening_year
    hold = session.replay_to(year0)
    session.advance_to(year0 + 2)
    saved = io.BytesIO()
    session.save(saved)
    reloaded = PlanetsSession.load(io.BytesIO(saved.getvalue()))

    world = session.world
    conflict = world.water_dispute_history[-1]
    assert (conflict.phase, conflict.source_domestic_water, conflict.target_domestic_water) == (
        "conflict",
        0,
        0,
    )
    decision = next(
        e
        for e in world.water_request_history
        if e.requester_region == SOURCE and e.phase == ("declined" if dry_donor else "agreement")
    )
    assert conflict.source_outside_region == decision.neighbor_region == 5793
    assert conflict.source_outside_civilization_id == decision.neighbor_civilization_id
    assert conflict.source_outside_water == decision.delivered
    assert conflict.source_before_decision == pytest.approx(decision.requester_after)
    assert (conflict.source_outside_water == 0) == dry_donor
    assert conflict.target_outside_region == -1
    assert conflict.shared_target_access < 0.4
    assert conflict.shared_source_access > conflict.source_before_decision
    assert not any(
        e.neighbor_region == TARGET and e.requester_region == SOURCE
        for e in world.water_request_history
    )
    assert sum(world.food_web.civil_drinking_water.values()) == pytest.approx(0, abs=1e-12)
    before = dict(world.food_web.civil_drinking_water)
    world.exchanges.refresh_water(world, year0 + 2)
    assert world.food_web.civil_drinking_water == before

    for y in range(3, 41):
        session.advance_to(year0 + y)
    for replay in (hold, reloaded):
        replay.advance_to(year0 + 40)
        assert replay.world.water_dispute_history == world.water_dispute_history
        assert replay.world.water_request_history == world.water_request_history
        for region in (SOURCE, TARGET, 5793):
            assert replay.inspect_region(region) == session.inspect_region(region)
