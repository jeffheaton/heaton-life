"""Full ecology harvests on land. Mirrored by PlanetsFieldHarvestTests.cs."""

import pytest

from heaton_life.planet import PlanetConfig, PlanetsSession, RegionalOpening
from heaton_life.planet.simulator.survey import _open_workshop

BOUNDARY = 4_001_000_000
FOUNDER = 0.0001 / 8


def _harvest(*, plants=1, crop=True, level=3, competitor=False, lapsed=False, pantry=None):
    # Only region zero has wild plants, so total gross growth belongs to that patch.
    config = PlanetConfig(
        seed=7,
        bands=2,
        sectors=4,
        water_inventory=0.1,
        opening=RegionalOpening(BOUNDARY - 1, [0.5, 0.1, 0.1, -0.5, 0.1, 0.1, 0.1, 0.1]),
    )
    session = PlanetsSession.create(config, 7)
    web = session.world.food_web

    def populate(pop, units):
        pop.stock[0] = pop.local_growth[0] = units * FOUNDER
        pop.present[0] = pop.established[0] = True
        pop.raw_occupied = pop.count = 1

    def farm(group, species_id, units):
        animal = next(a for a in web.diversity.animals if a.group == group)
        animal.species_id = species_id
        populate(animal.population, units)
        site = web.societies.add(animal.culture_slot * 8, 0, species_id, group)
        site.stock = site.nursery = animal.population.stock[0]
        site.reserve = site.managed_harvest = site.trained_helpers = 0.2 * site.stock
        site.managed_crop = crop
        site.productive_harvests = site.working_tool_uses = site.successful_teams = 2
        site.local_level = level
        web.societies.report(BOUNDARY - 1, site, level, "Surveyed farm.")
        return site

    if plants:
        populate(web.shore.plants.population, plants)
    site = farm("Mammals", 42, 10)
    if pantry is not None:
        site.household_food = pantry
        site.managed_harvest = site.stock
    if lapsed:
        site.local_level = 2
        site.productive_harvests = 0
        web.societies.report(BOUNDARY - 1, site, 2, "Farming lapsed.")
    if competitor:
        farm("Birds", 43, 30)
    # This season's rain must be applied before deciding which stands are tended.
    web.diversity.moisture[0] = 0
    session.advance_to(BOUNDARY)
    return session, web, site


@pytest.mark.parametrize("crop", [True, False])
def test_working_farm_cultivates_after_wild_growth_is_eaten(crop):
    _, web, site = _harvest(crop=crop)
    shore = web.shore
    assert shore.plant_growth > 0
    assert shore.plant_production[0] == 0
    assert shore.plants.population.stock[0] < FOUNDER
    # No wild supplement is available. The field can still grow from its own stock.
    opening = 10 * FOUNDER
    cultivated = 0.8 * opening * site.energy_access * min(1, 2 * web.diversity.moisture[0])
    assert site.farm_feed == pytest.approx(cultivated, abs=1e-15)
    assert shore.field_budget[0] == pytest.approx(
        shore.forage_budget[0] - shore.plant_growth - cultivated, abs=1e-15
    )
    nursery = opening + site.broodstock_added
    growth = cultivated * (1 if crop else 0.4) - nursery * (0.06 if crop else 0.08)
    assert site.managed_harvest == pytest.approx(nursery + growth - opening, abs=1e-15)
    assert site.nursery == pytest.approx(opening, abs=1e-15)
    assert site.field_tending == pytest.approx(0.007 * opening, abs=1e-15)
    assert site.current_level >= 3


