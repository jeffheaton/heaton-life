"""Conformance and transport checks for the opt-in opening seaway."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from heaton_life.planet import PlanetsSession, list_starters
from heaton_life.planet.simulator.seaway import open_seaway, plate_destinations
from heaton_life.planet.terrain import RIFT_PROFILE

CASE = json.loads(
    (Path(__file__).resolve().parents[3] / "vectors/planets/opening-seaway/params.json").read_text()
)


def test_seaway_geometry_and_land_transport():
    cfg = next(s.config for s in list_starters() if s.id == "solar-earth")
    session = PlanetsSession.create(
        replace(cfg, bands=2, sectors=CASE["sectors"], terrain_profile=RIFT_PROFILE), 1
    )
    web = session.world.food_web
    web.elevation[:] = CASE["opening_elevation_km"]
    web.waterline = CASE["waterline_km"]
    land_pop = web.diversity.animals[0].population
    near_bank = 2
    land_pop.stock[near_bank] = 1.25
    land_pop.established[near_bank] = True
    web.grazers.stock[near_bank] = 0.75
    site = web.societies.add(near_bank, near_bank, 1, "Invertebrates")
    site.seasonal_route = near_bank
    assert web.region_of_crust(near_bank) == near_bank

    for step in CASE["steps"]:
        destination = plate_destinations(web.elevation, web.sectors, web.waterline)
        assert destination.tolist() == step["destination_by_source"]
        assert sorted(destination) == list(range(web.region_count))
        next_bank = int(destination[site.region])
        open_seaway(web, step["year"] // 1_000_000)
        assert web.elevation.tolist() == step["elevation_km"]
        assert web.region_of_crust(near_bank) == next_bank == site.region
        assert web.societies.at(next_bank) is site
        assert site.seasonal_route == -1
        assert land_pop.established[next_bank] and land_pop.stock[next_bank] == 1.25
        assert np.count_nonzero(land_pop.stock) == 1
        assert web.grazers.stock[near_bank] == 0.75
    assert web.seaway_steps == 2
    with pytest.raises(ValueError):
        web.region_of_crust(-1)


def test_land_contact_reports_only_accepted_arrivals():
    web = PlanetsSession.create("solar-earth", 20005).world.food_web
    animal = web.diversity.animals[0]
    donor = 443
    recipient = 444
    animal.species_id = 11
    animal.population.stock[donor] = 0.01
    animal.population.established[donor] = True
    receipts = []
    web.land_dispersed.append(lambda *args: receipts.append(args))
    web.disperse_land(animal)
    assert receipts == []
    animal.suitability[recipient] = 0.5
    web.disperse_land(animal)
    assert len(receipts) == 1
    year, species, src, dst, arriving = receipts[0]
    assert (year, species, src, dst) == (0, 11, donor, recipient)
    assert arriving == animal.population.stock[recipient] > 0
    receipts.clear()
    web.disperse_land(animal, aquatic=True)
    assert receipts == []


@pytest.mark.parametrize("sectors", [6, 9])
def test_seaway_requires_two_valid_flanks(sectors):
    cfg = next(s.config for s in list_starters() if s.id == "solar-earth")
    with pytest.raises(ValueError, match="sectors"):
        PlanetsSession.create(replace(cfg, terrain_profile=RIFT_PROFILE, sectors=sectors), 1)
