"""Directional derivatives for a smooth single-interaction 2D Classic step."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from heaton_life.core.fftconv import fft_convolve, kernel_fft
from heaton_life.lenia.classic import ClassicLenia
from heaton_life.lenia.diagnostics import Plane
from heaton_life.lenia.kernels import _kernel_bands
from heaton_life.lenia.rule import LeniaRule, _finite


def _smooth(rule: LeniaRule) -> None:
    if not rule.is_simple or rule.kernel_id not in (1, 2) or rule.growth_id not in (1, 2):
        raise ValueError("derivatives require smooth, single-interaction Classic Lenia")


def kernel_jvp(size: tuple[int, int], rule: LeniaRule, weights: Sequence[float]) -> Plane:
    """Directional derivative of the normalized kernel with respect to ring weights."""
    _smooth(rule)
    rule._validate_size(size)
    vector = np.asarray(weights, dtype=np.float64)
    if vector.shape != (len(rule.weights),) or not np.isfinite(vector).all():
        raise ValueError("provide one finite direction per ring")
    inside, band, core = _kernel_bands(size, rule.radius, rule.kernel_id, rule.weights, 1.0)
    raw = np.zeros(inside.shape)
    raw[inside] = core * np.asarray(rule.weights)[band]
    tangent = np.zeros_like(raw)
    tangent[inside] = core * vector[band]
    total = float(raw.sum())
    if not np.isfinite(total) or total <= 0:
        raise ValueError("degenerate kernel")
    tangent -= raw / total * tangent.sum()
    tangent /= total
    if not np.isfinite(tangent).all():
        raise ValueError("kernel derivative exceeds floating-point range")
    return tangent


def growth_jvp(
    rule: LeniaRule,
    potential: Plane,
    *,
    d_potential: Plane | None = None,
    d_mu: float = 0,
    d_sigma: float = 0,
) -> Plane:
    """Differentiate the response before clipping, including the growth width."""
    _smooth(rule)
    mu = _finite(d_mu, "d_mu")
    sigma = _finite(d_sigma, "d_sigma")
    if not np.isfinite(potential).all():
        raise ValueError("expected a finite potential")
    if d_potential is not None and (
        d_potential.shape != potential.shape or not np.isfinite(d_potential).all()
    ):
        raise ValueError("expected a finite potential direction of matching shape")
    # Ignore saturated tails before evaluating z*d_sigma or multiplying by zero.
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        z = (potential - rule.mu) / rule.sigma
        if rule.growth_id == 1:
            z = np.where(np.abs(z) < 3, z, 0.0)
            slope = -(16.0 / 9.0) * z * (1 - z * z / 9) ** 3
        else:
            z = np.where(np.abs(z) < 40, z, 0.0)
            slope = -2 * z * np.exp(-0.5 * z * z)
        dz = ((0.0 if d_potential is None else d_potential) - mu - z * sigma) / rule.sigma
        result = np.multiply(slope, dz, out=np.zeros_like(z), where=slope != 0)
    if not np.isfinite(result).all():
        raise ValueError("growth derivative exceeds floating-point range")
    return np.asarray(result, dtype=np.float64)


def classic_step_jvp(
    world: ClassicLenia,
    *,
    d_state: Plane | None = None,
    d_weights: Sequence[float] | None = None,
    d_mu: float = 0,
    d_sigma: float = 0,
    d_dt: float = 0,
) -> Plane:
    """Differentiate the ordinary preview, without advancing the world.

    The hard clip has derivative zero at both endpoints and outside [0,1].
    Integer radius, grid dimensions and support are held fixed.
    """
    if not isinstance(world, ClassicLenia):
        raise TypeError("expected Classic Lenia")
    rule = world.rule
    _smooth(rule)
    dt = _finite(d_dt, "d_dt")
    if d_state is not None and (
        d_state.shape != world.state.shape or not np.isfinite(d_state).all()
    ):
        raise ValueError("expected a finite state direction of matching shape")
    preview = world.preview_step()
    du = np.zeros_like(world.state)
    if d_state is not None:
        du += fft_convolve(d_state, kernel_fft(preview.kernel))
    if d_weights is not None:
        dk = kernel_jvp((world.params.width, world.params.height), rule, d_weights)
        du += fft_convolve(preview.state, kernel_fft(dk))
    dg = growth_jvp(rule, preview.potential, d_potential=du, d_mu=d_mu, d_sigma=d_sigma)
    result = rule.dt * dg + dt * preview.growth
    if d_state is not None:
        result += d_state
    result[(preview.next_state <= 0) | (preview.next_state >= 1)] = 0.0
    if not np.isfinite(result).all():
        raise ValueError("step derivative exceeds floating-point range")
    return result
