"""All catalog start dates share one native engine and a reproducible census."""

import io
import json
from pathlib import Path

import pytest
from solar_fixture import solar_session

from heaton_life.planet import (
    PlanetConfig,
    PlanetsSession,
    RegionalOpening,
    SpeciesTemplate,
    list_starters,
    load_relic,
    load_starter,
    load_world,
    save_world,
)
from heaton_life.planet.play import play

VECTORS = Path(__file__).resolve().parents[3] / "vectors" / "planets"


def test_generated_census_matches_regions_and_tracks_survivors_after_impact():
    case = json.loads((VECTORS / "population-census" / "params.json").read_text())
    session = solar_session(case["seed"], starter=case["starter"])
    assert session.snapshot().animal_population == 0
    session.advance_to(case["year"])
    world = session.snapshot()
    regions = session.inspect_regions()
    assert world.animal_population == case["animals"] == sum(r.animal_population for r in regions)
    assert (
        world.intelligent_population
        == case["intelligent"]
        == sum(r.intelligent_population for r in regions)
    )
    assert case["by_group_intelligent"] == {
        group.group: group.intelligent_population
        for group in world.groups
        if group.individuals is not None
    }
    intelligent_species = {p.species_id for p in world.populations if p.intelligent}
    in_towns = 0
    for site in world.settlements:
        residents = next(
            p for p in regions[site.region].populations if p.species_id == site.species_id
        )
        assert residents.individuals == site.inhabitants
        if site.species_id in intelligent_species:
            in_towns += site.inhabitants
    assert 0 < in_towns < world.intelligent_population

    target = case["impact_region"]
    before = regions[target].intelligent_population
    assert before == case["regional_intelligent_before_impact"]
    session.trigger_asteroid_impact(target)
    after = session.inspect_region(target).intelligent_population
    assert after == case["regional_intelligent_after_impact"]
    assert 0 < after < before
    session.advance_to(case["year"] + 20)
    end = session.snapshot()
    assert end.animal_population == case["after_twenty_years_animals"]
    assert end.intelligent_population == case["after_twenty_years_intelligent"]


def test_modern_survey_keeps_wildlife_off_frozen_land_and_preserves_local_census():
    world = load_starter("earth-modern")
    surface = world.observe_surface()
    regions = world.inspect_regions()
    assert regions[32].depth_km == 0
    assert surface.ice_fraction[32] == 1
    assert regions[32].animal_population == 0
    for region in regions:
        if region.depth_km == 0 and surface.ice_fraction[region.region] == 1:
            assert region.animal_population == region.intelligent_population
            assert not any(g.group == "Plants" and g.living_species for g in region.groups)

    # Warm land with no human settlement should retain its native plants and animals.
    warm = regions[2092]
    assert warm.depth_km == 0
    assert warm.animal_population > warm.intelligent_population == 0
    assert any(g.group == "Plants" and g.living_species for g in warm.groups)
    # The surveyed climate can also support plants where the initial estimate froze the soil.
    assert regions[6046].animal_population > regions[6046].intelligent_population
    assert any(g.group == "Plants" and g.living_species for g in regions[6046].groups)
    humans = next(t for t in world.initial_conditions.opening.species if t.name == "Humans")
    assert [r.intelligent_population for r in regions] == humans.regional_individuals
    assert world.snapshot().intelligent_population == 8_300_678_396


def test_opening_wildlife_uses_local_temperature_within_one_latitude_band():
    # Identical terrain, light and available stock. Only the middle site is temperate.
    elevation = [-2.0] * 32
    stock = [0.0] * 32
    temperatures = [290.0] * 32
    elevation[8:11] = [1.0] * 3
    stock[8:11] = [0.5] * 3
    temperatures[8:11] = [225.0, 290.0, 380.0]
    opening = RegionalOpening(
        age_years=100_000_000,
        elevation_km=elevation,
        regional_temperature_k=temperatures,
        producer_biomass=stock,
        consumer_biomass=stock.copy(),
        species=[
            SpeciesTemplate("Shrub", "Plants", "producer", habit="land"),
            SpeciesTemplate("Grazer", "Mammals", "consumer", habit="land"),
        ],
    )
    config = PlanetConfig(seed=42, bands=4, sectors=8, opening=opening)
    world = PlanetsSession.create(config, 42)
    for i in (8, 9, 10):
        region = world.inspect_region(i)
        assert region.depth_km == 0
        assert (region.animal_population > 0) == (i == 9)
        assert next(g.living_species for g in region.groups if g.group == "Plants") == int(i == 9)


