using HeatonLife.Planet;

namespace PlanetsEarthComparison;

/// <summary>Read-only observer of one uninterrupted production history, using the Planets rules in spec/planets.md.</summary>
internal sealed class EarthHistory
{
    private const long End = 4_540_000_000;
    private readonly PlanetsSession session;
    private readonly PlanetsSocieties societies;
    private readonly Dictionary<string, Group> groups;
    private readonly Dictionary<int, DigitalService> digital = new();
    private readonly long?[] firstLevel = new long?[11];
    private readonly Dictionary<string, long?[]> firstLevelByGroup;

    public static object Run(int seed, string arm, int terrainSeed, string driftProfile, bool continuity)
    {
        var config = Physics.Copy(PlanetStarters.All.Single(starter => starter.Id == "solar-earth").Config);
        if (config.terrain_profile is not ("continental-v1" or "plate-drift-v1" or "plate-drift-v2") || config.terrain_seed != 77003
            || config.bands != 24 || config.sectors != 48)
        {
            throw new InvalidDataException("The catalog's starting geography differs from the original Solar Earth benchmark.");
        }
        config.terrain_seed = terrainSeed;
        // Choose both arms explicitly, regardless of which one the playable starter defaults to.
        config.terrain_profile = arm == "drift" ? driftProfile : "continental-v1";
        var session = PlanetsSession.Create(config, seed);
        var observer = new EarthHistory(session);
        var service = continuity ? new NetworkContinuity(End) : null;
        var planetary = continuity ? new PlanetaryContinuity(End) : null;
        if (service != null)
            session.World.DigitalNetworkObserved += (year, site) => service.Observe(year, site != null);
        if (planetary != null)
            observer.societies.Changed += planetary.Observe;
        session.AdvanceTo(End);
        service?.Finish();
        return observer.Finish(arm, config, service, planetary);
    }

    private EarthHistory(PlanetsSession session)
    {
        this.session = session;
        groups = session.Snapshot().Groups.ToDictionary(g => g.Group, _ => new Group());
        firstLevelByGroup = groups.Keys.ToDictionary(name => name, _ => new long?[firstLevel.Length]);
        var web = session.World.FoodWeb!;
        societies = web.Societies!;
        societies.Changed += OnLevelChange;
        societies.TradePracticeObserved += OnTrade;
        web.Changed += e => OnPopulation(e.Group == "Shore grazers" ? "Invertebrates" : e.Group, e.Kind);
        web.SpeciesChanged += e => OnPopulation(e.Group, e.Change.Kind);
        web.LandSpeciesChanged += e => OnPopulation(e.Group, e.Kind);
    }

    private void OnPopulation(string group, string kind)
    {
        if (kind == "founder")
        {
            groups[group].Appeared = true;
        }
        else if (kind == "established")
        {
            groups[group].Appeared = true;
            groups[group].Established = true;
        }
    }

    private void OnLevelChange(PlanetsSocietyChange change)
    {
        var group = groups[change.Group];
        group.PeakLevel = Math.Max(group.PeakLevel, change.Level);
        for (int level = 1; level <= change.Level; level++)
        {
            // A port can use imported equipment without having built its own mill or laboratory.
            if (level is >= 4 and <= 7 && change.Site.Industry.PortOperating
                && change.Site.Industry.LocalProductionLevel < level)
            {
                continue;
            }
            firstLevel[level] ??= change.Year;
            firstLevelByGroup[change.Group][level] ??= change.Year;
        }
    }

    private void OnTrade(long year, PlanetsSettlement site)
    {
        if (site.CurrentLevel < 9 || site.Region >= site.Industry.LastPacketPeer)
        {
            return; // The lower-numbered end accounts for the pair.
        }
        var peer = societies.SiteInRegion(site, site.Industry.LastPacketPeer);
        if (peer == null || !DigitalService.Exchanged(site, peer))
        {
            throw new InvalidDataException("A claimed Digital service lacks reciprocal powered packet deliveries.");
        }
        if (!digital.TryGetValue(site.SpeciesId, out var service))
        {
            service = new DigitalService(site.Group);
            digital.Add(site.SpeciesId, service);
        }
        if (service.Group != site.Group)
        {
            throw new InvalidDataException($"Species {site.SpeciesId} changed biological group.");
        }
        service.Observe(year);
    }

