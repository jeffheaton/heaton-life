"""Spec tests for observation points, behavior traces and linked A/B experiments."""

from __future__ import annotations

import csv
import io
import math
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from heaton_life.lenia import (
    AsymptoticLenia,
    ClassicLenia,
    FlowLenia,
    LeniaCatalog,
    LeniaComparison,
    LeniaComponent,
    LeniaDiagnostics,
    LeniaRule,
    LeniaTracker,
    lenia_csv,
    read_lenia_experiment,
    write_lenia_experiment,
)

VARIANTS = (ClassicLenia, AsymptoticLenia, FlowLenia)
TRACE = Path(__file__).resolve().parents[2] / "vectors" / "lenia-behavior" / "trace.csv"


def test_all_530_classic_diagnostics_and_trackers_leave_evolution_unchanged() -> None:
    entries = LeniaCatalog.builtin().entries
    assert len(entries) == 530
    for item in entries:
        baseline, observed = item.create_world(), item.create_world()
        tracker = LeniaTracker()
        initial = tracker.observe(observed)
        assert initial is not None and initial.specimen_id == item.id
        preview = observed.preview_step()
        assert observed.generation == 0 and observed.state.tobytes() == baseline.state.tobytes()
        baseline.step()
        capture = observed.step_diagnostics()
        assert capture.input_generation == 0 and observed.generation == 1
        assert preview.next_state.tobytes() == capture.next_state.tobytes()
        assert capture.next_state.tobytes() == baseline.state.tobytes(), item.id
        sample = tracker.observe(observed)
        assert sample is not None and sample.elapsed == item.rule.dt and sample.revision == 0
        assert observed.state.tobytes() == baseline.state.tobytes()
        assert observed.copy_start().tobytes() == baseline.copy_start().tobytes()


@pytest.mark.parametrize("variant", VARIANTS)
def test_one_update_exposes_actual_intermediates_and_isolated_planes(
    variant: type[ClassicLenia | AsymptoticLenia | FlowLenia],
) -> None:
    world = variant(size=(37, 31), radius=6, seed=9)
    with patch.object(
        world, "_diagnostics", side_effect=AssertionError("observation was disabled")
    ):
        world.step(3)
    start = world.state.copy()
    preview = world.preview_step()
    assert preview.input_generation == world.generation == 3
    np.testing.assert_array_equal(world.state, start)
    assert preview.kernel.sum() == pytest.approx(1)
    assert preview.kernel[0, 0] == 0.0
    kernel = np.fft.fft2(preview.kernel)
    np.testing.assert_allclose(
        preview.potential, np.fft.ifft2(np.fft.fft2(start) * kernel).real, atol=1e-12
    )
    np.testing.assert_array_equal(preview.growth, world.growth_response(preview.potential))
    np.testing.assert_array_equal(preview.change, preview.next_state - start)
    if isinstance(world, ClassicLenia):
        np.testing.assert_array_equal(
            preview.next_state, np.clip(start + world.params.dt * preview.growth, 0, 1)
        )
    elif isinstance(world, AsymptoticLenia):
        target = (preview.growth + 1) / 2
        np.testing.assert_array_equal(
            preview.next_state, start + world.params.dt * (target - start)
        )
    else:
        assert preview.velocity_x is not None and preview.velocity_y is not None
        assert preview.transported is preview.next_state
        assert preview.transported.sum() == pytest.approx(start.sum())
    with pytest.raises(ValueError):
        preview.state[0, 0] = 0
    world.step()
    np.testing.assert_array_equal(preview.next_state, world.state)
    current = world.step_diagnostics()
    assert not np.shares_memory(current.next_state, world.state)
    world.state.fill(0.0)
    np.testing.assert_array_equal(current.state, preview.next_state)
    assert current.next_state.max() > 0


def test_clipped_change_is_not_a_growth_rate() -> None:
    world = ClassicLenia(size=(9, 9), radius=3, init=np.zeros((9, 9)), dt=0.4)
    d = world.step_diagnostics()
    assert d.growth.max() < -0.9
    assert not d.change.any()
    assert d.velocity_x is d.velocity_y is d.transported is None


