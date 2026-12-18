"""Ordered Classic interactions, planar state and the pinned Chan CPU fields."""

from __future__ import annotations

import csv
import io
from concurrent.futures import CancelledError
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
import pytest

from heaton_life.lenia import (
    AsymptoticLenia,
    ClassicLenia,
    FlowLenia,
    LeniaComparison,
    LeniaInteraction,
    LeniaParams,
    LeniaRule,
    LeniaSearch,
    LeniaSearchRecipe,
    LeniaTracker,
    lenia_csv,
    read_expanded_lenia,
    read_lenia_experiment,
    read_lenia_search,
    write_expanded_lenia,
    write_lenia_experiment,
    write_lenia_search,
)

REFERENCE = Path(__file__).resolve().parents[2] / "vectors" / "lenia-expanded" / "chan.zip"


@pytest.mark.parametrize(
    ("key", "channels", "rows"), [("212", 1, 2), ("221", 2, 4), ("231", 3, 9), ("233p", 3, 15)]
)
def test_chan_cpu_fields_and_complete_replay(key: str, channels: int, rows: int) -> None:
    """Exercise the published JSON, all planes and both exact and eight-bit exchange."""
    with ZipFile(REFERENCE) as reference:
        world = read_expanded_lenia(reference.read(f"{key}-000.json"), size=(128, 128))
        assert world.channels == channels and len(world.rule.interactions) == rows
        assert not world.rule.is_simple
        assert world.state.shape == ((128, 128) if channels == 1 else (channels, 128, 128))
        original = world.state.tobytes()
        exchanged = read_expanded_lenia(write_expanded_lenia(world), size=(128, 128))
        assert exchanged.rule == world.rule
        assert exchanged.state.tobytes() == original
        for generation in (0, 1, 10):
            world.step(generation - world.generation)
            raw = reference.read(f"{key}-000-{generation}.f64")
            expected = np.frombuffer(raw, dtype="<f8").reshape(world.state.shape)
            np.testing.assert_allclose(
                world.state, expected, rtol=0, atol=1e-6 if generation else 0, equal_nan=False
            )
            saved = write_lenia_experiment(world)
            resumed = read_lenia_experiment(saved)
            assert resumed.rule == world.rule and resumed.generation == generation
            assert resumed.state.tobytes() == world.state.tobytes()
            assert write_lenia_experiment(resumed) == saved
            resumed.reset()
            assert resumed.generation == 0 and resumed.state.tobytes() == original
        world.reset()
        assert world.state.tobytes() == original


def test_multiple_kernels_weight_responses_after_nonlinear_growth() -> None:
    a = LeniaInteraction(mu=0, sigma=0.0001, growth_id=3, kernel_id=1)
    b = a.replace(radius_scale=0.6, strength=3)
    rule = LeniaRule.network(5, 0.25, 1, [a, b])
    field = np.zeros((17, 19))
    field[0, 0] = 1
    world = ClassicLenia.from_rule(rule, size=(19, 17), init=field)
    first = world.preview_step(0)
    second = world.step_diagnostics(1)
    # At distance four only the larger kernel reaches the impulse.
    assert first.response is not None and second.response is not None
    assert first.response[0, 4] == -1 and second.response[0, 4] == 1
    wrong = world.growth_response((first.potential + 3 * second.potential) / 4)
    assert wrong[0, 4] == -1 and first.growth[0, 4] == 0.5
    assert first.contribution is not None and second.contribution is not None
    assert first.contribution[0, 4] == -0.0625 and second.contribution[0, 4] == 0.1875
    assert world.state[0, 4] == 0.125
    assert np.array_equal(world.state, first.next_state)
    assert not np.shares_memory(second.next_state, world.state)
    for data in [
        first.state,
        first.kernel,
        first.potential,
        first.growth,
        first.change,
        first.response,
        first.contribution,
        first.next_state,
    ]:
        assert not data.flags.writeable


def test_simultaneous_cross_channel_clipping_zero_input_and_permutation() -> None:
    a = LeniaInteraction(0, 1, mu=0.2, sigma=0.01, growth_id=3)
    b = a.replace(source=1, destination=0, mu=0.8)
    rows = [a, b, b.replace(destination=3, strength=0)]
    field = np.broadcast_to(np.array([0.2, 0.8, 0.31, 0.71])[:, None, None], (4, 17, 19)).copy()
    field[2:, 0, 0] = -0.0
    world = ClassicLenia.from_rule(LeniaRule.network(5, 0.3, 4, rows), size=(19, 17), init=field)
    d = world.step_diagnostics(2)
    assert d.contribution is not None and np.all(d.contribution == 0)
    assert np.all(world.channel(1) == 1)
    # If channel 1 had already advanced, it would miss the [0.79,0.81] window.
    assert np.all(world.channel(0) == 0.5)
    assert world.state[2:].tobytes() == field[2:].tobytes()
    permutation = [2, 0, 3, 1]
    remapped = [
        e.replace(source=permutation.index(e.source), destination=permutation.index(e.destination))
        for e in rows
    ]
    other = ClassicLenia.from_rule(
        LeniaRule.network(5, 0.3, 4, remapped), size=(19, 17), init=field[permutation]
    )
    other.step()
    np.testing.assert_array_equal(other.state, world.state[permutation])


