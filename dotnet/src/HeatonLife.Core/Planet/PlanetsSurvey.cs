using System;
using System.Collections.Generic;
using System.Linq;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsEcology
    {
        // A survey supplies present-day stocks. No warm-up, inventions or evolutionary draws
        // are replayed before the first observed date.
        private void OpenSurvey(PlanetConfig config)
        {
            if (config.opening!.species == null)
            {
                config = Physics.Copy(config);
                // An unnamed archive inventories feeding stocks. Allocate those stocks
                // to habitat-appropriate representative guilds without attributing a taxon survey.
                config.opening!.species = new[] {
                    new SpeciesTemplate { name="Aquatic producers", group="Algae", habit="marine", stock="producer" },
                    new SpeciesTemplate { name="Land producers", group="Plants", habit="land", stock="producer" },
                    new SpeciesTemplate { name="Aquatic grazers", group="Invertebrates", habit="marine", stock="consumer" },
                    new SpeciesTemplate { name="Land grazers", group="Invertebrates", habit="land", stock="consumer" },
                    new SpeciesTemplate { name="Settlement inhabitants", group="Mammals", habit="land", stock="settlement", intelligent=true }
                };
            }
            var opening = config.opening!;
            var source = Dynamics.Initial(config, Engine.Model);
            opening.Populate(source);
            var measured = Physics.Forcing(config, opening.age_years, Dynamics.Cover(source), config.water_inventory);
            AgeYears = opening.age_years;
            lastTick = (int)(AgeYears / MillionYears);
            habitat.AnchorSurvey(config, measured, lastTick);
            StartClimateHistory(config, true);
            for (int i = 0; i < Bands; i++)
            {
                previousArea[i] = habitat.BandHabitat[i];
                previousQuality[i] = habitat.BandProductivity[i];
            }
            occupiedBands = habitat.SuitableBands;
            if (occupiedBands != 0) HabitableYear = AgeYears;
            var web = FoodWeb!;
            web.OpenSurvey(config, habitat, source, measured, microbes!);
            microbe = microbes!.Bacteria.Stock + microbes.Archaea.Stock;
            microbialBranch = microbe > 0;
            if (microbialBranch)
            {
                MicrobialYear = AgeYears;
                livingHabitatMyr = (int)(opening.biosphere_duration_years / MillionYears);
                if (livingHabitatMyr >= 100) SustainedYear = AgeYears;
            }
            // Protists, algae and animals imply existing complex cells. Keep their
            // common unclassified ancestors distinct from the named regional stocks.
            if (source.lineages.Any(l => l.species!.group != "Bacteria" && l.species.group != "Archaea"))
            {
                compartmentFounder = FoundingStock;
                compartment = 2 * FoundingStock;
                qualifiedComplexCells = reproducingCompartments = true;
                ComplexCellsYear = AgeYears;
                oxidant = .5;
            }
            if (source.lineages.Any(l => SpeciesEcology.Animal(l.species!.group) || l.species.group == "Plants"))
            {
                tissueFounder = FoundingStock;
                feeders = 2 * FoundingStock * FeedingShare;
                supports = 2 * FoundingStock * (1 - FeedingShare);
                reproducingTissue = tissueParentQualified = true;
                ComplexMulticellularityYear = AgeYears;
            }
            biosphereSamples.Clear();
            RecordBiosphere(AgeYears);
            BeginSettlementObservations(AgeYears);
            UpdateWaterReserves(AgeYears);
            ScheduleWorkshops(AgeYears);
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        // Historical templates may share an ecological feeding strategy (oak and wheat,
        // for instance). The regional census retains their separate names and populations.
        internal void OpenSurvey(PlanetConfig config, PlanetsHabitat climate, Biosphere source, Environment measured, PlanetsMicrobialWeb microbes)
        {
            var opening = config.opening!;
            var templates = opening.species ?? throw new ArgumentException("A surveyed Planets opening requires species templates.");
            year = opening.age_years;
            waterline = lastWaterline = terrain.Waterline(climate.SurfaceWaterInventory);
            climate.BandSurfaceShare.CopyTo(exposed);
            exposed.CopyTo(lastExposed, 0);
            // Farms can be active before the next ecology update.
            double flux = initialFlux * (1 + brightening * climate.SampledTick);
            for (int i = 0; i < RegionCount; i++) UpdateLandClimate(i, climate, flux);
            // Keep ocean habitat independent of the temperature of the air above sea ice.
            var landGrowth = new double?[RegionCount];
            for (int i = 0; i < RegionCount; i++)
                if (DepthAt(i) == 0) landGrowth[i] = LocalPlantRecoveryRate(i, climate);
            SpeciesEcology.Populate(config, source, measured, landGrowth);
            var rows = new List<(SpeciesTemplate template, int id, FoodWebPopulation population, double[] stock, int slot)>();
            var dedicatedGroups = new HashSet<string>(templates.Where(t => t.intelligent).Select(t => t.group));
            var initialized = new HashSet<FoodWebPopulation>();
            foreach (var lineage in source.lineages)
            {
                var record = lineage.species!;
                int index = Array.FindIndex(templates, t => t.name == record.name && t.group == record.group);
                var species = templates[index];
                var stock = new double[RegionCount];
                for (int i = 0; i < RegionCount; i++) stock[i] = lineage.biomass[i] / RegionCount;
                var basal = species.group switch
                {
                    "Bacteria" => microbes.Bacteria,
                    "Archaea" => microbes.Archaea,
                    "Protists" => microbes.Protists,
                    "Fungi" => microbes.Fungi,
                    _ => null
                };
                if (basal != null)
                {
                    if (basal.Stock == 0) { basal.Found(year); basal.Stock = 0; }
                    basal.Stock += stock.Sum();
                    basal.Check(year);
                    continue;
                }
                int id = 3_000_001 + index;
                FoodWebPopulation pop;
                int slot = -1;
                if (species.group == "Algae") pop = Algae;
                else if (species.group == "Plants") pop = Shore!.Plants.Population;
                else if (species.group == "Fish" || species.group == "Invertebrates" && species.habit == "marine")
                {
                    if (species.group == "Invertebrates" && !species.intelligent) pop = Grazers;
                    else
                    {
                        slot = species.group == "Fish" ? 1 : 0;
                        var hunter = hunters[slot];
                        pop = hunter.Population;
                        if (!initialized.Contains(pop)) hunter.SpeciesId = id;
                    }
                }
                else
                {
                    var animal = diversity!.Animals.First(a => a.Group == species.group);
                    if (!species.intelligent && dedicatedGroups.Contains(species.group))
                    {
                        inheritance ??= new PlanetsInheritance(RegionCount, historySeed, hunters, diversity.Animals);
                        animal = inheritance.Animals[animal.CultureSlot];
                        animal.inheritanceTrait ??= new PlanetsInheritanceTrait
                        {
                            Year = year,
                            Capacity = animal.BasalCapacity,
                            ParentCapacity = animal.BasalCapacity
                        };
                    }
                    pop = animal.Population;
                    slot = animal.CultureSlot;
                    if (!initialized.Contains(pop)) animal.SpeciesId = id;
                }
                initialized.Add(pop);
                for (int i = 0; i < RegionCount; i++) pop.Stock[i] += stock[i];
                rows.Add((species, id, pop, stock, slot));
            }
            foreach (var pop in initialized)
            {
                pop.Births = 1;
                for (int i = 0; i < RegionCount; i++)
                {
                    if (pop.Stock[i] <= 0) continue;
                    pop.Present[i] = pop.Established[i] = pop.Ever[i] = true;
                    pop.Count++;
                }
                pop.RawOccupied = pop.PeakCount = pop.Count;
                pop.EstablishedThisOrigin = pop.Count > 0;
                pop.EstablishedYear = year;
            }
            foreach (var row in rows)
            {
                SeedSurveyPopulation(row.population, row.id, row.template, row.stock);
                int capability = TechnologySurvey.Level(row.template.society_capabilities);
                if ((row.template.society == null && row.template.society_names == null) || row.slot < 0) continue;
                for (int i = 0; i < RegionCount; i++)
                {
                    if (row.stock[i] <= 0 || !(opening.settlement_density?[i] > 0)) continue;
                    string? affiliation = row.template.society;
                    if (row.template.regional_societies != null)
                    {
                        int tag = row.template.regional_societies[i];
                        affiliation = tag > 0 ? row.template.society_names![tag - 1] : null;
                    }
                    var site = societies!.Add(row.slot * RegionCount + i, i, row.id, row.template.group, year, surveyName: affiliation);
                    site.Stock = row.stock[i];
                    site.LocalLevel = Math.Min(3, Math.Max(1, capability));
                    site.WorkingToolUses = 2;
                    site.SuccessfulTeams = capability >= 2 ? 2 : 0;
                    site.ProductiveHarvests = capability >= 3 ? 2 : 0;
                    site.ManagedCrop = row.template.habit != "marine";
                    site.TrainedHelpers = .15 * site.Stock;
                    site.Apprentices = .02 * site.Stock;
                    if (capability >= 3)
                    {
                        site.Apprentices = (.006 + .004 * opening.settlement_density![i]) * site.Stock;
                        site.Nursery = .4 * site.Stock;
                        site.Reserve = .8 * site.Stock;
                        site.ManagedHarvest = .12 * site.Stock;
                        double relief = stoneTrial!.Relief[i];
                        site.MineralAccess = relief / (.25 + relief);
                        site.CooperativeCatch = .12 * site.Stock;
                    }
                    site.Industry.OpenSurvey(site, capability, year);
                    societies.Report(year, site, site.LocalLevel, "Settlement recorded at the opening survey.");
                }
            }
            var culture = societies!;
            // The governing settlements receive their long-standing IDs first.
            foreach (var row in rows)
            {
                if (row.template.regional_society_populations == null) continue;
                foreach (var region in row.template.regional_society_populations.GroupBy(p => p.region).OrderBy(g => g.Key))
                {
                    var site = culture.At(row.slot * RegionCount + region.Key);
                    if (site == null || site.SpeciesId != row.id)
                        throw new ArgumentException("Surveyed civic counts need a living settlement.");
                    culture.OpenCivicPopulation(site, year, row.template, region);
                }
            }
            foreach (var site in culture.Settlements)
                foreach (int n in neighbors[site.Region])
                    if (n > site.Region && culture.SiteInRegion(site, n) is PlanetsSettlement peer)
                        PlanetsIndustry.OperateDistrictLink(site.Industry, peer.Industry);
            foreach (var site in culture.Settlements)
            {
                int level = site.LocalLevel >= 3 ? site.Industry.Finish() : site.LocalLevel;
                culture.Report(year, site, level, "Surveyed residents operate the settlement’s equipment.");
                site.RenewFarming(year, surveyed: true, peer: culture.SiteInRegion(site, site.Industry.LastPacketPeer));
                culture.CurrentLevel = Math.Max(culture.CurrentLevel, level);
            }
            culture.RefreshSatellites(year, culture.WorkshopRoster, survey: true);
            culture.RecordOpeningAdministrations();
            FinishSurveyCensus(year);
        }
    }

    public sealed partial class PlanetsIndustry
    {
        internal void OpenSurvey(PlanetsSettlement site, int capability, long year)
        {
            messageShiftYear = year;
            region = site.Region;
            sitePopulation = site.Stock;
            if (capability < 3) return;
            // Ledger inventories use rations per unit of resident biomass. The first
            // ordinary update must pay to feed workers and replace worn equipment.
            food = 1;
            labor = .2;
            if (capability >= 4) { ore = .5; freight = .1; }
            if (capability >= 5) PublicWorks = .1;
            if (capability >= 6) { instrument = .1; confirmedPredictions = 2; }
            if (capability >= 7) { generator = .2; machine = .1; }
            if (capability >= 8) circuits = .02;
            if (capability < 9) return;
            computer = .02;
            RegionalPort = new PlanetsRegionalPort
            {
                Population = sitePopulation,
                Supplier = region,
                LessonFrom = region,
                Mounted = .003,
                Frames = .003,
                Contacts = .003,
                Generation = .006,
                Technicians = .015,
                Students = .002
            };
            RecordTerminalProgress(year);
        }
    }
}
