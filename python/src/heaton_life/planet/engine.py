"""Simulation clock and event ordering. No filesystem, wall clock, or rendering."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import asdict
from typing import Any, cast

from . import (
    asteroid,
    carbon,
    city_food,
    city_nutrition,
    demography,
    dynamics,
    physics,
    societies,
    spatial,
    species,
)
from .dynamics import (
    Biosphere,
    ConnectedBiosphere,
    ModeledSpecies,
    ObservedBiosphere,
    SpeciesBiosphere,
)
from .physics import Environment, MoonConfig, PlanetConfig, RegionalOpening, SpeciesTemplate
from .random import Pcg32
from .summation import ordered_sum
from .types import Comparison, InhabitantDifference, PulsePreview, TurnSuggestion, WorldEvent

MODEL = "0.13.0"
PRACTICE_MODEL = "0.12.0"
PRACTICE_MODELS = (PRACTICE_MODEL, MODEL)
ECOLOGY_MODEL = "0.11.0"
ECOLOGY_MODELS = (ECOLOGY_MODEL, *PRACTICE_MODELS)
CARBON_MODEL = "0.10.0"
CARBON_MODELS = (CARBON_MODEL, *ECOLOGY_MODELS)
NUTRITION_MODEL = "0.9.0"
NUTRITION_MODELS = (NUTRITION_MODEL, *CARBON_MODELS)
SPECIES_MODEL = "0.8.0"
SPECIES_MODELS = (SPECIES_MODEL, *NUTRITION_MODELS)
SPHERE_MODEL = "0.7.0"
SPHERE_MODELS = (SPHERE_MODEL, *SPECIES_MODELS)
DISPERSAL_MODEL = "0.6.0"
DISPERSAL_MODELS = (DISPERSAL_MODEL, *SPHERE_MODELS)
TERRAIN_MODEL = "0.5.0"
TERRAIN_MODELS = (TERRAIN_MODEL, *DISPERSAL_MODELS)
FEEDING_MODEL = "0.4.0"
CULTURE_MODEL = "0.3.0"
PREVIOUS_MODEL = "0.2.0"
LEGACY_MODEL = "0.1.0"
FEEDING_MODELS = (FEEDING_MODEL, *TERRAIN_MODELS)
CULTURE_MODELS = (CULTURE_MODEL, *FEEDING_MODELS)
MODELS = (LEGACY_MODEL, PREVIOUS_MODEL, *CULTURE_MODELS)
SCHEMA = "heaton-planet/1"
MAX_YEAR = 10_000_000_000
MEAN_WAITS = (12_000_000, 1_000_000)
CLASSIC_VARIANTS = ("baseline", "no_cover", "no_learning")
FEEDING_VARIANTS = (*CLASSIC_VARIANTS, "no_exchange", *dynamics.TWO_USES)
VARIANTS = (*FEEDING_VARIANTS, "without_foraging")
CONTROLS = ("stellar_luminosity_solar", "water_inventory", "geological_activity")
EPISODES = (("biosphere", 2_000_000), ("civilization", 5_000_000))


def config_from_dict(data: Mapping[str, Any]) -> PlanetConfig:
    # A deep copy: the catalog caches its parsed recipes, and a config's lists must not be
    # the cache's own, or editing one starter's config would change every later opening.
    fields = deepcopy(dict(data))
    if "moons" in fields:
        fields["moons"] = [MoonConfig(**m) for m in fields["moons"]]
    if fields.get("opening") is not None:
        opening = dict(fields["opening"])
        if opening.get("species") is not None:
            opening["species"] = [SpeciesTemplate(**entry) for entry in opening["species"]]
        fields["opening"] = RegionalOpening(**opening)
    config = PlanetConfig(**fields)
    physics.validate(config)
    return config


def _config_record(config: PlanetConfig) -> dict[str, Any]:
    record = asdict(config)
    if config.water_delivery_spread == 1.55:
        del record["water_delivery_spread"]
    if config.plate_reference_water_km is None:
        del record["plate_reference_water_km"]
    if config.water_reserve_years == 3:
        del record["water_reserve_years"]
    if config.mass_earth == 1:
        del record["mass_earth"]
    if config.terrain_profile is None:
        del record["terrain_profile"]
    if config.opening is None:
        del record["opening"]
    else:
        record["opening"] = {k: v for k, v in record["opening"].items() if v is not None}
        if "species" in record["opening"]:
            record["opening"]["species"] = [
                {k: v for k, v in t.items() if v is not None} for t in record["opening"]["species"]
            ]
    return record


def integer_in(value: object, low: int, high: int, label: str) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be an integer in [{low}, {high}]")
    return value


class Engine:
    """A single reversible rocky-planet history, measured in years since formation.

    Own an engine on one thread. Publish a completed snapshot or a fork when
    another thread or consumer needs an independently mutable world.
    """

    def __init__(
        self,
        config: PlanetConfig | None = None,
        *,
        max_step_years: int | None = None,
        variant: str = "baseline",
        model: str = MODEL,
        lineage_cap: int | None = None,
        spatial_policy: str | None = None,
    ) -> None:
        self._config = deepcopy(config if config is not None else PlanetConfig())
        if model == SPHERE_MODEL and self._config.opening is not None:
            self._config.opening.species = None
        physics.validate(self._config)
        self._initial = deepcopy(self._config)
        if model not in MODELS:
            raise ValueError(f"unknown model version {model!r}")
        available_variants = FEEDING_VARIANTS if model in FEEDING_MODELS else CLASSIC_VARIANTS
        if variant not in available_variants and (model not in PRACTICE_MODELS or variant != "without_foraging"):
            raise ValueError(f"unknown model variant {variant!r} for {model}")
        self.variant = variant
        if self._config.opening is not None and model not in SPHERE_MODELS:
            raise ValueError("regional openings require the spherical model")
        self._model = model
        if max_step_years is None:
            cells = self._config.bands * self._config.sectors
            max_step_years = (
                64_000_000 // cells if model != LEGACY_MODEL and cells > 256 else 1_000_000
            )
        self.max_step_years = integer_in(max_step_years, 1, MAX_YEAR, "max_step_years")
        if lineage_cap is None:
            lineage_cap = 12 if model == LEGACY_MODEL else 128 if model in SPECIES_MODELS else 0
        self._lineage_cap = integer_in(lineage_cap, 0, (1 << 31) - 1, "lineage cap")
        if spatial_policy is None:
            spatial_policy = "legacy" if model == LEGACY_MODEL else "geographic"
        if spatial_policy not in ("geographic", "legacy"):
            raise ValueError(f"unknown spatial policy {spatial_policy!r}")
        if model == LEGACY_MODEL and (lineage_cap != 12 or spatial_policy != "legacy"):
            raise ValueError("model 0.1.0 uses lineage cap 12 and legacy spatial sampling")
        self._spatial_policy = spatial_policy
        self._year = self.age_years = self.opening_year
        self.steps = self.last_dt = 0
        self._bio = dynamics.initial(
            self._config,
            connected=model == CULTURE_MODEL,
            observed=model in FEEDING_MODELS,
            species=model in SPECIES_MODELS,
        )
        if model in CARBON_MODELS:
            self._bio.atmospheric_co2_ppm = carbon.REFERENCE_PPM
        if model in NUTRITION_MODELS:
            city_nutrition.initialize(cast(SpeciesBiosphere, self._bio))
        self._streams = [Pcg32(self._config.seed, seq) for seq in (31, 32)]
        self._next = [self._year + s.wait(m) for s, m in zip(self._streams, MEAN_WAITS)]
        self._moons = list(physics.moon_events(self._config))
        self._events: list[WorldEvent] = []
        self._impacts: list[WorldEvent] = []
        self._since = [-1, -1]
        self._episodes = [False, False]
        self._consumer_since = -1
        self._consumers_established = False
        self._record_moons()
        if self._config.opening is not None:
            dynamics.populate_opening(self._config, cast(ObservedBiosphere, self._bio))
            if self.model in SPECIES_MODELS:
                species.populate(
                    self._config,
                    cast(SpeciesBiosphere, self._bio),
                    self._environment(self._bio, self._year),
                )
            if self.lineage_cap > 0 and len(self._bio.lineages) > self.lineage_cap:
                raise ValueError("opening communities exceed the lineage cap")
            self._record("regional_survey", "INIT")
            self._since[0] = self.age_years - self._config.opening.biosphere_duration_years
            self._observe()

    @property
    def opening_year(self) -> int:
        return self._initial.opening.age_years if self._initial.opening is not None else 0

    @property
    def config(self) -> PlanetConfig:
        return deepcopy(self._config)

    @property
    def model(self) -> str:
        return self._model

    @property
    def lineage_cap(self) -> int:
        return self._lineage_cap

    @property
    def spatial_policy(self) -> str:
        return self._spatial_policy

    @property
    def events(self) -> list[WorldEvent]:
        return deepcopy(self._events)

    @property
    def event_count(self) -> int:
        return len(self._events)

    def events_since(self, index: int) -> list[WorldEvent]:
        return deepcopy(self._events[index:])

    def _environment(self, bio: Biosphere, year: int) -> Environment:
        cover = dynamics.cover(bio)
        if self.variant == "no_cover":
            cover = [0.0] * len(cover)
        formation_water = self._initial.water_inventory if self.model in TERRAIN_MODELS else None
        warming = carbon.warming(bio.atmospheric_co2_ppm)
        if not asteroid.active(self._impacts, year):
            return physics.forcing(self._config, year, cover, formation_water_inventory=formation_water, co2_warming_k=warming)
        light, cooling = asteroid.forcing(self._impacts, year)
        env = physics.forcing(self._config, year, cover, formation_water_inventory=formation_water, co2_warming_k=warming - cooling)
        env.light = [value * light for value in env.light]
        return env

    def _flow(
        self,
        bio: Biosphere,
        start: int,
        end: int,
        extinctions: dict[int, dynamics.ExtinctionBudget] | None = None,
        population_losses: dict[int, tuple[str, float]] | None = None,
        *,
        record_practice: bool = True,
        impact_cutoffs: set[int] | None = None,
    ) -> None:
        if end > start:
            env = self._environment(bio, start + (end - start) // 2)
            if asteroid.active(self._impacts, start):
                asteroid.winter(bio, env, self._impacts, start, end, impact_cutoffs)
            dynamics.evolve(
                self._config,
                bio,
                env,
                end - start,
                self.variant,
                exact_geology=self.model in TERRAIN_MODELS,
                linear_dispersal=self.model in DISPERSAL_MODELS,
                spherical_dispersal=self.model in SPHERE_MODELS,
                extinctions=extinctions,
                population_losses=population_losses,
                ecology=self.model in ECOLOGY_MODELS,
                practices=self.model in PRACTICE_MODELS,
                end_year=end,
                record_practice=record_practice,
            )
            if bio.atmospheric_co2_ppm is not None:
                bio.atmospheric_co2_ppm = carbon.advance(
                    self._config, env, bio.atmospheric_co2_ppm, end - start, calibrated=self.model == MODEL
                )
            if isinstance(bio, SpeciesBiosphere) and bio.prey_composition is not None:
                city_food.account_food_interval(bio, end - start)

    def _view(self) -> Biosphere:
        if self.age_years == self._year:
            return self._bio
        bio = deepcopy(self._bio)
        self._flow(bio, self._year, self.age_years, record_practice=False)
        return bio

    @property
    def biosphere(self) -> Biosphere:
        return deepcopy(self._view())

    @property
    def species(self) -> list[ModeledSpecies]:
        """All modeled species, including extinct records, at the displayed age."""
        if self.model not in SPECIES_MODELS:
            return []
        return deepcopy(cast(list[ModeledSpecies], self._view().lineages))

    @property
    def civilizations(self) -> list[demography.Civilization]:
        """Dated societies, including collapsed ones, with territorial and material attribution."""
        if self.model not in SPECIES_MODELS:
            return []
        return deepcopy(cast(SpeciesBiosphere, self._view()).civilizations)

    @property
    def intelligent_population(self) -> float | None:
        """Total modeled individuals in living intelligent species, including independent people."""
        return (
            species.total_population(cast(SpeciesBiosphere, self._view()))
            if self.model in SPECIES_MODELS
            else None
        )

    @property
    def environment(self) -> Environment:
        return self._environment(self._view(), self.age_years)

    def _next_boundary(self) -> int:
        step = min(self.max_step_years, 250_000 if dynamics.active(self._bio) else 1_000_000)
        limit = min(self._year + step, *self._next)
        if asteroid.active(self._impacts, self._year):
            limit = min(limit, self._year + 1)
        for year, _, _ in self._moons:
            if self._year < year < limit:
                limit = year
        if isinstance(self._bio, SpeciesBiosphere) and self._config.water_inventory == 0:
            limit = demography.dry_boundary(self._bio, self._year, limit)
        return (
            societies.next_boundary(
                self._bio, self._year, limit, check_food=self._config.water_inventory > 0
            )
            if isinstance(self._bio, SpeciesBiosphere)
            else limit
        )

    def _record(
        self,
        kind: str,
        rule: str,
        *,
        cell: int = -1,
        subject: str = "",
        before: float | None = None,
        after: float | None = None,
        fraction: float | None = None,
        cause: str | None = None,
    ) -> WorldEvent:
        event: WorldEvent = {
            "year": self._year,
            "kind": kind,
            "rule": rule,
            "cell": cell,
            "subject": subject,
            "before": before,
            "after": after,
        }
        if cause is not None:
            event["cause"] = cause
        if fraction is not None:
            event["fraction"] = fraction
        self._events.append(event)
        return event

    def _record_moons(self) -> None:
        for year, kind, moon_id in self._moons:
            if year == self._year:
                self._record(kind, "R01", subject=moon_id)

    def _observe(self) -> None:
        m = dynamics.metrics(self._bio)
        conditions = (
            m["biomass"] >= 0.002 and m["occupied_fraction"] >= 0.10,
            m["built_fraction"] >= 0.20,
        )
        for i, (name, duration) in enumerate(EPISODES):
            if conditions[i] and self._since[i] < 0:
                self._since[i] = self._year
            if not conditions[i]:
                self._since[i] = -1
            attained = conditions[i] and self._year - self._since[i] >= duration
            if attained != self._episodes[i]:
                measure = m["biomass" if i == 0 else "built_fraction"]
                self._record(name + ("_established" if attained else "_lost"), "OBS", after=measure)
            self._episodes[i] = attained
        if self.model in FEEDING_MODELS:
            share = dynamics.recent_grazing_share(cast(ObservedBiosphere, self._bio))
            if share >= 0.20 and m["biomass"] >= 0.002:
                if self._consumer_since < 0:
                    self._consumer_since = self._year
            else:
                self._consumer_since = -1
            attained = self._consumer_since >= 0 and self._year - self._consumer_since >= 2_000_000
            if attained != self._consumers_established:
                self._record(
                    "consumers_established" if attained else "consumers_lost", "OBS", after=share
                )
            self._consumers_established = attained

    def _accept(self, end: int, scheduled: bool = True) -> None:
        live = [lineage for lineage in self._bio.lineages if not lineage.extinct]
        start = self._year
        extinctions: dict[int, dynamics.ExtinctionBudget] = {}
        population_losses: dict[int, tuple[str, float]] = {}
        impact_cutoffs: set[int] | None = set() if asteroid.active(self._impacts, start) else None
        self._flow(
            self._bio,
            start,
            end,
            extinctions if self.model in SPHERE_MODELS else None,
            population_losses if self.model in SPECIES_MODELS else None,
            impact_cutoffs=impact_cutoffs,
        )
        self._year = self.age_years = end
        self.last_dt = end - start
        self.steps += 1
        for lineage in live:
            if lineage.extinct:
                entry = self._record("lineage_extinct", "R06", subject=str(lineage.id))
                if lineage.id in extinctions:
                    extinctions[lineage.id].describe(entry)
                if lineage.id in population_losses:
                    entry["cause"], entry["population_before"] = population_losses[lineage.id]
                    entry["population_after"] = 0.0
                if impact_cutoffs is not None and lineage.id in impact_cutoffs:
                    entry["cause"] = "impact_winter"
        if scheduled:
            self._record_moons()
            for i, kind in enumerate(("origin", "mutation")):
                if self._next[i] != end:
                    continue
                stream = self._streams[i]
                if self.spatial_policy == "legacy":
                    cell = int(stream.uniform() * (self._config.bands * self._config.sectors))
                else:
                    cell = spatial.proposal_cell(
                        stream.next_word(), self._config.bands, self._config.sectors
                    )
                draws = [stream.uniform() for _ in range(4)]
                result = dynamics.proposal(
                    self._config,
                    self._bio,
                    self._environment(self._bio, end),
                    cell,
                    kind,
                    draws,
                    end,
                    self.lineage_cap,
                    ecology=self.model in ECOLOGY_MODELS,
                )
                if result:
                    lineage = self._bio.lineages[-1]
                    self._record(
                        result,
                        "R03" if i == 0 else "R06",
                        cell=cell,
                        subject=str(lineage.id),
                        before=float(lineage.parent_id),
                        after=lineage.biomass[cell],
                    )
                    if (
                        isinstance(lineage, ModeledSpecies)
                        and lineage.species.intelligent_year == end
                    ):
                        self._record(
                            "species_intelligent", "SP", cell=cell, subject=str(lineage.id)
                        )
                self._next[i] += stream.wait(MEAN_WAITS[i])
        if isinstance(self._bio, SpeciesBiosphere):
            societies.observe(
                self._config,
                self._bio,
                end,
                lambda kind, identifier, cell, cause: self._record(
                    kind, "SP", cell=cell, subject=str(identifier), cause=cause
                ),
                ecology=self.model in ECOLOGY_MODELS,
            )
        self._observe()

    def advance_to(
        self,
        year: int,
        *,
        max_steps: int | None = None,
        should_stop: Callable[[], str | None] | None = None,
        on_step: Callable[[Engine], None] | None = None,
        stop_event: str | None = None,
    ) -> str:
        """Advance to a year or named event. Budget checks are between accepted steps."""
        integer_in(year, self.age_years, MAX_YEAR, "target year")
        if max_steps is not None:
            integer_in(max_steps, 0, (1 << 63) - 1, "max_steps")
        initial_steps = self.steps
        while self.age_years < year:
            reason = should_stop() if should_stop else None
            if reason:
                return reason
            boundary = self._next_boundary()
            if boundary > year:
                self.age_years = year
                break
            if max_steps is not None and self.steps - initial_steps >= max_steps:
                return "step_budget"
            old_count = len(self._events)
            self._accept(boundary)
            if on_step:
                on_step(self)
            if stop_event and any(e["kind"] == stop_event for e in self._events[old_count:]):
                return "milestone"
        return "horizon"

    def advance_by(
        self,
        years: int,
        *,
        max_steps: int | None = None,
        should_stop: Callable[[], str | None] | None = None,
        on_step: Callable[[Engine], None] | None = None,
        stop_event: str | None = None,
    ) -> str:
        """Advance relative to the displayed year with the same stop conditions as advance_to."""
        integer_in(years, 0, MAX_YEAR - self.age_years, "turn length")
        return self.advance_to(
            self.age_years + years,
            max_steps=max_steps,
            should_stop=should_stop,
            on_step=on_step,
            stop_event=stop_event,
        )

    def fork(self) -> Engine:
        """Copy the complete history, including pending stochastic draws."""
        return Engine.restore(self.snapshot())

    @property
    def carbon_cycle_enabled(self) -> bool:
        return self._bio.atmospheric_co2_ppm is not None

    def with_carbon_cycle(self) -> Engine:
        """Start the carbon cycle on an independent continuation at the displayed age."""
        branch = self.fork()
        if not branch.carbon_cycle_enabled:
            branch._enable_carbon_cycle()
        return branch

    def _enable_carbon_cycle(self) -> None:
        if self.age_years > self._year:
            self._accept(self.age_years, scheduled=False)
        self._bio.atmospheric_co2_ppm = carbon.REFERENCE_PPM
        self._record("carbon_cycle_enabled", "MODEL")

    def with_city_nutrition(self) -> Engine:
        """Start measuring city food on an independent continuation of a species world."""
        branch = self.fork()
        if branch.model not in NUTRITION_MODELS:
            branch._enable_city_nutrition()
        return branch

    def _enable_city_nutrition(self) -> None:
        if self.model != SPECIES_MODEL:
            raise ValueError("food records require a species-model world")
        if self.age_years > self._year:
            self._accept(self.age_years, scheduled=False)
        self._model = NUTRITION_MODEL
        bio = cast(SpeciesBiosphere, self._bio)
        city_nutrition.initialize(bio)
        for city in bio.civilizations:
            city_food.initialize_city_food(city, len(bio.resource))
        self._record("nutrition_upgrade", "MODEL")

    def preview_intervention(self, control: str, value: float) -> Engine:
        """Apply a global control to an independent fork for inspection or continuation."""
        branch = self.fork()
        branch.intervene(control, value)
        return branch

    def metrics_at(self, year: int) -> dict[str, float]:
        """Replay recorded actions through the requested year and measure that world."""
        integer_in(year, 0, self.age_years, "history year")
        return self.metrics() if year == self.age_years else self.rewind_to(year).metrics()

    def rewind_to(self, year: int, *, before_actions: bool = False) -> Engine:
        """Return an independent branch at an earlier year, replaying recorded player actions."""
        integer_in(year, self.opening_year, self.age_years, "rewind year")
        if type(before_actions) is not bool:
            raise ValueError("before_actions must be a boolean")
        return self._replay_to(year, before_actions=before_actions)

    def _replay_to(
        self, year: int, *, before_actions: bool = False, omit: WorldEvent | None = None
    ) -> Engine:
        upgraded = any(e["kind"] == "nutrition_upgrade" and e["rule"] == "MODEL" for e in self._events)
        branch = Engine(
            self._initial,
            model=SPECIES_MODEL if upgraded else self.model,
            variant=self.variant,
            max_step_years=self.max_step_years,
            lineage_cap=self.lineage_cap,
            spatial_policy=self.spatial_policy,
        )
        for event in self._events:
            if event["kind"] == "carbon_cycle_enabled" and event["year"] <= year:
                branch.advance_to(event["year"])
                branch._enable_carbon_cycle()
                continue
            if event["kind"] == "nutrition_upgrade" and event["year"] <= year:
                branch.advance_to(event["year"])
                branch._enable_city_nutrition()
                continue
            if event["rule"] != "EXT" or event is omit:
                continue
            if event["kind"] not in ("intervention", "geological_pulse", "regional_pulse", "chicxulub_impact"):
                raise ValueError(f"unknown external action {event['kind']!r}")
            if event["year"] > year or (before_actions and event["year"] == year):
                continue
            branch.advance_to(event["year"])
            if event["kind"] == "chicxulub_impact":
                branch.chicxulub_impact(event["cell"])
            elif event["kind"] == "geological_pulse":
                branch.geological_pulse(event["cell"], event["fraction"])
            elif event["kind"] == "regional_pulse":
                branch.regional_pulse(event["cell"], event["fraction"])
            else:
                branch.intervene(event["subject"], cast(float, event["after"]))
        branch.advance_to(year)
        return branch

    def compare_inhabitants(self, alternative: Engine) -> list[InhabitantDifference]:
        """Compare named species and societies at the same age, using their ancestry."""
        from .species import compare_inhabitants

        if self.model not in SPECIES_MODELS or alternative.model not in SPECIES_MODELS:
            return []
        return compare_inhabitants(
            cast(SpeciesBiosphere, self._view()),
            cast(SpeciesBiosphere, alternative._view()),
            self.opening_year if self._initial.opening is not None else None,
            alternative.opening_year if alternative._initial.opening is not None else None,
        )

    def untouched_comparison(self) -> Comparison:
        """Compare this age with a replay omitting only the most recent external action."""
        from .player_actions import compare_outcomes

        action = next((e for e in reversed(self._events) if e["rule"] == "EXT"), None)
        if action is None:
            raise ValueError("Make an intervention before comparing its outcome.")
        untouched = self._replay_to(self.age_years, omit=action)
        return compare_outcomes(self, untouched, action)

    def suggest_turn(self) -> TurnSuggestion:
        bio = self._view()
        if dynamics.active(bio):
            m = dynamics.metrics(bio)
            years, reason = (
                (10_000, "construction") if m["built_fraction"] > 0 else (250_000, "ecology")
            )
        else:
            years, reason = 10_000_000, "geology"
        for year, _, _ in self._moons:
            if self.age_years < year < self.age_years + years:
                years, reason = year - self.age_years, "moon_boundary"
        return {"years": min(years, MAX_YEAR - self.age_years), "reason": reason}

    def intervene(self, control: str, value: float) -> None:
        if control not in CONTROLS or isinstance(value, bool) or not math.isfinite(value):
            raise ValueError("unknown control or invalid value")
        candidate = deepcopy(self._config)
        setattr(candidate, control, value)
        physics.validate(candidate)
        before = getattr(self._config, control)
        if self.model != LEGACY_MODEL and before == value:
            return
        if self.age_years > self._year:
            self._accept(self.age_years, scheduled=False)
        self._config = candidate
        self._record("intervention", "EXT", subject=control, before=before, after=value)

    def geological_pulse(self, cell: int, fraction: float) -> None:
        """Release a fraction of one region's bound rock into its available resource."""
        if self.model not in CULTURE_MODELS:
            raise ValueError("regional geological pulses require model 0.3.0 or later")
        integer_in(cell, 0, self._config.bands * self._config.sectors - 1, "pulse region")
        if type(fraction) not in (float, int) or not 0 <= fraction <= 1:
            raise ValueError("pulse fraction must be finite and in [0, 1]")
        if fraction == 0:
            return
        before = self._view().rock[cell]
        after = before - before * fraction
        if after >= before:
            return
        if self.age_years > self._year:
            self._accept(self.age_years, scheduled=False)
        self._bio.rock[cell] = after
        self._bio.resource[cell] += before - after
        self._record(
            "geological_pulse",
            "EXT",
            cell=cell,
            subject="rock_to_resource",
            before=before,
            after=after,
            fraction=fraction,
        )

    def preview_regional_pulse(self, cell: int, fraction: float = 0.25) -> PulsePreview:
        """Show the geographic area and donor-limited release without changing the world."""
        from .player_actions import pulse_plan

        return pulse_plan(self, cell, fraction)[0]

    def regional_pulse(self, cell: int, fraction: float = 0.25) -> PulsePreview:
        """Apply the previewed geographic release and log one replayable external action."""
        from .player_actions import pulse_plan

        preview, transfers = pulse_plan(self, cell, fraction)
        if not transfers:
            return preview
        if self.age_years > self._year:
            self._accept(self.age_years, scheduled=False)
        for i, amount in transfers:
            self._bio.rock[i] -= amount
            self._bio.resource[i] += amount
        self._record(
            "regional_pulse",
            "EXT",
            cell=cell,
            subject="rock_to_resource",
            before=preview["available_rock"],
            after=preview["available_rock"] - preview["released"],
            fraction=fraction,
        )
        return preview

    def chicxulub_impact(self, cell: int) -> WorldEvent:
        """Strike a region at the displayed planet age and begin a short impact winter."""
        integer_in(cell, 0, len(self._bio.resource) - 1, "impact region")
        if self.age_years != self._year:
            self._accept(self.age_years, scheduled=False)
        env = self._environment(self._bio, self._year)
        food = asteroid.standing_food(self._bio)
        event = self._record("chicxulub_impact", "EXT", cell=cell, subject="asteroid", before=ordered_sum(food) / len(food))
        event["impact_food_before"] = food
        count = asteroid.animal_count(self._bio)
        if count is not None:
            event["population_before"] = count
        asteroid.strike(self._config, self._bio, env, cell)
        self._impacts.append(event)
        event["after"] = ordered_sum(asteroid.standing_food(self._bio)) / len(food)
        count = asteroid.animal_count(self._bio)
        if count is not None:
            event["population_after"] = count
        event["cause"] = ("The impact struck this region. Dust blocks sunlight worldwide. As producers lose light, "
                          "less food remains for animals. The dust thins and temperatures recover over the following years.")
        if isinstance(self._bio, SpeciesBiosphere):
            societies.observe(self._config, self._bio, self._year,
                              lambda kind, identifier, region, cause: self._record(
                                  kind, "SP", cell=region, subject=str(identifier), cause=cause),
                              ecology=self.model in ECOLOGY_MODELS)
        self._observe()
        return deepcopy(event)

    def metrics(self) -> dict[str, float]:
        bio = self._view()
        env = self._environment(bio, self.age_years)
        m = dynamics.metrics(bio)
        concentration = bio.atmospheric_co2_ppm
        if concentration is not None:
            volcanic, weathering = carbon.fluxes(
                self._config, env, concentration, calibrated=self.model == MODEL
            )
            film = min(0.005, 0.1 * self._config.water_inventory) + 1e-7
            ocean_ice = [ice for ice, depth in zip(env.ice_fraction, env.water_depth_km) if depth > film]
            if ocean_ice:
                m["mean_ocean_ice_fraction"] = ordered_sum(ocean_ice) / len(ocean_ice)
            m.update(
                atmospheric_co2_ppm=concentration,
                volcanic_co2_ppm_per_myr=volcanic,
                weathering_co2_ppm_per_myr=weathering,
                co2_warming_k=carbon.warming(concentration),
                mean_ice_fraction=ordered_sum(env.ice_fraction) / len(env.ice_fraction),
            )
        if self.model in CULTURE_MODELS:
            m.update(dynamics.culture_metrics(cast(ConnectedBiosphere, bio)))
        if self.model in FEEDING_MODELS:
            m.update(
                dynamics.feeding_metrics(cast(ObservedBiosphere, bio)),
                consumers_established=self._consumers_established,
            )
            if self.model in TERRAIN_MODELS:
                m["sustained_grazing"] = self._consumers_established
        m.update(
            age_years=self.age_years,
            steps=self.steps,
            last_dt_years=self.last_dt,
            temperature_min_k=min(env.temperature_k),
            temperature_max_k=max(env.temperature_k),
            temperature_mean_k=ordered_sum(env.temperature_k) / len(env.temperature_k),
            mean_liquid_access=ordered_sum(env.wet) / len(env.wet),
            biosphere_established=self._episodes[0],
            civilization_established=self._episodes[1],
        )
        if isinstance(bio, SpeciesBiosphere):
            m.update(
                intelligent_population=species.total_population(bio),
                intelligent_species=ordered_sum(
                    not l.extinct and l.species.intelligent_year >= 0
                    for l in cast(list[ModeledSpecies], bio.lineages)
                ),
                active_civilizations=ordered_sum(s.collapse_year < 0 for s in bio.civilizations),
            )
        return m

    def snapshot(self) -> dict[str, Any]:
        biosphere = asdict(self._bio)
        if biosphere["atmospheric_co2_ppm"] is None:
            del biosphere["atmospheric_co2_ppm"]
        if self.model in SPECIES_MODELS:
            if biosphere["prey_composition"] is None:
                del biosphere["prey_composition"]
            for lineage in biosphere["lineages"]:
                for key in ("population", "food_partner", "food_rates", "foraging", "regional_capacity_scale"):
                    if lineage["species"][key] is None:
                        del lineage["species"][key]
            for city in biosphere["civilizations"]:
                for key in ("food_observed_years", "food_surplus_years", "surveyed_capabilities"):
                    if city[key] is None:
                        del city[key]
        state = {
            "schema": SCHEMA,
            "model": self.model,
            "variant": self.variant,
            "initial_config": _config_record(self._initial),
            "config": _config_record(self._config),
            "age_years": self.age_years,
            "anchor_year": self._year,
            "max_step_years": self.max_step_years,
            "steps": self.steps,
            "last_dt": self.last_dt,
            "biosphere": biosphere,
            "next_proposals": list(self._next),
            "rng_states": [f"{s.state:016x}" for s in self._streams],
            "episode_starts": list(self._since),
            "episodes": list(self._episodes),
            "events": self.events,
        }
        if self.model != LEGACY_MODEL:
            state.update(lineage_cap=self.lineage_cap, spatial_policy=self.spatial_policy)
        if self.model in FEEDING_MODELS:
            state.update(
                consumer_since=self._consumer_since,
                consumers_established=self._consumers_established,
            )
        return state

    @classmethod
    def restore(cls, data: Mapping[str, Any]) -> Engine:
        from .validation import validate_snapshot_state

        model = data["model"]
        if model not in MODELS or data["schema"] != SCHEMA:
            raise ValueError("unsupported model or checkpoint schema")
        lineage_cap, spatial_policy = data.get("lineage_cap"), data.get("spatial_policy")
        if model != LEGACY_MODEL and (lineage_cap is None or spatial_policy is None):
            raise ValueError("checkpoint requires an explicit lineage cap and spatial policy")
        if data["max_step_years"] is None:
            raise ValueError("checkpoint requires its recorded maximum timestep")
        current_config = config_from_dict(data["config"])
        physics.validate(current_config)
        engine = cls(
            config_from_dict(data["initial_config"]),
            max_step_years=data["max_step_years"],
            variant=data["variant"],
            model=model,
            lineage_cap=lineage_cap,
            spatial_policy=spatial_policy,
        )
        engine._config = current_config
        if engine._initial.terrain_profile != engine._config.terrain_profile:
            raise ValueError("terrain profile must match the formation configuration")
        if engine._initial.opening != engine._config.opening or (
            engine._initial.opening is not None
            and (engine._initial.bands, engine._initial.sectors)
            != (engine._config.bands, engine._config.sectors)
        ):
            raise ValueError("the initial regional survey must match in both configurations")
        engine._year = integer_in(data["anchor_year"], engine.opening_year, MAX_YEAR, "anchor year")
        engine.age_years = integer_in(data["age_years"], engine._year, MAX_YEAR, "view year")
        engine.steps = integer_in(data["steps"], 0, (1 << 63) - 1, "steps")
        engine.last_dt = integer_in(data["last_dt"], 0, engine._year, "last_dt")
        engine._bio = dynamics.load_biosphere(
            deepcopy(data["biosphere"]),
            connected=model == CULTURE_MODEL,
            observed=model in FEEDING_MODELS,
            species=model in SPECIES_MODELS,
        )
        if isinstance(engine._bio, SpeciesBiosphere) and (
            (model in NUTRITION_MODELS) != (engine._bio.prey_composition is not None)
        ):
            raise ValueError("food records disagree with the checkpoint model")
        validate_snapshot_state(
            engine._config,
            engine._bio,
            engine._year,
            engine.lineage_cap,
            engine.variant,
            spherical_contacts=model in SPHERE_MODELS,
            practices=model in PRACTICE_MODELS,
        )
        if model in FEEDING_MODELS:
            start = integer_in(
                data.get("consumer_since"), -1, engine._year, "consumer episode start"
            )
            established = data.get("consumers_established")
            if type(established) is not bool or established != (
                start >= 0 and engine._year - start >= 2_000_000
            ):
                raise ValueError("invalid consumer episode state")
            engine._consumer_since, engine._consumers_established = start, established
        engine._next = list(data["next_proposals"])
        engine._since = list(data["episode_starts"])
        engine._episodes = list(data["episodes"])
        for values in (engine._next, data["rng_states"], engine._since, engine._episodes):
            if len(values) != 2:
                raise ValueError(
                    "checkpoint must carry two candidate streams and two episode clocks"
                )
        for i, word in enumerate(data["rng_states"]):
            if (
                not isinstance(word, str)
                or len(word) != 16
                or any(c not in "0123456789abcdefABCDEF" for c in word)
            ):
                raise ValueError("invalid PCG32 word")
            engine._streams[i].state = int(word, 16)
            integer_in(engine._next[i], engine._year + 1, (1 << 63) - 1, "next proposal")
            integer_in(engine._since[i], -1, engine._year, "episode start")
            if type(engine._episodes[i]) is not bool or (
                engine._episodes[i] and engine._since[i] < 0
            ):
                raise ValueError("invalid episode state")
        events = data["events"]
        if not isinstance(events, list):
            raise ValueError("checkpoint events must be an ordered list")  # noqa: TRY004 - invalid wire data
        previous_year = engine.opening_year
        upgraded = False
        carbon_enabled = False
        for event in events:
            year = event.get("year") if isinstance(event, dict) else None
            previous_year = integer_in(year, previous_year, engine.age_years, "event year")
            if event["kind"] == "carbon_cycle_enabled":
                if (carbon_enabled or model in CARBON_MODELS or event["rule"] != "MODEL"
                    or previous_year > engine._year):
                    raise ValueError("invalid carbon-cycle transition")
                carbon_enabled = True
            elif event["kind"] == "nutrition_upgrade" or event["rule"] == "MODEL":
                if (upgraded or model != NUTRITION_MODEL or event["kind"] != "nutrition_upgrade"
                    or event["rule"] != "MODEL" or previous_year > engine._year):
                    raise ValueError("invalid food-model transition")
                upgraded = True
        concentration = engine._bio.atmospheric_co2_ppm
        if (model in CARBON_MODELS or carbon_enabled) != (concentration is not None):
            raise ValueError("carbon inventory disagrees with the checkpoint history")
        if concentration is not None and (type(concentration) not in (int, float)
                                          or not carbon.MIN_PPM <= concentration <= carbon.MAX_PPM):
            raise ValueError("invalid atmospheric CO2 concentration")
        engine._events = deepcopy(events)
        for event in engine._events:
            if event["kind"] != "chicxulub_impact":
                continue
            food = event.get("impact_food_before")
            if (event["rule"] != "EXT" or event["year"] > engine._year or type(event["cell"]) is not int
                or not 0 <= event["cell"] < len(engine._bio.resource) or not isinstance(food, list)
                or len(food) != len(engine._bio.resource)
                or any(type(x) not in (float, int) or not math.isfinite(x) or x < 0 for x in food)):
                raise ValueError("invalid asteroid impact history")
            engine._impacts.append(event)
        if min(engine._next) <= engine._year or engine.age_years >= engine._next_boundary():
            raise ValueError("checkpoint crosses a pending boundary")
        return engine
