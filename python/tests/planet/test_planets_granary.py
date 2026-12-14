"""Paid food storage, clerk training, and the boundary between local work and trade."""

import pytest

from heaton_life.planet.simulator.crafts import PlanetsWorkshopCrew
from heaton_life.planet.simulator.industry import PlanetsIndustry


def test_local_granary_needs_two_successor_payrolls_then_can_fund_science() -> None:
    shop = PlanetsIndustry()
    crew = PlanetsWorkshopCrew(1.5, 0.8, 0.75, 0.22, 0.02, True)
    lot = 0.25 * 0.15 * 0.2
    work = 0.5 * lot + 0.003 / crew.learning
    for year, level in enumerate((3, 3, 4, 5, 5, 5, 6), start=1):
        records = shop.records
        issued = records.issue_rations(1) if records else 0.0
        if records:
            assert issued == pytest.approx(0.8 * lot * 2)
            assert records.issue_rations(1) == 0
        shop.produce(0.2, 0.15, 0.55, 0.8, 12, 1, year, crew=crew)
        food, ore, labor = shop.food_inventory, shop.ore_inventory, shop.available_fitting_labor
        shop.stock_granary(crew, 2, 0.15, issued)
        records = shop.records
        assert records is not None and records.granary_lessons == year
        assert records.stored_rations == pytest.approx(lot * 2)
        assert food - shop.food_inventory == pytest.approx(lot + 0.25 * work)
        assert ore - shop.ore_inventory == pytest.approx(0.1 * lot)
        assert labor - shop.available_fitting_labor == pytest.approx(work)
        assert not records.has_readers and records.lessons == 0
        assert records.issued_rations == issued
        assert records.operating_granary == (year >= 3)
        assert shop.finish() == level
        assert not records.has_tradition
        assert shop.recorded_trades == shop.physical_trades == 0
        assert shop.experiments == int(year >= 5)
        assert shop.confirmed_predictions == max(0, year - 5)
    assert records.issue_rations(0.001) == 0.001
    assert records.issue_rations(1) == 0
    shop.idle()
    assert not records.has_readers and not records.operating_granary
    assert records.stored_rations == 0
    assert shop.research_labor == 0


def _classical_town(last_work: float = 0.2) -> PlanetsIndustry:
    shop = PlanetsIndustry()
    crew = PlanetsWorkshopCrew(1.5, 0.8, 0.75, 0.22, 0.02, True)
    for year in range(1, 5):
        issued = shop.records.issue_rations(1) if shop.records else 0.0
        shop.produce(0.2 if year < 4 else last_work, 0.15, 0.55, 0.8, 12, 1, year, crew=crew)
        shop.stock_granary(crew, 2, 0.15, issued)
    assert shop.finish() == 5 and shop.public_works >= 0.012
    assert shop.experiments == shop.research_labor == 0
    return shop


def test_threshold_is_checked_before_wear_and_two_predictions_must_be_accurate() -> None:
    # Exactly 13% of the prior shift went into the first public works.
    shop = _classical_town(0.012 / 0.13)
    assert shop.public_works == 0.012
    crew = PlanetsWorkshopCrew(1.5, 0.8, 0.75, 0.22, 0.02, True)
    for year, correct in enumerate((0, 1, 0, 1, 2), start=5):
        # A different material spoils the second prediction despite a fully paid test.
        shop.produce(0.2, 0.15, 0.1 if year < 7 else 0.9, 0.8, 12, 1, year, crew=crew)
        assert shop.experiments == 1 and shop.research_labor > 0
        assert (shop.experiment_error > 0.10) == (year == 7)
        assert shop.confirmed_predictions == correct
        assert shop.finish() == (6 if year == 9 else 5)


