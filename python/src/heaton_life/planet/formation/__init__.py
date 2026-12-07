"""Compatibility imports for the original native Planets API."""

from ..simulator import (
    PlanetsEcology as FormationEcology,
)
from ..simulator import (
    PlanetsGroupSnapshot as FormationGroupSnapshot,
)
from ..simulator import (
    PlanetsImpactReport as FormationImpactReport,
)
from ..simulator import (
    PlanetsRegionSnapshot as FormationRegionSnapshot,
)
from ..simulator import (
    PlanetsSession as FormationSession,
)
from ..simulator import (
    PlanetsSettlementSnapshot as FormationSettlementSnapshot,
)
from ..simulator import (
    PlanetsSnapshot as FormationSnapshot,
)

__all__ = [
    "FormationEcology",
    "FormationGroupSnapshot",
    "FormationImpactReport",
    "FormationRegionSnapshot",
    "FormationSession",
    "FormationSettlementSnapshot",
    "FormationSnapshot",
]
