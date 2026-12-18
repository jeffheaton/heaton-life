"""Local skills, precision designs, and the physical goods used by workshops."""

from __future__ import annotations

import copy
import math
from enum import IntEnum
from functools import lru_cache
from typing import TYPE_CHECKING, ClassVar, NamedTuple

from heaton_life.core import detmath

from ..random import Pcg32

if TYPE_CHECKING:
    from .industry import PlanetsIndustry
    from .societies import PlanetsSettlement


def _sign(value: float) -> int:
    return 1 if value > 0 else -1 if value < 0 else 0


@lru_cache(maxsize=64, typed=True)
def _force_scale(body_size: float) -> float:
    # Each body plan has one size across all its settlements. The local
    # learners and manipulators still contribute separately on every shift.
    return detmath.pow(body_size, 2.0 / 3.0)


class PlanetsWorkshopCrew:
    """The body, tools and trained staff available for the current shift."""

    def __init__(
        self,
        body_size: float,
        manipulation: float,
        learning: float,
        helpers: float,
        apprentices: float,
        has_tools: bool,
        sequence_capacity: int = 0,
    ) -> None:
        self.body_size = max(0, body_size)
        self.manipulation = PlanetsWorkshopCrew._fraction(manipulation)
        self.learning = PlanetsWorkshopCrew._fraction(learning)
        self.helpers = PlanetsWorkshopCrew._fraction(helpers)
        self.apprentices = PlanetsWorkshopCrew._fraction(apprentices)
        self.has_tools = has_tools
        self.sequence_capacity = (
            sequence_capacity
            if sequence_capacity > 0
            else PlanetsWorkshopCrew.ancestral_capacity(self.body_size, self.learning)
        )

    @property
    def unaided_force(self) -> float:
        return _force_scale(self.body_size) * self.manipulation * (1 + min(2, 6 * self.helpers))

    @staticmethod
    def ancestral_capacity(body_size: float, learning: float) -> int:
        return min(
            5,
            max(
                2,
                math.floor(
                    1
                    + 2.4 * PlanetsWorkshopCrew._fraction(learning)
                    + 1.45 * math.sqrt(max(0, body_size))
                ),
            ),
        )

    @staticmethod
    def _fraction(x: float) -> float:
        return max(0, min(1, x))


class PlanetsMachineDesign:
    """Millwrights must teach, reproduce and physically assemble a design to operate machinery."""

    _maximum_ratio = 16
    _purchase_stages: ClassVar = {16: 4, 8: 3, 4: 2, 2: 1}

    def __init__(self) -> None:
        self._candidate_ratio = 1
        self._year = 0
        self._instructor = _Pattern()
        self._apprentice = _Pattern()
        self._next_instructor = _Pattern()
        self._next_apprentice = _Pattern()
        self._reproduced = _Pattern()
        self._installed = _Installation()
        self._opening = _Installation()
        self._operating = _Installation()
        self.times_trialed = 0
        self.times_learned = 0
        self.times_taught = 0
        self.times_reproduced = 0
        self.handling_failures = 0
        self.assemblies = 0
        self.retained_ratio = 0
        self.plan_ratio = 0
        self.taught_ratio = 0
        self.last_learned_year = -1
        self.last_taught_year = -1
        self.last_reproduced_year = -1
        self.first_assembly_year = -1
        self.last_blocked_force = 0.0
        self.last_blocked_load = 0.0
        self.last_blocked_is_prototype = False

    @property
    def has_builders(self) -> bool:
        return self._reproduced.ratio > 0

    @property
    def built_ratio(self) -> int:
        return self._installed.ratio

    @property
    def last_assembly_year(self) -> int:
        return -1 if self._installed.ratio == 0 else self._installed.assembled

    @property
    def last_assembly_learned_year(self) -> int:
        return -1 if self._installed.ratio == 0 else self._installed.learned

    @property
    def last_assembly_taught_year(self) -> int:
        return -1 if self._installed.ratio == 0 else self._installed.taught

    @property
    def last_assembly_reproduced_year(self) -> int:
        return -1 if self._installed.ratio == 0 else self._installed.reproduced

    @property
    def last_assembly_unaided_force(self) -> float:
        return self._installed.unaided

    @property
    def last_assembly_force(self) -> float:
        return self._installed.force

    @property
    def last_assembly_load(self) -> float:
        return self._installed.load

    @property
    def last_assembly_material(self) -> float:
        return self._installed.material

    @property
    def last_assembly_labor(self) -> float:
        return self._installed.labor

    @property
    def output_ratio(self) -> int:
        return self._operating.ratio

    @property
    def output_learned_year(self) -> int:
        return -1 if self._operating.ratio == 0 else self._operating.learned

    @property
    def output_taught_year(self) -> int:
        return -1 if self._operating.ratio == 0 else self._operating.taught

    @property
    def output_reproduced_year(self) -> int:
        return -1 if self._operating.ratio == 0 else self._operating.reproduced

    @property
    def output_assembly_year(self) -> int:
        return -1 if self._operating.ratio == 0 else self._operating.assembled

    @property
    def output_unaided_force(self) -> float:
        return self._operating.unaided

    @property
    def output_force(self) -> float:
        return self._operating.force

    @property
    def output_load(self) -> float:
        return self._operating.load

    @property
    def output_material(self) -> float:
        return self._operating.material

    @property
    def output_labor(self) -> float:
        return self._operating.labor

    @property
    def has_opening_installation(self) -> bool:
        return self._opening.ratio > 0 and self._opening.assembled < self._year

    def begin(self, age: int) -> None:
        self._year = age if age >= 0 else self._year + 1000000
        self._opening = self._installed
        self._operating = _Installation()
        self._instructor = self._next_instructor
        self._apprentice = self._next_apprentice
        self._next_apprentice = _Pattern()
        self._next_instructor = self._next_apprentice
        self._reproduced = self._next_instructor

    def idle(self) -> None:
        self.begin(-1)
        self._apprentice = _Pattern()
        self._instructor = self._apprentice
        self._candidate_ratio = 1

    @staticmethod
    def _stages(ratio: int) -> int:
        return PlanetsMachineDesign._purchase_stages.get(ratio, 0)

    @staticmethod
    def _lift(unaided: float, ratio: int) -> float:
        return unaided * ratio / (1 + 0.22 * PlanetsMachineDesign._stages(ratio))

    def practice(self, site: PlanetsIndustry, crew: PlanetsWorkshopCrew, load: float) -> bool:
        if (
            not crew.has_tools
            or crew.learning <= 0
            or crew.manipulation <= 0
            or (crew.body_size <= 0)
            or (crew.helpers <= 0)
        ):
            return False
        unaided = crew.unaided_force
        # Before a full coupling is risked, a small rig must lift a half-load proof weight.
        proof = 0.5 * load
        if self._apprentice.ratio > 0 and self._apprentice.taught < self._year:
            if not self._test_pattern(site, crew, self._apprentice.ratio, unaided, proof):
                return False
            self._reproduced = self._apprentice
            self.last_reproduced_year = self._year
            self.times_reproduced += 1
            self._instructor = self._reproduced
            if PlanetsMachineDesign._lift(unaided, self._reproduced.ratio) < load:
                self._record_failure(self._reproduced.ratio, unaided, load, False)
                self._instructor = _Pattern()
                self._reproduced = self._instructor
                return False
        if self._instructor.ratio > 0 and self._instructor.learned < self._year:
            # A practiced instructor must have an actual pupil. Threading more moving
            # pulleys requires more instruction and more material for the teaching rig.
            lesson = (
                0.0006
                * (1 + 0.85 * PlanetsMachineDesign._stages(self._instructor.ratio))
                / crew.learning
            )
            if min(crew.apprentices, crew.helpers) >= lesson and site.pay_design_work(
                lesson, 0.12 * lesson
            ):
                self._next_apprentice = _Pattern(
                    self._instructor.ratio, self._instructor.learned, self._year
                )
                self.last_taught_year = self._year
                self.taught_ratio = self._instructor.ratio
                self.times_taught += 1
            return self.has_builders
        # A remembered rig still needs a paid proof and a new generation of builders.
        trial_ratio = max(self._candidate_ratio, self.retained_ratio)
        if self._test_pattern(site, crew, trial_ratio, unaided, proof):
            self.plan_ratio = trial_ratio
            self.last_learned_year = self._year
            self.times_learned += 1
            self._next_instructor = _Pattern(ratio=trial_ratio, learned=self._year)
        return False

    def _test_pattern(
        self,
        site: PlanetsIndustry,
        crew: PlanetsWorkshopCrew,
        ratio: int,
        unaided: float,
        proof: float,
    ) -> bool:
        parts = 0.0007 * (1 + PlanetsMachineDesign._stages(ratio))
        work = (
            0.001
            * (1 + 0.6 * PlanetsMachineDesign._stages(ratio))
            / (crew.manipulation * crew.learning)
        )
        if not site.pay_design_work(work, parts):
            return False
        self.times_trialed += 1
        if PlanetsMachineDesign._lift(unaided, ratio) >= proof:
            return True
        self._record_failure(ratio, unaided, proof, True)
        return False

    def _record_failure(self, ratio: int, unaided: float, load: float, prototype: bool) -> None:
        self.handling_failures += 1
        self.last_blocked_force = PlanetsMachineDesign._lift(unaided, ratio)
        self.last_blocked_load = load
        self.last_blocked_is_prototype = prototype
        self._candidate_ratio = min(PlanetsMachineDesign._maximum_ratio, ratio * 2)

    def assemble(
        self, site: PlanetsIndustry, crew: PlanetsWorkshopCrew, load: float, budget: float
    ) -> float:
        if not self.has_builders or not crew.has_tools:
            return 0
        unaided = crew.unaided_force
        force = PlanetsMachineDesign._lift(unaided, self._reproduced.ratio)
        if force < load:
            return 0
        stages = PlanetsMachineDesign._stages(self._reproduced.ratio)
        # Greater purchase moves the same weight through a longer pull and requires extra
        # sheaves and cord. A fractional frame below the smallest working unit cannot mill.
        work_per_unit = (1 + 0.5 * stages) / crew.manipulation
        ore_per_unit = 0.35 + 0.12 * stages
        units = min(budget / work_per_unit, site.buildable_units(work_per_unit, ore_per_unit))
        if units < 0.0005 or not site.pay_design_work(units * work_per_unit, units * ore_per_unit):
            return 0
        self._installed = _Installation(
            ratio=self._reproduced.ratio,
            learned=self._reproduced.learned,
            taught=self._reproduced.taught,
            reproduced=self._year,
            assembled=self._year,
            unaided=unaided,
            force=force,
            load=load,
            material=units * ore_per_unit,
            labor=units * work_per_unit,
        )
        if self.first_assembly_year < 0:
            self.first_assembly_year = self._year
        self.assemblies += 1
        return units

    def record_output(self) -> None:
        if self.has_opening_installation:
            self._operating = self._opening


