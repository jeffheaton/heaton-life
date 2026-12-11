"""CT2 ecology with culture disabled. Stocks are surface densities and time is in Myr."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import overload

import numpy as np
from numpy.typing import NDArray

from heaton_life.core import detmath

from . import carbon
from .physics import Environment, PlanetConfig, RegionalOpening, forcing, neighbors
from .random import Pcg32
from .summation import ordered_sum

FloatArray = NDArray[np.float64]
IndexArray = NDArray[np.intp]

GROUPS = (
    "Bacteria",
    "Archaea",
    "Protists",
    "Algae",
    "Fungi",
    "Plants",
    "Invertebrates",
    "Fish",
    "Amphibians",
    "Reptiles",
    "Birds",
    "Mammals",
)
COHORTS = ("temperate", "water-dominated", "dry", "cold", "shelf")
RADICES = (4, 4, 6, 4, 3, 5, 5, 5, 5, 5)
MEMBRANE_BANK_SIZE = math.prod(RADICES)
LEGACY_RULE = "HLP/1.0|P012|CT2|L2"
MEMBRANE_RULE = LEGACY_RULE + "|MI1"
EQUAL_SPECIES_RULE = MEMBRANE_RULE + "|ES1"
TISSUE_MEMBRANE_RULE = LEGACY_RULE + "|MI2|ES1"
BALANCED_CELL_RULE = TISSUE_MEMBRANE_RULE + "|CF2"
TISSUE_ORIGIN_RULE = BALANCED_CELL_RULE + "|TO1"
PREY_SIZE_RULE = TISSUE_ORIGIN_RULE + "|PS1"
RULE = PREY_SIZE_RULE + "|WB1"
K, B_MIN, G, M, ETA = 0.1, 0.0001, 6.0, 0.25, 0.65


@dataclass(frozen=True, order=True)
class Traits:
    # Establish species scan order once. Untagged keys retain their historical order.
    _scan_order: int = field(init=False, repr=False)
    # -1 records no known inherited membrane, including legacy surveyed cells.
    inherited_membrane: int = field(default=-1, kw_only=True)
    energy: int = 0
    cell: int = 0
    support: int = 0
    appendage: int = 0
    young: int = 0
    size: int = 0
    land: int = 0
    temperature: int = 0
    cooperation: int = 0
    learning: int = 0

    @property
    def coordinates(self) -> tuple[int, ...]:
        return (
            self.energy,
            self.cell,
            self.support,
            self.appendage,
            self.young,
            self.size,
            self.land,
            self.temperature,
            self.cooperation,
            self.learning,
        )

    def __post_init__(self) -> None:
        if any(type(x) is not int or not 0 <= x < n for x, n in zip(self.coordinates, RADICES)):
            raise ValueError("coordinate outside its inherited range")
        if type(self.inherited_membrane) is not int or self.inherited_membrane not in (-1, 0, 1):
            raise ValueError("invalid inherited membrane")
        if self.inherited_membrane != -1 and self.cell < 2:
            raise ValueError("simple cells use their own structural membrane")
        if self.cell < 3 and (
            self.appendage or self.young or self.support > (2 if self.cell == 2 else 0)
        ):
            raise ValueError("incompatible body plan")
        key = self.key
        order = 3 * key
        if self.cell == 3:
            bank, body = divmod(key, MEMBRANE_BANK_SIZE)
            order = 3 * body + bank
        object.__setattr__(self, "_scan_order", order)

    @property
    def key(self) -> int:
        k = 0
        for x, n in zip(self.coordinates, RADICES):
            k = k * n + x
        return k + (self.inherited_membrane + 1) * MEMBRANE_BANK_SIZE

    @property
    def membrane(self) -> int:
        if self.cell < 2:
            return self.cell
        return self.inherited_membrane if self.inherited_membrane >= 0 else 2

    @property
    def group(self) -> str:
        if self.cell < 2:
            return GROUPS[self.cell]
        if self.support == 5:
            if self.young == 2:
                return "Mammals"
            if self.appendage == 3:
                return "Birds"
            if self.young == 1:
                return "Reptiles"
            return "Amphibians" if self.appendage == 2 else "Fish"
        if self.support:
            return GROUPS[self.support + 2]
        return "Invertebrates" if self.appendage else "Protists"

    @property
    def organization(self) -> float:
        return max(0, self.cell - 1) / 2

    @property
    def host(self) -> bool:
        return self.cell == 3 and (self.support >= 4 or (self.support == 0 and self.appendage != 0))

    @property
    def leverage(self) -> float:
        s, c = self.size / 4, self.cooperation / 4
        return max(
            s * (self.support == 5), (1 - s) * c * (self.support == 4), c * (self.young == 2)
        )

    def mobility(self, land: FloatArray) -> FloatArray:
        return np.maximum(
            (self.appendage == 1) * (1 - land),
            np.maximum(
                (self.appendage >= 2) * land, (self.support == 5) * (self.size / 4) * (1 - land)
            ),
        )


def opening(cohort: str, seed: int) -> PlanetConfig:
    """One of the five paired bare formations in A10."""
    if cohort not in COHORTS:
        raise ValueError(f"unknown cohort {cohort}")
    cfg = PlanetConfig(
        seed=seed, terrain_seed=seed, bands=8, sectors=16, terrain_profile="continental-v1"
    )
    if cohort == "shelf":
        heights = forcing(cfg, 0, [0.0] * 128).elevation_km
        cfg.opening = RegionalOpening(0, [v / 8 for v in heights])
        cfg.terrain_profile = None
        cfg.water_inventory = 0.125
    elif cohort == "water-dominated":
        cfg.water_inventory = 2.8
    elif cohort == "dry":
        cfg.water_inventory = 0.0
    elif cohort == "cold":
        cfg.orbit_au = 2.0
    return cfg


def _faces(cfg: PlanetConfig) -> tuple[IndexArray, IndexArray, FloatArray]:
    rows, cols = cfg.bands, cfg.sectors
    lat = [detmath.asin(-1 + (2 * r + 1) / rows) for r in range(rows)]
    bounds = [detmath.asin(-1 + 2 * r / rows) for r in range(rows + 1)]
    dl, area = 2 * math.pi / cols, 4 * math.pi / (rows * cols)
    edges = []
    for i in range(rows * cols):
        r, c = divmod(i, cols)
        east = (bounds[r + 1] - bounds[r]) / (
            area * 2 * detmath.asin(detmath.cos(lat[r]) * detmath.sin(dl / 2))
        )
        for cc in ((c - 1) % cols, (c + 1) % cols):
            edges.append((i, r * cols + cc, east))
        for rr in (r - 1, r + 1):
            if 0 <= rr < rows:
                length = detmath.cos(bounds[max(rr, r)]) * dl
                edges.append((i, rr * cols + c, length / (area * abs(lat[r] - lat[rr]))))
    return (
        np.array([e[0] for e in edges]),
        np.array([e[1] for e in edges]),
        np.array([e[2] for e in edges]),
    )


@overload
def _sat(x: float) -> float: ...


@overload
def _sat(x: FloatArray) -> FloatArray: ...


def _sat(x: float | FloatArray) -> float | FloatArray:
    return x / (1 + x)


def _pow_each(base: FloatArray, exponent: FloatArray) -> FloatArray:
    """base ** exponent element by element through spec/detmath.md, never NumPy's libm pow."""
    return np.array([detmath.pow(float(b), float(e)) for b, e in zip(base, exponent, strict=True)])


