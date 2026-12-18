"""The shared discovery fixture and search invariants from spec/lenia-search.md."""

from __future__ import annotations

import csv
import hashlib
import math
import struct
import threading
from pathlib import Path
from typing import Any
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
import pytest

from heaton_life.lenia import (
    AsymptoticLenia,
    ClassicLenia,
    FlowLenia,
    LeniaBase,
    LeniaCatalog,
    LeniaComparison,
    LeniaSearch,
    LeniaSearchRecipe,
    LeniaTracker,
    read_lenia_experiment,
    read_lenia_search,
    write_lenia_experiment,
    write_lenia_search,
)
from heaton_life.lenia.search import _Descendants

FIXTURE = Path(__file__).resolve().parents[2] / "vectors" / "lenia-search" / "orbium.csv"


def _small(**options: Any) -> LeniaSearchRecipe:
    cells = np.zeros((21, 19))
    cells[4:11, 7:13] = 0.29
    source = ClassicLenia(size=(19, 21), init=cells, radius=5, dt=0.02)
    return LeniaSearchRecipe(source, **options)


def test_chan_fixture_and_selectable_grid() -> None:
    recipe = LeniaSearchRecipe.orbium(
        size=3,
        horizon=12,
        warmup=4,
        interval=2,
        rounds=1,
        batch_size=3,
        mutate_cells=True,
    )
    assert (recipe.total, recipe.simulations, recipe.work) == (12, 24, 288)
    search = LeniaSearch(recipe)
    assert not search.results and not search.elites and not search.complete
    with pytest.raises(IndexError):
        search.at(1, 1)
    serial = search.run()
    threaded = LeniaSearch(recipe).run(workers=3)
    assert serial.complete and not serial.advance()
    assert write_lenia_search(serial) == write_lenia_search(threaded)
    checked_fields = 0
    with FIXTURE.open() as stream, ZipFile(FIXTURE.with_suffix(".zip")) as fields:
        for result, row in zip(search.results, csv.DictReader(stream), strict=True):
            c = result.candidate
            assert result.id == int(row["id"])
            assert c.parent_id == int(row["parent"])
            assert c.cell_index == int(row["edit"])
            assert c.cell_value == float(row["value"])
            assert result.rule.radius == int(row["radius"])
            assert result.rule.mu == float(row["mu"])
            assert result.rule.sigma == float(row["sigma"])
            assert result.rule.dt == float(row["dt"])
            assert result.primary.final_area == int(row["final_area"])
            assert result.bin_key == int(row["bin"])
            for key, actual in [
                ("score", result.score),
                ("speed", result.speed),
                ("mean_area", result.mean_area),
                ("final_mass", result.primary.final_mass),
                ("validation_score", result.trials[1].score),
            ]:
                assert actual == pytest.approx(float(row[key]), rel=0, abs=1e-6)
            assert result.score == min(t.score for t in result.trials)
            if result.id < 9:
                assert result is search.at(*divmod(result.id, 3))
            worlds = (result.create_world(), c.create_validation_world(17))
            for name, world, trial in zip(
                ("base", "validation"), worlds, result.trials, strict=True
            ):
                before = world.state.copy()
                for generation in range(recipe.warmup, recipe.horizon + 1, recipe.interval):
                    world.step(generation - world.generation)
                    entry = f"{result.id}/{name}/{generation}.f64"
                    expected = np.frombuffer(fields.read(entry), dtype="<f8").reshape(256, 256)
                    np.testing.assert_allclose(
                        world.state, expected, atol=1e-6, rtol=0, equal_nan=False, err_msg=entry
                    )
                    checked_fields += 1
                assert world.state.sum() == trial.final_mass
                world.reset()
                assert np.array_equal(world.state, before)
    assert checked_fields == 120
    assert search.at(1, 1).rule == recipe.rule
    assert search.best is search.at(1, 1)
    assert search.at(0, 0).rule.mu < search.at(0, 1).rule.mu
    assert search.at(0, 0).rule.sigma < search.at(1, 0).rule.sigma
    with patch.object(ClassicLenia, "step", side_effect=AssertionError):
        center = search.at(1, 1)
        assert center.outcome() == "moving"
        assert center.outcome(100.0) == "stationary"
        assert search.best is not None and center.score == search.best.score
        with pytest.raises(ValueError):
            center.outcome(-1)
        restored = read_lenia_search(write_lenia_search(search))
    assert restored.elites == search.elites
    assert [r.id for r in restored.elites] == [5, 2, 8, 9, 10, 0, 6, 4]
    for elite in restored.elites:
        live = elite.create_world()
        copy = read_lenia_experiment(write_lenia_experiment(live))
        assert copy.rule == elite.rule
        copy.state[0, 0] = 0.123
        copy.reset()
        assert np.array_equal(copy.state, live.state)
    winner = restored.results[10]
    pair = winner.compare()
    assert pair.a.rule == recipe.rule and pair.b.rule == winner.rule
    assert np.array_equal(pair.a.state, pair.b.state) and not np.shares_memory(
        pair.a.state, pair.b.state
    )
    initial = winner.create_world().state
    pair.step(12)
    assert pair.sample_b.mass == winner.primary.final_mass
    pair.reset()
    assert np.array_equal(pair.a.state, initial) and np.array_equal(pair.b.state, initial)
    with pytest.raises(ValueError):
        LeniaComparison(recipe.create_world(), winner.rule)
    finer = winner.nearby()
    assert np.array_equal(finer.create_world().state, initial)
    assert finer.rule == winner.rule and finer.size == recipe.size
    assert finer.mu_range[1] - finer.mu_range[0] == pytest.approx(0.01)
    assert finer.sigma_range[1] - finer.sigma_range[0] == pytest.approx(0.001)


