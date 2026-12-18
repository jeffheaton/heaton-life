"""Shallow workshops send paid crews to an adjacent dry patch for seals and smelting."""

import pytest

from heaton_life.planet import PlanetConfig, PlanetsSession, RegionalOpening
from heaton_life.planet.simulator.crafts import ElectricalPart
from heaton_life.planet.simulator.survey import _open_workshop


def _shelf(*, order=True):
    config = PlanetConfig(
        seed=7,
        bands=2,
        sectors=4,
        water_inventory=0.0125,
        opening=RegionalOpening(4_001_000_000, [0.0] + [0.5] * 7),
    )
    web = PlanetsSession.create(config, 7).world.food_web
    town = web.societies.add(0, 0, 1, "Hunters")
    town.stock = 2 * web.founder_stock
    _open_workshop(town, 6)
    workshop = town.industry
    kiln = workshop.configure_metalworking(web.depth_at(0))
    # A rich land deposit cannot supply the town with native metal.
    web.native_metal_remaining = [0.0] + [web.founder_stock] * 7
    plants = web.shore.plants.population
    for region in (1, 3):
        plants.stock[region] = 1.2 * web.founder_stock
        plants.local_growth[region] = 0.5 * web.founder_stock
        plants.established[region] = True
    if order:
        assert workshop.electrical_capacity(ElectricalPart.SEAL_REPAIR, 0.05, 0.1) == 0
        assert workshop.unfilled_insulator_order > 0 and workshop.unfilled_conductor_order == 0
    return web, town, kiln, plants


def test_shore_batch_pays_for_lining_fuel_and_return_cargo_before_filling_the_order():
    web, town, kiln, plants = _shelf()
    shop = town.industry
    order = shop.unfilled_insulator_order
    lining = order / 0.4
    stock, growth = plants.stock[1], plants.local_growth[1]
    web.work_local_minerals(town, 1)
    # Region 3 comes first in the neighbor list, but 1 wins the tie.
    assert kiln.shore_region == kiln.shore_origin == 1
    assert kiln.first_firing_year is None and kiln.insulator_mass == 0
    assert kiln.hearth_capacity == kiln.shore_freight_used == lining
    assert kiln.green_fuel == pytest.approx(2.62 * lining / 0.65, abs=1e-15)
    assert stock - plants.stock[1] == pytest.approx(kiln.green_fuel, abs=1e-15)
    assert growth - plants.local_growth[1] == pytest.approx(kiln.green_fuel, abs=1e-15)
    assert plants.stock[3] == stock
    work = (1.2 * lining + 0.4 * kiln.green_fuel) / town.stock
    assert shop.available_fitting_labor == pytest.approx(0.2 - work)
    assert shop.food_inventory == pytest.approx(1 - 0.25 * work)
    assert shop.ore_inventory == pytest.approx(0.5 - lining / town.stock)

    web.year += 1_000_000
    web.work_local_minerals(town, 1)
    # The opening hearth has worn down. Today's new lining cannot fire yet.
    assert kiln.first_firing_year == web.year
    assert kiln.shore_region == 1 and plants.stock[3] == stock
    assert kiln.insulator_mass == pytest.approx(0.96 * order, abs=1e-15)
    assert shop.unfilled_insulator_order == pytest.approx(0.04 * order, abs=1e-15)
    assert kiln.fuel_burned == pytest.approx(2.62 * 0.96 * lining, abs=1e-15)
    assert kiln.shore_freight_used == pytest.approx((1.04 + 1.4 * 0.96) * lining, abs=1e-15)

    web.year += 1_000_000
    web.work_local_minerals(town, 1)
    assert shop.unfilled_insulator_order == 0
    assert kiln.fired_ceramic == kiln.insulator_mass == pytest.approx(order, abs=1e-15)
    assert kiln.shore_freight_used == pytest.approx((1.04 + 1.4) * lining, abs=1e-15)
    assert shop._freight == pytest.approx(0.1 - kiln.shore_freight_used / town.stock)
    assert kiln.smelted_metal == kiln.native_metal_recovered == kiln.conductor_mass == 0
    assert len(web.societies.settlements) == 1

    # Speculative turnover cannot commission another batch. The kiln still ages.
    capacity, gathered, freight = kiln.hearth_capacity, kiln.fuel_gathered, kiln.shore_freight_used
    shop._previous_trade = 0.03
    web.year += 1_000_000
    web.work_local_minerals(town, 1)
    assert kiln.hearth_capacity == pytest.approx(0.96 * capacity, abs=1e-15)
    assert (kiln.fuel_gathered, kiln.shore_freight_used) == (gathered, freight)


