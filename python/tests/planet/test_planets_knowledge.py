"""Operating levels, remembered skills and historical peaks in both native ports."""

import io
import json
from pathlib import Path
from types import SimpleNamespace

from heaton_life.planet import PlanetsCivilizationLevels, PlanetsSession
from heaton_life.planet.simulator.industry import PlanetsIndustry, PlanetsWorkshopCrew
from heaton_life.planet.simulator.societies import PlanetsSocieties
from heaton_life.planet.simulator.survey import _open_workshop

CASE = json.loads(
    (
        Path(__file__).resolve().parents[3] / "vectors/planets/retained-knowledge/params.json"
    ).read_text()
)


def test_storm_replay_preserves_knowledge_without_powering_the_network():
    session = PlanetsSession.create(CASE["scenario"], CASE["seed"])
    opening = session.snapshot()
    storm = session.trigger_disaster("solar_storm", setting=CASE["storm_setting"])
    outage = session.snapshot()
    assert outage.working_digital_links == 0
    assert any(s.current_level < s.knowledge_level == 9 for s in outage.settlements)
    for row in CASE["operating_by_civilization"]:
        session.advance_to(storm.year + row["years_after_storm"])
        snapshot = session.snapshot()
        assert snapshot.peak_level == snapshot.knowledge_level == CASE["peak_and_knowledge"]
        assert snapshot.civilization_levels == tuple(
            PlanetsCivilizationLevels(
                c.id,
                9,
                9,
                level,
                session.opening_year,
                session.opening_year,
                None,
                1,
                9,
                urban_since_year=session.opening_year,
                urban_period_number=1,
                urban_peak=9,
            )
            for c, level in zip(snapshot.civilizations, row["levels"], strict=True)
        )
    assert opening.current_level == 9 and outage.current_level == 8
    stream = io.BytesIO()
    session.save(stream)
    replay = PlanetsSession.load(io.BytesIO(stream.getvalue()))
    assert replay.snapshot().civilization_levels == opening.civilization_levels
    assert replay.replay_to(storm.year).snapshot().civilization_levels == outage.civilization_levels


def test_elapsed_loss_ignores_stale_students_and_keeps_the_extinct_civilizations_peak():
    data = CASE["unsupported"]
    culture = PlanetsSocieties(2)
    town = culture.add(0, 0, 1, "Birds")
    town.stock = 1
    _open_workshop(town, 9)
    culture.report(1, town, 9, "Survey")
    culture.report(2, town, data["operating"], "Loss of service")
    colony = culture.add(1, 1, 1, "Birds", founder=town)
    culture.report(2, colony, 1, "Local tools")
    assert colony.knowledge_level == 1
    for elapsed, known in zip(data["elapsed_years"], data["knowledge"], strict=True):
        prior = town.knowledge_level
        assert town.knowledge_at(2 + elapsed) == known
        assert town.knowledge_level == prior
        town.age_knowledge(2 + elapsed)
        town.maintain_knowledge(2 + elapsed)
        assert town.knowledge_level == known
        assert town.current_level == data["operating"]
    culture.report(1_000_003, town, 0, "Lost settlement")
    culture.remove(0)
    assert town.knowledge_level == 0
    remaining = SimpleNamespace(
        civilization_id=1, current_level=1, knowledge_level=1, inhabitants=1
    )
    history = {
        "previous_end_year": 1_000_003,
        "administration_number": 1,
        "previous_peak": 9,
        "previous_urban_end_year": 2,
        "urban_period_number": 1,
        "previous_urban_peak": 9,
    }
    assert culture.observe_levels([remaining]) == (
        PlanetsCivilizationLevels(1, 9, 1, 1, 1, **history),
    )
    remaining.inhabitants = 0
    assert culture.observe_levels([remaining]) == (
        PlanetsCivilizationLevels(1, 9, 0, 0, **history),
    )
    culture.report(1_000_004, colony, 0, "Last town lost")
    culture.report(1_004_004, colony, 1, "New practice")
    remaining.inhabitants = 1
    assert culture.observe_levels([remaining]) == (
        PlanetsCivilizationLevels(1, 9, 1, 1, 1_004_004, **history),
    )
    culture.remove(0)
    assert culture.observe_levels([]) == (PlanetsCivilizationLevels(1, 9, 0, 0, **history),)


def test_administration_succession_uses_the_whole_affiliation_and_final_yearly_levels():
    case = json.loads(
        (
            Path(__file__).resolve().parents[3] / "vectors/planets/administrations/params.json"
        ).read_text()
    )
    for order in ((0, 1), (1, 0)):
        culture = PlanetsSocieties(2)
        town = culture.add(0, 0, 1, "Birds")
        sites = [town, culture.add(1, 1, 1, "Birds", founder=town)]

        def observe(culture=culture, sites=sites):
            return culture.observe_levels(
                SimpleNamespace(
                    civilization_id=s.civilization_id,
                    inhabitants=1,
                    current_level=s.current_level,
                    knowledge_level=s.knowledge_level,
                )
                for s in sites
            )[0]

        for change, urban in zip(case["changes"], case["urban_periods"], strict=True):
            year, levels, number, since, peak, end, previous = change
            for index in order:
                culture.report(year, sites[index], levels[index], "Change")
                observe()  # A partial view must not commit a midyear collapse.
            row = observe()
            # Year 2 replaces the only active town without a year-long gap.
            assert row.active_since_year == (1 if any(levels) else None)
            assert row.administration_number == number
            assert row.administration_since_year == since
            assert row.administration_peak == peak
            assert row.previous_end_year == end
            assert row.previous_peak == previous
            assert [
                year,
                row.urban_period_number,
                row.urban_since_year,
                row.urban_peak,
                row.previous_urban_end_year,
                row.previous_urban_peak,
            ] == urban
        culture.remove(1)
        culture.remove(0)
        assert culture.observe_levels([]) == (row,)
        assert row.peak_level == 9
        assert len(culture.civilizations) == 1


