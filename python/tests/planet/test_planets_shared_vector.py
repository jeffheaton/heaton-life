"""Replay the language-neutral Planets clock fixture through the installed public API."""

import io
import json
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession


def test_shared_planets_clock_and_impact():
    path = Path(__file__).resolve().parents[3] / "vectors" / "planets" / "clock-and-impact"
    case = json.loads((path / "params.json").read_text(encoding="utf-8"))
    session = PlanetsSession.create(case["starter"], case["seed"], model=case["spec_version"])
    for step in case["steps"]:
        session.advance_to(step["advance_to"])
        for region in step["strike"]:
            session.trigger_asteroid_impact(region)
        if step["reopen"]:
            recipe = io.BytesIO()
            session.save(recipe)
            recipe.seek(0)
            session = PlanetsSession.load(recipe)
        view = session.snapshot()
        world = session.world
        expected = step["expected"]
        assert view.age_years == expected["age_years"]
        assert view.region_count == expected["regions"]
        assert world.microbial_year == expected["microbial_year"]
        assert view.current_level == expected["current_level"]
        assert sum(row.living_species for row in view.groups) == expected["living_species"]
        assert [event.region for event in world.impacts.history] == expected["impact_regions"]
        assert view.impact_count == len(expected["impact_regions"])
        for key, observed in (
            ("biomass", view.biomass),
            ("sunlight", world.impacts.transmission(view.age_years)),
            ("cooling_kelvin", world.impacts.cooling(view.age_years)),
        ):
            assert observed == pytest.approx(
                expected[key], rel=case["epsilon"]["relative"], abs=case["epsilon"]["absolute"]
            )
