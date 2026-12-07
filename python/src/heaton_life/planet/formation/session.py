"""Compatibility imports for the original native Planets API."""

from ..simulator.session import (
    PlanetsGroupSnapshot as FormationGroupSnapshot,
)
from ..simulator.session import (
    PlanetsRegionSnapshot as FormationRegionSnapshot,
)
from ..simulator.session import (
    PlanetsSession as FormationSession,
)
from ..simulator.session import (
    PlanetsSettlementSnapshot as FormationSettlementSnapshot,
)
from ..simulator.session import (
    PlanetsSnapshot as FormationSnapshot,
)

__all__ = [
    "FormationGroupSnapshot",
    "FormationRegionSnapshot",
    "FormationSession",
    "FormationSettlementSnapshot",
    "FormationSnapshot",
]
