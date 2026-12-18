"""The observation journal spans clock steps, portable saves, and dated surveys."""

import io
import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from solar_fixture import solar_session

from heaton_life.planet import (
    PlanetConfig,
    PlanetsEcology,
    PlanetsSession,
    RegionalOpening,
    SpeciesTemplate,
    load_starter,
)

CASES = Path(__file__).resolve().parents[3] / "vectors" / "planets" / "climate-history"


def test_climate_history_uses_internal_updates_across_saves_and_large_turns():
    case = json.loads((CASES / "params.json").read_text(encoding="utf-8"))
    fast = solar_session(case["seed"], starter=case["starter"])
    slow = solar_session(case["seed"], starter=case["starter"])
    end = case["samples"][-1]["year"]
    fast.advance_to(end)
    for year in range(1_000_000, end + 1, 1_000_000):
        slow.advance_to(year)
        if year == 47_000_000:
            recipe = io.BytesIO()
            slow.save(recipe)
            recipe.seek(0)
            slow = PlanetsSession.load(recipe)
    assert fast.world.biosphere_history == slow.world.biosphere_history
    assert fast.world.climate_events == slow.world.climate_events
    assert fast.world.climate_history == slow.world.climate_history
    assert [s.year for s in fast.world.climate_history] == list(range(0, end + 1, 1_000_000))
    samples = {s.year: s for s in fast.world.climate_history}
    biosphere = {s.year: s for s in fast.world.biosphere_history}
    assert biosphere.keys() == samples.keys()
    for expected in case["samples"]:
        got = asdict(samples[expected["year"]])
        life = biosphere[expected["year"]]
        got.update(
            biomass=life.biomass,
            living_species=life.living_species,
            microbial_carbon_metric_tons=life.microbial_carbon_metric_tons,
        )
        assert got == pytest.approx(expected, rel=1e-11, abs=1e-16)
    assert [
        {
            "year": e.after.year,
            "previous_year": e.before.year,
            "kind": e.kind,
            "cause": e.cause,
            "all_basins_vapor": e.all_basins_vapor,
            "biosphere_lost": e.biosphere_lost,
        }
        for e in fast.world.climate_events
    ] == case["events"]


@pytest.mark.parametrize("starter", ["earth-modern", "earth-snowball"])
def test_survey_climate_starts_on_the_observed_date(starter, monkeypatch):
    session = load_starter(starter)
    year = session.opening_year
    (s,) = session.world.climate_history
    assert s.year == year
    (opening_life,) = session.world.biosphere_history
    assert opening_life.year == year
    if starter == "earth-modern":
        assert opening_life.microbial_carbon_metric_tons == pytest.approx(77e9, rel=1e-11)
    _assert_current_biosphere(session)
    surface = session.observe_surface()
    assert s.mean_temperature_k == pytest.approx(
        sum(surface.temperature_k) / len(surface.temperature_k)
    )
    assert not session.world.climate_events
    # A real workshop shift now records a census between the scheduled survey dates.
    shifts = []
    web = session.world.food_web
    work = web.work_between_harvests

    def observe(when, oxidant, working):
        assert working
        shifts.append(when - year)
        return work(when, oxidant, working)

    monkeypatch.setattr(web, "work_between_harvests", observe)
    session.advance_to(year + 200_000)
    assert session.world.climate_history == (s,)
    if starter == "earth-modern":
        # Well-provisioned towns can go much longer before their first workshop.
        # Check both a quiet observation and a later one with paid workshop dates.
        assert [r.year - year for r in session.world.biosphere_history] == sorted(
            {0, 1, 10, 100, 1000, 200_000, *shifts}
        )
        _assert_current_biosphere(session)
        session.advance_to(year + 999_999)
        assert session.world.climate_history == (s,)
        assert shifts
        expected = sorted({0, 1, 10, 100, 1000, 999_999, *shifts})
        assert [r.year - year for r in session.world.biosphere_history] == expected
        _assert_current_biosphere(session)
    else:
        assert session.world.biosphere_history == (opening_life,)
    session.advance_to(year + 1_000_000)
    assert [r.year for r in session.world.climate_history] == [year, year + 1_000_000]
    _assert_current_biosphere(session)


