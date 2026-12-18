"""A distant colony earns independent government through local development."""

from types import SimpleNamespace

import pytest

from heaton_life.planet.simulator.industry import PlanetsIndustry
from heaton_life.planet.simulator.societies import PlanetsCivilizationResidents, PlanetsSocieties


def colony():
    web = SimpleNamespace(year=10, neighbors=[[1], [0, 2], [1, 3], [2]])
    culture = PlanetsSocieties(4, web)
    capital = culture.add(0, 0, 19, "Mammals")
    capital.stock = 1.0
    culture.report(10, capital, 9, "Network")
    port = culture.add(3, 3, 19, "Mammals", founder=capital)
    port.stock = 1.0
    port.founded_by_migrants = True
    culture.report(50, port, 2, "Learning")
    assert port.civilization is capital.civilization
    assert port.knowledge_level == 2
    port.local_level = 3
    port.managed_harvest = 0.1
    return culture, capital, port


def test_independent_colony_keeps_people_and_local_skills_and_earns_its_own_history():
    culture, capital, port = colony()
    visitor = culture.add(2, 2, 19, "Mammals", survey_name="Visitors")
    visitor.stock = 1
    culture.report(51, visitor, 4, "Foreign neighbor")
    port.set_civic_census(
        PlanetsCivilizationResidents(s.civilization_id, s.civilization_name, n)
        for s, n in [(capital, 80), (visitor, 20)]
    )
    changes = []
    culture.changed.append(changes.append)
    culture.report(80, port, 3, "Local farms")
    independent = port.civilization
    assert independent.parent_civilization_id == capital.civilization_id
    assert independent.founding_region == 3 and independent.founded_year == 80
    assert independent.founder_species_id == capital.species_id
    assert [(p.civilization_id, p.inhabitants) for p in port.civic_population_at(100)] == [
        (visitor.civilization_id, 20),
        (independent.id, 80),
    ]
    assert changes[0].previous_level == 2
    assert "new government" in changes[0].evidence
    assert capital.knowledge_level == 9 and port.knowledge_level == 3
    assert port.industry.public_works == 0

    culture.report(90, capital, 0, "Capital abandoned")
    culture.report(92, port, 2, "Harvest lost")
    culture.report(96, port, 3, "Replanted")
    assert port.civilization is independent
    census = SimpleNamespace(
        civilization_id=independent.id, current_level=3, knowledge_level=3, inhabitants=100
    )
    original, _, local = culture.observe_levels([census])
    assert original.peak_level == 9 and original.previous_end_year == 90
    assert local.peak_level == 3 and local.active_since_year == 80
    assert local.administration_number == 2
    assert original.previous_urban_end_year == 90 and original.previous_urban_peak == 9
    assert local.urban_period_number == 0 and local.previous_urban_end_year is None
    culture.report(100, port, 4, "Independent city")
    census.current_level = census.knowledge_level = 4
    local = culture.observe_levels([census])[2]
    assert (local.urban_period_number, local.urban_since_year, local.urban_peak) == (1, 100, 4)
    assert local.previous_urban_end_year is None


@pytest.mark.parametrize("contact", ["town", "trade", "no harvest"])
def test_distinct_founder_contact_or_no_harvest_keeps_original_government(contact):
    culture, capital, port = colony()
    if contact == "town":
        town = culture.add(2, 2, 19, "Mammals", founder=capital)
        town.stock = 1.0
        culture.report(52, town, 1, "Town")
    elif contact == "trade":
        # Let a shortage lead to a real shipment rather than counting a potential route.
        for t in range(100):
            lean = 6 <= t % 16 < 13
            port.industry.produce(0.10, 0.30, 0.025 if lean else 0.35, 0.80, 3, 1)
            capital.industry.produce(0.10, 0.025 if lean else 0.35, 0.30, 0.65, 0, 1.5)
            PlanetsIndustry.exchange(port.industry, capital.industry)
            port.industry.finish()
            capital.industry.finish()
            if port.industry.recorded_trades:
                break
        assert port.industry.recorded_trades > 0
    else:
        port.managed_harvest = 0.0
    culture.report(80, port, 3, "Local farms")
    assert port.civilization is capital.civilization
    assert len(culture.civilizations) == 1
