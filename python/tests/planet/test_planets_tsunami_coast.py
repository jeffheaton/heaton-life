"""A tsunami reaches connected coastal lows, recedes, and can be replayed from its dated terrain."""

import io
import json
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession, PlanetsTsunami

CASE = json.loads(
    (Path(__file__).resolve().parents[3] / "vectors/planets/tsunami-coast/params.json").read_text()
)


@pytest.mark.parametrize("row", CASE["cases"], ids=lambda row: row["name"])
def test_fine_inundation_matches_shared_vector(row):
    args = {k: v for k, v in row.items() if k not in ("name", "expected_depths_km")}
    depths = PlanetsTsunami.flood_depths(**args)
    assert depths == pytest.approx(row["expected_depths_km"], rel=0, abs=1e-12)
    assert all(d == 0 for d, sea in zip(depths, row["ocean"], strict=True) if sea)


def test_ridge_blocks_lower_terrain_until_breached_and_seam_joins_only_on_full_globe():
    ridge, pass_, open_edge, seam, isolated = CASE["cases"]
    # One meter of head lost reaching the first cell; two more meters reaching the second.
    assert ridge["expected_depths_km"][:6] == pytest.approx([0, 0.009, 0.004, 0, 0, 0])
    assert pass_["expected_depths_km"][:6] == pytest.approx([0, 0.011, 0, 0.0055, 0.003, 0])
    assert open_edge["expected_depths_km"][-1] == 0
    assert seam["expected_depths_km"][-1] == pytest.approx(0.008)
    assert all(d == 0 for d in isolated["expected_depths_km"])
    for row in CASE["residue_by_elapsed_year"]:
        assert PlanetsTsunami.residue_fraction(row["elapsed_years"]) == row["fraction"]


def test_modern_coast_has_partial_damage_and_rewinds_without_changing_shoreline():
    case = CASE["modern"]
    s = PlanetsSession.create(case["starter"], case["seed"])
    web = s.world.food_web
    before = s.snapshot()
    land = list(web.elevation)
    inventory = s.surface_water_inventory
    waterline = web.waterline
    report = s.trigger_disaster("tsunami", case["region"])
    wave = report.tsunami
    assert report.completed and report.year == report.end_year
    assert report.affected_regions == case["affected_regions"]
    assert wave.sea_level_km == pytest.approx(case["sea_level_km"], abs=1e-11)
    assert wave.runup_km == {row["region_id"]: row["runup_km"] for row in case["cells"]}
    assert wave.exposed_land_fraction == pytest.approx(
        {row["region_id"]: row["exposed_land_fraction"] for row in case["cells"]}, abs=1e-11
    )
    for field in ("intelligent_population", "managed_food", "biomass"):
        for when in ("before", "after"):
            attr = field + "_" + when
            assert getattr(report, attr) == pytest.approx(case[attr], rel=0, abs=1e-11)
        assert getattr(report, field + "_after") < getattr(report, field + "_before")
    assert s.craters == ()
    assert web.waterline == waterline
    assert s.surface_water_inventory == inventory
    assert list(web.elevation) == land
    assert wave.ground_km == wave.natural_ground_km
    assert wave.craters == ()
    assert 5599 in wave.liquid_sea_regions and 5600 not in wave.liquid_sea_regions
    with pytest.raises(TypeError):
        wave.ground_km[5600] = 100
    s.advance_to(report.year + 1)
    assert list(web.elevation) == land
    assert s.surface_water_inventory == inventory
    s.trigger_disaster("explosive_eruption", 5599)
    assert s.crater_mean_relief_km(5599) != 0
    assert wave.crater_mean_km[5599] == 0 and wave.craters == ()
    s.advance_to(report.year + 3)
    save = io.BytesIO()
    s.save(save)
    for model in (s.MODEL, "planets-coastal/19", "planets-coastal/19-original-weathering"):
        recipe = json.loads(save.getvalue()) | {"model": model}
        restored = PlanetsSession.load(io.BytesIO(json.dumps(recipe).encode()))
        assert restored.world.disaster_history[0].tsunami == wave
        assert (
            restored.world.disaster_history[0].intelligent_population_after
            == report.intelligent_population_after
        )
        reset = restored.replay_to(report.year, include_actions_at_year=False)
        assert not reset.world.disaster_history and reset.snapshot() == before
        assert reset.trigger_disaster("tsunami", case["region"]).tsunami == wave


def test_two_waves_on_the_same_coast_have_distinct_effects_and_identical_terrain():
    s = PlanetsSession.create("earth-modern", 58104)
    first = s.trigger_disaster("tsunami", 5600, 1)
    second = s.trigger_disaster("tsunami", 5600, 1)
    assert first.affected_regions == second.affected_regions == 1
    assert first.tsunami == second.tsunami
    assert second.managed_food_before == first.managed_food_after
    assert second.managed_food_after < second.managed_food_before
    assert s.replay_to(first.year).world.disaster_history == (first, second)
