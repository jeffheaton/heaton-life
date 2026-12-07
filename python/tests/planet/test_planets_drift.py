"""The subcell plate geometry and the observable last land route."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from heaton_life.planet import PlanetsSession, list_starters
from heaton_life.planet.simulator.drift import LandSplit, PlateDrift
from heaton_life.planet.terrain import DRIFT_PROFILE

CASE = json.loads(
    (Path(__file__).resolve().parents[3] / "vectors/planets/plate-drift/params.json").read_text()
)
EARTH = next(s.config for s in list_starters() if s.id == "solar-earth")


def test_plate_drift_geometry_vector():
    cfg = replace(
        EARTH,
        **{
            name: CASE[name] for name in ("bands", "sectors", "geological_activity", "terrain_seed")
        },
    )
    opening = np.array(CASE["opening_elevation_km"])
    model = PlateDrift(cfg, opening, CASE["waterline_km"])
    for sample in CASE["samples"]:
        elevation, sources = model.geometry(sample["age_myr"])
        np.testing.assert_allclose(elevation, sample["elevation_km"], atol=1e-13, rtol=0)
        assert list(sources) == sample["source_by_region"]
        assert sorted(sources) == list(range(len(sources)))
        row_sums = elevation.reshape(cfg.bands, cfg.sectors).sum(axis=1)
        np.testing.assert_allclose(
            row_sums, opening.reshape(cfg.bands, cfg.sectors).sum(axis=1), atol=1e-13
        )
    heights, cells = model.geometry(CASE["samples"][0]["age_myr"])
    assert np.any(heights != opening) and np.array_equal(cells, np.arange(len(cells)))
    zero = PlateDrift(replace(cfg, geological_activity=0), opening, CASE["waterline_km"])
    assert np.array_equal(zero.geometry(6000)[0], opening)
    other = PlateDrift(replace(cfg, terrain_seed=1), opening, CASE["waterline_km"])
    assert not np.array_equal(model.geometry(121)[0], other.geometry(121)[0])


def test_plate_drift_surviving_species_reports_only_last_land_route():
    web = PlanetsSession.create(
        replace(EARTH, bands=3, sectors=8, terrain_profile=DRIFT_PROFILE), 1
    ).world.food_web
    animal = web.diversity.animals[0]
    animal.species_id = 501
    animal.population.established[[8, 12]] = True
    original = np.zeros(24, dtype=bool)
    original[[8, 9, 10, 11, 12, 16, 17, 18, 19, 20]] = True
    first = original.copy()
    first[10] = False
    both = first.copy()
    both[18] = False
    identity = np.arange(24)
    LandSplit(web, original, first, identity, [animal]).finish(web)
    assert not web.isolations  # A second bridge remains open.
    pending = LandSplit(web, first, both, identity, [animal])
    animal.population.established[12] = False
    pending.finish(web)
    assert not web.isolations  # Both surviving populations are required.
    animal.population.established[12] = True
    LandSplit(web, first, both, identity, [animal]).finish(web)
    assert len(web.isolations) == 1
    report = web.isolations[0]
    assert (report.species_id, report.first_region, report.second_region, report.bridge_region) == (
        501,
        8,
        12,
        18,
    )
    assert (report.first_crust, report.second_crust) == (8, 12)
    LandSplit(web, both, both, identity, [animal]).finish(web)
    assert len(web.isolations) == 1


def test_plate_drift_seeded_clock_and_portable_replay(tmp_path):
    cfg = replace(EARTH, bands=4, sectors=17, terrain_profile=DRIFT_PROFILE)
    s = PlanetsSession.create(cfg, 20005)
    fixed = PlanetsSession.create(replace(cfg, terrain_profile="continental-v1"), 20005)
    assert np.array_equal(s.world.food_web.elevation, fixed.world.food_web.elevation)
    s.advance_to(121_000_000)
    s.save(tmp_path / "mid.planets.json")
    resumed = PlanetsSession.load(tmp_path / "mid.planets.json")
    s.advance_to(367_000_000)
    resumed.advance_to(367_000_000)
    assert np.array_equal(s.world.food_web.elevation, resumed.world.food_web.elevation)
    assert [s.world.food_web.region_of_crust(i) for i in range(68)] == [
        resumed.world.food_web.region_of_crust(i) for i in range(68)
    ]
    assert s.snapshot() == resumed.snapshot()
    with pytest.raises(ValueError, match="sectors"):
        PlanetsSession.create(replace(cfg, sectors=7), 20005)


def test_nearly_empty_class_keeps_the_same_bounded_learning_return():
    # A paid school on the 6-billion-year drift benchmark retained this tiny a cohort.
    from types import SimpleNamespace

    from heaton_life.planet.simulator.foraging import PlanetsLearnedForaging

    site = SimpleNamespace(
        industry=SimpleNamespace(experiments=1, confirmed_predictions=2),
        paid_labor=0.1,
        trained_helpers=0,
        reserve=0,
    )
    school = PlanetsLearnedForaging()
    school.pupils = np.nextafter(0.0, 1.0)
    school.adults = 0.001
    school.previous_stipend = 0.1
    school.learned_class = True
    school.last_year = 0
    with np.errstate(divide="raise", invalid="raise"):
        school.forage(site, 1_000_000, 1.0, 0.1, -2.0, 1.0, 1.0, 1.0, 0, 0, 0.4)
    adjusted = 0.08 * 3
    assert school.brood_share == 0.004 + 0.992 * adjusted / (1 - 0.08 + adjusted)
