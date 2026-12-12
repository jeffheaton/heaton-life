"""Native climate interventions, gift receipts, and their portable command history."""

import io
import json
from pathlib import Path

import pytest

from heaton_life.planet import PlanetConfig, PlanetsSession

VECTOR = Path(__file__).resolve().parents[3] / "vectors/planets/player-adjustments/params.json"


def saved(session):
    stream = io.BytesIO()
    session.save(stream)
    return stream.getvalue()


def test_shared_observations_and_same_age_delivery_order():
    case = json.loads(VECTOR.read_text())
    session = PlanetsSession.create(case["starter"], case["seed"])
    region, species = case["target_region"], case["target_species"]
    untouched_site = next(s for s in session.snapshot().settlements if s.region != region)
    world = session.world

    def compare(expected):
        observed = next(
            s for s in session.inspect_region(region).settlements if s.species_id == species
        )
        assert session.age_years == expected["year"]
        assert world.sunlight_multiplier == pytest.approx(expected["sunlight"])
        assert world.surface_water_inventory == pytest.approx(expected["water"])
        assert world.climate_history[-1].mean_temperature_k == pytest.approx(
            expected["temperature"]
        )
        assert (
            sum(d > 0 for d in session.observe_surface().water_depth_km) == expected["wet_regions"]
        )
        assert observed.food_inventory == pytest.approx(expected["food"])
        assert observed.ore_inventory == pytest.approx(expected["ore"])
        assert observed.spare_parts == pytest.approx(expected["spare_parts"])

    compare(case["checkpoints"][0])
    for row in case["actions"]:
        kind, percent = row["kind"], row["percent"]
        if kind == "adjust_water":
            original = saved(session)
            preview = session.preview_water(percent)
            assert saved(session) == original
            receipt = session.adjust_water(percent)
            assert receipt.before == preview.inventory_before and receipt.after == preview.inventory_after
            assert preview.flooded_regions == 0
            assert preview.exposed_regions == case["checkpoints"][0]["wet_regions"] - case["checkpoints"][1]["wet_regions"]
        elif kind == "adjust_sunlight":
            receipt = session.adjust_sunlight(percent, row.get("duration_years", 0))
        else:
            receipt = session.give_settlement_supplies(
                species, region, kind.removeprefix("gift_"), percent, case["recipient_name"]
            )
            assert receipt.recipient_name == case["recipient_name"]
        assert receipt.before == pytest.approx(row["before"])
        assert receipt.after == pytest.approx(row["after"])
    compare(case["checkpoints"][1])
    assert untouched_site in session.inspect_region(untouched_site.region).settlements
    data = saved(session)
    assert json.loads(data)["format"] == PlanetsSession.INTERVENTION_SAVE_FORMAT
    reopened = PlanetsSession.load(io.BytesIO(data))
    assert reopened.world.action_history == world.action_history
    assert saved(reopened) == data
    session.advance_to(case["checkpoints"][2]["year"])
    compare(case["checkpoints"][2])
    for year in range(reopened.age_years, session.age_years + 1):
        reopened.advance_to(year)
    assert reopened.world.climate_history == world.climate_history
    assert reopened.world.sunlight_restorations == world.sunlight_restorations
    assert world.sunlight_restorations[0].year == case["checkpoints"][2]["year"]
    assert not session.replay_to(
        session.opening_year, include_actions_at_year=False
    ).world.action_history


def test_custom_star_light_matches_every_region_exactly():
    case = json.loads((VECTOR.parents[1] / "surface-light" / "params.json").read_text())
    config = PlanetConfig(seed=case["seed"], stellar_mass_solar=case["stellar_mass_solar"])
    session = PlanetsSession.create(config, case["seed"])
    session.advance_to(case["year"])
    assert session.observe_surface().light == case["clear_light"]
    session.adjust_sunlight(case["adjust_percent"])
    session.trigger_disaster("explosive_eruption", case["eruption_region"])
    session.trigger_asteroid_impact(case["impact_region"])
    assert session.observe_surface().light == case["obscured_light"]


