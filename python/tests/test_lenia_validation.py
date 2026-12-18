"""Behavioral controls and independent challenge conformance."""

import csv
from concurrent.futures import CancelledError
from pathlib import Path
from threading import Event

import numpy as np
import pytest

from heaton_life.lenia import (
    LeniaCatalog,
    LeniaCourse,
    LeniaSearch,
    LeniaSearchRecipe,
    LeniaTracker,
    lenia_csv,
    write_lenia_experiment,
    write_lenia_search,
)
from heaton_life.lenia.optimization import LeniaSearchOptions
from heaton_life.lenia.validation import _shape_period, _Shapes, flow_crossing, validate_candidate


def test_wall_tracker_respects_both_edges_and_linear_motion() -> None:
    world = LeniaCourse.create(LeniaCourse.published())
    world.state[:] = 0
    world.state[0, 30, [0, 63]] = 1
    bounded = LeniaTracker().observe(world)
    wrapped = LeniaTracker(topology="torus").observe(world)
    assert bounded is not None and wrapped is not None
    assert bounded.topology == "wall" and len(bounded.components) == 2
    assert bounded.x == 31.5
    assert wrapped.topology == "torus" and len(wrapped.components) == 1
    assert wrapped.x == pytest.approx(63.5)
    assert "topology" in lenia_csv([bounded]).splitlines()[0]
    assert "topology" not in lenia_csv([wrapped]).splitlines()[0]
    field = np.zeros((8, 12))
    field[0, 0] = 1
    tracker = LeniaTracker(topology="wall")
    tracker.measure(field, 0, 0)
    b = tracker.measure(np.roll(field, (-1, -1), axis=(0, 1)), 1, 1)
    assert (b.displacement_x, b.displacement_y) == (11, 7)
    field[-1, -1] = 1
    assert len(tracker.measure(field, 2, 2).components) == 2
    with pytest.raises(ValueError):
        LeniaTracker(topology="sphere")


def test_translation_aligned_recurrence_and_daughter_controls() -> None:
    for oscillates in (False, True):
        tracker = LeniaTracker()
        shapes = _Shapes()
        a = np.zeros((24, 24))
        a[8:10, 8:14] = 1
        for t in range(16):
            frame = a.T if oscillates and t % 2 else a
            sample = tracker.measure(np.roll(frame, t + 7, axis=1), t, t)
            assert tracker.labels is not None
            shapes.observe(sample, tracker.labels)
        assert _shape_period(shapes.history, 1) == (2 if oscillates else 0)
    for side in (2, 4):
        tracker = LeniaTracker()
        shapes = _Shapes()
        for t in range(5):
            a = np.zeros((24, 24))
            a[8:12, 2:6] = 1
            if t:
                a[8 : 8 + side, 15 : 15 + side] = 1
            if t == 1:
                a[8, 6:15] = 1
            sample = tracker.measure(a, t, t)
            assert tracker.labels is not None
            shapes.observe(sample, tracker.labels)
        assert shapes.matched == (3 if side == 4 else 0)


def test_crossing_positive_and_stress_controls() -> None:
    for i in (3, 6):
        world = LeniaCourse.create(LeniaCourse.published(), i)
        saved = write_lenia_experiment(world)
        result = flow_crossing(world)
        assert result.initial == 0
        assert result.first_sustained == (19 if i == 3 else None)
        assert result.final == pytest.approx(0.16160778606893247 if i == 3 else 0, abs=1e-12)
        assert write_lenia_experiment(world) == saved


def test_validation_shared_vector_and_immutable_selection() -> None:
    world = LeniaCatalog.builtin().get("chan-d6475252fc81b1c0").create_world((64, 64))
    recipe = LeniaSearchRecipe(
        world,
        size=1,
        horizon=16,
        warmup=4,
        validation_seeds=(17, 731),
        options=LeniaSearchOptions(weights=(3, 1, 1)),
    )
    search = LeniaSearch(recipe).run()
    saved = write_lenia_search(search)
    candidate = search.results[0]
    report = validate_candidate(candidate, horizons=(32, 128))
    assert report.version == 2 and report.objective == "blend-3-1-1"
    assert {t.seed for t in report.trials if t.arm == "seed"} == {732, 733}
    final = [t for t in report.trials if t.horizon == 128 and t.arm not in ("control", "ancestor")]
    assert len(final) == 5 and report.ancestor_score == report.trials[3].score
    assert report.score == pytest.approx(np.mean([t.score for t in final]))
    assert report.score_std_dev == pytest.approx(np.std([t.score for t in final]))
    assert report.survival == sum(t.survived for t in final) / 5
    assert report.worst_score == min(t.score for t in final)
    fixture = Path(__file__).resolve().parents[2] / "vectors/lenia-validation/orbium.csv"
    actual = list(csv.reader(report.to_csv().splitlines()))
    expected = list(csv.reader(fixture.read_text().splitlines()))
    assert actual[0] == expected[0] and len(actual) == 15
    for got, want in zip(actual[1:], expected[1:], strict=True):
        for j, (left, right) in enumerate(zip(got, want, strict=True)):
            if j in (10, 15, 16, 17, 18, 19, 20, 25):
                assert float(left) == pytest.approx(float(right), rel=0, abs=1e-6)
            else:
                assert left == right
    for seeds in [(), (17,), (42,), (0,), (6, 6), (-1,), (1 << 32,)]:
        with pytest.raises(ValueError):
            validate_candidate(candidate, seeds=seeds)
    for windows in [(), (8, 8), (8, 4), (0,), (5,), (100004,)]:
        with pytest.raises(ValueError):
            validate_candidate(candidate, horizons=windows)
    cancel = Event()
    cancel.set()
    with pytest.raises(CancelledError):
        validate_candidate(candidate, cancel=cancel)
    assert write_lenia_search(search) == saved
