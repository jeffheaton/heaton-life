"""Planets workshop checkpoints shared with the .NET industrial trials."""

import numpy as np
import pytest

from heaton_life.planet.simulator.crafts import (
    ElectricalPart,
    PlanetsPrecisionChallenge,
    PlanetsWorkshopSchool,
)
from heaton_life.planet.simulator.industry import PlanetsIndustry, PlanetsWorkshopCrew
from heaton_life.planet.simulator.societies import PlanetsSettlement
from heaton_life.planet.simulator.survey import _open_workshop


def test_surveyed_terminal_repairs_and_retraining_do_not_repeat_clock_milestones() -> None:
    town = PlanetsSettlement(0, 0, 1, "Mammals", None)
    town.stock = 1.0
    shop = town.industry
    shop._message_shift_year = 100
    _open_workshop(town, 9)
    port = shop.regional_port
    assert port is not None
    assert port.first_terminal_year == port.first_operator_year == 100
    port.technicians = port.mounted = 0.0
    shop.record_terminal_progress(101)
    port.mounted, port.technicians = 0.003, 0.001
    shop.record_terminal_progress(102)
    assert port.first_terminal_year == port.first_operator_year == 100
    assert not port.operating


def run_workshops(
    food: PlanetsIndustry,
    ore: PlanetsIndustry,
    tick: int,
    food_surplus: float = 0.16,
    ore_power: float = 0.60,
) -> None:
    crew = PlanetsWorkshopCrew(1.5, 0.80, 0.79, 0.22, 0.02, True)
    year = (tick + 1) * 1_000_000
    lean = 6 <= tick % 16 < 13
    for shop in (food, ore):
        shop.learned_inquiry_share = 0.025
        shop.cohort_biomass = 0.0001
    food.produce(
        0.20,
        food_surplus,
        0.06 if lean else 0.55,
        0.80,
        12,
        1,
        year,
        crew=crew,
        material_grade=0.55,
    )
    ore.produce(
        0.36, 0.06 if lean else 0.55, 0.75, ore_power, 13, 1.5, year, crew=crew, material_grade=0.30
    )


def test_recycling_retains_absolute_scrap_and_pays_workers_before_crediting_conductor() -> None:
    town = PlanetsSettlement(0, 0, 1, "Mammals", None)
    town.stock = 1.5
    shop = town.industry
    _open_workshop(town, 9)
    metal = shop.configure_metalworking(0.09)

    # Surveyed capacity is 0.2 generators, 0.02 circuits and 0.02 computers.
    shop.idle()
    scrap = 0.15 * 1.5 * (0.12 * 0.2 + 0.16 * 0.04)
    shop.work_minerals(1, 0, False, 0, 0)
    assert metal.scrap_metal == pytest.approx(scrap, abs=1e-14)
    assert metal.recycled_metal == metal.conductor_mass == 0

    # Doubling the population cannot double recoverable wire. Labor is scarce.
    shop.produce(0.005, 0, 0, 0, 0, 3, 2)
    scrap += 0.15 * 1.5 * (0.12 * 0.2 * 0.88 + 0.16 * 0.04 * 0.84)
    assert metal.scrap_metal == pytest.approx(scrap, abs=1e-14)
    shop.electrical_capacity(ElectricalPart.GENERATOR, 0.02, 0.1)
    order = shop.unfilled_conductor_order
    work, food = shop.available_fitting_labor, shop.food_inventory
    processed = 0.25 * work / 0.8 * 3
    assert processed < scrap and 0.5 * processed < order
    shop.work_minerals(2, 0, False, 0, 0)
    assert shop.available_fitting_labor == pytest.approx(0.75 * work, abs=1e-14)
    assert shop.food_inventory == pytest.approx(food - 0.25 * 0.25 * work, abs=1e-14)
    assert metal.scrap_metal == pytest.approx(scrap - processed, abs=1e-14)
    assert metal.recycled_metal == pytest.approx(0.5 * processed, abs=1e-14)
    assert shop.unfilled_conductor_order == pytest.approx(order - 0.5 * processed, abs=1e-14)

    shop.produce(0.2, 0.3, 0, 0, 0, 1.5, 3)
    scrap += 0.15 * 1.5 * (0.12 * 0.2 * 0.88 * 0.88 + 0.16 * 0.04 * 0.84 * 0.84)
    shop.work_minerals(3, 0, False, 0, 0)
    assert metal.scrap_metal == 0
    assert metal.recycled_metal == pytest.approx(0.5 * scrap, abs=1e-14)
    assert metal.recycled_metal == metal.conductor_mass
    assert metal.native_metal_recovered == metal.smelted_metal == 0


