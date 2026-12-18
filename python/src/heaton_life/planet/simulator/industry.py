"""Settlement production, local industry, trade, and live communication links."""

from __future__ import annotations

import math
from collections.abc import Sequence
from contextlib import contextmanager

from heaton_life.core import detmath

from .adjustments import InterventionUnavailable
from .crafts import (
    ElectricalPart,
    PlanetsElectricalLedger,
    PlanetsFoodPress,
    PlanetsMachineDesign,
    PlanetsMetalworking,
    PlanetsPrecisionDesign,
    PlanetsRecordkeeping,
    PlanetsRegionalPort,
    PlanetsShipment,
    PlanetsWorkshopCrew,
    PlanetsWorkshopMaintenance,
    PlanetsWorkshopSchool,
    _covers_order,
)
from .distant_food import _RELIEF_TARGET
from .network_service import ServiceBudget
from .seaway import local_destination

__all__ = ["PlanetsFoodPress", "PlanetsIndustry", "PlanetsShipment", "PlanetsWorkshopCrew"]


def _int32(value: int) -> int:
    return (value + (1 << 31)) % (1 << 32) - (1 << 31)


class PlanetsIndustry:
    """The settlement workshop. Stocks, labor and power are measured per unit of local population."""

    last_packet_peer: int
    _minimum_shipment = 1e-08
    _terminal_power = 0.00014 + 0.00016

    def move_with_crust(self, destination, old_region, new_region, neighbors):
        self._region = new_region
        peer = self.last_packet_peer
        if neighbors is not None:
            self.last_packet_peer = local_destination(peer, new_region, destination, neighbors)
        elif old_region != new_region or (peer >= 0 and destination[peer] != peer):
            self.last_packet_peer = -1
        if self._records is not None:
            self._records.move_with_crust(destination)
        if self.regional_port is not None:
            port = self.regional_port
            port.repair_peer = self.last_packet_peer if port.operating else -1
            if port.supplier >= 0:
                port.supplier = int(destination[port.supplier])
            if port.lesson_from >= 0:
                port.lesson_from = int(destination[port.lesson_from])

    def __init__(self) -> None:
        self._metalworking: PlanetsMetalworking | None = None
        self._ore = 0.0
        self._food = 0.0
        self._instrument = 0.0
        self._generator = 0.0
        self._machine = 0.0
        self._circuits = 0.0
        self._computer = 0.0
        self._freight = 0.0
        self._labor = 0.0
        self._electricity = 0.0
        self._site_population = 0.0
        self._grid_parts = 0.0
        self._market_price = 0.0
        self._measured_resistance = 0.0
        self._ore_for_sale = 0.0
        self._food_for_sale = 0.0
        self._measured_before = False
        self._alternate_load = False
        self._confirmed_predictions = 0
        self._ledger = 0
        self._region = 0
        self._previous_trade = 0.0
        self._shipments: list[PlanetsShipment] | None = None
        self._records: PlanetsRecordkeeping | None = None
        self._school: PlanetsWorkshopSchool | None = None
        self._material_grade = 0.0
        self._message_shift_year: int | None = None
        self._needs_crew = False
        self._last_production_year: int | None = None
        self._previous_production_year: int | None = None
        self._last_exchange_year: int | None = None
        self._service_budget: ServiceBudget | None = None
        self.cohort_biomass = 0.0
        self.learned_inquiry_share = 0.0
        self.apprentice_rations_paid = 0.0
        self._design: PlanetsMachineDesign | None = None
        self._maintenance: PlanetsWorkshopMaintenance | None = None
        self._precision: PlanetsPrecisionDesign | None = None
        self.surface_collector = 0.0
        self.solar_input_gain = 0.0
        self.level = 0
        self.service_interruptions = 0
        self.grid_repair_work = 0.0
        self.pre_storm_level: int | None = None
        self.pre_storm_industry_level = 0
        self._last_grid_repair_year = -1
        self.trade_received = 0.0
        self.trade_sent = 0.0
        self.recorded_trades = 0
        self.public_works = 0.0
        self.experiments = 0
        self.research_labor = 0.0
        self.test_load = 0.0
        self.predicted_output = 0.0
        self.measured_output = 0.0
        self.experiment_error = 0.0
        self.machine_output = 0.0
        self.power_generated = 0.0
        self.power_consumed = 0.0
        self.refined_material = 0.0
        self.electronic_readings = 0
        self.computer_operations = 0
        self.packets_sent = 0
        self.packets_received = 0
        self.last_packet_peer = -1
        self.last_packet_value = 0
        self.sent_packet_value = 0
        self._electrical_materials: PlanetsElectricalLedger | None = None
        self._spare_racks = 0.0
        self._requested_racks = 0.0
        self._demonstrated_computer = False
        self._last_port_fit = 0
        self._last_port_error = 0.0
        self._last_port_tolerance = 0.0
        self.regional_port: PlanetsRegionalPort | None = None

    @property
    def metalworking(self) -> PlanetsMetalworking | None:
        return self._metalworking

    @property
    def school(self) -> PlanetsWorkshopSchool | None:
        return self._school

    @property
    def population(self) -> float:
        return self._site_population

    @property
    def fixed_rig_share(self) -> float:
        return (
            self.cohort_biomass / self._site_population
            if self.cohort_biomass > 0 and self._site_population > 0
            else 1
        )

    @property
    def precision(self) -> PlanetsPrecisionDesign | None:
        return self._precision

    @property
    def maintenance(self) -> PlanetsWorkshopMaintenance | None:
        return self._maintenance

    @property
    def design(self) -> PlanetsMachineDesign | None:
        return self._design

    @property
    def records(self) -> PlanetsRecordkeeping | None:
        return self._records

    @property
    def physical_trades(self) -> int:
        return self._records.physical_trades if self._records is not None else 0

    @property
    def confirmed_predictions(self) -> int:
        return self._confirmed_predictions

    @property
    def food_inventory(self) -> float:
        return self._food

    def gift_inventory(self, kind: str) -> float:
        if kind == "gift_ore":
            return self._ore
        if kind == "gift_spare_parts":
            return self._maintenance.spare_parts if self._maintenance else 0.0
        raise ValueError("Unknown settlement gift")

    def accept_gift(self, kind: str, quantity: float) -> tuple[float, float]:
        before = self.gift_inventory(kind)
        after = min(1.0, before + quantity)
        if after <= before:
            raise InterventionUnavailable(
                "The settlement already has a full store of this resource"
            )
        if kind == "gift_ore":
            self._service_budget = None
            self._ore = after
        else:
            if self._maintenance is None:
                self._maintenance = PlanetsWorkshopMaintenance()
            self._maintenance.spare_parts = after
        return before, after

    @property
    def ore_inventory(self) -> float:
        return self._ore

    @property
    def local_production_level(self) -> int:
        if not self.operating_accounts and self.experiments == 0:
            return 3
        if self.public_works < 0.012:
            return 4
        if self.experiments == 0 or self._confirmed_predictions < 2:
            return 5
        if self.machine_output <= 0.0001 or self._design is None or self._design.output_ratio == 0:
            return 6
        if self.electronic_readings == 0:
            return 7
        return (
            9
            if self.computer_operations > 0
            and self.packets_received > 0
            and (self.packets_sent > 0)
            else 8
        )

    @property
    def available_shop_ore(self) -> float:
        return max(0, self._ore - self._ore_for_sale)

    @property
    def available_power(self) -> float:
        return self._electricity

    @property
    def available_fitting_labor(self) -> float:
        return min(self._labor, 4 * max(0, self._food - self._food_for_sale))

    @property
    def electrical_materials(self) -> PlanetsElectricalLedger | None:
        return self._electrical_materials

    @property
    def unfilled_conductor_order(self) -> float:
        return (
            self._electrical_materials.unfilled_conductor
            if self._electrical_materials is not None
            else 0
        )

    @property
    def unfilled_insulator_order(self) -> float:
        return (
            self._electrical_materials.unfilled_insulator
            if self._electrical_materials is not None
            else 0
        )

    @property
    def _sleeve_per_unit(self) -> float:
        depth = self._metalworking.water_depth_km if self._metalworking is not None else 0
        # Deeper joints need a thicker pressure sleeve. The minimum sleeve keeps
        # liquid out even in shallow water. Dry equipment needs no immersion sleeve.
        return 0.04 + 0.08 * depth / (0.1 + depth) if depth > 0 else 0

    @property
    def has_port_stock(self) -> bool:
        return (
            self._last_port_fit > 0
            and self._maintenance is not None
            and (self._maintenance.specialists > 0)
        )

    @property
    def port_operating(self) -> bool:
        return self.regional_port is not None and self.regional_port.operating

    def district_service_peer(self, year: int) -> int:
        # A recent repair route is separate from the current shift's packet evidence.
        if self.port_operating:
            return self.last_packet_peer
        last = self._last_exchange_year
        port = self.regional_port
        if port is not None and port.installed and last is not None and 0 < year - last <= 4:
            return port.repair_peer
        return -1

    @property
    def district_retry_due(self) -> bool:
        shift = self._message_shift_year
        return shift is not None and self.district_service_peer(shift + 1) >= 0

    def configure_metalworking(self, depth_km: float) -> PlanetsMetalworking:
        if self._metalworking is None:
            self._metalworking = PlanetsMetalworking()
        self._metalworking.water_depth_km = depth_km
        return self._metalworking

    @staticmethod
    def quote_shore_materials(dry: PlanetsIndustry, wet: PlanetsIndustry, year: int) -> None:
        shop = dry._metalworking
        if (
            shop is None
            or shop.water_depth_km > 0
            or wet._metalworking is None
            or (wet._metalworking.water_depth_km <= 0)
            or (dry._site_population <= 0)
            or (wet._site_population <= 0)
        ):
            return
        freight = 0.5 * min(
            dry._freight * dry._site_population, wet._freight * wet._site_population
        )
        budget = min(
            freight,
            min(
                max(0, wet._food - wet._food_for_sale) * wet._site_population,
                max(0, 1 - dry._food) * dry._site_population,
            ),
        )
        if budget <= 0:
            return
        if shop.requested_year != year:
            shop.quoted_metal = 0
            shop.quoted_insulation = shop.quoted_metal
        shop.requested_year = year
        sleeve = min(budget, wet.unfilled_insulator_order)
        shop.quoted_insulation = max(shop.quoted_insulation, sleeve)
        shop.quoted_metal = max(
            shop.quoted_metal, min(budget - sleeve, wet.unfilled_conductor_order)
        )

    def previous_round(self, year: int) -> int:
        """Year of the previous workshop, independent of network service checks."""
        if self._previous_production_year is None:
            return year - 1_000_000
        return self._previous_production_year

    def work_minerals(
        self,
        year: int,
        oxidant: float,
        exposed_dry_ground: bool,
        plant_growth_available: float,
        native_metal_in_ground: float,
        shore_region: int = -1,
        shore_origin: int = -1,
    ) -> tuple[float, float]:
        shop = self._metalworking
        if shop is None or self._site_population <= 0:
            return (0, native_metal_in_ground)
        if shop.shore_region != shore_region or shop.shore_origin != shore_origin:
            # A kiln and its fuel stay with the dry patch that supported them.
            shop.hearth_capacity = shop.green_fuel = shop.seasoned_fuel = 0.0
            shop.shore_region, shop.shore_origin = shore_region, shore_origin
        elapsed = (
            max(2, (year - shop.last_work_year) // 1_000_000)
            if shop.last_work_year is not None and shop.last_work_year != self.previous_round(year)
            else 1
        )
        shop.last_work_year = year
        shop.hearth_capacity *= detmath.pow(0.96, elapsed)
        shop.seasoned_fuel *= detmath.pow(0.9, elapsed)
        if exposed_dry_ground and elapsed == 1:
            shop.seasoned_fuel += 0.65 * shop.green_fuel
        shop.green_fuel = 0
        if (
            self.physical_trades == 0
            and self._previous_trade <= 0
            and self._confirmed_predictions < 2
        ):
            return (0, native_metal_in_ground)
        # Reclaim worn parts after the shift, before ordering new metal.
        if shop.scrap_metal > 0:
            scrap = min(
                shop.scrap_metal, 0.25 * self.available_fitting_labor / 0.8 * self._site_population
            )
            if scrap > 0 and self.pay_design_work(0.8 * scrap / self._site_population, 0):
                recovered = 0.5 * scrap
                shop.scrap_metal -= scrap
                shop.recycled_metal += recovered
                shop.conductor_mass += recovered
                if self._electrical_materials is not None:
                    self._electrical_materials.unfilled_conductor = max(
                        0, self.unfilled_conductor_order - recovered
                    )

        # A funded workshop can prospect ahead of a tested generator design.
        # Grow inventory for real unfilled installations, wear on existing plant
        # and recent customers with both payment and transport. An idle farming
        # community has no reason to divert its food or crew into electrical supplies.
        recent = shop.requested_year == self.previous_round(year)
        metal_target = (
            shop.conductor_mass
            + self.unfilled_conductor_order
            + (shop.quoted_metal if recent else 0)
        )
        insulator_target = (
            shop.insulator_mass
            + self.unfilled_insulator_order
            + (shop.quoted_insulation if recent else 0)
        )
        if self._confirmed_predictions >= 2 and self._school is not None:
            metal_target = max(
                metal_target, (0.002 + 0.036 * self._generator) * self._site_population
            )
            if shop.water_depth_km > 0:
                insulator_target = max(
                    insulator_target, 0.02 * self._generator * self._site_population
                )
        # A trading workshop replenishes inputs against its actual turnover. Hold up to
        # two recent freight loads of durable working metal and one of fired ceramic.
        # Food, crew, ore and fuel are still paid when it makes each batch.
        turnover = min(self._previous_trade, 0.03) * self._site_population
        metal_target = max(metal_target, 2 * turnover)
        insulator_target = max(insulator_target, turnover)
        wanted_metal = max(0, metal_target - shop.conductor_mass)
        native_yield = 0.1
        selected = min(
            min(native_metal_in_ground, wanted_metal) / native_yield,
            min(0.3 * self.available_shop_ore, 0.25 * self.available_fitting_labor / 0.8)
            * self._site_population,
        )
        if selected > 0 and self.pay_design_work(
            0.8 * selected / self._site_population, selected / self._site_population
        ):
            copper = min(native_metal_in_ground, selected * native_yield)
            native_metal_in_ground -= copper
            shop.conductor_mass += copper
            shop.native_metal_recovered += copper
            if shop.first_cold_worked_year is None:
                shop.first_cold_worked_year = year
            wanted_metal = max(0, wanted_metal - copper)
            if shore_region >= 0 and self._electrical_materials is not None:
                self._electrical_materials.unfilled_conductor = max(
                    0, self.unfilled_conductor_order - copper
                )
        # An open hearth requires air and dry ground on both sides of the
        # climate interval. A rich mineral deposit or a hot ocean cannot light it.
        outpost = shore_region >= 0
        if not exposed_dry_ground or (shop.water_depth_km > 0 and not outpost) or oxidant <= 0.15:
            return (0, native_metal_in_ground)
        air = min(1, (oxidant - 0.15) / 0.45)
        ore_to_copper = 0.16
        clay_to_sleeve = 0.4
        # Only ship outstanding orders after local recovery. Land workshops
        # can also fill stock and standing trade orders.
        wanted_ceramic = (
            self.unfilled_insulator_order
            if outpost
            else max(0, insulator_target - shop.insulator_mass)
        )
        metal_batch = (self.unfilled_conductor_order if outpost else wanted_metal) / ore_to_copper
        ceramic_batch = wanted_ceramic / clay_to_sleeve
        wanted_batch = metal_batch + ceramic_batch
        if wanted_batch <= 0:
            return (0, native_metal_in_ground)
        opening_hearth = shop.hearth_capacity
        lining = min(
            max(0, min(wanted_batch, 0.035 * self._site_population) - opening_hearth),
            self._site_population
            * min(
                0.18 * self.available_fitting_labor / 1.2,
                0.22 * self.available_shop_ore,
            ),
        )
        if outpost:
            lining = min(lining, self._freight * self._site_population)
        if lining > 0 and self.pay_design_work(
            1.2 * lining / self._site_population, lining / self._site_population
        ):
            shop.hearth_capacity += lining
            if outpost:
                self._freight = max(0, self._freight - lining / self._site_population)
                shop.shore_freight_used += lining
        # Dried carbonaceous fuel supplies both heat and the reducing material.
        # Raw ore and clay enter separate batches. Opening fuel and previously
        # built kiln capacity bound output even when this shift builds more.
        fuel_per_batch = 2.5 / air
        ignition_fuel = 0.12 * opening_hearth / air
        hot_fuel = max(0, shop.seasoned_fuel - ignition_fuel)
        charge = min(wanted_batch, min(opening_hearth, hot_fuel / fuel_per_batch))
        charge = min(
            charge,
            self._site_population
            * min(0.5 * self.available_shop_ore, 0.4 * self.available_fitting_labor / 0.65),
        )
        # At a shoreline furnace, ship clay first. Outbound ore and the
        # returning metal then share what remains of the same freight budget.
        if outpost:
            capacity = self._freight * self._site_population
            clay = min(charge, ceramic_batch, capacity / (1 + clay_to_sleeve))
            remaining = max(0, capacity - (1 + clay_to_sleeve) * clay)
            ore_charge = min(charge - clay, metal_batch, remaining / (1 + ore_to_copper))
            charge = clay + ore_charge
        else:
            ore_charge = charge * (metal_batch / wanted_batch)
            clay = charge - ore_charge
        if charge > 0 and self.pay_design_work(
            0.65 * charge / self._site_population, charge / self._site_population
        ):
            fuel = min(shop.seasoned_fuel, ignition_fuel + charge * fuel_per_batch)
            shop.seasoned_fuel -= fuel
            shop.fuel_burned += fuel
            copper = ore_to_copper * ore_charge
            ceramic = clay_to_sleeve * clay
            shop.smelted_metal += copper
            shop.conductor_mass += copper
            shop.fired_ceramic += ceramic
            shop.insulator_mass += ceramic
            if outpost:
                haul = (1 + clay_to_sleeve) * clay + (1 + ore_to_copper) * ore_charge
                self._freight = max(0, self._freight - haul / self._site_population)
                shop.shore_freight_used += haul
                assert self._electrical_materials is not None
                self._electrical_materials.unfilled_conductor = max(
                    0, self.unfilled_conductor_order - copper
                )
                self._electrical_materials.unfilled_insulator = max(
                    0, self.unfilled_insulator_order - ceramic
                )
            if shop.first_firing_year is None:
                shop.first_firing_year = year
            if copper > 0 and shop.first_smelt_year is None:
                shop.first_smelt_year = year
        planned_fuel = 0.12 * shop.hearth_capacity / air + fuel_per_batch * min(
            shop.hearth_capacity, wanted_batch
        )
        gather = min(
            max(0, (planned_fuel - shop.seasoned_fuel) / 0.65),
            min(
                plant_growth_available,
                0.25 * self.available_fitting_labor * self._site_population / 0.4,
            ),
        )
        if gather <= 0 or not self.pay_design_work(0.4 * gather / self._site_population, 0):
            return (0, native_metal_in_ground)
        shop.green_fuel = gather
        shop.fuel_gathered += gather
        return (gather, native_metal_in_ground)

    def pay_school_cargo(self, mass: float, edges: int, reserved: float) -> bool:
        if self._site_population <= 0 or mass <= 0 or edges < 1:
            return False
        units = mass / self._site_population
        haul = units * edges
        held = reserved if self.packets_received == 0 else 0.0
        if self._freight - held < haul or not self.pay_design_work(2 * haul, units):
            return False
        self._freight -= haul
        return True

    def pay_apprentice_rations(self, wanted_mass: float, maintenance_per_mass: float) -> float:
        # Stocks in the industrial ledger are in local maintenance rations.
        # Reserved export cargo belongs to the buyer and cannot fund this job.
        if self._site_population <= 0 or maintenance_per_mass <= 0 or wanted_mass <= 0:
            return 0
        ration = maintenance_per_mass * self._site_population
        payment = min(wanted_mass, max(0, self._food - self._food_for_sale) * ration)
        self._food -= payment / ration
        self.apprentice_rations_paid += payment
        return payment

    @property
    def operating_accounts(self) -> bool:
        return (self.recorded_trades > 0 and self.trade_received > 0 and self.trade_sent > 0) or (
            self._records is not None and self._records.operating_granary
        )

    def stock_granary(
        self, crew: PlanetsWorkshopCrew, ration: float, cargo: float, issued: float
    ) -> None:
        """Train a successor and seal a measured lot for the next workshop payroll."""
        if (
            self._records is None
            or self._records.stored_rations > 0
            or (self._previous_trade > 0 and self._records.has_readers)
            or self._machine > 0.0001
            or self.regional_port is not None
            or ration <= 0
            or self.grid_repair_work > 0
            or not crew.has_tools
            or crew.learning <= 0
            or crew.manipulation <= 0
            or min(crew.apprentices, crew.helpers - crew.apprentices) < 0.001
        ):
            return
        lot = min(0.25 * self._freight, 0.5 * cargo)
        if lot < 0.0005:
            return
        work = 0.5 * lot + 0.003 / crew.learning
        if self._food - self._food_for_sale < lot + 0.25 * work:
            return
        if self.pay_design_work(work, 0.1 * lot):
            self._food -= lot
            self._freight -= lot
            self._records.record_granary(lot * ration, issued)

    def shipments(self) -> Sequence[PlanetsShipment]:
        return () if self._shipments is None else self._shipments[0 : self.recorded_trades]

    def produce(
        self,
        work: float,
        food_surplus: float,
        mineral_access: float,
        power_potential: float,
        region: int = 0,
        population: float = 1,
        year: int = -1,
        history_seed: int = 0,
        species_id: int = 0,
        crew: PlanetsWorkshopCrew | None = None,
        surface_input: float = 0,
        depth_km: float = 0,
        material_grade: float | None = None,
    ) -> None:
        if crew is None:
            crew = PlanetsWorkshopCrew(0, 0, 0, 0, 0, False)
            crew.sequence_capacity = 0
        last = self._last_production_year
        self._previous_production_year = (
            last if last is not None and last >= year - 1_000_000 else None
        )
        self._last_production_year = year
        # Preserve the preceding shift's actual mill use and absolute electrical load.
        last_mill = self.machine_output
        # Each shipped terminal carries and pays for its own generation.
        previous_load = (
            max(
                0,
                self.power_consumed
                - (self.regional_port.paid_power if self.regional_port is not None else 0),
            )
            * self._site_population
        )
        operated_ledger = self.operating_accounts
        self._previous_trade = self.trade_received
        previous_order = self.last_packet_value
        self._new_interval()
        self._message_shift_year = year if year >= 0 else None
        self._region = region
        work = PlanetsIndustry._unit(work)
        mineral = PlanetsIndustry._unit(mineral_access)
        self._material_grade = PlanetsIndustry._unit(
            material_grade if material_grade is not None else mineral
        )
        flow = PlanetsIndustry._unit(power_potential)
        # Preserving total inventory across a sudden change in population avoids multiplying
        # capital and cargo when measurements switch back to per-capita units.
        if population <= 0:
            self.idle()
            return
        if self._site_population > 0 and self._site_population != population:
            self._rescale(self._site_population / population)
        self._site_population = population
        if self._design is not None:
            self._design.begin(year)
        if self._precision is not None:
            self._precision.begin(year)
        established_works = self.public_works >= 0.012
        self._wear()
        if self._maintenance is not None:
            self._maintenance.begin(
                self._machine,
                self._design.built_ratio if self._design is not None else 1,
            )
        self._food = min(1, self._food + PlanetsIndustry._unit(food_surplus))
        # Crews divide paid labor among extraction, transport, and workshops.
        self._ore = min(1, self._ore + 0.24 * work * mineral)
        # A port sets aside cargo before its own workshops consume materials.
        self._ore_for_sale = 0.25 * self._ore
        self._food_for_sale = 0.25 * self._food
        self._freight = min(0.15 * work, self._food_for_sale + self._ore_for_sale)
        self._labor = 0.61 * work
        if self.grid_repair_work > 0:
            repair = min(
                self.grid_repair_work, self.available_fitting_labor, 4 * self.available_shop_ore
            )
            if repair > 0 and self.pay_design_work(repair, 0.25 * repair):
                self.grid_repair_work -= repair
                if self.grid_repair_work <= 1e-12:
                    self.grid_repair_work = 0.0
            if self.grid_repair_work > 0:
                if self._records is not None:
                    self._records.idle()
                return
        # Every port needs meals and material. A previous computer message adjusts procurement
        # modestly toward its partner's requested stock. Relative local scarcity sets the rate.
        order_adjustment = (
            1 if previous_order == 0 else 0.9 + 0.2 * ((previous_order & 1023) / 1023.0)
        )
        self._market_price = (self._food + 0.02) / (self._ore + 0.02) * order_adjustment
        if self._records is None:
            self._records = PlanetsRecordkeeping(history_seed, species_id, region)
        self._records.begin(year, self._food, self._ore)
        if self._needs_crew:
            if established_works and (
                not crew.has_tools
                or crew.learning <= 0
                or crew.manipulation <= 0
                or not self.pay_design_work(0.003 / crew.learning, 0.0003)
            ):
                return
            self._needs_crew = False
        # Accounting organizes the first works. A staffed town can then
        # maintain its facilities and pay for experiments from local stores.
        if work <= 0 or self._food <= 0 or not (operated_ledger or established_works):
            return
        construction = self._build(0.13 * work, min(0.5, 0.04 + 4 * self._previous_trade))
        self.public_works = min(1, self.public_works + construction)
        if (
            not established_works
            or self.public_works < 0.012
            or not crew.has_tools
            or crew.learning <= 0
            or crew.manipulation <= 0
        ):
            return
        surface = PlanetsIndustry._unit(surface_input)
        # Mooring on a sunlit surface removes the depth penalty only on power actually
        # collected by installed equipment. Both cable and anchor cost increase with depth.
        if depth_km > 0 and surface > flow:
            headroom = surface - flow
            self.solar_input_gain = headroom * PlanetsIndustry._unit(self.surface_collector / 0.012)
            flow += self.solar_input_gain
            if self.surface_collector < 0.012 and headroom > 0.08:
                self.surface_collector += self._build(
                    min(0.05 * work, 0.012 - self.surface_collector),
                    0.4 * (1 + depth_km / 0.05),
                )
        self._instrument = min(1, self._instrument + self._build(0.08 * work, 0.25))
        if self._instrument < 0.004 or flow <= 0:
            return
        investment = 0.04 * self._labor
        if investment <= 0 or not self.pay_design_work(investment, 0.0001):
            return
        self.research_labor = investment
        # Change the test load; predict the output at the new setting before reading the gauge.
        # An independently reproduced load curve lets operators select a useful converter load.
        probe = 0.7 if self._alternate_load else 0.35
        self._alternate_load = not self._alternate_load
        resistance = 0.4 + 0.43 * mineral
        available = flow * (0.4 + 0.6 * min(1, self.public_works / 0.08))
        self.test_load = probe
        self.measured_output = available * probe * (1 - resistance * probe)
        reading = self.measured_output
        if self._measured_before:
            self.predicted_output = available * probe * (1 - self._measured_resistance * probe)
            estimate = self.predicted_output
            self.experiment_error = abs(estimate - reading) / max(1e-06, reading)
            self._confirmed_predictions = (
                min(2, self._confirmed_predictions + 1) if self.experiment_error <= 0.1 else 0
            )
        self._measured_resistance = (1 - reading / (available * probe)) / probe
        self._measured_before = True
        self.experiments = 1
        if self._confirmed_predictions < 2:
            return
        if self._school is None:
            self._school = PlanetsWorkshopSchool()
        # An unfamiliar material experiment occupies actual people trained in
        # collecting observations, predicting a result and checking their error.
        inquiry_shift = (
            0.0015 * (1 + self.fixed_rig_share) / crew.learning if crew.learning > 0 else math.inf
        )
        assay_grade = self._material_grade
        shortage = inquiry_shift - self.learned_inquiry_share
        graduates = self._school.train_researchers(self, crew, year, shortage)
        if self._school.has_open_inquiry(assay_grade) and (
            graduates + 1e-15 < shortage or not self.pay_design_work(inquiry_shift, 0.0001)
        ):
            return
        if not self._school.practice(self, crew, year, assay_grade):
            return
        if self._design is None:
            # Older snapshots may contain mills commissioned without a provable design.
            # Successors must physically recommission their own milling capacity.
            self._machine = 0
            self._maintenance = None
            self._design = PlanetsMachineDesign()
            self._design.begin(year)
        # A larger drive coupling is needed to handle harder local mill feed. Each
        # installation has to position a whole coupling even when operators are tiny.
        coupling_load = 0.58 + 0.28 * mineral
        if not self._design.practice(self, crew, coupling_load):
            return
        # Equipment commissioned from this interval's production enters service on the next
        # production cycle. An unfinished machine cannot fabricate its own prerequisites.
        installed_generator = self._service_generator(self._generator)
        operating_load = min(1, 0.5 / self._measured_resistance)
        self.power_generated = (
            installed_generator * available * operating_load * (1 - resistance * operating_load)
        )
        self._electricity = self.power_generated
        order = 0.11 * work
        power_per_unit = available * operating_load * (1 - resistance * operating_load)
        optional = 0.0
        # Last shift's real mill and full delivered load specify the capacity to
        # protect, including the next ordinary interval of wear. New capacity never
        # supplies this shift. Current wet capacity counts only after paid seal service.
        if (
            last_mill > 0.0001
            and previous_load > 0
            and (power_per_unit > 0)
            and (installed_generator > 0)
        ):
            needed = previous_load / (self._site_population * power_per_unit * 0.88)
            optional = max(0, order - max(0, needed - installed_generator))
        self._generator = min(1, self._generator + self._build_generator(order - optional, year))
        self._run_mill(work, year, mineral, crew, operating_load, coupling_load, self._design)
        if optional > 0:
            self._generator = min(1, self._generator + self._build_generator(optional, year))

    @property
    def has_mill_power(self) -> bool:
        return self.power_generated > 5e-05

    def _run_mill(
        self,
        work: float,
        year: int,
        mineral: float,
        crew: PlanetsWorkshopCrew,
        operating_load: float,
        coupling_load: float,
        design: PlanetsMachineDesign,
    ) -> None:
        if not self.has_mill_power:
            return
        installed_machine = self._machine if design.has_opening_installation else 0
        operating_rig = design.built_ratio
        if self._maintenance is None:
            self._maintenance = PlanetsWorkshopMaintenance()
            self._maintenance.begin(installed_machine, operating_rig)
        self._machine = min(
            1, self._machine + design.assemble(self, crew, coupling_load, 0.08 * work)
        )
        serviced_machine = self._maintenance.service_mill(
            self, crew, operating_rig, installed_machine, self._computer, work
        )
        # The mill makes structural feedstock. Conductive metal is recovered separately.
        milled = min(
            min(serviced_machine, self._labor * 0.4),
            min(max(0, self._ore - self._ore_for_sale), 0.55 * self._electricity / 0.32),
        )
        self._ore -= milled
        self._labor -= milled
        self.spend_power(milled * 0.32)
        self.machine_output = milled
        if milled > 0:
            design.record_output()
        self.refined_material = min(1, self.refined_material + 0.78 * milled)
        if self.machine_output <= 0.0001 or design.output_ratio == 0:
            return
        # Precision fabrication draws from the finished material pool as well as the generator.
        if self._precision is None:
            self._precision = PlanetsPrecisionDesign()
            self._precision.begin(year)
        reference = 0.42 + 0.15 * mineral
        # The control contact has to fit the load regulator. As more instrumentation
        # is fitted, its working travel changes. Raw stock contracts during finishing.
        target = (
            reference
            + 0.1
            + 0.14 * operating_load
            + 0.04 * self._circuits / (0.01 + self._circuits)
        )
        repair_demand = 6e-05 + 0.04 * self._circuits
        additional_orders = self._quote_precision_contacts(
            crew, self._maintenance.specialists, repair_demand, work
        )
        self._precision.operate(
            self,
            crew,
            reference,
            target,
            0.965 + 0.03 * mineral,
            repair_demand,
            self._maintenance.specialists,
            additional_orders,
        )
        if self._metalworking is not None:
            self._metalworking.regulator_metal = (
                0.15 * min(repair_demand, self._precision.parts_accepted) * self._site_population
            )
        if self._precision.parts_accepted < self._precision.parts_required:
            return
        # Meter the running line before spending power on expansion. The port
        # still needs a partner, paid freight and parts to use its reserved power.
        self._run_installed_electronics()
        reserved = (
            self._maintenance.network_power_required
            if self.computer_operations > 0
            and self._electricity >= self._maintenance.network_power_required
            else 0.0
        )
        self._electricity -= reserved
        self._expand_electronics(work)
        self._electricity += reserved

    def _run_installed_electronics(self) -> None:
        if self._circuits < 0.00035 or self._electricity < 4e-05:
            return
        self.spend_power(4e-05)
        self.electronic_readings = 1
        sensor = round(
            1023 * PlanetsIndustry._unit(self.machine_output / (0.04 + self.machine_output))
        )
        if self._computer < 0.00035 or self._electricity < 0.0001:
            return
        self.spend_power(0.0001)
        # The computer converts an electronic meter reading, reconciles physical stocks and
        # the ledger, and forms a procurement packet a neighboring port can actually receive.
        shortage = round(1023 * (1 - PlanetsIndustry._unit(self._ore / (0.04 + self._ore))))
        self.sent_packet_value = sensor + 1 << 20 | (self._ledger & 1023) << 10 | shortage
        self.computer_operations = 3

    def _expand_electronics(self, work: float) -> None:
        assert self._precision is not None
        self._make_ordered_equipment()
        # A circuit consumes a fitted contact and pays for its separate conductive traces.
        circuit_order = min(
            1 - self._circuits,
            min(work * 0.018, 12 * self._precision.unallocated_contacts),
        )
        new_circuits = self._fabricate_circuits(circuit_order)
        self._precision.assign_contacts(new_circuits / 12)
        self._circuits += new_circuits
        if self.electronic_readings == 0:
            return
        # The assembled computer retains the wiring of the circuits removed below.
        assembled = self._fabricate(
            min(1 - self._computer, min(work * 0.009, 0.25 * self._circuits)), 1.2
        )
        self._circuits -= assembled
        self._computer = min(1, self._computer + assembled)

    @staticmethod
    def quote_contact_freight(a: PlanetsIndustry, b: PlanetsIndustry) -> tuple[bool, float, float]:
        at_b = 0.0
        at_a = at_b
        if (
            not a._can_link()
            or not b._can_link()
            or a._records is None
            or not a._records.has_readers
            or b._records is None
            or not b._records.has_readers
            or (not a._records.has_tradition and (not b._records.has_tradition))
        ):
            return (False, at_a, at_b)
        assert a._maintenance is not None and b._maintenance is not None
        to_a = a._maintenance.network_parts_required * a._site_population
        to_b = b._maintenance.network_parts_required * b._site_population
        need_a = to_a / a._site_population
        send_a = to_b / a._site_population
        need_b = to_b / b._site_population
        send_b = to_a / b._site_population
        if (
            a._maintenance.supply_shortage(a, send_a, need_a, a._freight) is not None
            or b._maintenance.supply_shortage(b, send_b, need_b, b._freight) is not None
        ):
            return (False, at_a, at_b)
        at_a = send_a + need_a
        at_b = send_b + need_b
        return (True, at_a, at_b)

    @staticmethod
    def exchange(
        a: PlanetsIndustry, b: PlanetsIndustry, reserved_a: float = 0, reserved_b: float = 0
    ) -> None:
        PlanetsIndustry.exchange_cargo(a, b, 1, reserved_a, reserved_b)

    @staticmethod
    def exchange_cargo(
        a: PlanetsIndustry,
        b: PlanetsIndustry,
        haul_edges: int,
        reserved_a: float = 0,
        reserved_b: float = 0,
    ) -> None:
        # A dedicated courier can travel even if there is no profitable barter.
        year = a._last_production_year
        if (
            year is not None
            and year >= 0
            and year == b._last_production_year
            and a._region != b._region
        ):
            if b._school is not None:
                b._school.receive_sample(
                    a, b, a._region, year, a._material_grade, haul_edges, reserved_a
                )
            if a._school is not None:
                a._school.receive_sample(
                    b, a, b._region, year, b._material_grade, haul_edges, reserved_b
                )
        PlanetsIndustry._exchange_food_and_ore(a, b, haul_edges, reserved_a, reserved_b)
        # A foundry can sell wire even when both partners value ordinary ore
        # equally. Prior freight bookings and actual payment limit delivery.
        PlanetsIndustry.fill_electrical_orders(
            a,
            b,
            haul_edges,
            reserved_a if a.packets_received == 0 else 0,
            reserved_b if b.packets_received == 0 else 0,
        )

    @staticmethod
    def _exchange_food_and_ore(
        a: PlanetsIndustry,
        b: PlanetsIndustry,
        haul_edges: int,
        reserved_a: float,
        reserved_b: float,
    ) -> None:
        if (
            a is b
            or a._region == b._region
            or a._freight <= 0
            or (b._freight <= 0)
            or (a._site_population <= 0)
            or (b._site_population <= 0)
        ):
            return
        exporter = a if a._market_price > b._market_price else b
        miner = b if exporter is a else a
        advantage = 1 - miner._market_price / exporter._market_price
        if advantage <= 0.002:
            return
        # Price is food per ore. Quote between each side's own valuations, so both benefit.
        price = math.sqrt(exporter._market_price * miner._market_price)
        cargo_limit = min(
            miner._ore_for_sale * miner._site_population,
            exporter._food_for_sale * exporter._site_population / price,
        )
        # A booking expires when this port has delivered its one order for the season.
        unbooked_a = a._freight - (reserved_a if a.packets_received == 0 else 0)
        unbooked_b = b._freight - (reserved_b if b.packets_received == 0 else 0)
        freight_mass = (
            max(0, min(unbooked_a * a._site_population, unbooked_b * b._site_population))
            / haul_edges
        )
        ordinary_ore = min(cargo_limit, freight_mass * advantage / (1 + price))
        minimum = PlanetsIndustry._minimum_shipment * min(a._site_population, b._site_population)
        if ordinary_ore < minimum:
            return
        ordinary_food = price * ordinary_ore
        # A successor can requisition extra cargo from a supplier whose earlier delivery
        # is on a readable tally. The same prices, stock and paid freight bound both offers.
        # A strictly larger delivered load is required to credit the practice.
        ore_buyer = exporter._records
        food_buyer = miner._records
        assert ore_buyer is not None and food_buyer is not None
        (request_ore, ore_note, ore_gap) = ore_buyer.request(
            miner._region, False, exporter._ore, ordinary_ore, exporter._site_population
        )
        (request_food, food_note, food_gap) = food_buyer.request(
            exporter._region, True, miner._food, ordinary_food, miner._site_population
        )
        order_ore = request_ore >= request_food / price
        requested = request_ore if order_ore else request_food / price
        headroom = min(cargo_limit, freight_mass / (1 + price)) - ordinary_ore
        additional = min(requested, headroom)
        mineral_mass = ordinary_ore + (additional if additional >= minimum else 0)
        food_mass = price * mineral_mass
        if mineral_mass > ordinary_ore and food_mass > ordinary_food:
            if order_ore:
                ore_buyer.use(
                    ore_note,
                    ore_gap,
                    exporter._site_population,
                    exporter._ore,
                    ordinary_ore,
                    ordinary_food,
                    mineral_mass,
                    food_mass,
                )
            else:
                food_buyer.use(
                    food_note,
                    food_gap,
                    miner._site_population,
                    miner._food,
                    ordinary_ore,
                    ordinary_food,
                    mineral_mass,
                    food_mass,
                )
        for_exporter = mineral_mass / exporter._site_population
        from_exporter = food_mass / exporter._site_population
        from_miner = mineral_mass / miner._site_population
        for_miner = food_mass / miner._site_population
        exporter._food_for_sale = max(0, exporter._food_for_sale - from_exporter)
        miner._ore_for_sale = max(0, miner._ore_for_sale - from_miner)
        exporter._ore += for_exporter
        exporter._food = max(0, exporter._food - from_exporter)
        miner._ore = max(0, miner._ore - from_miner)
        miner._food += for_miner
        exporter._pay_freight(
            from_exporter,
            for_exporter,
            reserved_a if exporter is a else reserved_b,
            haul_edges,
        )
        miner._pay_freight(
            from_miner, for_miner, reserved_a if miner is a else reserved_b, haul_edges
        )
        established = ore_buyer.has_tradition or food_buyer.has_tradition
        repeat = False
        if not established:
            earlier = ore_buyer.earlier_delivery(miner._region, False, for_exporter)
            repeat = earlier >= 0 and earlier == food_buyer.earlier_delivery(
                exporter._region, True, for_miner
            )
        (signed_exporter, exporter._labor) = ore_buyer.observe_trade(
            miner._region, False, for_exporter, exporter._labor
        )
        (signed_miner, miner._labor) = food_buyer.observe_trade(
            exporter._region, True, for_miner, miner._labor
        )
        # Both clerks must read and sign even when a shortage order already proved the practice.
        if (
            not signed_exporter
            or not signed_miner
            or (not ore_buyer.has_readers)
            or (not food_buyer.has_readers)
        ):
            return
        if not established:
            if not repeat:
                return
            checked, exporter._labor, miner._labor = ore_buyer.reconcile(
                food_buyer, exporter._labor, miner._labor
            )
            if not checked:
                return
        exporter._log_shipment(
            from_exporter,
            for_exporter,
            PlanetsShipment(miner._region, food_mass, mineral_mass, True),
        )
        miner._log_shipment(
            from_miner,
            for_miner,
            PlanetsShipment(exporter._region, food_mass, mineral_mass, False),
        )
        # Porters carry consignments. Occupied ground between two markets
        # provides no powered cable, computers or data relay.
        if haul_edges > 1:
            return
        # The first operating bidirectional link uses physical transport works, two distinct
        # powered computers and paid transceivers. A partition immediately removes its traffic.
        if not a._can_link() or not b._can_link():
            return
        port_a = a._maintenance
        port_b = b._maintenance
        assert port_a is not None and port_b is not None
        to_a = port_a.network_parts_required * a._site_population
        to_b = port_b.network_parts_required * b._site_population
        supplied_a = port_a.can_supply(
            a, to_b / a._site_population, to_a / a._site_population, a._freight
        )
        supplied_b = port_b.can_supply(
            b, to_a / b._site_population, to_b / b._site_population, b._freight
        )
        if not supplied_a or not supplied_b:
            return
        port_a.supply(a, to_b, to_a, a._site_population)
        port_b.supply(b, to_a, to_b, b._site_population)
        a._freight = max(0, a._freight - (to_a + to_b) / a._site_population)
        b._freight = max(0, b._freight - (to_a + to_b) / b._site_population)
        a._receive(b)
        b._receive(a)

    def _pay_freight(self, sent: float, received: float, reserved: float, haul_edges: int) -> None:
        self.trade_sent += sent
        self.trade_received += received
        # The cargo was priced against unbooked capacity. Keep the booking exact
        # through the conversions from absolute mass back into per-capita work.
        held = reserved if self.packets_received == 0 else 0.0
        cost = haul_edges * (sent + received)
        self._freight = held if _covers_order(cost, self._freight - held) else self._freight - cost

    def _log_shipment(self, sent: float, received: float, shipment: PlanetsShipment) -> None:
        if self._shipments is None:
            self._shipments = []
        if len(self._shipments) == self.recorded_trades:
            self._shipments.append(shipment)
        else:
            self._shipments[self.recorded_trades] = shipment
        self.recorded_trades += 1
        self._ledger = _int32(31 * self._ledger + round(100000 * received) - round(100000 * sent))

    def _can_link(self) -> bool:
        return (
            self.computer_operations > 0
            and self.packets_received == 0
            and (self._maintenance is not None)
        )

    def _receive(self, sender: PlanetsIndustry) -> None:
        self._service_budget = None
        self._last_exchange_year = self._message_shift_year
        self.last_packet_peer = sender._region
        if self.regional_port is not None:
            self.regional_port.repair_peer = sender._region if self.port_operating else -1
        self.last_packet_value = sender.sent_packet_value
        self.packets_sent = 1
        self.packets_received = self.packets_sent

    def finish(self) -> int:
        self.level = 9 if self.port_operating else self.local_production_level
        return self.level

    def close_administration(self, year: int) -> None:
        self.clear_recovery_readings()
        self._message_shift_year = year
        self._needs_crew = self.public_works >= 0.012
        if self.regional_port is not None:
            self.regional_port.technicians = self.regional_port.students = 0.0
        self.idle()
        self._measured_before = False
        self._confirmed_predictions = 0

    def idle(self) -> None:
        if self._school is not None:
            self._school.close()
        if self._records is not None:
            self._records.idle()
        if self._design is not None:
            self._design.idle()
        if self._precision is not None:
            self._precision.begin(-1)
        self._new_interval()
        self._wear()
        if self._maintenance is not None:
            self._maintenance.begin(
                self._machine,
                self._design.built_ratio if self._design is not None else 1,
            )
        self._previous_trade = 0
        self.level = 0

    def _new_interval(self) -> None:
        self._service_budget = None
        self.pre_storm_level = None
        self.pre_storm_industry_level = 0
        if self.regional_port is not None:
            self.regional_port.clear_contact_receipts()
        self._clear_electrical_orders()
        self._food_for_sale = 0
        self._ore_for_sale = self._food_for_sale
        self._electricity = self._ore_for_sale
        self._labor = self._electricity
        self._freight = self._labor
        self.trade_sent = self._freight
        self.trade_received = self.trade_sent
        self.machine_output = 0
        self.power_consumed = self.machine_output
        self.power_generated = self.power_consumed
        self.measured_output = 0
        self.predicted_output = self.measured_output
        self.test_load = self.predicted_output
        self.experiment_error = self.test_load
        self.computer_operations = 0
        self.electronic_readings = self.computer_operations
        self.research_labor = 0.0
        self.experiments = self.electronic_readings
        self.recorded_trades = self.experiments
        self.sent_packet_value = 0
        self.last_packet_value = self.sent_packet_value
        self.packets_sent = self.last_packet_value
        self.packets_received = self.packets_sent
        self.last_packet_peer = -1

    def _wear(self) -> None:
        shop = self._metalworking
        if shop is not None:
            worn = 0.12 * self._generator + 0.16 * (self._circuits + self._computer)
            shop.scrap_metal += 0.15 * worn * self._site_population + shop.regulator_metal
            shop.regulator_metal = 0.0
        self.surface_collector *= 0.93
        self.solar_input_gain = 0
        self._spare_racks *= 0.96
        self._requested_racks *= 0.8
        self._food *= 0.65
        self._ore *= 0.82
        self.refined_material *= 0.86
        self.public_works *= 0.93
        self._instrument *= 0.86
        self._generator *= 0.88
        self._machine *= 0.9
        self._circuits *= 0.84
        self._computer *= 0.84

    def _rescale(self, scale: float) -> None:
        self.surface_collector *= scale
        self._spare_racks *= scale
        self._requested_racks *= scale
        if self._maintenance is not None:
            self._maintenance.rescale(scale)
        self._food = PlanetsIndustry._unit(self._food * scale)
        self._ore = PlanetsIndustry._unit(self._ore * scale)
        self.refined_material = PlanetsIndustry._unit(self.refined_material * scale)
        self.public_works = PlanetsIndustry._unit(self.public_works * scale)
        self._instrument = PlanetsIndustry._unit(self._instrument * scale)
        self._generator = PlanetsIndustry._unit(self._generator * scale)
        self._machine = PlanetsIndustry._unit(self._machine * scale)
        self._circuits = PlanetsIndustry._unit(self._circuits * scale)
        self._computer = PlanetsIndustry._unit(self._computer * scale)

    @staticmethod
    def provision_precision_bench() -> PlanetsIndustry:
        bench = PlanetsIndustry()
        bench._site_population = 1
        bench._labor = 0.04
        bench.refined_material = 0.035
        bench._food = 0.06
        bench._electricity = 0.015
        bench.configure_metalworking(0).conductor_mass = 0.005
        return bench

    def launch_satellite(self, year: int) -> bool:
        """Pay from the idle shift and recover only what the next wear pass discards."""
        if (
            self._last_production_year != year
            or self.machine_output < 0.001
            or self.electronic_readings <= 0
            or self.available_fitting_labor < 0.002
            or self._electricity < 0.0001
            or 0.14 * self.refined_material < 0.001
            or 0.35 * self._food < 0.0005
        ):
            return False
        # Available fitting labor already excludes food for sale and charges
        # one meal per four units of work. This one-off draw is not a recurring load.
        self._labor -= 0.002
        self._electricity -= 0.0001
        return True

    def pay_precision_work(self, work: float, material: float, power: float) -> bool:
        if (
            self.refined_material < material
            or self._electricity < power
            or (not self.pay_design_work(work, 0))
        ):
            return False
        self.refined_material -= material
        self.spend_power(power)
        return True

    def buildable_units(self, work_per_unit: float, ore_per_unit: float) -> float:
        return min(
            self._labor / work_per_unit,
            min(
                max(0, self._food - self._food_for_sale) * 4 / work_per_unit,
                max(0, self._ore - self._ore_for_sale) / ore_per_unit,
            ),
        )

    def pay_design_work(self, work: float, material: float) -> bool:
        meals = 0.25 * work
        if (
            work > self._labor + 1e-15
            or material > self._ore - self._ore_for_sale + 1e-15
            or meals > self._food - self._food_for_sale + 1e-15
        ):
            return False
        self._labor = max(0, self._labor - work)
        self._ore = max(0, self._ore - material)
        self._food = max(0, self._food - meals)
        return True

    def _build(self, requested: float, material_intensity: float) -> float:
        built = min(
            min(self._labor, requested),
            min(
                max(0, self._food - self._food_for_sale) * 4,
                0.25 * max(0, self._ore - self._ore_for_sale) / material_intensity,
            ),
        )
        self._labor -= built
        self._ore = max(0, self._ore - material_intensity * built)
        self._food = max(0, self._food - 0.25 * built)
        return built

    def _fabricate_circuits(self, requested: float) -> float:
        substrate = 0.85
        power = 0.8
        units = min(
            requested,
            min(
                self._labor,
                min(self.refined_material / substrate, self._electricity / power),
            ),
        )
        units = self.electrical_capacity(ElectricalPart.CIRCUIT, units, 1)
        self.fit_electrical(ElectricalPart.CIRCUIT, units)
        self.refined_material = max(0, self.refined_material - substrate * units)
        self._labor = max(0, self._labor - units)
        self.spend_power(units * power)
        return units

    def _fabricate(self, requested: float, energy_cost: float) -> float:
        built = min(
            min(requested, self._labor),
            min(self.refined_material, self._electricity / energy_cost),
        )
        self.refined_material = max(0, self.refined_material - built)
        self._labor -= built
        self.spend_power(built * energy_cost)
        return built

    def spend_power(self, amount: float) -> None:
        self._electricity = max(0, self._electricity - amount)
        self.power_consumed += amount

    @staticmethod
    def _unit(value: float) -> float:
        return max(0, min(1, value))

    @staticmethod
    def _metal_per_unit(part: ElectricalPart) -> float:
        return {ElectricalPart.EXPORT_RACK: 0.45, ElectricalPart.SEAL_REPAIR: 0}.get(part, 0.15)

    def _clear_electrical_orders(self) -> None:
        if self._electrical_materials is None:
            return
        self._electrical_materials.last_contact_order = (
            self._electrical_materials.pending_contact_order
        )
        self._electrical_materials.pending_contact_order = 0
        self._electrical_materials.unfilled_insulator = 0
        self._electrical_materials.unfilled_conductor = (
            self._electrical_materials.unfilled_insulator
        )

    def electrical_capacity(
        self, part: ElectricalPart, quantity: float, other_work: float, record_order: bool = True
    ) -> float:
        if quantity <= 0 or self._site_population <= 0:
            return 0
        sleeve = self._sleeve_per_unit
        handling = other_work + 1.5 * sleeve
        affordable = (
            min(quantity, self.available_fitting_labor / handling) if handling > 0 else quantity
        )
        if affordable <= 0:
            return 0
        metal = PlanetsIndustry._metal_per_unit(part)
        if metal == 0 and sleeve == 0:
            return affordable
        if self._metalworking is None:
            return 0
        stock = self._metalworking.conductor_mass
        insulator = self._metalworking.insulator_mass
        absolute = affordable * self._site_population
        if record_order and (metal * absolute > stock or sleeve * absolute > insulator):
            if self._electrical_materials is None:
                self._electrical_materials = PlanetsElectricalLedger()
            order = self._electrical_materials
            order.unfilled_conductor = max(order.unfilled_conductor, metal * absolute - stock)
            order.unfilled_insulator = max(order.unfilled_insulator, sleeve * absolute - insulator)
            if part == ElectricalPart.GENERATOR:
                if metal * absolute > stock:
                    order.generator_orders_missing_conductor += 1
                if sleeve * absolute > insulator:
                    order.generator_orders_missing_insulation += 1
        if metal > 0:
            affordable = min(affordable, stock / self._site_population / metal)
        if sleeve > 0:
            affordable = min(affordable, insulator / self._site_population / sleeve)
        return affordable

    def fit_electrical(self, part: ElectricalPart, installed: float) -> None:
        if installed <= 0:
            return
        metal = PlanetsIndustry._metal_per_unit(part) * installed * self._site_population
        sleeve = self._sleeve_per_unit * installed
        if metal == 0 and sleeve == 0:
            return
        insulation = sleeve * self._site_population
        if (
            self._metalworking is None
            or metal - self._metalworking.conductor_mass > 1e-12 * metal
            or insulation - self._metalworking.insulator_mass > 1e-12 * insulation
            or (not self.pay_design_work(1.5 * sleeve, 0))
        ):
            raise ValueError(
                f"Unfunded {part.name}: metal {metal}/{self._metalworking.conductor_mass if self._metalworking else None}, "
                f"insulation {insulation}/{self._metalworking.insulator_mass if self._metalworking else None}, "
                f"work {1.5 * sleeve}/{self._labor}, meals {self._food - self._food_for_sale}, "
                f"order {installed}, population {self._site_population}."
            )
        if self._electrical_materials is None:
            self._electrical_materials = PlanetsElectricalLedger()
        ledger = self._electrical_materials
        self._metalworking.conductor_mass = max(0, self._metalworking.conductor_mass - metal)
        self._metalworking.insulator_mass = max(
            0, self._metalworking.insulator_mass - sleeve * self._site_population
        )
        ledger.insulation_mass += sleeve * self._site_population
        ledger.insulation_work += 1.5 * sleeve * self._site_population
        if part == ElectricalPart.GENERATOR:
            ledger.generator_conductor_mass += metal
        elif part == ElectricalPart.CONTACT:
            ledger.contact_conductor_mass += metal
        elif part == ElectricalPart.CIRCUIT:
            ledger.circuit_conductor_mass += metal
        elif part == ElectricalPart.EXPORT_RACK:
            ledger.rack_conductor_mass += metal

    def _service_generator(self, installed: float) -> float:
        if installed <= 0 or self._sleeve_per_unit == 0:
            return installed
        exposed_fraction = 0.04
        renewed = self.electrical_capacity(
            ElectricalPart.SEAL_REPAIR, installed * exposed_fraction, 0
        )
        self.fit_electrical(ElectricalPart.SEAL_REPAIR, renewed)
        return min(installed, renewed / exposed_fraction)

    @staticmethod
    def _port_seals_due(port: PlanetsRegionalPort, power: float) -> float:
        return 0.04 * port.mounted * min(1, power / port.generation) if port.generation > 0 else 0

    def _can_service_port(
        self, port: PlanetsRegionalPort, power: float, handling: float, *, record_order: bool = True
    ) -> bool:
        replacement = PlanetsIndustry._port_seals_due(port, power)
        return self._sleeve_per_unit == 0 or (
            replacement > 0
            and self.electrical_capacity(
                ElectricalPart.SEAL_REPAIR,
                replacement,
                handling / replacement,
                record_order=record_order,
            )
            >= replacement
        )

    def _service_port(self, port: PlanetsRegionalPort, power: float) -> None:
        self.fit_electrical(
            ElectricalPart.SEAL_REPAIR, PlanetsIndustry._port_seals_due(port, power)
        )

    def _build_generator(self, requested: float, year: int) -> float:
        units = min(
            max(0, 1 - self._generator),
            min(
                requested,
                min(self.available_fitting_labor, 0.25 * self.available_shop_ore / 0.3),
            ),
        )
        units = self.electrical_capacity(ElectricalPart.GENERATOR, units, 1)
        built = self._build(units, 0.3)
        self.fit_electrical(ElectricalPart.GENERATOR, built)
        if built > 0:
            assert self._electrical_materials is not None and self._metalworking is not None
            if self._electrical_materials.first_generator_year < 0:
                self._electrical_materials.first_generator_year = year
                self._electrical_materials.first_generator_depth_km = (
                    self._metalworking.water_depth_km
                )
        return built

    @staticmethod
    def fill_electrical_orders(
        a: PlanetsIndustry,
        b: PlanetsIndustry,
        edges: int,
        reserved_a: float = 0,
        reserved_b: float = 0,
    ) -> None:
        if (
            a == b
            or a._region == b._region
            or edges < 1
            or (a._metalworking is None)
            or (b._metalworking is None)
            or (a._site_population <= 0)
            or (b._site_population <= 0)
            or (a._freight <= reserved_a)
            or (b._freight <= reserved_b)
        ):
            return
        PlanetsIndustry._sell(a, b, edges, reserved_a, reserved_b, False)
        PlanetsIndustry._sell(b, a, edges, reserved_b, reserved_a, False)
        PlanetsIndustry._sell(a, b, edges, reserved_a, reserved_b, True)
        PlanetsIndustry._sell(b, a, edges, reserved_b, reserved_a, True)

    @staticmethod
    def _sell(
        seller: PlanetsIndustry,
        buyer: PlanetsIndustry,
        edges: int,
        seller_reservation: float,
        buyer_reservation: float,
        insulation: bool,
    ) -> None:
        demand = buyer.unfilled_insulator_order if insulation else buyer.unfilled_conductor_order
        if demand <= 0:
            return
        source = seller._metalworking
        destination = buyer._metalworking
        assert source is not None and destination is not None
        supply = source.insulator_mass if insulation else source.conductor_mass
        # The seller cannot export an input it has just tried to buy for itself.
        if (
            supply <= 0
            or (seller.unfilled_insulator_order if insulation else seller.unfilled_conductor_order)
            > 0
        ):
            return
        freight = min(
            (seller._freight - seller_reservation) * seller._site_population,
            (buyer._freight - buyer_reservation) * buyer._site_population,
        )
        payment = min(
            max(0, buyer._food - buyer._food_for_sale) * buyer._site_population,
            max(0, 1 - seller._food) * seller._site_population,
        )
        # One unit of unpromised food buys one unit of material. Carriers at both
        # ends move the material and the return payment over the entire route.
        mass = min(demand, min(supply, min(payment, freight / (2 * edges))))
        if mass <= 0:
            return
        if seller._electrical_materials is None:
            seller._electrical_materials = PlanetsElectricalLedger()
        sale = seller._electrical_materials
        order = buyer._electrical_materials
        assert order is not None
        if insulation:
            source.insulator_mass -= mass
            destination.insulator_mass += mass
            sale.insulator_sold += mass
            order.insulator_bought += mass
            order.unfilled_insulator -= mass
        else:
            source.conductor_mass -= mass
            destination.conductor_mass += mass
            sale.conductor_sold += mass
            order.conductor_bought += mass
            order.unfilled_conductor -= mass
        haul = 2 * edges * mass
        buyer._food -= mass / buyer._site_population
        seller._food += mass / seller._site_population
        buyer._freight -= haul / buyer._site_population
        seller._freight -= haul / seller._site_population
        order.food_paid += mass
        sale.food_received += mass
        order.freight_used += haul
        sale.freight_used += haul

    def _make_ordered_equipment(self) -> None:
        if (
            not self._demonstrated_computer
            or self._requested_racks <= self._spare_racks
            or self._precision is None
            or (self._precision.parts_accepted < self._precision.parts_required)
            or (self._precision.parts_accepted <= 0)
        ):
            return
        shortage = self._requested_racks - self._spare_racks
        assembled = min(
            shortage,
            min(
                self._precision.unallocated_contacts * 4,
                min(
                    self.available_fitting_labor / 3,
                    min(self.refined_material / 4.05, self.available_power / 2.5),
                ),
            ),
        )
        assembled = self.electrical_capacity(ElectricalPart.EXPORT_RACK, assembled, 3)
        if assembled > 0 and self.pay_precision_work(
            3 * assembled, 4.05 * assembled, 2.5 * assembled
        ):
            self.fit_electrical(ElectricalPart.EXPORT_RACK, assembled)
            self._precision.assign_contacts(0.25 * assembled)
            self._spare_racks += assembled

    def open_district(
        self, population: float, flow: float, helpers: float, pupils: float, capability: float
    ) -> None:
        if self.computer_operations > 0:
            self._demonstrated_computer = True
        if (
            self._precision is not None
            and self._precision.last_adapted_year > self._last_port_fit
            and (self._precision.parts_accepted >= self._precision.parts_required)
            and (self._precision.parts_accepted > 0)
        ):
            self._last_port_fit = self._precision.last_adapted_year
            self._last_port_error = self._precision.fit_error
            self._last_port_tolerance = self._precision.fitting_tolerance
        port = self.regional_port
        if port is None:
            return
        scale = port.population / population if port.population > 0 else 1
        port.frames *= 0.97 * scale
        port.mounted *= 0.84 * scale
        port.repaired = 0
        port.clear_contact_receipts()
        port.contacts *= 0.96 * scale
        port.technicians = min(helpers, 0.75 * scale * port.technicians + scale * port.students)
        port.received = 0
        port.shipped = port.received
        port.freight = port.shipped
        port.paid_power = port.freight
        port.fitting_time = port.paid_power
        port.students = port.fitting_time
        port.population = population
        # Each exported rack includes a generator rated at two rack-units.
        port.generation = 2 * port.mounted * PlanetsIndustry._unit(flow)
        port.local_output = self.machine_output
        if port.technicians <= 0 or port.mounted <= 0 or pupils <= 0 or (capability <= 0):
            return
        apprentices = min(min(pupils, port.technicians), 0.0012)
        tuition = apprentices / capability
        if self.pay_design_work(tuition, 0):
            port.students = apprentices

    @staticmethod
    def supply_district(hub: PlanetsIndustry, town: PlanetsIndustry, apprentices: float) -> None:
        if (
            hub._last_port_fit <= 0
            or (fit := hub.precision) is None
            or fit.adapted_batches <= 0
            or (fit.last_adapted_year < 0)
            or (hub._maintenance is None)
            or (hub._maintenance.specialists <= 0)
            or (town._site_population <= 0)
            or (hub._site_population <= 0)
            or (apprentices <= 0)
        ):
            return
        home = hub is town
        if not home and (hub._freight <= 0 or town._freight <= 0):
            return
        port = town.regional_port
        shortfall = 0.003 - (port.mounted if port is not None else 0)
        if shortfall <= 0:
            return
        mass = shortfall * town._site_population
        hub._requested_racks = max(hub._requested_racks, mass / hub._site_population)
        available = hub._spare_racks
        mass = min(mass, available * hub._site_population)
        # Finite freight in both directions includes the returned payment in ore.
        if not home:
            mass = min(
                mass,
                min(
                    hub._freight * hub._site_population,
                    town._freight * town._site_population,
                )
                / 5.5,
            )
        mass = min(
            mass,
            min(
                hub.available_fitting_labor * hub._site_population,
                min(town.available_fitting_labor, town.available_shop_ore) * town._site_population,
            ),
        )
        # A rack made on dry ground still needs a pressure-sleeved hookup at a wet destination.
        mount = town.electrical_capacity(
            ElectricalPart.SEAL_REPAIR, mass / town._site_population, 2 if home else 1
        )
        mass = min(mass, mount * town._site_population)
        if mass <= 0:
            return
        send = mass / hub._site_population
        receive = mass / town._site_population
        if home and hub.available_fitting_labor < 2 * send:
            return
        if not hub.pay_design_work(send, 0) or not town.pay_design_work(
            receive, 0 if home else receive
        ):
            raise ValueError("A quoted port installation lacked its fitting budget.")
        town.fit_electrical(ElectricalPart.SEAL_REPAIR, receive)
        hub._spare_racks -= send
        if not home:
            hub._ore += send
            hub._freight -= 5.5 * send
            town._freight -= 5.5 * receive
        if port is None:
            town.regional_port = PlanetsRegionalPort()
            town.regional_port.population = town._site_population
            port = town.regional_port
        port.supplier = hub._region
        port.supplier_fit_year = hub._last_port_fit
        port.supplier_fit_error = hub._last_port_error
        port.supplier_tolerance = hub._last_port_tolerance
        port.commissioned_mass += mass
        port.mounted += receive
        port.frames += receive
        port.contacts += 0.5 * receive
        # A demonstration uses the commissioned machine; students first work next season.
        port.lesson_from = hub._region
        port.students += min(
            receive,
            min(
                apprentices,
                hub._maintenance.specialists * hub._site_population / town._site_population,
            ),
        )

    @staticmethod
    def send_replacement_order(
        hub: PlanetsIndustry, town: PlanetsIndustry, *, service_target: float | None = None
    ) -> None:
        port = town.regional_port
        if (
            port is None
            or (service_target is None and port.supplier != hub._region)
            or (not hub.has_port_stock)
            or (hub._site_population <= 0)
            or (town._site_population <= 0)
            or (port.students + port.technicians <= 0)
        ):
            return
        home = hub is town
        demand = max(0, (0.002 if service_target is None else service_target) - port.contacts)
        mass = demand * town._site_population
        if not home:
            mass = min(
                mass,
                0.5
                * min(
                    hub._freight * hub._site_population,
                    town._freight * town._site_population,
                ),
            )
        mass = min(
            mass,
            min(
                hub.available_fitting_labor * hub._site_population * 0.5,
                min(town.available_fitting_labor, town.available_shop_ore)
                * town._site_population
                * 0.5,
            ),
        )
        if mass <= 0:
            return
        shipped = min(mass, max(0, hub._circuits - 0.00035) * hub._site_population)
        if hub._electrical_materials is None:
            hub._electrical_materials = PlanetsElectricalLedger()
        ledger = hub._electrical_materials
        # Several endpoints may share the same carrier budget. Quote the largest
        # affordable shortfall rather than promising that crew to each customer.
        ledger.pending_contact_order = max(ledger.pending_contact_order, mass - shipped)
        mass = shipped
        if mass <= 0:
            return
        sent = mass / hub._site_population
        received = mass / town._site_population
        if not hub.pay_design_work(sent, 0) or not town.pay_design_work(
            received, 0 if home else received
        ):
            raise ValueError("Contact booking lost its resources.")
        hub._circuits -= sent
        port.contacts += received
        port.supplied_contacts += received
        if not home:
            hub._freight -= 2 * sent
            town._freight -= 2 * received
            hub._ore += sent

    @staticmethod
    def _terminal_handling(deliver: float) -> float:
        return (0.0002 + deliver) * 0.75 + 0.00025

    def taught_practice(self, year: int) -> bool:
        """Only this production shift's marks, mill lessons or terminal students count."""
        if self._last_production_year != year:
            return False
        records, port = self._records, self.regional_port
        return (
            (
                self.recorded_trades > 0
                and records is not None
                and records.has_readers
                and records.record_marks > 0
            )
            or (self._design is not None and self._design.last_taught_year == year)
            or (port is not None and port.installed and port.technicians > 0 and port.students > 0)
        )

    def record_terminal_progress(self, year: int) -> None:
        port = self.regional_port
        if port is None or not port.installed:
            return
        if port.first_terminal_year is None:
            port.first_terminal_year = year
        # Count trained operators once. The actual shipment still needs its full crew.
        if port.first_operator_year is None and port.technicians >= self._terminal_handling(0):
            port.first_operator_year = year

    def _district_end_ready(self, deliver: float, *, need_contacts: bool) -> bool:
        port = self.regional_port
        handling = self._terminal_handling(deliver)
        return (
            self.grid_repair_work <= 0
            and port is not None
            and port.installed
            and port.technicians >= handling
            and (not need_contacts or _covers_order(port.contacts, deliver))
            and port.generation >= self._terminal_power
            and self._freight >= deliver + 0.0002
            and self.available_fitting_labor >= handling
            and self._can_service_port(
                port, self._terminal_power, handling, record_order=need_contacts
            )
        )

    def _send_inventory(self) -> None:
        # The buyer reads the low ten bits as stock on both detailed and recurring shifts.
        reading = round(1023 * self._unit(self._food))
        inventory = round(1023 * self._unit(self._ore))
        self.sent_packet_value = (reading + 1) << 20 | (self._region & 1023) << 10 | inventory

    @staticmethod
    def operate_district_link(a: PlanetsIndustry, b: PlanetsIndustry) -> None:
        if (
            a.packets_received != 0
            or b.packets_received != 0
            or a.regional_port is None
            or (b.regional_port is None)
        ):
            return
        x = a.regional_port
        y = b.regional_port
        ca = 0.0002 * a._site_population
        cb = 0.0002 * b._site_population

        if not a._district_end_ready(
            cb / a._site_population, need_contacts=True
        ) or not b._district_end_ready(ca / b._site_population, need_contacts=True):
            return

        def run(
            site: PlanetsIndustry, port: PlanetsRegionalPort, sent: float, received: float
        ) -> None:
            send = sent / site._site_population
            handling = site._terminal_handling(send)
            if not site.pay_design_work(handling, 0):
                raise ValueError("Port lost its paid technicians.")
            site._service_port(port, site._terminal_power)
            port.fitting_time = handling
            port.contacts = max(0.0, port.contacts - send)
            port.freight = send + 0.0002
            site._freight -= port.freight
            port.shipped = sent
            port.received = received
            port.repaired = min(
                max(0, port.frames - port.mounted), received / site._site_population
            )
            port.mounted += port.repaired
            port.paid_power = site._terminal_power
            site.power_generated += port.generation
            site.power_consumed += port.paid_power
            site.electronic_readings += 1
            # Sense local stores and stocks and issue a distinct procurement message at each endpoint.
            site._send_inventory()
            site.computer_operations += 3

        # When the reservation differs by roundoff, exchange only the material on hand.
        if x.contacts < cb / a._site_population:
            cb = x.contacts * a._site_population
        if y.contacts < ca / b._site_population:
            ca = y.contacts * b._site_population
        run(a, x, cb, ca)
        run(b, y, ca, cb)
        a._receive(b)
        b._receive(a)

    def _quote_precision_contacts(
        self, crew: PlanetsWorkshopCrew, specialists: float, regulator_demand: float, work: float
    ) -> float:
        if (
            self._metalworking is None
            or crew.manipulation <= 0
            or specialists <= 0
            or (self._site_population <= 0)
        ):
            return 0
        fitting = 0.55 / crew.manipulation
        sleeve = self._sleeve_per_unit
        face_work = fitting + 1.5 * sleeve
        labor_left = self.available_fitting_labor - face_work * regulator_demand
        specialists_left = specialists - fitting * regulator_demand
        material_left = self.refined_material - 1.05 * regulator_demand
        power_left = self.available_power - 0.28 * regulator_demand
        conductor_left = (
            self._metalworking.conductor_mass / self._site_population - 0.15 * regulator_demand
        )
        sleeves_left = (
            self._metalworking.insulator_mass / self._site_population - sleeve * regulator_demand
        )

        def affordable(
            order: float,
            faces: float,
            assembly_work: float,
            substrate: float,
            assembly_power: float,
            wire: float,
        ) -> float:
            nonlocal \
                labor_left, \
                specialists_left, \
                material_left, \
                power_left, \
                conductor_left, \
                sleeves_left
            work_per_unit = faces * face_work + assembly_work + 1.5 * sleeve
            material_per_unit = substrate + 1.05 * faces
            power_per_unit = assembly_power + 0.28 * faces
            wire_per_unit = wire + 0.15 * faces
            sleeves_per_unit = sleeve * (1 + faces)
            quantity = min(
                order,
                min(labor_left / work_per_unit, specialists_left / (fitting * faces)),
            )
            quantity = min(
                quantity,
                min(material_left / material_per_unit, power_left / power_per_unit),
            )
            quantity = min(quantity, conductor_left / wire_per_unit)
            if sleeves_per_unit > 0:
                quantity = min(quantity, sleeves_left / sleeves_per_unit)
            quantity = max(0, quantity)
            labor_left -= quantity * work_per_unit
            specialists_left -= quantity * fitting * faces
            material_left -= quantity * material_per_unit
            power_left -= quantity * power_per_unit
            conductor_left -= quantity * wire_per_unit
            sleeves_left -= quantity * sleeves_per_unit
            return quantity

        racks = affordable(
            max(0, self._requested_racks - self._spare_racks) if self._demonstrated_computer else 0,
            0.25,
            3,
            4.05,
            2.5,
            0.45,
        )
        # Local circuits and the circuit inventory sold as replacements use this same line.
        computer_order = max(
            0,
            min(
                1 - self._computer,
                min(0.009 * work, min(labor_left, min(material_left, power_left / 1.2))),
            ),
        )
        target = (
            0.00035
            + 4 * computer_order
            + (
                self._electrical_materials.last_contact_order
                if self._electrical_materials is not None
                else 0
            )
            / self._site_population
        )
        board_order = max(0, min(target - self._circuits, min(1 - self._circuits, 0.018 * work)))
        boards = affordable(board_order, 1.0 / 12, 1, 0.85, 0.8, 0.15)
        return 0.25 * racks + boards / 12

    @property
    def planetary_readiness(self) -> float:
        target = 0.001 * self._site_population
        if target <= 0:
            return 0.0
        return 1.0 if _covers_order(self._grid_parts, target) else self._grid_parts / target

    def recover_grid_parts(self, year: int) -> None:
        """Reclaim material from the contacts replaced at this detailed shift."""
        port = self.regional_port
        held, self._grid_parts = self._grid_parts, 0.0
        if (
            port is None
            or not port.operating
            or not port.installed
            or port.students <= 0
            or self._last_exchange_year != year
            or self._last_production_year != year
            or port.generation < 2 * self._terminal_power
        ):
            return
        metal = 0.5 * port.repaired
        work = 2 * metal
        power = 0.5 * metal
        if (
            metal <= 0
            or port.technicians < port.fitting_time + work
            or port.generation < port.paid_power + power
            or not self.pay_design_work(work, 0)
        ):
            return
        port.fitting_time += work
        port.paid_power += power
        self.power_consumed += power
        self._grid_parts = min(0.001 * self._site_population, held + metal * self._site_population)

    def spend_grid_parts(self, damage: float) -> float:
        """Storm preparations can offset repair work once, with the usual metal bill."""
        held, self._grid_parts = self._grid_parts, 0.0
        if self._site_population <= 0:
            return damage
        return max(0.0, damage - 4 * held / self._site_population)

    def trip_storm_grid(self, site_level: int, damage: float, year: int) -> None:
        self.pre_storm_level = max(site_level, self.pre_storm_level or 0)
        self.pre_storm_industry_level = max(self.level, self.pre_storm_industry_level)
        self.grid_repair_work += damage
        self._last_grid_repair_year = year
        readings, operations = self.electronic_readings, self.computer_operations
        self.clear_recovery_readings()
        self._message_shift_year = year
        if self.grid_repair_work > 0:
            self.power_consumed = self.power_generated = self._electricity = 0.0
        else:
            self.electronic_readings, self.computer_operations = readings, operations

    def repair_grid(self, site, year: int) -> None:
        """A household crew can refit a limited amount of damaged equipment each year."""
        if self.grid_repair_work <= 0 or year <= self._last_grid_repair_year or site.stock <= 0:
            return
        self._last_grid_repair_year = year
        work = min(
            self.grid_repair_work,
            0.005,
            0.25 * max(0.0, site.trained_helpers / site.stock),
            4 * max(0.0, site.household_food - _RELIEF_TARGET),
            4 * max(0.0, self._ore),
        )
        if work <= 0:
            return
        site.household_food -= 0.25 * work
        self._ore -= 0.25 * work
        self.grid_repair_work -= work
        if self.grid_repair_work <= 1e-12:
            self.grid_repair_work = 0.0

    def send_grid_crew(self, target, distance):
        """Pay a visiting repair shift and its freight in the donor's population units."""
        if (
            self.power_consumed <= 0
            or self.packets_received <= 0
            or self.population <= 0
            or target.population <= 0
        ):
            return False
        scale = target.population / self.population
        work = min(0.005, target.grid_repair_work) * scale
        work = min(work, self.available_fitting_labor, 4 * self.available_shop_ore)
        work = min(work, self._freight / distance)
        if work <= 0 or not self.pay_design_work(work, 0.25 * work):
            return False
        self._freight = max(0.0, self._freight - distance * work)
        target.grid_repair_work -= work / scale
        if target.grid_repair_work <= 1e-12:
            target.grid_repair_work = 0.0
        return True

    def supply_emergency_lighting(self, site, previous_load: float, light: float) -> None:
        """Meter a civilian lighting shift against surviving equipment, crew and supplies."""
        self.power_generated = self.power_consumed = 0.0
        if self.grid_repair_work > 0:
            return
        load = min(0.00014, previous_load, self._civilian_capacity(light))
        labor = 2 * load
        meals = 0.25 * labor
        metal = 0.25 * load
        if (
            load <= 0
            or site.stock <= 0
            or site.trained_helpers < labor * site.stock
            or site.household_food < _RELIEF_TARGET + meals
            or self._ore < metal
        ):
            return
        site.household_food -= meals
        self._ore -= metal
        self.power_generated = self.power_consumed = load

    def _civilian_capacity(self, light: float) -> float:
        mounted = self.regional_port.mounted if self.regional_port is not None else 0.0
        return 0.1 * (self._generator + mounted) * light

    def clear_recovery_readings(self) -> None:
        """Each observed shift needs fresh evidence from both powered terminals."""
        self._service_budget = None
        self.electronic_readings = self.computer_operations = 0
        self.packets_sent = self.packets_received = 0
        self.sent_packet_value = self.last_packet_value = 0
        self.last_packet_peer = -1
        port = self.regional_port
        if port is not None:
            port.paid_power = port.fitting_time = port.freight = 0.0
            port.shipped = port.received = port.repaired = 0.0
            port.clear_contact_receipts()

    @contextmanager
    def _recovery_crew(self, site):
        # A separate shift borrows the surviving household crew and its current pantry.
        opening = self._labor, self._freight, self._food, self._food_for_sale
        food = max(0.0, site.household_food - _RELIEF_TARGET)
        crew = max(0.0, site.trained_helpers / site.stock - 2 * self.power_consumed)
        freight = min(0.5 * crew, 2 * food)
        self._freight = freight
        self._labor = (
            min(freight, self.regional_port.technicians) if self.regional_port else freight
        )
        self._food = food
        self._food_for_sale = 0.0
        try:
            yield
        finally:
            site.household_food -= (food - self._food) + 0.25 * (freight - self._freight)
            self._labor, self._freight, self._food, self._food_for_sale = opening

    def _terminal_reservation(
        self, deliver: float, light: float | None = None
    ) -> tuple[float, float] | None:
        if (
            self._site_population <= 0
            or self.packets_received
            or (light is not None and not self._terminal_power_available(light))
            or not self._district_end_ready(deliver, need_contacts=False)
        ):
            return None
        seal_work = 1.5 * (
            self._sleeve_per_unit * self._port_seals_due(self.regional_port, self._terminal_power)
        )
        labor = self._terminal_handling(deliver) + seal_work
        if self.available_fitting_labor < labor:
            return None
        return deliver + 0.0002, labor

    @contextmanager
    def _reserve_terminal_shift(self, freight: float, labor: float):
        # Hold the operator's meals along with crew time. Freight meals are billed at shift close.
        meals = 0.25 * labor
        original = self._freight, self._labor, self._food
        self._freight -= freight
        self._labor -= labor
        self._food -= meals
        free = self._freight, self._labor, self._food
        try:
            yield
        finally:
            self._freight = original[0] if self._freight == free[0] else self._freight + freight
            self._labor = original[1] if self._labor == free[1] else self._labor + labor
            self._food = original[2] if self._food == free[2] else self._food + meals

    def make_replacement_contacts(self, demand: float, light: float) -> None:
        """Mill replacement bodies and fit conductive faces with the surviving workshop."""
        port = self.regional_port
        population = self._site_population
        if port is None or port.lesson_from < 0 or population <= 0 or self.power_consumed <= 0:
            return
        metal_per_contact = 0.15
        ore = 1.05 / 0.78
        work = 0.55 + ore
        energy = 0.28 + 0.32 * ore
        free_power = self._civilian_capacity(light) - self.power_consumed - self._terminal_power
        stock = self._metalworking.conductor_mass if self._metalworking is not None else 0.0
        new_faces = stock / (metal_per_contact * population)
        salvage = max(0.0, self._circuits - 0.00035)
        quantity = min(
            max(0.002, 2 * demand) - port.contacts,
            0.01 * min(self._machine, self._instrument),
            port.technicians / 0.55,
            self.available_fitting_labor / work,
            self.available_shop_ore / ore,
            free_power / energy,
            new_faces + salvage,
        )
        if quantity <= 0 or not self.pay_design_work(work * quantity, ore * quantity):
            return
        metal_used = min(quantity, new_faces)
        if self._metalworking is not None:
            self._metalworking.conductor_mass = max(
                0.0, stock - metal_per_contact * metal_used * population
            )
        self._circuits -= quantity - metal_used
        self.power_generated += energy * quantity
        self.power_consumed += energy * quantity
        port.contacts += quantity
        port.contacts_made += quantity

    def ship_replacement_contacts(
        self, buyer: PlanetsIndustry, reserve: float, target: float, *, distance: int = 1
    ) -> float:
        """Book the physical shipment and return contacts delivered per unit of buyer population."""
        sender, receiver = self.regional_port, buyer.regional_port
        a, b = self._site_population, buyer._site_population
        if (
            sender is None
            or receiver is None
            or self is buyer
            or distance not in (1, 2, 3, 4, 5)
            or _covers_order(reserve, sender.contacts)
            or min(self.power_consumed, buyer.power_consumed, a, b) <= 0
        ):
            return 0.0
        freight_per_unit = 2 * distance
        mass = min(
            (sender.contacts - reserve) * a,
            (target - receiver.contacts) * b,
            min(self._freight / freight_per_unit, self.available_fitting_labor) * a,
            min(
                buyer._freight / freight_per_unit,
                buyer.available_fitting_labor,
                buyer.available_shop_ore,
            )
            * b,
        )
        if mass <= 0:
            return 0.0
        sent, received = mass / a, mass / b
        if sent > self.available_fitting_labor or received > min(
            buyer.available_fitting_labor, buyer.available_shop_ore
        ):
            return 0.0
        if not self.pay_design_work(sent, 0) or not buyer.pay_design_work(received, received):
            raise ValueError("A quoted contact shipment lost its crew or payment.")
        self._ore += sent
        self._freight -= freight_per_unit * sent
        buyer._freight -= freight_per_unit * received
        sender.contacts -= sent
        receiver.contacts += received
        sender.contacts_exported += sent
        receiver.supplied_contacts += received
        return received

    @staticmethod
    def restart_district_link(a, b, light: float) -> None:
        """Run a dedicated terminal shift between two settlements."""
        if a.stock <= 0 or b.stock <= 0:
            return
        with a.industry._recovery_crew(a), b.industry._recovery_crew(b):
            PlanetsIndustry.exchange_recovery_packets(a, b, light)

    @staticmethod
    def exchange_recovery_packets(a, b, light: float) -> None:
        """Attempt a reciprocal exchange within the household crews' open shifts."""
        if a.industry._terminal_power_available(light) and b.industry._terminal_power_available(
            light
        ):
            PlanetsIndustry.operate_district_link(a.industry, b.industry)

    def _terminal_power_available(self, light: float) -> bool:
        return (
            self.power_consumed > 0
            and self.regional_port is not None
            and self._civilian_capacity(light) >= self.power_consumed + self._terminal_power
        )

    def interrupt_for_impact(self) -> None:
        self.service_interruptions += 1
        self._new_interval()
        if self.regional_port is not None:
            self.regional_port.paid_power = 0
        self.level = 0
