"""Lasting identities, food accounting, and history for regional civilizations."""

import io
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from heaton_life.planet import PlanetsSession
from heaton_life.planet.simulator.societies import PlanetsSocieties


def test_founders_inherit_a_civilization_and_the_registry_survives_local_extinction():
    web = SimpleNamespace(year=321, neighbors=[[2], [2], [0, 1], [1], [], [1]])
    societies = PlanetsSocieties(6, web)
    west = societies.add(0, 0, 8, "Mammals")
    east = societies.add(1, 1, 8, "Mammals")
    west.stock = east.stock = 1.0
    west.current_level = east.current_level = 1
    # A new community bordering two active groups attaches to the lowest neighboring region.
    between = societies.add(2, 2, 8, "Mammals")
    assert between.civilization_id == west.civilization_id != east.civilization_id
    # An expedition retains its mother community even across a foreign frontier.
    expedition = societies.add(3, 3, 8, "Mammals", founder=west)
    assert expedition.civilization_id == west.civilization_id
    societies.remove(societies.sites.index(east))
    web.year = 500
    inland = societies.add(4, 4, 8, "Mammals")
    assert [c.id for c in societies.civilizations] == [1, 2, 3]
    assert societies.civilizations[1] == east.civilization
    reopened = societies.add(1, 1, 8, "Mammals")
    assert reopened.civilization_name == f"Mammals · region 1 (#{reopened.civilization_id})"
    assert reopened.civilization_id != east.civilization_id
    assert inland.civilization.founded_year == 500
    assert east.civilization.founding_region == 1
    assert between.civilization_name == west.civilization_name == "Mammals · region 0"


def test_shortage_pays_domestic_then_foreign_supplies_and_protects_the_donor():
    # An uninhabited site and a wrapped duplicate neighbor must never send extra food.
    population = {0: 10, 1: 10, 2: 10, 3: 0, 4: 10}
    web = SimpleNamespace(
        year=0,
        neighbors=[[2], [2], [3, 1, 0, 0, 4], [2], [2]],
        demography=SimpleNamespace(inhabitants=lambda _, site: population[site.region]),
    )
    societies = PlanetsSocieties(5, web)
    sites = [
        societies.add(i, i, 4, "Birds", survey_name=name)
        for i, name in enumerate(["West", "East", "East", "North", "South"])
    ]
    for site, food in zip(sites, [0.70, 0.61, 0.48, 1.0, 0.60], strict=True):
        site.household_food = food
        site.current_level = 3
        site.stock = 2 if site.region == 2 else 1
    original = sum(site.stock * site.household_food for site in sites)
    audit = []
    societies.food_relief_sent.append(audit.append)
    assert societies.dispatch_food_relief(3)
    assert not societies.dispatch_food_relief(3)
    assert [r.from_region for r in audit] == [1, 0]
    assert [r.food_sent for r in audit] == pytest.approx([0.01, 0.04])
    assert all(r.to_region == 2 and r.year == 3 and r.food_received == r.food_sent for r in audit)
    assert audit[0].from_civilization_id == audit[0].to_civilization_id
    assert audit[1].from_civilization_id != audit[1].to_civilization_id
    assert sites[1].household_food == pytest.approx(0.60)
    assert sites[2].household_food == pytest.approx(0.505)
    assert sum(site.stock * site.household_food for site in sites) == pytest.approx(original)
    assert societies.food_relief == tuple(audit)


def test_old_world_keeps_its_saved_opening_membership():
    surveyed = PlanetsSession.create("earth-modern", 58104)
    stream = io.BytesIO()
    surveyed.save(stream)
    record = json.loads(stream.getvalue())
    human = next(t for t in record["config"]["opening"]["species"] if t["name"] == "Humans")
    human.pop("society_names")
    human.pop("regional_societies")
    human.pop("regional_society_populations")
    human["society"] = "Human civilization"
    record["model"] = "planets-coastal/4"
    legacy = PlanetsSession.load(io.BytesIO(json.dumps(record).encode()))
    opening = legacy.snapshot()
    assert legacy.upgraded_from_model == record["model"]
    assert [c.name for c in opening.civilizations] == ["Human civilization"]
    assert {site.civilization_id for site in opening.settlements} == {1}
    assert opening == legacy.restart_from_formation().snapshot()
    assert len(surveyed.snapshot().civilizations) == 6


@pytest.mark.parametrize("bad", ["length", "index", "duplicate_name", "unmapped_names"])
def test_survey_rejects_ambiguous_or_incomplete_membership(bad):
    session = PlanetsSession.create("earth-modern", 58104)
    cfg = session.initial_conditions
    human = next(t for t in cfg.opening.species if t.name == "Humans")
    if bad == "length":
        human.regional_societies.pop()
    elif bad == "index":
        human.regional_societies[0] = len(human.society_names) + 1
    elif bad == "duplicate_name":
        human.society_names[0] = human.society_names[1]
    else:
        human.society_names = None
    with pytest.raises(ValueError):
        PlanetsSession.create(cfg, 58104)


