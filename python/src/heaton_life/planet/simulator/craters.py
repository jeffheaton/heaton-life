"""Permanent impact and caldera relief at a fine point and averaged over equal-area habitat cells."""

import math
from dataclasses import dataclass, field

from heaton_life.core import detmath

from ..random import Pcg32


def _smooth(t: float) -> float:
    return t * t * (3 - 2 * t)


def _profile(kind: str, x: float, crest_km: float) -> float:
    if kind == "volcanic_caldera":
        if x <= 0.68:
            return -0.90 + 0.08 * _smooth(x / 0.68)
        if x <= 1:
            return -0.82 + (crest_km + 0.82) * _smooth((x - 0.68) / 0.32)
        if x < 1.22:
            return crest_km * (1 - _smooth((x - 1) / 0.22))
        return 0.0
    if x <= 0.72:
        return -2 + 0.8 * _smooth(x / 0.72)
    if x <= 1:
        return -1.2 + (crest_km + 1.2) * _smooth((x - 0.72) / 0.28)
    if x < 1.3:
        return crest_km * (1 - _smooth((x - 1) / 0.3))
    return 0.0


@dataclass(frozen=True, slots=True)
class PlanetsImpactCrater:
    """A permanent basin on a crust parcel, with relief selected by its kind."""

    region: int
    latitude_radians: float
    longitude_radians: float
    radius_radians: float
    shape_key: int = -1
    kind: str = "impact"
    phases: tuple[float, float, float, float] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # A four-argument descriptor uses the default planet terrain seed, one.
        if self.shape_key == -1:
            object.__setattr__(self, "shape_key", (1 << 32) | self.region)
        if self.kind not in ("impact", "volcanic_caldera"):
            raise ValueError("Unknown crater terrain kind")
        draw = Pcg32(self.shape_key, 784 if self.kind == "volcanic_caldera" else 783)
        phases = tuple(draw.next_word() * (math.tau / 4294967296) for _ in range(4))
        object.__setattr__(self, "phases", phases)

    @property
    def outer_radius_radians(self) -> float:
        """Conservative angular bound covering all directions."""
        return (1.5616 if self.kind == "volcanic_caldera" else 1.625) * self.radius_radians

    @property
    def outer_radius_fraction(self) -> float:
        return 1.22 if self.kind == "volcanic_caldera" else 1.3

    def rim_radius_radians(self, bearing: float) -> float:
        p0, p1, p2, p3 = self.phases
        if self.kind == "volcanic_caldera":
            return self.radius_radians * (
                1
                + 0.18 * detmath.cos(2 * bearing + p0)
                + 0.07 * detmath.sin(3 * bearing + p1)
                + 0.03 * detmath.cos(5 * bearing + p2)
            )
        return self.radius_radians * (
            1
            + 0.10 * detmath.cos(2 * bearing + p0)
            + 0.08 * detmath.sin(3 * bearing + p1)
            + 0.045 * detmath.cos(5 * bearing + p2)
            + 0.025 * detmath.sin(8 * bearing + p3)
        )

    def rim_relief_km(self, bearing: float) -> float:
        p0, p1, p2, p3 = self.phases
        if self.kind == "volcanic_caldera":
            return (
                0.06 + 0.09 * detmath.cos(2 * bearing + p2) + 0.05 * detmath.sin(3 * bearing + p3)
            )
        return (
            0.18
            + 0.31 * detmath.cos(2 * bearing + p2)
            + 0.18 * detmath.sin(3 * bearing + p3)
            + 0.12 * detmath.cos(5 * bearing + p1)
            + 0.06 * detmath.sin(9 * bearing + p0)
        )

    def relief_km_at_distance(self, distance_radians: float, bearing: float = 0.0) -> float:
        """Signed change in terrain. Bearing runs from east toward north, in radians."""
        return _profile(
            self.kind,
            distance_radians / self.rim_radius_radians(bearing),
            self.rim_relief_km(bearing),
        )

    def relief_km_at(self, latitude_radians: float, longitude_radians: float) -> float:
        """Point relief at a grid latitude/longitude, with longitude wrapping at 2π."""
        delta_lon = longitude_radians - self.longitude_radians
        cos_lat = detmath.cos(latitude_radians)
        cos_center = detmath.cos(self.latitude_radians)
        # Square by multiplying: ** goes through the platform's pow, which need not round
        # a square the way a product does.
        half_lat = detmath.sin((latitude_radians - self.latitude_radians) / 2)
        half_lon = detmath.sin(delta_lon / 2)
        half_chord_sq = half_lat * half_lat + cos_center * cos_lat * (half_lon * half_lon)
        arc = 2 * detmath.asin(math.sqrt(min(1.0, max(0.0, half_chord_sq))))
        if arc >= self.outer_radius_radians:
            return 0.0
        east = cos_lat * detmath.sin(delta_lon)
        north = cos_center * detmath.sin(latitude_radians) - detmath.sin(
            self.latitude_radians
        ) * cos_lat * detmath.cos(delta_lon)
        return self.relief_km_at_distance(arc, detmath.atan2(north, east))


