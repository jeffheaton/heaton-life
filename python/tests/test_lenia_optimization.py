"""Behavior-map, emitter, fitness and archive checks from spec/lenia-optimization.md."""

import csv
import hashlib
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
import pytest

from heaton_life.lenia import (
    LeniaCatalog,
    LeniaSearch,
    LeniaSearchOptions,
    LeniaSearchRecipe,
    read_lenia_search,
    write_lenia_search,
)

FIXTURE = Path(__file__).resolve().parents[2] / "vectors" / "lenia-optimization"


def recipe(options: LeniaSearchOptions | None) -> LeniaSearchRecipe:
    start = LeniaCatalog.builtin().get("chan-d6475252fc81b1c0").create_world((64, 64))
    return LeniaSearchRecipe(
        start,
        size=3,
        horizon=12,
        warmup=4,
        interval=2,
        rounds=6,
        batch_size=4,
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
    while run.completed < 17:
        assert run.advance(2)
    checkpoint = write_lenia_search(run)
    assert checkpoint[:8] == b"HSEARCH3"
    restored = read_lenia_search(checkpoint)
    assert restored.recipe.options == options
    assert write_lenia_search(restored) == checkpoint
    run.run(1)
    assert write_lenia_search(restored.run(3)) == write_lenia_search(run)
    assert run.best is not None and run.best.id == 0 and run.best.nearby().options == options
    assert len(run.elites) == (12 if method == "map_elites" else 11)
    assert [run.bin_for(e) for e in run.elites] == sorted({run.bin_for(e) for e in run.elites})
    with (FIXTURE / "search.csv").open() as stream, ZipFile(FIXTURE / "chan.zip") as oracle:
        expected = [row for row in csv.DictReader(stream) if row["method"] == method]
        assert len(expected) == 33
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
                world = c.create_world() if seed == 0 else c.create_validation_world(seed)
                assert hashlib.sha256(world.state.astype("<f8").tobytes()).hexdigest() == row[key]
                world.step(12)
                field_bytes = oracle.read(f"{method}/{c.id}-{seed}.f64")
                np.testing.assert_allclose(
                    world.state.ravel(), np.frombuffer(field_bytes, "<f8"), atol=1e-6, rtol=0
                )


def test_static_grid_preserves_existing_schedule() -> None:
    legacy = LeniaSearch(recipe(None)).run()
    fixed = LeniaSearch(recipe(LeniaSearchOptions(adaptive=False))).run()
    assert write_lenia_search(legacy)[:8] == b"HSEARCH1"
    for a, b in zip(legacy.results, fixed.results, strict=True):
        assert legacy.bin_for(a) == a.bin_key == fixed.bin_for(b)
        assert a.trials == b.trials
        assert legacy.lineage(a.id) == fixed.lineage(b.id)


@pytest.mark.parametrize(
    "options",
    [
        {"method": "unknown"},
        {"x": "area"},
        {"bins": True},
        {"bins": 33},
        {"bins": 1},
        {"x": "unknown"},
        {"weights": (-1, 0, 1)},
        {"weights": (1, 2)},
        {"weights": (0, 0, 1001)},
        {"adaptive": 1},
    ],
)
def test_invalid_options(options: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        LeniaSearchOptions(**options)
