"""Live edits and lossless exchange across all three Lenia families."""

import gzip
import hashlib
import json
import struct
from concurrent.futures import CancelledError
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np
import pytest

from heaton_life.lenia import (
    AsymptoticLenia,
    ClassicLenia,
    FlowLenia,
    LeniaBase,
    LeniaCatalog,
    LeniaRule,
    read_lenia_experiment,
    write_lenia_experiment,
)

ORB = Path(__file__).resolve().parents[2] / "vectors" / "lenia-experiments" / "orbium-256"
VARIANTS = (ClassicLenia, AsymptoticLenia, FlowLenia)


def test_orbium_sigma_edit_against_chan() -> None:
    case = json.loads((ORB / "manifest.json").read_bytes())
    entry = LeniaCatalog.builtin().get(case["id"])
    assert entry.code == "O2v" and entry.time_steps == 320 and entry.rule.sigma == 0.004
    world = entry.create_world()
    initial = world.state.tobytes()
    assert hashlib.sha256(world.state.astype("<f8")).hexdigest() == case["initial_sha256"]
    assert [c["generation"] for c in case["checkpoints"]] == [150, 151, 200]
    for checkpoint in case["checkpoints"]:
        world.step(checkpoint["generation"] - world.generation)
        raw = gzip.decompress((ORB / checkpoint["file"]).read_bytes())
        assert hashlib.sha256(raw).hexdigest() == checkpoint["sha256"]
        np.testing.assert_allclose(
            world.state,
            np.frombuffer(raw, dtype="<f8").reshape(256, 256),
            rtol=0,
            atol=1e-6,
            equal_nan=False,
        )
        if world.generation == 150:
            saved = world.snapshot()
            world.reconfigure(world.rule.replace(sigma=0.005))
            assert world.generation == 150 and world.snapshot().state == saved.state
            assert world.snapshot().start == saved.start
    assert world.generation == 200 and world.rule.sigma == 0.005
    world.reset()
    assert world.generation == 0 and world.state.tobytes() == initial
    assert world.rule.sigma == 0.005 and entry.create_world().rule.sigma == 0.004


@pytest.mark.parametrize("variant", VARIANTS)
def test_edit_every_field_keeps_both_clocks_and_reuses_the_right_spectrum(
    variant: type[ClassicLenia] | type[AsymptoticLenia] | type[FlowLenia],
) -> None:
    world = variant(size=(39, 35), radius=9, seed=42)
    world.step(47)
    world.set_start()
    reset = world.state.tobytes()
    world.step(103)
    field = world.state
    current = field.tobytes()
    edits = [
        world.rule.replace(mu=0.47),
        world.rule.replace(mu=0.47, sigma=0.15),
        world.rule.replace(mu=0.47, sigma=0.15, dt=0.19),
    ]
    edits.append(edits[-1].replace(radius=10))
    if isinstance(world, ClassicLenia):
        edits.append(edits[-1].replace(weights=(1, 0, 0.5), ring_text="1,0,1/2"))
        edits.append(edits[-1].replace(kernel_id=1))
        edits.append(edits[-1].replace(growth_id=3))
    if isinstance(world, FlowLenia):
        spectrum = world._kfft
        world.reconfigure(world.rule, theta=3.5)
        assert world._kfft is spectrum and world.params.theta == 3.5

    for rule in edits:
        old, spectrum = world.rule, world._kfft
        world.reconfigure(rule)
        assert world.rule.to_metadata() == rule.to_metadata()
        assert world.generation == 150 and world.state is field and field.tobytes() == current
        assert world.start_generation == 47 and world.copy_start().tobytes() == reset
        changed = (old.radius, old.weights, old.kernel_id) != (
            rule.radius,
            rule.weights,
            rule.kernel_id,
        )
        assert (world._kfft is not spectrum) == changed

    world.state[0, 0] = 0.12345678901234568
    saved = write_lenia_experiment(world)
    replay = read_lenia_experiment(saved)
    assert type(replay) is variant
    assert replay.params == world.params
    assert write_lenia_experiment(replay) == saved
    world.step()
    replay.step()
    assert world.state.tobytes() == replay.state.tobytes()
    replay.reset()
    assert replay.generation == 47 and replay.state.tobytes() == reset
    assert replay.rule == edits[-1]


