"""Flow-Lenia transport, local rule mixing and scheduled mass transfers."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor

import numpy as np
from numpy.typing import NDArray

from heaton_life.core.params import Params
from heaton_life.core.rng import Pcg32
from heaton_life.core.stencil import gradient_torus
from heaton_life.lenia.diagnostics import Plane
from heaton_life.lenia.rule import LeniaInteraction, LeniaRule, _finite


def _index(n: int, limit: int, name: str) -> int:
    if type(n) is not int or not 0 <= n < limit:
        raise ValueError(f"invalid {name}")
    return n


@dataclass(frozen=True)
class FlowTransport(Params):
    """Transport of one or more nonnegative density planes on a fixed kernel graph."""

    profile: str = "central"
    boundary: str = "torus"
    diffusion: float = 1.0
    half_width: float = 0.5
    cap: float = 0.9
    mixing: str = "none"

    def __post_init__(self) -> None:
        if self.profile not in ("central", "plantec") or self.boundary not in ("torus", "wall"):
            raise ValueError("invalid Flow transport profile or boundary")
        if self.mixing not in ("none", "average", "softmax"):
            raise ValueError("invalid Flow mixing")
        if (
            not 0 <= _finite(self.diffusion, "diffusion") <= 10
            or not 0.25 <= _finite(self.half_width, "half_width") <= 1
            or not 0 < _finite(self.cap, "cap") <= 8
        ):
            raise ValueError("invalid diffusion, footprint or displacement cap")

    def check(self, rule: LeniaRule, size: tuple[int, int]) -> None:
        n = len(rule.interactions)
        if rule.growth_id != 2 or rule.channels > 4 or n > 16:
            raise ValueError(
                "Flow requires Gaussian growth, up to four channels and 16 interactions"
            )
        if self.profile == "plantec" and any(len(edge.weights) != 3 for edge in rule.interactions):
            raise ValueError("Plantec kernels require three weights")
        if min(size) < 2 * rule.radius + 1 or self.cap + self.half_width >= min(size) / 2:
            raise ValueError("Flow radius or displacement does not fit in this world")
        if self.estimate_bytes(rule, size) > 1024**3:
            raise ValueError("Flow working set exceeds 1 GiB")

    def estimate_bytes(self, rule: LeniaRule, size: tuple[int, int]) -> int:
        """Estimate space needed by a simulation, excluding history and searches."""
        w, h = size
        if type(w) is not int or type(h) is not int or min(w, h) < 1:
            raise ValueError("invalid grid size")
        k = len(rule.interactions)
        return (
            8 * w * h * (2 * k + 16 * rule.channels + 20 + (3 * k if self.mixing != "none" else 0))
        )


@dataclass(frozen=True)
class FlowEvent(Params):
    """A transfer applied after transport from generation g to g+1."""

    generation: int
    kind: str
    x: int
    y: int
    amount: float
    seed: int = 0
    channel: int = 0

    def __post_init__(self) -> None:
        _index(self.generation, 2**31, "generation")
        _index(self.seed, 2**32, "seed")
        _index(self.x, 2**31, "x")
        _index(self.y, 2**31, "y")
        _index(self.channel, 4, "channel")
        if self.kind not in ("inject", "drain", "noise") or _finite(self.amount, "amount") < 0:
            raise ValueError("invalid Flow event kind or amount")
        if self.kind == "noise" and (self.x != 0 or self.y != 0):
            raise ValueError("noise covers the board, use x=y=0")

    def check(self, width: int, height: int, channels: int) -> None:
        _index(self.x, width, "x")
        _index(self.y, height, "y")
        _index(self.channel, channels, "channel")


@dataclass
class FlowFields:
    """Auxiliary fields at one instant, plus cumulative external mass transfers."""

    parameters: Plane | None
    walls: NDArray[np.bool_]
    resources: Plane
    injected: float = 0.0
    removed: float = 0.0

    def copy(self) -> FlowFields:
        return FlowFields(
            None if self.parameters is None else self.parameters.copy(),
            self.walls.copy(),
            self.resources.copy(),
            self.injected,
            self.removed,
        )

    def validate(self, density: Plane) -> None:
        for values in (density, self.resources, self.parameters):
            if values is None:
                continue
            if not np.isfinite(values).all() or (
                values is not self.resources and np.any(values < 0)
            ):
                raise ValueError("invalid Flow fields")
        if _finite(self.injected, "injected") < 0 or _finite(self.removed, "removed") < 0:
            raise ValueError("invalid mass counters")
        occupied = np.any(density > 0, axis=0) if density.ndim == 3 else density > 0
        if np.any(self.walls & (occupied | (self.resources != 0))):
            raise ValueError("a wall cannot carry mass or resources")
        if self.parameters is not None and np.any(self.parameters[:, ~occupied]):
            raise ValueError("empty cells must have zero local strengths")


def _plantec_kernel(size: tuple[int, int], radius: int, edge: LeniaInteraction) -> Plane:
    w, h = size
    y, x = np.ogrid[:h, :w]
    d = np.hypot(np.minimum(x, w - x), np.minimum(y, h - y)) / (radius * edge.radius_scale)
    kernel = np.zeros((h, w), dtype=np.float64)
    with np.errstate(over="ignore", under="ignore"):
        for a, b in zip((0.25, 0.5, 0.75), edge.weights, strict=True):
            kernel += b * np.exp(-((d - a) ** 2) / 0.04)
        kernel *= 0.5 * (np.tanh(5 * (1 - d)) + 1)
        total = float(kernel.sum())
    if not np.isfinite(total) or total <= 0:
        raise ValueError("degenerate Plantec kernel")
    return kernel / total


def _gradient(field: Plane, sobel: bool) -> tuple[Plane, Plane]:
    """Torus central differences or Plantec's zero-padded Sobel stencil."""
    if not sobel:
        return gradient_torus(field)
    z = np.pad(field, 1)
    nw, n, ne = z[:-2, :-2], z[:-2, 1:-1], z[:-2, 2:]
    w, e = z[1:-1, :-2], z[1:-1, 2:]
    sw, s, se = z[2:, :-2], z[2:, 1:-1], z[2:, 2:]
    return (sw + 2 * s + se) - (nw + 2 * n + ne), (ne + 2 * e + se) - (nw + 2 * w + sw)


