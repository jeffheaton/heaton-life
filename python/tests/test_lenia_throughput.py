"""Structural checks for Phase 7. Wall-clock performance belongs in benchmarks."""

from __future__ import annotations

import pickle
from concurrent.futures import CancelledError
from dataclasses import replace
from threading import Event
from unittest.mock import patch

import numpy as np
import pytest

from heaton_life.lenia import (
    ClassicLenia,
    FlowLenia,
    FlowScenario,
    LeniaCatalog,
    LeniaInteraction,
    LeniaRule,
    LeniaSearch,
    LeniaSearchRecipe,
    decode_lenia_cells,
    expanded_example,
    read_lenia_search,
    write_lenia_experiment,
    write_lenia_search,
)
from heaton_life.lenia._components import ComponentTracker, _regions


def test_cached_crops_are_isolated_and_manifest_checks_are_not_cached() -> None:
    item = LeniaCatalog.builtin().get("chan-5eee3cb8e158551d")
    crop = item.decode()
    expected = crop.copy()
    crop.fill(255)
    np.testing.assert_array_equal(item.decode(), expected)
    with pytest.raises(ValueError, match="manifest"):
        replace(item, cells_sha256="0" * 64).decode()
    with pytest.raises(ValueError, match="manifest"):
        replace(item, width=item.width + 1).decode()
    assert decode_lenia_cells("A!")[0, 0] != decode_lenia_cells("B!")[0, 0]


def test_growth_response_accepts_a_single_sample() -> None:
    world = ClassicLenia()
    for growth_id in (1, 2, 3):
        world.reconfigure(world.rule.replace(growth_id=growth_id))
        sample = np.array(0.123)
        expected = world.growth_response(sample.reshape(1))[0]
        assert world.growth_response(sample) == expected
        assert sample == 0.123


def test_python_snapshots_rebuild_derived_state() -> None:
    world = ClassicLenia(size=(37, 33), radius=4)
    recipe = LeniaSearchRecipe(world)
    # Simulate a snapshot made before use tables and cached controls.
    del world._last_source, world._last_kernel
    restored, cloned = pickle.loads(pickle.dumps((world, recipe)))
    assert restored.rule == cloned.rule == recipe.rule
    assert not restored._kfft.flags.writeable
    restored.step()
    fresh = cloned.create_world()
    fresh.step()
    np.testing.assert_array_equal(fresh.state, restored.state)


def test_duplicate_kernels_reuse_one_potential_and_keep_distinct_growth() -> None:
    first = LeniaInteraction(mu=0.16)
    other = first.replace(mu=0.20)
    # The kernels coincide on one source even though the growth curves do not.
    rule = LeniaRule.network(5, 0.1, 1, (first, other))
    world = ClassicLenia.from_rule(rule, size=(33, 31))
    with patch.object(np.fft, "irfft2", wraps=np.fft.irfft2) as inverse:
        preview = world.preview_step(0)
        assert inverse.call_count == 1
    other_view = world.preview_step(1)
    np.testing.assert_array_equal(preview.potential, other_view.potential)
    assert preview.response is not None and other_view.response is not None
    assert not np.array_equal(preview.response, other_view.response)
    world.step()
    np.testing.assert_array_equal(world.state, preview.next_state)
    world.reconfigure(rule.with_interaction(0, first.replace(radius_scale=0.8)))
    with patch.object(np.fft, "irfft2", wraps=np.fft.irfft2) as inverse:
        world.step()
        assert inverse.call_count == 2


def test_plantec_profile_reuses_only_matching_readonly_spectra() -> None:
    w = FlowLenia.example()
    spectrum = w._spectra[0]
    assert not spectrum.flags.writeable
    edge = w.rule.interactions[0]
    w.reconfigure(w.rule.with_interaction(0, edge.replace(mu=0.18)))
    assert w._spectra[0] is spectrum
    w.reconfigure(w.rule.with_interaction(0, edge.replace(radius_scale=0.82)))
    assert w._spectra[0] is not spectrum


