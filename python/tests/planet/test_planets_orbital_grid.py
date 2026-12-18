"""A relay connects ready crews, with the same requirements as the .NET port."""

from types import SimpleNamespace

import pytest

from heaton_life.planet.physics import neighbors
from heaton_life.planet.simulator.industry import PlanetsIndustry
from heaton_life.planet.simulator.societies import PlanetsSocieties
from heaton_life.planet.simulator.survey import _open_workshop


def _shift(culture, year):
    for site in culture.sites:
        shop = site.industry
        shop.produce(0.2, 0.15, 0.55, 0.8, site.region, 1, year)
        shop.open_district(1, 1, 0.2, 0.1, 0.79)
    for a, b in zip(culture.sites[::2], culture.sites[1::2], strict=True):
        PlanetsIndustry.operate_district_link(a.industry, b.industry)
    culture.prepare_grid_reserves(year, culture.sites)


def _network(regions, *, relay=True, foreign=False):
    web = SimpleNamespace(year=100, bands=2, sectors=48)
    web.neighbors = [neighbors(web, i) for i in range(96)]
    culture = PlanetsSocieties(96, web)
    for region in regions:
        site = culture.add(
            region, region, 1, "Birds", survey_name="B" if foreign and region >= 20 else "A"
        )
        site.local_level = 3
        site.stock = 1
        site.trained_helpers = 0.15
        _open_workshop(site, 9)
        culture.report(100, site, 9, "Survey")
    for year in range(101, 111):
        _shift(culture, year)
        if relay and year == 101:
            culture.spaceflight.refresh(year, culture.sites, culture.sites, survey=True)
        if year < 110:
            assert not any(culture._has_coordination(s) for s in culture.sites)
    return culture


def test_paid_pairs_can_share_plans_across_gaps_until_the_fleet_retires():
    islands = [0, 1, 10, 11, 20, 21]
    local = _network(islands, relay=False)
    orbital = _network(islands)
    for a, b in zip(local.sites, orbital.sites, strict=True):
        assert (a.coordinated_links, a.coordinated_reach) == (1, 1)
        assert (b.coordinated_links, b.coordinated_reach) == (3, 4)
        assert orbital._has_coordination(b)
        assert a.industry._grid_parts == b.industry._grid_parts
    assert not local.spaceflight.benefits
    (plan,) = orbital.spaceflight.benefits
    assert (
        plan.kind,
        plan.count,
        plan.first_year,
        plan.first_from,
        plan.first_to,
        plan.to_region,
    ) == ("grid", 2, 110, 0, 10, 20)
    orbital.spaceflight.age(140)
    assert not orbital.spaceflight.has_service(1)
    _shift(orbital, 140)
    assert orbital.spaceflight.benefits == (plan,)
    assert all((s.coordinated_links, s.coordinated_reach) == (1, 1) for s in orbital.sites)


def test_a_relay_cannot_supply_a_third_pair_reach_or_foreign_crews():
    islands = _network([0, 1, 10, 11, 20, 21])
    for site in islands.sites:
        islands.report(110, site, 10, "Joint plan")
    islands.report(111, islands.sites[0], 8, "Power loss")
    islands.resolve_grid_losses(111)
    assert [s.coordinated_links for s in islands.sites] == [0, 0, 2, 2, 2, 2]
    assert [s.current_level for s in islands.sites] == [8, 9, 9, 9, 9, 9]

    dense = _network([47, 95, 0, 48, 1, 49])
    assert not any(dense._has_coordination(s) for s in dense.sites)
    foreign = _network([0, 1, 10, 11, 20, 21], foreign=True)
    assert [s.coordinated_links for s in foreign.sites] == [2, 2, 2, 2, 1, 1]


@pytest.mark.parametrize("year", [111, 140])
def test_foreign_outages_cannot_reopen_a_domestic_plan(year):
    # The relay is operating in year 111 and expired in 140. In either case
    # only the government that lost a pair should be reviewing the agreement.
    culture = _network([0, 1, 5, 6, 10, 11, 20, 21], foreign=True)
    sites = culture.sites
    for site in sites[:6]:
        culture.report(110, site, 10, "Joint plan")
    (initial,) = culture.spaceflight.benefits
    assert (initial.civilization_id, initial.count, initial.year) == (1, 2, 110)

    culture.report(year, sites[6], 8, "Foreign outage")
    culture.resolve_grid_losses(year)
    assert culture.spaceflight.benefits == (initial,)
    for site in sites[:6]:
        assert (site.current_level, site.coordinated_links, site.coordinated_reach) == (10, 3, 4)
    assert all(s.coordinated_links == 0 for s in sites[6:])
    assert culture.current_level == 10

    culture.report(year + 1, sites[0], 8, "Domestic outage")
    culture.resolve_grid_losses(year + 1)
    assert culture.current_level == 9
    assert culture.spaceflight.benefits[0].count == (3 if year == 111 else 2)