@dataclass
class Stocks:
    nutrient: FloatArray
    debris: FloatArray
    charge: FloatArray
    biomass: dict[Traits, FloatArray]
    oxygen: float = 0
    co2: float = 280


def at_formation(cfg: PlanetConfig) -> Stocks:
    n = cfg.bands * cfg.sectors
    return Stocks(np.full(n, K), np.zeros(n), np.zeros(n), {})


@dataclass
class Rates:
    env: Environment
    land: FloatArray
    thermal: FloatArray
    traits: tuple[Traits, ...]
    habitat: FloatArray
    assimilation: FloatArray
    net: FloatArray
    d_biomass: FloatArray
    d_nutrient: FloatArray
    d_debris: FloatArray
    d_charge: FloatArray
    d_oxygen: float
    origin: FloatArray
    bud: FloatArray


def fluxes(
    cfg: PlanetConfig,
    stocks: Stocks,
    age_myr: float,
    gamma: float = 1.0,
    chi: float = 1.0,
    beta: float = 1.0,
    lv: float = 80.0,
    *,
    size_limited_predation: bool = True,
) -> Rates:
    """Evaluate all rates against the same input state, before any transfer is committed."""
    D, Y, J = stocks.nutrient, stocks.debris, stocks.charge
    n, keys = len(D), tuple(sorted(stocks.biomass))
    B = np.array([stocks.biomass[k] for k in keys]).reshape(len(keys), n)
    light_b = ordered_sum(
        (B[k] for k, t in enumerate(keys) if t.energy == 1 and not t.host), np.zeros(n)
    )
    env = forcing(
        cfg,
        math.floor(age_myr * 1e6),
        (light_b / (K + light_b)).tolist(),
        formation_water_inventory=cfg.water_inventory,
        co2_warming_k=carbon.warming(stocks.co2),
    )
    wet, liq, light = (
        np.array(env.wet),
        1 - np.array(env.ice_fraction) - env.vapor_fraction,
        np.array(env.light),
    )
    land = (np.array(env.water_depth_km) <= min(0.005, 0.1 * cfg.water_inventory) + 1e-7).astype(
        float
    )
    theta = np.clip((np.array(env.temperature_k) - 279) / 88, 0, 1)
    u = cfg.geological_activity * np.array(env.mixing)
    sources = [G * K * u * liq, G * K * light * liq]
    qwet = np.where(land > 0, np.minimum(1, wet / 0.2), wet)
    ox, local = _sat(stocks.oxygen / K), B.sum(axis=0)
    H, Q, upkeep, request, gross, eaten, donate, migration, bud = (
        np.zeros_like(B) for _ in range(9)
    )
    nursery = wet.copy()
    for i in range(n):
        if land[i]:
            nursery[i] = max([wet[i]] + [wet[j] for j in neighbors(cfg, i) if not land[j]])
    for i, t in enumerate(keys):
        size, h, temp, c, learning = (v / 4 for v in t.coordinates[5:])
        z, ins = t.organization, int(t.appendage == 3)
        membrane = t.membrane
        throughput = (1 + (membrane == 0) * (1 - theta) + (membrane == 1) * theta) / (
            1 + (membrane == 0) * theta + (membrane == 1) * (1 - theta)
        )
        delta = np.maximum(temp - theta, 0) / (1 + ins) + np.maximum(theta - temp, 0) * (1 + ins)
        H[i] = (
            (1 - _pow_each(1 - qwet, 1 + (t.support == 3) * land))
            * (1 - np.abs(h - land))
            * np.maximum(0, 1 - delta / 0.3)
        )
        if t.cell == 3 and t.young == 0:
            H[i] *= np.where(land, nursery, 1)
        Q[i] = G * B[i] * H[i] * throughput * detmath.pow(1 + chi * z * ox, gamma)
        upkeep[i] = (
            M
            * B[i]
            * (
                1
                + size
                + z
                + c
                + learning
                + ordered_sum(v != 0 for v in (t.support, t.appendage, t.young))
            )
        )
        if t.energy < 2 and not t.host:
            request[i] = (
                Q[i] * _sat(D / K) * detmath.pow(1 + (t.energy == 1 and t.support == 1), gamma)
            )
        elif t.energy == 3:
            gross[i] = Q[i] * _sat(Y / K) * detmath.pow(1 + (t.support == 2), gamma)
    for e in (0, 1):
        mask = [i for i, t in enumerate(keys) if t.energy == e and not t.host]
        if mask:
            total = request[mask].sum(axis=0)
            gross[mask] = request[mask] * np.minimum(
                1, np.divide(sources[e], total, out=np.ones(n), where=total > 0)
            )
    for i, t in enumerate(keys):
        if t.energy != 2:
            continue
        grip = 1 + t.size / 4 + beta * t.leverage
        edible = B.copy()
        for j, p in enumerate(keys):
            handling = grip / (grip + p.size / 4 + p.organization)
            if size_limited_predation and t.cell < 3 and p.size > t.size:
                handling /= detmath.pow(2.0, p.size - t.size)
            edible[j] *= handling
            if p.energy < 2 and p.cell < 3:
                host_mass = ordered_sum(
                    (
                        np.where(B[h] >= B_MIN, B[h], 0)
                        for h, a in enumerate(keys)
                        if a.host and a.energy == p.energy
                    ),
                    np.zeros(n),
                )
                edible[j] /= np.where(B[j] >= B_MIN, 1 + _sat(host_mass / K), 1)
        edible[i] = 0
        total = edible.sum(axis=0)
        # Q sat(E/K) times the share Ekr/E simplifies to this expression, including E=0.
        take = edible * (Q[i] / (K + total))
        eaten += take
        gross[i] = take.sum(axis=0)
    for e in (0, 1):
        hosts = [i for i, t in enumerate(keys) if t.host and t.energy == e]
        partners = [i for i, t in enumerate(keys) if t.cell < 3 and t.energy == e]
        if not hosts or not partners:
            continue
        viable = np.where(B[partners] >= B_MIN, B[partners], 0)
        total = viable.sum(axis=0)
        per_host = Q[hosts] / (K + total)
        demand = per_host.sum(axis=0) * viable
        donate[partners] = np.minimum(
            demand, np.maximum(0, ETA * gross[partners] - upkeep[partners] - eaten[partners])
        )
        delivered = np.divide(donate[partners], demand, out=np.zeros_like(demand), where=demand > 0)
        gross[hosts] = per_host * (viable * delivered).sum(axis=0)
    I = ETA * gross
    Z = I - upkeep - eaten - donate
    face_from, face_to, weight = _faces(cfg)
    for i, t in enumerate(keys):
        sent = (
            0.1
            * (1 + t.mobility(land[face_to]))
            * np.maximum(0, B[i, face_from] - B_MIN)
            * H[i, face_to]
            * weight
        )
        migration[i] = np.bincount(face_to, weights=sent, minlength=n) - np.bincount(
            face_from, weights=sent, minlength=n
        )
        bnbr = np.array([np.mean(B[i, neighbors(cfg, j)]) for j in range(n)])
        isolation = np.divide(B[i], B[i] + bnbr, out=np.zeros(n), where=B[i] + bnbr > 0)
        bud[i] = np.where(B[i] >= 2 * B_MIN, lv / n * B[i] / (K + local) * H[i] * isolation, 0)

    def selected_sum(rows: FloatArray, pred: Callable[[Traits], bool]) -> FloatArray:
        return ordered_sum((rows[i] for i, t in enumerate(keys) if pred(t)), np.zeros(n))

    primary = selected_sum(I, lambda t: t.energy < 2 and not t.host)
    organic = selected_sum(gross, lambda t: t.energy >= 2 or t.host)
    detritus = selected_sum(gross, lambda t: t.energy == 3)
    light_intake = selected_sum(I, lambda t: t.energy == 1 and not t.host)
    spent = ordered_sum((upkeep[i] * t.organization * ox for i, t in enumerate(keys)), np.zeros(n))
    unused = np.maximum(0, sources[0] - selected_sum(gross, lambda t: t.energy == 0 and not t.host))
    d_charge = np.where((land == 0) & (wet > 0), unused, 0) - M * J
    d_charge = np.where((J >= 2 * B_MIN) & (d_charge > 0), 0, d_charge)
    origin = np.where(
        (land == 0) & (wet > 0) & (sources[0] > 0) & (D >= 2 * B_MIN) & (J >= 2 * B_MIN),
        0.08 / n * wet * _sat(u) * _sat(D / K),
        0,
    )
    return Rates(
        env,
        land,
        theta,
        keys,
        H,
        I,
        Z,
        Z + migration,
        upkeep.sum(axis=0) + M * Y - primary,
        (1 - ETA) * organic - detritus - M * Y,
        d_charge,
        float(np.mean(light_intake - spent) - (1 + cfg.geological_activity) * stocks.oxygen / 5),
        origin,
        bud,
    )


