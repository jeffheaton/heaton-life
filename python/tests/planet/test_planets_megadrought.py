"""Local canopy moisture and lake levels respond to the actual drought footprint and timing."""

import io
import json
from pathlib import Path

import numpy as np
import pytest

from heaton_life.planet import PlanetsDroughtResponse, PlanetsMegadrought, PlanetsSession

CASE = json.loads(
    (
        Path(__file__).resolve().parents[3] / "vectors/planets/megadrought-landscape/params.json"
    ).read_text()
)


@pytest.mark.parametrize("row", CASE["lakes"], ids=lambda row: row["name"])
def test_water_body_identity_matches_shared_map(row):
    labels = PlanetsMegadrought.lake_components(row["width"], row["height"], row["surface_water"])
    np.testing.assert_array_equal(labels, row["lake_components"])


def test_loss_and_recovery_over_time_at_lake_and_in_neighbor():
    session = PlanetsSession.create(CASE["starter"], CASE["seed"])
    report = session.trigger_disaster("megadrought", CASE["region"], CASE["setting"])
    drought = report.drought
    assert drought is not None
    assert dict(drought.exposure) == {int(k): v for k, v in CASE["exposure"].items()}
    with pytest.raises(TypeError):
        drought.exposure[CASE["region"]] = 0
    assert dict(drought.opening_plant_biomass) == pytest.approx(
        {int(k): v for k, v in CASE["opening_plant_biomass"].items()}
    )
    with pytest.raises(TypeError):
        drought.opening_plant_biomass[CASE["region"]] = 0.0
    assert report.end_year - report.year == CASE["duration_years"]
    for obs in CASE["observations"]:
        year = report.year + obs["offset"]
        session.advance_to(year)
        for label in ("origin", "neighbor"):
            region = CASE[label]
            living = next(g.biomass for g in session.inspect_region(region).groups if g.group == "Plants")
            assert living == pytest.approx(obs[f"{label}_plant_biomass"], rel=1e-12, abs=1e-18)
            assert drought.vegetation_stress_at(region, year) == pytest.approx(
                obs[f"{label}_stress"], abs=1e-12
            )
            assert drought.lake_drawdown_km_at(region, year) == pytest.approx(
                obs[f"{label}_drawdown_km"], abs=1e-12
            )
        assert drought.response_at(CASE["outside"], year) == PlanetsDroughtResponse()
    assert drought.response_at(CASE["origin"], report.year - 1) == PlanetsDroughtResponse()


def test_surviving_plants_green_up_at_a_different_rate_than_biomass_recovers_and_replay():
    session = PlanetsSession.create(CASE["starter"], CASE["seed"])
    region = CASE["origin"]
    opening = session.age_years
    inventory = session.surface_water_inventory

    def plants():
        return next(g for g in session.inspect_region(region).groups if g.group == "Plants")

    original = plants()
    report = session.trigger_disaster("megadrought", region)
    session.advance_to(opening + 15)
    mid = plants()
    assert original.living_species == mid.living_species == 4
    assert mid.biomass / original.biomass == pytest.approx(0.23165640917688876)
    session.advance_to(report.end_year)
    final = plants()
    assert final.biomass / original.biomass == pytest.approx(0.09071795328941247)
    session.advance_to(opening + 60)
    recovering = plants()
    assert final.biomass < recovering.biomass <= original.biomass
    assert recovering.living_species == original.living_species
    assert report.drought.opening_plant_biomass[region] == original.biomass
    assert session.surface_water_inventory == inventory
    assert report.drought.vegetation_stress_at(region, session.age_years) < 0.001
    assert 0 < report.drought.lake_drawdown_km_at(region, session.age_years) < 0.0005

    stream = io.BytesIO()
    session.save(stream)
    reopened = PlanetsSession.load(io.BytesIO(stream.getvalue()))
    assert reopened.world.disaster_history[0].drought == report.drought
    assert reopened.inspect_region(region) == session.inspect_region(region)
    session.advance_to(opening + 200)
    for year in range(opening + 61, opening + 201):
        reopened.advance_to(year)
    assert session.inspect_region(region) == reopened.inspect_region(region)
    assert plants() == original
    earlier = reopened.replay_to(opening + 15)
    assert next(g for g in earlier.inspect_region(region).groups if g.group == "Plants") == mid
    assert not reopened.replay_to(opening, include_actions_at_year=False).world.disaster_history


def test_impact_winter_allows_local_survivors_to_regrow_without_replacing_lost_plants():
    session = PlanetsSession.create(CASE["starter"], CASE["seed"])
    pop = session.world.food_web.shore.plants.population
    before = pop.stock.copy()
    session.trigger_asteroid_impact(CASE["origin"])
    session.advance_to(session.opening_year + 20)
    at_clearing = pop.stock.copy()
    lost = (before > 0) & (at_clearing == 0)
    injured = (at_clearing > 0) & (at_clearing < before)
    births = pop.births
    session.advance_to(session.opening_year + 80)
    assert np.any(lost) and np.all(pop.stock[lost] == 0)
    assert np.any(pop.stock[injured] > at_clearing[injured])
    assert np.all(pop.stock <= before)
    assert pop.births == births


def test_changing_habitat_during_regrowth_preserves_past_growth_and_dry_ground_stops_it():
    region = CASE["origin"]
    world = PlanetsSession.create(CASE["starter"], CASE["seed"])
    drought = world.trigger_disaster("megadrought", region)
    target = drought.end_year + 5
    world.advance_to(target)
    dry = world.replay_to(target)
    def stock(session):
        return session.world.food_web.shore.plants.population.biomass_at(region)

    at_change = stock(dry)
    dry.adjust_water(-100)
    assert stock(dry) == at_change
    dry.advance_to(target + 20)
    world.advance_to(target + 20)
    assert stock(dry) == at_change < stock(world)
    assert dry.replay_to(target + 20).inspect_region(region) == dry.inspect_region(region)


def test_overlapping_shortages_and_staggered_recovery():
    session = PlanetsSession.create(CASE["starter"], CASE["seed"])
    year, origin, neighbor = session.age_years, CASE["origin"], CASE["neighbor"]
    one = session.trigger_disaster("megadrought", origin, 1).drought
    session.advance_to(year + 2)
    two = session.trigger_disaster("megadrought", neighbor, 2).drought
    at = year + 15
    a, b = one.response_at(origin, at), two.response_at(origin, at)
    joint = a.combine(b)
    reverse = b.combine(a)
    assert joint.vegetation_stress == pytest.approx(reverse.vegetation_stress, abs=1e-15)
    assert joint.lake_drawdown_km == pytest.approx(reverse.lake_drawdown_km, abs=1e-15)
    assert max(a.vegetation_stress, b.vegetation_stress) < joint.vegetation_stress < 1
    assert max(a.lake_drawdown_km, b.lake_drawdown_km) < joint.lake_drawdown_km <= 0.0125
    assert (
        one.response_at(origin, year + 250).combine(two.response_at(origin, year + 250))
        == PlanetsDroughtResponse()
    )


def test_lake_mask_rejects_incomplete_grids_and_preserves_small_pond_on_dry_planet():
    with pytest.raises(ValueError):
        PlanetsMegadrought.lake_components(3, 2, [True, True])
    mask = [False] * 400
    mask[105] = True
    assert PlanetsMegadrought.lake_components(20, 20, mask)[105] == 106
    mask[106:109] = [True] * 3
    assert not PlanetsMegadrought.lake_components(20, 20, mask).any()
