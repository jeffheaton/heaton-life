"""Household reserve stocks are finite and obey the same clock and water ledger in both ports."""

import io
import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from heaton_life.planet import PlanetsSession, list_starters

VECTOR = (
    Path(__file__).resolve().parents[3] / "vectors/planets/water-reserves/params.json"
)
SPEC = json.loads(VECTOR.read_text())


def opening(years=3.0):
    cfg = next(
        starter.config for starter in list_starters() if starter.id == SPEC["starter"]
    )
    s = PlanetsSession.create(replace(cfg, water_reserve_years=years), SPEC["seed"])
    for r in SPEC["domestic_relief_off"]:
        s.set_water_relief(r, False)
    return s


def drought(s, entry):
    s.advance_to(s.opening_year + entry["year"])
    for region in entry["regions"]:
        s.trigger_disaster("megadrought", region)


@pytest.mark.parametrize(
    "case", SPEC["cases"], ids=lambda c: f"{c['capacity_years']}-years"
)
def test_repeated_drought_shared_vector(case):
    s = opening(case["capacity_years"])
    world = s.world
    y0 = s.opening_year
    site = SPEC["regions"][0]
    assert world.water_reserve_at(site).remaining == 0
    for episode in SPEC["droughts"][:2]:
        drought(s, episode)
    s.advance_to(y0 + 100)
    assert [
        s.inspect_region(r).intelligent_population for r in SPEC["regions"]
    ] == case["year100_populations"]
    assert world.water_reserve_at(site).remaining == pytest.approx(
        0.4 * case["capacity_years"]
    )
    drought(s, SPEC["droughts"][2])
    for year in range(101, 106):
        s.advance_to(y0 + year)
        obs = world.water_reserve_at(site)
        assert obs.remaining == pytest.approx(obs.opening + obs.stored - obs.withdrawn)
        assert 0 <= obs.remaining <= obs.capacity
        assert obs.opening >= obs.withdrawn >= 0
    saved = io.BytesIO()
    s.save(saved)
    ends = y0 + SPEC["end_year"]
    s.advance_to(ends)
    empty = [
        r.year - y0
        for r in world.water_reserve_history
        if r.region == site and r.phase == "depleted" and r.year > y0 + 100
    ]
    assert (empty[0] if empty else None) == case["reserve_empty_year"]
    delivery = [
        r.year - y0
        for r in world.water_agreement_history
        if r.requester_region == site
        and r.neighbor_region == 5793
        and r.delivered > 0
        and r.year > y0 + 100
    ]
    assert (delivery[0] if delivery else None) == case["first_delivery_from_5793"]
    assert [
        s.inspect_region(r).intelligent_population for r in SPEC["regions"]
    ] == case["final_populations"]
    replay = PlanetsSession.load(io.BytesIO(saved.getvalue()))
    replay.advance_to(ends)
    assert replay.world.water_agreement_history == world.water_agreement_history
    assert replay.world.water_reserve_history == world.water_reserve_history
    assert [
        replay.inspect_region(r).intelligent_population for r in SPEC["regions"]
    ] == case["final_populations"]


def test_quiet_years_use_a_bounded_projection():
    s = opening()
    r = SPEC["regions"][0]
    y0 = s.opening_year
    world = s.world
    with patch.object(world._reserves, "sync", wraps=world._reserves.sync) as sync:
        s.advance_to(y0 + 100_000)
        assert sync.call_count < 15
    assert world.water_reserve_at(r).remaining == pytest.approx(1.2)
    with pytest.raises(ValueError):
        world.water_reserve_at(-1)
    buf = io.BytesIO()
    s.save(buf)
    record = json.loads(buf.getvalue())
    assert "water_reserve_years" not in record["config"]
    for suffix in ("", "-original-weathering"):
        record["model"] = "planets-coastal/13" + suffix
        upgraded = PlanetsSession.load(io.BytesIO(json.dumps(record).encode()))
        assert upgraded.upgraded_from_model == record["model"]
        assert upgraded.replay_model == PlanetsSession.MODEL + suffix
        assert upgraded.world.water_reserve_at(r).remaining == pytest.approx(1.2)


@pytest.mark.parametrize("years", [-1, 11, float("nan"), True])
def test_storage_capacity_validation(years):
    with pytest.raises(ValueError):
        opening(years)