@pytest.mark.parametrize("offset", [(0, 0), (4, 6), (8, 3), (0, 5)])
def test_sparse_labels_respect_wrap_and_empty_margins(offset: tuple[int, int]) -> None:
    mask = np.zeros((9, 13), dtype=np.bool_)
    mask[0, 0] = mask[0, -1] = mask[-1, 0] = mask[3, 2] = mask[5, 6] = True
    tracker = ComponentTracker()
    shifted = np.roll(mask, offset, axis=(0, 1))
    expected, n = _regions(shifted)
    components, _, _ = tracker.update(shifted)
    assert len(components) == n
    np.testing.assert_array_equal(tracker.labels, expected)
    tracker.update(np.zeros_like(mask))
    assert not np.any(tracker.labels)


def test_worker_budget_preserves_batches_archives_and_validation_starts() -> None:
    world = ClassicLenia(size=(37, 33), radius=4)
    r = LeniaSearchRecipe(world, 3, 4, 0, 2, batch_size=4, rounds=2, mutate_cells=True)
    assert r.worker_bytes == 8 * 37 * 33 * 34
    assert r.worker_limit(8, 2 * r.worker_bytes) == 2
    assert r.worker_limit(16) == 4
    with pytest.raises(ValueError, match="memory_bytes"):
        LeniaSearch(r, memory_bytes=r.worker_bytes - 1)
    with pytest.raises(ValueError, match="memory_bytes"):
        r.worker_limit(4, True)
    a, b = r.create_world(), r.create_world()
    assert a._kfft is b._kfft and not a._kfft.flags.writeable
    a.state.fill(0)
    a.set_start()
    world.state.fill(0)
    b.reset()
    assert b.state.sum() > 0
    baseline = LeniaSearch(r).run(1)
    limited = LeniaSearch(r, memory_bytes=r.worker_bytes)
    assert limited.advance(workers=8) and limited.completed == r.batch_size
    resumed = read_lenia_search(write_lenia_search(limited))
    for run in (limited, resumed):
        assert write_lenia_search(run.run(8)) == write_lenia_search(baseline)
    expanded = LeniaSearchRecipe(expanded_example(3, size=(128, 128)))
    assert expanded.worker_bytes == 8 * 128 * 128 * (24 + 8 * 3 + 2 * 9)


def test_flow_retains_input_order_for_mass_sums() -> None:
    for world in (FlowLenia(), FlowLenia.example()):
        world.set_state(np.asfortranarray(world.state))
        contiguous = world.fork()
        world.step(4)
        contiguous.step(4)
        np.testing.assert_array_equal(world.state, contiguous.state)
        assert world.state.flags.f_contiguous
        assert world.mass == float(np.asfortranarray(contiguous.state).sum())


def test_flow_search_uses_one_control_per_diffusion_and_cancels() -> None:
    w = FlowLenia.example()
    original = write_lenia_experiment(w)
    command = Event()
    step = FlowLenia.step
    calls = 0

    def count(world: FlowLenia, n: int = 1) -> None:
        nonlocal calls
        calls += n
        step(world, n)

    with patch.object(FlowLenia, "step", count):
        result = FlowScenario.search(w, 3, 49, 32, "recovery")
    # Three settings plus one held-out evaluation, each with 1 control and 2 trials.
    assert calls == 4 * 3 * 3
    controls = [
        FlowScenario.run(result.world, 3, 49, 32, layout)
        for layout in ("open", "upper", "lower", "center")
    ]
    assert result.training == (controls[0].recovery + controls[1].recovery) / 2
    assert result.held_out == (controls[2].recovery + controls[3].recovery) / 2

    def interrupt(world: FlowLenia, n: int = 1) -> None:
        count(world, n)
        command.set()

    with patch.object(FlowLenia, "step", interrupt), pytest.raises(CancelledError):
        FlowScenario.search(w, 3, 49, 32, "recovery", cancel=command)
    assert calls == 4 * 3 * 3 + 1
    with pytest.raises(CancelledError):
        FlowScenario.run(w, 3, 49, 32, cancel=command)
    assert write_lenia_experiment(w) == original
