"""Initialize the ordinary ecology and workshops from a dated regional observation."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from .. import dynamics, physics, species
from ..demography import GROUPS, SURVEY_CAPABILITIES
from ..summation import ordered_sum
from .climate import ClimateLog
from .crafts import PlanetsRegionalPort
from .habitat import MILLION
from .industry import PlanetsIndustry
from .inheritance import PlanetsInheritance, PlanetsInheritanceTrait
from .microbes import FOUNDER


def open_survey(world, config):
    opening = config.opening
    if opening.species is None:
        T = physics.SpeciesTemplate
        opening = replace(
            opening,
            species=[
                T("Aquatic producers", "Algae", "producer", habit="marine"),
                T("Land producers", "Plants", "producer", habit="land"),
                T("Aquatic grazers", "Invertebrates", "consumer", habit="marine"),
                T("Land grazers", "Invertebrates", "consumer", habit="land"),
                T(
                    "Settlement inhabitants",
                    "Mammals",
                    "settlement",
                    habit="land",
                    intelligent=True,
                ),
            ],
        )
        config = replace(config, opening=opening)
    source = dynamics.initial(config, observed=True, species=True)
    dynamics.populate_opening(config, source)
    measured = physics.forcing(
        config,
        opening.age_years,
        dynamics.cover(source),
        formation_water_inventory=config.water_inventory,
    )
    world.age_years = opening.age_years
    world.last_tick = world.age_years // MILLION
    world.habitat.anchor_survey(config, measured, world.last_tick)
    world.previous_area[:] = world.habitat.band_habitat
    world.previous_quality[:] = world.habitat.band_productivity
    world.occupied_bands = world.habitat.suitable_bands
    if world.occupied_bands:
        world.habitable_year = world.age_years
    _open_food_web(world, config, source, measured)
    world.microbe = world.microbes.bacteria.stock + world.microbes.archaea.stock
    world.microbial_branch = world.microbe > 0
    if world.microbial_branch:
        world.microbial_year = world.age_years
        world.living_habitat_myr = opening.biosphere_duration_years // MILLION
        if world.living_habitat_myr >= 100:
            world.sustained_year = world.age_years
    groups = {lineage.species.group for lineage in source.lineages}
    if groups - {"Bacteria", "Archaea"}:
        world.compartment_founder = FOUNDER
        world.compartment = 2 * FOUNDER
        world.qualified_complex_cells = world.reproducing_compartments = True
        world.complex_cells_year = world.age_years
        world.oxidant = 0.5
    if groups.intersection((*GROUPS[6:], "Plants")):
        world.tissue_founder = FOUNDER
        world.feeders, world.supports = 2 * FOUNDER * 0.6, 2 * FOUNDER * 0.4
        world.reproducing_tissue = world.tissue_parent_qualified = True
        world.complex_multicellularity_year = world.age_years
    world._biosphere_samples.clear()
    world._record_biosphere(world.age_years)
    world._schedule_census()
    world._climate_log = ClimateLog(config, world)
    world._reserves.sync(world, world.age_years)
    world._schedule_workshops(world.age_years)


def _open_food_web(world, config, source, measured):
    opening = config.opening
    web = world.food_web
    web.year = world.age_years
    web.waterline = web.last_waterline = web.terrain.waterline(
        world.habitat.surface_water_inventory
    )
    web.exposed[:] = web.last_exposed[:] = world.habitat.band_surface_share
    # Farms can be active before the next ecology update.
    flux = web.initial_flux * (1 + web.brightening * world.habitat.sampled_tick)
    for i in range(web.region_count):
        web.update_land_climate(i, world.habitat, flux)
    dedicated = {entry.group for entry in opening.species if entry.intelligent}
    basal = dict(
        zip(("Bacteria", "Archaea", "Protists", "Fungi"), world.microbes.populations, strict=True)
    )
    templates = {
        (entry.group, entry.name): (3_000_001 + i, entry) for i, entry in enumerate(opening.species)
    }
    # Keep ocean habitat independent of the temperature of the air above sea ice.
    land_growth = [
        None if web.depth_at(i) > 0 else web.local_plant_recovery_rate(i, world.habitat)
        for i in range(web.region_count)
    ]
    species.populate(config, source, measured, land_growth=land_growth)
    initialized, rows = set(), []
    for lineage in source.lineages:
        rec = lineage.species
        species_id, template = templates[rec.group, rec.name]
        stock = np.asarray(lineage.biomass) / web.region_count
        if rec.group in basal:
            member = basal[rec.group]
            if member.stock == 0:
                member.found(web.year)
                member.stock = 0
            member.stock += ordered_sum(float(x) for x in stock)
            member.check(web.year)
            continue
        slot = -1
        if rec.group == "Algae":
            pop = web.algae
        elif rec.group == "Plants":
            pop = web.shore.plants.population
        elif rec.group == "Fish" or (rec.group == "Invertebrates" and template.habit == "marine"):
            if rec.group == "Invertebrates" and not template.intelligent:
                pop = web.grazers
            else:
                slot = 1 if rec.group == "Fish" else 0
                hunter = web.hunters[slot]
                pop = hunter.population
                if pop not in initialized:
                    hunter.species_id = species_id
        else:
            animal = next(a for a in web.diversity.animals if a.group == rec.group)
            if not template.intelligent and rec.group in dedicated:
                if web.inheritance is None:
                    web.inheritance = PlanetsInheritance(
                        web.region_count, web.history_seed, web.hunters, web.diversity.animals
                    )
                animal = web.inheritance.animals[animal.culture_slot]
                if animal.inheritance_trait is None:
                    base = animal.basal_capacity
                    animal.inheritance_trait = PlanetsInheritanceTrait(
                        parent_capacity=base, capacity=base, year=web.year
                    )
            pop = animal.population
            slot = animal.culture_slot
            if pop not in initialized:
                animal.species_id = species_id
        initialized.add(pop)
        pop.stock += stock
        rows.append((template, species_id, pop, stock, slot))
    for pop in initialized:
        pop.births = 1
        pop.present[:] = pop.established[:] = pop.ever[:] = pop.stock > 0
        pop.raw_occupied = pop.count = pop.peak_count = int(np.count_nonzero(pop.present))
        pop.established_this_origin = pop.count > 0
        pop.established_year = web.year
    culture = web.societies
    for template, species_id, pop, stock, slot in rows:
        web.demography.seed_survey(pop, species_id, template, stock)
        if (not template.society and not template.society_names) or slot < 0:
            continue
        capabilities = template.society_capabilities or []
        level = next(
            (i for i, key in enumerate(SURVEY_CAPABILITIES) if key not in capabilities),
            len(SURVEY_CAPABILITIES),
        )
        for region in np.flatnonzero((stock > 0) & (np.asarray(opening.settlement_density) > 0)):
            i = int(region)
            affiliation = template.society
            if template.regional_societies is not None:
                index = template.regional_societies[i]
                affiliation = template.society_names[index - 1] if index else None
            site = culture.add(
                slot * web.region_count + i, i, species_id, template.group, survey_name=affiliation
            )
            site.stock = float(stock[i])
            site.local_level = min(3, max(1, level))
            site.working_tool_uses = 2
            site.successful_teams = 2 if level >= 2 else 0
            site.productive_harvests = 2 if level >= 3 else 0
            site.managed_crop = template.habit != "marine"
            site.trained_helpers = 0.15 * site.stock
            site.apprentices = 0.02 * site.stock
            if level >= 3:
                site.apprentices = (0.006 + 0.004 * opening.settlement_density[i]) * site.stock
                site.nursery = 0.4 * site.stock
                site.reserve = 0.8 * site.stock
                site.managed_harvest = 0.12 * site.stock
                relief = web.stone_trial.relief[i]
                site.mineral_access = relief / (0.25 + relief)
                site.cooperative_catch = 0.12 * site.stock
            site.industry._message_shift_year = web.year
            _open_workshop(site, level)
            culture.report(
                web.year, site, site.local_level, "Settlement recorded at the opening survey."
            )
    # Record governing settlements first so their durable founding IDs stay stable.
    for template, species_id, _, _, slot in rows:
        mixed = {}
        for row in template.regional_society_populations or ():
            mixed.setdefault(row["region"], []).append(row)
        for region, entries in sorted(mixed.items()):
            site = culture.at(slot * web.region_count + region)
            if site is None or site.species_id != species_id:
                raise ValueError("surveyed civic counts need a living settlement")
            culture.open_civic_population(site, template, entries)
    for site in culture.settlements:
        for n in web.neighbors[site.region]:
            if n > site.region and (peer := culture.site_in_region(site, n)) is not None:
                PlanetsIndustry.operate_district_link(site.industry, peer.industry)
    for site in culture.settlements:
        level = site.industry.finish() if site.local_level >= 3 else site.local_level
        culture.report(
            web.year, site, level, "Surveyed residents operate the settlement’s equipment."
        )
        site.renew_farming(
            web.year,
            surveyed=True,
            peer=culture.site_in_region(site, site.industry.last_packet_peer),
        )
        culture.current_level = max(culture.current_level, level)
    culture.spaceflight.refresh(web.year, culture.settlements, culture.settlements, survey=True)
    culture.record_opening_administrations()
    web.demography.finish_survey(web, web.year)


def _open_workshop(site, level):
    workshop = site.industry
    workshop._region = site.region
    workshop._site_population = site.stock
    if level < 3:
        return
    workshop._food = 1
    workshop._labor = 0.2
    if level >= 4:
        workshop._ore, workshop._freight = 0.5, 0.1
    if level >= 5:
        workshop.public_works = 0.1
    if level >= 6:
        workshop._instrument, workshop._confirmed_predictions = 0.1, 2
    if level >= 7:
        workshop._generator, workshop._machine = 0.2, 0.1
    if level >= 8:
        workshop._circuits = 0.02
    if level >= 9:
        workshop._computer = 0.02
        port = workshop.regional_port = PlanetsRegionalPort()
        port.population, port.supplier, port.lesson_from = site.stock, site.region, site.region
        port.mounted = port.frames = port.contacts = 0.003
        port.generation, port.technicians, port.students = 0.006, 0.015, 0.002
        workshop.record_terminal_progress(workshop._message_shift_year)