def _weights(
    displacement: Plane, axis: int, transport: FlowTransport, corners: bool
) -> dict[int, Plane]:
    """Intersect the transported square with each receiving cell on one axis."""
    size = displacement.shape[axis]
    pos = np.arange(size).reshape((-1, 1) if axis == 1 else (1, -1))
    target = pos + displacement
    s = transport.half_width
    if transport.boundary == "wall":
        np.clip(target, s - 0.5, size - 0.5 - s, out=target)
    reach = ceil(transport.cap + s - 0.5)
    result: dict[int, Plane] = {}
    if s == 0.5:
        first = np.floor(target)
        frac = target - first
        if corners:
            # The original unit footprint traverses corners in row-major order.
            displacement[:] = first
            return {0: 1 - frac, 1: frac}
        index = first - pos
        for delta in range(-reach, reach + 1):
            result[delta] = np.where(
                index == delta, 1 - frac, np.where(index == delta - 1, frac, 0.0)
            )
    else:
        for delta in range(-reach, reach + 1):
            result[delta] = np.clip(
                0.5 - np.abs(target - (pos + delta)) + s, 0.0, min(1.0, 2 * s)
            ) / (2 * s)
    return result


def _blocked(walls: NDArray[np.bool_], dy: int, dx: int) -> NDArray[np.bool_]:
    mask = np.zeros_like(walls)
    n = max(abs(dy), abs(dx))
    for i in range(1, n + 1):
        offset = floor(dy * i / n + 0.5), floor(dx * i / n + 0.5)
        mask |= np.roll(walls, (-offset[0], -offset[1]), axis=(0, 1))
    return mask