# A design or installation is an immutable receipt. The next shift can
# refer to the receipt directly, just as the .NET port copies a value.
class _Pattern(NamedTuple):
    ratio: int = 0
    learned: int = 0
    taught: int = 0


class _Installation(NamedTuple):
    ratio: int = 0
    learned: int = 0
    taught: int = 0
    reproduced: int = 0
    assembled: int = 0
    unaided: float = 0.0
    force: float = 0.0
    load: float = 0.0
    material: float = 0.0
    labor: float = 0.0


class PlanetsWorkshopMaintenance:
    """The local supply of trained specialists, fitted parts and repair labor."""

    def __init__(self) -> None:
        self.specialists = 0.0
        self.trainees = 0.0
        self.graduates = 0.0
        self.specialists_retired = 0.0
        self.training_labor = 0.0
        self.spare_parts = 0.0
        self.worn_parts = 0.0
        self.parts_made = 0.0
        self.parts_installed = 0.0
        self.machining_power = 0.0
        self.mill_parts_required = 0.0
        self.specialist_capacity = 0.0
        self.parts_dispatched = 0.0
        self.parts_received = 0.0
        self.network_parts_required = 0.0
        self.network_power_required = 0.0
        self.network_power = 0.0
        self.attempted_network_supply = False
        self.network_shortage: str | None = None
        self._pupils_due = 0.0
        self._available_skill = 0.0
        self._fitting_labor = 0.0
        self._last_dispatch_per_resident = 0.0

    def begin(self, surviving_mill: float, opening_ratio: int) -> None:
        # Repeated interruption loses both trained people and students who never qualify.
        self.specialists_retired = 0.25 * self.specialists
        self.specialists -= self.specialists_retired
        self.spare_parts *= 0.96
        self._pupils_due = self.trainees
        self._available_skill = 0
        self.specialist_capacity = self._available_skill
        self.training_labor = self.specialist_capacity
        self.graduates = self.training_labor
        self.trainees = self.graduates
        stages = detmath.log2(max(1, opening_ratio))
        bearing_stock = (0.1 + 0.03 * stages) * surviving_mill
        self.worn_parts = min(bearing_stock, self.worn_parts + 0.3 * bearing_stock)
        self.mill_parts_required = self.worn_parts
        self.machining_power = 0
        self.parts_installed = self.machining_power
        self.parts_made = self.parts_installed
        self.network_power_required = 0
        self.network_parts_required = self.network_power_required
        self.network_power = self.network_parts_required
        self.parts_received = self.network_power
        self.parts_dispatched = self.parts_received
        # The next allocation follows only a requirement quoted on the last exchange.
        # A canceled or missing route leaves its materials available for other work.
        if not self.attempted_network_supply:
            self._last_dispatch_per_resident = 0
        self.attempted_network_supply = False
        self.network_shortage = None

    def reserved_contacts(
        self, installed_computer: float, spares: float, own_demand: float
    ) -> float:
        if installed_computer < 0.00035:
            return 0
        confirmed_order = min(self._last_dispatch_per_resident, spares)
        unassigned = spares - confirmed_order
        return confirmed_order + min(own_demand, 0.25 * unassigned)

    def rescale(self, ratio: float) -> None:
        self.specialists = min(1, self.specialists * ratio)
        self.trainees = min(1, self.trainees * ratio)
        self.spare_parts = min(1, self.spare_parts * ratio)
        self.worn_parts = min(1, self.worn_parts * ratio)
        self._last_dispatch_per_resident = min(1, self._last_dispatch_per_resident * ratio)

    def service_mill(
        self,
        site: PlanetsIndustry,
        crew: PlanetsWorkshopCrew,
        rig_ratio: int,
        installed_machine: float,
        installed_computer: float,
        work: float,
    ) -> float:
        rig_stages = detmath.log2(max(1, rig_ratio))
        self._fitting_labor = (1 + 0.2 * rig_stages) / crew.manipulation
        # A shrinking community cannot deploy more specialists than trained helpers.
        self.specialists_retired += max(0, self.specialists - crew.helpers)
        self.specialists = min(self.specialists, crew.helpers)
        self.graduates = min(self._pupils_due, crew.helpers - self.specialists)
        self.specialists += self.graduates
        # A demonstrated millwright can supervise a small bench cohort from scratch.
        # An established specialist school can train more. Both use actual current pupils.
        pupils = min(
            crew.apprentices,
            min(0.12 * work, 0.003 * crew.helpers + 0.7 * self.specialists),
        )
        lesson = pupils * (0.4 + 0.4 / crew.learning) * self._fitting_labor
        if pupils > 0 and site.pay_design_work(lesson, 0.08 * lesson):
            self.trainees = pupils
            self.training_labor = lesson
        self._available_skill = self.specialists * crew.manipulation
        self.specialist_capacity = self._available_skill
        self.network_parts_required = 0.0002 + 0.065 * installed_computer
        self.network_power_required = 8e-05 + 0.4 * self.network_parts_required
        # Machine replacement pins from ore using the precision bench and generator.
        # The bench works with the main mill stopped. A past order guides the spare stock.
        stock_goal = self.mill_parts_required + 2 * max(
            self.network_parts_required, self._last_dispatch_per_resident
        )
        machining_labor = 0.75 * self._fitting_labor
        metal_per_part = 1.2
        power_per_part = 0.55
        # Keep feedstock for the mill even when the spare bench has many orders.
        metal_budget = 0.35 * site.available_shop_ore / metal_per_part
        bench_capacity = min(
            0.48 * self._available_skill / machining_labor,
            site.buildable_units(machining_labor, metal_per_part),
        )
        order = min(max(0, stock_goal - self.spare_parts), min(bench_capacity, metal_budget))
        # A busy spare bench must leave power for the line it is servicing.
        line_power = min(0.5 * site.available_power, 0.32 * installed_machine / 0.55)
        self.parts_made = min(order, (site.available_power - line_power) / power_per_part)
        if self.parts_made > 0 and site.pay_design_work(
            self.parts_made * machining_labor, self.parts_made * metal_per_part
        ):
            self.machining_power = self.parts_made * power_per_part
            site.spend_power(self.machining_power)
            self._available_skill -= self.parts_made * machining_labor
            self.spare_parts += self.parts_made
        else:
            self.parts_made = 0
        install_labor = 0.65 * self._fitting_labor
        # An equipped computer port keeps part of its bench output for its partner's
        # contacts. A startup mill can use its entire stock to get its first line running.
        contacts = self.reserved_contacts(
            installed_computer, self.spare_parts, self.network_parts_required
        )
        self._last_dispatch_per_resident = 0
        installed = min(
            self.worn_parts,
            min(
                self.spare_parts - contacts,
                min(self._available_skill, site.available_fitting_labor) / install_labor,
            ),
        )
        if installed > 0 and site.pay_design_work(install_labor * installed, 0):
            self.spare_parts -= installed
            self.worn_parts -= installed
            self._available_skill -= install_labor * installed
            self.parts_installed = installed
        # Close the unserviceable lines. The serviced portion's output still depends
        # on ore, food, operators, and energy in the ordinary production account.
        return (
            0
            if self.mill_parts_required <= 0
            else installed_machine * self.parts_installed / self.mill_parts_required
        )

    def can_supply(
        self, site: PlanetsIndustry, outbound: float, inbound: float, freight: float
    ) -> bool:
        # A signed exchange carries the requested replacement quantity, including
        # a back order when this port is too small to fill the first shipment.
        self._last_dispatch_per_resident = max(self._last_dispatch_per_resident, outbound)
        self.attempted_network_supply = True
        self.network_shortage = self.supply_shortage(site, outbound, inbound, freight, True)
        return self.network_shortage is None

    def supply_shortage(
        self,
        site: PlanetsIndustry,
        outbound: float,
        inbound: float,
        freight: float,
        record_order: bool = False,
    ) -> str | None:
        labor = self._fitting_labor * (0.55 * inbound + 0.2 * outbound)
        return (
            "spare parts"
            if self.spare_parts < outbound
            else "freight"
            if freight < outbound + inbound
            else "specialist time"
            if self._available_skill < labor
            else "workshop labor or food"
            if site.available_fitting_labor < labor
            else "power"
            if site.available_power < self.network_power_required
            else "conductive facing or insulation for replacement contacts"
            if outbound > 0
            and site.electrical_capacity(
                ElectricalPart.CONTACT, outbound, labor / outbound, record_order
            )
            < outbound
            else None
        )

    def supply(
        self, site: PlanetsIndustry, outbound_mass: float, inbound_mass: float, population: float
    ) -> None:
        outbound = outbound_mass / population
        inbound = inbound_mass / population
        labor = self._fitting_labor * (0.55 * inbound + 0.2 * outbound)
        if not site.pay_design_work(labor, 0):
            raise ValueError("Confirmed fitting labor was unavailable.")
        # These spares were made as mechanical blanks. Fit their electrical faces
        # when dispatching, once only. The receiver installs the finished contact.
        site.fit_electrical(ElectricalPart.CONTACT, outbound)
        self._available_skill -= labor
        self.spare_parts -= outbound
        self._last_dispatch_per_resident = outbound
        self.parts_dispatched = outbound_mass
        self.parts_received = inbound_mass
        self.network_power = self.network_power_required
        site.spend_power(self.network_power)


