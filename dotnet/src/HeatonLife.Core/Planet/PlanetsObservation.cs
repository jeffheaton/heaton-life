using System;
using System.Collections.Generic;
using System.Linq;

namespace HeatonLife.Planet
{
    public sealed class PlanetsGroupSnapshot
    {
        public string Group { get; }
        public int LivingSpecies { get; }
        /// <summary>Population mass in the engine's normalized biomass units.</summary>
        public double Biomass { get; }
        /// <summary>Individual animals. Non-animal groups are represented by biomass.</summary>
        public long? Individuals { get; }
        public long IntelligentPopulation { get; }
        internal PlanetsGroupSnapshot(string group, PlanetsImpactGroup? census, IReadOnlyList<PlanetsPopulationSnapshot> populations)
        {
            (Group, LivingSpecies, Biomass) = (group, census?.LivingSpeciesBefore ?? 0, census?.BiomassBefore ?? 0);
            if (!PlanetsFoodWeb.CountsIndividuals(group)) return;
            long total = 0, intelligent = 0;
            for (int i = 0; i < populations.Count; i++)
            {
                var species = populations[i];
                if (species.Group != group) continue;
                total = checked(total + species.Individuals);
                if (species.Intelligent) intelligent = checked(intelligent + species.Individuals);
            }
            Individuals = total;
            IntelligentPopulation = intelligent;
        }
    }

    public sealed class PlanetsSettlementSnapshot
    {
        public int CivilizationId { get; }
        public string CivilizationName { get; }
        /// <summary>Residents by civic affiliation. Their sum is the site's entire population.</summary>
        public IReadOnlyList<PlanetsCivilizationResidents> CivicPopulation { get; }
        public int Region { get; }
        public int SpeciesId { get; }
        public string Group { get; }
        public int CurrentLevel { get; }
        public int PeakLevel { get; }
        public int KnowledgeLevel { get; }
        /// <summary>Fraction of the emergency grid reserve filled by recycling worn contacts.</summary>
        public double PlanetaryReadiness { get; }
        /// <summary>Both endpoints of this working domestic link have full grid reserves.</summary>
        public bool PlanetaryLinkReady { get; }
        public int CoordinatedLinks { get; }
        public int CoordinatedReach { get; }
        /// <summary>True if the site began as a sponsored outpost, even before its first local achievement.</summary>
        public bool FoundedByMigrants { get; }
        /// <summary>All local residents of the species maintaining this settlement.</summary>
        public long Inhabitants { get; }
        /// <summary>Current annual births per thousand residents, before migration.</summary>
        public double BirthsPerThousand { get; }
        /// <summary>Annual deaths per thousand, excluding acute disaster losses.</summary>
        public double DeathsPerThousand { get; }
        /// <summary>Residents supportable with current food and services. Zero if unavailable.</summary>
        public long CarryingCapacity { get; }
        /// <summary>Energy actually consumed by the site's machines and terminals in the latest update.</summary>
        public double PowerConsumed { get; }
        /// <summary>Public works still standing in the local industry ledger.</summary>
        public double StandingWorks { get; }
        /// <summary>Fractions of this settlement's per-resident workshop storage occupied by each supply.</summary>
        public double FoodInventory { get; }
        /// <summary>Whether the site's current household food reserve is below basic rations.</summary>
        public bool FoodShort => PlanetsFoodWeb.ShortOfFood(FoodInventory);
        public bool CanTeachToolmaking { get; }
        public bool CanTeachFarming { get; }
        public double OreInventory { get; }
        public double SpareParts { get; }

        internal PlanetsSettlementSnapshot(PlanetsSettlement site, long residents, long year,
            (double births, double deaths, long capacity) rates = default)
        {
            (BirthsPerThousand, DeathsPerThousand, CarryingCapacity) = rates;
            (Region, SpeciesId, Group, CurrentLevel, PeakLevel, Inhabitants) =
                (site.Region, site.SpeciesId, site.Group, site.CurrentLevel, site.PeakLevel, residents);
            PlanetaryReadiness = site.PlanetaryReadiness;
            PlanetaryLinkReady = site.PlanetaryLinkReady;
            CoordinatedLinks = site.CoordinatedLinks;
            CoordinatedReach = site.CoordinatedReach;
            FoundedByMigrants = site.FoundedByMigrants;
            KnowledgeLevel = residents > 0 ? site.KnowledgeAt(year) : 0;
            CivilizationId = site.CivilizationId;
            CivilizationName = site.CivilizationName;
            CivicPopulation = site.CivicPopulationAt(residents);
            PowerConsumed = site.Industry.PowerConsumed;
            StandingWorks = site.Industry.PublicWorks;
            CanTeachToolmaking = site.CanTeachTools; CanTeachFarming = site.CanTeachCrops;
            FoodInventory = site.HouseholdFood;
            OreInventory = site.Industry.OreInventory;
            SpareParts = site.Industry.Maintenance?.SpareParts ?? 0;
        }
    }