def test_only_local_regulator_contacts_retire_with_the_next_shift() -> None:
    food, ore = PlanetsIndustry(), PlanetsIndustry()
    for shop in (food, ore):
        shop.configure_metalworking(0).conductor_mass = 10
    for tick in range(66):
        run_workshops(food, ore, tick)
        PlanetsIndustry.exchange(food, ore)
        food.finish()
        ore.finish()
    assert ore.maintenance is not None and ore.maintenance.parts_dispatched > 0
    bench = ore.precision
    assert bench is not None and bench.parts_accepted > bench.parts_required
    metal = ore.metalworking
    assert metal is not None
    faces = 0.15 * bench.parts_required * 1.5
    assert metal.regulator_metal == pytest.approx(faces, abs=1e-14)

    # Switch off the shop. The retired hardware and local faces enter scrap once.
    def windings_and_traces() -> float:
        return 0.15 * 1.5 * (0.12 * ore._generator + 0.16 * (ore._circuits + ore._computer))

    scrap = metal.scrap_metal + windings_and_traces() + faces
    ore.idle()
    assert metal.regulator_metal == 0
    assert metal.scrap_metal == pytest.approx(scrap, abs=1e-14)
    scrap += windings_and_traces()
    ore.idle()
    assert metal.scrap_metal == pytest.approx(scrap, abs=1e-14)
    assert metal.recycled_metal == 0


@pytest.mark.parametrize(
    "power,wire,level,computing",
    [
        (0.001, True, 6, False),
        (0.01, True, 7, False),
        (0.03, True, 8, False),
        (0.05, True, 8, True),
        (0.13, True, 9, True),
        (0.23, True, 9, True),
        (0.60, False, 7, False),
    ],
)
def test_operating_equipment_gets_power_before_expansion(
    power: float, wire: bool, level: int, computing: bool
) -> None:
    food, ore = PlanetsIndustry(), PlanetsIndustry()
    for shop in (food, ore):
        shop.configure_metalworking(0).conductor_mass = 10
    for tick in range(65):
        run_workshops(food, ore, tick)
        PlanetsIndustry.exchange(food, ore)
        food.finish()
        ore.finish()

    # Only this shift's energy input changes. A second control removes
    # conductive metal to check that reserving power cannot replace a part.
    assert ore.computer_operations > 0
    if not wire:
        assert ore.metalworking is not None
        ore.metalworking.conductor_mass = 0
    run_workshops(food, ore, 65, ore_power=power)
    crew = ore.maintenance
    assert crew is not None
    assert (ore.machine_output > 0.0001) == (level >= 7)
    assert (ore.electronic_readings > 0) == (level >= 8)
    assert (ore.computer_operations > 0) == computing
    if power <= 0.13:
        assert crew.machining_power <= 0.5 * ore.power_generated + 1e-14
    if level >= 7:
        assert crew.parts_installed > 0
        assert ore.power_consumed >= crew.machining_power + 0.32 * ore.machine_output - 1e-14
    if not wire:
        assert ore.precision is not None and ore.precision.parts_accepted == 0
    if level == 9:
        assert (
            ore.precision is not None
            and ore.precision.parts_accepted >= ore.precision.parts_required
        )
        assert ore.available_power >= crew.network_power_required
    assert ore.packets_received == 0
    before = ore.power_consumed
    PlanetsIndustry.exchange(food, ore)
    assert ore.finish() == level
    if computing and level == 8:
        assert crew.network_shortage == "power"
    assert (ore.packets_received > 0 and food.packets_received > 0) == (level == 9)
    expected = crew.network_power_required if level == 9 else 0
    assert ore.power_consumed - before == pytest.approx(expected, abs=1e-14)
    assert 0 <= ore.power_consumed <= ore.power_generated + 1e-14


def test_paid_class_requires_new_measurements_and_enough_teachers() -> None:
    school = PlanetsWorkshopSchool()
    crew = PlanetsWorkshopCrew(1.5, 0.80, 0.79, 0.22, 0.02, True)
    shop = PlanetsIndustry()

    def fund(year: int, population: float = 1, work: float = 0.2) -> None:
        shop.produce(work, 0.15, 0.55, 0.80, 12, population, year, crew=crew)
        shop.test_load = 0.35 if year % 2 == 0 else 0.70

    fund(1)
    food, ore = shop.food_inventory, shop.ore_inventory
    for helpers, apprentices, tools in [(0.22, 0, True), (0.02, 0.02, True), (0.22, 0.02, False)]:
        missing = PlanetsWorkshopCrew(1.5, 0.80, 0.79, helpers, apprentices, tools)
        assert school.train_researchers(shop, missing, 1, 0.003) == 0
    assert school.classes_funded == 0
    assert school.train_researchers(shop, crew, 1, 0.003) == 0
    assert food - shop.food_inventory == pytest.approx(0.003 / 0.79 * 0.25)
    assert ore - shop.ore_inventory == pytest.approx(0.0003)
    assert school.train_researchers(shop, crew, 1, 0.003) == 0
    assert school.classes_funded == 1
    fund(2, work=0)
    assert school.train_researchers(shop, crew, 2, 0.003) == 0
    fund(3)
    assert school.train_researchers(shop, crew, 3, 0.003) == 0
    fund(4, population=2)
    assert school.train_researchers(shop, crew, 4, 0.003) == pytest.approx(0.0015)
    assert school.first_graduation_year == 4
    school.close()
    fund(5, population=2)
    assert school.train_researchers(shop, crew, 5, 0.003) == 0
    assert school.classes_graduated == 1