    private void FinishPopulations(PlanetsEcology world)
    {
        var microbes = world.Microbes!;
        var web = world.FoodWeb!;
        void Microbe(string name, PlanetsMicrobialPopulation population)
        {
            groups[name].Appeared |= population.FoundedYear >= 0;
            groups[name].Established |= population.EstablishedYear >= 0;
        }
        void Population(string name, FoodWebPopulation population)
        {
            groups[name].Appeared |= population.Births > 0;
            groups[name].Established |= population.EstablishedYear >= 0;
        }

        Microbe("Bacteria", microbes.Bacteria);
        Microbe("Archaea", microbes.Archaea);
        Microbe("Protists", microbes.Protists);
        Microbe("Fungi", microbes.Fungi);
        Population("Algae", web.Algae);
        Population("Invertebrates", web.Grazers);
        Population("Plants", web.Shore!.Plants.Population);
        Population("Invertebrates", web.Shore.Grazers.Population);
        foreach (var hunter in web.Hunters)
        {
            Population(hunter.Group, hunter.Population);
        }
        foreach (var animal in web.Diversity!.Animals)
        {
            Population(animal.Group, animal.Population);
        }
        foreach (var animal in web.InheritedAnimals)
        {
            if (animal.SpeciesId > 0)
            {
                Population(animal.Group, animal.Population);
            }
        }
    }

    private void FinishDigital()
    {
        foreach (var service in digital.Values)
        {
            var group = groups[service.Group];
            bool online = service.Last == End;
            group.EverDigital = true;
            group.OnlineAtCutoff |= online;
            group.MaxDigitalUpdates = Math.Max(group.MaxDigitalUpdates, service.MaxUpdates);
            if (service.FirstQualified is not long year)
            {
                continue;
            }
            group.Qualified = true;
            group.FirstQualified = Math.Min(group.FirstQualified ?? year, year);
            group.QualifiedOnlineAtCutoff |= online;
            group.TenAtCutoff |= online && service.Count >= DigitalService.RequiredUpdates;
        }
    }

    private object Finish(string arm, PlanetConfig config, NetworkContinuity? continuity, PlanetaryContinuity? planetary)
    {
        var world = session.World;
        var snapshot = session.Snapshot();
        if (snapshot.AgeYears != End || world.ImpactCount != 0)
        {
            throw new InvalidDataException("Unexpected simulation age or player intervention.");
        }
        FinishPopulations(world);
        FinishDigital();
        foreach (var group in snapshot.Groups)
        {
            groups[group.Group].LivingSpecies = group.LivingSpecies;
        }
        foreach (var site in snapshot.Settlements)
        {
            var group = groups[site.Group];
            // Match the snapshot census. Abandoned sites still contribute to historic peaks.
            if (site.Inhabitants > 0)
                group.FinalLevel = Math.Max(group.FinalLevel, site.CurrentLevel);
            group.PeakLevel = Math.Max(group.PeakLevel, site.PeakLevel);
        }
        if (groups.Values.Any(g => (g.LivingSpecies > 0 && !g.Appeared) || g.EverDigital != (g.PeakLevel >= 9))
            || groups.Values.Max(g => g.PeakLevel) != snapshot.PeakLevel
            || groups.Values.Max(g => g.FinalLevel) != snapshot.CurrentLevel
            || groups.Values.Any(g => g.OnlineAtCutoff) != (snapshot.WorkingDigitalLinks > 0))
        {
            throw new InvalidDataException("The final world observation disagrees with its life or Digital history.");
        }

        if (continuity != null && continuity.OnlineAtCutoff != (snapshot.WorkingDigitalLinks > 0))
            throw new InvalidDataException("Network continuity disagrees with the final working link count.");

        var separations = world.FoodWeb!.Isolations;
        return new
        {
            seed = session.Seed,
            model = session.ReplayModel,
            continuity,
            planetary = planetary?.Finish(snapshot),
            arm,
            terrain_seed = config.terrain_seed,
            terrain_profile = config.terrain_profile,
            age_years = End,
            milestones = new
            {
                habitable = Age(world.HabitableYear),
                microbial = Age(world.MicrobialYear),
                sustained = Age(world.SustainedYear),
                complex_cells = Age(world.ComplexCellsYear),
                multicellular = Age(world.ComplexMulticellularityYear)
            },
            groups,
            peak_level = snapshot.PeakLevel,
            final_level = snapshot.CurrentLevel,
            first_level = firstLevel,
            first_level_by_group = firstLevelByGroup,
            linked_species = digital,
            journal_crossings = separations.Select(s => (s.Year, s.BridgeRegion)).Distinct().Count(),
            isolation_reports = separations.Count,
            species_isolated = separations.Select(s => s.SpeciesId).Distinct().Count()
        };
    }

    private static long? Age(long year) => year < 0 ? null : year;

    private sealed class Group
    {
        public bool Appeared { get; set; }
        public bool Established { get; set; }
        public int LivingSpecies { get; set; }
        public int PeakLevel { get; set; }
        public int FinalLevel { get; set; }
        public bool EverDigital { get; set; }
        public bool Qualified { get; set; }
        public bool OnlineAtCutoff { get; set; }
        public bool QualifiedOnlineAtCutoff { get; set; }
        public bool TenAtCutoff { get; set; }
        public long? FirstQualified { get; set; }
        public int MaxDigitalUpdates { get; set; }
    }
}