def test_climate_samples_use_actual_update_year_on_a_small_custom_grid():
    session = PlanetsSession.create(PlanetConfig(bands=4, sectors=8), 11)
    session.advance_to(999_998)
    session.trigger_asteroid_impact(2)
    session.advance_to(1_000_003)
    assert [s.year for s in session.world.climate_history] == [0]

    session.advance_to(1_000_018)
    opening, recovered = session.world.climate_history
    assert (opening.year, recovered.year) == (0, 1_000_018)
    temperatures = session.observe_surface().temperature_k
    assert recovered.mean_temperature_k == pytest.approx(sum(temperatures) / len(temperatures))
    save = io.BytesIO()
    session.save(save)
    save.seek(0)
    assert PlanetsSession.load(save).world.climate_history == session.world.climate_history


def _assert_current_biosphere(session):
    sample = session.world.biosphere_history[-1]
    snapshot = session.snapshot()
    assert sample.year == snapshot.age_years
    assert sample.intelligent_population == snapshot.intelligent_population
    assert sample.biomass == snapshot.biomass
    assert sample.living_species == sum(group.living_species for group in snapshot.groups)
    named_microbes = sum(g.biomass for g in snapshot.groups if g.group in ("Bacteria", "Archaea"))
    assert sample.microbial_carbon_metric_tons == pytest.approx(
        named_microbes * (77e9 / 0.026245996719751606), rel=1e-11
    )


def test_biosphere_history_follows_blast_and_winter_even_between_regular_updates():
    session = PlanetsSession.create("solar-earth", 20005)
    session.advance_to(47_000_000)
    old = session.world.biosphere_history[-1]
    assert old.biomass > 0
    session.trigger_asteroid_impact(0)
    _assert_current_biosphere(session)
    assert session.world.biosphere_history[-1].biomass < old.biomass
    session.trigger_asteroid_impact(1)
    _assert_current_biosphere(session)
    assert len(session.world.biosphere_history) == 48
    session.advance_to(47_000_005)
    _assert_current_biosphere(session)
    assert [s.year for s in session.world.biosphere_history[-5:]] == list(
        range(47_000_001, 47_000_006)
    )
    save = io.BytesIO()
    session.save(save)
    save.seek(0)
    replay = PlanetsSession.load(save)
    assert replay.world.biosphere_history == session.world.biosphere_history
    session.advance_to(48_000_000)
    for age in (47_000_013, 47_001_003, 48_000_000):
        replay.advance_to(age)
    assert replay.world.biosphere_history == session.world.biosphere_history
    _assert_current_biosphere(session)
    assert len({s.year for s in session.world.biosphere_history}) == len(
        session.world.biosphere_history
    )


def test_first_unnamed_microbes_contribute_carbon_before_species_are_identified():
    config = solar_session(20005).initial_conditions
    world = PlanetsEcology(config, 20005)
    world.advance_to(47_000_000)
    sample = world.biosphere_history[-1]
    assert sample.living_species == 0
    assert (
        sample.intelligent_population,
        sample.first_intelligent_group,
        sample.first_intelligent_year,
    ) == (0, "", -1)
    assert sample.biomass == world.microbe > 0
    assert sample.microbial_carbon_metric_tons == pytest.approx(1_159_610.003)


def test_intelligence_at_a_survey_survives_a_same_year_extinction_and_replay():
    # Both groups live on one island and neither has a settlement. The older ID
    # belongs to the smaller population, so population size cannot decide the tie.
    island = 9
    regions = range(32)
    opening = RegionalOpening(
        age_years=100_000_000,
        elevation_km=[1.0 if i == island else -2.0 for i in regions],
        consumer_biomass=[float(i == island) for i in regions],
        species=[
            SpeciesTemplate("First", "Mammals", "consumer", intelligent=True, individuals=2),
            SpeciesTemplate("Second", "Birds", "consumer", intelligent=True, individuals=8),
        ],
    )
    session = PlanetsSession.create(PlanetConfig(bands=4, sectors=8, opening=opening), 19)
    assert not session.snapshot().settlements
    (initial,) = session.world.biosphere_history
    assert initial.intelligent_population == 10
    assert initial.first_intelligent_group == "Mammals"
    assert initial.first_intelligent_year == opening.age_years

    session.trigger_asteroid_impact(island)
    (after,) = session.world.biosphere_history
    assert after.intelligent_population == session.snapshot().intelligent_population == 0
    assert (after.first_intelligent_group, after.first_intelligent_year) == (
        "Mammals",
        opening.age_years,
    )
    session.advance_to(opening.age_years + 3)
    stream = io.BytesIO()
    session.save(stream)
    stream.seek(0)
    replay = PlanetsSession.load(stream)
    assert replay.world.biosphere_history == session.world.biosphere_history
    assert replay.world.biosphere_history[-1].first_intelligent_group == "Mammals"
    assert session.restart_from_formation().world.biosphere_history == (initial,)


