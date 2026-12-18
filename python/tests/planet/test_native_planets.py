"""Portable Planets rules, ordered random streams, impacts, and session persistence."""

from __future__ import annotations

import io
import json
from copy import deepcopy
from pathlib import Path

import pytest
from solar_fixture import before_digital, solar_config

from heaton_life.planet import (
    PlanetConfig,
    PlanetsEcology,
    PlanetsSession,
    list_starters,
    load_starter,
)

VECTORS = json.loads(Path(__file__).with_name("planets_reference.json").read_text())


def _config(starter):
    if starter == "solar-earth":
        return solar_config()
    return next(row.config for row in list_starters() if row.id == starter)


def _milestones(world):
    return [
        world.habitable_year,
        world.microbial_year,
        world.sustained_year,
        world.complex_cells_year,
        world.complex_multicellularity_year,
    ]


def test_a_starters_config_is_detached_from_the_catalog():
    edited = _config("earth-modern")
    assert edited.opening is not None
    original = edited.opening.elevation_km[0]
    edited.opening.elevation_km[0] = original + 19.0
    fresh = _config("earth-modern")
    assert fresh.opening is not None
    assert fresh.opening.elevation_km[0] == original
    opening = load_starter("earth-modern", at_formation=True).initial_conditions.opening
    assert opening is not None
    assert opening.elevation_km[0] == original


@pytest.mark.parametrize("row", VECTORS["baseline"], ids=lambda row: row["starter"])
def test_planet_histories_match_ancestral_reference(row):
    world = PlanetsEcology(_config(row["starter"]), row["seed"], legacy_carbon=True)
    world.advance_to(row["age"])
    assert _milestones(world) == row["milestones"]
    assert [
        world.origins,
        world.compartment_buds,
        world.tissue_buds,
        world.first_origin_band,
    ] == row["counts"]
    assert [world.origin_random.state, world.mutation_random.state] == row["rng"]
    habitat = world.habitat
    assert [
        habitat.atmospheric_carbon_ppm,
        habitat.surface_water_inventory,
        habitat.habitable_area,
        habitat.productivity,
        habitat.surface_share,
    ] == pytest.approx(row["climate"], rel=1e-12, abs=1e-16)
    assert habitat.band_habitat == pytest.approx(row["bands"], rel=1e-12, abs=1e-16)
    assert habitat.band_productivity == pytest.approx(row["productivity"], rel=1e-12, abs=1e-16)
    assert habitat.band_surface_share == pytest.approx(row["sun"], rel=1e-12, abs=1e-16)
    assert [
        world.microbe,
        world.compartment,
        world.feeders,
        world.supports,
        world.oxidant,
    ] == pytest.approx(row["stock"], rel=1e-12, abs=1e-16)


def test_overlapping_impacts_and_named_microbes_match_reference():
    first = VECTORS["impact"][0]
    world = PlanetsEcology(
        _config(first["starter"]), first["seed"], microbes=True, legacy_carbon=True
    )
    microbes = world.microbes
    for row in VECTORS["impact"]:
        age = row["age"]
        world.advance_to(age)
        if age in (2_000_999_998, 2_000_999_999):
            world.trigger_asteroid_impact()
        assert _milestones(world) == row["milestones"]
        assert [p.founded_year for p in microbes.populations] == row["founded"]
        assert [p.established_year for p in microbes.populations] == row["established"]
        assert [p.stock for p in microbes.populations] == pytest.approx(
            row["stocks"], rel=1e-12, abs=1e-16
        )
        assert [
            world.impacts.transmission(age),
            world.impacts.cooling(age),
            world.impacts.history[-1].biomass_after if world.impacts.history else 0,
        ] == pytest.approx(row["impact"], rel=1e-12, abs=1e-16)
        assert [
            world.origin_random.state,
            world.mutation_random.state,
            microbes.random.state,
        ] == row["rng"]


