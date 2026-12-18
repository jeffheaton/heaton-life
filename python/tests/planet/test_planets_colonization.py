"""Migration to new territory on the civilian clock (spec/planets.md)."""

import numpy as np
import pytest

from heaton_life.planet import PlanetConfig
from heaton_life.planet.simulator.ecology import PlanetsEcology
from heaton_life.planet.simulator.food_web import PlanetsFoodWeb
from heaton_life.planet.simulator.migration import found_outpost
from heaton_life.planet.simulator.population import PopulationCohort
from heaton_life.planet.simulator.range_expansion import expand_ranges, has_range_sources


def farm(*, wet=False, shared=False, sectors=4):
    web = PlanetsFoodWeb.with_coastal_communities(PlanetConfig(bands=2, sectors=sectors), 7)
    web.year = 100
    web.waterline = web.last_waterline = 0
    web.elevation[:] = -0.01 if wet else 1
    web.exposed[:] = web.light[:] = 1
    web.stone_trial.relief[:] = 2
    web.diversity.moisture[:] = web.diversity.warmth[:] = 1
    web.algal_rate[:] = 1
    opening = 100 * web.founder_stock
    if wet:
        body = web.hunters[0]
        body.catch_rate[:] = 0.7
        web.grazer_opening[:] = opening
        for food in (web.grazers, web.algae):
            food.established[:] = True
            food.stock[:] = opening
    else:
        body = web.diversity.animals[-1]
        body.suitability[:] = 0.3
        plants = web.shore.plants.population
        plants.established[:] = True
        plants.stock[:] = opening
    body.species_id = 42
    pop = body.population
    pop.stock[0] = pop.local_growth[0] = 10 * web.founder_stock
    pop.raw_occupied = pop.count = 1
    pop.established[0] = pop.present[0] = True
    row = PopulationCohort(pop, body.species_id, body.group, body.group, body.body_size)
    row.counts[0] = 1000
    row.previous[0] = pop.stock[0]
    row.scale = np.zeros(web.region_count)
    row.scale[0] = 1000 / pop.stock[0]
    web.demography.cohorts[pop] = [row]
    if shared:
        other = PopulationCohort(pop, 73, "Wild", body.group, body.body_size)
        other.counts[0] = 300
        other.share = np.full(web.region_count, 0.25)
        row.share = 1 - other.share
        web.demography.cohorts[pop].append(other)
    slot = 0 if wet else body.culture_slot * web.region_count
    home = web.societies.add(slot, 0, body.species_id, body.group)
    home.stock = pop.stock[0]
    home.current_level = home.local_level = 3
    home.nursery = home.stock
    home.reserve = home.managed_harvest = home.trained_helpers = 0.2 * home.stock
    home.apprentices = 0.01 * home.stock
    home.household_food = 0.75
    return web, home, body, row


@pytest.mark.parametrize("shared", [False, True])
def test_arrival_moves_whole_households_and_does_not_grant_establishment(shared):
    web, home, body, row = farm(shared=shared)
    pop = body.population
    original, reserve, seed = home.stock, home.reserve, home.nursery
    first = web.neighbors[0][0]
    found_outpost(web, home)
    (move,) = web.societies.migrations
    assert move.is_founding and move.to_region == first and move.target_before == 0
    assert move.individuals == row.counts[first] == 80 and row.counts[0] == 920
    moved = original * (0.75 if shared else 1) * 0.08
    assert move.biomass_moved == moved
    away = web.societies.settlements[-1]
    assert home.stock == pop.stock[0] == original - moved
    assert away.stock == pop.stock[first] == moved
    assert pop.local_growth[0] == original - moved
    assert pop.present[first] and not pop.established[first] and not pop.local_growth[first]
    assert row.scale[first] == row.scale[0]
    assert away.civilization is home.civilization
    assert away.current_level == away.knowledge_level == 0
    assert away.stock * away.household_food == pytest.approx(move.food_carried)
    assert home.trained_helpers + away.trained_helpers == pytest.approx(0.2 * original)
    assert home.apprentices + away.apprentices == pytest.approx(0.01 * original)
    assert home.nursery + away.nursery / 0.85 == pytest.approx(seed)
    assert home.reserve + away.reserve / 0.8 == pytest.approx(reserve)
    if shared:
        wild = web.demography.cohorts[pop][-1]
        assert wild.counts[0] == 300 and wild.counts[first] == 0
        assert wild.share[0] * pop.stock[0] == pytest.approx(0.25 * original)
        assert wild.share[first] == 0 and row.share[first] == 1
    web.year += 99
    found_outpost(web, home)
    assert len(web.societies.migrations) == 1
    web.year += 1
    found_outpost(web, home)
    assert len(web.societies.migrations) == 2