def test_local_research_survives_lapsed_accounts_and_pays_for_every_reading() -> None:
    shop, unpowered = _classical_town(), _classical_town()
    crew = PlanetsWorkshopCrew(1.5, 0.8, 0.75, 0.22, 0.02, True)
    # Both shops build the same instrument. Only one can pay to run it.
    unpowered.produce(0.2, 0.15, 0.55, 0, 12, 1, 5, crew=crew)
    assert unpowered.research_labor == unpowered.experiments == 0
    labor = 0.04 * unpowered.available_fitting_labor
    for year, load in enumerate((0.35, 0.70, 0.35, 0.70), start=5):
        shop.produce(0.2, 0.15, 0.55, 0.8, 12, 1, year, crew=crew)
        assert not shop.operating_accounts and shop.physical_trades == 0
        assert shop.research_labor == pytest.approx(labor)
        if year == 5:
            assert (
                unpowered.available_fitting_labor - shop.available_fitting_labor
                == pytest.approx(labor)
            )
            assert unpowered.food_inventory - shop.food_inventory == pytest.approx(0.25 * labor)
            assert unpowered.ore_inventory - shop.ore_inventory == pytest.approx(0.0001)
        assert shop.test_load == load and shop.measured_output > 0
        assert shop.confirmed_predictions == min(2, year - 5)
        assert shop.finish() == (5 if year < 7 else 6)
    shop.produce(0.2, 0.15, 0.55, 0, 12, 1, 9, crew=crew)
    assert shop.finish() < 6
    assert shop.experiments == shop.measured_output == shop.research_labor == 0


@pytest.mark.parametrize(
    "work,manipulation,learning,tools",
    [(0.02, 0.8, 0.75, True), (0.2, 0, 0.75, True), (0.2, 0.8, 0, True), (0.2, 0.8, 0.75, False)],
)
def test_research_needs_a_working_instrument_and_a_capable_crew(
    work: float, manipulation: float, learning: float, tools: bool
) -> None:
    shop = _classical_town()
    crew = PlanetsWorkshopCrew(1.5, manipulation, learning, 0.22, 0.02, tools)
    shop.produce(work, 0.15, 0.55, 0.8, 12, 1, 5, crew=crew)
    assert shop.public_works >= 0.012
    assert shop.experiments == shop.measured_output == shop.research_labor == 0
    assert shop.confirmed_predictions == 0


@pytest.mark.parametrize("missing", ["meals", "ore"])
def test_research_cannot_spend_exports_when_local_stores_run_out(missing: str) -> None:
    shop = _classical_town()
    crew = PlanetsWorkshopCrew(1.5, 0.8, 0.75, 0.22, 0.02, True)
    for year in range(5, 25):
        food, ore = (0.0, 0.55) if missing == "meals" else (0.15, 0.0)
        shop.produce(0.2, food, ore, 0.8, 12, 1, year, crew=crew)
        if not shop.experiments:
            break
    assert shop.public_works >= 0.012 and shop.confirmed_predictions == 2
    assert shop.finish() < 6
    assert shop.experiments == shop.measured_output == shop.research_labor == 0
    if missing == "meals":
        assert shop.food_inventory > 0 and shop.available_fitting_labor == 0
    else:
        assert shop.available_shop_ore < 0.0001 <= shop.ore_inventory


@pytest.mark.parametrize(
    ("helpers", "pupils", "tools", "labor", "cargo", "ore"),
    [
        (0.22, 0, True, 0.2, 0.15, 0.55),
        (0.02, 0.02, True, 0.2, 0.15, 0.55),
        (0.22, 0.02, False, 0.2, 0.15, 0.55),
        (0.22, 0.02, True, 0, 0.15, 0.55),
        (0.22, 0.02, True, 0.2, 0, 0.55),
        (0.22, 0.02, True, 0.2, 0.15, 0),
    ],
)
def test_unfunded_or_unstaffed_granary_has_no_tally(
    helpers: float, pupils: float, tools: bool, labor: float, cargo: float, ore: float
) -> None:
    shop = PlanetsIndustry()
    crew = PlanetsWorkshopCrew(1.5, 0.8, 0.75, helpers, pupils, tools)
    shop.produce(labor, cargo, ore, 0.8, 12, 1, 1, crew=crew)
    opening = shop.food_inventory, shop.ore_inventory, shop.available_fitting_labor
    shop.stock_granary(crew, 2, cargo, 0)
    assert opening == (shop.food_inventory, shop.ore_inventory, shop.available_fitting_labor)
    assert shop.records is not None and not shop.records.has_notation
    assert shop.records.stored_rations == shop.records.granary_lessons == 0
    assert shop.finish() == 3