@pytest.mark.parametrize("native_share", [0.0, 0.25, 1.0])
def test_shore_smelts_only_the_shortfall_after_working_native_metal(native_share: float) -> None:
    web, town, kiln, _ = _shelf(order=False)
    shop = town.industry
    kiln.insulator_mass = town.stock
    assert shop.electrical_capacity(ElectricalPart.GENERATOR, 0.02, 0.1) == 0
    assert shop.unfilled_insulator_order == 0
    order = shop.unfilled_conductor_order
    web.native_metal_remaining[0] = native = native_share * order
    charge = (order - native) / 0.16

    web.work_local_minerals(town, 1)
    assert web.native_metal_remaining[0] == 0
    assert web.native_metal_remaining[1] == web.founder_stock
    assert kiln.native_metal_recovered == native
    assert shop.unfilled_conductor_order == pytest.approx(order - native, abs=1e-15)
    assert kiln.hearth_capacity == pytest.approx(charge, abs=1e-15)
    assert kiln.first_smelt_year is None and kiln.conductor_mass == native
    assert kiln.fuel_gathered == pytest.approx(2.62 * charge / 0.65, abs=1e-15)

    web.year += 1_000_000
    web.work_local_minerals(town, 1)
    assert kiln.first_smelt_year == (web.year if charge else None)
    assert kiln.fuel_burned == pytest.approx(2.62 * 0.96 * charge, abs=1e-15)
    assert shop.unfilled_conductor_order == pytest.approx(0.04 * (order - native), abs=1e-15)
    web.year += 1_000_000
    web.work_local_minerals(town, 1)
    assert shop.unfilled_conductor_order == pytest.approx(0, abs=1e-15)
    assert kiln.smelted_metal == pytest.approx(order - native, abs=1e-15)
    assert kiln.conductor_mass == pytest.approx(order, abs=1e-15)
    assert kiln.fired_ceramic == 0
    assert kiln.shore_freight_used == pytest.approx((1.04 + 1.16) * charge, abs=1e-15)
    assert shop._freight == pytest.approx(0.1 - kiln.shore_freight_used / town.stock)
    ore = native / 0.10 + 2.04 * charge
    assert shop.ore_inventory == pytest.approx(0.5 - ore / town.stock)
    labor = 0.8 * native / 0.10 + (1.2 * 1.04 + 0.65) * charge + 0.4 * kiln.fuel_gathered
    assert shop.available_fitting_labor == pytest.approx(0.2 - labor / town.stock)
    assert shop.food_inventory == pytest.approx(1 - 0.25 * labor / town.stock)


@pytest.mark.parametrize("clay_share,ore_share", [(0.5, 0.0), (1.0, 0.25)])
def test_limited_shore_freight_returns_seals_before_metal(
    clay_share: float, ore_share: float
) -> None:
    web, town, kiln, _ = _shelf(order=False)
    shop = town.industry
    shop.electrical_capacity(ElectricalPart.GENERATOR, 0.02, 0.1)
    seals, wire = shop.unfilled_insulator_order, shop.unfilled_conductor_order
    web.work_local_minerals(town, 1)
    lining = seals / 0.4 + wire / 0.16
    assert kiln.hearth_capacity == pytest.approx(lining, abs=1e-15)
    haul = 1.4 * clay_share * seals / 0.4 + 1.16 * ore_share * wire / 0.16
    shop._freight = (0.04 * lining + haul) / town.stock
    web.year += 1_000_000
    web.work_local_minerals(town, 1)
    assert shop._freight == pytest.approx(0, abs=1e-15)
    assert kiln.shore_freight_used == pytest.approx(1.04 * lining + haul, abs=1e-15)
    assert kiln.fired_ceramic == pytest.approx(clay_share * seals, abs=1e-15)
    assert kiln.smelted_metal == pytest.approx(ore_share * wire, abs=1e-15)
    assert shop.unfilled_insulator_order == pytest.approx((1 - clay_share) * seals, abs=1e-15)
    assert shop.unfilled_conductor_order == pytest.approx((1 - ore_share) * wire, abs=1e-15)


