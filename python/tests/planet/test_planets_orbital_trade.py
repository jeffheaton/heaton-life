"""The same six districts and operating costs as PlanetsOrbitalTradeTests."""

from types import SimpleNamespace

import pytest

from heaton_life.planet.physics import neighbors
from heaton_life.planet.simulator.industry import PlanetsIndustry
from heaton_life.planet.simulator.orbital_trade import supply_remote_contacts
from heaton_life.planet.simulator.societies import PlanetsSocieties
from heaton_life.planet.simulator.survey import _open_workshop


def _convoy():
    web = SimpleNamespace(year=100, bands=2, sectors=48)
    web.neighbors = [neighbors(web, i) for i in range(96)]
    culture = web.societies = PlanetsSocieties(96, web)
    for region in range(6):
        site = culture.add(region, region, 1, "Birds", survey_name="A")
        site.local_level = 3
        site.stock = 1
        site.trained_helpers = 0.15
        site.household_food = 1
        _open_workshop(site, 9)
        culture.report(100, site, 9, "Survey")
    shops = [s.industry for s in culture.sites]
    for a, b in zip(shops[::2], shops[1::2], strict=True):
        PlanetsIndustry.operate_district_link(a, b)
    culture.spaceflight.refresh(100, culture.sites, culture.sites, survey=True)
    web.year = 101
    # Clear a district pair. Every supplier except the farthest holds only
    # the contacts needed for its own next exchange.
    for shop in shops[:2]:
        shop.clear_recovery_readings()
    for shop in shops[2:5]:
        shop.regional_port.contacts = 0.0002
    shops[0].regional_port.contacts = 0
    return web, shops


def test_five_edge_contact_order_restarts_a_real_exchange():
    web, shops = _convoy()
    culture = web.societies
    buyer, seller = shops[0], shops[5]
    with seller._recovery_crew(culture.sites[5]):
        supply_remote_contacts(web, culture.sites)
    (receipt,) = culture.spaceflight.benefits
    assert (receipt.kind, receipt.from_region, receipt.to_region) == ("parts", 5, 0)
    assert buyer.last_packet_peer == 1 and buyer.packets_received == 1
    assert shops[1].last_packet_peer == 0
    assert buyer.regional_port.supplied_contacts == pytest.approx(0.0002)
    assert buyer.regional_port.contacts == 0
    assert seller.regional_port.contacts_exported == pytest.approx(0.0002)
    assert seller.regional_port.contacts == pytest.approx(0.0026)
    assert shops[2].regional_port.contacts == pytest.approx(0.0002)
    assert buyer.ore_inventory == pytest.approx(0.4998)
    assert seller.ore_inventory == pytest.approx(0.5002)
    # One handling shift and ten freight legs cover delivery and return payment.
    assert 1 - culture.sites[5].household_food == pytest.approx(0.25 * 0.0002 * 11)


@pytest.mark.parametrize("cut", ["route", "fleet", "food"])
def test_no_shipment_without_ground_route_relay_and_paid_crew(cut):
    web, shops = _convoy()
    culture = web.societies
    if cut == "route":
        shops[3].trip_storm_grid(9, 0.01, web.year)
    elif cut == "fleet":
        culture.spaceflight.age(140)
    else:
        culture.sites[5].household_food = 0
    with shops[5]._recovery_crew(culture.sites[5]):
        supply_remote_contacts(web, culture.sites)
    assert not culture.spaceflight.benefits
    assert shops[0].packets_received == 0
    assert shops[5].regional_port.contacts_exported == 0


def test_grid_dispatch_bills_a_live_station_without_switching_the_recipient_on():
    web, shops = _convoy()
    target = shops[0]
    target.trip_storm_grid(9, 0.01, web.year)
    donor = web.societies.sites[5]
    donor.trained_helpers = 0.0106
    with donor.industry._recovery_crew(donor):
        assert donor.industry.send_grid_crew(target, 5)
        assert not donor.industry.send_grid_crew(target, 5)
    # Freight caps one trained shift at .005 / 5. Only the regular check restores power.
    assert target.grid_repair_work == pytest.approx(0.009)
    assert target.power_consumed == 0
    assert donor.industry.ore_inventory == pytest.approx(0.5 - 0.25 * 0.001)
    assert 1 - donor.household_food == pytest.approx(0.25 * (0.005 + 0.001))
