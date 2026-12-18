"""Migration follows post-aid shortages and moves actual households between real regional cohorts."""

import io
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from heaton_life.planet import PlanetsCivilizationResidents, PlanetsSession
from heaton_life.planet.simulator.migration import relocate_households
from heaton_life.planet.simulator.population import PlanetsDemography
from heaton_life.planet.simulator.societies import PlanetsSocieties

VECTOR = Path(__file__).resolve().parents[3] / "vectors/planets/settlement-migration/params.json"


class Population:
    def __init__(self, stock):
        self.stock = np.array(stock, dtype=float)


def community(links, residents, capacities, *, foreign=(), wet=(), shared=False):
    count = len(residents)
    pop = Population([100.0] * count)
    table = [[] for _ in range(count)]
    for a, b in links:
        table[a].append(b)
        table[b].append(a)
    people = SimpleNamespace(
        species_id=73,
        counts=np.array(residents, dtype=np.int64),
        share=np.full(count, 0.75) if shared else None,
        scale=np.array(capacities) / (75.0 if shared else 100.0),
        previous=pop.stock.copy(),
    )
    rows = [people]
    if shared:
        rows.append(
            SimpleNamespace(
                species_id=81,
                counts=np.full(count, 481, dtype=np.int64),
                share=np.full(count, 0.25),
                scale=2.0,
                previous=pop.stock.copy(),
            )
        )
    web = SimpleNamespace(
        neighbors=table,
        year=0,
        depth_at=lambda r: 1.0 if r in wet else 0.0,
        settlement_population=lambda site: pop,
        demography=PlanetsDemography(),
    )
    web.demography.cohorts[pop] = rows
    culture = PlanetsSocieties(count, web)
    web.societies = culture
    for i in range(count):
        site = culture.add(i, i, 73, "Reptiles", survey_name="Basin" if i in foreign else "Valley")
        site.stock = residents[i] * 0.1
        site.current_level = 1
        site.household_food = 0.90
        site.trained_helpers = 0.1 * site.stock
        site.apprentices = 0.02 * site.stock
    return web, culture, pop, rows


def test_diluted_food_and_existing_capacity_limit_arrivals_without_consuming_wild_biomass():
    web, c, pop, (people, wild) = community([(0, 1)], [1000, 100], [1000, 100], shared=True)
    source = c.sites[0]
    source.household_food = 0.05
    water = [0.8, 0.8].__getitem__
    capacities = [web.demography.settlement_capacity(web, site) for site in c.sites]
    food = sum(x.stock * x.household_food for x in c.sites)
    workers = sum(x.trained_helpers for x in c.sites)
    trainees = sum(x.apprentices for x in c.sites)
    total = sum(pop.stock)
    wild_mass = pop.stock * wild.share
    assert not relocate_households(c, 1, None, water)
    assert not relocate_households(c, 1, None, water)
    assert relocate_households(c, 2, None, water)
    (move,) = c.migrations
    assert (move.host_capacity_before, move.individuals) == (26, 16)
    assert move.food_short and not move.water_short and move.first_need_year == 1
    assert (move.source_after, move.target_after) == (984, 116)
    assert sum(people.counts) == 1100
    assert tuple(wild.counts) == (481, 481)
    assert sum(pop.stock) == pytest.approx(total)
    assert pop.stock * wild.share == pytest.approx(wild_mass)
    assert move.biomass_moved == pytest.approx(0.016 * 75)
    assert move.food_carried == pytest.approx(0.016 * 100 * 0.05)
    assert [web.demography.settlement_capacity(web, site) for site in c.sites] == pytest.approx(
        capacities
    )
    assert pop.stock == pytest.approx(people.previous)
    assert pop.stock == pytest.approx(wild.previous)
    assert food == pytest.approx(sum(x.stock * x.household_food for x in c.sites))
    assert workers == pytest.approx(sum(x.trained_helpers for x in c.sites))
    assert trainees == pytest.approx(sum(x.apprentices for x in c.sites))


def test_recovery_changed_resource_or_a_generation_gap_restarts_the_shortage_clock():
    _, c, _, _ = community([(0, 1)], [1000, 100], [1000, 1000])
    source = c.sites[0]
    water = [0.8, 0.8]
    source.household_food = 0.20
    assert not relocate_households(c, 1, None, water.__getitem__)
    water[0] = 0.20
    source.household_food = 0.90
    assert not relocate_households(c, 2, None, water.__getitem__)
    # Extra refreshes and client reads cannot count as another elapsed year.
    assert not relocate_households(c, 2, None, water.__getitem__)
    assert not relocate_households(c, 30, None, water.__getitem__)
    assert relocate_households(c, 31, None, water.__getitem__)
    (move,) = c.migrations
    assert move.water_short and not move.food_short
    assert (move.first_need_year, move.year, move.individuals) == (30, 31, 50)


def test_competing_sources_share_free_places_and_foreign_hosts_are_allowed_when_domestic_full():
    web, c, _, _ = community(
        [(0, 2), (0, 3), (1, 2), (1, 3)],
        [1000, 1000, 100, 200],
        [1000, 1000, 100, 1000],
        foreign=[3],
    )
    water = [0.20, 0.20, 0.8, 0.8].__getitem__
    assert not relocate_households(c, 1, None, water)
    assert relocate_households(c, 2, None, water)
    first, second = c.migrations
    assert (first.from_region, first.to_region, first.individuals) == (0, 2, 26)
    assert first.from_civilization_id == first.to_civilization_id
    assert (second.from_region, second.to_region, second.individuals) == (1, 3, 50)
    assert second.from_civilization_id != second.to_civilization_id
    assert sum(web.demography.inhabitants(web, s) for s in c.sites) == 2300


