"""Planets workshop checkpoints shared with the .NET industrial trials."""

import numpy as np
import pytest

from heaton_life.planet.simulator.crafts import PlanetsPrecisionChallenge
from heaton_life.planet.simulator.industry import PlanetsIndustry, PlanetsWorkshopCrew


def run_workshops(food: PlanetsIndustry, ore: PlanetsIndustry, tick: int) -> None:
    crew = PlanetsWorkshopCrew(1.5, 0.80, 0.79, 0.22, 0.02, True)
    year = (tick + 1) * 1_000_000
    lean = 6 <= tick % 16 < 13
    for shop in (food, ore):
        shop.learned_inquiry_share = 0.025
        shop.cohort_biomass = 0.0001
    food.produce(
        0.20, 0.15, 0.06 if lean else 0.55, 0.80, 12, 1, year, crew=crew, material_grade=0.55
    )
    ore.produce(
        0.36, 0.06 if lean else 0.55, 0.75, 0.60, 13, 1.5, year, crew=crew, material_grade=0.30
    )


def test_working_network_opens_and_loses_service_on_the_same_shifts_as_dotnet() -> None:
    food = PlanetsIndustry()
    ore = PlanetsIndustry()
    for shop in (food, ore):
        shop.configure_metalworking(0).conductor_mass = 10
    checkpoints: dict[int, tuple[int, int, int, int]] = {}
    first_packet = None
    for tick in range(151):
        run_workshops(food, ore, tick)
        PlanetsIndustry.exchange(food, ore)
        levels = (food.finish(), ore.finish())
        if first_packet is None and food.packets_received:
            first_packet = tick
            assert food.last_packet_value == ore.sent_packet_value
            assert ore.last_packet_value == food.sent_packet_value
        if tick in (0, 65, 75, 150):
            checkpoints[tick] = (*levels, food.packets_received, ore.packets_received)
    assert first_packet == 65
    assert checkpoints == {0: (3, 3, 0, 0), 65: (9, 9, 1, 1), 75: (7, 8, 0, 0), 150: (3, 3, 0, 0)}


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
    assert metal.smelted_metal == pytest.approx(0.04577955317353208 if can_fire else 0)
    assert metal.fired_ceramic == pytest.approx(0.010885247744741734 if can_fire else 0)


def test_material_response_from_an_ecology_array_can_guide_a_fitted_replacement() -> None:
    width = np.float64(0.76)
    original = PlanetsPrecisionChallenge.run(0.08, 0.77, 0.49, 2, 0.52, width, 0.979)
    successor = PlanetsPrecisionChallenge.run(0.08, 0.77, 0.49, 4, 0.52, width, 0.979)
    assert original.parts_accepted == 0
    assert successor.parts_accepted >= successor.parts_required > 0