def test_modern_earth_census_matches_the_shared_observations():
    case = json.loads((VECTORS / "demographics" / "params.json").read_text())
    session = load_starter(case["starter"], seed=case["seed"])
    assert session.opening_year == case["opening_year"]
    peak = 0
    for row in case["observations"]:
        session.advance_to(session.opening_year + row["elapsed_years"])
        snapshot = session.snapshot()
        humans = next(p for p in snapshot.populations if p.name == "Humans")
        assert humans.intelligent
        assert row["human_population"] == humans.individuals
        assert snapshot.intelligent_population == row["intelligent_population"]
        sample = session.world.biosphere_history[-1]
        assert sample.intelligent_population == snapshot.intelligent_population
        assert sample.first_intelligent_group == case["first_intelligent_group"]
        assert sample.first_intelligent_year == case["first_intelligent_year"]
        assert snapshot.animal_population == row["animal_population"]
        assert sum(g.individuals or 0 for g in snapshot.groups) == snapshot.animal_population
        assert sum(g.living_species for g in snapshot.groups) == row["living_species"]
        assert len(snapshot.settlements) == row["settlements"]
        assert snapshot.working_digital_links == row["working_digital_links"]
        assert snapshot.current_level == row["current_level"]
        peak = max(peak, row["current_level"])
        assert snapshot.peak_level == peak
        assert any(
            s.current_level >= 9 and s.power_consumed > 0 and s.standing_works > 0
            for s in snapshot.settlements
        ) == bool(row["working_digital_links"])
        home = snapshot.settlements[0]
        region = session.inspect_region(home.region)
        assert home.inhabitants == next(
            p.individuals for p in region.populations if p.species_id == home.species_id
        )
    stream = io.BytesIO()
    session.save(stream)
    stream.seek(0)
    resumed = PlanetsSession.load(stream)
    assert resumed.snapshot() == session.snapshot()
    assert resumed.world.biosphere_history == session.world.biosphere_history


@pytest.mark.parametrize(
    "name", ("earth-snowball", "earth-pangaea", "earth-jurassic", "earth-miocene")
)
def test_observed_earth_opens_on_its_own_date_and_continues(name):
    starter = next(s for s in list_starters() if s.id == name)
    world = load_starter(name)
    assert isinstance(world, PlanetsSession)
    assert world.age_years == world.opening_year == starter.opening_year
    assert sum(g.living_species for g in world.snapshot().groups) == len(
        starter.config.opening.species
    )
    world.advance_to(world.opening_year + 1_000_000)
    assert world.age_years == starter.opening_year + 1_000_000
    assert world.restart_from_formation().age_years == starter.opening_year


@pytest.mark.parametrize("grid", ("24x48", "32x64"))
def test_copper_basin_opens_as_surveyed_planets_world(grid):
    world = load_relic(grid)
    assert isinstance(world, PlanetsSession)
    assert world.opening_year == world.age_years == 160_000_000
    assert world.snapshot().animal_population > 0
    assert world.snapshot().intelligent_population == 0
    stream = io.BytesIO()
    world.save(stream)
    opening = json.loads(stream.getvalue())["config"]["opening"]
    assert any(opening["standing_ruins"]) and any(opening["buried_works"])
    stream.seek(0)
    assert world.snapshot() == PlanetsSession.load(stream).snapshot()