def test_sparse_roots_are_protected_through_both_grazing_and_organized_gathering():
    # Below one patch. Too little stock to send even one viable seed to a neighbor.
    _, web, site = _harvest(plants=0.05)
    shore = web.shore
    bloom = web.seasonal_front.offered if web.seasonal_front else 0
    before = 0.94 * 0.05 * FOUNDER + shore.plant_growth - bloom
    accessible = before * (before / FOUNDER)
    assert shore.tended[0]
    assert 0 < shore.plants_eaten <= 0.22 * accessible
    assert site.cooperative_catch > 0
    remaining = shore.plants.population.stock[0]
    assert before - accessible <= remaining < before - shore.plants_eaten
    assert shore.plants.population.local_growth[0] == pytest.approx(remaining, abs=1e-15)

    # An animal pen alone does not protect nearby roots.
    _, pens, _ = _harvest(plants=0.05, crop=False)
    assert not pens.shore.tended[0]
    assert pens.shore.plants_eaten > 0.22 * accessible
    assert pens.shore.plants.population.stock[0] < remaining


def test_fed_growers_take_only_new_growth_and_resume_foraging_during_a_shortage():
    _, fed, site = _harvest(pantry=0.55)
    _, hungry, _ = _harvest(pantry=0.54)
    assert fed.shore.forage_ceiling[0] > 0
    assert hungry.shore.forage_ceiling[0] == 0
    # All preexisting vegetation stays in place when the field covers maintenance.
    plants = fed.shore.plants.population.stock[0]
    assert plants >= FOUNDER
    assert hungry.shore.plants.population.stock[0] < FOUNDER
    assert 0 < fed.shore.plants_eaten < hungry.shore.plants_eaten
    assert site.managed_harvest > 0


def test_previous_and_projected_harvest_must_both_cover_needs_after_tending():
    _, web, site = _harvest(plants=0)
    animal = next(a for a in web.diversity.animals if a.group == "Mammals")
    site.household_food = 1
    site.nursery = site.managed_harvest = site.stock
    assert web.provisioned_growers(animal, 0, site.stock, site.stock)
    # Liquidating excess seed is not production.
    site.nursery = 2 * site.stock
    assert not web.provisioned_growers(animal, 0, site.stock, 0)
    site.nursery = site.stock
    # A previous harvest just covering upkeep before field labor was insufficient.
    site.managed_harvest = animal.upkeep * site.stock / 0.4
    assert site.field_tending > 0
    assert not web.provisioned_growers(animal, 0, site.stock, site.stock)


def test_a_proven_crop_can_restart_without_wild_plants():
    _, web, site = _harvest(plants=0, lapsed=True)
    assert web.shore.plant_growth == 0
    assert site.managed_harvest > 0
    assert site.productive_harvests == 1
    assert site.current_level == 2
    web.work_between_harvests(BOUNDARY + 100, 0.2, [site])
    assert site.managed_harvest > 0
    assert site.productive_harvests == 2
    assert site.current_level >= 3
    assert web.shore.plants.population.stock[0] == 0


def test_lapsed_crop_earns_its_second_harvest_without_public_works():
    session, web, site = _harvest(plants=0, lapsed=True)
    assert site.industry.public_works == 0
    assert site.current_level == 2 and site.productive_harvests == 1
    assert site.managed_harvest > 0
    assert web.shore.plants.population.stock[0] == 0
    session.advance_to(BOUNDARY + 100)
    assert site.productive_harvests == 2
    assert site.current_level >= 3
    assert site.managed_harvest > 0
    assert web.shore.plants.population.stock[0] == 0


def test_sparse_wild_plants_do_not_block_a_proven_crop_from_restarting():
    session, web, site = _harvest(plants=2, lapsed=True)
    assert web.shore.plant_growth > 0
    assert site.managed_harvest > 0
    assert site.productive_harvests == 1
    assert site.current_level == 2
    session.advance_to(BOUNDARY + 100)
    assert site.productive_harvests == 2
    assert site.current_level >= 3


def test_only_proven_crops_can_farm_without_wild_plants():
    _, _, beginner = _harvest(plants=0, level=2)
    _, _, pens = _harvest(plants=0, crop=False)
    assert beginner.managed_harvest == pens.managed_harvest == 0
    _, web, site = _harvest(plants=0)
    assert site.managed_harvest > 0 and web.can_cultivate_seed(site)
    site.nursery = 0
    assert not web.can_cultivate_seed(site)
    site.nursery = site.stock
    site.trained_helpers = 0
    assert not web.can_cultivate_seed(site)
    site.trained_helpers = 0.2 * site.stock
    web.diversity.moisture[0] = 0
    assert not web.can_cultivate_seed(site)
    web.work_between_harvests(BOUNDARY + 100, 0.2, [site])
    assert site.managed_harvest == site.farm_feed == 0


