"""Transport, environment, replay and native file invariants."""

import hashlib
import json
import struct

import numpy as np
import pytest

from heaton_life.lenia import (
    FlowEvent,
    FlowLenia,
    FlowScenario,
    FlowTransport,
    LeniaComparison,
    LeniaRule,
    LeniaSearchRecipe,
    read_lenia_experiment,
    write_lenia_experiment,
)


def test_stationary_pulses_mix_by_mass_and_empty_cells_forget() -> None:
    world = FlowLenia.example()
    initial = world.mass
    world.place_population(0, 0, 2, (1, 0))
    world.place_population(0, 0, 6, (0, 1))
    assert world.identity()[0, 0] == 0.25
    assert world.parameters is not None
    np.testing.assert_array_equal(world.parameters[:, 0, 0], [0.25, 0.75])
    world.set_resource(0, 0, 0.2)
    world.set_wall(0, 0)
    assert world.walls[0, 0] and world.resources[0, 0] == 0
    assert not world.parameters[:, 0, 0].any()
    assert world.injected == world.removed == 8
    with pytest.raises(ValueError):
        world.set_resource(0, 0, 0.1)
    with pytest.raises(ValueError):
        world.place_population(0, 0, 1, (0, 0))
    world.clear_walls()
    world.set_cell(0, 0, 2)
    assert world.identity()[0, 0] == 0.5
    world.clear_rect(0, 0, 0, 0)
    assert world.identity()[0, 0] == 0
    assert world.mass == pytest.approx(initial)
    assert world.removed == pytest.approx(world.injected)


@pytest.mark.parametrize("mixing", ["none", "average", "softmax"])
def test_one_cell_wall_blocks_a_jump_and_extreme_softmax_is_stable(mixing: str) -> None:
    # Diffusion alone pushes density more than two cells to the right.
    a = np.zeros((32, 40))
    a[14, 10:12] = [4000, 2000]
    world = FlowLenia(
        size=(40, 32),
        init=a,
        radius=4,
        transport=FlowTransport(boundary="wall", cap=3, mixing=mixing),
    )
    free = world.fork()
    free.step()
    assert free.state[:, 13:].sum() > 100
    world.set_wall(12, 14)
    world.step()
    assert not world.state[:, 12:].any()
    assert world.mass == pytest.approx(6000)
    assert world.injected == world.removed == 0
    if mixing != "none":
        assert world.parameters is not None
        assert np.isfinite(world.parameters).all()
        assert world.parameters[0, 14, 11] == pytest.approx(1)
        assert not world.parameters[:, world.state == 0].any()


def test_order_resources_and_preview_show_transport_before_events() -> None:
    world = FlowLenia(
        size=(32, 32), init=np.zeros((32, 32)), transport=FlowTransport(mixing="average")
    )
    world.set_wall(1, 0)
    world.schedule(FlowEvent(1, "noise", 0, 0, 0.1, seed=29))
    world.schedule(FlowEvent(0, "inject", 0, 0, 2))
    world.schedule(FlowEvent(0, "drain", 0, 0, 3))
    world.schedule(FlowEvent(0, "inject", 0, 0, 4))
    world.schedule(FlowEvent(0, "inject", 1, 0, 8))
    world.set_resource(0, 0, -1)
    world.set_start()
    snapshot = write_lenia_experiment(world)
    preview = world.preview_step()
    assert write_lenia_experiment(world) == snapshot
    assert preview.transported is not None and not preview.transported.any()
    assert preview.next_state[0, 0] == 3
    world.step_diagnostics()
    assert (world.mass, world.injected, world.removed) == (3, 6, 3)
    np.testing.assert_array_equal(world.state, preview.next_state)
    world.step()
    assert world.state[0, 1] == 0
    assert world.mass == pytest.approx(world.injected - world.removed)
    original = write_lenia_experiment(world)
    world.reset()
    world.step(2)
    assert write_lenia_experiment(world) == original


