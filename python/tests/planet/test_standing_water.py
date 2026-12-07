"""Standing routes earn consent through deliveries in separate droughts."""

import io
import json
from dataclasses import replace
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession, list_starters

VECTOR = Path(__file__).resolve().parents[3] / "vectors/planets/standing-water/params.json"
SPEC = json.loads(VECTOR.read_text())


def opening():
    cfg = next(starter.config for starter in list_starters() if starter.id == SPEC["starter"])
    s = PlanetsSession.create(replace(cfg, water_reserve_years=SPEC["water_reserve_years"]), SPEC["seed"])
    for region in SPEC["domestic_relief_off"]:
        s.set_water_relief(region, False)
    return s


def drought(s, year, regions):
    s.advance_to(s.opening_year + year)
    for region in regions:
        s.trigger_disaster("megadrought", region)


@pytest.mark.parametrize("case", SPEC["cases"], ids=lambda case: case["name"])
def test_standing_route_shared_histories(case):
    s = opening()
    observed = []
    s.world.water_agreement_observed.append(observed.append)
    for d in case["droughts"]:
        drought(s, d["year"], d["regions"])
    s.advance_to(s.opening_year + case["end_year"])
    assert [
        {
            "year": e.year - s.opening_year,
            "phase": e.phase,
            "reason": e.reason,
            "requester": e.requester_region,
            "supplier": e.neighbor_region,
        }
        for e in observed
    ] == case["agreement_events"]
    assert tuple(observed) == s.world.water_agreement_history
    assert [s.inspect_region(r).intelligent_population for r in SPEC["regions"]] == case[
        "local_populations"
    ]
    assert not s.world.water_dispute_history
    assert not s.world.exchanges.diversions
    (route,) = s.world.water_agreements
    assert route.status == "available"
    assert route.formed_year == observed[0].year
    assert observed[0].delivered > 0
    for e in observed:
        assert e.requester_after == pytest.approx(e.requester_before + e.delivered)
        assert e.neighbor_after == pytest.approx(e.neighbor_before - e.delivered)
        if e.delivered:
            assert e.neighbor_after >= 0.40 - 1e-12
    if case["name"] == "donor-only":
        assert observed[-1].delivered == observed[-1].requested == 0
    else:
        assert observed[-1].delivered > 0
    if case["name"] == "dry":
        assert any(
            e.year == s.opening_year + 102
            and e.requester_region == 5665
            and e.neighbor_region == 5664
            and e.phase == "declined"
            for e in s.world.water_request_history
        )


def test_overlapping_droughts_and_reloaded_agreement():
    s = opening()
    drought(s, 0, [5665, 5664])
    drought(s, 27, [5666])
    drought(s, 50, [5665, 5664])
    s.advance_to(s.opening_year + 54)
    assert not s.world.water_agreements
    assert [
        e.year - s.opening_year
        for e in s.world.water_request_history
        if e.requester_region == 5665 and e.neighbor_region == 5793 and e.phase == "agreement"
    ] == [2, 52]
    drought(s, 100, [5665, 5664])
    s.advance_to(s.opening_year + 110)
    (route,) = s.world.water_agreements
    assert route.formed_year == s.opening_year + 102
    buf = io.BytesIO()
    s.save(buf)
    replay = PlanetsSession.load(io.BytesIO(buf.getvalue()))
    assert replay.world.water_agreements == s.world.water_agreements
    assert replay.world.water_agreement_history == s.world.water_agreement_history
    assert s.replay_to(s.opening_year + 40).world.water_agreements == ()
    # Both ports upgrade older action recipes by replaying the shared rule.
    data = json.loads(buf.getvalue())
    for carbon in ("", "-original-weathering"):
        data["model"] = "planets-coastal/12" + carbon
        upgraded = PlanetsSession.load(io.BytesIO(json.dumps(data).encode()))
        assert upgraded.upgraded_from_model == data["model"]
        assert upgraded.replay_model == PlanetsSession.MODEL + carbon


def test_building_a_canal_ends_standing_agreement_without_another_delivery():
    s = opening()
    drought(s, 0, [5665, 5664])
    drought(s, 50, [5665, 5664])
    s.advance_to(s.opening_year + 53)
    s.apply_exchange("divert_freshwater", 5793, 5665, percent=25)
    s.advance_to(s.opening_year + 54)
    assert not s.world.water_agreements
    event = s.world.water_agreement_history[-1]
    assert (event.phase, event.reason, event.delivered) == (
        "ended",
        "direct_canal",
        0.0,
    )
