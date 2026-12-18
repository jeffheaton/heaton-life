"""Behavioral checks for extended Flow discovery (spec/lenia-flow-search.md)."""

import csv
import hashlib
import struct
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from heaton_life.lenia import (
    FlowEvent,
    FlowLenia,
    FlowTransport,
    LeniaRule,
    LeniaSearch,
    LeniaSearchOptions,
    LeniaSearchRecipe,
    read_lenia_experiment,
    read_lenia_search,
    validate_candidate,
    write_lenia_experiment,
    write_lenia_search,
)

VECTORS = Path(__file__).resolve().parents[2] / "vectors"


@pytest.mark.parametrize("name", ["single", "coupled", "embedded", "boundary"])
def test_center_trial_replays_plantec_fields(name: str) -> None:
    with ZipFile(VECTORS / "lenia-flow-environments" / "plantec-fields.zip") as archive:
        source = read_lenia_experiment(archive.read(f"{name}.hlenia"))
        assert isinstance(source, FlowLenia)
        recipe = LeniaSearchRecipe(
            source,
            size=1,
            horizon=10,
            warmup=0,
            interval=1,
            channel=source.channels - 1,
            interaction=len(source.rule.interactions) - 1,
        )
        run = read_lenia_search(write_lenia_search(LeniaSearch(recipe).run()))
        candidate = run.results[0]
        world = candidate.create_world()
        assert run.recipe.is_extended_flow and isinstance(world, FlowLenia)
        assert world.rule == source.rule and world.matches_start and world.same_environment(source)
        for g in (0, 1, 5, 10):
            world.step(g - world.generation)
            target = np.frombuffer(archive.read(f"{name}-{g}.f64"), "<f8")
            density = float(np.max(np.abs(world.state.ravel() - target)))
            parameters = 0.0
            if name == "embedded":
                assert world.parameters is not None
                fields = np.frombuffer(archive.read(f"{name}-{g}-p.f64"), "<f8")
                parameters = float(np.max(np.abs(world.parameters.ravel() - fields)))
            assert max(density, parameters) <= (1e-6 if g else 0)
            print(f"FLOWSEARCH {name} {g} {density} {parameters}")
        plane = world.channel(recipe.channel)
        assert candidate.primary.final_mass == pytest.approx(plane.sum(), rel=0, abs=1e-6)
        assert candidate.primary.final_area == np.count_nonzero(plane > 0.05)
        world.reset()
        assert world.matches_start and world.same_environment(source)