def test_no_departure_when_no_site_is_safe_or_supplies_would_run_short():
    web, home, body, row = farm()
    original = (home.stock, home.reserve, home.nursery, row.counts[0])
    occupied, resident, barren = web.neighbors[0]
    web.societies.add(home.slot + occupied, occupied, 99, "Wild")
    row.counts[resident] = 1
    web.shore.plants.population.established[barren] = False
    found_outpost(web, home)
    assert not web.societies.migrations
    assert home.last_departure_year == -1
    assert (home.stock, home.reserve, home.nursery, row.counts[0]) == original
    web.shore.plants.population.established[barren] = True
    home.reserve = 0.12 * home.stock * body.upkeep
    found_outpost(web, home)
    assert not web.societies.migrations
    assert home.last_departure_year == -1 and web.societies.at(home.slot + barren) is None
    home.reserve = original[1]
    found_outpost(web, home)
    (move,) = web.societies.migrations
    assert move.to_region == barren


def test_gap_requires_freight_and_charges_two_legs():
    web, home, body, _ = farm()
    web.elevation[web.neighbors[0]] = -0.01
    reserve = home.reserve
    found_outpost(web, home)
    home.current_level = 7
    found_outpost(web, home)
    assert not web.societies.migrations
    home.food_for_trade = 0.1
    found_outpost(web, home)
    (move,) = web.societies.migrations
    assert move.to_region not in web.neighbors[0]
    assert web.depth_at(move.to_region) == 0
    assert home.reserve == reserve - move.biomass_moved * body.upkeep


def voyage(level, distance, *, transit=0.125, depth=0.125, freight=True):
    # A single channel bends from 0 through 8, 9, ... around a dry headland.
    web, home, hunter, row = farm(wet=True, sectors=8)
    target = 7 + distance
    web.elevation[:] = 0.25
    web.elevation[0] = -0.125
    web.elevation[8:target] = -transit
    web.elevation[target] = -depth
    hunter.catch_rate[8:target] = 0
    home.current_level = level
    home.food_for_trade = 0.1 if freight else 0
    return web, home, hunter, row, target


@pytest.mark.parametrize("deficit,source,rate", [(0.2, 100, 1), (0.1, 1.1, 1), (0.1, 100, 0)])
def test_marginal_shelf_needs_cargo_space_surplus_and_regrowth(deficit, source, rate):
    web, home, _, _, target = voyage(3, 1)
    web.algae.stock[0] = source * web.founder_stock
    web.algae.stock[target] = (1 - deficit) * web.founder_stock
    web.algal_rate[target] = rate
    opening = web.algae.stock.copy()
    found_outpost(web, home)
    assert not web.societies.migrations
    np.testing.assert_array_equal(web.algae.stock, opening)


