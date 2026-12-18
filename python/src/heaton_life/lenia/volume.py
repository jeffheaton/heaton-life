"""Single-channel Classic Lenia on a 3-D torus, with [z, y, x] storage."""

from __future__ import annotations

import math
import re

import numpy as np
from numpy.typing import NDArray

from heaton_life.core.fftconv import fft_convolve, kernel_fft
from heaton_life.lenia.base import _growth_response
from heaton_life.lenia.catalog import _MAX_CELLS, _MAX_SIDE
from heaton_life.lenia.experiment import _CLASSIC, _integer, _validate
from heaton_life.lenia.kernels import _sample_kernel
from heaton_life.lenia.rule import _MAX_WORLD_BYTES, LeniaRule, _finite

XYZ = tuple[int, int, int]
VolumeField = NDArray[np.float64]
DEFAULT_VOLUME_SIZE = (64, 64, 64)
_AXES = (-3, -2, -1)
_VIEWS = {"XY": 0, "XZ": 1, "YZ": 2}


def _check_extent(size: XYZ) -> None:
    if (
        len(size) != 3
        or any(type(n) is not int or not 1 <= n <= _MAX_SIDE for n in size)
        or math.prod(size) > _MAX_CELLS
    ):
        raise ValueError("invalid or oversized 3D Lenia dimensions")


def _check_volume(size: XYZ, rule: LeniaRule, memory_bytes: int) -> None:
    if not rule.is_simple:
        raise ValueError("3D Classic Lenia requires a single kernel and channel")
    if type(memory_bytes) is not int or LeniaVolume.estimate_bytes(size) > memory_bytes:
        raise ValueError("3D Lenia exceeds the workspace budget")
    if min(size) < 2 * rule.radius + 1:
        raise ValueError(f"radius {rule.radius} does not fit {size}")


def volume_kernel(size: XYZ, rule: LeniaRule) -> VolumeField:
    """Normalized radial kernel at its wrapped origin, in [z, y, x] order."""
    _check_volume(size, rule, _MAX_WORLD_BYTES)
    return _sample_kernel(size, rule.radius, rule.kernel_id, rule.weights, 1.0)


def _hidden_axis(view: str) -> int:
    if view not in _VIEWS:
        raise ValueError("expected an XY, XZ or YZ plane")
    return _VIEWS[view]