def test_freight_caps_lining_then_clay_and_returned_sleeves():
    web, town, kiln, _ = _shelf()
    shop = town.industry
    shop._freight = 0.004
    web.work_local_minerals(town, 1)
    assert kiln.hearth_capacity == 0.004 * town.stock
    assert shop._freight == 0
    # A second crew must repair the worn kiln and finish lining before firing.
    web.year += 1_000_000
    extra = shop.unfilled_insulator_order / 0.4 - 0.96 * kiln.hearth_capacity
    shop._freight = extra / town.stock + 0.0014
    web.work_local_minerals(town, 1)
    assert kiln.insulator_mass == pytest.approx(0.0004 * town.stock, abs=1e-15)
    assert shop._freight == pytest.approx(0, abs=1e-15)


@pytest.mark.parametrize("loss", ["crust", "flood"])
def test_replacing_the_shore_discards_its_kiln_and_fuel(loss):
    web, town, kiln, plants = _shelf()
    web.work_local_minerals(town, 1)
    assert kiln.shore_region == 1 and kiln.green_fuel > 0
    if loss == "crust":
        web.crust_sources = [0, 2, 1, 3, 4, 5, 6, 7]
        plants.stock[1] = 2 * web.founder_stock
    else:
        web.elevation[1] = web.waterline
    web.year += 1_000_000
    web.work_local_minerals(town, 1)
    assert (kiln.shore_region, kiln.shore_origin) == ((1, 2) if loss == "crust" else (3, 3))
    assert kiln.shore_freight_used == pytest.approx(2 * kiln.hearth_capacity, abs=1e-15)
    assert kiln.fired_ceramic == kiln.fuel_burned == kiln.seasoned_fuel == 0


def test_only_established_surplus_on_the_best_adjacent_patch_can_feed_the_kiln():
    web, town, kiln, plants = _shelf()
    plants.stock[1] = web.founder_stock
    plants.stock[3] = 1.01 * web.founder_stock
    # Abundant fuel two steps away and an unestablished neighboring patch are ineligible.
    plants.established[2] = True
    for region in (2, 4):
        plants.stock[region] = plants.local_growth[region] = 10 * web.founder_stock
    web.work_local_minerals(town, 1)
    assert kiln.shore_region == 3
    assert kiln.green_fuel == pytest.approx(0.01 * web.founder_stock, abs=1e-15)
    assert plants.stock[3] == web.founder_stock
    # An exhausted but still dry site can use last shift's fuel.
    plants.stock[1] = 2 * web.founder_stock
    web.year += 1_000_000
    web.work_local_minerals(town, 1)
    assert kiln.shore_region == 3 and kiln.fired_ceramic > 0
    assert kiln.green_fuel == 0


@pytest.mark.parametrize("missing", ["order", "shelf", "air", "dry", "light", "freight", "labor"])
def test_shore_work_requires_a_funded_seal_order_and_accessible_dry_land(missing):
    web, town, kiln, plants = _shelf(order=missing != "order")
    shop = town.industry
    if missing == "shelf":
        web.waterline = web.shelf_depth_km + 0.001
        shop.configure_metalworking(web.depth_at(0))
    elif missing == "dry":
        web.last_waterline = web.elevation[1]
    elif missing == "light":
        web.exposed[web.region_band[1]] = 0
    elif missing == "freight":
        shop._freight = 0
    elif missing == "labor":
        shop._labor = 0
    stock = plants.stock.copy()
    web.work_local_minerals(town, 0.15 if missing == "air" else 1)
    assert kiln.hearth_capacity == kiln.shore_freight_used == kiln.fuel_gathered == 0
    assert list(plants.stock) == list(stock)