def test_founding_feed_is_paid_once_and_never_counts_as_a_local_harvest():
    web, home, _, _, target = voyage(3, 1)
    unit = web.founder_stock
    web.algae.stock[target] = 0.9 * unit
    web.algae.local_growth[0] = web.shore.algal_surplus[0] = unit
    found_outpost(web, home)
    away = web.societies.at(target)
    assert away.founding_feed / unit == pytest.approx(0.11)
    assert web.algae.stock[0] / unit == pytest.approx(100 - 0.11 / 0.8)
    assert web.algae.local_growth[0] / unit == pytest.approx(1 - 0.11 / 0.8)
    assert web.shore.algal_surplus[0] == web.algae.local_growth[0]
    assert web.algae.stock[target] == 0.9 * unit
    away.nursery = 0.01 * unit
    for left in (1, 0):
        previous = away.nursery
        web._feed_new_nursery(away, True)
        assert away.nursery > previous
        assert away.feed_rounds == left
        assert away.managed_harvest == away.local_level == 0
    assert away.founding_feed == 0
    previous = away.nursery
    web._feed_new_nursery(away, True)
    assert away.nursery == previous


@pytest.mark.parametrize("level,reach", [(3, 2), (5, 3), (7, 4), (9, 6)])
def test_swimmers_pay_for_every_leg_and_cannot_exceed_their_range(level, reach):
    web, home, hunter, row, target = voyage(level, reach + 1)
    found_outpost(web, home)
    assert not web.societies.migrations
    assert row.counts[0] == 1000

    web, home, hunter, row, target = voyage(level, reach)
    reserve = home.reserve
    found_outpost(web, home)
    (move,) = web.societies.migrations
    assert move.to_region == target and move.individuals == row.counts[target] == 80
    assert home.reserve == pytest.approx(reserve - reach * 0.5 * move.biomass_moved * hunter.upkeep)


@pytest.mark.parametrize(
    "level,distance,transit,depth,freight,reachable",
    [
        (9, 2, 0.0, 0.125, True, False),  # land breaks the route
        (9, 2, 0.125, 0.125, False, False),
        (4, 2, 0.5, 0.125, True, False),
        (5, 2, 0.5, 0.125, True, True),
        (9, 2, 0.125, 0.5, True, False),
        (9, 1, 0.125, 0.2, True, False),
        (3, 1, 0.125, 0.199, False, True),
    ],
)
def test_swimmers_need_a_connected_channel_and_a_shallow_destination(
    level, distance, transit, depth, freight, reachable
):
    web, home, _, _, target = voyage(level, distance, transit=transit, depth=depth, freight=freight)
    found_outpost(web, home)
    assert [m.to_region for m in web.societies.migrations] == ([target] if reachable else [])


@pytest.mark.parametrize("established", [False, True])
def test_expedition_joins_local_residents_without_free_food_growth_or_advancement(established):
    web, home, hunter, row, target = voyage(3, 1)
    pop = hunter.population
    local = (3 if established else 1.5) * web.founder_stock
    growth = 1.1 * web.founder_stock
    pop.stock[target] = row.previous[target] = local
    pop.local_growth[target] = growth
    pop.present[target] = True
    pop.established[target] = established
    pop.raw_occupied += 1
    pop.count += int(established)
    row.counts[target] = 40
    row.scale[target] = 40 / local
    found_outpost(web, home)
    (move,) = web.societies.migrations
    away = web.societies.settlements[-1]
    assert (move.target_before, move.individuals, move.target_after) == (40, 80, 120)
    assert row.counts[target] == 120 and row.counts.sum() == 1040
    assert away.civilization is home.civilization
    assert away.stock == pop.stock[target] == local + move.biomass_moved
    assert web.demography.settlement_capacity(web, away) == pytest.approx(120)
    assert away.stock * away.household_food == pytest.approx(move.food_carried)
    assert pop.local_growth[target] == growth and pop.established[target] == established
    assert away.current_level == away.local_level == away.knowledge_level == 0


def test_founding_cannot_displace_a_town_or_absorb_another_species():
    web, home, hunter, row = farm(wet=True, shared=True)
    occupied, mixed, barren = web.neighbors[0]
    web.societies.add(occupied, occupied, 42, hunter.group)
    hunter.population.stock[mixed] = web.founder_stock
    row.counts[mixed] = 40
    other = web.demography.cohorts[hunter.population][1]
    other.counts[mixed] = 10
    hunter.catch_rate[barren] = 0
    found_outpost(web, home)
    assert not web.societies.migrations
    assert (row.counts[mixed], other.counts[mixed]) == (40, 10)