def _advect(
    density: Plane, dy: Plane, dx: Plane, transport: FlowTransport, aux: FlowFields | None
) -> tuple[Plane, Plane | None]:
    """Scatter every plane from the same old state. Group blocked flux with stationary mass."""
    barriers = aux is not None and bool(np.any(aux.walls))
    result = np.zeros_like(density)
    p = None if aux is None else aux.parameters
    corners = not barriers and p is None and transport.half_width == 0.5
    wy, wx = _weights(dy, 1, transport, corners), _weights(dx, 2, transport, corners)
    mixing = None if p is None else np.zeros_like(p)
    maximum = np.zeros_like(density[0]) if transport.mixing == "softmax" else None
    denominator = np.full_like(density[0], 1e-10) if maximum is not None else None

    # Precompute wrapped offsets once. Flattening indices retains np.add.at's
    # original row-major sum order, including collisions across torus seams.
    if corners:
        c, h, w = density.shape
        rows, cols = dy.astype(np.intp) % h, dx.astype(np.intp) % w
        # Respect set_state's storage order, including Fortran arrays.
        # Reordering the output can change later floating-point mass sums.
        plane, row, col = (stride // result.itemsize for stride in result.strides)
        flat = result.ravel(order="K")
        base = np.arange(c)[:, None, None] * plane
        y_index = (base + rows * row, base + ((rows + 1) % h) * row)
        x_index = (cols, (cols + 1) % w)
        if col != 1:
            x_index = (cols * col, x_index[1] * col)

    def deposit(mass: Plane, j: int, i: int) -> None:
        if corners:
            np.add.at(flat, (y_index[j] + x_index[i]).ravel(), mass.ravel())
        else:
            result[:] += np.roll(mass, (j, i), axis=(1, 2))
        if p is not None and mixing is not None:
            weight = mass.sum(axis=0)
            if denominator is not None and maximum is not None:
                # Rescale by the largest exponent at each target, so even a pulse
                # of 1000 units cannot overflow exp(q) in the softmax rule.
                q = np.roll(weight, (j, i), axis=(0, 1))
                high = np.maximum(maximum, q)
                factor = np.exp(maximum - high)
                incoming = np.exp(q - high) * (-np.expm1(-q))
                denominator[:] = denominator * factor + incoming
                mixing[:] = mixing * factor + np.roll(p, (j, i), axis=(1, 2)) * incoming
                maximum[:] = high
            else:
                mixing[:] += np.roll(p * weight, (j, i), axis=(1, 2))

    stationary = density * (wy[0] * wx[0])
    if not barriers:
        deposit(stationary, 0, 0)
    if not corners:
        # The cap is only an upper bound. Skip offsets with no support
        # before forming a 2D mass field or tracing an obstacle mask.
        wy = {d: weight for d, weight in wy.items() if np.any(weight)}
        wx = {d: weight for d, weight in wx.items() if np.any(weight)}
    for j, yweight in wy.items():
        for i, xweight in wx.items():
            if i == j == 0:
                continue
            mass = density * (yweight * xweight)
            if not np.any(mass):
                continue
            if barriers and aux is not None:
                blocked = _blocked(aux.walls, j, i)
                stationary[:, blocked] += mass[:, blocked]
                mass[:, blocked] = 0.0
            deposit(mass, j, i)
    if barriers:
        deposit(stationary, 0, 0)
    if mixing is not None:
        total = result.sum(axis=0) if denominator is None else denominator
        np.divide(mixing, total, out=mixing, where=total > 0)
    return result, mixing


def _transfers(
    density: Plane,
    fields: FlowFields,
    events: tuple[FlowEvent, ...],
    generation: int,
    strengths: Plane,
) -> None:
    """Apply events in stable order, then resources. All incoming mass carries global weights."""
    _, h, w = density.shape
    p = fields.parameters

    def add(channel: int, rate: Plane) -> None:
        incoming = np.maximum(rate, 0)
        if p is not None:
            existing = density.sum(axis=0)
            total = existing + incoming
            fraction = np.divide(incoming, total, out=np.zeros_like(incoming), where=total > 0)
            p[:] += (strengths[:, None, None] - p) * fraction
        change = np.maximum(-density[channel], rate)
        density[channel] += change
        fields.injected += float(incoming.sum())
        fields.removed -= float(np.minimum(change, 0).sum())
        if p is not None:
            p[:, ~np.any(density > 0, axis=0)] = 0.0

    for event in events:
        if event.generation != generation:
            continue
        if event.kind == "noise":
            rate = (
                Pcg32(event.seed).fill_u32(h * w).reshape(h, w).astype(float)
                / 4294967296.0
                * event.amount
            )
            rate[fields.walls] = 0.0
            add(event.channel, rate)
        elif not fields.walls[event.y, event.x]:
            rate = np.zeros((h, w))
            rate[event.y, event.x] = event.amount if event.kind == "inject" else -event.amount
            add(event.channel, rate)
    if np.any(fields.resources):
        add(0, fields.resources)
