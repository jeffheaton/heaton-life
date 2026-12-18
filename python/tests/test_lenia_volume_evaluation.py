"""3D search and independent validation, including unmodified Chan CPU fields."""

import csv
import hashlib
from concurrent.futures import CancelledError
from pathlib import Path
from threading import Event
from zipfile import ZipFile

import numpy as np
import pytest

from heaton_life.lenia import (
    LeniaSearch,
    LeniaSearchOptions,
    LeniaSearchRecipe,
    LeniaVolumeCatalog,
    read_lenia_search,
    validate_candidate,
    write_lenia_search,
)
from heaton_life.lenia.search import _Descendants
from heaton_life.lenia.validation import _shape_period, _Shapes
from heaton_life.lenia.volume_search import _Trace

FIXTURE = Path(__file__).resolve().parents[2] / "vectors" / "lenia-volume-search"


def recipe(options: LeniaSearchOptions | None) -> LeniaSearchRecipe:
    start = LeniaVolumeCatalog.builtin().get("chan3d-003").create_world((32, 32, 32))
    return LeniaSearchRecipe(
        start,
        size=3,
        horizon=6,
        warmup=0,
        interval=1,
        rounds=2,
        batch_size=3,
        mutate_cells=True,
        options=options,
    )


@pytest.mark.parametrize("method", ["map_elites", "cma_me"])
def test_optimization_matches_vectors_and_resumes(method: str) -> None:
    options = LeniaSearchOptions(method, "speed", "mass", 5, True, (3, 2, 1))
    r = recipe(options)
    run = LeniaSearch(r)
    with pytest.raises(ValueError):
        run.lineage(0)
    while run.completed < 12:
        assert run.advance(2)
    checkpoint = write_lenia_search(run)
    assert checkpoint[:8] == b"HSEARCH4"
    restored = read_lenia_search(checkpoint)
    assert restored.recipe.options == options
    assert write_lenia_search(restored) == checkpoint
    run.run(1)
    assert write_lenia_search(restored.run(3)) == write_lenia_search(run)
    assert (
        run.best is not None
        and run.best.id == (3 if method == "map_elites" else 14)
        and run.best.nearby().options == options
    )
    assert len(run.elites) == (10 if method == "map_elites" else 14)
    assert [run.bin_for(e) for e in run.elites] == sorted({run.bin_for(e) for e in run.elites})
    with (FIXTURE / "search.csv").open() as stream, ZipFile(FIXTURE / "chan.zip") as oracle:
        expected = [row for row in csv.DictReader(stream) if row["method"] == method]
        assert len(expected) == 15
        for result, row in zip(run.results, expected, strict=True):
            c = result.candidate
            assert (c.id, c.parent_id, c.cell_index) == (
                int(row["id"]),
                int(row["parent"]),
                int(row["index"]),
            )
            assert (c.cell_value, c.rule.radius, c.rule.mu, c.rule.sigma, c.rule.dt) == tuple(
                float(row[k]) for k in ("value", "radius", "mu", "sigma", "dt")
            )
            assert run.lineage(c.id) == (
                (*run.lineage(c.parent_id), c.id) if c.parent_id >= 0 else (c.id,)
            )
            assert run.bin_for(result) == int(row["bin"])
            assert (result in run.elites) == bool(int(row["elite"]))
            for actual, field in zip(
                (*result.objective_scores, result.score),
                ("mover", "oscillator", "replicator", "score"),
                strict=True,
            ):
                assert abs(actual - float(row[field])) <= 1e-6
            m, o, p = result.objective_scores
            assert result.score == (3 * m + 2 * o + p) / 6
            for seed, key in [(0, "start"), (17, "perturbed")]:
                world = c.create_volume() if seed == 0 else c.create_validation_volume(seed)
                assert hashlib.sha256(world.state.astype("<f8").tobytes()).hexdigest() == row[key]
                world.step(6)
                field_bytes = oracle.read(f"{method}/{c.id}-{seed}.f64")
                np.testing.assert_allclose(
                    world.state.ravel(), np.frombuffer(field_bytes, "<f8"), atol=1e-6, rtol=0
                )

    if method == "map_elites":
        _verify_challenges(run)


def _verify_challenges(search: LeniaSearch) -> None:
    saved = write_lenia_search(search)
    candidate = search.results[4]
    report = validate_candidate(candidate, horizons=(4, 8), cadence=1)
    fixture = FIXTURE / "challenge.csv"
    actual = list(csv.reader(report.to_csv().splitlines()))
    expected = list(csv.reader(fixture.read_text().splitlines()))
    assert actual[0] == expected[0] and len(actual) == 15
    for got, want in zip(actual[1:], expected[1:], strict=True):
        for j, (left, right) in enumerate(zip(got, want, strict=True)):
            if j in (10, 15, 16, 17, 18, 19, 20, 25):
                assert float(left) == pytest.approx(float(right), rel=0, abs=1e-6)
            else:
                assert left == right

    cancel = Event()
    cancel.set()
    with pytest.raises(CancelledError):
        validate_candidate(candidate, cancel=cancel)
    assert saved == write_lenia_search(search)


def test_volume_seams_connect_and_unwrap_through_all_three_axes() -> None:
    trace = _Trace()
    field = np.zeros((12, 10, 8))
    field[-1, -1, -1] = field[0, 0, 0] = 1
    first = trace.observe(field, 0)
    assert first.area == 2 and len(first.components) == 1
    trace.observe(np.roll(field, (2, 3, 1), axis=(0, 1, 2)), 1)
    assert trace.distance == pytest.approx(14**0.5) and trace.direction == pytest.approx(1.0)
    field[:] = 0
    field[[1, 7], 5, 3] = 1
    ambiguous = trace.observe(field, 2)
    assert len(ambiguous.components) == 2 and trace.distance == 0


def test_volume_signatures_preserve_depth_and_confirm_daughters() -> None:
    trace = _Trace()
    shapes = _Shapes()
    for t in range(12):
        field = np.zeros((12, 10, 8))
        field[2:4, 3:5, 3:5] = 1
        if t % 2:
            # Identical XY projection and total mass, different depth profile.
            field[3, 3:5, 3:5] = 0
            field[4, 3:5, 3:5] = 1
        s = trace.observe(np.roll(field, t, axis=0), t)
        assert trace.tracker.labels is not None
        shapes.observe(s, trace.tracker.labels)
    assert _shape_period(shapes.history, 1) == 2

    trace = _Trace()
    shapes = _Shapes()
    split = _Descendants()
    for t in range(5):
        field = np.zeros((16, 10, 8))
        field[1:3, 3:5, 3:5] = 1
        if t:
            field[9:11, 3:5, 3:5] = 1
        if t == 1:
            field[3:9, 3, 3] = 1
        s = trace.observe(field, t)
        split.observe(s, trace.tracker, 4)
        assert trace.tracker.labels is not None
        shapes.observe(s, trace.tracker.labels)
    assert shapes.matched == split.duration == 3