def test_famine_receipts_and_census_match_the_shared_cross_border_scenario():
    path = Path(__file__).resolve().parents[3] / "vectors/planets/civilization-relief/params.json"
    case = json.loads(path.read_text())
    session = PlanetsSession.create(case["starter"], case["seed"])
    start = session.opening_year
    assert start == case["opening_year"]
    opening = session.snapshot()
    members = Counter(s.civilization_id for s in opening.settlements)
    assert [
        {"id": c.id, "name": c.name, "settlements": members[c.id]} for c in opening.civilizations
    ] == case["opening"]
    culture = session.world.food_web.societies
    audit = []
    culture.food_relief_sent.append(audit.append)
    session.trigger_disaster(case["disaster"], case["region"], case["setting"])
    for row in case["observations"]:
        session.advance_to(start + row["years"])
        (site,) = session.inspect_region(case["region"]).settlements
        assert site.inhabitants == row["inhabitants"]
        assert site.food_inventory == pytest.approx(row["food"], abs=1e-13)
        domestic = sum(d.from_civilization_id == d.to_civilization_id for d in audit)
        assert (domestic, len(audit) - domestic) == (row["domestic"], row["foreign"])
    keys = ("year", "from_region", "to_region", "from_civilization_id", "to_civilization_id")
    assert len(audit) == len(case["deliveries"])
    for event, row in zip(audit, case["deliveries"], strict=True):
        assert all(getattr(event, key) == row[key] for key in keys)
        assert event.food_received == event.food_sent == pytest.approx(row["food"], abs=1e-16)
    recipe = io.BytesIO()
    session.save(recipe)
    recipe.seek(0)
    loaded = PlanetsSession.load(recipe)
    assert loaded.snapshot() == session.snapshot()
    assert loaded.world.food_web.societies.food_relief == tuple(audit)
    # Resuming from an unobserved year must leave all future shipments and populations unchanged.
    earlier = session.replay_to(start + 7)
    earlier.advance_to(session.age_years)
    assert earlier.snapshot() == session.snapshot()
    assert earlier.world.food_web.societies.food_relief == tuple(audit)


def test_unassigned_settlement_on_mapped_survey_uses_normal_founding():
    session = PlanetsSession.create("earth-modern", 58104)
    first = min(site.region for site in session.snapshot().settlements)
    config = session.initial_conditions
    humans = next(t for t in config.opening.species if t.name == "Humans")
    humans.society = "Old blanket name"
    humans.regional_societies[first] = 0
    mapped = PlanetsSession.create(config, 58104)
    (site,) = mapped.inspect_region(first).settlements
    assert site.civilization_name == f"Mammals · region {first}"
    assert all(c.name != humans.society for c in mapped.snapshot().civilizations)


def test_civic_headcounts_and_local_governors_match_the_shared_modern_census():
    vector = Path(__file__).resolve().parents[3] / "vectors/planets/civilization-relief/params.json"
    expected = json.loads(vector.read_text())["mixed_census"]
    session = PlanetsSession.create("earth-modern", 58104)
    world = session.snapshot()
    totals = Counter()
    mixed = 0
    for site in world.settlements:
        assert sum(row.inhabitants for row in site.civic_population) == site.inhabitants
        assert all(row.inhabitants > 0 for row in site.civic_population)
        ids = [row.civilization_id for row in site.civic_population]
        assert ids == sorted(set(ids))
        mixed += len(ids) > 1
        for row in site.civic_population:
            totals[row.civilization_name] += row.inhabitants
    assert mixed == expected["mixed_regions"]
    assert totals == expected["world"]
    assert sum(totals.values()) == world.intelligent_population == 8_300_678_396
    for region in expected["regions"]:
        (site,) = session.inspect_region(region["region"]).settlements
        assert site.civilization_name == region["governing"]
        assert {row.civilization_name: row.inhabitants for row in site.civic_population} == region[
            "residents"
        ]


def test_a_pre_split_survey_replays_its_recorded_affiliations():
    session = PlanetsSession.create("earth-modern", 58104)
    stream = io.BytesIO()
    session.save(stream)
    recipe = json.loads(stream.getvalue())
    human = next(t for t in recipe["config"]["opening"]["species"] if t["name"] == "Humans")
    human.pop("regional_society_populations")
    for region, tag in ((6011, 2), (5516, 4), (6793, 4)):
        human["regional_societies"][region] = tag
    loaded = PlanetsSession.load(io.BytesIO(json.dumps(recipe).encode()))
    for region, expected in (
        (6011, "Europe"),
        (5516, "West & Central Asia"),
        (6793, "West & Central Asia"),
    ):
        (site,) = loaded.inspect_region(region).settlements
        (row,) = site.civic_population
        assert site.civilization_name == row.civilization_name == expected
        assert row.inhabitants == site.inhabitants
    assert loaded.restart_from_formation().snapshot() == loaded.snapshot()


@pytest.mark.parametrize(
    "error", ["duplicate", "governor", "empty", "fractional", "whole_region", "unknown_tag"]
)
def test_survey_rejects_invalid_civic_headcounts(error):
    config = PlanetsSession.create("earth-modern", 58104).initial_conditions
    human = next(t for t in config.opening.species if t.name == "Humans")
    entries = human.regional_society_populations
    row = entries[0]
    if error == "duplicate":
        entries.append(dict(row))
    elif error == "governor":
        row["society"] = human.regional_societies[row["region"]]
    elif error == "empty":
        row["individuals"] = 0
    elif error == "fractional":
        row["individuals"] = 0.5
    elif error == "whole_region":
        row["individuals"] = human.regional_individuals[row["region"]]
    else:
        row["society"] = len(human.society_names) + 1
    with pytest.raises(ValueError, match="civic"):
        PlanetsSession.create(config, 58104)
