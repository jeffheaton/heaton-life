"""Satellite warnings accelerate domestic food relief but still require physical cargo."""

import pytest

from heaton_life.planet import PlanetsSession


def _chain(*, storm=False):
    session = PlanetsSession.create("earth-modern", 58104)
    if storm:
        session.trigger_disaster("solar_storm", setting=2)
    culture = session.world.food_web.societies
    sites = {s.region: s for s in culture.sites}
    for s in sites.values():
        if s.region not in (5409, 5537, 5538, 5665):
            s.current_level = 3  # Isolate the two branches sharing relay 5537.
        s.household_food = 0.58  # No incidental donors or shortages.
    sites[5409].household_food = 0.95
    sites[5665].household_food = 0.10
    return session, culture, sites, session.opening_year + 1


def test_first_check_release_is_a_single_real_shipment():
    session, culture, sites, year = _chain()
    assert culture.dispatch_food_relief(year)
    assert not culture.dispatch_food_relief(year)
    (receipt,) = culture.distant_food_relief
    assert receipt.route == (5409, 5537, 5665)
    assert receipt.first_need_year == receipt.first_delivery_year == year
    assert receipt.food_sent == pytest.approx(
        (0.95 - sites[5409].household_food) * sites[5409].stock, abs=1e-15
    )
    assert receipt.food_sent == pytest.approx(
        (sites[5665].household_food - 0.10) * sites[5665].stock, abs=1e-15
    )
    assert receipt.source_after >= 0.60 and not receipt.ration_met
    culture.dispatch_food_relief(year + 1)
    (use,) = session.satellite_benefits
    assert (use.kind, use.count, use.year, use.from_region, use.to_region) == (
        "food",
        1,
        year,
        5409,
        5665,
    )


@pytest.mark.parametrize("missing", ["service", "electronics", "power", "surplus", "route"])
def test_no_credit_when_an_early_request_cannot_deliver(missing):
    session, culture, sites, year = _chain(storm=missing == "service")
    assert culture.spaceflight.has_service(sites[5665].civilization_id) == (missing != "service")
    if missing == "electronics":
        sites[5409].industry.clear_recovery_readings()
    if missing == "power":
        sites[5665].industry.supply_emergency_lighting(sites[5665], 0, 0)
    if missing == "surplus":
        sites[5409].household_food = 0.60
    if missing == "route":
        sites[5537].current_level = 3
    culture.dispatch_food_relief(year)
    assert not culture.distant_food_relief
    sites[5409].household_food = 0.95
    sites[5537].current_level = 5
    culture.dispatch_food_relief(year + 1)
    (receipt,) = culture.distant_food_relief
    assert receipt.first_need_year == year and receipt.first_delivery_year == year + 1
    assert not session.satellite_benefits


def test_new_warning_cannot_displace_older_orders():
    session, culture, sites, year = _chain()
    sites[5665].current_level = 7
    sites[5537].stock *= 0.5  # Its throughput can only serve one.
    culture.dispatch_food_relief(year)
    assert not culture.distant_food_relief
    sites[5538].household_food = 0.10
    culture.dispatch_food_relief(year + 1)
    (receipt,) = culture.distant_food_relief
    assert receipt.route == (5409, 5537, 5665)
    assert not session.satellite_benefits