    /// <summary>A detached world observation. Group counts and biomass describe currently living populations.</summary>
    public sealed class PlanetsSnapshot
    {
        public long AgeYears { get; }
        public int Bands { get; }
        public int Sectors { get; }
        public int RegionCount => Bands * Sectors;
        public int CurrentLevel { get; }
        public int PeakLevel { get; }
        /// <summary>Highest retained capability in an inhabited settlement.</summary>
        public int KnowledgeLevel { get; }
        /// <summary>One entry per civilization in founding order, including extinct societies.</summary>
        public IReadOnlyList<PlanetsCivilizationLevels> CivilizationLevels { get; }
        public int WorkingDigitalLinks { get; }
        /// <summary>Original terminal pairs under active disruption or post-disruption follow-up.</summary>
        public IReadOnlyList<PlanetsRecoveryLink> RecoveryLinks { get; }
        public int ImpactCount { get; }
        /// <summary>All living biomass, including ancestor populations that have no assigned biological group.</summary>
        public double Biomass { get; }
        public long AnimalPopulation { get; }
        public long IntelligentPopulation { get; }
        public IReadOnlyList<PlanetsPopulationSnapshot> Populations { get; }
        public IReadOnlyList<PlanetsGroupSnapshot> Groups { get; }
        /// <summary>All recorded civilizations, including any that lost their last settlement.</summary>
        public IReadOnlyList<PlanetsCivilization> Civilizations { get; }
        public IReadOnlyList<PlanetsSettlementSnapshot> Settlements { get; }

        // Empty group rows are immutable and especially common in regional observations.
        private static readonly PlanetsGroupSnapshot[] EmptyGroups = SpeciesEcology.Groups
            .Select(name => new PlanetsGroupSnapshot(name, null, Array.Empty<PlanetsPopulationSnapshot>())).ToArray();

        internal static PlanetsGroupSnapshot[] CopyGroups(PlanetsImpactReport census, IReadOnlyList<PlanetsPopulationSnapshot> populations)
        {
            var groups = new PlanetsGroupSnapshot[SpeciesEcology.Groups.Length];
            for (int i = 0; i < groups.Length; i++)
            {
                string name = SpeciesEcology.Groups[i];
                census.Groups.TryGetValue(name, out var values);
                groups[i] = (values == null || (values.BiomassBefore == 0 && values.LivingSpeciesBefore == 0)) &&
                    (populations.Count == 0 || !PlanetsFoodWeb.CountsIndividuals(name))
                    ? EmptyGroups[i] : new PlanetsGroupSnapshot(name, values, populations);
            }
            return groups;
        }

        internal static List<PlanetsSettlementSnapshot> CopySettlements(PlanetsFoodWeb web, int? region, long year)
        {
            var result = new List<PlanetsSettlementSnapshot>();
            var totals = new Dictionary<int, double>();
            web.SumFarmOutputs(totals);
            foreach (var site in web.Societies!.Settlements)
                if (!region.HasValue || site.Region == region.Value)
                {
                    long residents = web.RegionInhabitants(site);
                    result.Add(new PlanetsSettlementSnapshot(site, residents, year, web.VitalRates(site, residents, totals)));
                }
            return result;
        }

        internal PlanetsSnapshot(PlanetsEcology world, PlanetsImpactReport census)
        {
            var web = world.FoodWeb!;
            var societies = web.Societies!;
            AgeYears = world.AgeYears;
            Sectors = web.Sectors;
            Bands = web.RegionCount / Sectors;
            PeakLevel = societies.PeakLevel;
            WorkingDigitalLinks = census.WorkingLinksBefore;
            RecoveryLinks = world.ObservedRecoveryLinks;
            ImpactCount = world.ImpactCount;
            Biomass = census.BiomassBefore;
            Populations = web.ObservePopulations(null);
            AnimalPopulation = Populations.Sum(p => p.Individuals);
            IntelligentPopulation = Populations.Where(p => p.Intelligent).Sum(p => p.Individuals);
            web.CountSurveySpecies(census, null);
            Groups = CopyGroups(census, Populations);
            Civilizations = societies.Civilizations.ToArray();
            Settlements = CopySettlements(web, null, AgeYears);
            CivilizationLevels = societies.ObserveLevels(Settlements);
            foreach (var levels in CivilizationLevels)
            {
                KnowledgeLevel = Math.Max(KnowledgeLevel, levels.KnowledgeLevel);
                CurrentLevel = Math.Max(CurrentLevel, levels.CurrentLevel);
            }
        }
    }

    /// <summary>A single equal-area simulation cell. Only regionally resolved populations contribute to its group stocks.</summary>
    public sealed class PlanetsRegionSnapshot
    {
        public int Region { get; }
        public FoodWebHabitat Habitat { get; }
        public double DepthKm { get; }
        public long AnimalPopulation { get; }
        public long IntelligentPopulation { get; }
        public IReadOnlyList<PlanetsPopulationSnapshot> Populations { get; }
        public IReadOnlyList<PlanetsGroupSnapshot> Groups { get; }
        public IReadOnlyList<PlanetsSettlementSnapshot> Settlements { get; }

