"""Learning the seasonal signs of a productive food patch."""

import math


class PlanetsLearnedForaging:
    def __init__(self):
        self.older = 0.0
        self.recent = 0.0
        self.pupils = 0.0
        self.adults = 0.0
        self.available = 0.0
        self.recent_trace = 0.0
        self.older_trace = 0.0
        self.incremental_food = 0.0
        self.schools_supported_by_food = 0
        self.learned_class = False
        self.previous_stipend = 0.0
        self.rations_from_workshop = 0.0
        self.sponsored_successor_classes = 0
        self.brood_share = 0.08
        self.forgone_recruitment = 0.0
        self.net_learning_return = 0.0
        self.selected_for_longer_development = 0
        self.selected_for_shorter_development = 0
        self.paid_laboratory_classes = 0
        self.mentors_received = 0
        self.observations = 0
        self.last_year = -1
        self.work_year = -1
        self.skilled_share = 0.0
        self.guided_crew_food = 0.0
        self.profitable_guided_harvests = 0
        self.probes = 0
        self.paid_predictions = 0
        self.proved_advantage = 0
        self.matured_classes = 0
        self.extra_food = 0.0
        self.juvenile_food = 0.0
        self.paid_effort = 0.0

    def forage(
        self,
        site,
        year,
        stock,
        upkeep,
        ordinary_gain,
        access,
        learning,
        manipulation,
        first_patch,
        second_patch,
        yield_,
    ):
        plant_meal = prey_meal = expense = 0
        if self.last_year != year - 1000000:
            self.adults = self.pupils = 0
            self.observations = 0
            self.brood_share = 0.08
        self.last_year = year
        self.adults = min(0.22 * stock, 0.8 * self.adults)
        job = (
            site.industry.experiments > 0 and site.industry.confirmed_predictions >= 2
        ) and site.paid_labor > 0
        protected_plant = 0.18 * max(0, first_patch)
        protected_prey = 0.18 * max(0, second_patch)
        food = protected_plant + protected_prey
        ordinary_meal = max(0, ordinary_gain + upkeep)
        pressure = max(0, 1 - ordinary_meal / (1.25 * upkeep))
        # The small sentinel harvest tells the camp how many prey signs and
        # edible shoots are visible. A prior harvest calibrates their predictive value.
        trace = (
            math.sqrt(protected_plant) / (math.sqrt(protected_plant) + math.sqrt(protected_prey))
            if math.sqrt(protected_plant) + math.sqrt(protected_prey) > 0
            else 0.5
        )
        actual = protected_plant / food if food > 0 else 0.5
        previous_pupils = min(0.22 * stock, self.pupils)
        previous_professional = self.learned_class
        previous_payment = self.previous_stipend
        self.previous_stipend = 0
        self.learned_class = False
        self.pupils = 0
        # One class has to eat through its dependent stage and have practicing
        # carers. Productive millwrights can later employ an established school.
        probe = min(self.brood_share * 0.22 * stock * pressure, 0.65 * site.trained_helpers)
        if job and self.adults > 0:
            probe = max(probe, min(0.06 * stock, 0.8 * self.adults))
        budget = min(
            ordinary_meal * 0.12 + min(site.reserve, 0.1 * upkeep),
            max(0, stock + ordinary_gain),
        )
        class_size = min(probe, budget / (0.06 + 0.016 / learning))
        if class_size > 0 and (food > 0 or job):
            self.pupils = class_size
            self.learned_class = job and self.adults > 0
            provisions = 0.06 * class_size
            tutoring = 0.016 * class_size / learning
            expense += provisions + tutoring
            self.juvenile_food += provisions
            self.paid_effort += tutoring
            if self.learned_class:
                # An active measuring shop buys the people-hours of a trained
                # teacher and provides food for the students' longer childhood.
                # Support never exceeds a real, previously available payroll.
                research_shift = 0.0015 * (1 + site.industry.fixed_rig_share) * stock / learning
                targeted = min(class_size, max(0.2 * self.adults, research_shift - self.adults))
                wanted = targeted * (0.06 + 0.016 / learning + ordinary_meal / stock)
                paid = site.industry.pay_apprentice_rations(
                    min(wanted, site.paid_labor), upkeep / stock
                )
                self.previous_stipend = paid
                self.rations_from_workshop += paid
                expense -= paid
                if paid > 0:
                    self.sponsored_successor_classes += 1
            self.probes += 1
        # A successor tests the previous measured trend without seeing today's
        # extraction return. The actual yield bounds both the trial and its
        # comparison to a novice who packed for the last observed patch.
        value = 0
        if ((previous_pupils > 0 or self.adults > 0) and food > 0) and self.observations >= 2:
            slope = (
                (self.recent - self.older) / (self.recent_trace - self.older_trace)
                if abs(self.recent_trace - self.older_trace) > 0.005
                else 0
            )
            prediction = max(0, min(1, self.recent + slope * (trace - self.recent_trace)))
            # A graduate also works. It can guide additional available hands to
            # the next patch, provided the general camp actually trained helpers.
            assistants = min(
                4 * (self.adults + previous_pupils),
                max(0, site.trained_helpers - self.adults - previous_pupils),
            )
            crew = previous_pupils + self.adults + assistants
            # Each crew assigns a limited number of people to two distinct
            # feeding grounds. Many hands pursuing the same remaining food
            # encounter one another and give diminishing returns.
            work_capacity = crew * access * manipulation
            # Hard food occurs along a narrow feeding front between the two
            # patch types. Only part of a crew searching off that front finds
            # the available stock. Successful repeated maps are a valid tactic.
            width = 0.04 + 0.12 * food / (food + stock)
            skill_error = (prediction - actual) / width
            routine_error = (self.recent - actual) / width
            forecast_work = work_capacity / (1 + skill_error * skill_error)
            repeated_work = work_capacity / (1 + routine_error * routine_error)
            from_first = PlanetsLearnedForaging.collect_patch(
                protected_plant, forecast_work * prediction, stock
            )
            from_second = PlanetsLearnedForaging.collect_patch(
                protected_prey, forecast_work * (1 - prediction), stock
            )
            forecast_catch = from_first + from_second
            repeat_catch = PlanetsLearnedForaging.collect_patch(
                protected_plant, repeated_work * self.recent, stock
            ) + PlanetsLearnedForaging.collect_patch(
                protected_prey, repeated_work * (1 - self.recent), stock
            )
            work = 0.018 * crew
            immediate = ordinary_meal / stock * previous_pupils
            self.forgone_recruitment += immediate
            advantage = yield_ * (forecast_catch - repeat_catch)
            self.incremental_food += forecast_catch - repeat_catch
            tuition = previous_pupils * (0.06 + 0.016 / learning)
            value = advantage - immediate
            if (self.adults > 0 and advantage > work) and yield_ * forecast_catch > work:
                self.profitable_guided_harvests += 1
            self.guided_crew_food += forecast_catch * (self.adults + assistants) / crew
            expense += work
            self.paid_effort += work
            self.paid_predictions += 1
            if (
                previous_pupils > 0 and advantage > tuition
            ) and yield_ * forecast_catch > work + tuition:
                self.adults += previous_pupils
                self.proved_advantage += 1
                self.matured_classes += 1
                self.schools_supported_by_food += 1
            plant_meal = from_first
            prey_meal = from_second
        if ((job and previous_professional) and self.adults > 0) and previous_pupils > 0:
            # Later schools can practice the same observation-and-test method on
            # a measured instrument. This job includes an actual confirmed load test.
            graduates = min(previous_pupils, self.adults)
            self.adults = min(0.22 * stock, self.adults + graduates)
            self.matured_classes += 1
            self.paid_laboratory_classes += 1
            # Employment can pay for long development after the food niche changes.
            value += previous_payment
        if previous_pupils > 0:
            cost = previous_pupils * (0.06 + 0.016 / learning)
            self.net_learning_return += value - cost
            if value > cost:
                self.selected_for_longer_development += 1
            else:
                self.selected_for_shorter_development += 1
            # Keep the two routes in the local breeding population. Reproductive
            # returns alter the share of the next brood, with low-level exploration.
            # A subnormal cohort can have a nonzero return and an unrepresentably small scale.
            scale = 0.12 * previous_pupils
            if value == cost:
                relative = 1.0
            elif scale == 0.0:
                relative = 3.0 if value > cost else 0.2
            else:
                relative = max(0.2, min(3.0, 1 + (value - cost) / scale))
            adjusted = self.brood_share * relative
            self.brood_share = 0.004 + 0.992 * adjusted / (1 - self.brood_share + adjusted)
        if self.pupils > 0 or self.adults > 0:
            self.older_trace = self.recent_trace
            self.recent_trace = trace
            self.older = self.recent
            self.recent = actual
            self.observations = min(2, self.observations + 1)
        else:
            self.observations = 0
        self.extra_food += plant_meal + prey_meal
        self.work_year = year
        self.skilled_share = min(0.22, self.adults / stock)
        self.available = 0.15 * self.adults
        return (plant_meal, prey_meal, expense)

    def graduate_field_class(self, year, stock, young):
        self.adults = min(0.22 * stock, self.adults + young)
        self.work_year = year
        self.skilled_share = self.adults / stock
        self.matured_classes += 1
        self.schools_supported_by_food += 1

    @staticmethod
    def collect_patch(food, work, stock):
        if food <= 0 or work <= 0:
            return 0
        # Searching at low density uses time. At higher density the crew rapidly
        # saturates: a patch cannot supply more actual biomass than it holds.
        return work * food / (food + work + 0.025 * stock)

    def offer_mentor(self, wanted):
        return min(self.available, min(self.adults, wanted))

    def send_mentor(self, recipient, people, year):
        if (people <= 0 or people > self.adults) or people > self.available:
            return
        self.adults -= people
        self.available -= people
        prior = recipient.adults
        recipient.brood_share = (recipient.brood_share * prior + self.brood_share * people) / (
            prior + people
        )
        recipient.adults += people
        recipient.last_year = year
        recipient.mentors_received += 1

    @property
    def long_development_share(self):
        return self.brood_share