def test_flow_density_above_one_survives_display_files_and_metrics() -> None:
    field = np.zeros((9, 9))
    field[4, 4] = 4
    field[4, 3] = 2
    sim = FlowLenia(size=(9, 9), radius=3, init=field)
    sample = LeniaTracker().observe(sim)
    assert sample is not None and sample.mass == 6 and sample.peak == 4 and sample.area == 2
    frame = sim.frame()
    assert frame.max() == 1 and frame[4, 3] == 0.5
    np.testing.assert_array_equal(read_lenia_experiment(write_lenia_experiment(sim)).state, field)
    capture = sim.step_diagnostics()
    # alpha = 1 at (4,4). The x-gradient of density there is -1.
    assert capture.velocity_x is not None and capture.velocity_x[4, 4] == 1.0
    assert capture.velocity_y is not None and capture.velocity_y[4, 4] == 0.0
    assert sim.state.sum() == pytest.approx(6)
    assert capture.transported is not None and capture.transported.max() > 1


def test_signed_display_uses_a_neutral_midpoint_and_reports_its_scale() -> None:
    data = np.array([-0.2, 0.0, 0.2])
    frame, scale = LeniaDiagnostics.normalize(data, signed=True, fit=True)
    assert scale == 0.2
    np.testing.assert_array_equal(frame, [0, 0.5, 1])
    frame, scale = LeniaDiagnostics.normalize(data, signed=True)
    assert scale == 1
    np.testing.assert_allclose(frame, [0.4, 0.5, 0.6])
    assert LeniaDiagnostics.normalize(np.zeros((1, 1)), fit=True)[1] == 1
    frame, scale = LeniaDiagnostics.normalize(np.array([-2.0, 0.0, 1.0]))
    assert scale == 2
    np.testing.assert_array_equal(frame, [0, 0, 0.5])


def test_shared_trace_seam_motion_and_mass_period() -> None:
    tracker = LeniaTracker()
    with TRACE.open(newline="") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 9
    for row in rows:
        field = np.zeros((16, 16))
        x, y = int(row["x"]), int(row["y"])
        field[y, x] = float(row["mass"])
        sample = tracker.measure(field, int(row["generation"]), float(row["elapsed"]))
        assert sample.x == pytest.approx(x)
        assert sample.y == pytest.approx(y)
        assert sample.displacement_x == pytest.approx(sample.generation)
        assert sample.displacement_y == 0
        assert sample.orientation is None
        if row["speed"]:
            assert sample.speed == pytest.approx(float(row["speed"])) and sample.heading == 0
        else:
            assert sample.speed is sample.heading is None
        if row["period"]:
            assert sample.period == pytest.approx(float(row["period"])) and sample.confidence == 1
        else:
            assert sample.period is sample.confidence is None


def test_unknown_position_breaks_motion_and_symmetric_bodies_have_no_orientation() -> None:
    field = np.zeros((16, 16))
    tracker = LeniaTracker(threshold=0.5, runaway=0.75)
    empty = tracker.measure(field, 0, 0)
    assert empty.extinct and empty.x is empty.y is empty.speed is None
    field[6:9, 6:9] = 1
    first = tracker.measure(field, 1, 1)
    assert first.orientation is first.speed is None
    static = tracker.measure(field, 2, 2)
    assert static.speed == 0 and static.heading is None and not static.runaway
    field.fill(1.0)
    uniform = tracker.measure(field, 3, 3)
    assert uniform.runaway and uniform.x is uniform.y is uniform.orientation is None
    field.fill(0)
    field[12, 1:5] = 0.5
    after = tracker.measure(field, 4, 4)
    assert after.extinct and after.mass == 2 and after.area == 0
    assert after.x == pytest.approx(2.5) and after.displacement_x == 0 and after.speed is None
    assert after.orientation == 0


def test_wrapped_orientation_and_shortest_angular_displacement() -> None:
    tracker = LeniaTracker()
    field = np.zeros((11, 11))
    field[4, [10, 0, 1]] = 1
    a = tracker.measure(field, 0, 0)
    assert a.x == 0 and a.orientation == 0 and a.angular_speed is None
    field.fill(0)
    field[[5, 4, 3], [10, 0, 1]] = 1
    b = tracker.measure(field, 1, 0.5)
    assert b.orientation == pytest.approx(3 * math.pi / 4)
    assert b.angular_speed == pytest.approx(-math.pi / 2)