def test_simple_specialization_and_staircase_profile() -> None:
    edge = LeniaInteraction()
    simple = LeniaRule.network(8, 0.1, 1, [edge])
    assert simple.is_simple and simple == LeniaRule(radius=8)
    assert simple.interactions == (edge,) and simple.to_metadata()["version"] == 1
    assert "edges" not in simple.to_dict()
    legacy = ClassicLenia.from_rule(simple, init="soup")
    assert legacy.state.ndim == 2 and np.shares_memory(legacy.frame(), legacy.state)
    assert write_lenia_experiment(legacy) == write_lenia_experiment(
        ClassicLenia(radius=8, init="soup")
    )
    staircase = simple.with_interaction(0, edge.replace(kernel_id=4))
    assert not staircase.is_simple and staircase.to_metadata()["version"] == 2
    kernel = ClassicLenia.from_rule(staircase).preview_step().kernel
    assert kernel[0, 0] == kernel[0, 1] == kernel[0, 2] / 2 == kernel[0, 6] / 2 > 0
    assert kernel[0, 7] == kernel[0, 8] == 0
    with pytest.raises(ValueError):
        LeniaRule(kernel_id=4)


def _rule() -> LeniaRule:
    a = LeniaInteraction(0, 1, mu=0.14, weights=(1, 0.5), ring_text="1,1/2")
    return LeniaRule.network(
        5,
        0.1,
        3,
        [a, a.replace(source=1, destination=2, mu=0.3), a.replace(destination=0)],
        time_steps=10,
    )


def test_shared_fft_cost_rule_validation_and_atomic_edits() -> None:
    rule = _rule()
    assert LeniaRule.from_metadata(rule.to_metadata()) == rule
    assert LeniaRule.from_json(rule.to_json()) == rule
    assert LeniaParams.from_json(rule.to_params().to_json()) == rule.to_params()
    assert rule.estimate_bytes((19, 17)) == 8 * 19 * 17 * (2 * 3 + 6 * 3 + 8)
    assert rule.estimate_bytes((19, 17), diagnostics=True) == 8 * 19 * 17 * (2 * 3 + 10 * 3 + 12)
    world = ClassicLenia.from_rule(rule, size=(513, 17), init="soup")
    spectra = world._spectra
    assert spectra[0] is spectra[1] is spectra[2]
    with patch.object(np.fft, "rfft2", wraps=np.fft.rfft2) as transform:
        world.step()
        assert transform.call_count == 2
    world.reconfigure(rule.with_interaction(1, rule.interactions[1].replace(strength=0.5)))
    assert world._spectra[1] is spectra[1]
    saved = world.snapshot()
    with pytest.raises(CancelledError):
        world.reconfigure(rule.replace(radius=6), is_current=lambda: False)
    with pytest.raises(ValueError):
        world.reconfigure(rule.with_interaction(1, rule.interactions[1].replace(radius_scale=2.0)))
    with pytest.raises(ValueError):
        world.reconfigure(LeniaRule(radius=5))
    assert world.snapshot() == saved and world._spectra[1] is spectra[1]
    with pytest.raises(ValueError, match="GiB"):
        ClassicLenia.from_rule(rule, size=(4096, 4096))
    for other in [FlowLenia(), AsymptoticLenia()]:
        with pytest.raises(ValueError):
            other.reconfigure(
                LeniaRule.network(5, 0.1, 1, [LeniaInteraction(), LeniaInteraction()])
            )


def test_invalid_networks_fail_before_simulation() -> None:
    a = LeniaInteraction()
    for channels, rows in [
        (0, [a]),
        (9, [a]),
        (1, []),
        (1, [a] * 65),
        (1, [a.replace(source=1)]),
        (2, [a.replace(destination=2)]),
        (2, [a, a.replace(growth_id=3)]),
        (2, [a.replace(strength=1e308)] * 2),
    ]:
        with pytest.raises(ValueError):
            LeniaRule.network(5, 0.1, channels, rows)
    for key, value in [
        ("source", -1),
        ("destination", True),
        ("strength", -1),
        ("strength", np.inf),
        ("radius_scale", 0),
        ("radius_scale", np.nan),
        ("kernel_id", 5),
        ("growth_id", 4),
    ]:
        with pytest.raises(ValueError):
            a.replace(**{key: value})
    invalid: list[dict[str, object]] = [
        {"channels": True},
        {"channels": 1},
        {"interactions": []},
        {"extra": 1},
        {"dt": 0.1},
    ]
    for changes in invalid:
        with pytest.raises(ValueError):
            LeniaRule.from_metadata({**_rule().to_metadata(), **changes})
    with pytest.raises(ValueError):
        ClassicLenia.from_rule(_rule(), size=(19, 17), init=np.zeros((17, 19)))