def test_suggested_and_watched_dates_are_identical_for_user_seed():
    suggested = load_starter("brackish-plain", seed=5432)
    watched = load_starter("brackish-plain", at_formation=True, seed=5432)
    assert watched.age_years == 0 < suggested.age_years
    watched.advance_to(suggested.age_years)
    assert watched.snapshot() == suggested.snapshot()
    assert watched.observe_surface().temperature_k == suggested.observe_surface().temperature_k


def test_python_player_reopens_and_rewinds_a_unified_starter(tmp_path):
    output = []
    lines = iter(["turn 100", "look", "back", "quit"])
    play(tmp_path, "earth-modern", read=lambda _: next(lines), say=output.append)
    assert "8,300,678,396" in output[0]
    meta = json.loads((tmp_path / "session.json").read_text())
    replay = PlanetsSession.load(tmp_path / meta["trail"][-1])
    assert replay.age_years == replay.opening_year
    play(tmp_path, read=lambda _: "quit", say=output.append)


def test_public_save_load_and_compressed_player_checkpoints(tmp_path):
    session = load_starter("solar-earth")
    session.advance_to(2_000_000)
    path = tmp_path / "planet.json.gz"
    save_world(session, path)
    assert PlanetsSession.load(path).snapshot() == session.snapshot()
    session.save(path)
    assert load_world(path).snapshot() == session.snapshot()


def test_batch_and_interactive_hosts_share_starters_saves_and_impacts(tmp_path, capsys):
    from heaton_life.planet.__main__ import main

    run = tmp_path / "run"
    assert (
        main(["run", "--starter", "earth-modern", "--until", "4540000000", "--out", str(run)]) == 0
    )
    start = json.loads(capsys.readouterr().out)
    assert start["intelligent_population"] == 8_300_678_396
    checkpoint = str(run / "checkpoint.json")
    assert main(["inspect", checkpoint, "--cell", "20"]) == 0
    assert json.loads(capsys.readouterr().out)["region"]["region"] == 20
    strike = tmp_path / "strike"
    assert (
        main(
            [
                "asteroid-impact",
                "--checkpoint",
                checkpoint,
                "--cell",
                "20",
                "--until",
                "4541000000",
                "--out",
                str(strike),
            ]
        )
        == 0
    )
    capsys.readouterr()
    branch = tmp_path / "rewound"
    assert (
        main(
            [
                "rewind",
                "--checkpoint",
                str(strike / "checkpoint.json"),
                "--year",
                "4540000000",
                "--before-actions",
                "--out",
                str(branch),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == start
    continued = tmp_path / "continued"
    assert (
        main(
            [
                "resume",
                "--checkpoint",
                str(branch / "checkpoint.json"),
                "--until",
                "4541000000",
                "--out",
                str(continued),
            ]
        )
        == 0
    )
    expected = json.loads((VECTORS / "demographics" / "params.json").read_text())
    population = json.loads(capsys.readouterr().out)["intelligent_population"]
    million = next(row for row in expected["observations"] if row["elapsed_years"] == 1_000_000)
    assert population == million["intelligent_population"]
    with pytest.raises(SystemExit) as error:
        main(["research", "inspect", checkpoint])
    assert error.value.code == 2


def test_default_batch_and_player_reject_archived_research_checkpoint(tmp_path, capsys):
    from heaton_life.planet import Engine, PlanetConfig, dumps_world, loads_world
    from heaton_life.planet.__main__ import main

    archive = tmp_path / "archive.json"
    archive.write_text(dumps_world(Engine(PlanetConfig())))
    with pytest.raises(ValueError, match="research"):
        loads_world(archive.read_text())
    with pytest.raises(SystemExit) as error:
        main(["inspect", str(archive)])
    assert error.value.code == 2
    assert "research" in capsys.readouterr().err
    with pytest.raises(ValueError, match="research"):
        play(tmp_path / "session", checkpoint=archive, read=lambda _: "quit", say=lambda _: None)
    assert main(["research", "inspect", str(archive)]) == 0
    assert json.loads(capsys.readouterr().out)["model"].startswith("0.")