class CraterTerrain:
    def __init__(self, config):
        self.bands = config.bands
        self.sectors = config.sectors
        self.terrain_seed = config.terrain_seed
        self.planet_radius_km = 6371 * detmath.pow(config.mass_earth, 1 / 3)
        self.craters: list[PlanetsImpactCrater] = []
        self.regional_means: dict[int, float] = {}

    def _at_region(self, region, shape_key, kind):
        row, col = divmod(region, self.sectors)
        return PlanetsImpactCrater(
            region,
            detmath.asin((2 * row + 1) / self.bands - 1),
            math.tau * (col + 0.5) / self.sectors,
            min(math.pi / 4, (18 if kind == "volcanic_caldera" else 90) / self.planet_radius_km),
            shape_key,
            kind,
        )

    def _accumulate(self, crater):
        # Each spoke ends at its own outer edge. Weight annular sectors by solid angle.
        rings, azimuths = 24, 96
        regions = self.bands * self.sectors
        sin_lat = detmath.sin(crater.latitude_radians)
        cos_lat = detmath.cos(crater.latitude_radians)
        spokes = []
        for i in range(azimuths):
            bearing = math.tau * (i + 0.5) / azimuths
            spokes.append(
                (
                    detmath.cos(bearing),
                    detmath.sin(bearing),
                    crater.rim_radius_radians(bearing),
                    crater.rim_relief_km(bearing),
                )
            )
        extent = crater.outer_radius_fraction
        for ring in range(rings):
            for east, north, radius, crest in spokes:
                inner = radius * extent * ring / rings
                outer = radius * extent * (ring + 1) / rings
                arc = (inner + outer) / 2
                weight = (detmath.cos(inner) - detmath.cos(outer)) * regions / (2 * azimuths)
                contribution = weight * _profile(crater.kind, arc / radius, crest)
                along, across = detmath.cos(arc), detmath.sin(arc)
                y = sin_lat * along + cos_lat * across * north
                longitude = crater.longitude_radians + detmath.atan2(
                    across * east, cos_lat * along - sin_lat * across * north
                )
                row = min(self.bands - 1, max(0, int((y + 1) * self.bands / 2)))
                col = int((longitude % math.tau) * self.sectors / math.tau) % self.sectors
                region = row * self.sectors + col
                self.regional_means[region] = self.regional_means.get(region, 0.0) + contribution

    def add(self, region, kind="impact"):
        crater = self._at_region(region, (self.terrain_seed << 32) | region, kind)
        self.craters.append(crater)
        self._accumulate(crater)

    def move(self, destination):
        if any(destination[c.region] != c.region for c in self.craters):
            self.craters = [
                self._at_region(int(destination[c.region]), c.shape_key, c.kind)
                for c in self.craters
            ]
            self.regional_means.clear()
            for crater in self.craters:
                self._accumulate(crater)

    def apply_means(self, elevation, factor=1):
        for region, mean in self.regional_means.items():
            elevation[region] += factor * mean
