"""Flow course exchange, leakage controls and reference fields."""

import csv
import hashlib
import struct
from concurrent.futures import CancelledError
from pathlib import Path
from threading import Event
from zipfile import ZipFile

import numpy as np
import pytest

from heaton_life.lenia import (
    FlowCourse,
    FlowCourseCase,
    FlowLenia,
    LeniaCourse,
    read_lenia_experiment,
    write_lenia_experiment,
)

VECTORS = Path(__file__).resolve().parents[2] / "vectors"
CUSTOM = VECTORS / "lenia-custom-course"


def test_captured_layouts_and_training_table() -> None:
    raw = (CUSTOM / "custom.hcourse").read_bytes()
    course = FlowCourse.read(raw)
    assert course.write() == raw
    assert (course.trial_count, course.candidate_count, course.first_held_out) == (20, 6, 1)
    progress = []
    fit = course.train(progress=lambda i, n: progress.append((i, n)))
    assert progress == [(i, 6) for i in range(1, 7)]
    assert fit.winner_index == 3 and fit.winner.interactions[0] == course.rule.interactions[0]
    assert fit.winner.interactions[1].sigma == 0.04
    assert fit.fitted[1].progress > fit.baseline[1].progress
    reference = (CUSTOM / "results.csv").read_text().splitlines()
    rows = fit.to_csv().splitlines()
    assert len(rows) == 21 and reference[0] == rows[0]
    for expected, actual in zip(csv.reader(reference[1:]), csv.reader(rows[1:]), strict=True):
        assert expected[:13] == actual[:13]
        np.testing.assert_allclose(
            [float(x) for x in expected[13:]], [float(x) for x in actual[13:]], atol=1e-6, rtol=0
        )
    for i, case in enumerate(course.cases):
        trial = read_lenia_experiment(fit.export(i))
        baseline = fit.create(i, False)
        assert isinstance(trial, FlowLenia) and trial.rule == fit.winner
        assert trial.generation == 1 and trial.same_environment(baseline)
        assert trial.matches_start and len(trial.events) == 3
        assert trial.injected > 0 and trial.parameters is not None
        assert np.array_equal(trial.state, baseline.state)
        trial.step(course.steps)
        assert trial.mass == pytest.approx(fit.fitted[i].mass, abs=1e-6, rel=0)
        trial.reset()
        assert trial.matches_start and trial.same_environment(case.create())
    assert course.write() == raw


@pytest.mark.parametrize("goal", ["progress", "recovery", "robustness"])
def test_selection_is_independent_of_tests_and_source_edits(goal: str) -> None:
    world = FlowLenia.example(size=(32, 36))
    world.step(2)
    case = FlowCourseCase(world, "train", 6, 9)
    world.set_wall(2, 2)
    held = FlowCourseCase(world, "held out", 4, 6)
    world.set_resource(12, 14, 0.02)
    other = FlowCourseCase(world, "stress", 8, 5)
    assert not case.create().walls[2, 2] and held.create().resources[14, 12] == 0
    a = FlowCourse([held, case], 2, 1, goal, [0.17, 0.17], [0.08])
    b = FlowCourse([case, other, held], 2, 1, goal, [0.17, 0.17], [0.08])
    fit = a.train()
    assert fit.training == b.train().training
    assert fit.winner_index == 0
    assert fit.training[0] == getattr(fit.fitted[1], goal)
    assert FlowCourse.read(a.write()).write() == a.write()
    stop = Event()
    with pytest.raises(CancelledError):
        a.train(cancel=stop, progress=lambda i, n: stop.set() if i == n else None)
    assert a.cases[1].create().matches_start