def test_moving_households_keep_membership_without_changing_the_host_government():
    web, culture, _, _ = community([(0, 1)], [1000, 100], [1000, 1000], foreign=[1])
    source, host = culture.sites
    source.set_civic_census(
        [
            PlanetsCivilizationResidents(source.civilization_id, source.civilization_name, 625),
            PlanetsCivilizationResidents(host.civilization_id, host.civilization_name, 375),
        ]
    )
    water = [0.20, 0.80].__getitem__
    assert not relocate_households(culture, 1, None, water)
    assert relocate_households(culture, 2, None, water)
    (move,) = culture.migrations
    assert move.individuals == 50

    def counts(site):
        residents = web.demography.inhabitants(web, site)
        return {
            row.civilization_name: row.inhabitants for row in site.civic_population_at(residents)
        }

    assert counts(source) == {"Valley": 594, "Basin": 356}
    assert counts(host) == {"Valley": 31, "Basin": 119}
    assert host.civilization_name == "Basin"


@pytest.mark.parametrize(
    "barrier", ["water", "pantry", "no residents", "other species", "wrong habitat"]
)
def test_incompatible_or_undersupplied_destination_cannot_host(barrier):
    _, c, _, rows = community(
        [(0, 1)], [1000, 100], [1000, 1000], wet=[1] if barrier == "wrong habitat" else []
    )
    a, b = c.sites
    a.household_food = 0.10
    if barrier == "pantry":
        b.household_food = 0.54
    if barrier == "no residents":
        rows[0].counts[1] = 0
    if barrier == "other species":
        b.species_id = 45
    water = [0.8, 0.39 if barrier == "water" else 0.8]
    for y in range(1, 4):
        assert not relocate_households(c, y, {0}, water.__getitem__)
    assert not c.migrations


@pytest.mark.parametrize("index", [0, 1, 2])
def test_shared_drought_histories_balance_local_changes_before_and_after_moves(index):
    fixture = json.loads(VECTOR.read_text())
    case = fixture["scenarios"][index]
    session = PlanetsSession.create(fixture["starter"], fixture["seed"])
    start = session.opening_year
    region = case["region"]
    culture = session.world.food_web.societies
    moves = []
    deaths = []
    culture.residents_migrated.append(moves.append)
    culture.drought_survival_observed.append(deaths.append)
    session.trigger_disaster("megadrought", region)
    for step in case["observations"]:
        session.advance_to(start + step["year"])
        assert session.inspect_region(region).settlements[0].inhabitants == step["inhabitants"]
    assert session.age_years == start + fixture["duration"]
    assert not session.exchanges
    related = [m for m in moves if region in (m.from_region, m.to_region)]
    for actual, row in zip(related, case["receipts"], strict=True):
        for key, value in row.items():
            v = getattr(actual, key)
            if key in ("year", "first_need_year"):
                assert v - start == value
            elif isinstance(value, float):
                assert v == pytest.approx(value, rel=1e-12, abs=1e-19)
            else:
                assert v == value
    incoming = sum(r.individuals for r in related if r.to_region == region)
    outgoing = sum(r.individuals for r in related if r.from_region == region)
    assert (incoming, outgoing) == (case["arrived"], case["departed"])
    dead = [r for r in deaths if r.region == region]
    assert len(dead) == fixture["duration"]
    assert (sum(r.food_deaths for r in dead), sum(r.water_deaths for r in dead)) == (
        case["food_deaths"],
        case["water_deaths"],
    )
    assert (
        case["opening_population"]
        + case["background_net"]
        + incoming
        - outgoing
        - case["food_deaths"]
        - case["water_deaths"]
        == case["closing_population"]
    )


@pytest.mark.parametrize(
    "prior,model",
    [
        ("planets-coastal/8", PlanetsSession.MODEL),
        ("planets-coastal/8-original-weathering", PlanetsSession.ORIGINAL_MODEL),
    ],
)
def test_old_saves_pending_and_completed_departures_replay_without_recorded_player_orders(
    prior, model
):
    original = PlanetsSession.create("earth-modern", 58104, model=model)
    original.trigger_disaster("megadrought", 5516)
    opening = original.opening_year
    original.advance_to(opening + 1)
    saved = io.BytesIO()
    original.save(saved)
    recipe = json.loads(saved.getvalue())
    assert len(recipe["actions"]) == 1
    recipe["model"] = prior
    resumed = PlanetsSession.load(io.BytesIO(json.dumps(recipe).encode()))
    assert resumed.upgraded_from_model == prior and resumed.replay_model == model
    original.advance_to(opening + 40)
    rewind = original.replay_to(opening + 3)
    for other in (rewind, resumed):
        other.advance_to(opening + 40)
        assert (
            other.world.food_web.societies.migrations
            == original.world.food_web.societies.migrations
        )
        assert other.snapshot() == original.snapshot()
