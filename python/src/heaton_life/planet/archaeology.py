"""A blind, read-only survey of one frozen planet at its displayed age."""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable, Iterable, Iterator
from copy import deepcopy
from importlib.resources import files
from math import gcd

from .engine import Engine, config_from_dict, integer_in
from .types import SiteReading, SurveyVerdict


class ArchaeologySurvey:
    def __init__(self, engine: Engine, budget: int = 3) -> None:
        self._age_years = engine.age_years
        cfg = engine.config
        self._bands, self._sectors = cfg.bands, cfg.sectors
        self._budget = integer_in(budget, 1, self.bands * self.sectors, "sample budget")
        bio = engine.biosphere
        self._surface, self._buried = bio.infrastructure, bio.trace
        self._history: list[dict[str, int | str]] = [
            {"kind": e["kind"], "year": e["year"]}
            for e in engine.events
            if e["year"] <= self.age_years
            and e["kind"] in ("civilization_established", "civilization_lost")
        ]
        self._samples: dict[int, SiteReading] = {}
        self._closed = False

    def sample(self, cell: int) -> SiteReading:
        if self._closed:
            raise ValueError("the survey has concluded")
        integer_in(cell, 0, self.bands * self.sectors - 1, "cell")
        if cell not in self._samples:
            if len(self._samples) >= self.budget:
                raise ValueError("sample budget used")
            self._samples[cell] = {
                "cell": cell,
                "standing_built": self._surface[cell],
                "buried_built": self._buried[cell],
            }
        return self._samples[cell].copy()

    @property
    def age_years(self) -> int:
        return self._age_years

    @property
    def bands(self) -> int:
        return self._bands

    @property
    def sectors(self) -> int:
        return self._sectors

    @property
    def budget(self) -> int:
        return self._budget

    @property
    def remaining(self) -> int:
        return self.budget - len(self._samples)

    def conclude(self, guess: bool) -> SurveyVerdict:
        if self._closed or not self._samples or type(guess) is not bool:
            raise ValueError("submit one yes/no verdict after at least one sample")
        self._closed = True
        past = any(event["kind"] == "civilization_established" for event in self._history)
        return {
            "guess": guess,
            "ever_civilization": past,
            "correct": (guess == past),
            "civilization_history": deepcopy(self._history),
        }


def mystery_world() -> Engine:
    """Select one of six independently verified survey cases without revealing its past."""
    scenarios = json.loads(files(__package__).joinpath("data", "surveys.json").read_bytes())
    case = secrets.choice(scenarios)
    engine = Engine(config_from_dict(case["conditions"]), model="0.7.0")
    engine.advance_to(case["age_years"])
    return engine


def default_sites(bands: int, sectors: int) -> Iterator[int]:
    """Disperse sites over the flattened map in a fixed, budget-independent order."""
    n = bands * sectors
    stride = max(1, int(n * 0.61803398875))
    while gcd(stride, n) != 1:
        stride -= 1
    return ((n // 6 + i * stride) % n for i in range(n))


def conduct_survey(
    engine: Engine,
    budget: int = 3,
    cells: Iterable[int] | None = None,
    verdict: bool | None = None,
    *,
    read: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
) -> SurveyVerdict | None:
    survey = ArchaeologySurvey(engine, budget)
    n = survey.bands * survey.sectors
    say(
        f"Year {survey.age_years:,}. Grid {survey.bands} × {survey.sectors}. "
        f"Sample up to {budget} sites. Cells run from 0 to {n - 1}."
    )
    say(
        "Did at least a fifth of this planet sustain construction for five million years? "
        "Even small local works can leave traces."
    )
    seen = set()
    interactive = cells is None and verdict is None

    def observe(cell: int) -> None:
        reading = survey.sample(cell)
        seen.add(cell)
        if interactive:
            say(
                f"Cell {cell}. Standing works {reading['standing_built']:.4g}, "
                f"buried works {reading['buried_built']:.4g} material units."
            )
        else:
            say(json.dumps(reading))

    def finish(answer: bool) -> SurveyVerdict:
        result = survey.conclude(answer)
        if interactive:
            say(
                "Your verdict matches the record."
                if result["correct"]
                else "The record tells a different story."
            )
            if result["ever_civilization"]:
                for episode in result["civilization_history"]:
                    change = "began" if episode["kind"] == "civilization_established" else "ended"
                    say(f"Sustained civilization {change} in year {episode['year']:,}.")
            else:
                say("This world had never reached sustained civilization by the survey date.")
        else:
            say(json.dumps(result))
        return result

    if not interactive:
        for cell in cells or ():
            observe(cell)
        if verdict is not None:
            return finish(verdict)
        return None
    try:
        while True:
            if survey.remaining:
                # Space default sites evenly over the map without consulting hidden fields.
                site = next(i for i in default_sites(survey.bands, survey.sectors) if i not in seen)
                prompt = f"{survey.remaining} samples left. Enter for cell {site}, choose a cell"
                if seen:
                    prompt += ", or give your verdict (yes/no)"
                answer = read(prompt + ", or quit > ").strip().lower()
                if not answer:
                    observe(site)
                    continue
            else:
                answer = read("Verdict (yes/no), or quit > ").strip().lower()
            if answer in ("quit", "q"):
                return None
            try:
                if answer in ("yes", "no"):
                    return finish(answer == "yes")
                observe(int(answer))
            except ValueError as error:
                say(str(error))
    except (EOFError, KeyboardInterrupt):
        return None