def test_components_wrap_diagonally_and_match_by_overlap_then_id() -> None:
    tracker = LeniaTracker()
    field = np.zeros((12, 12))
    field[0, 0:6] = 1
    field[-1, -1] = 1
    initial = tracker.measure(field, 0, 0)
    assert initial.components == (LeniaComponent(1, 7),)
    field[0, 2] = 0
    split = tracker.measure(field, 1, 1)
    assert split.components == (LeniaComponent(1, 3), LeniaComponent(2, 3))
    assert split.splits == (1,) and not split.merges
    labels = tracker.labels
    assert labels is not None and labels[-1, -1] == labels[0, 0] == 1 and labels[0, 5] == 2
    labels.fill(0)
    field[0, 2] = 1
    merge = tracker.measure(field, 2, 2)
    assert merge.components == initial.components and merge.merges == (1,) and not merge.splits


def test_period_requires_repeated_reversals_and_resets_on_rule_change() -> None:
    tracker = LeniaTracker()
    for gen in range(150):
        sample = tracker.measure([[1 + gen / 10]], gen, gen)
        assert sample.period is sample.confidence is None
    tracker.reset()
    for gen in range(150):
        sample = tracker.measure([[123456.1]], gen, gen)
        assert sample.period is sample.confidence is None
    tracker.reset()
    for gen in range(12):
        sample = tracker.measure([[1.0 if gen % 4 < 2 else 0.5]], gen, gen / 4)
    assert sample.period == 1 and sample.confidence == 1
    assert tracker.measure([[1.0]], 12, 3, revision=1).period is None


def test_cadence_integrates_dt_and_revision_between_samples() -> None:
    sim = ClassicLenia(radius=3, size=(9, 9), dt=0.1)
    tracker = LeniaTracker(cadence=3)
    assert tracker.observe(sim) is not None
    sim.step()
    assert tracker.observe(sim) is None
    sim.reconfigure(sim.rule.replace(dt=0.25))
    sim.step()
    assert tracker.observe(sim) is None
    sim.reconfigure(sim.rule.replace(sigma=0.04))
    sim.step()
    sample = tracker.observe(sim)
    assert sample is not None and sample.elapsed == pytest.approx(0.6)
    assert sample.revision == 2 and sample.cadence == 3
    with pytest.raises(ValueError):
        tracker.observe(sim)
    sim.step(4)
    with pytest.raises(ValueError):
        tracker.observe(sim)


def test_raw_trace_validation_and_csv_metadata() -> None:
    tracker = LeniaTracker()
    sample = tracker.measure([[0, 1]], 0, 0)
    for invalid in ([[0, float("nan")]], [[0, 1], [1, 0]], [[float("inf"), 0]]):
        with pytest.raises(ValueError):
            tracker.measure(invalid, 1, 0.1)
        assert tracker.last is sample
    text = lenia_csv([replace(sample, specimen_id='=formula,"x"')], arm="B")
    row = next(csv.DictReader(io.StringIO(text)))
    assert row["speed"] == row["heading"] == row["period"] == ""
    assert row["family"] == "field" and row["units"] == "cell|sim_time|rad" and row["arm"] == "B"
    assert row["specimen_id"] == "'" + '=formula,"x"'
    assert row["component_ids"] == "1" and float(row["threshold"]) == 0.05


@pytest.mark.parametrize("variant", VARIANTS)
def test_identical_controls_restore_the_frozen_current_field_and_rule(
    variant: type[ClassicLenia | AsymptoticLenia | FlowLenia],
) -> None:
    sim = variant(size=(32, 31), radius=7, seed=42)
    sim.step(7)
    before = sim.state.copy()
    pair = LeniaComparison(sim)
    sim.state.fill(0)
    assert pair.a is not pair.b and not np.shares_memory(pair.a.state, pair.b.state)
    for _ in range(8):
        pair.step()
        assert pair.sample_a == pair.sample_b
        np.testing.assert_array_equal(pair.a.state, pair.b.state)
    pair.a.reconfigure(pair.a.rule.replace(mu=0.125))
    with pytest.raises(ValueError):
        pair.step()
    pair.reset()
    for world in (pair.a, pair.b):
        assert world.generation == world.start_generation == 7 and world.rule == sim.rule
        np.testing.assert_array_equal(world.state, before)
    assert pair.sample_a.elapsed == pair.sample_b.elapsed == 0 and sim.generation == 7