def test_comparison_and_checkpoint_restore_both_clocks_and_side_effects() -> None:
    world = FlowLenia.example()
    world.step(3)
    world.set_wall(2, 4)
    world.set_resource(8, 8, 0.2)
    world.schedule(FlowEvent(5, "noise", 0, 0, 0.003, 8))
    world.set_start()
    world.step(2)
    world.set_wall(25, 32)
    world.set_resource(8, 8, -0.1)
    data = write_lenia_experiment(world)
    clone = read_lenia_experiment(data)
    assert isinstance(clone, FlowLenia)
    assert write_lenia_experiment(clone) == data
    pair = LeniaComparison(clone, theta=3)
    initial = write_lenia_experiment(pair.a)
    pair.step(3)
    assert isinstance(pair.a, FlowLenia) and isinstance(pair.b, FlowLenia)
    pair.a.clear_events()
    pair.b.clear_walls()
    pair.reset()
    assert pair.a.events == world.events == pair.b.events
    assert pair.a.generation == pair.b.generation == 5
    assert write_lenia_experiment(pair.a) == initial
    assert pair.b.walls[32, 25]
    assert write_lenia_experiment(clone) == data
    clone.reset()
    assert clone.generation == 3 and not clone.walls[32, 25] and clone.resources[8, 8] == 0.2
    captured = LeniaSearchRecipe(world).create_world()
    assert isinstance(captured, FlowLenia) and captured.matches_start
    assert captured.same_environment(world)
    assert write_lenia_experiment(captured) == write_lenia_experiment(world.fork())


def test_schema_rejects_invalid_schedule_and_even_rehashed_invalid_fields() -> None:
    world = FlowLenia.example()
    world.schedule(FlowEvent(1, "inject", 1, 2, 3))
    data = write_lenia_experiment(world)
    n = struct.unpack("<I", data[8:12])[0]
    meta = json.loads(data[12 : 12 + n])
    payload = data[12 + n :]
    assert meta["version"] == 3

    def unpack() -> None:
        edited = json.dumps(meta).encode()
        read_lenia_experiment(data[:8] + struct.pack("<I", len(edited)) + edited + payload)

    meta["events"][0]["channel"] = 1
    with pytest.raises(ValueError):
        unpack()
    meta["events"][0]["channel"] = 0
    for index, value in [
        (4096, 0.1),
        (3 * 4096, 0.5),
        (26 + 32 * 64 + 3 * 4096, 1),
        (5 * 4096, -1),
    ]:
        values = np.frombuffer(data[12 + n :], dtype="<f8").copy()
        values[index] = value
        payload = values.tobytes()
        meta["state_sha256"] = hashlib.sha256(payload[: meta["state_length"]]).hexdigest()
        with pytest.raises(ValueError):
            unpack()


def test_empty_trial_tie_break_and_limits() -> None:
    world = FlowLenia(size=(32, 32), init=np.zeros((32, 32)), transport=FlowTransport())
    result = FlowScenario.search(world, 2, 16, 16, "recovery")
    assert result.training == result.held_out == 0 and result.diffusion == 0.5
    with pytest.raises(ValueError):
        world.reconfigure(LeniaRule(growth_id=1))
    with pytest.raises(ValueError):
        FlowLenia(size=(8192, 8192), transport=FlowTransport())
    with pytest.raises(ValueError):
        FlowTransport(cap=0)
    with pytest.raises(ValueError):
        world.schedule(FlowEvent(1, "noise", 0, 1, 0.2))
    with pytest.raises(ValueError):
        FlowScenario.run(world, 1, 0, 32)


def test_reseeding_embedded_blobs_resets_the_local_population_mask() -> None:
    world = FlowLenia(
        size=(64, 64), radius=2, init="blobs", blobs=1, transport=FlowTransport(mixing="average")
    )
    old = world.state.copy()
    world.step(2)
    world.reset(seed=7)
    assert world.parameters is not None
    assert (old > 0).any() and np.any((old > 0) != (world.state > 0))
    np.testing.assert_array_equal(world.parameters[0], world.state > 0)
    initial = write_lenia_experiment(world)
    world.step(2)
    world.reset()
    assert write_lenia_experiment(world) == initial
