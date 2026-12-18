import csv
import hashlib
from concurrent.futures import CancelledError
from pathlib import Path
from threading import Event
from zipfile import ZipFile

import numpy as np
import pytest

from heaton_life.lenia import (
    ClassicLenia,
    LeniaCourse,
    LeniaRule,
    classic_step_jvp,
    growth_jvp,
    kernel_jvp,
    read_lenia_experiment,
    write_lenia_experiment,
)


@pytest.mark.parametrize("growth_id", [1, 2])
def test_narrow_growth_has_zero_tail_derivative(growth_id: int) -> None:
    rule = LeniaRule(mu=0.1, sigma=1e-300, growth_id=growth_id)
    tangent = growth_jvp(rule, np.array([0.0, 0.1, 0.9]), d_sigma=1.0)
    np.testing.assert_array_equal(tangent, np.zeros(3))


def test_train_and_replay() -> None:
    c = LeniaCourse
    result = c.train()
    assert len(result.candidates) == 24
    assert result.winner.rule == c.published() == c.rule(0.1, 0.04)
    assert all(x > y for x, y in zip(result.held_out, result.baseline, strict=True))
    assert result.export() == write_lenia_experiment(c.create(c.published()))
    assert read_lenia_experiment(result.export()).rule == c.published()
    folder = Path(__file__).resolve().parents[2] / "vectors/lenia-course"
    with (folder / "course.csv").open() as f, ZipFile(folder / "course.zip") as z:
        rows = list(csv.DictReader(f))
        assert len(rows) == 14
        for row in rows:
            rule = c.published() if row["rule"] == "learned" else c.rule()
            index = int(row["layout"])
            world = c.create(rule, index)
            assert hashlib.sha256(world.state.tobytes()).hexdigest() == row["initial_sha256"]
            assert abs(float(row["progress"]) - c.score(rule, index)) < 1e-6
            for g in (1, 8, 16, 24, 32):
                world.step(g - world.generation)
                ref = np.frombuffer(z.read(f"{row['rule']}-{index}-{g}.f64"), "<f8")
                np.testing.assert_allclose(world.state.ravel(), ref, atol=1e-6, rtol=0)
            assert (
                abs(world.state[:, :, 33:].sum() / world.mass - float(row["passed_fraction"]))
                < 1e-6
            )
            world.reset()
            assert write_lenia_experiment(world) == write_lenia_experiment(c.create(rule, index))


def test_course_rejects_nonrepresentable_and_canceled() -> None:
    c = LeniaCourse
    with pytest.raises(ValueError):
        c.train(candidates=[LeniaRule()])
    with pytest.raises(ValueError):
        c.create(c.rule(), -1)
    with pytest.raises(ValueError):
        c.train(candidates=[])
    stop = Event()
    with pytest.raises(CancelledError):
        c.train(cancel=stop, progress=lambda i, n: stop.set())


@pytest.mark.parametrize(("kernel", "growth"), [(1, 1), (1, 2), (2, 1), (2, 2)])
def test_classic_derivatives(kernel: int, growth: int) -> None:
    rule = LeniaRule(5, 0.18, 0.06, 0.12, (0.6, 0.8), kernel, growth)
    size = (17, 15)
    a = (np.arange(255, dtype=float).reshape(15, 17) % 19) / 54
    direction = (a - 0.15) * 0.1

    def world(scale: float) -> ClassicLenia:
        r = rule.replace(
            mu=rule.mu + 0.01 * scale,
            sigma=rule.sigma + 0.02 * scale,
            dt=rule.dt + 0.04 * scale,
            weights=(0.6 + 0.3 * scale, 0.8 - 0.1 * scale),
        )
        return ClassicLenia.from_rule(r, size=size, init=a + scale * direction)

    v = world(0)
    saved = write_lenia_experiment(v)
    derivative = classic_step_jvp(
        v, d_state=direction, d_weights=(0.3, -0.1), d_mu=0.01, d_sigma=0.02, d_dt=0.04
    )
    assert write_lenia_experiment(v) == saved
    eps = 1e-5
    left, right = world(-eps).preview_step(), world(eps).preview_step()
    np.testing.assert_allclose(
        derivative, (right.next_state - left.next_state) / (2 * eps), rtol=1e-6, atol=1e-8
    )
    np.testing.assert_allclose(
        kernel_jvp(size, rule, (0.3, -0.1)),
        (right.kernel - left.kernel) / (2 * eps),
        rtol=1e-6,
        atol=1e-9,
    )
    assert np.count_nonzero(derivative[left.next_state == 0]) == 0


def test_step_profiles_and_clipping() -> None:
    with pytest.raises(ValueError):
        growth_jvp(LeniaRule(growth_id=3), np.ones((3, 3)))
    with pytest.raises(ValueError):
        kernel_jvp((32, 32), LeniaRule(kernel_id=3), (1,))
    for value, mu in [(1, 1), (0, 1)]:
        world = ClassicLenia(
            size=(17, 15), radius=5, mu=mu, init=np.full((15, 17), value, dtype=float)
        )
        assert not classic_step_jvp(world, d_dt=1).any()