def test_empty_patches_still_limit_total_field_production():
    _, single, first = _harvest(plants=0)
    budget = single.shore.field_budget[0] + first.farm_feed
    _, web, site = _harvest(plants=0, competitor=True)
    birds = next(s for s in web.societies.settlements if s.species_id == 43)
    assert birds.farm_feed == pytest.approx(budget, abs=1e-15)
    assert web.shore.field_budget[0] == site.farm_feed == site.managed_harvest == 0


def test_field_rations_support_work_without_becoming_extra_breeding_stock():
    def residents(web):
        animal = next(a for a in web.diversity.animals if a.group == "Mammals")
        return sum(animal.population.stock)

    _, sparse, site = _harvest()
    assert site.managed_harvest > 0 and site.paid_labor > 0
    assert residents(sparse) == pytest.approx(10 * FOUNDER, abs=1e-15)
    _, plentiful, _ = _harvest(plants=20)
    assert residents(plentiful) > 10 * FOUNDER


def test_only_the_supplement_comes_from_wild_plants():
    _, control, lapsed = _harvest(plants=10, level=2)
    _, web, site = _harvest(plants=10)
    assert lapsed.farm_feed == 0
    standing = control.shore.plants.population.stock[0]
    gathered = 0.15 * (standing - FOUNDER)
    assert gathered > 0
    cultivated = control.shore.field_budget[0] - web.shore.field_budget[0]
    assert cultivated > 0
    assert site.farm_feed == pytest.approx(cultivated + gathered, abs=1e-15)
    assert web.shore.plants.population.stock[0] == pytest.approx(standing - gathered, abs=1e-15)


@pytest.mark.parametrize(
    "rations, pantry, moisture, harvests, gather",
    [
        (1.00, 0.55, 0.30, 2, False),
        (0.99, 0.55, 0.30, 2, True),
        (1.00, 0.54, 0.30, 2, True),
        (1.00, 0.55, 0.10, 2, True),
        (1.00, 0.55, 0.30, 1, True),
    ],
)
def test_only_a_secure_farm_skips_the_wild_supplement(rations, pantry, moisture, harvests, gather):
    _, web, site = _harvest(plants=10)
    animal = next(a for a in web.diversity.animals if a.group == "Mammals")
    stock = animal.population.stock[0]
    site.nursery = stock
    site.reserve = rations * (stock * (animal.upkeep + animal.added_development_cost))
    site.household_food = pantry
    site.productive_harvests = harvests
    web.diversity.moisture[0] = moisture
    plants = web.shore.plants.population
    before = plants.stock[0]
    assert before > FOUNDER and plants.established[0]

    web.work_between_harvests(BOUNDARY + 100, 0.2, [site])
    capacity = 0.8 * stock * site.energy_access
    cultivated = capacity * (2 * moisture)
    supplement = min(0.15 * (before - FOUNDER), capacity - cultivated) if gather else 0
    assert cultivated > 0
    assert site.farm_feed == pytest.approx(cultivated + supplement, abs=1e-15)
    assert plants.stock[0] == pytest.approx(before - supplement, abs=1e-15)


def test_dry_workshop_can_collect_crop_residue_without_wild_plants():
    _, web, site = _harvest(plants=0)
    site.industry._message_shift_year = BOUNDARY
    _open_workshop(site, 6)
    # A pending ceramic order requires a kiln even if native metal is abundant.
    kiln = site.industry.configure_metalworking(0)
    kiln.requested_year = BOUNDARY
    kiln.quoted_insulation = 0.01 * site.stock
    web.work_between_harvests(BOUNDARY + 100, 0.2, [site])
    assert 0 < kiln.fuel_gathered <= 0.15 * site.managed_harvest
    plants = web.shore.plants.population
    assert plants.stock[0] == plants.local_growth[0] == 0


