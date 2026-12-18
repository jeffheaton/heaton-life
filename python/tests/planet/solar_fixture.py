"""Input for historical Solar Earth vectors, independent of the current catalog."""

import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from heaton_life.planet import PlanetConfig, PlanetsSession, config_from_dict

_DATA = Path(__file__).resolve().parents[3] / "vectors/planets/water-delivery/earth-original.json"


def solar_config(starter: str = "solar-earth") -> PlanetConfig:
    assert starter == "solar-earth"
    return config_from_dict(json.loads(_DATA.read_text(encoding="utf-8")))


def solar_session(
    seed: int, model: str = PlanetsSession.MODEL, *, starter: str = "solar-earth"
) -> PlanetsSession:
    return PlanetsSession.create(solar_config(starter), seed, model=model)


@lru_cache(maxsize=1)
def _before_digital() -> PlanetsSession:
    session = solar_session(20043, model=PlanetsSession.ORIGINAL_MODEL)
    session.advance_to(1_312_009_988)
    return session


def before_digital() -> PlanetsSession:
    """Isolate each experiment while reusing the same history up to first service."""
    return deepcopy(_before_digital())