def test_catalog_controls_open_at_the_exact_native_field() -> None:
    entries = LeniaCatalog.builtin().entries
    assert len(entries) == 530
    for entry in entries:
        source = entry.create_world()
        recipe = LeniaSearchRecipe(
            source, size=1, horizon=1, warmup=0, interval=1, validation_seeds=()
        )
        result = LeniaSearch(recipe).run().at(0, 0)
        opened = result.create_world()
        assert result.rule == source.rule and isinstance(opened, ClassicLenia)
        assert opened.source_metadata == source.source_metadata
        assert opened.state.tobytes() == source.state.tobytes()
        opened.step()
        source.step()
        assert opened.state.tobytes() == source.state.tobytes()
        assert result.primary.final_mass == source.state.sum()


@pytest.mark.parametrize("variant", [ClassicLenia, AsymptoticLenia, FlowLenia])
def test_evolution_keeps_lineage_rules_and_exact_edited_fields(
    variant: type[ClassicLenia | AsymptoticLenia | FlowLenia],
) -> None:
    cells = np.zeros((20, 24))
    cells[7:12, 9:15] = 0.27
    source = variant(size=(24, 20), radius=4, dt=0.03, init=cells, seed=9)
    if isinstance(source, ClassicLenia):
        source.reconfigure(source.rule.replace(weights=(0.5, 1.0), kernel_id=3, growth_id=3))
    if isinstance(source, FlowLenia):
        source.state[9, 12] = 3.6
    if isinstance(source, AsymptoticLenia):
        source.state[9, 12] = -0.5
    source.set_state(source.state, 150, keep_start=True)
    start = source.state.copy()
    recipe = LeniaSearchRecipe(
        source,
        size=1,
        horizon=4,
        warmup=0,
        interval=1,
        rounds=6,
        batch_size=3,
        mutate_cells=True,
        seed=0xFFFFFFFF,
        validation_seeds=(17, 1234),
    )
    source.state.fill(0.0)
    serial = LeniaSearch(recipe).run()
    assert not source.state.any()
    assert serial.at(0, 0).rule == recipe.rule
    assert serial.completed == 19
    observed = []
    stop = threading.Event()

    def checkpoint(search: LeniaSearch) -> None:
        observed.append(search.completed)
        if search.completed == 10:
            stop.set()

    first = LeniaSearch(recipe).run(workers=2, cancel=stop, progress=checkpoint)
    assert observed == [1, 4, 7, 10] and not first.complete
    data = write_lenia_search(first)
    assert not first.advance(cancel=stop)
    assert write_lenia_search(first) == data
    with patch.object(LeniaBase, "step", side_effect=AssertionError):
        resumed = read_lenia_search(data)
    assert resumed.results == first.results
    assert resumed.software_version.startswith("heaton-life ")
    resumed.run(workers=3)
    assert write_lenia_search(resumed) == write_lenia_search(serial)
    assert serial.best == resumed.best and serial.elites == resumed.elites
    assert any(x.candidate.parent_id > 0 for x in serial.results)
    fields: list[np.typing.NDArray[np.float64]] = []
    for result in resumed.results:
        c = result.candidate
        world = result.create_world()
        assert isinstance(world, variant)
        assert world.generation == world.start_generation == 150 and world.params.seed == 9
        assert world.rule.kernel_id == recipe.rule.kernel_id
        assert world.rule.growth_id == recipe.rule.growth_id
        if isinstance(world, FlowLenia):
            assert world.params.theta == 2.0
        expected = (fields[c.parent_id] if c.parent_id >= 0 else start).copy()
        if result.id > 0:
            if result.id % 3 == 1:
                assert c.parent_id == -1
            assert 0 <= c.cell_index < expected.size
            assert abs(expected.flat[c.cell_index] - c.cell_value) <= 0.05 + 1e-10
            expected.flat[c.cell_index] = c.cell_value
        assert world.state.tobytes() == expected.tobytes() == world.copy_start().tobytes()
        fields.append(expected)
        assert 2 <= world.rule.radius <= 6 and 0.015 <= world.rule.dt <= 0.06
        assert len(world.rule.weights) == len(recipe.rule.weights)
        assert all(0 <= w <= 2 for w in world.rule.weights)
    if isinstance(source, ClassicLenia):
        assert any(x.rule.weights != recipe.rule.weights for x in serial.results)


