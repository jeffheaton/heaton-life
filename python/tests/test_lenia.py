import numpy as np
import pytest

from heaton_life.lenia import (
    AsymptoticLenia,
    ClassicLenia,
    FlowLenia,
    FlowLeniaParams,
    LeniaParams,
    ring_kernel,
)


def test_ring_kernel_normalized_and_centered() -> None:
    kernel = ring_kernel((64, 64), 13)
    assert kernel.shape == (64, 64)
    assert kernel[0, 0] == 0.0  # r = 0 excluded
    assert kernel.min() >= 0.0
    assert np.isclose(kernel.sum(), 1.0, atol=1e-12)
    # wrapped symmetry: K(x) == K(-x) on the torus
    assert np.allclose(kernel, np.roll(kernel[::-1, ::-1], (1, 1), axis=(0, 1)), atol=1e-15)


def test_ring_kernel_rejects_oversized_radius() -> None:
    with pytest.raises(ValueError):
        ring_kernel((16, 16), 8)


def test_empty_world_stays_essentially_empty() -> None:
    zero = np.zeros((32, 32), dtype=np.float64)
    for cls in (ClassicLenia, AsymptoticLenia):
        sim = cls(size=(32, 32), radius=8, init=zero)
        sim.step(10)
        assert sim.state.max() < 1e-12, cls.__name__
    flow = FlowLenia(size=(32, 32), radius=8, init=zero)
    flow.step(10)
    assert flow.state.max() == 0.0


def test_classic_bounded_and_alive_with_defaults() -> None:
    sim = ClassicLenia(size=(128, 128), seed=0)
    sim.step(300)
    assert sim.state.min() >= 0.0 and sim.state.max() <= 1.0
    assert sim.state.mean() > 0.01, "default params should sustain life"
    assert sim.state.std() > 0.05, "structure, not uniformity"


def test_asymptotic_bounded_without_clipping() -> None:
    sim = AsymptoticLenia(size=(96, 96), seed=1)
    sim.step(200)
    assert sim.state.min() >= 0.0 and sim.state.max() <= 1.0
    assert sim.state.std() > 0.05


def test_flow_conserves_mass_and_clumps() -> None:
    sim = FlowLenia(size=(128, 128), seed=0)
    mass0 = sim.state.sum()
    std0 = sim.state.std()
    sim.step(100)
    assert abs(sim.state.sum() - mass0) / mass0 < 1e-9, "flow must conserve mass"
    assert sim.state.std() > std0 * 1.5, "soup should aggregate into clumps"


def test_determinism() -> None:
    a = ClassicLenia(size=(64, 64), seed=9)
    b = ClassicLenia(size=(64, 64), seed=9)
    a.step(20)
    b.step(20)
    assert np.array_equal(a.state, b.state)


def test_params_roundtrip_all_variants() -> None:
    classic = ClassicLenia(size=(64, 48), seed=3)
    clone = ClassicLenia.from_params(LeniaParams.from_json(classic.params.to_json()))
    assert np.array_equal(clone.state, classic.state)

    flow = FlowLenia(size=(64, 48), seed=3)
    fclone = FlowLenia.from_params(FlowLeniaParams.from_json(flow.params.to_json()))
    assert np.array_equal(fclone.state, flow.state)
    assert fclone.params.theta == flow.params.theta


def test_array_init_rejected_in_from_params() -> None:
    sim = ClassicLenia(size=(32, 32), radius=8, init=np.zeros((32, 32)))
    with pytest.raises(ValueError):
        ClassicLenia.from_params(sim.params)


def test_frame_is_state_in_unit_range() -> None:
    sim = AsymptoticLenia(size=(64, 64), seed=2)
    sim.step(50)
    frame = sim.frame()
    assert frame is sim.state
    assert frame.min() >= 0.0 and frame.max() <= 1.0


@pytest.mark.parametrize("kernel_id", [1, 2, 3])
def test_three_rings_order_and_interior_gap_on_odd_torus(kernel_id: int) -> None:
    kernel = ring_kernel((39, 43), 18, kernel_id=kernel_id, weights=(1.0, 0.0, 0.5))
    assert kernel.shape == (43, 39)
    assert kernel[0, 0] == kernel[0, 6] == kernel[0, 9] == kernel[0, 12] == 0.0
    assert kernel[0, 3] > 0.0 and kernel[0, 15] == 0.5 * kernel[0, 3]
    assert kernel[0, 18] == kernel[0, 19] == 0.0
    np.testing.assert_array_equal(kernel, np.roll(kernel[::-1, ::-1], (1, 1), axis=(0, 1)))
    assert kernel.sum() == pytest.approx(1.0, abs=1e-15)


def test_polynomial_core_and_growth() -> None:
    kernel = ring_kernel((41, 41), 16, kernel_id=1)
    assert kernel[0, 4] / kernel[0, 8] == pytest.approx(0.75**4)
    # Mixed function IDs use the selected growth independently of the kernel.
    sim = ClassicLenia(mu=0.5, sigma=0.125, kernel_id=2, growth_id=1)
    actual = sim._growth(np.array([0.0, 0.125, 0.3125, 0.5, 0.6875, 0.875, 1.0]))
    shoulder = 2 * 0.75**4 - 1
    np.testing.assert_array_equal(actual, [-1, -1, shoulder, 1, shoulder, -1, -1])


