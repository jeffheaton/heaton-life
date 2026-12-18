"""Read-only field snapshots from one Lenia update."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Plane = NDArray[np.float64]


@dataclass(frozen=True, eq=False)
class LeniaDiagnostics:
    """Intermediate fields for the update from input_generation to input_generation + 1.

    Kernel offsets are wrapped around [0, 0]. Growth is the proposed G(U),
    before any clipping, relaxation or advection. Change is next_state - state.
    Flow adds the raw velocity before displacement limiting and the incoming
    transported mass before any events or resource transfers. State, growth, change
    and next_state retain the world's shape. In Expanded Classic, kernel,
    potential, response and contribution are [y, x] for the selected
    interaction. Classic contribution includes dt and normalized incoming strength.
    Flow contribution is the growth response times the global or local strength.
    """

    input_generation: int
    state: Plane
    kernel: Plane
    potential: Plane
    growth: Plane
    change: Plane
    next_state: Plane
    velocity_x: Plane | None = None
    velocity_y: Plane | None = None
    transported: Plane | None = None
    interaction: int = 0
    response: Plane | None = None
    contribution: Plane | None = None

    @staticmethod
    def normalize(data: Plane, *, signed: bool = False, fit: bool = False) -> tuple[Plane, float]:
        """Return display intensities and the raw scale. Signed fields center zero at 0.5.

        Use fit for small kernels and changes. Otherwise the scale is at least
        one, so that sparse fields retain their usual brightness. Raw values
        stay untouched, including Flow density greater than one.
        """
        peak = max(float(data.max(initial=0.0)), -float(data.min(initial=0.0)))
        scale = peak if fit and peak > 0.0 else max(1.0, peak)
        frame = data / scale
        if signed:
            frame *= 0.5
            frame += 0.5
        np.clip(frame, 0.0, 1.0, out=frame)
        return frame, scale
