"""The shared Chicxulub footprint changes the real coast and survives replay and drift."""

import io
import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from heaton_life.planet import PlanetsSession, list_starters
from heaton_life.planet.simulator.seaway import open_seaway, plate_destinations
from heaton_life.planet.terrain import DRIFT_PROFILE, RIFT_PROFILE

CASE = json.loads(
    (Path(__file__).resolve().parents[3] / "vectors/planets/impact-crater/params.json").read_text()
)


def test_modern_shelf_crater_survives_winter_save_and_rewind():
    session = PlanetsSession.create(CASE["starter"], CASE["seed"])
    web = session.world.food_web
    site = CASE["region"]
    assert web.elevation[site] == pytest.approx(CASE["elevation_before_km"])
    assert web.waterline == pytest.approx(CASE["waterline_before_km"], abs=1e-11)
    assert session.craters == ()
    session.trigger_asteroid_impact(site)
    session.advance_to(session.opening_year + 20)
    assert session.world.impacts.transmission(session.age_years) == 1
    assert web.waterline == pytest.approx(CASE["waterline_after_km"], abs=1e-11)
    assert session.natural_elevation_km(site) == pytest.approx(CASE["elevation_after_km"])
    assert session.observe_surface().water_depth_km[site] == pytest.approx(
        CASE["waterline_after_km"] - CASE["elevation_after_km"]
    )
    crater = session.craters[0]
    assert crater.radius_radians == CASE["radius_radians"]
    crests = [r for r in CASE["radial_samples"] if r["radius_fraction"] == 1]
    assert min(r["relief_km"] for r in crests) < 0 < max(r["relief_km"] for r in crests)
    assert max(r["rim_radius_radians"] for r in crests) > 1.1 * min(
        r["rim_radius_radians"] for r in crests
    )
    for sample in crests:
        angle = math.radians(sample["bearing_degrees_east_to_north"])
        assert crater.rim_radius_radians(angle) == pytest.approx(
            sample["rim_radius_radians"], abs=1e-14
        )

    stream = io.BytesIO()
    session.save(stream)
    stream.seek(0)
    reopened = PlanetsSession.load(stream)
    assert reopened.craters == session.craters
    for run in (session, reopened):
        means = {r["region"]: r["relief_km"] for r in CASE["regional_means"]}
        for region in range(web.region_count):
            assert run.crater_mean_relief_km(region) == pytest.approx(
                means.get(region, 0.0), abs=1e-11, rel=0
            )
        for sample in CASE["radial_samples"]:
            for wrap in (0, math.tau):
                amount = run.craters[0].relief_km_at(
                    sample["latitude_radians"], sample["longitude_radians"] + wrap
                )
                assert amount == pytest.approx(sample["relief_km"], abs=1e-11, rel=0)
    original = reopened.replay_to(session.opening_year, include_actions_at_year=False)
    assert original.craters == ()
    assert original.natural_elevation_km(site) == pytest.approx(CASE["elevation_before_km"])


def test_shelf_rim_exposes_an_actual_neighboring_ecological_region():
    session = PlanetsSession.create(CASE["starter"], CASE["seed"])
    web = session.world.food_web
    shore = CASE["coastal_case"]
    session.adjust_water(shore["water_adjustment_percent"])
    site, neighbor = shore["region"], shore["neighbor"]
    assert neighbor in web.neighbors[site]
    assert web.depth_at(site) > 0
    assert web.depth_at(neighbor) == pytest.approx(shore["neighbor_depth_before_km"])
    inventory = session.surface_water_inventory
    session.trigger_asteroid_impact(site)
    assert web.elevation[neighbor] == pytest.approx(shore["neighbor_elevation_after_km"])
    assert web.waterline == pytest.approx(shore["waterline_after_km"], abs=1e-11)
    assert session.observe_surface().water_depth_km[neighbor] == 0
    assert session.surface_water_inventory == inventory


def test_overlapping_craters_replay_when_loading_a_precrater_recipe():
    session = PlanetsSession.create("solar-earth", 20005)
    for _ in range(2):
        session.trigger_asteroid_impact(0)
    save = io.BytesIO()
    session.save(save)
    recipe = json.loads(save.getvalue())
    recipe["model"] = "planets-coastal/17"
    reopened = PlanetsSession.load(io.BytesIO(json.dumps(recipe).encode()))
    assert reopened.upgraded_from_model == recipe["model"]
    assert reopened.craters == session.craters
    site = reopened.craters[0]
    assert (
        sum(c.relief_km_at(site.latitude_radians, site.longitude_radians) for c in reopened.craters)
        == -4
    )


def test_crater_travels_with_its_plate_without_recutting_the_terrain():
    earth = next(s.config for s in list_starters() if s.id == "solar-earth")
    cfg = replace(earth, bands=4, sectors=17, terrain_profile=DRIFT_PROFILE)
    session = PlanetsSession.create(cfg, 20005)
    session.trigger_asteroid_impact(19)
    impact_shape = session.craters[0]
    session.advance_to(50_000_000)
    web = session.world.food_web
    (crater,) = session.craters
    opening, sources = web.drift.geometry(50)
    assert crater.region != 19 and sources[crater.region] == 19
    assert crater.phases == impact_shape.phases
    assert crater.rim_relief_km(1.0) == impact_shape.rim_relief_km(1.0)
    assert session.crater_mean_relief_km(19) == 0
    for region, height in enumerate(opening):
        assert web.elevation[region] == pytest.approx(
            height + session.crater_mean_relief_km(region), abs=1e-13
        )


def test_open_seaway_transports_the_crater_with_its_region():
    earth = next(s.config for s in list_starters() if s.id == "solar-earth")
    session = PlanetsSession.create(
        replace(earth, bands=4, sectors=16, terrain_profile=RIFT_PROFILE), 20005
    )
    web = session.world.food_web
    # Exercise the seaway's discrete habitat transfer without a three-billion-year run.
    uncut = web.elevation.copy()
    session.trigger_asteroid_impact(0)
    web.waterline = web.terrain.waterline(earth.water_inventory)
    destination = plate_destinations(uncut, web.sectors, web.waterline)
    open_seaway(web, 3020)
    (crater,) = session.craters
    assert crater.region == destination[0] and crater.region != 0
    expected = uncut[np.argsort(destination)]
    for region in range(web.region_count):
        expected[region] += session.crater_mean_relief_km(region)
    np.testing.assert_allclose(web.elevation, expected, atol=1e-13, rtol=0)