class LeniaVolume:
    """3D Classic world. Coordinates and dimensions use (x, y, z), arrays use [z,y,x]."""

    def __init__(
        self,
        size: XYZ = DEFAULT_VOLUME_SIZE,
        rule: LeniaRule | None = None,
        init: VolumeField | None = None,
        *,
        source_id: str | None = None,
        memory_bytes: int = _MAX_WORLD_BYTES,
    ) -> None:
        rule = LeniaRule() if rule is None else rule
        _check_volume(size, rule, memory_bytes)
        if source_id is not None and (
            not isinstance(source_id, str) or not re.fullmatch(r"[ -~]{1,128}", source_id)
        ):
            raise ValueError("invalid 3D Lenia source ID")
        self._source_id = source_id
        self._rule = rule
        self._size: XYZ = (size[0], size[1], size[2])
        self._generation = self._start_generation = 0
        self._state: VolumeField
        if init is None:
            self._state = np.zeros(self.size[::-1], dtype=np.float64)
        else:
            self.set_state(init, 0)
        self._start = self._state.copy()
        self._spectrum = kernel_fft(volume_kernel(self.size, rule), axes=_AXES)
        self._spectrum.flags.writeable = False

    @staticmethod
    def estimate_bytes(size: XYZ) -> int:
        """Estimate resident arrays, working FFT buffers and temporary copies."""
        _check_extent(size)
        return 96 * math.prod(size) + 512 * sum(size)

    @property
    def size(self) -> XYZ:
        return self._size

    @property
    def width(self) -> int:
        return self.size[0]

    @property
    def height(self) -> int:
        return self.size[1]

    @property
    def depth(self) -> int:
        return self.size[2]

    @property
    def source_id(self) -> str | None:
        return self._source_id

    @property
    def rule(self) -> LeniaRule:
        return self._rule

    @property
    def generation(self) -> int:
        return self._generation

    @property
    def start_generation(self) -> int:
        return self._start_generation

    @property
    def state(self) -> VolumeField:
        """Live density until the next update, with x varying fastest."""
        return self._state

    def set_state(self, state: VolumeField, generation: int) -> None:
        """Restore an independent frame without moving the reset point."""
        _integer(generation, "generation")
        if (
            not isinstance(state, np.ndarray)
            or state.shape != self.size[::-1]
            or state.dtype.kind != "f"
        ):
            raise ValueError("expected floating-point cells of shape [depth, height, width]")
        _validate(state, _CLASSIC)
        self._state = np.array(state, dtype=np.float64, order="C", copy=True)
        self._generation = generation

    def copy_start(self) -> VolumeField:
        return self._start.copy()

    def set_start(self) -> None:
        _validate(self._state, _CLASSIC)
        self._start = self._state.copy()
        self._start_generation = self._generation

    def reset(self, seed: int | None = None) -> None:
        if seed is not None:
            raise ValueError("a volume resets to stored cells and has no random seed")
        self._state = self.copy_start()
        self._generation = self._start_generation

    def potential(self) -> VolumeField:
        """Circular 3D convolution with no growth or change to the clock."""
        return fft_convolve(self._state, self._spectrum, axes=_AXES)

    def preview_step(self) -> VolumeField:
        """Calculate the exact next field without advancing this world."""
        increment = _growth_response(self.rule, self.potential(), reuse=True)
        increment *= self.rule.dt
        increment += self._state
        np.clip(increment, 0.0, 1.0, out=increment)
        return increment

    def step(self, n: int = 1) -> None:
        _integer(n, "step count", 2_147_483_647 - self.generation)
        for _ in range(n):
            self._state = self.preview_step()
            self._generation += 1

    def slice(self, view: str, index: int) -> VolumeField:
        """Independent XY, XZ or YZ plane at a zero-based perpendicular index."""
        axis = _hidden_axis(view)
        if type(index) is not int or not 0 <= index < self._state.shape[axis]:
            raise ValueError("invalid volume slice index")
        result: VolumeField = np.asarray(self._state.take(index, axis=axis))
        return result

    def projection(self, view: str = "XY") -> VolumeField:
        """Maximum density along the perpendicular axis."""
        return self._state.max(axis=_hidden_axis(view))

    def render_volume(self, view: str = "XY") -> VolumeField:
        """Front-to-back density compositing, from low to high along the hidden axis.

        Voxel density is both opacity and intensity. Work in three output-sized
        buffers using a view of the original volume, without a transformed copy.
        """
        layers = np.moveaxis(self._state, _hidden_axis(view), 0)
        light = np.zeros(layers.shape[1:], dtype=np.float64)
        opacity = np.zeros_like(light)
        visible = np.empty_like(light)
        for density in layers:
            np.subtract(1.0, opacity, out=visible)
            visible *= density
            opacity += visible
            visible *= density
            light += visible
        return light

    def frame(self) -> VolumeField:
        return self.projection()

    def _box(self, a: XYZ, b: XYZ) -> VolumeField:
        for p in (a, b):
            if len(p) != 3 or any(
                type(i) is not int or not 0 <= i < n for i, n in zip(p, self.size, strict=True)
            ):
                raise ValueError("selection outside volume")
        axes = tuple(slice(min(i, j), max(i, j) + 1) for i, j in zip(a, b, strict=True))
        return self._state[axes[::-1]]

    def extract(self, a: XYZ, b: XYZ) -> VolumeField:
        """Copy the cuboid between two inclusive corners, including singleton axes."""
        return self._box(a, b).copy()

    def fill(self, a: XYZ, b: XYZ, value: float) -> None:
        if not 0 <= _finite(value, "density") <= 1:
            raise ValueError("density outside [0, 1]")
        self._box(a, b).fill(value)

    def paste(self, cells: VolumeField, origin: XYZ) -> None:
        """Replace a bounded cuboid. Two-dimensional arrays have no implied depth."""
        if not isinstance(cells, np.ndarray) or cells.ndim != 3 or cells.dtype.kind != "f":
            raise ValueError("expected a 3D floating-point array")
        _check_extent(cells.shape[::-1])
        self._box(origin, origin)
        x, y, z = origin
        d, h, w = cells.shape
        region = self._box(origin, (x + w - 1, y + h - 1, z + d - 1))
        _validate(cells, _CLASSIC)
        region[...] = cells
