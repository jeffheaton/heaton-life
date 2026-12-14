"""Verify actual deliveries and clerk costs across the two native engines."""

import json
from pathlib import Path

import pytest

from heaton_life.planet.simulator.crafts import PlanetsWorkshopCrew
from heaton_life.planet.simulator.industry import PlanetsIndustry

CASE = json.loads(
    (Path(__file__).resolve().parents[3] / "vectors/planets/trade-ledgers/params.json").read_text()
)


def _prepare(shop: PlanetsIndustry, region: int, food: float, ore: float, year: int) -> None:
    crew = PlanetsWorkshopCrew(1.5, 0.8, 0.75, 0.22, 0.02, True)
    issued = shop.records.issue_rations(1) if shop.records else 0.0
    shop.produce(0.32, food, ore, 0.8, region, 1, year, CASE["seed"], 1, crew)
    shop.stock_granary(crew, 1, food, issued)


def test_granary_clerks_reconcile_real_deliveries_separately_from_research() -> None:
    a, b = PlanetsIndustry(), PlanetsIndustry()
    for i, level in enumerate(CASE["levels"]):
        year = i + 1
        _prepare(a, 12, 0.15, 0.25, year)
        _prepare(b, 13, 0.13, 0.90, year)
        food = a.food_inventory + b.food_inventory
        ore = a.ore_inventory + b.ore_inventory
        labor = a.available_fitting_labor, b.available_fitting_labor
        if year >= CASE["first_barter"]:
            PlanetsIndustry.exchange(a, b)
        assert a.food_inventory + b.food_inventory == pytest.approx(food)
        assert a.ore_inventory + b.ore_inventory == pytest.approx(ore)
        for shop, before in zip((a, b), labor, strict=True):
            assert shop.finish() == level
            assert shop.physical_trades == CASE["physical"][i]
            assert shop.recorded_trades == CASE["recorded"][i]
            assert shop.experiments == CASE["experiments"][i]
            assert shop.research_labor == pytest.approx(CASE["research_labor"][i])
            assert shop.confirmed_predictions == CASE["predictions"][i]
            assert before - shop.available_fitting_labor == pytest.approx(CASE["clerk_labor"][i])
            assert shop.records is not None and shop.records.shortage_uses == 0
            assert shop.records.has_tradition == bool(shop.recorded_trades)


@pytest.mark.parametrize(
    "missing",
    [
        "earlier date",
        "matching dates",
        "same partner",
        "same goods",
        "first lot",
        "second lot",
        "lesson",
        "labor",
    ],
)
def test_barter_can_continue_without_a_verified_trade(missing: str) -> None:
    a, b = PlanetsIndustry(), PlanetsIndustry()
    first = CASE["first_barter"]
    # Offset one ledger so both receipts predate the next trade, but disagree.
    offset = 1 if missing == "matching dates" else 0
    for year in range(1, first + 1):
        _prepare(a, 12, 0.15, 0.25, year)
        _prepare(b, 13, 0.13, 0.90, year + offset)
    # A freight reservation shrinks one side of a lot without blocking barter.
    PlanetsIndustry.exchange(a, b, 0, 0.026 if missing == "first lot" else 0)
    year = first if missing == "earlier date" else first + offset + 1
    if missing == "same goods":
        # A bumper crop reverses the direction of both deliveries.
        _prepare(a, 12, 0.13, 0.90, year)
        _prepare(b, 13, 0.45, 0.25, year)
    else:
        _prepare(a, 12, 0.15, 0.25, year)
        _prepare(b, 14 if missing == "same partner" else 13, 0.13, 0.90, year)
    if missing in ("lesson", "labor"):
        remaining = 0.0015 if missing == "lesson" else 0.0045
        assert b.pay_design_work(b.available_fitting_labor - remaining, 0)
    before_a, before_b = a.available_fitting_labor, b.available_fitting_labor
    PlanetsIndustry.exchange(a, b, 0, 0.040 if missing == "second lot" else 0)
    assert before_a - a.available_fitting_labor == pytest.approx(0.004)
    assert before_b - b.available_fitting_labor == pytest.approx(
        0.001 if missing == "lesson" else 0.004
    )
    for shop in (a, b):
        assert shop.records is not None and shop.records.has_readers
        assert shop.physical_trades == shop.records.record_marks == 1
        assert shop.recorded_trades == shop.records.shortage_uses == 0
        assert not shop.records.has_tradition