def test_regional_temperature_survey_preserves_global_climate_and_replays(tmp_path):
    opening = RegionalOpening(age_years=100_000_000, elevation_km=[-1.0] * 32)
    base = PlanetConfig(bands=4, sectors=8, opening=opening)
    plain = PlanetsSession.create(base, 19)
    cold_to_warm = [235.0 + 3.0 * i for i in range(32)]
    config = replace(base, opening=replace(opening, regional_temperature_k=cold_to_warm))
    surveyed = PlanetsSession.create(config, 19)
    initial = surveyed.observe_surface()
    reference = plain.world.climate_history[-1].mean_temperature_k
    expected = [reference + (t - sum(cold_to_warm) / 32) for t in cold_to_warm]
    assert initial.temperature_k == pytest.approx(expected, abs=1e-9, rel=0)
    assert initial.ice_fraction[0] == 1 and initial.ice_fraction[-1] == 0
    assert surveyed.world.climate_history == plain.world.climate_history
    assert initial.water_depth_km == plain.observe_surface().water_depth_km
    assert initial.wet == plain.observe_surface().wet

    surveyed.adjust_sunlight(50)
    surveyed.advance_to(opening.age_years + 1_000_000)
    warmed = surveyed.observe_surface()
    assert warmed.temperature_k[0] > initial.temperature_k[0]
    assert warmed.ice_fraction[0] < initial.ice_fraction[0]
    assert warmed.temperature_k[-1] - warmed.temperature_k[0] == pytest.approx(93.0)
    path = tmp_path / "survey.json"
    surveyed.save(path)
    loaded = PlanetsSession.load(path)
    assert loaded.initial_conditions.opening.regional_temperature_k == cold_to_warm
    assert loaded.observe_surface() == warmed

    plain.save(path)
    assert "regional_temperature_k" not in json.loads(path.read_text())["config"]["opening"]
    assert PlanetsSession.load(path).observe_surface() == plain.observe_surface()


@pytest.mark.parametrize("values", [[290.0], [float("nan")] * 32, [-1.0] * 32, [10001.0] * 32])
def test_regional_temperature_survey_requires_one_valid_kelvin_reading_per_region(values):
    opening = RegionalOpening(
        age_years=100_000_000, elevation_km=[-1.0] * 32, regional_temperature_k=values
    )
    with pytest.raises(ValueError, match="regional_temperature_k"):
        PlanetsSession.create(PlanetConfig(bands=4, sectors=8, opening=opening), 19)


@pytest.mark.parametrize("ppm", [None, 424.68, 620.0])
def test_surveyed_carbon_preserves_opening_temperature_and_replays(ppm):
    opening = RegionalOpening(age_years=100_000_000, elevation_km=[-1.0] * 32)
    config = PlanetConfig(bands=4, sectors=8, opening=opening)
    reference = PlanetsSession.create(config, 19)
    config.opening = replace(opening, atmospheric_co2_ppm=ppm)
    session = PlanetsSession.create(config, 19)
    assert session.world.habitat.atmospheric_carbon_ppm == (ppm or 280)
    assert session.observe_surface().temperature_k == pytest.approx(
        reference.observe_surface().temperature_k, abs=1e-10, rel=0
    )
    session.advance_to(session.opening_year + 1_000_000)
    output = io.BytesIO()
    session.save(output)
    assert ("atmospheric_co2_ppm" in json.loads(output.getvalue())["config"]["opening"]) == (
        ppm is not None
    )
    output.seek(0)
    loaded = PlanetsSession.load(output)
    assert loaded.world.climate_history == session.world.climate_history
    assert loaded.restart_from_formation().world.habitat.atmospheric_carbon_ppm == (ppm or 280)


def test_modern_regional_temperatures_and_ice_match_shared_survey():
    vector = CASES.parent / "modern-regional-climate" / "params.json"
    case = json.loads(vector.read_text())
    session = PlanetsSession.create(case["starter"], case["seed"])
    assert session.world.habitat.atmospheric_carbon_ppm == case["atmospheric_co2_ppm"]
    surface = session.observe_surface()
    expected_mean = pytest.approx(case["mean_temperature_k"], abs=case["abs_tol"], rel=0)
    assert session.world.climate_history[-1].mean_temperature_k == expected_mean
    assert sum(surface.temperature_k) / len(surface.temperature_k) == expected_mean
    for row in case["samples"]:
        i = row["region"]
        for field in ("temperature_k", "ice_fraction"):
            actual = getattr(surface, field)[i]
            assert actual == pytest.approx(row[field], abs=case["abs_tol"], rel=0), row["place"]
