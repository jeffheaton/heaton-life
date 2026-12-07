"""Regional Planets ecology and its observers."""

from __future__ import annotations

from .food_types import notify
from .tool_types import WedgeContact, WedgeLesson


class TeachingRules:
    def set_stone_teaching(self, enabled):
        if enabled and self.stone_trial is None:
            raise RuntimeError("Enable the stone trial before teaching.")
        if (self.teaching_enabled and (not enabled)) and self.stone_trial is not None:
            for practices in self.stone_trial.practices:
                for i in range(len(practices)):
                    practices[i].instructor_plus_one = 0
        self.teaching_enabled = enabled

    def offer_wedge_lesson(self, hunter, teacher, learner, contact, traveling):
        trial = self.stone_trial
        pop = hunter.population
        if (
            (
                ((teacher == learner or traveling <= 0) or not pop.established[teacher])
                or not pop.established[learner]
            )
            or pop.stock[teacher] < self.viable_stock
        ) or pop.stock[learner] < self.viable_stock:
            return
        h = 0 if hunter.shelf else 1
        practices = trial.practices[h]
        if (
            practices[teacher].functional_use_intervals < 2
            or practices[learner].functional_use_intervals > 0
        ):
            return
        taught = self.teaching_enabled and practices[learner].instructor_plus_one == 0
        if taught:
            practices[learner].instructor_plus_one = teacher + 1
        notify(
            self.wedge_lesson_offered,
            WedgeLesson(
                self.year,
                hunter.species_id,
                teacher,
                learner,
                contact,
                traveling,
                taught,
            ),
        ) if self.wedge_lesson_offered else None

    def observe_visiting_learners(self, trial, routes):
        for h in range(len(self.hunters)):
            hunter = self.hunters[h]
            for home in range(self.region_count):
                effort = routes.routes[h].effort[home]
                if not hunter.population.established[home] or effort <= 0:
                    continue
                direction = routes.routes[h].direction[home]
                if direction < 0:
                    continue
                host = self.neighbors[home][direction]
                # Residents demonstrate while visitors are physically at this feeding ground.
                if trial.harvests[h][host].sheltered_catch > 0:
                    self.offer_wedge_lesson(hunter, host, home, WedgeContact.FORAGING_VISIT, effort)

    @property
    def observe_wedge_contacts(self):
        return self.stone_trial is not None and (self.teaching_enabled or self.wedge_lesson_offered)