def test_swimmers_must_eat_local_prey_then_demonstrate_their_tools():
    web, home, hunter, _ = farm(wet=True)
    found_outpost(web, home)
    (move,) = web.societies.migrations
    i = move.to_region
    away = web.societies.settlements[-1]
    assert web.depth_at(i) > 0
    web.grazers.established[i] = False
    web._grow_outpost(away, hunter, None)
    assert away.stock == move.biomass_moved
    web.grazers.established[i] = True
    prey = web.grazers.stock[i]
    for _ in range(8):
        web._grow_outpost(away, hunter, None)
        if hunter.population.established[i]:
            break
    assert hunter.population.established[i] and web.grazers.stock[i] < prey
    ration = away.stock * hunter.upkeep
    web._tend_nursery(away, hunter, None, ration)
    assert away.working_tool_uses == 1 and away.local_level == 0
    web.crevices[i].mature_sheltered = 10 * web.founder_stock
    web.crevices[i].access = 0.8
    web._tend_nursery(away, hunter, None, ration)
    assert away.working_tool_uses == 2 and away.tool_harvest > 0 and away.local_level == 1
    assert away.productive_harvests == 0
    for _ in range(2):
        web._tend_nursery(away, hunter, None, ration)
    assert away.successful_teams == away.local_level == 2
    assert away.productive_harvests == 0


def foragers(*, shared=False):
    web, site, animal, cohort = farm(shared=shared)
    plants = web.shore.plants.population
    plants.count = plants.raw_occupied = web.region_count
    plants.present[:] = web.shore.plants.suitable[:] = True
    site.current_level = site.local_level = site.peak_level = 1
    return web, site, animal, cohort


def test_foragers_pay_for_living_migrants_before_farming_without_granting_a_town():
    web, site, animal, row = foragers()
    pop = animal.population
    plants = web.shore.plants.population
    arrival = web.neighbors[0][0]  # First tie across the longitude seam.
    residents, stock = int(row.counts[0]), pop.stock[0]
    food, staff, trainees = plants.stock[arrival], site.trained_helpers, site.apprentices
    sent = []
    web.land_dispersed.append(lambda *args: sent.append(args))
    assert has_range_sources(web)
    assert expand_ranges(web, 600) == (True, True)
    assert web.year == 100
    (event,) = sent
    travelers = int(residents * animal.movement_rate)
    mass = stock * (travelers / residents)
    assert event == (600, animal.species_id, 0, arrival, mass)
    assert row.counts[arrival] == travelers
    assert row.counts.sum() == residents
    assert pop.stock.sum() == pytest.approx(stock)
    assert site.stock == pop.stock[0] == stock - mass
    assert row.scale[arrival] == row.scale[0]
    assert row.previous[arrival] == mass and row.previous[0] == stock - mass
    assert plants.stock[arrival] == food - mass * animal.upkeep / web.grazing_yield
    assert pop.present[arrival] and not pop.established[arrival]
    assert pop.local_growth[arrival] == 0
    assert web.societies.settlements == [site]
    assert site.trained_helpers == staff * (1 - travelers / residents)
    assert site.apprentices == trainees * (1 - travelers / residents)