@pytest.mark.parametrize("variant", VARIANTS)
def test_original_blob_radius_survives_edits_until_explicit_reseed(
    variant: type[ClassicLenia] | type[AsymptoticLenia] | type[FlowLenia],
) -> None:
    def seeded(radius: int, seed: int) -> LeniaBase:
        return variant(size=(51, 39), init="blobs", blobs=4, radius=radius, seed=seed)

    world = seeded(7, 199)
    first = world.state.tobytes()
    world.step(3)
    world.reconfigure(world.rule.replace(radius=11))
    assert seeded(11, 199).state.tobytes() != first
    world.copy_start().fill(0)
    saved = read_lenia_experiment(write_lenia_experiment(world))
    if isinstance(world, ClassicLenia):
        fork = world.with_rule(world.rule.replace(radius=9))
        assert fork.params.init == "array" and fork.generation == 3
        fork.reset()
        assert fork.state.tobytes() == first and fork.rule.radius == 9
    for sim in (world, saved):
        sim.reset()
        assert sim.state.tobytes() == first and sim.generation == 0 and sim.rule.radius == 11
    world.reset(89)
    expected = seeded(11, 89).state.tobytes()
    assert world.state.tobytes() == expected and world.params.seed == 89
    world.reconfigure(world.rule.replace(radius=6))
    world.reset()
    assert world.state.tobytes() == expected


def test_failed_and_superseded_edits_are_transactions() -> None:
    world = ClassicLenia(size=(513, 37), init="soup")
    world.step()
    before = world.snapshot()
    spectrum = world._kfft
    for candidate in (world.rule.replace(radius=19), LeniaRule(radius=2, weights=(1, 0))):
        with pytest.raises(ValueError):
            world.reconfigure(candidate)
    with pytest.raises(ValueError):
        world.reconfigure(world.rule, theta=1)
    with pytest.raises(CancelledError):
        world.reconfigure(world.rule.replace(radius=11), is_current=lambda: False)
    assert world.snapshot() == before and world._kfft is spectrum
    world.reconfigure(world.rule.replace(growth_id=3))
    assert world._kfft is spectrum  # also beyond the global spectrum cache
    for other in (AsymptoticLenia(), FlowLenia()):
        saved = write_lenia_experiment(other)
        with pytest.raises(ValueError):
            other.reconfigure(world.rule)
        for theta in (0, -1, np.nan, np.inf):
            with pytest.raises(ValueError):
                other.reconfigure(other.rule.replace(radius=11), theta=theta)
        assert write_lenia_experiment(other) == saved


def test_explicit_start_and_snapshot_survive_fork_and_scrub() -> None:
    world = ClassicLenia(seed=0xFFFFFFFF)
    world.step(7)
    world.set_start()
    start = world.state.copy()
    world.set_state(np.zeros_like(start), 3, keep_start=True)
    current = world.snapshot()
    with pytest.raises(ValueError):
        world.set_start(np.zeros((2, 3)), 0)
    with pytest.raises(ValueError):
        world.set_start(start, -1)
    fork = world.with_rule(world.rule.replace(radius=11))
    assert world.snapshot() == current
    for sim in (
        fork,
        ClassicLenia.restore(current),
        read_lenia_experiment(write_lenia_experiment(world)),
    ):
        assert sim.params.seed == 0xFFFFFFFF and sim.generation == 3
        assert not sim.state.any()
        sim.reset()
        assert sim.generation == 7 and np.array_equal(sim.state, start)
        sim.set_start(np.zeros_like(start), 40)
        assert sim.generation == 7 and np.array_equal(sim.state, start)
        sim.reset()
        assert sim.generation == 40 and not sim.state.any()
    assert world.snapshot() == current


def test_stamp_rule_adoption_is_atomic_and_independent_of_the_world_origin() -> None:
    target = LeniaCatalog.builtin().search("O2v")[0].create_world()
    source = LeniaCatalog.builtin().search("3GH2s")[0]
    target.step(4)
    before = target.snapshot()
    keep = ClassicLenia.restore(before)
    source.stamp(keep, -2, -1, allow_mismatch=True)
    source.stamp(target, -2, -1, adopt_rule=True)
    assert keep.rule == before.rule and target.rule == source.rule
    assert target.state.tobytes() == keep.state.tobytes() != before.state
    assert target.snapshot().start == before.start and target.generation == before.generation
    assert target.source == before.source
    small = ClassicLenia(size=(15, 15), radius=6)
    unchanged = small.snapshot()
    with pytest.raises(ValueError):
        source.stamp(small, 1, 2, allow_mismatch=True, adopt_rule=True)
    with pytest.raises(ValueError):
        source.stamp(small, 1, 2, adopt_rule=True)
    assert small.snapshot() == unchanged


