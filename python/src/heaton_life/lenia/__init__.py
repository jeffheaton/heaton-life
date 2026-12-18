"""Lenia family: classic, asymptotic, and flow (mass-conserving) variants."""

from heaton_life.lenia._components import LeniaComponent
from heaton_life.lenia.asymptotic import AsymptoticLenia
from heaton_life.lenia.base import LeniaBase, LeniaParams
from heaton_life.lenia.catalog import (
    LeniaCatalog,
    LeniaSpecimen,
    decode_lenia_cells,
    encode_lenia_cells,
    read_lenia_catalog,
    read_lenia_specimen,
    write_lenia_catalog,
    write_lenia_specimen,
    write_lenia_world,
)
from heaton_life.lenia.classic import ClassicLenia, LeniaSnapshot, LeniaSource
from heaton_life.lenia.comparison import LeniaComparison
from heaton_life.lenia.course import CourseCase, CourseResult, CourseTrial, LeniaCourse
from heaton_life.lenia.diagnostics import LeniaDiagnostics
from heaton_life.lenia.expanded import (
    expanded_example,
    read_expanded_lenia,
    read_expanded_specimen,
    write_expanded_lenia,
)
from heaton_life.lenia.experiment import (
    MAX_EXPERIMENT_BYTES,
    read_lenia_experiment,
    write_lenia_experiment,
)
from heaton_life.lenia.flow import FlowLenia, FlowLeniaParams
from heaton_life.lenia.flow_course import (
    MAX_COURSE_BYTES,
    FlowCourse,
    FlowCourseCase,
    FlowCourseResult,
)
from heaton_life.lenia.gradients import classic_step_jvp, growth_jvp, kernel_jvp
from heaton_life.lenia.kernels import ring_kernel
from heaton_life.lenia.measurements import LeniaSample, LeniaTracker, lenia_csv
from heaton_life.lenia.novelty import LeniaMatch, find_lenia_matches, find_lenia_near_tie
from heaton_life.lenia.optimization import LeniaSearchOptions
from heaton_life.lenia.rule import LeniaInteraction, LeniaRule
from heaton_life.lenia.scenario import FlowScenario, FlowScore, FlowSearchResult
from heaton_life.lenia.search import (
    LeniaCandidate,
    LeniaResult,
    LeniaSearch,
    LeniaSearchRecipe,
    LeniaTrial,
)
from heaton_life.lenia.search_file import (
    MAX_SEARCH_BYTES,
    read_lenia_search,
    write_lenia_search,
)
from heaton_life.lenia.transport import FlowEvent, FlowFields, FlowTransport
from heaton_life.lenia.validation import (
    FlowCrossing,
    LeniaChallenge,
    LeniaValidationReport,
    flow_crossing,
    validate_candidate,
)
from heaton_life.lenia.volume import LeniaVolume, volume_kernel
from heaton_life.lenia.volume_io import (
    LeniaVolumeCatalog,
    LeniaVolumeSpecimen,
    decode_volume_cells,
    encode_volume_cells,
    read_lenia_volume,
    read_volume_specimen,
    write_lenia_volume,
    write_volume_specimen,
)

__all__ = [
    "MAX_COURSE_BYTES",
    "MAX_EXPERIMENT_BYTES",
    "MAX_SEARCH_BYTES",
    "AsymptoticLenia",
    "ClassicLenia",
    "CourseCase",
    "CourseResult",
    "CourseTrial",
    "FlowCourse",
    "FlowCourseCase",
    "FlowCourseResult",
    "FlowCrossing",
    "FlowEvent",
    "FlowFields",
    "FlowLenia",
    "FlowLeniaParams",
    "FlowScenario",
    "FlowScore",
    "FlowSearchResult",
    "FlowTransport",
    "LeniaBase",
    "LeniaCandidate",
    "LeniaCatalog",
    "LeniaChallenge",
    "LeniaComparison",
    "LeniaComponent",
    "LeniaCourse",
    "LeniaDiagnostics",
    "LeniaInteraction",
    "LeniaMatch",
    "LeniaParams",
    "LeniaResult",
    "LeniaRule",
    "LeniaSample",
    "LeniaSearch",
    "LeniaSearchOptions",
    "LeniaSearchRecipe",
    "LeniaSnapshot",
    "LeniaSource",
    "LeniaSpecimen",
    "LeniaTracker",
    "LeniaTrial",
    "LeniaValidationReport",
    "LeniaVolume",
    "LeniaVolumeCatalog",
    "LeniaVolumeSpecimen",
    "classic_step_jvp",
    "decode_lenia_cells",
    "decode_volume_cells",
    "encode_lenia_cells",
    "encode_volume_cells",
    "expanded_example",
    "find_lenia_matches",
    "find_lenia_near_tie",
    "flow_crossing",
    "growth_jvp",
    "kernel_jvp",
    "lenia_csv",
    "read_expanded_lenia",
    "read_expanded_specimen",
    "read_lenia_catalog",
    "read_lenia_experiment",
    "read_lenia_search",
    "read_lenia_specimen",
    "read_lenia_volume",
    "read_volume_specimen",
    "ring_kernel",
    "validate_candidate",
    "volume_kernel",
    "write_expanded_lenia",
    "write_lenia_catalog",
    "write_lenia_experiment",
    "write_lenia_search",
    "write_lenia_specimen",
    "write_lenia_volume",
    "write_lenia_world",
    "write_volume_specimen",
]