def test_transient_city_does_not_split_or_raise_the_government_peak():
    culture = PlanetsSocieties(1)
    town = culture.add(0, 0, 1, "Birds")
    culture.report(1, town, 3, "Farm")
    culture.report(2, town, 4, "Trial city")
    culture.report(2, town, 3, "Lost funding")
    census = SimpleNamespace(civilization_id=1, current_level=3, knowledge_level=4, inhabitants=1)
    row = culture.observe_levels([census])[0]
    assert (row.administration_number, row.administration_since_year, row.administration_peak) == (
        1,
        1,
        3,
    )
    assert row.peak_level == 4 and row.urban_period_number == 0


def test_transient_farm_does_not_start_an_administration():
    culture = PlanetsSocieties(1)
    town = culture.add(0, 0, 1, "Birds")
    culture.report(2, town, 3, "First harvest")
    culture.report(2, town, 0, "Lost farm")
    culture.remove(0)
    assert culture.observe_levels([]) == (PlanetsCivilizationLevels(1, 3, 0, 0),)


def test_paid_terminal_teaching_renews_a_lapsed_practice_only_on_the_lesson_date():
    culture = PlanetsSocieties(1)
    town = culture.add(0, 0, 1, "Birds")
    town.stock = 1
    _open_workshop(town, 9)
    culture.report(1, town, 9, "Survey")
    culture.report(2, town, 3, "Loss of service")
    shop = town.industry
    shop.produce(0.2, 0.15, 0.55, 0.8, 0, 1, 65)
    before = shop.food_inventory
    shop.open_district(1, 1, 0.1, 0.02, 0.8)
    assert shop.food_inventory < before and shop.taught_practice(65)
    town.maintain_knowledge(65)
    assert not shop.taught_practice(66)
    town.maintain_knowledge(66)
    town.age_knowledge(140)
    assert town.knowledge_level == 9
    town.age_knowledge(141)
    assert town.knowledge_level == 8


def test_remembered_mill_saves_trials_but_still_needs_paid_proof_and_teaching():
    crew = PlanetsWorkshopCrew(0.1, 0.80, 0.79, 0.22, 0.02, True)
    for expected in CASE["mill"]["recovery"]:
        culture = PlanetsSocieties(14)
        a, b = culture.add(12, 12, 1, "Birds"), culture.add(13, 13, 1, "Birds")
        food, ore = a.industry, b.industry
        for shop in (food, ore):
            shop.configure_metalworking(0).conductor_mass = 10
            shop.learned_inquiry_share = 0.025
            shop.cohort_biomass = 0.0001
        # The paired changing-goods trial earns a real design before the interruption.
        for tick in range(200):
            year = (tick + 1) * 1_000_000
            lean = 6 <= tick % 16 < 13
            a.age_knowledge(year)
            food.produce(
                0.2, 0.16, 0.06 if lean else 0.55, 0.8, 12, 1, year, crew=crew, material_grade=0.55
            )
            ore.produce(
                0.36,
                0.06 if lean else 0.55,
                0.75,
                0.6,
                13,
                1.5,
                year,
                crew=crew,
                material_grade=0.3,
            )
            PlanetsIndustry.exchange(food, ore)
            ore.finish()
            culture.report(year, a, food.finish(), "Mill")
            a.maintain_knowledge(year)
            if a.current_level >= 7:
                break
        design = food.design
        assert design.retained_ratio == CASE["mill"]["proven_ratio"]
        food.idle()
        culture.report(year + 1, a, 2, "Closed")
        reopened = year + 1 + expected["closed_years"]
        a.age_knowledge(reopened)
        a.maintain_knowledge(reopened)
        assert design.retained_ratio == expected["retained_ratio"]
        assert a.current_level == 2 and food.machine_output == 0
        design.begin(reopened)
        assert not design.practice(PlanetsIndustry(), crew, 0.734)
        assert not design.has_builders
        for shift in range(1, expected["paid_shifts_to_rebuild"] + 1):
            bench = PlanetsIndustry()
            bench.produce(0.2, 0.15, 0.55, 0.8, 12, 1, reopened + shift, crew=crew)
            design.begin(reopened + shift)
            balance = bench.ore_inventory
            staffed = design.practice(bench, crew, 0.734)
            assert bench.ore_inventory < balance
            assert staffed == (shift == expected["paid_shifts_to_rebuild"])
        assert design.assemble(bench, crew, 0.734, 0.012) > 0
        # Assembly alone cannot restore a forgotten milling pattern.
        a.maintain_knowledge(reopened + shift)
        assert design.retained_ratio == expected["retained_ratio"]
        assert reopened < design.last_assembly_learned_year < design.last_assembly_taught_year
        assert design.last_assembly_taught_year < design.last_assembly_reproduced_year
        assert a.current_level == 2 and food.machine_output == 0
