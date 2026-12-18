"""Domestic network redundancy uses paid reserve work in both native engines."""

from types import SimpleNamespace

import pytest

from heaton_life.planet.physics import neighbors
from heaton_life.planet.simulator.industry import PlanetsIndustry
from heaton_life.planet.simulator.societies import PlanetsSocieties
from heaton_life.planet.simulator.survey import _open_workshop


def test_recovered_contacts_require_a_working_grid_and_are_spent_only_once():
    culture = PlanetsSocieties(6)
    for i in range(6):
        site = culture.add(i, i, 1, "Mammals", survey_name="A" if i < 4 else "B")
        site.local_level = 3
        site.stock = 1
        _open_workshop(site, 9)
        culture.report(100, site, 9, "Commissioned terminal")
        assert site.planetary_readiness == 0

    sites = culture.settlements
    first = sites[0].industry
    for year in range(101, 112):
        for site in sites:
            shop = site.industry
            shop.produce(0.2, 0.15, 0.55, 0.8, site.region, 1, year)
            shop.open_district(1, 1, 0.2, 0.1, 0.79)
        for a, b in zip(sites[::2], sites[1::2], strict=True):
            PlanetsIndustry.operate_district_link(a.industry, b.industry)
        if year == 111:
            # Enough energy for today's message, but insufficient spare generation.
            first.regional_port.generation = 0.0005
        food = first.food_inventory
        power = first.power_consumed
        ready = culture.prepare_grid_reserves(year, sites)
        if year == 111:
            assert ready == {1: 1, 2: 1}
            assert not sites[1].planetary_link_ready
            assert sites[0].planetary_readiness == 0
            assert sites[1].planetary_readiness == 1
            assert first.food_inventory == food
            assert first.power_consumed == power
        else:
            assert ready == ({} if year < 110 else {1: 2, 2: 1})
            assert sites[0].planetary_readiness == pytest.approx((year - 100) / 10)
            assert food - first.food_inventory == pytest.approx(0.00005)
            assert first.power_consumed - power == pytest.approx(0.00005)

    assert sites[1].industry.spend_grid_parts(0.007) == pytest.approx(0.003)
    assert sites[1].industry.spend_grid_parts(0.007) == 0.007


def _network(regions, *, foreign_pair=False):
    web = SimpleNamespace(year=100, bands=2, sectors=48)
    web.neighbors = [neighbors(web, i) for i in range(96)]
    culture = PlanetsSocieties(96, web)
    for i, region in enumerate(regions):
        name = "B" if foreign_pair and i >= 4 else "A"
        site = culture.add(region, region, 1, "Mammals", survey_name=name)
        site.local_level = 3
        site.stock = 1
        _open_workshop(site, 9)
        culture.report(100, site, 9, "Commissioned terminal")
    for year in range(101, 111):
        for site in culture.sites:
            shop = site.industry
            shop.produce(0.2, 0.15, 0.55, 0.8, site.region, 1, year)
            shop.open_district(1, 1, 0.2, 0.1, 0.79)
        for a, b in zip(culture.sites[::2], culture.sites[1::2], strict=True):
            PlanetsIndustry.operate_district_link(a.industry, b.industry)
        culture.prepare_grid_reserves(year, culture.sites)
    assert all(site.planetary_link_ready for site in culture.sites)
    return culture


def test_reach_wraps_longitude_and_is_lost_when_the_middle_link_fails():
    # Six sites around the seam in a 2 by 3 block span only three steps.
    dense = _network([47, 95, 0, 48, 1, 49])
    assert all((s.coordinated_links, s.coordinated_reach) == (3, 3) for s in dense.sites)
    assert not any(dense._has_coordination(s) for s in dense.sites)
    foreign = _network([46, 47, 0, 1, 2, 3], foreign_pair=True)
    assert [s.coordinated_links for s in foreign.sites] == [2, 2, 2, 2, 1, 1]
    culture = _network([46, 47, 0, 1, 2, 3])
    for site in culture.sites:
        assert culture._has_coordination(site)
        assert (site.coordinated_links, site.coordinated_reach) == (3, 4)
        culture.report(110, site, 10, "Coordinated")
    culture.report(111, culture.sites[2], 8, "Power lost")
    culture.resolve_grid_losses(111)
    assert [s.coordinated_links for s in culture.sites] == [1, 1, 0, 0, 1, 1]
    assert [s.current_level for s in culture.sites] == [9, 9, 8, 9, 9, 9]
    assert culture.peak_level == 10 and culture.current_level == 9
    assert culture.required_reach(128) == 11 and culture.required_reach(8) == 3
