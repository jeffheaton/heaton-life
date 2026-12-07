"""Public record shapes for observations from a dated planetary history."""

from typing import NotRequired, TypedDict


class WorldEvent(TypedDict):
    """A rule transition or external intervention, in the order it occurred."""

    year: int
    kind: str
    rule: str
    cell: int
    subject: str
    before: float | None
    after: float | None
    fraction: NotRequired[float]
    cause: NotRequired[str]
    impact_food_before: NotRequired[list[float]]
    population_before: NotRequired[float]
    population_after: NotRequired[float]
    extinction_pressure: NotRequired[str]
    extinction_growth_limit: NotRequired[str]


class TurnSuggestion(TypedDict):
    years: int
    reason: str


class PulsePreview(TypedDict):
    cell: int
    cells: int
    fraction: float
    surface_fraction: float
    available_rock: float
    released: float


class InhabitantDifference(TypedDict):
    kind: str
    identity: str
    label: str
    played: str
    alternative: str
    played_population: float | None
    alternative_population: float | None
    played_biomass: float | None
    alternative_biomass: float | None
    played_regions: list[int]
    alternative_regions: list[int]
    played_intelligent_year: int | None
    alternative_intelligent_year: int | None
    played_advanced_year: int | None
    alternative_advanced_year: int | None


class Comparison(TypedDict):
    """At the same year, compare played and untouched world measurements."""

    year: int
    action: WorldEvent
    played: dict[str, float]
    untouched: dict[str, float]
    difference: dict[str, float]
    inhabitants: NotRequired[list[InhabitantDifference]]


class SiteReading(TypedDict):
    cell: int
    standing_built: float
    buried_built: float


class SurveyVerdict(TypedDict):
    guess: bool
    ever_civilization: bool
    correct: bool
    civilization_history: list[dict[str, int | str]]
