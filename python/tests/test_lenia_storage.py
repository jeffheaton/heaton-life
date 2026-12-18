"""Native Classic snapshots, migration, and rule-aware torus stamping."""

import dataclasses
import json

import numpy as np
import pytest

from heaton_life.lenia import (
    AsymptoticLenia,
    ClassicLenia,
    LeniaCatalog,
    LeniaRule,
    read_lenia_specimen,
    write_lenia_world,
)


def test_native_rules_keep_all_catalog_fields_and_raw_weights() -> None:
    for item in LeniaCatalog.builtin().entries:
        data = item.rule.to_metadata()
        assert data["T"] == item.time_steps and "dt" not in data
        assert data["weights"] == item.ring_text
        restored = LeniaRule.from_metadata(json.loads(json.dumps(data)))
        assert restored == item.rule
        assert restored.to_metadata() == data
        assert restored.to_params(size=(256, 256)).to_dict()["ring_text"] == item.ring_text


def test_legacy_scalar_migration_preserves_explicit_interval() -> None:
    old = {"radius": 13, "mu": 0.1234567890123456, "sigma": 0.004, "dt": 0.19}
    rule = LeniaRule.from_metadata(old)
    assert rule.weights == (1.0,) and (rule.kernel_id, rule.growth_id) == (2, 2)
    assert rule.to_metadata() == dict(old, version=1, weights="1", kernel_id=2, growth_id=2)
    assert rule.dt == old["dt"] and 1 / (1 / rule.dt) != rule.dt
    data = rule.to_metadata()
    for changes in (
        {"version": 2},
        {"version": True},
        {"T": 1},
        {"weights": "1/0"},
        {"weights": "0"},
        {"dt": float("nan")},
        {"mistake": 1},
    ):
        with pytest.raises(ValueError):
            LeniaRule.from_metadata(data | changes)
    with pytest.raises(ValueError):
        LeniaRule.from_metadata({k: v for k, v in data.items() if k != "dt"})


@pytest.mark.parametrize("query", ["O2v", "3GH2s", "~S2p"])
def test_checkpoint_and_hot_edits_preserve_the_start_independently_of_the_catalog(
    query: str,
) -> None:
    for item in LeniaCatalog.builtin().search(query):
        sim = item.create_world()
        start = sim.state.copy()
        sim.step(10)
        sim.state[0, 0] = 0.1234567890123456
        current = sim.state.copy()
        saved = sim.snapshot()
        assert saved.start == start.astype("<f8").tobytes()
        sim.step()
        copy = ClassicLenia.restore(dataclasses.replace(saved, source=None))
        assert copy.generation == 10
        np.testing.assert_array_equal(copy.state, current)
        edited = copy.with_rule(copy.rule.replace(radius=copy.rule.radius + 1))
        assert edited.generation == 10 and edited.rule.radius == item.rule.radius + 1
        np.testing.assert_array_equal(edited.state, current)
        exported = read_lenia_specimen(write_lenia_world(edited))
        assert exported.time_steps == item.time_steps and exported.ring_text == item.ring_text
        assert exported.decode()[0, 0] == round(255 * current[0, 0])
        edited.reset()
        assert edited.generation == 0
        np.testing.assert_array_equal(edited.state, start)
        copy.step()
        np.testing.assert_array_equal(copy.state, sim.state)


def test_snapshot_keeps_seeded_starts_and_rejects_invalid_planes() -> None:
    sim = ClassicLenia(seed=46)
    start = sim.state.copy()
    sim.step()
    snapshot = sim.snapshot()
    copy = ClassicLenia.restore(snapshot)
    assert copy.generation == 1
    np.testing.assert_array_equal(copy.state, sim.state)
    copy.reset()
    np.testing.assert_array_equal(copy.state, start)
    bad = np.array([np.nan], dtype="<f8").tobytes() + snapshot.state[8:]
    for changes in ({"start": b""}, {"state": bad}, {"generation": -1}):
        with pytest.raises(ValueError):
            ClassicLenia.restore(dataclasses.replace(snapshot, **changes))


def test_stamp_is_opaque_wraps_and_preserves_the_destination_rule_and_start() -> None:
    source = LeniaCatalog.builtin().get("chan-d6475252fc81b1c0")
    sim = ClassicLenia()
    sim.step()
    sim.state.fill(0.7)
    before = sim.snapshot()
    with pytest.raises(ValueError, match="different"):
        source.stamp(sim, -1, -1)
    assert sim.snapshot() == before
    with pytest.raises(TypeError):
        source.stamp(AsymptoticLenia(), 0, 0, allow_mismatch=True)  # type: ignore[arg-type]
    source.stamp(sim, -1, -1, allow_mismatch=True)
    assert sim.generation == before.generation and sim.rule == before.rule
    assert sim.snapshot().start == before.start
    np.testing.assert_array_equal(
        np.roll(sim.state, (1, 1), axis=(0, 1))[: source.height, : source.width],
        source.decode() / 255.0,
    )
    assert sim.state[80, 80] == 0.7
