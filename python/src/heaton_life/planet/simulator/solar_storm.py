"""Annual auroral activity and observed electrical service during a solar storm."""

from dataclasses import dataclass

from .power_outages import PlanetsPowerOutage

PlanetsStormSettlement = PlanetsPowerOutage


@dataclass(frozen=True, slots=True)
class PlanetsSolarStorm:
    """Annual storm strength and the settlements that lost electrical service."""

    year: int
    end_year: int
    _atmospheric_retention: float
    settlements: tuple[PlanetsStormSettlement, ...]
    _setting: int = 0

    def aurora_strength_at(self, year: int) -> float:
        """Return relative auroral activity during this simulated year."""
        if not self.year <= year < self.end_year:
            return 0.0
        return self._atmospheric_retention * (0.5 + 0.25 * self._setting)