def test_sunlight_does_not_rewrite_water_history_or_spend_stored_carbon():
    session = PlanetsSession.create("solar-earth", 17)
    session.advance_to(77_000_000)
    h = session.world.habitat
    water = h.surface_water_inventory
    initial = h.stored_volcanic_gas, h.atmospheric_carbon_ppm
    old_depth = session.observe_surface().water_depth_km
    old_sun = session.observe_surface().light
    session.adjust_sunlight(100, 1_000_000)
    assert h.surface_water_inventory == pytest.approx(water, abs=1e-12)
    assert (h.stored_volcanic_gas, h.atmospheric_carbon_ppm) == initial
    assert session.observe_surface().water_depth_km == old_depth
    assert session.observe_surface().light == pytest.approx([2 * n for n in old_sun])
    session.adjust_sunlight(-50)
    session.advance_to(80_000_000)
    assert not session.world.sunlight_restorations
    assert h.sunlight_multiplier == 1


def test_dry_world_can_receive_and_lose_water():
    session = PlanetsSession.create(PlanetConfig(bands=4, sectors=8, water_inventory=0), 5)
    assert session.world.surface_water_inventory == 0
    with pytest.raises(ValueError):
        session.adjust_water(-20)
    assert session.adjust_water(100).after == pytest.approx(0.1)
    assert any(d > 0 for d in session.observe_surface().water_depth_km)
    assert session.adjust_water(-100).after == 0
    assert not any(session.observe_surface().water_depth_km)


def test_queued_gifts_report_measured_stocks_after_the_economy_updates():
    session = PlanetsSession.create("earth-modern", 23)
    region, species = 6186, 3000021
    action = session.give_settlement_supplies(species, region, "ore", 100, "Coastal stores")
    assert action.before == 0.5 and action.after == 1
    before = saved(session)
    for bad_args in (
        (species, region, "ore", 5),
        (species + 1, region, "food", 10),
        (species, region, "other", 10),
        (species, region, "food", False),
    ):
        with pytest.raises(ValueError):
            session.give_settlement_supplies(*bad_args)
        assert before == saved(session)
    date = session.age_years + 1_000_000
    session.advance_to(date - 1)
    assert not session.world.gift_follow_ups
    session.advance_to(date)
    (followup,) = session.world.gift_follow_ups
    assert followup.year == date and followup.gift == action
    region_state = session.inspect_region(followup.region)
    site = next(
        (s for s in region_state.settlements if s.species_id == species and s.inhabitants > 0), None
    )
    assert followup.inhabited == (site is not None)
    assert followup.remaining == (site.ore_inventory if site else 0)
    assert followup.power_consumed == (site.power_consumed if site else 0)
    replay = PlanetsSession.load(io.BytesIO(saved(session)))
    assert replay.world.gift_follow_ups == session.world.gift_follow_ups


def test_invalid_and_mixed_recipe_fields_and_targeted_actions():
    session = PlanetsSession.create("solar-earth", 5)
    session.trigger_disaster("solar_storm", setting=2)
    session.adjust_sunlight(20, 25)
    session.trigger_asteroid_impact(3)
    raw = saved(session)
    assert saved(PlanetsSession.load(io.BytesIO(raw))) == raw
    recipe = json.loads(raw)
    for altered in (
        {"region": 1},
        {"percent": 0},
        {"percent": True},
        {"percent": -91},
        {"duration_years": 0},
        {"species_id": 1},
        {"recipient_name": "x"},
        {"setting": 1},
    ):
        actions = list(recipe["actions"])
        actions[1] = actions[1] | altered
        with pytest.raises(ValueError):
            PlanetsSession.load(io.BytesIO(json.dumps(recipe | {"actions": actions}).encode()))
    with pytest.raises(ValueError):
        session.adjust_sunlight(5, -1)
    assert saved(session) == raw