def test_invalid_splits_rules_and_budgets() -> None:
    w = LeniaCourse.create(LeniaCourse.rule())
    training = FlowCourseCase(w, "train", 1, 1)
    held = FlowCourseCase(w, "held out", 10, 9)
    with pytest.raises(ValueError, match="duplicate"):
        FlowCourse([training, held])
    with pytest.raises(ValueError, match="held-out"):
        FlowCourse([training, training])
    with pytest.raises(ValueError):
        FlowCourseCase(w, "train", -1, 10)
    with pytest.raises(ValueError):
        FlowCourseCase(FlowLenia.example(), "test", 0, 0)
    held = FlowCourseCase(LeniaCourse.create(LeniaCourse.published()), "held out", 10, 10)
    with pytest.raises(ValueError, match="same rule"):
        FlowCourse([training, held])
    examples = FlowCourse.standard().cases
    for values in [(), (float("inf"),), (0.0,), (-1.0,), (1.0,) * 257]:
        with pytest.raises(ValueError):
            FlowCourse(examples, widths=values)
    for steps in [0, True, 4097, 2**31]:
        with pytest.raises(ValueError):
            FlowCourse(examples, steps=steps)
    with pytest.raises(ValueError):
        FlowCourse(examples, interaction=2)
    with pytest.raises(ValueError):
        read_lenia_experiment(training.experiment, memory_bytes=100)
    with pytest.raises(ValueError):
        FlowCourseCase(FlowLenia(size=(64, 64)), "train", 1, 1)


def test_reject_changed_control_even_after_rehash() -> None:
    raw = (CUSTOM / "custom.hcourse").read_bytes()

    def reject(payload: bytes) -> None:
        with pytest.raises(ValueError):
            FlowCourse.read(payload + hashlib.sha256(payload).digest())

    with pytest.raises(ValueError):
        FlowCourse.read(raw[:-1] + bytes([raw[-1] ^ 1]))
    reject(raw[:-32] + b"x")
    reject(raw[:-33])
    record = 32 + 8 * (3 + 2)
    for offset, n in (
        (0, 0),
        (8, 0),
        (12, -1),
        (16, 3),
        (20, 2**31 - 1),
        (24, 0),
        (28, 33),
        (record, 8),
        (record + 4, 32),
        (record + 12, -1),
    ):
        payload = bytearray(raw[:-32])
        struct.pack_into("<i", payload, offset, n)
        reject(bytes(payload))
    first = FlowCourse.read(raw).cases[0]
    world = first.create()
    world.set_resource(0, 0, 0.03)
    modified = write_lenia_experiment(world)
    assert not world.matches_start
    reject(
        raw[: record + 12]
        + struct.pack("<i", len(modified))
        + modified
        + raw[record + 16 + len(first.experiment) : -32]
    )


@pytest.mark.parametrize("profile", ["single", "coupled", "embedded", "boundary"])
def test_course_export_preserves_plantec_fields(profile: str) -> None:
    with ZipFile(VECTORS / "lenia-flow-environments" / "plantec-fields.zip") as z:
        world = read_lenia_experiment(z.read(profile + ".hlenia"))
        assert isinstance(world, FlowLenia)
        held = FlowCourseCase(world, "held out", 0, 0)
        world.set_wall(0, 0, not bool(world.walls[0, 0]))
        training = FlowCourseCase(world, "train", 1, 1)
        edge = world.rule.interactions[0]
        course = FlowCourse([training, held], 10, means=[edge.mu], widths=[edge.sigma])
        fit = FlowCourse.read(course.write()).train()
        replay = read_lenia_experiment(fit.export(1))
        assert isinstance(replay, FlowLenia)
        for g in (0, 1, 5, 10):
            replay.step(g - replay.generation)
            target = np.frombuffer(z.read(f"{profile}-{g}.f64"), "<f8")
            density = float(np.max(np.abs(replay.state.ravel() - target)))
            parameter = 0.0
            if profile == "embedded":
                assert replay.parameters is not None
                expected = np.frombuffer(z.read(f"{profile}-{g}-p.f64"), "<f8")
                parameter = float(np.max(np.abs(replay.parameters.ravel() - expected)))
            assert max(density, parameter) <= (1e-6 if g else 0)
            print(f"FLOWCOURSE {profile} {g} {density} {parameter}")
        assert replay.mass == pytest.approx(fit.fitted[1].mass, rel=0, abs=1e-6)
