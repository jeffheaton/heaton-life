"""Planets geography, including exact accumulation order and local mineral exposure."""

import math

import numpy as np

from heaton_life.core import detmath

from ..physics import PlanetConfig, _geometry, _surface_film_km
from ..terrain import _noise


class PlanetsTerrain:
    def __init__(self, config: PlanetConfig):
        self.bands = config.bands
        self.sectors = config.sectors
        self.seed = config.terrain_seed
        surveyed = tuple(config.opening.elevation_km) if config.opening is not None else None
        elevations, light, ordered = _geometry(
            self.bands,
            self.sectors,
            self.seed,
            config.terrain_profile,
            surveyed,
        )
        self.elevation = np.array(elevations)
        self.light = np.array(light)
        self.ordered = ordered
        self.heights = np.array(ordered)
        self._metal_exposure: dict[int, float] = {}

    def waterline(self, inventory: float) -> float:
        return self.waterline_for_heights(self.ordered, inventory)

    @staticmethod
    def waterline_for_heights(ordered, inventory: float) -> float:
        film = _surface_film_km(inventory)
        remaining = (inventory - film) * len(ordered)
        level = ordered[0]
        for count, following in enumerate(ordered[1:], 1):
            needed = count * (following - level)
            if remaining <= needed:
                return level + remaining / count
            remaining -= needed
            level = following
        return level + remaining / len(ordered)

    def native_metal_exposure(self, region: int) -> float:
        if region in self._metal_exposure:
            return self._metal_exposure[region]
        y = (2.0 * (region // self.sectors) + 1) / self.bands - 1
        ring = math.sqrt(1 - y * y)
        lon = 2 * math.pi * (region % self.sectors + 0.5) / self.sectors
        result = max(
            0.0,
            _noise(
                self.seed ^ 4493,
                3.2 * ring * detmath.cos(lon),
                3.2 * y,
                3.2 * ring * detmath.sin(lon),
            )
            - 0.30,
        )
        self._metal_exposure[region] = result
        return result