def test_portable_source_does_not_require_the_catalog() -> None:
    source = LeniaCatalog.builtin().search("3GH2s")[0]
    world = source.create_world()
    world.step(2)
    world.reconfigure(world.rule.replace(dt=0.19))
    painted = 0.12345678901234566
    world.state[0, 0] = painted
    data = write_lenia_experiment(world)
    with patch.object(LeniaCatalog, "builtin", side_effect=AssertionError("catalog consulted")):
        restored = read_lenia_experiment(data)
        assert isinstance(restored, ClassicLenia)
        assert restored.source_metadata is not None and restored.source_metadata.id == source.id
        assert restored.state[0, 0] == painted and restored.rule.dt == 0.19
        assert write_lenia_experiment(restored) == data
    assert restored.source == source
    assert restored.snapshot() == world.snapshot()
    restored.reset()
    assert restored.source_crop() == source.create_world().source_crop()


def _unpack(data: bytes) -> tuple[dict[str, Any], bytes]:
    assert data[:8] == b"HLENIA1\n"
    end = 12 + int.from_bytes(data[8:12], "little")
    return json.loads(data[12:end]), data[end:]


def _pack(manifest: dict[str, Any] | bytes, data: bytes) -> bytes:
    header = manifest if isinstance(manifest, bytes) else json.dumps(manifest).encode()
    return b"HLENIA1\n" + struct.pack("<I", len(header)) + header + data


def test_portable_checks_all_fields_and_rejects_damaged_data() -> None:
    world = ClassicLenia(size=(9, 9), radius=3)
    data = write_lenia_experiment(world)
    meta, raw = _unpack(data)
    assert raw == world.state.astype("<f8").tobytes() * 2
    for bad in (
        data[1:],
        data[:-1],
        data + b"x",
        data[:8] + bytes(4) + data[12:],
        _pack(bytes(65_537), raw),
        _pack(b'{"version":1,"version":1}', raw),
        _pack(b"\xff", raw),
        _pack(b"[" * 32, raw),
        _pack(meta, bytes(len(raw))),
    ):
        with pytest.raises(ValueError):
            read_lenia_experiment(bad)
    for key in meta:
        with pytest.raises(ValueError):
            read_lenia_experiment(_pack({k: v for k, v in meta.items() if k != key}, raw))
    rule = meta["rule"]
    change: dict[str, Any]
    for change in (
        {"extra": 0},
        {"version": 2},
        {"version": True},
        {"family": "other"},
        {"theta": 3},
        {"width": 4097},
        {"height": 0},
        {"width": 4096, "height": 4096},
        {"width": 9.0},
        {"generation": -1},
        {"start_generation": 2**31},
        {"seed": 2**32},
        {"source": {}},
        {"state_length": 8},
        {"start_length": 648.0},
        {"start_sha256": meta["start_sha256"].upper()},
        {"rule": {"radius": 3, "mu": 0.1, "sigma": 0.01, "dt": 0.2}},
        {"rule": rule | {"T": 2}},
        {"rule": rule | {"radius": 5}},
        {"rule": rule | {"sigma": float("nan")}},
        {"rule": rule | {"weights": [1]}},
        {"rule": rule | {"weights": "1/0"}},
        {"rule": rule | {"radius": 2, "weights": "1,0"}},
        {"family": "lenia-flow"},
        {"family": "lenia-flow", "theta": 0},
        {"family": "lenia-asymptotic", "rule": rule | {"kernel_id": 1}},
    ):
        with pytest.raises(ValueError):
            read_lenia_experiment(_pack(meta | change, raw))


def test_validate_cells_even_when_the_checksum_matches() -> None:
    for sim, invalid, valid in (
        (ClassicLenia(), [np.nan, np.inf, -0.1, 1.1], 1.0),
        (AsymptoticLenia(), [np.nan, -np.inf], -0.1),
        (FlowLenia(), [np.nan, np.inf, -0.1], 2.0),
    ):
        sim.state[0, 0] = valid
        data = write_lenia_experiment(sim)
        assert read_lenia_experiment(data).state[0, 0] == valid
        meta, raw = _unpack(data)
        n = len(raw) // 2
        for bad in invalid:
            sim.state[0, 0] = bad
            with pytest.raises(ValueError):
                write_lenia_experiment(sim)
            plane = struct.pack("<d", bad) + raw[8:n]
            digest = hashlib.sha256(plane).hexdigest()
            for field, payload in (("state", plane + raw[n:]), ("start", raw[:n] + plane)):
                with pytest.raises(ValueError, match="cells"):
                    read_lenia_experiment(_pack(meta | {field + "_sha256": digest}, payload))


def test_scalar_variants_preserve_time_authority_and_ring_text_on_rebuild() -> None:
    for variant in (AsymptoticLenia, FlowLenia):
        world = variant(dt=0.005, time_steps=200.0, ring_text="1/1")
        rebuilt = variant.from_params(world.params)
        assert rebuilt.rule.time_steps == 200.0 and rebuilt.rule.ring_text == "1/1"
        assert rebuilt.rule.to_metadata() == world.rule.to_metadata()