class PlanetsWorkshopSchool:
    """Local and visiting workers compare, calibrate and teach how materials behave."""

    _offset = 0.012

    def __init__(self) -> None:
        self._experiment_year = -1
        self._lesson_year = -1
        self._local_compliance = 0.0
        self._foreign_compliance = 0.0
        self._foreign_material = 0.0
        self._first_observation = 0.0
        self._second_observation = 0.0
        self._reference_load = 0.0
        self._peer = -1
        self._taught_experiment = False
        self.first_sample_year: int | None = None
        self.samples_received = 0
        self.imported_assays = 0
        self.records_received = 0
        self._trial_load = 0.0
        self._trial_error = 0.0
        self._correction = 0.0
        self._trial_year = -1
        self._fitted_year = -1
        self._taught_correction = False
        self.transferred = False
        self.local_experiments = 0
        self.lessons = 0
        self.remote_tests = 0
        self.accepted_joints = 0
        self._marked_scale = 0.0
        self._marked_yield = 0.0
        self._marking_year = -1
        self.trial_cards = 0
        self.checked_cards = 0
        self._class_year = -1
        self._class_load = 0.0
        self._class_stock = 0.0
        self.classes_funded = 0
        self.classes_graduated = 0
        self.first_graduation_year: int | None = None
        self.first_joint_year: int | None = None

    def train_researchers(
        self, shop: PlanetsIndustry, crew: PlanetsWorkshopCrew, year: int, shortage: float
    ) -> float:
        """Reproduce the previous class's verified prediction under a different load."""
        if (
            shortage <= 0
            or not crew.has_tools
            or crew.learning <= 0
            or crew.manipulation <= 0
            or year <= self._class_year
        ):
            return 0.0
        # Trained helpers already include the apprentices. Each pupil needs a separate teacher.
        seats = min(shortage, crew.apprentices, crew.helpers - crew.apprentices)
        if seats <= 0 or not shop.pay_design_work(seats / crew.learning, 0.1 * seats):
            return 0.0
        trained = 0.0
        if (
            self._class_year == shop.previous_round(year)
            and self._class_stock > 0
            and self._class_load != shop.test_load
        ):
            trained = min(seats, self._class_stock / shop.population)
            self.classes_graduated += 1
            if self.first_graduation_year is None:
                self.first_graduation_year = year
        self._class_stock = seats * shop.population
        self._class_load = shop.test_load
        self._class_year = year
        self.classes_funded += 1
        return trained

    def has_open_inquiry(self, mineral: float) -> bool:
        return (
            self._experiment_year < 0
            or abs(self._local_compliance - (0.018 + 0.12 * mineral)) > 0.0002
            or (self._peer >= 0 and self._foreign_compliance <= 0)
            or (self._trial_year >= 0 and (not self._taught_correction) and (self._peer >= 0))
        )

    def practice(
        self, shop: PlanetsIndustry, crew: PlanetsWorkshopCrew, year: int, mineral: float
    ) -> bool:
        if crew.helpers <= 0 or crew.apprentices <= 0 or (not crew.has_tools):
            return False
        actual = 0.018 + 0.12 * mineral
        writing = (0.00075 + 0.00075 * shop.fixed_rig_share) / (crew.learning * crew.manipulation)
        if self._experiment_year < 0 or abs(self._local_compliance - actual) > 0.0002:
            if not shop.pay_design_work(writing, 0.00055):
                return False
            # A replacement local material needs its own lessons and fit.
            self._taught_experiment = self.transferred = self._taught_correction = False
            self._trial_year = self._fitted_year = self._lesson_year = -1
            if self._peer >= 0:
                if abs(actual - self._foreign_material) < 0.0005:
                    self._peer = -1
                else:
                    self._set_reference_load(actual)
            self._first_observation = PlanetsWorkshopSchool._offset + 0.25 * actual
            self._second_observation = PlanetsWorkshopSchool._offset + 0.75 * actual
            self._local_compliance = (self._second_observation - self._first_observation) / 0.5
            self._experiment_year = year
            self.local_experiments += 1
            return False
        if self._experiment_year >= year:
            return False
        # A tester, an instructor and a pupil can distribute a longer procedure
        # between them. Detailed written instructions take additional paid work.
        instruction = writing * 4 / max(1, crew.sequence_capacity)
        if min(crew.helpers, crew.apprentices) < instruction or not shop.pay_design_work(
            instruction, 0.0001
        ):
            self._lesson_year = -1
            self.transferred = False
            return False
        pupil = self._lesson_year >= 0 and self._lesson_year == shop.previous_round(year)
        self._lesson_year = year
        self._taught_experiment = True
        self.lessons += 1
        # A quarry can supply a specimen even when it cannot provide a test record.
        if self._peer >= 0 and self._foreign_compliance <= 0:
            if shop.pay_design_work(writing, 0.00055):
                first = self._offset + 0.25 * self._foreign_material
                second = self._offset + 0.75 * self._foreign_material
                self._foreign_compliance = (second - first) / 0.5
                self.imported_assays += 1
            return False
        if not pupil:
            self.transferred = False
            return False
        if self.transferred:
            return True
        if (
            self._peer < 0
            or self._foreign_material <= 0
            or (not shop.pay_design_work(writing, 0.00028))
        ):
            return False
        self.remote_tests += 1
        # The two materials flex in series. The pupil uses the local and imported
        # readings to set the stop. A copied local setting cannot solve the test.
        changed_load = 0.5 * self._reference_load if self._trial_year < 0 else self._reference_load
        stop = changed_load * 2 * self._local_compliance + 2 * PlanetsWorkshopSchool._offset
        if self._taught_correction and self._fitted_year < year:
            stop += changed_load * self._correction
        observed = (
            changed_load * (actual + self._foreign_material) + 2 * PlanetsWorkshopSchool._offset
        )
        error = observed - stop
        if self._trial_year < 0:
            self._trial_load = changed_load
            self._trial_error = error
            self._trial_year = year
            return False
        if not self._taught_correction:
            # Compare a new reading at double the load with the earlier apprentice's
            # failed fit. A measured slope supplies the new material correction.
            self._correction = (error - self._trial_error) / (changed_load - self._trial_load)
            if (
                abs(self._correction - (self._foreign_compliance - self._local_compliance))
                > 0.00025
            ):
                return False
            self._fitted_year = year
            self._taught_correction = True
            return False
        if self._fitted_year >= year or abs(error) > 0.00025:
            return False
        self.accepted_joints += 1
        if self.first_joint_year is None:
            self.first_joint_year = year
        self.transferred = True
        return self.transferred

    def _set_reference_load(self, local: float) -> None:
        self._reference_load = 0.55 + 0.9 * min(1, abs(self._foreign_material - local) / 0.12)

    def needs_sample(self, year: int) -> bool:
        return self._lesson_year == year and not self.transferred and self._peer < 0

    def receive_sample(
        self,
        sender: PlanetsIndustry,
        receiver: PlanetsIndustry,
        region: int,
        year: int,
        grade: float,
        edges: int,
        reserved: float,
    ) -> None:
        if not self.needs_sample(year):
            return
        material = 0.018 + 0.12 * grade
        if abs(material - self._local_compliance) < 0.0005:
            return
        mass = 0.00006 * min(sender.population, receiver.population)
        if not sender.pay_school_cargo(mass, edges, reserved):
            return
        self._peer = region
        self._foreign_material = material
        self._foreign_compliance = 0.0
        self._set_reference_load(self._local_compliance)
        record = sender.school if sender is not receiver else None
        if (
            record is not None
            and record._taught_experiment
            and abs(record._local_compliance - material) <= 1e-12
        ):
            self._foreign_compliance = (
                record._second_observation - record._first_observation
            ) / 0.5
            self.records_received += 1
        self.samples_received += 1
        if self.first_sample_year is None:
            self.first_sample_year = year

    def use_card(
        self,
        shop: PlanetsIndustry,
        crew: PlanetsWorkshopCrew,
        change: float,
        yield_: float,
        year: int,
    ) -> float:
        if (
            not self.transferred
            or self._marking_year < 0
            or self._marking_year >= year
            or (abs(self._marked_yield - yield_) > 0.0005)
            or (change <= 0)
        ):
            return 0
        effort = 0.00016 * (1 + shop.fixed_rig_share) / crew.manipulation
        if min(crew.helpers, crew.apprentices) < effort or not shop.pay_precision_work(
            effort, 0.0001 * shop.fixed_rig_share, 1e-05
        ):
            return 0
        self.checked_cards += 1
        return self._marked_scale * change

    def study_failed_fit(
        self,
        shop: PlanetsIndustry,
        crew: PlanetsWorkshopCrew,
        change: float,
        observed_error: float,
        yield_: float,
        year: int,
    ) -> None:
        if not self.transferred or change <= 0:
            return
        lesson = 0.00028 * (1 + shop.fixed_rig_share) / (crew.manipulation * crew.learning)
        if min(crew.helpers, crew.apprentices) < lesson or not shop.pay_precision_work(
            lesson, 0.0002 * shop.fixed_rig_share, 2e-05
        ):
            return
        self._marked_scale = round(4096 * observed_error / change) / 4096
        self._marked_yield = yield_
        self._marking_year = year
        self.trial_cards += 1

    def close(self) -> None:
        self._class_stock = 0.0
        self._class_year = -1
        self._marking_year = -1
        self._lesson_year = self._marking_year
        self.transferred = False