def test_full_session_replay_keeps_grid_and_ordered_impacts(tmp_path):
    config = PlanetConfig(bands=4, sectors=8)
    world = PlanetsSession.create(config, seed=19)
    config.bands = 6
    assert world.snapshot().region_count == 32
    assert len(world.snapshot().groups) == 12
    assert world.inspect_region(31).region == 31
    with pytest.raises(ValueError):
        world.inspect_region(32)
    world.advance_to(999_999)
    world.trigger_asteroid_impact(7)
    world.trigger_asteroid_impact(1)
    world.advance_to(1_000_004)
    target = tmp_path / "planets.json"
    world.save(target)
    recipe = json.loads(target.read_bytes())
    assert recipe["format"] == "heaton-planets-replay/1"
    assert recipe["impacts"] == [{"year": 999_999, "region": 7}, {"year": 999_999, "region": 1}]
    restored = PlanetsSession.load(io.BytesIO(target.read_bytes()))
    assert restored.snapshot() == world.snapshot()
    for age in (1_000_019, 2_000_000):
        restored.advance_to(age)
        world.advance_to(age)
        assert restored.snapshot() == world.snapshot()
        assert restored.inspect_region(7) == world.inspect_region(7)


def test_replay_preserves_starter_identity_independently_of_physics():
    def save(world):
        destination = io.BytesIO()
        world.save(destination)
        return json.loads(destination.getvalue())

    earth = PlanetsSession.create("solar-earth", seed=19)
    via_catalog = load_starter("solar-earth", seed=19, at_formation=True)
    custom = PlanetsSession.create(earth.initial_conditions, seed=19)
    for session, identity in ((earth, "solar-earth"), (via_catalog, "solar-earth"), (custom, "")):
        assert session.starter_id == identity
        recipe = save(session)
        assert recipe["starter_id"] == identity
        restored = PlanetsSession.load(io.BytesIO(json.dumps(recipe).encode()))
        assert restored.starter_id == restored.restart_from_formation().starter_id == identity
        assert restored.snapshot() == earth.snapshot()

    legacy = save(earth)
    del legacy["starter_id"]
    restored = PlanetsSession.load(io.BytesIO(json.dumps(legacy).encode()))
    assert restored.starter_id is None
    assert save(restored) == save(restored.restart_from_formation()) == legacy
    for invalid in (None, 0, False, []):
        malformed = dict(legacy, starter_id=invalid)
        with pytest.raises(ValueError, match="starter_id"):
            PlanetsSession.load(io.BytesIO(json.dumps(malformed).encode()))


def test_frozen_surface_uses_land_reserve_and_local_ocean_depth():
    from dataclasses import replace

    spec = json.loads(
        (
            Path(__file__).resolve().parents[3] / "vectors/planets/frozen-surface/params.json"
        ).read_text()
    )
    cfg = replace(
        _config(spec["starter"]),
        terrain_profile=spec["terrain_profile"],
        terrain_seed=spec["terrain_seed"],
    )
    world = PlanetsSession.create(cfg, spec["seed"], model=PlanetsSession.ORIGINAL_MODEL)
    hot = world.observe_surface()
    world.advance_to(spec["age_years"])
    cold = world.observe_surface()
    assert cold.land_water_film_km == spec["land_water_film_km"]
    for i in spec["polar_land_regions"]:
        assert hot.ice_fraction[i] == 0
        assert cold.ice_fraction[i] == 1
        assert cold.temperature_k[i] == pytest.approx(spec["polar_temperature_k"], abs=1e-9, rel=0)
        assert cold.water_depth_km[i] == 0
        assert cold.freezable_water_depth_km(i) == cold.land_water_film_km
    ocean = spec["ocean_region"]
    assert cold.freezable_water_depth_km(ocean) == pytest.approx(
        spec["ocean_depth_km"], abs=1e-9, rel=0
    )
    assert cold.freezable_water_depth_km(ocean) == cold.water_depth_km[ocean]
    cold.water_depth_km[ocean] = 0.00001
    assert cold.freezable_water_depth_km(ocean) == 0.00001

    dry = PlanetsSession.create(replace(cfg, water_inventory=0), spec["seed"])
    dry.advance_to(spec["age_years"])
    desert = dry.observe_surface()
    assert desert.land_water_film_km == desert.freezable_water_depth_km(0) == 0


@pytest.fixture(scope="module")
def original_solar_digital():
    session = before_digital()
    session.advance_to(1_312_010_655)
    return session