def test_step_endpoints_are_inclusive() -> None:
    kernel = ring_kernel((35, 35), 16, kernel_id=3, weights=(1.0, 0.5))
    assert kernel[0, 1] == kernel[0, 7] == kernel[0, 9] == kernel[0, 15] == 0.0
    assert kernel[0, 2] == kernel[0, 6] == 2 * kernel[0, 10] == 2 * kernel[0, 14] > 0
    sim = ClassicLenia(mu=0.5, sigma=0.125, kernel_id=1, growth_id=3)
    values = np.array([np.nextafter(0.375, 0), 0.375, 0.5, 0.625, np.nextafter(0.625, 1)])
    np.testing.assert_array_equal(sim._growth(values), [-1, 1, 1, 1, -1])


def test_kernel_sampling_and_validation() -> None:
    with pytest.raises(ValueError, match="degenerate"):
        ring_kernel((15, 15), 2, weights=(1.0, 0.0))
    with pytest.raises(ValueError, match="degenerate"):
        ring_kernel((35, 35), 16, kernel_id=3, weights=(1e308,))
    for weights in [(), (0.0,), (-0.1,), (float("nan"),), (1.0,) * 65]:
        with pytest.raises(ValueError):
            ring_kernel((35, 35), 16, weights=weights)
    with pytest.raises(ValueError):
        ring_kernel((35, 35), 16, kernel_id=4)


def test_immutable_rule_and_reusable_spectrum() -> None:
    params = LeniaParams.from_dict(
        {"init": "soup", "weights": [1, 0.25], "kernel_id": 1, "growth_id": 2}
    )
    serialized = params.to_dict()
    assert serialized["weights"] == [1, 0.25]
    serialized["weights"][0] = 0
    assert params.weights == (1.0, 0.25)
    sim = ClassicLenia.from_params(params)
    clone = ClassicLenia.from_rule(sim.rule, init="soup")
    assert sim.params == clone.params == LeniaParams.from_json(params.to_json())
    sim.step(10)
    clone.step(10)
    np.testing.assert_array_equal(sim.state, clone.state)
    changed = ClassicLenia.from_params(params.replace(mu=0.2, growth_id=3))
    assert sim._kfft is changed._kfft and not sim._kfft.flags.writeable
    for other in (
        params.replace(weights=(0.25, 1)),
        params.replace(kernel_id=2),
        params.replace(radius=12),
        params.replace(width=127),
    ):
        assert ClassicLenia.from_params(other)._kfft is not sim._kfft
    with pytest.raises(ValueError, match="Classic"):
        AsymptoticLenia.from_params(params)
    with pytest.raises(ValueError, match="Classic"):
        FlowLenia.from_params(FlowLeniaParams(growth_id=1))


def test_playground_preserves_classic_rule_while_editing_scalars() -> None:
    from heaton_life.playground.model import field_specs
    from heaton_life.playground.registry import FAMILIES

    family = FAMILIES["lenia-classic"]
    fields = {field.name for field in field_specs(family.params_cls)}
    assert {"radius", "mu", "sigma", "dt"} <= fields
    profile = {"weights", "kernel_id", "growth_id"}
    assert profile <= fields
    for key in ("lenia-asymptotic", "lenia-flow"):
        assert profile.isdisjoint(f.name for f in field_specs(FAMILIES[key].params_cls))
    params = LeniaParams(kernel_id=1, growth_id=3, weights=(1, 0.5))
    original = family.build(params)
    before = original.state.copy()
    updated = family.hot_apply(original, params.replace(mu=0.25))
    assert isinstance(updated, ClassicLenia)
    assert updated is original and updated.params == params.replace(mu=0.25)
    np.testing.assert_array_equal(updated.state, before)


@pytest.mark.parametrize(
    ("family", "cls"),
    [
        ("lenia-classic", ClassicLenia),
        ("lenia-asymptotic", AsymptoticLenia),
        ("lenia-flow", FlowLenia),
    ],
)
def test_lenia_array_replay_accepts_shared_params(family, cls) -> None:
    from heaton_life.conformance import build_sim

    start = np.zeros((33, 35))
    start[5, 7] = 0.25
    world = cls(size=(35, 33), init=start)
    replay = build_sim(family, world.params.to_dict(), start)
    replay.step()
    world.step()
    np.testing.assert_array_equal(replay.state, world.state)
    if cls is not ClassicLenia:
        with pytest.raises(ValueError, match="Classic"):
            build_sim(family, world.params.replace(kernel_id=1).to_dict(), start)


@pytest.mark.parametrize("growth_id", [1, 2])
def test_growth_handles_valid_widths_whose_squares_do_not_fit(growth_id: int) -> None:
    points = np.array([0.0, 0.5, 1.0])
    narrow = ClassicLenia(mu=0.5, sigma=1e-250, growth_id=growth_id)
    wide = ClassicLenia(mu=0.5, sigma=1e250, growth_id=growth_id)
    np.testing.assert_array_equal(narrow._growth(points), [-1, 1, -1])
    np.testing.assert_array_equal(wide._growth(points), [1, 1, 1])