def test_two_farms_cannot_spend_the_same_regional_allowance():
    _, web, site = _harvest(competitor=True)
    shore = web.shore
    # Birds feed first, even though the mammal settlement was registered first.
    birds = next(s for s in web.societies.settlements if s.species_id == 43)
    assert birds.farm_feed == pytest.approx(shore.forage_budget[0] - shore.plant_growth, abs=1e-15)
    assert birds.managed_harvest > 0
    assert shore.field_budget[0] == 0
    assert site.farm_feed == site.managed_harvest == site.paid_labor == 0
    assert site.current_level < 3


def _trained_crew(web, site):
    web.societies.report(BOUNDARY, site, 7, "Working town.")
    site.industry._message_shift_year = BOUNDARY
    _open_workshop(site, 7)
    site.apprentices = 0.02 * site.stock
    site.renew_farming(BOUNDARY)
    assert site.renewal_surplus > 0.01
    return site._farm_lapse


def test_local_replacement_is_paid_once_and_preserves_only_unpowered_cultivation():
    def trial(split):
        session, web, site = _harvest(plants=0)
        due = _trained_crew(web, site)
        assert due == BOUNDARY + 89_279
        opening = site.reserve
        if split:
            for year in (due - 1, due, due + 100):
                session.advance_to(year)
        session.advance_to(due + 200)
        assert site.current_level == 3 and site._keeping_farms
        assert site.retained_farm_level == 6
        assert site.productive_harvests == 2 and site.industry.power_consumed == 0
        assert site.reserve == opening - (0.04 * 0.002 * site.stock * 0.02 * 36_429)
        assert site._farm_lapse == BOUNDARY + 1_000_004
        return site.reserve, site.nursery, web.demography.inhabitants(web, site)

    assert trial(False) == trial(True)


def test_two_local_harvests_do_not_reschedule_another_town():
    def trial(split):
        session, web, site = _harvest(plants=0)
        neighbor = web.societies.add(site.slot + 1, 1, site.species_id, site.group, founder=site)
        neighbor.stock = neighbor.labor = neighbor.nursery = site.stock
        neighbor.managed_harvest = neighbor.trained_helpers = neighbor.reserve = site.stock
        neighbor.productive_harvests = 2
        neighbor.local_level = 3
        later = _trained_crew(web, neighbor)
        due = site._farm_lapse
        assert site.civilization_id == neighbor.civilization_id and later > due + 200
        if split:
            session.advance_to(due)
            assert site.current_level == 2 and site.productive_harvests == 0
            assert session.world.next_civilization_review_year == due + 100
            session.advance_to(due + 100)
            assert site.current_level == 2 and site.productive_harvests == 1
            assert session.world.next_civilization_review_year == due + 200
        session.advance_to(due + 200)
        assert site.current_level == 3 and site.productive_harvests == 2
        assert neighbor.current_level == 7 and neighbor._farm_lapse == later
        assert neighbor.reserve == neighbor.stock
        return site.reserve, site.nursery, web.demography.inhabitants(web, site)

    assert trial(False) == trial(True)


@pytest.mark.parametrize("lost", ["seed", "water", "workers", "reserve"])
def test_a_local_handoff_cannot_rescue_an_unworkable_field(lost):
    session, web, site = _harvest(plants=0)
    due = _trained_crew(web, site)
    if lost == "seed":
        site.nursery = 0
    elif lost == "water":
        web.diversity.moisture[site.region] = 0
    elif lost == "workers":
        site.trained_helpers = 0
    else:
        site.reserve = 0.04 * site.stock
    session.advance_to(due + 200)
    assert site.current_level < 3 and site.productive_harvests == 0
    assert not site._keeping_farms and site.retained_farm_level == 0
    assert site._next_planting is None
