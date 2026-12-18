"""FFT-based circular convolution for large kernels (Lenia's workhorse).

Kernels are built in wrapped (origin-at-[0,0]) coordinates, so no fftshift games:
`fft_convolve(field, kernel_fft(k))` is exact circular convolution on the torus.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray


def kernel_fft(
    kernel: NDArray[np.float64], *, axes: tuple[int, ...] = (-2, -1)
) -> NDArray[np.complex128]:
    """Precompute the rFFT of a wrapped-coordinate kernel."""
    result: NDArray[np.complex128] = np.fft.rfftn(kernel, axes=axes)
    return result


def fft_convolve(
    field: NDArray[np.float64], kfft: NDArray[np.complex128], *, axes: tuple[int, ...] = (-2, -1)
) -> NDArray[np.float64]:
    """Circular convolution of a real field with a precomputed kernel spectrum."""
    shape = tuple(field.shape[axis] for axis in axes)
    result: NDArray[np.float64] = np.fft.irfftn(
        np.fft.rfftn(field, axes=axes) * kfft, s=shape, axes=axes
    )
    return result