def test_orbium_comparison_matches_chans_control_and_edited_traces() -> None:
    entry = LeniaCatalog.builtin().get("chan-5eee3cb8e158551d")
    assert entry.code == "O2v" and entry.time_steps == 320 and entry.rule.sigma == 0.004
    world = entry.create_world()
    world.step(150)
    pair = LeniaComparison(world, world.rule.replace(sigma=0.005), threshold=0.05)
    control, edited = [pair.sample_a], [pair.sample_b]
    for _ in range(50):
        pair.step()
        control.append(pair.sample_a)
        edited.append(pair.sample_b)

    with TRACE.with_name("orbium.csv").open(newline="") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 102
    for i, (sample, row) in enumerate(zip(control + edited, rows, strict=True)):
        arm, sigma = ("A", 0.004) if i < 51 else ("B", 0.005)
        assert row["arm"] == arm and float(row["sigma"]) == sigma
        assert sample.generation == int(row["generation"]) == 150 + i % 51
        assert sample.elapsed == pytest.approx(float(row["elapsed"]), abs=1e-12, rel=0)
        assert sample.mass == pytest.approx(float(row["mass"]), abs=1e-6, rel=0)
        assert sample.peak == pytest.approx(float(row["peak"]), abs=1e-6, rel=0)
        assert sample.threshold == 0.05 and sample.area == int(row["area"])


def test_comparison_alignment_and_invalid_settings_are_atomic() -> None:
    sim = ClassicLenia(size=(11, 11), radius=4, dt=0.1)
    sim.step(3)
    pair = LeniaComparison(sim, sim.rule.replace(dt=0.25), by_time=True)
    for i in range(1, 12):
        pair.step()
        assert pair.a.generation == 3 + i and pair.b.generation == 3 + math.ceil(i * 2 / 5)
        assert pair.sample_a.elapsed == pytest.approx(i / 10)
        assert pair.sample_b.elapsed == pytest.approx(math.ceil(i * 2 / 5) / 4)
    pair.reset()
    pair.step(5, by_time=False)
    assert pair.a.generation == pair.b.generation == 8
    assert pair.sample_a.elapsed == 0.5 and pair.sample_b.elapsed == 1.25
    with pytest.raises(ValueError):
        LeniaComparison(sim, sim.rule.replace(radius=3, sigma=0.02))
    unsafe = LeniaComparison(sim, sim.rule.replace(dt=1e-12), by_time=True)
    with pytest.raises(ValueError):
        unsafe.step()
    assert unsafe.a.generation == unsafe.b.generation == sim.generation == 3


def test_flow_theta_and_common_numeric_fields_are_independent() -> None:
    flow = FlowLenia(size=(11, 11), radius=4)
    pair = LeniaComparison(flow, theta=0.125)
    assert isinstance(pair.b, FlowLenia) and pair.b.params.theta == 0.125
    with pytest.raises(ValueError):
        LeniaComparison(flow, flow.rule.replace(dt=0.1), theta=0.5)
    field = np.zeros((11, 12))
    field[4, 3] = 0.75
    cross = LeniaComparison.from_field(field, "lenia-classic", "lenia-flow", seed=23)
    assert cross.a.rule == cross.b.rule == LeniaRule(radius=5)
    assert cross.sample_a.specimen_id == cross.sample_b.specimen_id == ""
    assert cross.sample_a.seed == cross.sample_b.seed == 23
    field.fill(2)
    cross.step()
    assert not np.array_equal(cross.a.state, cross.b.state)
    cross.reset()
    assert cross.sample_a.mass == cross.sample_b.mass == 0.75
    with pytest.raises(ValueError):
        LeniaComparison.from_field(field, "lenia-classic", "lenia-flow")