@pytest.mark.parametrize("stocked_nursery,productive", [(True, True), (False, True), (True, False)])
def test_foragers_need_working_nursery_and_regrowth_on_sparse_land(stocked_nursery, productive):
    web, home, animal, row = foragers()
    shore = web.shore
    plants = shore.plants.population
    target = web.neighbors[0][0]
    assert expand_ranges(web, 600) == (True, True)
    assert row.counts[target] == 120

    # After migration the home farm can teach tending. Block further journeys.
    animal.suitability[:] = 0
    animal.suitability[target] = 0.3
    home.local_level = home.current_level = home.peak_level = 3
    home.managed_crop = True
    if not stocked_nursery:
        home.nursery = 0
    opening = plants.stock[target] = 7.5 * web.founder_stock
    shore.forage_rate[target] = 0.4
    shore.forage_budget[target] = 2 * web.founder_stock if productive else 0
    assert expand_ranges(web, 1100) == (True, False)
    assert not animal.population.is_established(target)
    assert shore.forage_ceiling[target] == (opening if stocked_nursery else 0)
    remaining = plants.stock[target]
    assert remaining == pytest.approx(opening * (0.78 if stocked_nursery else 0.90))

    # Only a tended patch with new production can supply a full second meal.
    assert expand_ranges(web, 1600) == (True, False)
    restored = stocked_nursery and productive
    second = opening if restored else remaining
    assert plants.stock[target] == pytest.approx(second * (0.78 if stocked_nursery else 0.90))
    assert animal.population.is_established(target) == restored
    assert web.societies.settlements == [home]


def test_seed_patch_uses_moisture_and_does_not_relay_incoming_seeds():
    web, site, animal, _ = foragers(shared=True)
    plants = web.shore.plants.population
    plants.established[1:] = plants.present[1:] = False
    plants.stock[1:] = 0
    plants.count = plants.raw_occupied = 1
    web.shore.plant_production[:] = 10 * web.founder_stock
    web.diversity.moisture[web.neighbors[0]] = [0.7, 0.6, 0.9]
    sent = []
    web.plant_dispersed.append(lambda *args: sent.append(args))
    opening = plants.stock[0]
    offer = 0.04 * web.shore.plant_production[0]
    assert expand_ranges(web, 600) == (True, False)
    assert sent == [(600, 0, 4, offer, 0.98 * offer)]
    assert plants.stock[0] == opening - offer
    assert plants.stock[4] == 0.98 * offer
    assert plants.raw_occupied == 2 and plants.count == 1
    assert not plants.established[4] and not plants.local_growth[4]
    assert animal.population.stock[0] == site.stock


def test_ordinary_wildlife_must_reach_dry_food_and_cannot_donate_shared_stock():
    web, site, animal, row = foragers()
    site.peak_level = site.local_level = site.current_level = 0
    web.elevation[web.neighbors[0]] = -0.01
    assert expand_ranges(web, 600) == (False, False)
    web.elevation[1] = 1
    assert expand_ranges(web, 1600) == (True, True)
    assert row.counts[1] == int(1000 * 0.5 * animal.movement_rate)
    web, site, _, row = foragers(shared=True)
    assert expand_ranges(web, 600) == (False, False)
    assert row.counts[0] == 1000 and site.last_departure_year == -1


@pytest.mark.parametrize(
    "depth,level,reachable",
    [(0.20, 1, True), (0.201, 1, False), (0.20, 3, True), (0.201, 4, False), (1, 5, True)],
)
def test_shallow_crossings_and_longer_funded_trips(depth, level, reachable):
    web, site, animal, row = foragers()
    site.current_level = site.local_level = level
    site.food_for_trade = 0.1
    web.elevation[web.neighbors[0]] = -depth
    assert expand_ranges(web, 600) == (reachable, reachable)
    if not reachable:
        assert row.counts[0] == row.counts.sum() == 1000
    elif level < 3:
        assert row.counts[2] == int(1000 * animal.movement_rate / 2)
        assert not web.societies.migrations
    else:
        (move,) = web.societies.migrations
        assert move.to_region == 2 and move.individuals == 80


