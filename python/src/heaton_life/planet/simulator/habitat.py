"""Twelve equal-area climate samples, including exposed water and brine under ice."""

from __future__ import annotations

import math
from bisect import bisect_right

from heaton_life.core import detmath

from .. import carbon
from ..physics import MAX_AGE, PlanetConfig
from ..random import Pcg32
from ..summation import ordered_sum
from .terrain import PlanetsTerrain

BANDS = 12
MILLION = 1_000_000
ERUPTIVE_SHARE = 0.20


def clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _exposure(initial: float, rise: float, low: float, high: float, age: int) -> float:
    """Integrated time spent in a clipped linear exposure ramp, in Myr."""
    start = max(0.0, (low - initial) / rise)
    end = max(0.0, (high - initial) / rise)
    duration = max(0.0, min(age, end) - start)
    return duration * (
        clamp((initial - low) / (high - low))
        + clamp((initial + rise * min(age, end) - low) / (high - low))
    ) / 2 + max(0.0, age - end)


def formation_flux(config: PlanetConfig) -> float:
    flux = config.stellar_luminosity_solar / (config.orbit_au * config.orbit_au)
    if config.opening is None:
        return flux
    return flux / (
        1
        + 0.000095
        * config.stellar_mass_solar
        * config.stellar_mass_solar
        * (config.opening.age_years // MILLION)
    )


class PlanetsHabitat:
    def __init__(self, config: PlanetConfig, seed: int, legacy_carbon: bool = False) -> None:
        self.legacy_carbon = legacy_carbon
        mass = config.mass_earth
        rng = Pcg32(seed, 83)
        water_delivery = detmath.exp(config.water_delivery_spread * (2 * rng.uniform() - 1))
        gas_delivery = detmath.exp(2.4 * (2 * rng.uniform() - 1))
        heat_supply = detmath.exp(1.3 * (2 * rng.uniform() - 1))
        self.cloud_albedo = 0.18 + 0.36 * rng.uniform()
        self.melt_point = 245 + 20 * rng.uniform()
        relief = 0.8 + 0.4 * rng.uniform()

        self.flux = formation_flux(config)
        self.sunlight_multiplier = 1.0
        self.managed_water_anchor: float | None = None
        self.managed_water_tick = 0
        self.carbon_start_tick = 0
        self.opening_carbon_ppm = carbon.REFERENCE_PPM
        self.survey_water_offset = self.survey_temperature_offset = 0.0
        self.measured_terrain_temperature = None
        self.brightening = 0.000095 * detmath.pow(config.stellar_mass_solar, 2)
        self.initial_heat = max(500.0, config.formation_heat_k)
        self.cooling_time = 8 * detmath.pow(mass, 0.1)
        ice_rich = clamp((185 - 278 * detmath.pow(self.flux, 0.25)) / 36)
        impact_speed = -detmath.log(rng.uniform())
        lost_water = 0.05 * impact_speed * impact_speed / detmath.pow(mass, 0.25)
        delivered = config.water_inventory * water_delivery
        self.protected_water = ice_rich * delivered
        self.initial_water = delivered - min(lost_water, delivered - self.protected_water)
        exposed = self.initial_water - self.protected_water

        self.volcanic_supply = carbon.REFERENCE_FLUX * config.geological_activity
        terrain = PlanetsTerrain(config)
        waterline = terrain.waterline(max(0, exposed))
        self.opening_land_fraction = int((terrain.elevation >= waterline).sum()) / len(
            terrain.elevation
        )
        self.escape_factor = self.flux / detmath.pow(mass, 0.72)
        self.initial_pressure = gas_delivery * (
            detmath.pow(mass, 0.95) * config.geological_activity + detmath.pow(mass, 0.46) * 0.3
        )
        self.atmosphere_lifetime = 15000 * detmath.pow(mass, 1.4) / math.sqrt(self.flux)
        self.blanket_lifetime = 310 * math.sqrt(
            self.initial_pressure / (0.2 + self.initial_pressure)
        )
        self.blanket_heat = (
            170
            * math.sqrt(exposed / (0.20 + exposed))
            * math.sqrt(self.initial_pressure / (0.12 + self.initial_pressure))
        )
        self.geothermal_lifetime = 4300 * detmath.pow(mass, 0.13)
        self.rock_heat = 0.08 * config.geological_activity * heat_supply * detmath.pow(mass, 0.08)
        self.rock_nutrients = config.geological_activity / (0.18 + config.geological_activity)
        self.ice_thickness = min(140, 2.7 * self.initial_water * (1 + 50 * ice_rich) * relief)
        self.eruptions = [0]
        if config.geological_activity > 0:
            eruption_rng = Pcg32(seed, 81)
            interval = 75 / math.sqrt(0.15 + config.geological_activity)
            year = 0
            while True:
                year += 1 + int(interval * (0.6 + 0.8 * eruption_rng.uniform()))
                if year > MAX_AGE // MILLION:
                    break
                self.eruptions.append(year)
        self.temperature_offsets = []
        for i in range(BANDS):
            latitude = (i + 0.5) / BANDS
            self.temperature_offsets.append(21 * relief * (1 - 3 * latitude * latitude))
        self.band_habitat = [0.0] * BANDS
        self.band_productivity = [0.0] * BANDS
        self.band_surface_share = [0.0] * BANDS
        self.atmospheric_carbon_ppm = carbon.REFERENCE_PPM
        self.stored_volcanic_gas = self.weathering_sink = 0.0
        self.volcanic_release_ppm = self.volcanic_warming_k = 0.0
        self.last_player_volcanic_warming = 0.0
        self.sampled_tick = -1
        self.surface_water_inventory = self.habitable_area = self.productivity = (
            self.surface_share
        ) = 0.0
        self.suitable_bands = 0

    def local_temperature(self, band: int, region: int, cooling: float = 0.0) -> float:
        temperature = self.sample_temperature + self.temperature_offsets[band] - cooling
        if self.measured_terrain_temperature is not None:
            temperature += self.measured_terrain_temperature[region]
        return temperature

    def anchor_survey(self, config, measured, tick):
        self.carbon_start_tick = self.sampled_tick = tick
        self.opening_carbon_ppm = config.opening.atmospheric_co2_ppm or carbon.REFERENCE_PPM
        self.atmospheric_carbon_ppm = self.opening_carbon_ppm
        self._sample(tick, False)
        self.survey_water_offset = config.water_inventory - self.surface_water_inventory
        n = len(measured.temperature_k)
        total = 0.0
        sums, counts, band_at = [0.0] * BANDS, [0] * BANDS, []
        for i, t in enumerate(measured.temperature_k):
            lat = (2.0 * (i // config.sectors) + 1) / config.bands - 1
            b = min(BANDS - 1, int(BANDS * abs(lat)))
            sums[b] += t
            counts[b] += 1
            total += t
            band_at.append(b)
        mean = total / n
        self._sample(tick, False)
        self.survey_temperature_offset = mean - self.sample_temperature
        for i in range(BANDS):
            if counts[i]:
                self.temperature_offsets[i] = sums[i] / counts[i] - mean
        observed = config.opening.regional_temperature_k
        if observed is None:
            self.measured_terrain_temperature = [
                t - (mean + self.temperature_offsets[b])
                for t, b in zip(measured.temperature_k, band_at, strict=True)
            ]
        else:
            # Equal-area regional anomalies retain the survey's calibrated global mean.
            # The existing climate simulation supplies warming or cooling after opening.
            observed_total = 0.0
            for t in observed:
                observed_total += t
            observed_mean = observed_total / n
            self.measured_terrain_temperature = [
                (t - observed_mean) - self.temperature_offsets[b]
                for t, b in zip(observed, band_at, strict=True)
            ]
        level = PlanetsTerrain(config).waterline(config.water_inventory)
        self.opening_land_fraction = (
            ordered_sum(height >= level for height in measured.elevation_km) / n
        )
        self._sample(tick, False)

    def surface_mineral_share(self, age_myr: int) -> float:
        if self.rock_heat <= 0:
            return 0.0
        heat = self.rock_heat * detmath.exp(-age_myr / self.geothermal_lifetime)
        eruption = self.eruptions[bisect_right(self.eruptions, age_myr) - 1]
        pulse = detmath.exp(-(age_myr - eruption) / 23.0)
        return 0.22 * clamp(math.sqrt(heat / (0.045 + heat)) * (0.16 + 2.4 * pulse))

    def pressure_at(self, age_myr: float) -> float:
        escape = 0.13 * self.escape_factor * (1 - detmath.exp(-age_myr / 70.0))
        return self.initial_pressure * detmath.exp(-age_myr / self.atmosphere_lifetime - escape)

    def update(self, age_myr: int) -> None:
        if not 0 <= age_myr <= MAX_AGE // MILLION:
            raise ValueError("Climate age is outside the supported history")
        if age_myr == self.sampled_tick:
            return
        if age_myr < self.carbon_start_tick:
            self.atmospheric_carbon_ppm = carbon.REFERENCE_PPM
            self._sample(age_myr, False)
            self.sampled_tick = age_myr
            return
        if age_myr < self.sampled_tick or self.sampled_tick < self.carbon_start_tick:
            self.atmospheric_carbon_ppm = self.opening_carbon_ppm
            self._sample(self.carbon_start_tick, False)
            self.sampled_tick = self.carbon_start_tick
        while self.sampled_tick < age_myr:
            self.sampled_tick += 1
            self._sample(self.sampled_tick, True)

    def release_stored_carbon(self, pressure: float) -> float:
        """Release stored volcanic gas once; its greenhouse effect follows retained CO₂."""
        previous = self.atmospheric_carbon_ppm
        ceiling = min(carbon.MAX_PPM, max(carbon.MIN_PPM, pressure * 1_000_000))
        released = min(self.stored_volcanic_gas, max(0.0, ceiling - previous))
        self.stored_volcanic_gas -= released
        self.atmospheric_carbon_ppm += released
        warming = carbon.warming(self.atmospheric_carbon_ppm) - carbon.warming(previous)
        self.last_player_volcanic_warming = warming
        self.sample_temperature += warming
        return released

    def _advance_carbon(self, age: int, pressure: float, eruption: bool) -> None:
        ppm = self.atmospheric_carbon_ppm
        source = self.volcanic_supply
        if self.legacy_carbon:
            if source <= 0:
                return
            source *= detmath.exp(-age / self.geothermal_lifetime)
        deferred = ERUPTIVE_SHARE * source
        self.stored_volcanic_gas += deferred
        if eruption:
            self.volcanic_release_ppm = self.stored_volcanic_gas
            self.stored_volcanic_gas = 0.0

        # Last tick's weathering determines how much CO₂ remains for this climate sample.
        denominator = 1 + self.weathering_sink / ppm + 1 / self.atmosphere_lifetime
        ceiling = min(carbon.MAX_PPM, max(carbon.MIN_PPM, pressure * 1_000_000))
        background = ppm + (source - deferred)
        retained = (background + self.volcanic_release_ppm) / denominator
        self.atmospheric_carbon_ppm = max(carbon.MIN_PPM, min(ceiling, retained))
        if self.volcanic_release_ppm > 0:
            baseline = max(carbon.MIN_PPM, min(ceiling, background / denominator))
            self.volcanic_warming_k = carbon.warming(self.atmospheric_carbon_ppm) - carbon.warming(
                baseline
            )

    def adjust_surface(self, sunlight: float, water: float) -> None:
        # An intervention starts from today's water. A newly brightened star must
        # not evaporate water retrospectively over the preceding billions of years.
        self.sunlight_multiplier = sunlight
        self.managed_water_anchor = water
        self.managed_water_tick = self.sampled_tick
        self._sample(self.sampled_tick, False, resample=True)

    def _sample(self, age: int, advance_carbon: bool, *, resample: bool = False) -> None:
        residual = self.initial_heat * detmath.exp(-age / self.cooling_time)
        flux = self.flux * (1 + self.brightening * age) * self.sunlight_multiplier
        escape = 0.13 * self.escape_factor * (1 - detmath.exp(-age / 70.0))
        pressure = self.pressure_at(age)
        heating = self.rock_heat * detmath.exp(-age / self.geothermal_lifetime)
        absorbed = flux * (1 - self.cloud_albedo)
        initial_radiation = self.flux * self.sunlight_multiplier * (1 - self.cloud_albedo) * 340
        rise = initial_radiation * self.brightening
        steam = clamp((absorbed * 340 - 280) / 30)
        moist_exposure = _exposure(initial_radiation, rise, 230, 280, age)
        steam_exposure = _exposure(initial_radiation, rise, 280, 310, age)
        water = max(
            0.0,
            (self.initial_water - self.protected_water) * detmath.exp(-escape)
            - self.escape_factor * (moist_exposure / 650 + steam_exposure / 150),
        )
        if self.survey_water_offset:
            water = max(
                0.0,
                water
                + self.survey_water_offset
                * detmath.exp(-(age - self.carbon_start_tick) / self.atmosphere_lifetime),
            )
        if self.managed_water_anchor is not None:
            anchor = self.managed_water_tick
            base_escape = 0.13 * self.escape_factor * (1 - detmath.exp(-anchor / 70.0))
            lost_moist = moist_exposure - _exposure(initial_radiation, rise, 230, 280, anchor)
            lost_steam = steam_exposure - _exposure(initial_radiation, rise, 280, 310, anchor)
            water = self.managed_water_anchor * detmath.exp(-(escape - base_escape))
            water -= self.escape_factor * (lost_moist / 650 + lost_steam / 150)
            if self.survey_water_offset:
                water += self.survey_water_offset * (
                    detmath.exp(-(age - self.carbon_start_tick) / self.atmosphere_lifetime)
                    - detmath.exp(-(anchor - self.carbon_start_tick) / self.atmosphere_lifetime)
                )
            water = max(0.0, water)
        self.surface_water_inventory = water
        cover = water / (0.18 + water)
        eruption = bisect_right(self.eruptions, age) - 1
        if not resample:
            self.volcanic_release_ppm = self.volcanic_warming_k = 0.0
            if advance_carbon:
                self._advance_carbon(
                    age, pressure, eruption > 0 and self.eruptions[eruption] == age
                )
            else:
                self.stored_volcanic_gas = 0.0
        temperature = (
            255 * detmath.pow(absorbed / 0.7, 0.25)
            + 50 * pressure / (0.45 + pressure)
            + 130 * steam * clamp(water / 0.12) * clamp(pressure / 0.15)
            + self.blanket_heat
            * detmath.exp(-age / self.blanket_lifetime)
            * (0.40 + 2.6 * detmath.exp(-age / 23.0))
            + residual
        )
        ppm = self.atmospheric_carbon_ppm
        temperature += carbon.warming(ppm) + self.survey_temperature_offset
        pressure_access = clamp((pressure - 0.006) / 0.04)
        boiling = 1 / (1 / 373.15 - 0.0002045 * detmath.log(max(0.006, pressure)))
        self.sample_temperature = temperature
        self.sample_boiling_point = boiling
        ice = (
            self.ice_thickness * ((self.protected_water + water) / self.initial_water)
            if self.initial_water > 0
            else 0
        )
        basal_warming = heating * ice * 1000 / 2.5
        circulation = math.sqrt(heating / (0.045 + heating))
        crust_access = clamp(1 - residual / 6)
        area = exposed = production = weathering = runoff_sum = 0.0
        self.suitable_bands = 0
        for i, offset in enumerate(self.temperature_offsets):
            t = temperature + offset
            temperate = clamp((t - 271) / 13) * clamp((360 - t) / 35) * clamp((boiling - t) / 5)
            surface = cover * pressure_access * temperate
            if self.legacy_carbon:
                weathering += surface * detmath.exp(max(-3, min(1.5, (t - 288) / 20)))
            else:
                vapor = clamp((t - boiling + 5) / 5)
                runoff = pressure_access * carbon.liquid_runoff(t, vapor)
                runoff_sum += runoff
                weathering += carbon.rock_reaction(t, runoff)
            frozen = clamp((273.15 - t) / 22)
            basal = clamp((t + basal_warming - self.melt_point) / 22)
            buried = 0.045 * crust_access * frozen * basal * clamp(ice / 5)
            sunlight = clamp(flux * (1 - 0.65 * (i + 0.5) / BANDS))
            local_age = max(0, age - i)
            while self.eruptions[eruption] > local_age:
                eruption -= 1
            vent_pulse = detmath.exp(-(local_age - self.eruptions[eruption]) / 23.0)
            chemical = clamp(circulation * (0.16 + 2.4 * vent_pulse))
            food = self.rock_nutrients * (surface * (0.22 + 0.78 * sunlight) + buried * chemical)
            if food < 0.0001:
                self.band_habitat[i] = self.band_productivity[i] = self.band_surface_share[i] = 0.0
                continue
            self.band_habitat[i] = surface + buried
            self.band_productivity[i] = food / self.band_habitat[i]
            self.band_surface_share[i] = surface / self.band_habitat[i]
            self.suitable_bands |= 1 << i
            area += self.band_habitat[i]
            exposed += surface
            production += food
        # Surveyed coasts already reflect the observed inventory. Scaling them by
        # the fraction of formation water left would expose the same rock twice.
        dry_land = self.opening_land_fraction
        if self.measured_terrain_temperature is None:
            dry_land = 1 - (1 - self.opening_land_fraction) * min(
                1, water / max(0.0001, self.initial_water - self.protected_water)
            )
        if self.legacy_carbon:
            self.weathering_sink = (
                carbon.REFERENCE_FLUX
                * dry_land
                * weathering
                / (BANDS * carbon.REFERENCE_WEATHERING)
                * detmath.pow(ppm / carbon.REFERENCE_PPM, 0.35)
            )
        else:
            ocean = 1 - dry_land
            self.weathering_sink = carbon.wet_rock_sink(
                ppm,
                dry_land,
                ocean * runoff_sum / BANDS,
                dry_land * weathering / BANDS,
                ocean * weathering / BANDS,
                water,
            )
        self.habitable_area = area / BANDS
        self.surface_share = exposed / area if area > 0 else 0.0
        self.productivity = production / area if area > 0 else 0.0
