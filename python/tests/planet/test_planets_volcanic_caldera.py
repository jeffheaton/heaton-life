"""An accepted eruption collapses the terrain once. Only the ash is temporary."""

import io
import json
import math
from dataclasses import replace
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession, list_starters
from heaton_life.planet.terrain import DRIFT_PROFILE

CASE = json.loads(
    (
        Path(__file__).resolve().parents[3] / "vectors/planets/volcanic-caldera/params.json"
    ).read_text()
)


def test_caldera_matches_shared_floor_wall_and_low_lip_across_ash_and_replay():
    s = PlanetsSession.create(CASE["starter"], CASE["seed"])
    region = CASE["region"]
    web = s.world.food_web
    inventory = s.surface_water_inventory
    assert s.natural_elevation_km(region) == pytest.approx(CASE["center_elevation_before_km"])
    assert web.waterline == pytest.approx(CASE["waterline_before_km"], abs=1e-11)
    event = s.trigger_disaster("explosive_eruption", region, CASE["setting"])
    assert event.end_year - event.year == CASE["clearing_years"]
    assert s.world.disasters.transmission(s.age_years) < 1
    with pytest.raises(ValueError, match="already active"):
        s.trigger_disaster("explosive_eruption", region)

    for elapsed in [0, CASE["clearing_years"]]:
        s.advance_to(event.year + elapsed)
        (shape,) = s.craters
        assert shape.kind == "volcanic_caldera" and shape.region == region
        assert shape.radius_radians == CASE["nominal_radius_radians"]
        for row in CASE["radial_samples"]:
            assert shape.rim_radius_radians(
                math.radians(row["bearing_degrees_east_to_north"])
            ) == pytest.approx(row["rim_radius_radians"], abs=1e-13)
            assert shape.relief_km_at(
                row["latitude_radians"], row["longitude_radians"]
            ) == pytest.approx(row["relief_km"], rel=0, abs=1e-11)
        means = {r["region"]: r["relief_km"] for r in CASE["regional_means"]}
        for i in range(web.region_count):
            assert s.crater_mean_relief_km(i) == pytest.approx(means.get(i, 0), rel=0, abs=1e-11)
        assert s.natural_elevation_km(region) == pytest.approx(CASE["center_elevation_after_km"])
        assert web.waterline == pytest.approx(CASE["waterline_after_km"], abs=1e-11)
        assert s.surface_water_inventory == inventory
    assert event.completed and s.world.disasters.transmission(s.age_years) == 1
    save = io.BytesIO()
    s.save(save)
    for version in (s.MODEL, "planets-coastal/18", "planets-coastal/18-original-weathering"):
        recipe = json.loads(save.getvalue())
        recipe["model"] = version
        restored = PlanetsSession.load(io.BytesIO(json.dumps(recipe).encode()))
        assert restored.craters == s.craters
        assert restored.natural_elevation_km(region) == s.natural_elevation_km(region)
        original = restored.replay_to(event.year, include_actions_at_year=False)
        assert original.craters == ()
        assert original.natural_elevation_km(region) == CASE["center_elevation_before_km"]


@pytest.mark.parametrize(("setting", "duration"), [(1, 3), (2, 8)])
def test_ash_lifetime_changes_without_rescaling_caldera_or_impact(setting, duration):
    s = PlanetsSession.create(CASE["starter"], CASE["seed"])
    site = CASE["region"]
    event = s.trigger_disaster("explosive_eruption", site, setting)
    assert event.end_year - event.year == duration
    (caldera,) = s.craters
    assert s.natural_elevation_km(site) == pytest.approx(CASE["center_elevation_after_km"])
    s.trigger_asteroid_impact(site)
    assert [c.kind for c in s.craters] == ["volcanic_caldera", "impact"]
    impact = s.craters[1]
    assert impact.radius_radians == pytest.approx(5 * caldera.radius_radians)
    assert impact.phases != caldera.phases
    assert sum(c.relief_km_at_distance(0) for c in s.craters) == -2.9
    s.advance_to(event.end_year)
    s.trigger_disaster("explosive_eruption", site)
    assert s.craters == (caldera, impact, caldera)


def test_caldera_keeps_original_shape_and_moves_with_its_crust():
    earth = next(starter.config for starter in list_starters() if starter.id == "solar-earth")
    s = PlanetsSession.create(
        replace(earth, bands=4, sectors=17, terrain_profile=DRIFT_PROFILE), 20005
    )
    s.trigger_disaster("explosive_eruption", 19)
    (original,) = s.craters
    s.advance_to(50_000_000)
    (moved,) = s.craters
    web = s.world.food_web
    terrain, sources = web.drift.geometry(50)
    assert moved.region != 19 and sources[moved.region] == 19
    assert moved.kind == original.kind and moved.shape_key == original.shape_key
    assert moved.rim_radius_radians(1.0) == original.rim_radius_radians(1.0)
    assert s.crater_mean_relief_km(19) == 0
    for i, h in enumerate(terrain):
        assert web.elevation[i] == pytest.approx(h + s.crater_mean_relief_km(i), abs=1e-13)