def test_sample_needs_unreserved_freight_and_raw_material_needs_its_own_assay() -> None:
    a, b = PlanetsIndustry(), PlanetsIndustry()
    for shop in (a, b):
        shop.configure_metalworking(0).conductor_mass = 10

    def trade():
        PlanetsIndustry.exchange(a, b)
        a.finish()
        b.finish()

    for tick in range(44):
        run_workshops(a, b, tick)
        trade()
    run_workshops(a, b, 44)
    school = a.school
    assert school is not None and school.lessons == 1
    quarry = PlanetsIndustry()
    year = 45_000_000
    quarry.produce(0.0006, 0.11, 0.67, 0.1, 9, 1, year)
    food, ore = quarry.food_inventory, quarry.ore_inventory

    # The receiver cannot barter. The sender has freight for just one unbooked edge.
    PlanetsIndustry.exchange_cargo(quarry, a, 2, 0, 1)
    PlanetsIndustry.exchange_cargo(quarry, a, 1, 1, 1)
    assert school.samples_received == 0
    assert (quarry.food_inventory, quarry.ore_inventory) == (food, ore)
    PlanetsIndustry.exchange_cargo(quarry, a, 1, 0, 1)
    assert food - quarry.food_inventory == pytest.approx(0.00003)
    assert ore - quarry.ore_inventory == pytest.approx(0.00006)
    assert quarry.physical_trades == a.recorded_trades == 0
    assert school.first_sample_year == year
    assert school.records_received == 0

    trade()
    assert school.samples_received == 1
    assert b.school is not None and b.school.records_received == 1
    run_workshops(a, b, 45)
    trade()
    assert school.lessons == 2
    assert school.imported_assays == 1 and school.remote_tests == 0
    assert b.school.imported_assays == 0 and b.school.remote_tests == 1
    run_workshops(a, b, 46)
    trade()
    assert school.remote_tests == 1 and school.accepted_joints == 0


def test_paid_contact_order_preserves_equipment_contract_and_operator_meals() -> None:
    hub, partner = PlanetsIndustry(), PlanetsIndustry()
    for shop in (hub, partner):
        shop.configure_metalworking(0).conductor_mass = 10
    for tick in range(54):
        run_workshops(hub, partner, tick)
        hub.open_district(1, 1, 0.2, 0.1, 0.79)
        if tick < 53:
            PlanetsIndustry.exchange(hub, partner)
            hub.finish()
            partner.finish()
    assert hub.has_port_stock
    town = PlanetsSettlement(0, 0, 1, "Mammals", None)
    town.stock = 1
    buyer = town.industry
    buyer._message_shift_year = 100
    _open_workshop(town, 9)
    port = buyer.regional_port
    assert port is not None
    port.contacts = 0
    PlanetsIndustry.send_replacement_order(hub, buyer)
    assert port.contacts == 0
    hold = buyer._terminal_reservation(0.0002)
    assert hold is not None
    ore, food = hub.ore_inventory, hub.food_inventory
    with buyer._reserve_terminal_shift(*hold):
        assert buyer.available_fitting_labor == pytest.approx(0.2 - 0.00055)
        PlanetsIndustry.send_replacement_order(hub, buyer, service_target=0.0002)
    assert port.contacts == port.supplied_contacts == pytest.approx(0.0002)
    assert port.supplier == 0
    assert hub.ore_inventory - ore == pytest.approx(0.0002)
    assert 0.5 - buyer.ore_inventory == pytest.approx(0.0002)
    assert food - hub.food_inventory == pytest.approx(0.00005)
    assert 1 - buyer.food_inventory == pytest.approx(0.00005)
    assert buyer.available_fitting_labor == pytest.approx(0.2 - 0.0002)
    assert buyer.packets_received == 0


