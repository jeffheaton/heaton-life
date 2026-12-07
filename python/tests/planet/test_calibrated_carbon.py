"""Shared gas release, carbon removal and warming across planets."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import mean

import pytest

from heaton_life.planet import PlanetConfig, PlanetsSession, carbon, list_starters, load_starter
from heaton_life.planet.simulator.habitat import PlanetsHabitat


@pytest.mark.parametrize(("legacy", "key"), [(True, "original"), (False, "calibrated")])
def test_portable_carbon_ledger(legacy, key):
    path = Path(__file__).resolve().parents[3] / "vectors/planets/wet-rock-carbon/params.json"
    reference = json.loads(path.read_text())
    cfg = next(s.config for s in list_starters() if s.id == reference["starter"])
    climate = PlanetsHabitat(cfg, reference["seed"], legacy_carbon=legacy)
    climate.update(reference["age_myr"])
    assert climate.atmospheric_carbon_ppm == pytest.approx(reference[key + "_ppm"], rel=1e-9)
    temperature = climate.sample_temperature + mean(climate.temperature_offsets) - 273.15
    assert temperature == pytest.approx(reference[key + "_mean_c"], abs=1e-7)


@pytest.mark.parametrize("activity", [0.0, 0.5, 2.0])
def test_eruption_releases_only_stored_gas_and_warms_through_carbon(activity):
    cfg = PlanetConfig(geological_activity=activity)
    eruption = PlanetsHabitat(cfg, 74)
    quiet = PlanetsHabitat(cfg, 74)
    eruption.eruptions = [0, 40]
    quiet.eruptions = [0]
    eruption.update(39)
    quiet.update(39)
    assert eruption.volcanic_release_ppm == quiet.volcanic_release_ppm == 0.0
    assert eruption.atmospheric_carbon_ppm == quiet.atmospheric_carbon_ppm

    eruption.update(40)
    quiet.update(40)
    # The two climates enter the 40 Myr update with identical carbon, water and weathering.
    stored = 40 * 0.2 * carbon.REFERENCE_FLUX * activity
    assert eruption.volcanic_release_ppm == pytest.approx(stored)
    assert eruption.stored_volcanic_gas == 0
    assert quiet.stored_volcanic_gas == pytest.approx(eruption.volcanic_release_ppm)
    warming = carbon.warming(eruption.atmospheric_carbon_ppm) - carbon.warming(
        quiet.atmospheric_carbon_ppm
    )
    assert eruption.volcanic_warming_k == pytest.approx(warming)
    assert eruption.sample_temperature - quiet.sample_temperature == pytest.approx(warming)
    assert (warming > 0) == (activity > 0)
    eruption.update(41)
    assert eruption.volcanic_release_ppm == eruption.volcanic_warming_k == 0


def test_survey_starts_its_volcanic_reserve_at_the_observed_date():
    world = load_starter("earth-snowball").world
    h = world.habitat
    tick = world.age_years // 1_000_000
    assert h.stored_volcanic_gas == h.volcanic_release_ppm == 0
    eruption = next(year for year in h.eruptions if year > tick)
    h.update(eruption)
    assert h.volcanic_release_ppm == pytest.approx((eruption - tick) * 0.2 * h.volcanic_supply)
    sample = (h.atmospheric_carbon_ppm, h.sample_temperature, h.volcanic_release_ppm)
    h.update(tick)
    h.update(eruption)
    assert (h.atmospheric_carbon_ppm, h.sample_temperature, h.volcanic_release_ppm) == sample


def test_surveyed_snowball_thaw_matches_shared_climate_history():
    case = json.loads(
        (
            Path(__file__).resolve().parents[3] / "vectors/planets/snowball-climate/params.json"
        ).read_text()
    )
    session = PlanetsSession.create(case["starter"], case["seed"])
    assert session.opening_year == case["opening_year"]
    assert [row["elapsed_years"] for row in case["samples"]] == [
        tick * 1_000_000 for tick in range(51)
    ]
    for row in case["samples"]:
        year = case["opening_year"] + row["elapsed_years"]
        session.advance_to(year)
        climate = session.world.climate_history[-1]
        surface = session.observe_surface()
        ocean_ice = [
            ice
            for ice, depth in zip(surface.ice_fraction, surface.water_depth_km, strict=True)
            if depth > 0
        ]
        assert session.age_years == climate.year == year
        assert len(ocean_ice) == row["ocean_regions"]
        assert sum(ice == 0 for ice in ocean_ice) == row["ice_free_ocean_regions"]
        for actual, field in (
            (climate.carbon_dioxide_ppm, "co2_ppm"),
            (mean(surface.temperature_k), "mean_temperature_k"),
            (mean(ocean_ice), "mean_ocean_ice_fraction"),
        ):
            assert actual == pytest.approx(row[field], abs=case["abs_tol"], rel=0), (year, field)