def test_planar_snapshots_separate_starts_and_composite_rendering() -> None:
    world = ClassicLenia.from_rule(_rule(), size=(19, 17))
    world.state.fill(0)
    world.channel(0)[2, 3] = 0.25
    world.channel(1)[2, 3] = 0.5
    world.channel(2)[2, 3] = 1.0
    world.set_start(world.state, 7)
    assert np.array_equal(world.frame(1), world.state[1])
    assert world.composite()[2, 3].tolist() == [64, 128, 255]
    assert world.composite((0.5, 1, 2))[2, 3].tolist() == [128, 128, 128]
    assert ClassicLenia.composite_rgb(world.frame(0))[2, 3].tolist() == [64] * 3
    with pytest.raises(ValueError):
        world.composite((1, 1))
    with pytest.raises(ValueError):
        world.composite((1, 0, 1))
    with pytest.raises(ValueError):
        world.channel(-1)
    world.clear_rect(3, 2, 3, 2)
    assert world.state.sum() == 0
    saved = world.snapshot()
    assert len(saved.state) == 8 * 3 * 17 * 19
    replay = ClassicLenia.restore(saved)
    assert replay.state.sum() == 0
    replay.reset()
    assert replay.generation == 7 and replay.state[:, 2, 3].tolist() == [0.25, 0.5, 1.0]
    assert replay.snapshot().state == saved.start
    with pytest.raises(ValueError):
        ClassicLenia.restore(replace(saved, start=saved.start[: 8 * 17 * 19]))


def test_measurements_comparison_and_search_select_the_target_plane() -> None:
    rule = _rule()
    field = np.zeros((3, 17, 19))
    field[0, 7:10, 5:10] = 0.2
    field[1, 5:10, 3:12] = 0.4
    field[2, 6:13, 5:14] = 0.8
    world = ClassicLenia.from_rule(rule, size=(19, 17), init=field)
    sample = LeniaTracker(channel=2).observe(world)
    assert sample is not None and sample.mass == field[2].sum()
    assert LeniaTracker(channel=2).measure(field, 0, 0).mass == sample.mass
    row = next(csv.DictReader(io.StringIO(lenia_csv([sample], "A"))))
    assert (row["channels"], row["channel"], row["arm"]) == ("3", "2", "A")
    edge = rule.interactions[1]
    tested = rule.with_interaction(1, edge.replace(mu=0.35))
    pair = LeniaComparison(world, tested, channel=2)
    pair.step()
    assert pair.sample_b.mass == pair.b.channel(2).sum()
    assert pair.sample_a.mass != pair.sample_b.mass
    with pytest.raises(ValueError):
        LeniaComparison(world, tested.replace(dt=0.2), channel=2)
    for channel, interaction in [(3, 0), (0, -1), (0, 3)]:
        with pytest.raises(ValueError):
            LeniaSearchRecipe(world, channel=channel, interaction=interaction)
    recipe = LeniaSearchRecipe(
        world,
        size=3,
        horizon=4,
        warmup=0,
        interval=1,
        rounds=1,
        batch_size=2,
        mutate_cells=True,
        channel=2,
        interaction=1,
    )
    assert recipe.target == edge
    search = LeniaSearch(recipe)
    search.advance()
    pause = write_lenia_search(search)
    resumed = read_lenia_search(pause).run(workers=2)
    search.run()
    assert write_lenia_search(resumed) == write_lenia_search(search)
    assert resumed.at(1, 1).rule == rule
    for result in resumed.results:
        assert result.rule.interactions[0::2] == rule.interactions[0::2]
        assert result.rule.radius == rule.radius and result.rule.dt == rule.dt
        assert result.target == edge.replace(mu=result.target.mu, sigma=result.target.sigma)
        if result.id >= 9:
            assert 2 * 17 * 19 <= result.candidate.cell_index < 3 * 17 * 19
        replay = result.candidate.create_validation_world(17)
        np.testing.assert_array_equal(replay.state[:2], field[:2])
        replay.step(recipe.horizon)
        assert replay.channel(2).sum() == result.trials[1].final_mass
    result = resumed.results[-1]
    assert result.compare().sample_a.channel == 2
    nearby = result.nearby()
    assert (nearby.channel, nearby.interaction, nearby.target) == (2, 1, result.target)
    np.testing.assert_array_equal(world.state, field)