class _Tally:
    def __init__(
        self, peer: int = 0, food: bool = False, quantity: float = 0.0, year: int = 0
    ) -> None:
        self.peer = peer
        self.food = food
        self.quantity = quantity
        self.year = year


class PlanetsRecordkeeping:
    """Paid clerks record payroll stores and trades that can fill a later shortage."""

    def move_with_crust(self, destination):
        if self._previous_peer >= 0:
            self._previous_peer = int(destination[self._previous_peer])
        if self._tallies is not None:
            for tally in self._tallies[: self._tally_count]:
                tally.peer = int(destination[tally.peer])

    def __init__(self, seed: int, species_id: int, region: int) -> None:
        self._tallies: list[_Tally] | None = None
        self._tally_count = 0
        self._trained_successors = False
        self._validated = False
        self._year = 0
        self._trained_year = 0
        self._customary_food = 0.0
        self._customary_ore = 0.0
        self._previous_incoming = 0.0
        self._previous_peer = -1
        self._previous_food = False
        self.granary_lessons = 0
        self.stored_rations = 0.0
        self.issued_rations = 0.0
        self._previous_issue = 0.0
        self.has_notation = False
        self.has_readers = False
        self.inventions = 0
        self.lessons = 0
        self.shortage_uses = 0
        self.physical_trades = 0
        self.record_marks = 0
        self.last_use_peer = -1
        self.last_use_food = False
        self.last_use_recorded_quantity = 0.0
        self.last_use_shortfall = 0.0
        self.last_use_usual_inventory = 0.0
        self.last_use_available_inventory = 0.0
        self.last_use_population = 0.0
        self.last_use_baseline_ore = 0.0
        self.last_use_baseline_food = 0.0
        self.last_use_shipped_ore = 0.0
        self.last_use_shipped_food = 0.0
        self.last_use_year = -1
        self.last_use_record_year = -1
        self.last_use_taught_year = -1
        self._food_target = 0.0
        self._ore_target = 0.0
        site = (species_id & 4294967295) * 4294967296 + (region & 4294967295)
        self._random = Pcg32(seed & 4294967295, site + 1307)

    @property
    def has_tradition(self) -> bool:
        return self.has_readers and self._validated

    @property
    def operating_granary(self) -> bool:
        return self.issued_rations > 0 and self._previous_issue > 0

    @property
    def available_rations(self) -> float:
        return 0.8 * self.stored_rations

    def issue_rations(self, payroll: float) -> float:
        """Draw one surviving lot. The unused balance spoils before the next cohort."""
        issued = min(payroll, self.available_rations)
        self.stored_rations = 0.0
        return issued

    def record_granary(self, deposited: float, issued: float) -> None:
        """Record actual food transfers in biomass, independent of population changes."""
        self.stored_rations = deposited
        self.issued_rations = issued
        self.granary_lessons += 1

    def begin(self, age: int, food: float, ore: float) -> None:
        self._previous_issue = self.issued_rations
        self.stored_rations = self.issued_rations = 0.0
        self._trained_year = self._year
        self._year = age if age >= 0 else self._year + 1000000
        self.has_notation = self._trained_successors
        self.has_readers = self.has_notation
        if not self.has_readers:
            self._validated = False
            self._tally_count = 0
        self._trained_successors = False
        self.record_marks = 0
        self.physical_trades = self.record_marks
        # A trading shortage is a material loss of working inventory against the recent
        # provisioned level. A high price or a different local mineral grade alone cannot earn one.
        self._food_target = self._customary_food
        self._ore_target = self._customary_ore
        self._customary_food += 0.25 * (food - self._customary_food)
        self._customary_ore += 0.25 * (ore - self._customary_ore)

    def idle(self) -> None:
        self.begin(-1, 0, 0)
        self._validated = False
        self.has_notation = self._validated
        self.has_readers = self.has_notation
        self._tally_count = 0
        self._previous_peer = -1

    def request(
        self, peer: int, need_food: bool, available: float, baseline: float, population: float
    ) -> tuple[float, int, float]:
        note = -1
        shortfall = 0.0
        if not self.has_readers or self._tallies is None:
            return (0, note, shortfall)
        usual = self._food_target if need_food else self._ore_target
        after_barter = available + baseline / population
        if after_barter >= 0.85 * usual:
            return (0, note, shortfall)
        for i in range(self._tally_count):
            old = self._tallies[i]
            if old.peer != peer or old.food != need_food or old.year > self._trained_year:
                continue
            note = i
            shortfall = usual - after_barter
            return (population * min(shortfall, old.quantity), note, shortfall)
        return (0, note, shortfall)

    def use(
        self,
        note: int,
        shortfall: float,
        population: float,
        available: float,
        baseline_ore: float,
        baseline_food: float,
        shipped_ore: float,
        shipped_food: float,
    ) -> None:
        assert self._tallies is not None
        old = self._tallies[note]
        self._validated = True
        self.shortage_uses += 1
        self.last_use_peer = old.peer
        self.last_use_food = old.food
        self.last_use_recorded_quantity = old.quantity
        self.last_use_usual_inventory = self._food_target if old.food else self._ore_target
        self.last_use_available_inventory = available
        self.last_use_shortfall = shortfall
        self.last_use_population = population
        self.last_use_baseline_ore = baseline_ore
        self.last_use_baseline_food = baseline_food
        self.last_use_shipped_ore = shipped_ore
        self.last_use_shipped_food = shipped_food
        self.last_use_record_year = old.year
        self.last_use_taught_year = self._trained_year
        self.last_use_year = self._year

    def earlier_delivery(self, peer: int, food: bool, incoming: float) -> int:
        """Check both lots before the new delivery overwrites the old receipt."""
        minimum_lot = 0.003
        if not self.has_readers or self._tallies is None or incoming < minimum_lot:
            return -1
        for i in range(self._tally_count):
            old = self._tallies[i]
            if (
                old.peer == peer
                and old.food == food
                and old.quantity >= minimum_lot
                and old.year <= self._trained_year
                and old.year < self._year
            ):
                return old.year
        return -1

    def reconcile(
        self, other: PlanetsRecordkeeping, labor: float, other_labor: float
    ) -> tuple[bool, float, float]:
        """Two clerks verify a shipment together or neither spends the extra labor."""
        cost = 0.001
        if (
            not (self._trained_successors and other._trained_successors)
            or min(labor, other_labor) < cost
        ):
            return False, labor, other_labor
        self._validated = other._validated = True
        return True, labor - cost, other_labor - cost

    def observe_trade(
        self, peer: int, received_food: bool, incoming: float, labor: float
    ) -> tuple[bool, float]:
        self.physical_trades += 1
        # Remembering the most recent oral exchange is enough to notice a change of supplier,
        # commodity or consignment. Only a written tally can guide a later cohort's shipment.
        variation = (
            1
            if self._previous_peer != peer or self._previous_food != received_food
            else abs(incoming - self._previous_incoming) / max(incoming, self._previous_incoming)
        )
        workload = self._previous_peer >= 0 and variation > 0.1
        self._previous_peer = peer
        self._previous_food = received_food
        self._previous_incoming = incoming
        marking_work = 0.001
        teaching_work = 0.003
        experiment_work = 0.002
        if not self.has_notation:
            # A working payroll gives clerks practice even on a steady route.
            clerk = self.operating_granary
            if not (clerk or workload) or labor < experiment_work + marking_work:
                return (False, labor)
            labor -= experiment_work
            chance = (
                incoming / (0.01 + incoming) if clerk else variation * incoming / (0.02 + incoming)
            )
            if self._random.uniform() >= chance:
                return (False, labor)
            self.inventions += 1
            self.has_notation = True
        if labor < marking_work:
            return (False, labor)
        labor -= marking_work
        if self._tallies is None:
            self._tallies = []
        at = 0
        while at < self._tally_count and (
            self._tallies[at].peer != peer or self._tallies[at].food != received_food
        ):
            at += 1
        if at == self._tally_count:
            self._tally_count += 1
        note = _Tally(peer=peer, food=received_food, quantity=incoming, year=self._year)
        if at == len(self._tallies):
            self._tallies.append(note)
        else:
            self._tallies[at] = note
        self.record_marks += 1
        if not self._trained_successors and labor >= teaching_work:
            labor -= teaching_work
            self._trained_successors = True
            self.lessons += 1
        return (True, labor)


