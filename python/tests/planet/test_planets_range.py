"""Forage recovery between harvests. See PlanetsRangeTests.cs and spec/planets.md."""

import numpy as np
import pytest

from heaton_life.planet import PlanetConfig
from heaton_life.planet.simulator.food_web import PlanetsFoodWeb
from heaton_life.planet.simulator.range_expansion import expand_ranges


@pytest.fixture
def meadow():
    web = PlanetsFoodWeb.with_coastal_communities(PlanetConfig(bands=2, sectors=4), 7)
    web.year = 100
    web.waterline = web.last_waterline = 0
    web.elevation[:] = 1
    shore = web.shore
    plants = shore.plants.population
    shore.plants.suitable[:] = True
    plants.stock[:] = 100 * web.founder_stock
    plants.present[:] = plants.established[:] = True
    plants.raw_occupied = plants.count = 8
    shore.forage_ceiling[:] = plants.stock
    shore.forage_rate[:] = 0.2
    shore.forage_budget[:] = 3 * web.founder_stock
    return web


def test_consumed_forage_recovers_within_local_rate_budget_and_ceiling(meadow):
    web = meadow
    unit = web.founder_stock
    pop = web.shore.plants.population
    assert expand_ranges(web, 600) == (False, False)  # No forage has been eaten.

    pop.stock[1:3] = 10 * unit
    pop.stock[3] -= 0.5 * unit
    web.shore.forage_budget[2] = unit
    assert expand_ranges(web, 1100) == (True, False)
    assert pop.stock[1] == pytest.approx(12 * unit)  # Growth rate
    assert pop.stock[2] == pytest.approx(11 * unit)  # Primary production
    assert pop.stock[3] == pytest.approx(100 * unit)  # Pre-meal stock
    assert pop.stock[4] == 100 * unit
    # Replacing a meal does not grant a second seed crop.
    assert not web.shore.plant_production.any()
    assert not pop.local_growth.any()


def test_lost_unsuitable_flooded_and_disaster_patches_cannot_renew_forage(meadow):
    web = meadow
    unit = web.founder_stock
    pop = web.shore.plants.population
    web.disturb_regions(100, {2: 1.0}, "explosive_eruption", clear_year=105)
    assert 2 in web.plant_recovery
    assert pop.stock[2] == pytest.approx(60 * unit)
    assert pop.established[2]
    pop.stock[[3, 5, 6]] = 10 * unit
    web.elevation[3] = -0.2
    assert web.depth_at(3) > 0
    web.shore.plants.suitable[5] = False
    pop.established[6] = False  # New seedlings
    pop.stock[7] = 0
    pop.present[7] = pop.established[7] = False
    pop.raw_occupied -= 1
    pop.count -= 2
    before = pop.stock.copy()
    assert expand_ranges(web, 600) == (False, False)
    np.testing.assert_array_equal(pop.stock, before)