@pytest.mark.parametrize("method", ["map_elites", "cma_me"])
def test_extended_checkpoint_resumes_all_trials(method: str) -> None:
    source = FlowLenia.example(size=(32, 32))
    source.set_wall(10, 16)
    source.set_resource(19, 14, -0.007)
    source.set_resource(10, 15, 0.013)
    source.schedule(FlowEvent(2, "inject", 16, 11, 0.25))
    source.schedule(FlowEvent(2, "drain", 16, 11, 0.15))
    source.schedule(FlowEvent(3, "noise", 0, 0, 0.00001, 731))
    recipe = LeniaSearchRecipe(
        source,
        options=LeniaSearchOptions(method, "mass", "area", 4, True, (3, 2, 1)),
        interaction=1,
        size=3,
        horizon=8,
        warmup=0,
        interval=2,
        batch_size=3,
        rounds=3,
        mutate_cells=True,
    )
    saved = write_lenia_experiment(source.fork())
    source.clear_walls()
    source.clear_events()
    assert recipe.worker_limit(3, recipe.worker_bytes) == 1
    with pytest.raises(ValueError):
        recipe.worker_limit(1, recipe.worker_bytes - 1)
    search = LeniaSearch(recipe)
    while search.completed < 12:
        search.advance(2)
    data = write_lenia_search(search)
    assert data[:8] == b"HSEARCH4"
    other = read_lenia_search(data).run(3)
    control = other.recipe.create_world()
    assert isinstance(control, FlowLenia)
    assert write_lenia_experiment(control) == saved
    assert write_lenia_search(search.run()) == write_lenia_search(other)
    with (VECTORS / "lenia-flow-search" / "search.csv").open() as stream:
        rows = [r for r in csv.DictReader(stream) if r["method"] == method]
    assert len(rows) == other.completed == 18
    elite = {r.id for r in other.elites}
    for result, row in zip(other.results, rows, strict=True):
        c = result.candidate
        assert [int(row[k]) for k in ("id", "parent", "edit")] == [
            result.id,
            c.parent_id,
            c.cell_index,
        ]
        assert [float(row[k]) for k in ("value", "mu", "sigma")] == pytest.approx(
            [c.cell_value, c.target.mu, c.target.sigma], rel=0, abs=1e-12
        )
        assert [
            float(row[k]) for k in ("mean_area", "speed", "final_mass", "score")
        ] == pytest.approx(
            [result.mean_area, result.speed, result.primary.final_mass, result.score],
            rel=0,
            abs=1e-6,
        )
        assert int(row["final_area"]) == result.primary.final_area
        assert int(row["bodies"]) == result.primary.final_bodies
        assert int(row["bin"]) == other.bin_for(result)
        assert int(row["elite"]) == (result.id in elite)
        assert int(row["winner"]) == (result is other.best)
        starts = (result.create_world(), c.create_validation_world(17))
        for world, trial in zip(starts, result.trials, strict=True):
            assert isinstance(world, FlowLenia)
            assert world.matches_start and world.same_environment(control)
            initial = world.mass - world.injected + world.removed
            world.step(8)
            assert abs(world.mass - world.injected + world.removed - initial) < 1e-9
            assert abs(world.mass - trial.final_mass) < 1e-6
    last = other.results[-1]
    pair = last.compare()
    original = write_lenia_experiment(pair.b)
    pair.step(4)
    assert isinstance(pair.b, FlowLenia)
    pair.b.clear_events()
    pair.reset()
    assert write_lenia_experiment(pair.b) == original
    assert write_lenia_experiment(last.nearby().create_world()) == original
    evidence = validate_candidate(last, horizons=(4, 8))
    assert len(evidence.trials) == 14 and evidence.trials[10].seed == 732
    with pytest.raises(ValueError):
        validate_candidate(last, horizons=(4,), seeds=(731,))
    assert write_lenia_experiment(control) == saved


def test_sparse_edits_avoid_walls_and_use_captured_clock() -> None:
    rule = LeniaRule(radius=3, mu=0.2, sigma=0.04, dt=0.1)
    world = FlowLenia.from_rule(
        rule,
        size=(12, 12),
        init=np.zeros((12, 12)),
        transport=FlowTransport(boundary="wall", mixing="average"),
    )
    world.step(3)
    world.schedule(FlowEvent(3, "inject", 0, 0, 1))
    world.step()
    for i in range(144):
        world.set_wall(i % 12, i // 12)
    world.set_wall(3, 8, False)
    world.schedule(FlowEvent(4, "inject", 3, 8, 1))
    recipe = LeniaSearchRecipe(
        world, size=1, horizon=2, warmup=0, interval=1, rounds=1, batch_size=4, mutate_cells=True
    )
    search = read_lenia_search(write_lenia_search(LeniaSearch(recipe).run()))
    for result in search.results[1:]:
        copy = result.create_world()
        assert isinstance(copy, FlowLenia) and copy.matches_start
        assert copy.generation == 4 and copy.injected == copy.removed == 1
        assert result.candidate.cell_index == 99
        assert copy.parameters is not None and copy.parameters[0, 8, 3] == float(copy.mass > 0)
        copy.step(2)
        assert copy.injected == 2 and abs(copy.mass - result.primary.final_mass) < 1e-6
    world.set_wall(3, 8)
    closed = LeniaSearchRecipe(
        world, size=1, horizon=1, warmup=0, interval=1, rounds=1, mutate_cells=True
    )
    assert all(r.primary.final_mass == 0 for r in LeniaSearch(closed).run().results)


def test_reject_reset_with_different_flow_maps_even_when_rehashed() -> None:
    source = FlowLenia.example(size=(32, 32))
    search = LeniaSearch(LeniaSearchRecipe(source))
    data = bytearray(write_lenia_search(search))
    start = 16 + struct.unpack_from("<i", data, 12)[0]
    source.set_resource(0, 0, 0.7)
    assert not source.matches_start
    alternative = write_lenia_experiment(source)
    size = struct.unpack_from("<i", data, start)[0]
    data[start : start + 4 + size] = struct.pack("<i", len(alternative)) + alternative
    data[-32:] = hashlib.sha256(data[:-32]).digest()
    with pytest.raises(ValueError):
        read_lenia_search(bytes(data))