class PlanetsMetalworking:
    """The local stocks of conductors, insulation and fuel, with the dates of first production."""

    def __init__(self) -> None:
        self.water_depth_km = 0.0
        self.conductor_mass = 0.0
        self.insulator_mass = 0.0
        self.seasoned_fuel = 0.0
        self.green_fuel = 0.0
        self.hearth_capacity = 0.0
        self.shore_region = -1
        self.shore_origin = -1
        self.shore_freight_used = 0.0
        self.last_work_year: int | None = None
        self.requested_year: int | None = None
        self.quoted_metal = 0.0
        self.quoted_insulation = 0.0
        self.scrap_metal = 0.0
        self.recycled_metal = 0.0
        self.regulator_metal = 0.0
        self.native_metal_recovered = 0.0
        self.smelted_metal = 0.0
        self.fired_ceramic = 0.0
        self.fuel_gathered = 0.0
        self.fuel_burned = 0.0
        self.first_cold_worked_year: int | None = None
        self.first_firing_year: int | None = None
        self.first_smelt_year: int | None = None

    @property
    def has_shore_kiln(self) -> bool:
        return self.shore_region >= 0 and self.hearth_capacity > 0


class PlanetsPrecisionDesign:
    """The locally learned gauge, cutting attempts and fitted contact batches."""

    def __init__(self) -> None:
        self._year = 0
        self._instructor_year = -1
        self._pupil_year = -1
        self._reference_setting = 0.0
        self._measured_yield = 0.0
        self.sequence_capacity = 0
        self.required_cues = 0
        self.gauge_year = -1
        self.teaching_year = -1
        self.adaptation_year = -1
        self.last_trial_year = -1
        self.last_lesson_year = -1
        self.last_adapted_year = -1
        self.reference_width = 0.0
        self.target_width = 0.0
        self.material_yield = 0.0
        self.assembled_width = 0.0
        self.fit_error = 0.0
        self.fitting_tolerance = 0.0
        self.parts_required = 0.0
        self.parts_accepted = 0.0
        self.unallocated_contacts = 0.0
        self.trial_labor = 0.0
        self.trial_material = 0.0
        self.trial_power = 0.0
        self.adapted_batches = 0
        self.unfamiliar_fits = 0
        self._last_accepted_socket = 0.0
        self._result = 0

    @property
    def rough_width(self) -> float:
        return (
            self._finish_contact(self.sequence_capacity, self.target_width, self.material_yield)
            if self.last_trial_year == self._year
            else 0
        )

    @property
    def hand_finished(self) -> bool:
        return (
            self.last_trial_year == self._year
            and self.parts_accepted > 0
            and (abs(self.assembled_width - self.rough_width) > 1e-10)
        )

    @property
    def status(self) -> str:
        return {
            1: "calibrated gauge",
            2: "taught gauge setting",
            3: "no trained successor",
            4: "too little tooling or shop supply",
            5: "contact outside fit tolerance",
            6: "accepted batch below replacement demand",
            7: "replacements fitted",
        }.get(self._result, "no productive trial this interval")

    def assign_contacts(self, quantity: float) -> None:
        self.unallocated_contacts = max(0, self.unallocated_contacts - quantity)

    def begin(self, age: int) -> None:
        self._year = age if age >= 0 else self._year + 1000000
        self.unallocated_contacts = 0
        self.trial_power = 0
        self.trial_labor = self.trial_power
        self.trial_material = self.trial_labor
        self.parts_accepted = self.trial_material
        self.parts_required = self.parts_accepted
        self._result = 0

    def _spend(self, shop: PlanetsIndustry, work: float, material: float, power: float) -> bool:
        if not shop.pay_precision_work(work, material, power):
            return False
        self.trial_labor += work
        self.trial_material += material
        self.trial_power += power
        return True

    def _finish_contact(self, cues: int, target: float, yield_: float) -> float:
        change = target - self.reference_width
        setting = self._reference_setting
        if cues >= 2:
            setting += change
        if cues >= 3:
            setting -= 0.06 * change
        if cues >= 4:
            setting += 0.94 * change * (1 / self._measured_yield - 1)
        return setting * yield_

    def operate(
        self,
        shop: PlanetsIndustry,
        crew: PlanetsWorkshopCrew,
        reference: float,
        target: float,
        yield_: float,
        demand: float,
        specialists: float,
        customer_demand: float = 0,
    ) -> None:
        self.sequence_capacity = crew.sequence_capacity
        self.target_width = target
        self.material_yield = yield_
        self.parts_required = demand
        self.fitting_tolerance = 0.0022 + 0.0012 * crew.manipulation
        if not crew.has_tools or crew.learning <= 0 or crew.manipulation <= 0 or (specialists <= 0):
            self._result = 4
            return
        received_lesson = (
            self._pupil_year == shop.previous_round(self._year) and self._pupil_year >= 0
        )
        if not received_lesson and (
            self._instructor_year != shop.previous_round(self._year) or self._instructor_year < 0
        ):
            # Cut a test blank to a known length; measure it cooled in the master gauge.
            if not self._spend(shop, 0.00022 / crew.manipulation, 0.00014, 2e-05):
                self._result = 4
                return
            self.reference_width = reference
            measured = round(reference * yield_ * 65536) / 65536
            self._measured_yield = measured / reference
            self._reference_setting = 0.94 * reference / self._measured_yield
            self._instructor_year = self._year
            self.gauge_year = self._instructor_year
            self.adaptation_year = -1
            self.teaching_year = self.adaptation_year
            self._result = 1
            return
        received_from = self._pupil_year
        # A worker who has received a lesson can teach its use to the next cohort.
        # Without a pupil now, today's knowledge cannot silently authorize future output.
        lesson = 0.00015 / crew.learning
        taught = min(crew.apprentices, specialists) >= lesson and self._spend(
            shop, lesson, 0.12 * lesson, 8e-06
        )
        if taught:
            self._pupil_year = self._year
            self.last_lesson_year = self._pupil_year
        if not received_lesson:
            self._result = 2 if taught else 3
            return
        self.teaching_year = received_from
        work_per_part = 0.55 / crew.manipulation
        parts = min(
            max(demand * 1.3, demand + customer_demand),
            min(
                specialists / work_per_part,
                min(
                    min(
                        shop.refined_material / 1.05,
                        shop.available_fitting_labor / work_per_part,
                    ),
                    shop.available_power / 0.28,
                ),
            ),
        )
        parts = shop.electrical_capacity(ElectricalPart.CONTACT, parts, work_per_part)
        if parts <= 0 or not self._spend(shop, parts * work_per_part, 1.05 * parts, 0.28 * parts):
            self._result = 4
            return
        # Every cut blank used real conductive facing, including trial pieces rejected below.
        shop.fit_electrical(ElectricalPart.CONTACT, parts)
        self.trial_material += 0.15 * parts
        self.last_trial_year = self._year
        wanted = 0.94 * target
        self.assembled_width = self._finish_contact(self.sequence_capacity, target, yield_)
        before_card = self.assembled_width
        if abs(before_card - wanted) > self.fitting_tolerance and shop.school is not None:
            self.assembled_width += shop.school.use_card(
                shop, crew, target - reference, yield_, self._year
            )
        self.fit_error = abs(self.assembled_width - wanted)
        self.required_cues = 1
        while (
            self.required_cues <= 4
            and abs(self._finish_contact(self.required_cues, target, yield_) - wanted)
            > self.fitting_tolerance
        ):
            self.required_cues += 1
        # The shop can read a go/no-go gauge and finish a near miss by one
        # division. A high contact is lapped; a low contact requires a shim.
        # A new cut is needed for a larger error. The second pass uses fresh
        # stock, power, labor and specialist time from this same shift.
        if self.fit_error > self.fitting_tolerance and self.fit_error <= 2 * self.fitting_tolerance:
            fitting_work = 0.4 / crew.manipulation
            fitting_material = 0.12 + self.fitting_tolerance / target
            skilled_time = max(0, specialists - parts * work_per_part)
            finished = min(
                parts,
                min(
                    skilled_time / fitting_work,
                    min(
                        shop.available_fitting_labor / fitting_work,
                        min(
                            shop.refined_material / fitting_material,
                            shop.available_power / 0.15,
                        ),
                    ),
                ),
            )
            if finished > 0 and self._spend(
                shop,
                fitting_work * finished,
                fitting_material * finished,
                0.15 * finished,
            ):
                self.assembled_width += (
                    _sign(wanted - self.assembled_width) * self.fitting_tolerance
                )
                self.fit_error = abs(wanted - self.assembled_width)
                parts = finished
        if self.fit_error > self.fitting_tolerance:
            if shop.school is not None:
                shop.school.study_failed_fit(
                    shop,
                    crew,
                    target - reference,
                    wanted - before_card,
                    yield_,
                    self._year,
                )
            self._result = 5
            # A stock change can invalidate even a completely followed recipe.
            # Recalibrate before attempting another order in that case.
            if self.required_cues > 4:
                self._instructor_year = -1
                self._pupil_year = self._instructor_year
            return
        self.parts_accepted = parts
        # Contacts fitted to today's regulator cannot be installed a second time in a new circuit or rack.
        self.unallocated_contacts = max(0, parts - demand)
        if parts < demand:
            self._result = 6
            return
        if self.adaptation_year < 0:
            self.adaptation_year = self._year
        if abs(self._last_accepted_socket - target) > self.fitting_tolerance:
            self.unfamiliar_fits += 1
        self._last_accepted_socket = target
        self.adapted_batches += 1
        self.last_adapted_year = self._year
        self._result = 7


