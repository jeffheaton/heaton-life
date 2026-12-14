"""Cross-port player interventions under real surveyed and procedural starting conditions."""

import io
import json
from pathlib import Path

import pytest
from solar_fixture import solar_session

from heaton_life.planet import PlanetsSession

CASE = json.loads(
    (
        Path(__file__).resolve().parents[3] / "vectors/planets/settlement-exchanges/params.json"
    ).read_text()
)
FROM, TO, SPECIES = CASE["source"], CASE["target"], CASE["species"]


def modern():
    return PlanetsSession.create(CASE["starter"], CASE["seed"])


def order(w, kind, option):
    return w.apply_exchange(kind, FROM, TO, SPECIES, SPECIES, option)


def save(w):
    stream = io.BytesIO()
    w.save(stream)
    return stream.getvalue()


def site(w, region):
    return next(
        s
        for s in w.world.food_web.societies.settlements
        if s.region == region and s.species_id == SPECIES
    )


def test_working_class_and_two_generations_with_real_crop():
    w = modern()
    a = w.age_years
    source, target = site(w, FROM), site(w, TO)
    web = w.world.food_web
    veg = web.shore.plants.population.stock
    crop, nursery, reserve = veg[TO], target.nursery, target.reserve
    control = modern()
    order(w, "send_teachers", "farming")
    assert source.household_food == pytest.approx(0.78)
    assert w.exchanges[-1].recipient_could_teach_before == CASE["teach"]["already_teachable"]
    with pytest.raises(ValueError, match="already"):
        order(w, "send_teachers", "farming")
    w.advance_to(a + 1)
    row = w.exchanges[-1]
    assert row.practiced_year == a + CASE["teach"]["practiced_years"]
    assert row.active and row.retaught_year < 0
    crop_used = crop - veg[TO]
    assert crop_used > 0
    assert target.nursery - nursery + (target.reserve - reserve) / 0.4 == pytest.approx(
        crop_used, rel=1e-7, abs=1e-21
    )
    w.advance_to(a + 25)
    control.advance_to(a + 25)
    assert w.exchanges[-1].retaught_year == a + CASE["teach"]["retaught_years"]
    assert not w.exchanges[-1].active
    assert target.trained_helpers > site(control, TO).trained_helpers
    assert site(control, TO).current_level == target.current_level


@pytest.mark.parametrize("case", ["new_skill", "new_farm"])
def test_teachers_transfer_a_previously_unavailable_skill(case):
    c = CASE[case]
    w = solar_session(c["seed"], starter=c["starter"])
    w.advance_to(c["start_year"])
    src, dst = c["source_species"], c["target_species"]
    assert c["skill"] in w.teaching_skills(src, c["source"])
    assert c["skill"] not in w.teaching_skills(dst, c["target"])
    w.apply_exchange("send_teachers", c["source"], c["target"], src, dst, c["skill"])
    assert not w.exchanges[-1].recipient_could_teach_before
    w.advance_to(c["start_year"] + 25)
    assert c["skill"] in w.teaching_skills(dst, c["target"])
    row = w.exchanges[-1]
    assert row.practiced_year == c["start_year"] + c["practiced_years"]
    assert row.retaught_year == c["start_year"] + c["retaught_years"]
    assert w.preview_exchange("send_teachers", c["target"], c["source"], dst, src, c["skill"]).valid


def test_farm_lesson_fails_when_local_seed_is_too_scarce_and_skips_rations():
    w = modern()
    crop = w.world.food_web.shore.plants.population
    crop.stock[TO] = w.world.food_web.viable_stock * (1 + 1e-8)
    target = site(w, TO)
    opening_pupils = target.apprentices
    order(w, "send_teachers", "farming")
    w.advance_to(w.age_years + 1)
    assert "practice harvest" in w.exchanges[-1].status
    assert not w.exchanges[-1].active
    assert w.exchanges[-1].practiced_year == -1 and target.apprentices == opening_pupils