@pytest.mark.slow
def test_planets_terrain_replays_through_a_working_digital_network(original_solar_digital):
    """Trace the original terrain through service loss, rebuilding and the ecology update."""
    session = deepcopy(original_solar_digital)
    snapshot = session.snapshot()
    assert snapshot.current_level == 9
    assert snapshot.peak_level == 10
    assert snapshot.working_digital_links == 1
    assert list(session.world.food_web.working_digital_pairs()) == [(449, 450)]
    assert session.world.next_civilization_year == 1_312_016_029
    assert len(snapshot.settlements) == 68
    plants = next(group for group in snapshot.groups if group.group == "Plants")
    assert plants.living_species == 1
    assert plants.biomass == pytest.approx(0.0035218088658101445, rel=1e-11, abs=1e-16)

    # Observe the last paid exchange before service fails.
    session.advance_to(1_312_010_659)
    assert list(session.world.food_web.working_digital_pairs()) == [(449, 450)]
    session.advance_to(1_312_010_660)
    offline = session.snapshot()
    assert offline.working_digital_links == 0
    assert offline.current_level == 8
    assert offline.knowledge_level == 9
    assert offline.peak_level == 10

    # Knowledge erodes, then a successor reconnects before the next ecology update.
    session.advance_to(1_312_016_004)
    assert session.snapshot().knowledge_level == 8
    session.advance_to(1_312_016_103)
    assert session.snapshot().knowledge_level == 7
    assert session.snapshot().peak_level == 10
    session.advance_to(1_312_016_700)
    assert session.snapshot().current_level == 9
    assert sorted(session.world.food_web.working_digital_pairs()) == [
        (449, 450),
        (497, 498),
        (544, 545),
        (547, 595),
    ]
    # Only three original pairs still fund their replacement crews here.
    session.advance_to(1_312_106_355)
    assert sorted(session.world.food_web.working_digital_pairs()) == [
        (449, 450),
        (497, 498),
        (544, 545),
    ]
    plants = next(group for group in session.snapshot().groups if group.group == "Plants")
    assert plants.biomass == pytest.approx(0.0035102046605793623, rel=1e-11, abs=1e-16)
    session.advance_to(1_313_000_000)
    assert list(session.world.food_web.working_digital_pairs()) == [(592, 593)]
    assert session.snapshot().peak_level == 10


@pytest.mark.slow
def test_impact_breaks_a_live_link_and_replays_through_recovery(original_solar_digital):
    start = original_solar_digital.snapshot().age_years
    first = deepcopy(original_solar_digital.world)
    second = deepcopy(original_solar_digital.world)
    (pair,) = first.food_web.working_digital_pairs()
    receipt = first.trigger_asteroid_impact(pair[0])
    replay = second.trigger_asteroid_impact(pair[0])
    assert receipt.working_links_before == 1 and receipt.working_links_after == 0
    assert receipt.managed_food_after < receipt.managed_food_before
    assert 0 < receipt.biomass_after == replay.biomass_after < receipt.biomass_before
    for year in range(start + 1, start + 23):
        first.advance_to(year)
    second.advance_to(start + 22)
    assert first.trigger_asteroid_impact() == second.trigger_asteroid_impact()


@pytest.mark.slow
def test_impact_winter_blocks_settlement_growth_at_ecology_boundary(original_solar_digital):
    # Strike the same area just one year before the ecology update.
    world = deepcopy(original_solar_digital.world)
    world.advance_to(1_312_999_999)
    receipt = world.trigger_asteroid_impact(449)
    assert receipt.settlements_after > 0
    world.advance_to(1_313_000_000)
    assert world.impacts.transmission(1_313_000_000) < 0.1
    assert len(world.food_web.societies.settlements) <= receipt.settlements_after


def test_original_replay_and_python_names_reopen_as_planets():
    from heaton_life.planet import FormationSession
    from heaton_life.planet.formation.session import FormationSession as EarlierSession

    assert FormationSession is EarlierSession is PlanetsSession
    world = PlanetsSession.create("solar-earth", 20005, model=PlanetsSession.ORIGINAL_MODEL)
    world.advance_to(43_000_000)
    world.trigger_asteroid_impact(555)
    saved = io.BytesIO()
    world.save(saved)
    recipe = json.loads(saved.getvalue())
    assert (recipe["format"], recipe["model"]) == (
        "heaton-planets-replay/1",
        PlanetsSession.ORIGINAL_MODEL,
    )
    recipe["format"] = "heaton-formation-replay/1"
    with pytest.raises(ValueError, match="format or model"):
        PlanetsSession.load(io.BytesIO(json.dumps(recipe).encode()))
    recipe["model"] = "formation-coastal/1"
    reopened = PlanetsSession.load(io.BytesIO(json.dumps(recipe).encode()))
    assert reopened.snapshot() == world.snapshot()
    assert reopened.restart_from_formation().replay_model == PlanetsSession.ORIGINAL_MODEL
    upgraded = io.BytesIO()
    reopened.save(upgraded)
    assert json.loads(upgraded.getvalue()) == json.loads(saved.getvalue())