class PlanetsPrecisionChallenge:
    """A three-shift bench test for a crew adapting a precision contact."""

    @staticmethod
    def run(
        body_size: float,
        manipulation: float,
        learning: float,
        sequence_capacity: int,
        reference_width: float,
        target_width: float,
        material_yield: float,
    ) -> PlanetsPrecisionDesign:
        if (
            reference_width <= 0
            or target_width <= 0
            or material_yield <= 0
            or (material_yield > 1)
            or (abs(target_width - reference_width) < 0.01)
        ):
            raise ValueError("target_width")
        from .industry import PlanetsIndustry

        design = PlanetsPrecisionDesign()
        crew = PlanetsWorkshopCrew(
            body_size, manipulation, learning, 0.22, 0.02, True, sequence_capacity
        )
        for shift in range(1, 3 + 1):
            design.begin(shift * 1000000)
            design.operate(
                PlanetsIndustry.provision_precision_bench(),
                crew,
                reference_width,
                target_width,
                material_yield,
                0.0002,
                0.02,
            )
        return design


class PlanetsFoodPress:
    """A fed workshop can stamp a tool to recover inaccessible plants or shelled prey."""

    def __init__(self) -> None:
        self._requested = 0.0
        self._aperture = 0.5
        self._batch = 0.0
        self._batch_cost = 0.0
        self._old_aperture = 0.0
        self._taught = False
        self._profitable = False
        self._supplied = -1
        self.local_batch = False
        self.harvested = 0.0
        self.paid_work = 0.0
        self.paid_power = 0.0
        self.paid_material = 0.0
        self.orders = 0
        self.working_batches = 0
        self.demonstrations = 0
        self.reproductions = 0
        self.last_plant_meal = 0.0
        self.last_prey_meal = 0.0

    def harvest(
        self,
        year: int,
        upkeep: float,
        gain: float,
        reserve: float,
        plant_diet: float,
        plants: float,
        prey: float,
        intake_yield: float,
        local: bool = False,
    ) -> tuple[float, float]:
        accessible_plants = 0.24 * plant_diet * max(0, plants)
        accessible_prey = 0.22 * (1 - plant_diet) * max(0, prey)
        accessible = accessible_plants + accessible_prey
        due = 0 < year - self._supplied < 1_000_000 if local else year - self._supplied == 1_000_000
        available = self._batch if local == self.local_batch and due else 0
        self.local_batch = False
        shelled_prey = 0.0
        ground_plants = shelled_prey
        self.last_prey_meal = 0
        self.last_plant_meal = self.last_prey_meal
        # Draw an actual shelter/ration shortfall, including headroom for the
        # pantry's existing maximum reserve. A prosperous full pantry needs no order.
        target = upkeep if local else 3 * upkeep
        demand = max(0, -gain) + max(0, target - reserve - max(0, gain))
        if available > 0 and accessible > 0 and (demand > 0):
            best = (0.25 * accessible_plants + 0.75 * accessible_prey) / accessible
            accuracy = 1 / (1 + 8 * (self._aperture - best) * (self._aperture - best))
            harvest = min(accessible, min(demand / intake_yield, available * accuracy))
            # Rounding a plant-only order cannot create a grazer charge with no donor.
            ground_plants = (
                harvest
                if not accessible_prey
                else min(harvest, harvest * accessible_plants / accessible)
            )
            shelled_prey = harvest - ground_plants
            self.harvested += harvest
            self.working_batches += 1
            self._profitable = intake_yield * harvest > self._batch_cost
            if self._profitable:
                if self._taught and self._old_aperture == self._aperture:
                    self.reproductions += 1
                else:
                    self.demonstrations += 1
                self._old_aperture = self._aperture
            else:
                self._aperture = 0.5 * (self._aperture + best)
        else:
            self._profitable = False
        self.last_plant_meal = ground_plants
        self.last_prey_meal = shelled_prey
        self._requested = min(
            max(0, demand / intake_yield - ground_plants - shelled_prey),
            max(0, accessible - ground_plants - shelled_prey),
        )
        # A previously paid and profitable setting can be ordered again even if
        # it filled this morning's shortage: the next demand has not yet occurred.
        if self._profitable:
            self._requested = max(self._requested, min(accessible, ground_plants + shelled_prey))
        self._batch = 0
        return (ground_plants, shelled_prey)

    def order(
        self,
        site: PlanetsSettlement,
        year: int,
        founding_cohort: float,
        local_request: float | None = None,
    ) -> None:
        shop = site.industry
        if local_request is not None:
            self._requested = local_request
        if (
            site.stock <= 0
            or self._requested <= 0
            or shop.machine_output <= 0
            or (shop.design is not None and shop.design.output_ratio <= 0)
            or (site.trained_helpers <= 0)
        ):
            return
        material = 0.08
        energy = 0.18
        work = 0.12
        # Without a trained replacement a workshop has to make a small sample.
        # One complete die has a fixed material cost. Stamping more costs in proportion.
        lesson = (
            0.00014 * founding_cohort / site.stock
            if self._profitable and site.apprentices > 0
            else 0
        )
        self._taught = lesson > 0
        fixed_die = 0.0001 * founding_cohort / site.stock
        size = min(
            self._requested / site.stock,
            shop.machine_output * (6 if self._taught else 2),
        )
        size = min(
            size,
            min(
                (shop.refined_material - fixed_die) / material,
                min(
                    shop.available_power / energy,
                    (shop.available_fitting_labor - lesson) / work,
                ),
            ),
        )
        if size <= 0:
            return
        # The batch was limited by these exact inventories. Division followed by
        # multiplication can overshoot the limiting inventory by one floating-point unit.
        labor_paid = min(shop.available_fitting_labor, size * work + lesson)
        material_paid = min(shop.refined_material, size * material + fixed_die)
        power_paid = min(shop.available_power, size * energy)
        if not shop.pay_precision_work(labor_paid, material_paid, power_paid):
            return
        self._supplied = year
        self.local_batch = local_request is not None
        self._batch = size * site.stock
        self._batch_cost = labor_paid * 0.25 * site.stock
        self.paid_work += labor_paid * site.stock
        self.paid_material += material_paid * site.stock
        self.paid_power += power_paid * site.stock
        self.orders += 1


