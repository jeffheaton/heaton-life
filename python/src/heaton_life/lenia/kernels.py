"""Lenia kernel construction in wrapped coordinates (spec/lenia.md)."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from numpy.typing import NDArray

from heaton_life.core.fftconv import kernel_fft
from heaton_life.lenia.rule import LeniaRule


def ring_kernel(
    size: tuple[int, int],
    radius: int,
    *,
    weights: tuple[float, ...] = (1.0,),
    kernel_id: int = 2,
) -> NDArray[np.float64]:
    """Build weighted concentric rings on a (width, height) torus, origin at [0, 0].

    Evaluate the core once per radial band. Normalize the entire kernel together
    so band widths, zero bands and the larger area of outer rings all matter.
    """
    rule = LeniaRule(radius=radius, weights=weights, kernel_id=kernel_id)
    rule._validate_size(size)
    return _sample_kernel(size, radius, kernel_id, rule.weights, 1.0)


def _kernel_bands(
    size: tuple[int, int] | tuple[int, int, int],
    radius: int,
    kernel_id: int,
    weights: tuple[float, ...],
    radius_scale: float,
) -> tuple[NDArray[np.bool_], NDArray[np.intp], NDArray[np.float64]]:
    """Sample the already validated profile in wrapped coordinates."""
    width, height = size[:2]
    ys = np.arange(height, dtype=np.float64)
    xs = np.arange(width, dtype=np.float64)
    dy = np.minimum(ys, height - ys)[:, None]
    dx = np.minimum(xs, width - xs)[None, :]
    if len(size) == 3:
        zs = np.arange(size[2], dtype=np.float64)
        dz = np.minimum(zs, size[2] - zs)[:, None, None]
        r = np.sqrt((dx / radius) ** 2 + (dy / radius) ** 2 + (dz / radius) ** 2)
    elif kernel_id == 2 and weights == (1.0,) and radius_scale == 1.0:
        # Preserve the arithmetic order of the original exponential kernel.
        r = np.sqrt(dx * dx + dy * dy) / radius
    else:
        r = np.sqrt((dx / radius) ** 2 + (dy / radius) ** 2)
    inside = r < radius_scale
    scaled = len(weights) * r[inside] / radius_scale
    band = scaled.astype(np.intp)
    x = scaled - band
    # At the outer boundary a rounded scaled distance can equal the ring count.
    np.minimum(band, len(weights) - 1, out=band)
    if kernel_id == 1:
        core = (4.0 * x * (1.0 - x)) ** 4
    elif kernel_id in (3, 4):
        core = ((x >= 0.25) & (x <= 0.75)).astype(np.float64)
        if kernel_id == 4:
            core = core + 0.5 * (x < 0.25)
    else:
        with np.errstate(divide="ignore"):
            core = np.exp(4.0 - 1.0 / (x * (1.0 - x)))
    return inside, band, np.asarray(core, dtype=np.float64)


def _sample_kernel(
    size: tuple[int, int] | tuple[int, int, int],
    radius: int,
    kernel_id: int,
    weights: tuple[float, ...],
    radius_scale: float,
) -> NDArray[np.float64]:
    """Normalize sampled radial bands over the whole torus."""
    inside, band, core = _kernel_bands(size, radius, kernel_id, weights, radius_scale)
    kernel = np.zeros(inside.shape, dtype=np.float64)
    with np.errstate(over="ignore"):
        kernel[inside] = core * np.asarray(weights)[band]
        total = kernel.sum()
    if not np.isfinite(total) or total <= 0.0:
        raise ValueError(f"degenerate kernel for radius {radius}")
    kernel /= total
    return kernel


def _build_spectrum(
    size: tuple[int, int],
    radius: int,
    kernel_id: int,
    weights: tuple[float, ...],
    radius_scale: float = 1.0,
) -> NDArray[np.complex128]:
    """Only the kernel parameters contribute to a reusable spectrum."""
    spectrum = kernel_fft(_sample_kernel(size, radius, kernel_id, weights, radius_scale))
    spectrum.flags.writeable = False
    return spectrum


# Share ordinary spectra between worlds while retaining at most 8 * 512 * 257
# complex128 values (~16 MiB). Compute larger spectra without caching them.
_cached_spectrum = lru_cache(maxsize=8)(_build_spectrum)


def _ring_spectrum(
    size: tuple[int, int],
    radius: int,
    kernel_id: int,
    weights: tuple[float, ...],
    radius_scale: float = 1.0,
) -> NDArray[np.complex128]:
    build = _cached_spectrum if max(size) <= 512 else _build_spectrum
    return build(size, radius, kernel_id, weights, radius_scale)
