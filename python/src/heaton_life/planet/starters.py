"""Dated openings from the versioned catalog and the two archived Copper Basin saves."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import TYPE_CHECKING, Any

from .engine import CARBON_MODELS, MODEL, SPECIES_MODELS, config_from_dict
from .physics import PlanetConfig

if TYPE_CHECKING:
    from .simulator import PlanetsSession


# Catalogs are versioned independently of the engine default. Replaying a recipe
# must use the rules that originally selected its playable age.
CATALOG_MODEL = MODEL
_DEFAULT = "brackish-plain"
_TIERS = ("Beginner", "Intermediate", "Advanced", "Earth history", "Solar System")


@dataclass(frozen=True)
class Starter:
    """A measured opening. Its physical configuration is independent of other callers."""

    id: str
    role: str
    tier: str
    age_years: int
    seed: int
    lesson: str
    selection_support: int
    validation_support: int
    config: PlanetConfig
    title: str = ""
    epoch_label: str = ""

    @property
    def opening_year(self) -> int:
        return self.config.opening.age_years if self.config.opening else 0


@lru_cache(maxsize=1)
def _recipes() -> dict[str, dict[str, Any]]:
    data = files(__package__).joinpath("data")
    recipes: dict[str, dict[str, Any]] = {}
    for name in ("starters.json", "earths.json", "solar-system.json"):
        rows = json.loads(data.joinpath(name).read_bytes())
        if recipes.keys() & rows.keys():
            raise ValueError("duplicate starter between catalogs")
        recipes.update(rows)
    return recipes


def _starter(starter_id: str, row: dict[str, Any], model: str = CATALOG_MODEL) -> Starter:
    age_myr = row["age_myr"]
    if model in CARBON_MODELS:
        age_myr = row.get("carbon_age_myr", age_myr)
    elif model not in SPECIES_MODELS:
        age_myr = row.get("spherical_age_myr", age_myr)
    return Starter(
        id=starter_id,
        role=row["role"],
        tier=row["tier"],
        age_years=age_myr * 1_000_000,
        seed=row["seed"],
        lesson=row["lesson"],
        selection_support=row["selection_support"],
        validation_support=row["validation_support"],
        config=config_from_dict(row["conditions"]),
        title=row.get("title", ""),
        epoch_label=row.get("epoch_label", ""),
    )


def list_starters(*, model: str = CATALOG_MODEL) -> tuple[Starter, ...]:
    """List all openings in play order, beginning with Brackish Plain."""
    ordered = sorted(
        _recipes().items(),
        key=lambda item: (
            _TIERS.index(item[1]["tier"]),
            item[1]["conditions"].get("opening", {}).get("age_years", 0),
            item[1]["conditions"]["orbit_au"] if item[1]["tier"] == "Solar System" else 0,
            item[0] != _DEFAULT,
            item[0],
        ),
    )
    return tuple(_starter(name, row, model) for name, row in ordered)


def load_starter(
    name: str = _DEFAULT, *, at_formation: bool = False, seed: int | None = None
) -> PlanetsSession:
    """Open the histogram engine at the selected date with this evolutionary seed."""
    from .simulator import PlanetsSession

    row = _recipes().get(name)
    if row is None:
        raise ValueError(f"unknown starter {name!r}")
    starter = _starter(name, row)
    if seed is None:
        seed = 20005 if name == "solar-earth" else starter.seed
    world = PlanetsSession(starter.config, seed, _starter_id=starter.id)
    if not at_formation:
        world.advance_to(starter.age_years)
    return world


def load_relic(grid: str = "24x48") -> PlanetsSession:
    """Open Copper Basin's measured ecology and ruins as a dated Planets world."""
    from .simulator import PlanetsSession

    scenarios = json.loads(files(__package__).joinpath("data", "copper-surveys.json").read_bytes())
    if grid not in scenarios:
        raise ValueError("Copper Basin has recorded 24x48 and 32x64 openings")
    config = config_from_dict(scenarios[grid])
    return PlanetsSession.create(config, config.seed)