def test_gas_upgrade_keeps_an_existing_earths_static_crust():
    earth = PlanetsSession.create("solar-earth", 20005)
    assert earth.initial_conditions.terrain_profile == "plate-drift-v2"
    saved = io.BytesIO()
    earth.save(saved)
    recipe = json.loads(saved.getvalue())
    recipe["model"] = "planets-coastal/2"
    recipe["config"]["terrain_profile"] = "continental-v1"
    original = json.dumps(recipe).encode()
    source = io.BytesIO(original)
    restored = PlanetsSession.load(source)
    assert restored.replay_model == PlanetsSession.MODEL
    assert restored.upgraded_from_model == "planets-coastal/2"
    assert restored.initial_conditions.terrain_profile == "continental-v1"
    assert source.getvalue() == original


def test_bulk_observations_match_regional_inspection():
    for starter in ("earth-modern", "solar-earth"):
        session = load_starter(starter, at_formation=True)
        regions = session.inspect_regions()
        sites = session.snapshot().settlements
        assert sum(len(r.settlements) for r in regions) == len(sites)
        cells = {0, len(regions) // 2, len(regions) - 1, *(s.region for s in sites[:8])}
        for cell in cells:
            assert regions[cell] == session.inspect_region(cell)


@pytest.mark.parametrize(
    "old,current",
    [
        ("planets-coastal/57", PlanetsSession.MODEL),
        ("planets-coastal/57-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/55", PlanetsSession.MODEL),
        ("planets-coastal/55-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/53", PlanetsSession.MODEL),
        ("planets-coastal/53-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/52", PlanetsSession.MODEL),
        ("planets-coastal/52-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/51", PlanetsSession.MODEL),
        ("planets-coastal/51-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/50", PlanetsSession.MODEL),
        ("planets-coastal/50-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/49", PlanetsSession.MODEL),
        ("planets-coastal/49-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/48", PlanetsSession.MODEL),
        ("planets-coastal/48-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/47", PlanetsSession.MODEL),
        ("planets-coastal/47-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/46", PlanetsSession.MODEL),
        ("planets-coastal/46-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/45", PlanetsSession.MODEL),
        ("planets-coastal/45-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/44", PlanetsSession.MODEL),
        ("planets-coastal/44-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/43", PlanetsSession.MODEL),
        ("planets-coastal/43-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/42", PlanetsSession.MODEL),
        ("planets-coastal/42-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/41", PlanetsSession.MODEL),
        ("planets-coastal/41-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/40", PlanetsSession.MODEL),
        ("planets-coastal/40-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/39", PlanetsSession.MODEL),
        ("planets-coastal/39-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/38", PlanetsSession.MODEL),
        ("planets-coastal/38-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/37", PlanetsSession.MODEL),
        ("planets-coastal/37-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/36", PlanetsSession.MODEL),
        ("planets-coastal/36-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/35", PlanetsSession.MODEL),
        ("planets-coastal/34", PlanetsSession.MODEL),
        ("planets-coastal/35-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/34-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/33", PlanetsSession.MODEL),
        ("planets-coastal/33-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/32", PlanetsSession.MODEL),
        ("planets-coastal/32-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/31", PlanetsSession.MODEL),
        ("planets-coastal/31-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/30", PlanetsSession.MODEL),
        ("planets-coastal/30-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/29", PlanetsSession.MODEL),
        ("planets-coastal/29-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/28", PlanetsSession.MODEL),
        ("planets-coastal/28-original-weathering", PlanetsSession.ORIGINAL_MODEL),
        ("planets-coastal/27", PlanetsSession.MODEL),
        ("planets-coastal/27-original-weathering", PlanetsSession.ORIGINAL_MODEL),
    ],
)
def test_older_recipes_upgrade_once_while_preserving_weathering(old, current):
    session = PlanetsSession.create("solar-earth", 20005, model=current)
    session.advance_to(1_000_000)
    saved = io.BytesIO()
    session.save(saved)
    original = json.loads(saved.getvalue())
    archived = {**original, "model": old}
    migrated = PlanetsSession.load(io.BytesIO(json.dumps(archived).encode()))
    assert migrated.upgraded_from_model == archived["model"]
    assert migrated.replay_model == original["model"]
    assert migrated.snapshot() == session.snapshot()
    saved = io.BytesIO()
    migrated.save(saved)
    saved.seek(0)
    assert PlanetsSession.load(saved).upgraded_from_model is None
