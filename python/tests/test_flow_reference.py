"""Conformance against independently generated Plantec CPU arrays."""

from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from heaton_life.lenia import (
    FlowEvent,
    FlowLenia,
    FlowScenario,
    read_lenia_experiment,
    write_lenia_experiment,
)


@pytest.mark.parametrize("case", ["single", "coupled", "embedded", "boundary"])
def test_plantec_flow_reference(case: str) -> None:
    archive = (
        Path(__file__).resolve().parents[2] / "vectors/lenia-flow-environments/plantec-fields.zip"
    )
    with ZipFile(archive) as z:
        world = read_lenia_experiment(z.read(f"{case}.hlenia"))
        assert isinstance(world, FlowLenia) and world.is_extended
        initial = world.state.copy()
        mass = initial.sum(axis=(-2, -1))
        for g in (0, 1, 5, 10):
            world.step(g - world.generation)
            expected = np.frombuffer(z.read(f"{case}-{g}.f64"), "<f8")
            assert np.isfinite(world.state).all() and world.state.min() >= 0
            np.testing.assert_allclose(world.state.ravel(), expected, rtol=0, atol=1e-6 if g else 0)
            np.testing.assert_allclose(world.state.sum(axis=(-2, -1)), mass, rtol=1e-9, atol=0)
            if case == "embedded":
                assert world.parameters is not None
                param = np.frombuffer(z.read(f"{case}-{g}-p.f64"), "<f8")
                np.testing.assert_allclose(
                    world.parameters.ravel(), param, rtol=0, atol=1e-6 if g else 0
                )
            else:
                assert world.parameters is None
            if g == 5:
                clone = read_lenia_experiment(write_lenia_experiment(world))
                assert isinstance(clone, FlowLenia)
                clone.step()
                world.step()
                np.testing.assert_array_equal(clone.state, world.state)
                if case == "embedded":
                    np.testing.assert_array_equal(clone.parameters, world.parameters)
                world = clone
        world.reset()
        assert world.generation == 0
        np.testing.assert_array_equal(world.state, initial)
        if case == "embedded":
            assert world.parameters is not None
            assert world.parameters.astype("<f8").tobytes() == z.read("embedded-0-p.f64")


def test_paired_flow_scenario() -> None:
    world = FlowLenia.example()
    world.set_resource(26, 32, 0.027)
    world.set_resource(38, 32, -0.019)
    world.schedule(FlowEvent(3, "inject", 29, 32, 1.25))
    world.schedule(FlowEvent(6, "drain", 39, 32, 1.8))
    world.schedule(FlowEvent(9, "noise", 0, 0, 0.00025, 153))
    world.schedule(FlowEvent(12, "drain", 29, 32, 2))
    world.schedule(FlowEvent(12, "inject", 29, 32, 0.625))
    world.set_start()
    original = write_lenia_experiment(world)
    trial = FlowScenario.run(world, 16, 49, 32, "upper")
    assert abs(trial.residual) < 1e-9 * world.mass
    assert (trial.injected, trial.removed, trial.mass) == pytest.approx(
        (2.813071922353411, 1.022617154292945, 98.99045476806042), abs=1e-6
    )
    for goal, diffusion, train, held_out in [
        ("robustness", 1.0, 0.8700656196164513, 0.870063844797498),
        ("recovery", 0.5, 0.7241308320519424, 0.724205543319832),
        ("progress", 0.5, -0.010009449713810263, -0.010008579645505056),
    ]:
        result = FlowScenario.search(world, 16, 49, 32, goal)
        assert result.diffusion == diffusion
        assert (result.training, result.held_out) == pytest.approx((train, held_out), abs=1e-6)
        assert write_lenia_experiment(world) == original
