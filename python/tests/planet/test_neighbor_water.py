"""Requests tap neighboring settlements' available water and replay from player actions."""

import io
import json
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession

VECTOR = Path(__file__).resolve().parents[3] / "vectors/planets/neighbor-water/params.json"


def opening(relief, droughts=(5665,)):
    session = PlanetsSession.create("earth-modern", 58104)
    for region in {5664, *droughts}:
        session.set_water_relief(region, relief)
    for region in droughts:
        session.trigger_disaster("megadrought", region)
    return session


def test_no_consent_means_no_flow_or_war_then_a_donor_can_reconsider():
    session = opening(False, (5665, 5664, 5793))
    session.advance_to(session.opening_year + 2)
    request, refusal = [
        e for e in session.world.water_request_history if e.requester_region == 5665
    ]
    assert (request.neighbor_region, refusal.neighbor_region) == (5664, 5664)
    assert (request.phase, refusal.phase, refusal.reason) == ("request", "declined", "no_surplus")
    assert refusal.requester_before < 0.40 and refusal.neighbor_before <= 0.40
    assert refusal.delivered == 0 and refusal.neighbor_after == refusal.neighbor_before
    assert not session.world.water_dispute_history
    session.advance_to(session.opening_year + 40)
    later = [e for e in session.world.water_request_history if e.requester_region == 5665]
    assert any(e.phase == "agreement" and e.neighbor_after >= 0.40 - 1e-12 for e in later)


@pytest.mark.parametrize("relief", [False, True])
def test_yearly_needs_surplus_and_save_replay(relief):
    s = opening(relief)
    observed = []
    s.world.water_request_observed.append(observed.append)
    y0 = s.opening_year
    s.advance_to(y0 + 1)
    assert not observed
    s.advance_to(y0 + 2)
    receipt = observed[-1]
    assert receipt.requester_region == 5665
    assert receipt.started_year == y0 + 1 and receipt.year == y0 + 2
    if relief:
        assert (receipt.phase, receipt.neighbor_region) == ("local", -1)
        assert receipt.domestic_donor_regions == (5537, 5666)
        assert receipt.requested == pytest.approx(receipt.domestic_water)
    else:
        assert [e.phase for e in observed] == ["request", "agreement"]
        assert receipt.neighbor_region == 5664 and receipt.domestic_water == 0
        assert receipt.requester_after == pytest.approx(
            receipt.requester_before + receipt.delivered
        )
        assert receipt.neighbor_after == pytest.approx(receipt.neighbor_before - receipt.delivered)
        assert receipt.neighbor_after >= 0.40
        assert receipt.delivered == pytest.approx(0.25 * receipt.neighbor_before)
    saved = io.BytesIO()
    s.save(saved)
    recipe = json.loads(saved.getvalue())
    assert all(command["kind"] != "divert_freshwater" for command in recipe["actions"])
    replay = PlanetsSession.load(io.BytesIO(saved.getvalue()))
    for y in range(3, 41):
        s.advance_to(y0 + y)
    replay.advance_to(y0 + 40)
    assert tuple(observed) == s.world.water_request_history == replay.world.water_request_history
    for r in (5664, 5665):
        assert replay.inspect_region(r) == s.inspect_region(r)
    assert not s.world.water_dispute_history


def test_decisions_and_populations_match_shared_cases():
    spec = json.loads(VECTOR.read_text())
    for case in spec["cases"]:
        s = PlanetsSession.create(spec["starter"], spec["seed"])
        for region in (spec["source"], spec["target"]):
            s.set_water_relief(region, case["relief"])
        for region in case["drought_centers"]:
            s.trigger_disaster("megadrought", region)
        losses, movement = [], []
        s.world.food_web.societies.drought_survival_observed.append(losses.append)
        s.world.food_web.societies.residents_migrated.append(movement.append)
        for row in case["regions"]:
            assert s.inspect_region(row["region"]).intelligent_population == row["opening"]
        s.advance_to(s.opening_year + spec["duration"])
        assert [
            {
                "year": e.year - s.opening_year,
                "phase": e.phase,
                "reason": e.reason,
                "requester": e.requester_region,
                "neighbor": e.neighbor_region,
            }
            for e in s.world.water_request_history
            if e.requester_region == spec["source"]
        ] == case["decisions"]
        for row in case["regions"]:
            region = row["region"]
            assert s.inspect_region(region).intelligent_population == row["closing"]
            assert sum(r.food_deaths for r in losses if r.region == region) == row["food_deaths"]
            assert sum(r.water_deaths for r in losses if r.region == region) == row["water_deaths"]
            assert (
                sum(r.individuals for r in movement if r.from_region == region) == row["moved_out"]
            )
            assert sum(r.individuals for r in movement if r.to_region == region) == row["moved_in"]


def test_a_new_drought_can_change_which_neighbor_supplies_water():
    s = opening(False)
    y0 = s.opening_year
    s.advance_to(y0 + 2)
    s.trigger_disaster("megadrought", 5664)
    s.advance_to(y0 + 3)
    assert [
        (e.phase, e.reason, e.neighbor_region)
        for e in s.world.water_request_history
        if e.requester_region == 5665 and e.year == y0 + 3
    ] == [
        ("closed", "alternate_supplier", 5664),
        ("request", "unmet_need", 5793),
        ("agreement", "spare_water", 5793),
    ]


def test_colocated_settlements_share_one_edge_capacity():
    from types import SimpleNamespace

    from heaton_life.planet.simulator.civil_water import _WaterAllocation, _WaterLink

    water = [0.80, 0.02]
    supply = water.__getitem__
    allocation = _WaterAllocation(supply)

    def link(species):
        donor = SimpleNamespace(species_id=species, civilization_id=2)
        receiver = SimpleNamespace(species_id=species, civilization_id=3)
        return _WaterLink(donor, receiver, 0, 1, 1)

    assert allocation.apply(link(1), 2, supply).amount == pytest.approx(0.20)
    assert allocation.apply(link(2), 2, supply) is None
    assert allocation.available(1) == pytest.approx(0.22)