def test_nonproductive_runs_ties_and_restarts() -> None:
    for fill, expected in [(0.0, "extinct"), (1.0, "expanded")]:
        w = ClassicLenia(size=(13, 13), radius=3, dt=0.01, init=np.full((13, 13), fill))
        r = LeniaSearchRecipe(
            w, size=3, batch_size=2, rounds=1, horizon=2, warmup=0, interval=1, validation_seeds=()
        )
        s = LeniaSearch(r).run(workers=2)
        assert s.best is s.at(0, 0)
        assert s.at(0, 0).outcome() == expected and s.at(0, 0).primary.uniform
        assert not s.elites and all(x.score == 0 for x in s.results)
        assert s.results[9].candidate.parent_id == -1 and s.results[10].candidate.parent_id == 4
    tied = _small(
        size=3,
        horizon=1,
        warmup=0,
        interval=1,
        mu_min=0.15,
        mu_max=0.15,
        sigma_min=0.017,
        sigma_max=0.017,
        validation_seeds=(),
    )
    winners = LeniaSearch(tied).run(workers=3)
    assert winners.elites == (winners.at(0, 0),)
    assert winners.best is winners.at(0, 0)


def test_cancel_mid_batch_discards_only_incomplete_work() -> None:
    search = LeniaSearch(_small(size=3, batch_size=2, horizon=4, warmup=0, interval=1))
    assert search.advance()
    before = write_lenia_search(search)
    event = threading.Event()
    original = ClassicLenia.step

    def step(self: ClassicLenia, n: int = 1) -> None:
        original(self, n)
        if self.generation >= 2:
            event.set()

    with patch.object(ClassicLenia, "step", step):
        assert not search.advance(workers=2, cancel=event)
    assert event.is_set() and write_lenia_search(search) == before
    search.run()
    assert search.complete


def test_persistent_separated_descendants_only() -> None:
    parent = np.zeros((16, 16))
    parent[4:6, 2:12] = 1.0
    pair = parent.copy()
    pair[4:6, 4:10] = 0.0
    tracker = LeniaTracker()
    split = _Descendants()
    for i, field in enumerate([parent, pair, pair, pair, parent, pair]):
        split.observe(tracker.measure(field, i, float(i)), tracker, 4)
        assert split.duration == [0, 1, 2, 3, 0, 1][i]
    # Independent bodies at the start and short toroidal separations do not count.
    for fields in [[pair] * 4, [np.roll(frame, 5, axis=1) for frame in [parent, pair, pair, pair]]]:
        tracker.reset()
        split = _Descendants()
        for i, field in enumerate(fields):
            split.observe(tracker.measure(field, i, float(i)), tracker, 15)
        assert split.duration == 0


