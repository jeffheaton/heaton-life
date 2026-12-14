"""Player disasters change the same native populations and settlements that the clock advances."""

import pytest

from heaton_life.planet import PlanetConfig, PlanetsSession, load_starter


def test_failed_intervention_does_not_change_world_or_command_history():
    session = PlanetsSession.create(PlanetConfig(bands=4, sectors=8), seed=59)
    world = session.world
    before = session.snapshot()
    for kind, region in (("nuclear_war", -1), ("unknown", -1), ("explosive_eruption", 32)):
        with pytest.raises(ValueError):
            world.trigger_disaster(kind, region)
    assert session.snapshot() == before
    assert not world.disaster_history
    assert not world.action_history


def test_global_war_requires_a_current_atomic_society_and_disrupts_civilian_services():
    session = load_starter("earth-modern")
    world = session.world
    baseline = session.snapshot()
    assert baseline.current_level >= 8 and baseline.working_digital_links > 0
    receipt = world.trigger_disaster("nuclear_war")
    assert receipt.region == -1
    assert world.action_history[-1] == (world.age_years, "nuclear_war", -1)
    assert world.disaster_history[-1] == receipt
    assert session.snapshot().working_digital_links < baseline.working_digital_links
    assert session.snapshot().peak_level == baseline.peak_level


def test_solar_storm_restores_links_through_repair_shifts():
    session = load_starter("earth-modern")
    world = session.world
    before = session.snapshot()
    report = world.trigger_disaster("solar_storm")
    assert report.working_links_before == before.working_digital_links
    assert report.working_links_after == 0 and report.affected_regions > 0
    assert report.biomass_before == report.biomass_after
    assert any(s.power_consumed > 0 for s in session.snapshot().settlements)
    assert not report.completed
    with pytest.raises(ValueError):
        world.trigger_disaster("solar_storm")
    session.advance_to(report.end_year)
    assert report.completed
    assert 0 < report.working_links_at_end <= before.working_digital_links
    assert session.snapshot().current_level == before.current_level


def test_tsunami_selects_a_liquid_coast_and_leaves_the_open_sea_untouched():
    session = load_starter("earth-modern")
    world = session.world
    web = world.food_web
    ocean = next(i for i in range(web.region_count) if web.depth_at(i) > 1)
    before = session.inspect_region(ocean)
    with pytest.raises(ValueError):
        world.trigger_disaster("tsunami", ocean)
    wave = world.trigger_disaster("tsunami")
    assert web.depth_at(wave.region) == 0
    assert any(web.depth_at(j) > 0 for j in web.neighbors[wave.region])
    assert wave.completed and wave.end_year == wave.year
    # The first liquid coast is barren. A populated lowland farther north loses life.
    assert session.inspect_region(wave.region).animal_population == 0
    assert wave.biomass_before == wave.biomass_after == wave.biomass_at_end
    wave = world.trigger_disaster("tsunami", 5600)
    assert wave.biomass_before > wave.biomass_after == wave.biomass_at_end
    assert 0 < wave.affected_regions < web.region_count
    assert session.inspect_region(ocean) == before


def test_drought_costs_only_affected_regions_food_and_then_surface_water_access_returns():
    session = load_starter("earth-modern")
    world = session.world
    # Lake Frome has live vegetation whose losses are observable during the drought.
    event = world.trigger_disaster("megadrought", 1969)
    assert world.disasters.wetness(event.region, event.year) == pytest.approx(0.2)
    web = world.food_web
    ocean = next(i for i in range(web.region_count) if web.depth_at(i) > 0)
    assert world.disasters.wetness(ocean, event.year) == 1
    session.advance_to(event.year + 20)
    assert world.disasters.wetness(event.region, event.year + 20) == pytest.approx(0.6)
    stronger = world.biosphere_history[-1].biomass
    session.advance_to(event.end_year)
    assert event.completed and event.biomass_before > stronger > event.biomass_at_end
    assert world.disasters.wetness(event.region, event.end_year) == 1


def test_volcanic_gas_spends_existing_reserve_and_the_ash_clears():
    session = PlanetsSession.create(PlanetConfig(bands=4, sectors=8), seed=59)
    session.advance_to(7_000_000)
    world = session.world
    habitat = world.habitat
    bank = habitat.stored_volcanic_gas
    previous = habitat.atmospheric_carbon_ppm
    assert bank > 0
    event = world.trigger_disaster("explosive_eruption")
    assert bank == pytest.approx(habitat.stored_volcanic_gas + event.released_carbon_ppm)
    assert habitat.atmospheric_carbon_ppm == pytest.approx(previous + event.released_carbon_ppm)
    assert world.disasters.transmission(event.year) < 1
    assert world.disasters.cooling(event.year) > 0
    world.trigger_disaster("solar_storm")
    assert world.climate_history[-1].volcanic_release_ppm == event.released_carbon_ppm
    session.advance_to(event.end_year)
    assert world.climate_history[-1].volcanic_release_ppm == 0
    assert event.completed
    assert world.disasters.transmission(event.end_year) == 1
    assert world.disasters.cooling(event.end_year) == 0


def test_mixed_disasters_straddling_an_ecology_update_ignore_clock_step_size():
    def run(steps):
        session = PlanetsSession.create(PlanetConfig(bands=4, sectors=8), seed=59)
        world = session.world
        session.advance_to(999_998)
        world.trigger_disaster("explosive_eruption", 7)
        world.trigger_asteroid_impact(7)
        for year in steps:
            session.advance_to(year)
        return (
            session.snapshot(),
            world.biosphere_history,
            world.climate_history,
            world.disaster_history,
        )

    final = 1_000_022
    assert run([final]) == run(range(999_999, final + 1))


def test_drought_reaches_half_strength_halfway_through_selected_duration():
    session = load_starter("earth-modern")
    for setting, duration in ((1, 20), (2, 60)):
        event = session.trigger_disaster("megadrought", setting=setting)
        assert event.end_year - event.year == duration
        assert session.world.disasters.wetness(
            event.region, event.year + duration // 2
        ) == pytest.approx(0.6)
        session.advance_to(event.end_year)


def test_civilian_storage_protects_existing_reserve_only():
    for setting, fraction in enumerate((0.5, 0.75, 1.0)):
        session = load_starter("earth-modern")
        site = max(session.world.food_web.societies.settlements, key=lambda s: s.reserve)
        reserve, nursery, harvest = site.reserve, site.nursery, site.managed_harvest
        assert reserve > 0
        session.trigger_disaster("nuclear_war", setting=setting)
        assert site.reserve == reserve * fraction
        assert site.nursery == nursery * 0.5
        assert site.managed_harvest == harvest * 0.5


def test_invalid_disaster_setting_does_not_change_the_world():
    session = PlanetsSession.create(PlanetConfig(bands=4, sectors=8), seed=59)
    before = session.snapshot()
    for invalid in (False, -1, 3, 1.5):
        with pytest.raises(ValueError):
            session.trigger_disaster("explosive_eruption", setting=invalid)
    assert not session.world.action_history and not session.world.disaster_history
    assert session.snapshot() == before