@pytest.mark.parametrize("cargo", ["food", "ore", "spare_parts"])
def test_conserved_goods_and_close(cargo):
    w = modern()
    a = w.age_years
    if cargo == "spare_parts":
        w.give_settlement_supplies(SPECIES, FROM, "spare_parts", 12)
    ctrl = PlanetsSession.load(io.BytesIO(save(w)))
    order(w, "open_trade_route", cargo)
    with pytest.raises(ValueError, match="already open"):
        order(w, "open_trade_route", cargo)
    assert w.exchanges[-1].deliveries == 0
    w.advance_to(a + 1)
    ctrl.advance_to(a + 1)
    s, t = site(w, FROM), site(w, TO)
    key = "gift_" + cargo
    debit = site(ctrl, FROM).gift_inventory(key) - s.gift_inventory(key)
    credit = t.gift_inventory(key) - site(ctrl, TO).gift_inventory(key)
    assert debit > 0 and credit > 0
    assert debit * s.stock == pytest.approx(credit * t.stock, rel=1e-8, abs=1e-22)
    assert w.exchanges[-1].received == pytest.approx(credit)
    assert w.exchanges[-1].amount == pytest.approx(debit)
    w.advance_to(a + CASE["trade"]["years"])
    if cargo == "ore":
        assert w.exchanges[-1].deliveries == CASE["trade"]["deliveries"]
        assert w.exchanges[-1].received == pytest.approx(CASE["trade"]["received"])
        assert w.exchanges[-1].amount == pytest.approx(CASE["trade"]["sent"])
    order(w, "close_trade_route", cargo)
    observations = w.exchanges[-2:]
    assert all(not r.active for r in observations)
    w.advance_to(a + 100)
    assert w.exchanges[-2:] == observations
    with pytest.raises(ValueError, match="open route"):
        order(w, "close_trade_route", cargo)


def test_diversion_conserves_regional_water_and_feeds_both_banks():
    c = CASE["water"]
    w, ctrl = modern(), modern()
    region = c["target"]
    a = w.age_years
    prior = w.observe_surface()
    first = save(w)
    assert w.preview_exchange("divert_freshwater", FROM, region, percent=c["percent"]).valid
    assert save(w) == first
    w.apply_exchange("divert_freshwater", FROM, region, percent=c["percent"])
    assert not w.preview_exchange("divert_freshwater", region, TO, percent=0).valid
    with pytest.raises(ValueError, match="already"):
        w.apply_exchange("divert_freshwater", FROM, region, percent=25)
    row = w.exchanges[-1]
    after = w.observe_surface()
    assert row.amount == pytest.approx(c["diverted"])
    assert row.source_water_before == pytest.approx(c["source_before"])
    assert row.target_water_before == pytest.approx(c["target_before"])
    assert row.source_water == after.wet[FROM] == pytest.approx(c["source_after"])
    assert row.target_water == after.wet[region] == pytest.approx(c["target_after"])
    assert sum(after.wet) == pytest.approx(sum(prior.wet), abs=1e-9)
    assert after.water_depth_km == prior.water_depth_km
    assert row.source_stock_before == row.source_stock
    assert row.target_grazers_before == row.target_grazers
    w.advance_to(a + c["years"])
    ctrl.advance_to(a + c["years"])
    for session, prefix in ((w, ""), (ctrl, "control_")):
        assert site(session, FROM).household_food == pytest.approx(c[prefix + "source_food"])
        assert site(session, region).household_food == pytest.approx(c[prefix + "target_food"])
    w.advance_to(a + 1_000_000)
    ctrl.advance_to(a + 1_000_000)
    shore = ctrl.world.food_web.shore
    assert w.exchanges[-1].source_stock < shore.plants.population.stock[FROM]
    assert w.exchanges[-1].target_stock > shore.plants.population.stock[region]


def test_replay_matches_annual_and_large_steps_and_rejects_invalid_actions():
    w = modern()
    start = w.age_years
    order(w, "send_teachers", "toolmaking")
    order(w, "open_trade_route", "food")
    w.apply_exchange("divert_freshwater", FROM, CASE["water"]["target"], percent=25)
    opening = save(w)
    raw = json.loads(opening)
    assert raw["actions"][0] == {
        "kind": "send_teachers",
        "year": start,
        "region": FROM,
        "species_id": SPECIES,
        "target_region": TO,
        "target_species_id": SPECIES,
        "option": "toolmaking",
    }
    for key, value in (
        ("percent", 1),
        ("target_region", FROM),
        ("target_species_id", True),
        ("option", "invent"),
    ):
        invalid = json.loads(opening)
        invalid["actions"][0][key] = value
        with pytest.raises(ValueError):
            PlanetsSession.load(io.BytesIO(json.dumps(invalid).encode()))
    stepped = PlanetsSession.load(io.BytesIO(opening))
    w.advance_to(start + 32)
    for i in range(32):
        stepped.advance_to(start + i + 1)
    assert w.exchanges == stepped.exchanges
    assert w.snapshot() == stepped.snapshot()
    assert save(w) == save(stepped)
    assert w.exchanges == PlanetsSession.load(io.BytesIO(save(w))).exchanges
    assert not w.replay_to(start, include_actions_at_year=False).exchanges