def test_discovery_rejects_false_oscillations_even_with_a_tracker_period() -> None:
    # Supply a controlled sequence to the real measurements and scoring path.
    def run(signal: list[float]) -> tuple[float, float, float]:
        initial = np.zeros((12, 12))
        initial[4, 4] = signal[0]

        def step(world: ClassicLenia, n: int = 1) -> None:
            next_gen = world.generation + n
            world.state[4, 4] = signal[next_gen]
            world.set_state(world.state, next_gen, keep_start=True)

        world = ClassicLenia(size=(12, 12), radius=4, init=initial)
        r = LeniaSearchRecipe(
            world,
            size=1,
            horizon=len(signal) - 1,
            interval=1,
            warmup=0,
            objective="oscillator",
            validation_seeds=(),
        )
        with patch.object(ClassicLenia, "step", step):
            trial = LeniaSearch(r).run().at(0, 0).primary
        return trial.period, trial.confidence, trial.score

    period, confidence, strong = run([0.3, 0.5] * 12)
    assert period == pytest.approx(0.2) and confidence == pytest.approx(1)
    for fake in [[0.3, 0.300001] * 12, [0.3 + 0.01 * i + 0.02 * (i % 2) for i in range(120)][:60]]:
        period, confidence, weak = run(fake)
        assert period == confidence == 0 and weak < strong


@pytest.mark.parametrize(
    "changes",
    [
        {"size": 2},
        {"size": 43},
        {"warmup": 64},
        {"interval": 3},
        {"horizon": 0},
        {"objective": "bad"},
        {"validation_seeds": (1, 1)},
        {"validation_seeds": (-1,)},
        {"seed": 2**32},
        {"sigma_min": 0.0},
        {"mu_max": math.inf},
        {"sigma_max": 0.0001},
        {"batch_size": 0},
        {"rounds": 100001},
        {"rounds": 12000, "validation_seeds": tuple(range(12))},
    ],
)
def test_invalid_recipes(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _small(**changes)


def test_invalid_archives_rejected_even_when_checksummed() -> None:
    search = LeniaSearch(
        _small(size=3, horizon=2, interval=1, warmup=0, batch_size=2, validation_seeds=())
    )
    search.advance()
    raw = write_lenia_search(search)
    payload = raw[:-32]
    with pytest.raises(ValueError, match="checksum"):
        read_lenia_search(raw[:-1] + bytes([raw[-1] ^ 255]))
    with pytest.raises(ValueError):
        read_lenia_search(b"")

    def rejected(data: bytes) -> None:
        with pytest.raises(ValueError):
            read_lenia_search(data + hashlib.sha256(data).digest())

    rejected(payload + b"x")
    rejected(payload[:-3])
    # Two candidates, each with one weight and one trial.
    start = len(payload) - 2 * (52 + 8 + 108)
    rejected(payload[: start - 4] + struct.pack("<i", 1) + payload[start : start + 168])
    for index, value in [
        (8, struct.pack("<i", 2)),
        (12, struct.pack("<i", 999)),
        (start, struct.pack("<i", 4)),
        (start + 4, struct.pack("<i", 2)),
        (start + 24, struct.pack("<d", 0.44)),
        (start + 60, struct.pack("<d", math.nan)),
        (start + 60 + 96, b"\x02"),
        (start + 60 + 100, struct.pack("<d", 0.99)),
    ]:
        rejected(payload[:index] + value + payload[index + len(value) :])


def test_checkpoint_score_eligibility_and_period_evidence() -> None:
    def checkpoint(peak: float) -> bytes:
        cells = np.zeros((16, 16))
        cells[0, 0] = peak
        world = ClassicLenia(size=(16, 16), radius=4, dt=0.01, init=cells)
        recipe = LeniaSearchRecipe(
            world, size=1, horizon=8, warmup=0, interval=1, validation_seeds=()
        )
        return write_lenia_search(LeniaSearch(recipe).run())

    def edited(raw: bytes, offset: int, *values: float) -> bytes:
        payload = bytearray(raw[:-32])
        struct.pack_into(f"<{len(values)}d", payload, len(payload) - 108 + offset, *values)
        return bytes(payload) + hashlib.sha256(payload).digest()

    empty = checkpoint(0.0)
    with pytest.raises(ValueError):
        read_lenia_search(edited(empty, 100, 9e-10))  # Would become an elite.
    with pytest.raises(ValueError):
        read_lenia_search(edited(empty, 56, 1.0, 0.02))  # Constant mass.

    raw = checkpoint(0.6)
    score = read_lenia_search(raw).results[0].score
    assert score > 0
    assert read_lenia_search(edited(raw, 100, score + 9e-10)).complete
    # Lag one, nonintegral lag, too few samples for three cycles, low confidence.
    for confidence, period in [(1.0, 0.01), (1.0, 0.025), (1.0, 0.04), (0.8, 0.02)]:
        with pytest.raises(ValueError):
            read_lenia_search(edited(raw, 56, confidence, period))
