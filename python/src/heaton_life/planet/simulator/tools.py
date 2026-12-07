"""Teaching, feeding, and the physical state of stone tools and sheltered prey."""

from .crevices import CreviceRules
from .hunter_foraging import HunterForagingRules
from .stone_rules import StoneRules
from .tool_teaching import TeachingRules


class ToolRules(CreviceRules, HunterForagingRules, StoneRules, TeachingRules):
    pass