def test_offline_route_can_retry_but_cannot_claim_a_fresh_packet() -> None:
    sites = [PlanetsSettlement(i, i, 1, "Mammals", None) for i in (0, 1)]
    for town in sites:
        town.stock = 1
        town.industry._message_shift_year = 100
        _open_workshop(town, 9)
    a, b = (town.industry for town in sites)
    PlanetsIndustry.operate_district_link(a, b)
    assert a.port_operating and a.last_packet_peer == 1
    for shop in (a, b):
        shop.idle()
        shop.open_district(1, 1, 0.2, 0.1, 0.79)
    PlanetsIndustry.operate_district_link(a, b)
    assert a.district_service_peer(104) == 1 and b.district_service_peer(104) == 0
    assert a.district_service_peer(105) == -1
    assert not a.port_operating and a.packets_received == 0
    assert a.last_packet_peer == -1 and a._last_exchange_year == 100
    assert a._terminal_reservation(0.0002) is None


def test_leaner_port_cannot_pay_for_a_network_with_insufficient_spares() -> None:
    a, b = PlanetsIndustry(), PlanetsIndustry()
    for shop in (a, b):
        shop.configure_metalworking(0).conductor_mass = 10
    for tick in range(70):
        run_workshops(a, b, tick, food_surplus=0.15)
        PlanetsIndustry.exchange(a, b)
        assert a.finish() < 9 and b.finish() < 9
    assert a.computer_operations > 0 and b.computer_operations > 0
    assert a.maintenance is not None and a.maintenance.network_shortage == "spare parts"
    assert a.packets_received == b.packets_received == 0


def test_working_network_opens_and_loses_service_on_the_same_shifts_as_dotnet() -> None:
    food = PlanetsIndustry()
    ore = PlanetsIndustry()
    for shop in (food, ore):
        shop.configure_metalworking(0).conductor_mass = 10
    checkpoints: dict[int, tuple[int, int, int, int]] = {}
    first_packet = None
    for tick in range(179):
        run_workshops(food, ore, tick)
        PlanetsIndustry.exchange(food, ore)
        levels = (food.finish(), ore.finish())
        if first_packet is None and food.packets_received:
            first_packet = tick
            assert food.last_packet_value == ore.sent_packet_value
            assert ore.last_packet_value == food.sent_packet_value
        if tick in (0, 64, 65, 67, 68, 75, 150, 177, 178):
            checkpoints[tick] = (*levels, food.packets_received, ore.packets_received)
    assert first_packet == 65
    assert checkpoints == {
        0: (3, 3, 0, 0),
        64: (8, 8, 0, 0),
        65: (9, 9, 1, 1),
        67: (9, 9, 1, 1),
        68: (8, 8, 0, 0),
        75: (6, 8, 0, 0),
        150: (5, 8, 0, 0),
        177: (8, 8, 0, 0),
        178: (8, 8, 0, 0),
    }


@pytest.mark.parametrize("depth,oxidant,can_fire", [(0, 1, True), (0, 0, False), (0.5, 1, False)])
def test_firing_and_smelting_require_local_heat_and_air(
    depth: float, oxidant: float, can_fire: bool
) -> None:
    food, ore = PlanetsIndustry(), PlanetsIndustry()
    metal = food.configure_metalworking(depth)
    ore.configure_metalworking(0.1)
    vein = 0.0001
    for tick in range(300):
        year = (tick + 1) * 1_000_000
        run_workshops(food, ore, tick)
        _, vein = food.work_minerals(year, oxidant, depth == 0, 0.01, vein)
        PlanetsIndustry.exchange(food, ore)
        PlanetsIndustry.quote_shore_materials(food, ore, year)
        food.finish()
        ore.finish()
    assert metal.native_metal_recovered + vein == pytest.approx(0.0001, abs=1e-15)
    assert metal.smelted_metal == pytest.approx(0.04508898330849687 if can_fire else 0)
    assert metal.fired_ceramic == pytest.approx(0.02130970268696241 if can_fire else 0)
    orders = food.electrical_materials
    assert orders is not None
    supply = (
        metal.native_metal_recovered
        + metal.smelted_metal
        + metal.recycled_metal
        + orders.conductor_bought
    )
    used = (
        orders.generator_conductor_mass
        + orders.circuit_conductor_mass
        + orders.contact_conductor_mass
        + orders.rack_conductor_mass
        + orders.conductor_sold
        + metal.conductor_mass
    )
    assert supply == pytest.approx(used, abs=1e-14)


def test_material_response_from_an_ecology_array_can_guide_a_fitted_replacement() -> None:
    width = np.float64(0.76)
    original = PlanetsPrecisionChallenge.run(0.08, 0.77, 0.49, 2, 0.52, width, 0.979)
    successor = PlanetsPrecisionChallenge.run(0.08, 0.77, 0.49, 4, 0.52, width, 0.979)
    assert original.parts_accepted == 0
    assert successor.parts_accepted >= successor.parts_required > 0