def mutation(
    parent: Traits,
    rng: Pcg32,
    ox: float,
    surplus: float,
    light: bool,
    debris: bool,
    ocean: bool,
    moist: bool,
    land: bool,
    *,
    inherit_membrane: bool = True,
    inherit_tissue_membrane: bool = True,
    balanced_cell_form: bool = True,
    tissue_oxygen_veto: bool = False,
) -> Traits | None:
    axis, mark = int(rng.uniform() * 10), rng.uniform()
    a = list(parent.coordinates)
    old = a[axis]
    if axis == 1:
        # Each simpler membrane gets one share. CF2 gives integrated tissue two.
        possible = (0, 1, 3, 3) if balanced_cell_form else (0, 1, 3)
        new = possible[int(mark * len(possible))] if old == 2 else 2
        if new > old:
            # Consume the upward-change mark even when tissue may form at any oxygen level.
            oxygen_mark = rng.uniform()
            if (old < 2 or tissue_oxygen_veto) and oxygen_mark >= ox:
                return None
    elif axis < 5:
        new = int(mark * (RADICES[axis] - 1))
        new += new >= old
    else:
        new = old + (-1 if mark < 0.5 else 1)
    a[axis] = new
    try:
        membrane = parent.membrane
        carry_membrane = (
            inherit_membrane
            and (a[1] == 2 or (a[1] == 3 and inherit_tissue_membrane))
            and membrane < 2
        )
        t = Traits(*a, inherited_membrane=membrane if carry_membrane else -1)
    except ValueError:
        return None
    if axis in (2, 3, 4) and new:
        if surplus <= 0:
            return None
        if axis == 2 and (
            (new == 1 and (t.energy != 1 or not light))
            or (new == 2 and (t.energy != 3 or not debris))
            or (new == 3 and not moist)
        ):
            return None
        if axis == 3 and not (ocean if new == 1 else land):
            return None
        if axis == 4 and new == 2 and not t.cooperation:
            return None
    return t
