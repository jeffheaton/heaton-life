import pytest

from heaton_life.planet import Engine, PlanetConfig, dumps_world
from heaton_life.planet.checkpoints import loads_research_world
from heaton_life.planet.engine import PRACTICE_MODEL


def test_archived_carbon_and_foraging_replay_with_the_recorded_rules() -> None:
    config = PlanetConfig(seed=5, bands=4, sectors=8, water_inventory=1.2)
    archive = Engine(config, model=PRACTICE_MODEL, variant="without_foraging")
    archive.advance_to(1_000_000)
    resumed = loads_research_world(dumps_world(archive))
    resumed.advance_to(2_000_000)

    # Recorded on the original 0.12.0 engine before the climate calibration.
    assert resumed.metrics()["atmospheric_co2_ppm"] == pytest.approx(
        311.5965617226917, abs=1e-8, rel=0
    )
    assert resumed.metrics()["weathering_co2_ppm_per_myr"] == pytest.approx(
        407.0728734601254, abs=1e-8, rel=0
    )
    current = Engine(config, variant="without_foraging")
    current.advance_to(2_000_000)
    assert current.metrics()["atmospheric_co2_ppm"] != resumed.metrics()["atmospheric_co2_ppm"]