        internal PlanetsRegionSnapshot(int region, PlanetsFoodWeb web, PlanetsImpactReport census,
            IReadOnlyList<PlanetsSettlementSnapshot> settlements)
        {
            Region = region;
            Habitat = web.HabitatAt(region);
            DepthKm = web.DepthAt(region);
            Populations = web.ObservePopulations(region);
            for (int i = 0; i < Populations.Count; i++)
            {
                var species = Populations[i];
                AnimalPopulation = checked(AnimalPopulation + species.Individuals);
                if (species.Intelligent) IntelligentPopulation = checked(IntelligentPopulation + species.Individuals);
            }
            web.CountSurveySpecies(census, region);
            Groups = PlanetsSnapshot.CopyGroups(census, Populations);
            Settlements = settlements;
        }
    }

    public sealed partial class PlanetsEcology
    {
        internal Environment ObserveSurface(PlanetConfig config)
        {
            var web = FoodWeb!;
            var env = new Environment(web.RegionCount);
            env.land_water_film_km = SurfaceTerrain.SurfaceFilmKm(habitat.SurfaceWaterInventory);
            web.CopyCurrentTerrain(env);
            double tide = Physics.SampleOrbit(config, AgeYears, env);
            double flux = PlanetsHabitat.FormationFlux(config)
                * (1 + .000095 * config.stellar_mass_solar * config.stellar_mass_solar * habitat.SampledTick);
            double cooling = ImpactCoolingKelvin + DisasterCoolingKelvin;
            double transmission = flux * habitat.SunlightMultiplier * ImpactSunlightFraction * DisasterSunlightFraction;
            for (int i = 0; i < web.RegionCount; i++)
            {
                double latitude = (2.0 * (i / web.Sectors) + 1) / config.bands - 1;
                int band = Math.Min(11, (int)(12 * Math.Abs(latitude)));
                double t = habitat.LocalTemperature(band, i) - cooling;
                double depth = web.DepthAt(i);
                env.temperature_k[i] = t;
                env.water_depth_km[i] = depth;
                env.ice_fraction[i] = Math.Max(0, Math.Min(1, (273.15 - t) / 22));
                env.vapor_fraction[i] = Math.Max(0, Math.Min(1, (t - habitat.SampleBoilingPoint + 5) / 5));
                env.wet[i] = habitat.BandHabitat[band] * habitat.BandSurfaceShare[band];
                if (activeDisasters != null) env.wet[i] *= DroughtWaterAt(i, AgeYears);
                if (web.RefreshWaterDiversions != null) env.wet[i] = Math.Clamp(env.wet[i] + web.DivertedWaterAt(i) + web.CivilDrinkingWaterAt(i), 0, 1);
                env.light[i] *= transmission;
                env.mixing[i] = 1 + (depth / (.02 + depth)) * tide / (1 + tide);
            }
            return env;
        }

        internal double AtmosphericCarbonPpm => habitat.CarbonPpm;

        internal PlanetsSnapshot ObserveWorld()
        {
            var census = new PlanetsImpactReport();
            CensusImpact(census, false);
            return new PlanetsSnapshot(this, census);
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        internal PlanetsRegionSnapshot ObserveRegion(int region, long year)
        {
            if (region < 0 || region >= RegionCount) throw new ArgumentOutOfRangeException(nameof(region));
            return ObserveRegion(region, ImpactPopulations().ToArray(), new PlanetsImpactReport(),
                PlanetsSnapshot.CopySettlements(this, region, year));
        }

        internal PlanetsRegionSnapshot[] ObserveRegions(long year)
        {
            var byRegion = new List<PlanetsSettlementSnapshot>?[RegionCount];
            var totals = new Dictionary<int, double>();
            SumFarmOutputs(totals);
            foreach (var site in Societies!.Settlements)
            {
                var local = byRegion[site.Region] ??= new List<PlanetsSettlementSnapshot>();
                long residents = RegionInhabitants(site);
                local.Add(new PlanetsSettlementSnapshot(site, residents, year, VitalRates(site, residents, totals)));
            }

            var regions = new PlanetsRegionSnapshot[RegionCount];
            var bodies = ImpactPopulations().ToArray();
            var census = new PlanetsImpactReport();
            for (int region = 0; region < regions.Length; region++)
            {
                IReadOnlyList<PlanetsSettlementSnapshot> sites = byRegion[region] is { } local
                    ? local : Array.Empty<PlanetsSettlementSnapshot>();
                regions[region] = ObserveRegion(region, bodies, census, sites);
            }
            return regions;
        }

        private PlanetsRegionSnapshot ObserveRegion(int region, ImpactPopulation[] bodies, PlanetsImpactReport census,
            IReadOnlyList<PlanetsSettlementSnapshot> settlements)
        {
            // The snapshot copies these counts before the next region reuses the accumulator.
            census.BiomassBefore = 0;
            census.LivingSpeciesBefore = 0;
            foreach (var group in census.Groups.Values)
            {
                group.BiomassBefore = 0;
                group.LivingSpeciesBefore = 0;
            }
            foreach (var body in bodies)
                census.Observe(body.Group, body.Population.BiomassAt(region), false);
            return new PlanetsRegionSnapshot(region, this, census, settlements);
        }
    }
}