def test_movement_is_independent_of_observer_steps_and_stops_after_no_transfer():
    def replay(chunks):
        web, _, animal, row = foragers()
        world = PlanetsEcology(PlanetConfig(bands=2, sectors=4), 7, food_web=web)
        world._range_origin = web.year
        world._next_range = web.year + 500
        events = []
        web.land_dispersed.append(lambda *args: events.append(args))
        for year in chunks:
            world.advance_to(year)
        assert web.year == 100 and world.next_civilization_year > 1_000_000
        assert world._next_range > 1_000_000
        return events, tuple(row.counts), tuple(animal.population.stock)

    expected = replay([50_100])
    assert expected[0][0][0] == 600
    assert expected[0][1][0] == 1100
    assert replay([599, 600, 601, 1099, 1100, 2001, 5010, 5100, 50_100]) == expected


def test_only_later_local_feeding_can_establish_a_foraging_population():
    web, _, animal, row = foragers()
    pop = animal.population
    target = web.neighbors[0][0]
    plants = web.shore.plants.population
    assert expand_ranges(web, 600)[0]
    assert pop.present[target] and not pop.established[target]
    opening, food = row.counts[target], plants.stock[target]
    # Isolate the first patch from any further movement, then remove food.
    animal.suitability[:] = 0
    animal.suitability[target] = 0.3
    plants.stock[target] = web.founder_stock
    assert expand_ranges(web, 1100) == (False, False)
    assert row.counts[target] == opening and not pop.established[target]
    plants.stock[target] = food
    stock = pop.stock[target]
    assert expand_ranges(web, 1600) == (True, False)
    assert pop.established[target]
    growth = pop.stock[target] - stock
    assert row.counts[target] == opening + int(growth * row.scale[target] + 0.5)
    assert (food - plants.stock[target]) * web.grazing_yield == pytest.approx(
        growth + stock * animal.upkeep
    )


def test_workshop_and_range_review_share_one_current_sample_without_duplicate_network_reports():
    web, _, animal, row = foragers()
    world = PlanetsEcology(PlanetConfig(bands=2, sectors=4), 7, food_web=web)
    row.intelligent = True
    world._range_origin = web.year
    world._next_range = web.year + 500
    world.advance_to(600)
    count = len(world.biosphere_history)
    world.advance_to(800)
    assert len(world.biosphere_history) == count
    assert world.biosphere_history[-1].year == 800
    reports = []
    world._observe_digital_network = reports.append

    def workshop(year):
        world._workshops.clear()
        world._record_biosphere(year)

    from heaton_life.planet.simulator.ecology import _WorkshopClock

    world._advance_workshops = workshop
    world._workshops[1] = _WorkshopClock(1100, 1, 0)
    world.advance_to(1100)
    assert reports == [1100]
    assert world.biosphere_history[-1].year == 1100
    assert world.biosphere_history[-1].intelligent_population == row.counts.sum()
    assert animal.population.count > 1


@pytest.mark.parametrize("only", [0, 3, 7])
@pytest.mark.parametrize("status", ["arrive", "establish", "lost", "refuge"])
def test_local_population_commit_matches_full_review(only, status):
    def review(local):
        web, _, animal, _ = foragers()
        pop = animal.population
        incumbent = status in ("lost", "refuge")
        pop.present[:] = pop.established[:] = False
        pop.stock[:] = pop.local_growth[:] = 0
        pop.present[only] = pop.established[only] = incumbent
        pop.count = pop.raw_occupied = int(incumbent)
        pop.stock[only] = 0.5 * web.viable_stock if incumbent else 2 * web.founder_stock
        if status == "establish":
            pop.local_growth[only] = web.founder_stock
        other = (only + 1) % web.region_count
        # A second patch still awaiting its own review must not change.
        if local:
            pop.stock[other] = pop.local_growth[other] = 2 * web.founder_stock
        events = []
        web.land_species_changed.append(lambda event: events.append((event.region, event.kind)))
        web.commit(
            pop,
            web.shore.grazers.loss,
            land_animal=animal,
            only_region=only if local else None,
            drought_refuges=(only, other) if status == "refuge" else (),
        )
        assert not pop.present[other]
        assert pop.stock[other] == (2 * web.founder_stock if local else 0)
        return pop.count, pop.raw_occupied, pop.stock[only], pop.present[only], events

    assert review(True) == review(False)