class PlanetsShipment:
    """A physical transfer of goods, recorded by both parties."""

    def __init__(self, peer: int, food: float, ore: float, sent_food: bool) -> None:
        self.peer = 0
        self.food = 0.0
        self.ore = 0.0
        self.sent_food = False
        self.peer = peer
        self.food = food
        self.ore = ore
        self.sent_food = sent_food


class PlanetsElectricalLedger:
    """Materials committed, consumed or purchased by electrical work."""

    def __init__(self) -> None:
        self.generator_conductor_mass = 0.0
        self.contact_conductor_mass = 0.0
        self.circuit_conductor_mass = 0.0
        self.rack_conductor_mass = 0.0
        self.insulation_mass = 0.0
        self.insulation_work = 0.0
        self.conductor_bought = 0.0
        self.conductor_sold = 0.0
        self.insulator_bought = 0.0
        self.insulator_sold = 0.0
        self.food_paid = 0.0
        self.food_received = 0.0
        self.freight_used = 0.0
        self.unfilled_conductor = 0.0
        self.unfilled_insulator = 0.0
        self.pending_contact_order = 0.0
        self.last_contact_order = 0.0
        self.first_generator_year = -1
        self.first_generator_depth_km = 0.0
        self.generator_orders_missing_conductor = 0
        self.generator_orders_missing_insulation = 0


class ElectricalPart(IntEnum):
    GENERATOR = 0
    CONTACT = 1
    CIRCUIT = 2
    EXPORT_RACK = 3
    SEAL_REPAIR = 4


def _covers_order(held: float, required: float) -> bool:
    # Per-capita conversion and reserving stock can round a full order a few bits short.
    return held >= required or (held > 0 and required - held <= required * (8 * math.ulp(1.0)))


class PlanetsRegionalPort:
    """Installed equipment, paid operators and the last working exchange of signals."""

    def __init__(self) -> None:
        self.supplier = -1
        self.repair_peer = -1
        self.lesson_from = -1
        self.first_terminal_year: int | None = None
        self.first_operator_year: int | None = None
        self.supplier_fit_year = 0
        self.supplier_fit_error = 0.0
        self.supplier_tolerance = 0.0
        self.commissioned_mass = 0.0
        self.mounted = 0.0
        self.frames = 0.0
        self.contacts = 0.0
        self.technicians = 0.0
        self.students = 0.0
        self.fitting_time = 0.0
        self.paid_power = 0.0
        self.freight = 0.0
        self.shipped = 0.0
        self.received = 0.0
        self.repaired = 0.0
        self.supplied_contacts = 0.0
        self.contacts_made = 0.0
        self.contacts_exported = 0.0
        self.local_output = 0.0
        self.population = 0.0
        self.generation = 0.0

    @property
    def installed(self) -> bool:
        return self.mounted >= 0.00035 and self.lesson_from >= 0

    def clear_contact_receipts(self) -> None:
        self.contacts_made = self.contacts_exported = self.supplied_contacts = 0.0

    @property
    def operating(self) -> bool:
        return self.paid_power > 0 and self.shipped > 0 and (self.received > 0)

    def snapshot(self) -> PlanetsRegionalPort:
        return copy.copy(self)
