using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Measured changes from a player intervention, including the observation when its forcing ends (spec/planets.md).</summary>
    public sealed partial class PlanetsDisasterReport
    {
        public string Kind { get; }
        public long Year { get; }
        public long EndYear { get; }
        public int Region { get; }
        public int Setting { get; }
        public int AffectedRegions { get; internal set; }
        public double ReleasedCarbonPpm { get; internal set; }
        public bool Completed { get; internal set; }
        public bool Automatic { get; internal set; }
        /// <summary>Original civilian services are still being checked after the disruption.</summary>
        public bool CheckingServiceRecovery { get; internal set; }
        public PlanetsTsunami? Tsunami { get; internal set; }
        public PlanetsMegadrought? Drought { get; internal set; }
        public PlanetsSolarStorm? SolarStorm { get; internal set; }
        internal readonly PlanetsOutageHistory? Outages;
        /// <summary>Original settlements observed using electricity immediately before the disruption.</summary>
        public IReadOnlyList<PlanetsStormSettlement> PowerOutages =>
            Outages?.Settlements ?? Array.Empty<PlanetsStormSettlement>();
        internal readonly double AtmosphericRetention;
        internal Dictionary<int, double>? Footprint;
        internal PlanetsDisasterCensus Before, After, AtEnd;

        public double ManagedFoodBefore => Before.Food;
        public double ManagedFoodAfter => After.Food;
        public double ManagedFoodAtEnd => AtEnd.Food;
        public double BiomassBefore => Before.Biomass;
        public double BiomassAfter => After.Biomass;
        public double BiomassAtEnd => AtEnd.Biomass;
        public int LivingSpeciesBefore => Before.Species;
        public int LivingSpeciesAfter => After.Species;
        public int LivingSpeciesAtEnd => AtEnd.Species;
        public long IntelligentPopulationBefore => Before.Residents;
        public long IntelligentPopulationAfter => After.Residents;
        public long IntelligentPopulationAtEnd => AtEnd.Residents;
        public int WorkingLinksBefore => Before.Links;
        public int WorkingLinksAfter => After.Links;
        public int WorkingLinksAtEnd => AtEnd.Links;

        internal PlanetsDisasterReport(string kind, long year, int region, int setting, int duration, double pressure)
        {
            Kind = kind; Year = year; Region = region; Setting = setting; EndYear = year + duration;
            if (kind == "solar_storm" || kind == "nuclear_war") Outages = new PlanetsOutageHistory();
            AtmosphericRetention = Math.Min(1, 1.1 * pressure / (.1 + pressure));
        }

        /// <summary>Loss of sunlight specifically from this event's atmospheric smoke.</summary>
        public double SmokeSunlightLossAt(long year) =>
            Kind == "nuclear_war" && year >= Year && year < EndYear ? Shade(year) : 0;

        /// <summary>Illustrative mixing of the remaining wartime smoke across the atmosphere.</summary>
        public double SmokeSpreadAt(long year) => SmokeSunlightLossAt(year) > 0 ?
            Math.Min(1, .25 + .375 * (year - Year)) : 0;

        internal double Remaining(double year) => EndYear <= Year ? 0 :
            Math.Max(0, 1 - (year - Year) / (EndYear - Year));
        internal double Shade(double year) => (Kind == "explosive_eruption" ? .25 :
            Kind == "nuclear_war" ? .45 : 0) * AtmosphericRetention * Remaining(year);
    }

    internal readonly partial struct PlanetsDisasterCensus
    {
        internal readonly double Food, Biomass;
        internal readonly int Species, Links;
        internal readonly long Residents;

        internal PlanetsDisasterCensus(PlanetsBiosphereSample life, PlanetsImpactReport cities)
        {
            Food = cities.ManagedFoodBefore; Links = cities.WorkingLinksBefore;
            Biomass = life.Biomass; Species = life.LivingSpecies; Residents = life.IntelligentPopulation;
        }
    }

    public sealed partial class PlanetsEcology
    {
        private List<PlanetsDisasterReport>? disasterReports, activeDisasters;
        // One service shift pays the crews. Overlapping reports can observe its results independently.
        private PlanetsDisasterReport? serviceRecovery;
        private List<PlanetsDisasterReport>? solarFollowups, otherRecoveryReports;
        private long serviceRecoveryEpoch;
        internal IReadOnlyList<PlanetsRecoveryLink> ObservedRecoveryLinks =>
            NetworkHistory?.LatestLinks ?? Array.Empty<PlanetsRecoveryLink>();

        private PlanetsOutageHistory? NetworkHistory
        {
            get
            {
                if (serviceRecovery != null) return serviceRecovery.Outages;
                PlanetsOutageHistory? storm = null;
                if (activeDisasters != null)
                    foreach (var report in activeDisasters)
                    {
                        if (report.Kind == "nuclear_war") return report.Outages;
                        if (report.SolarStorm != null) storm = report.Outages;
                    }
                return storm;
            }
        }

        private long nextServiceCheck;
        private long lastDisasterYear;
        private double disasterShadeYears;
        public IReadOnlyList<PlanetsDisasterReport> DisasterHistory { get; private set; } = Array.Empty<PlanetsDisasterReport>();
        public static bool IsRegionalDisaster(string kind) =>
            kind == "tsunami" || kind == "megadrought" || kind == "explosive_eruption";
        public static bool IsKnownDisaster(string kind) =>
            IsRegionalDisaster(kind) || kind == "solar_storm" || kind == "nuclear_war";

        public static int DisasterDurationYears(string kind) => DisasterDurationYears(kind, 0);

        public static int DisasterDurationYears(string kind, int setting)
        {
            if (setting < 0 || setting > 2) throw new ArgumentOutOfRangeException(nameof(setting));
            return kind switch
            {
                "tsunami" => 0,
                "megadrought" => setting == 1 ? 20 : setting == 2 ? 60 : 40,
                "explosive_eruption" => setting == 1 ? 3 : setting == 2 ? 8 : 5,
                "solar_storm" => 1,
                "nuclear_war" => 8,
                _ => throw new ArgumentOutOfRangeException(nameof(kind))
            };
        }

        private bool SuitableDisasterSite(string kind, int i)
        {
            var web = FoodWeb!;
            if (kind == "explosive_eruption") return habitat.HasVolcanism;
            if (web.DepthAt(i) > 0 || habitat.SurfaceWaterInventory <= 0) return false;
            double temperature = web.DisasterTemperature(habitat, i) - ImpactCoolingKelvin - DisasterCoolingKelvin;
            if (temperature < 251.15 || temperature >= habitat.SampleBoilingPoint) return false;
            if (kind == "megadrought") return true;
            foreach (int neighbor in web.DisasterNeighbors(i))
                if (IsLiquidSea(neighbor)) return true;
            return false;
        }

        private bool IsLiquidSea(int region)
        {
            var web = FoodWeb!;
            if (web.DepthAt(region) <= 0) return false;
            double temperature = web.DisasterTemperature(habitat, region) - ImpactCoolingKelvin - DisasterCoolingKelvin;
            return temperature >= 273.15 && temperature < habitat.SampleBoilingPoint;
        }

        /// <summary>Resolve the local site before applying an intervention. Global events and unavailable sites return -1.</summary>
        public int DisasterSite(string kind, int region = -1)
        {
            var web = FoodWeb;
            if (!IsRegionalDisaster(kind) || web == null || region < -1 || region >= web.RegionCount) return -1;
            if (region >= 0) return SuitableDisasterSite(kind, region) ? region : -1;
            int submerged = -1;
            for (int i = 0; i < web.RegionCount; i++)
            {
                if (!SuitableDisasterSite(kind, i)) continue;
                if (web.DepthAt(i) <= 0) return i;
                if (submerged < 0) submerged = i;
            }
            return submerged;
        }

        public string DisasterBlockReason(string kind, int region = -1)
        {
            if (!IsKnownDisaster(kind)) return "Unknown intervention.";
            if (FoodWeb == null) return "This intervention needs a regional food web.";
            if (IsRegionalDisaster(kind))
            {
                region = DisasterSite(kind, region);
                if (region < 0) return kind == "tsunami" ? "Choose coastal land next to liquid ocean."
                    : kind == "megadrought" ? "Choose land where liquid water can reach the surface."
                    : "Choose a region on a geologically active world.";
            }
            else if (region != -1) return "This event affects the whole world.";
            if (kind == "nuclear_war" && (FoodWeb.Societies?.CurrentLevel ?? 0) < 8)
                return "Requires a living civilization at Atomic level or higher.";
            if (activeDisasters != null)
                foreach (var current in activeDisasters)
                    if (current.Kind == kind && current.Region == region) return "This event is already in progress here.";
            return "";
        }

        public double DisasterSunlightFraction => DisasterLightAt(AgeYears);
        public double DisasterCoolingKelvin => 12 * (1 - DisasterSunlightFraction);

        private double DisasterLightAt(long year)
        {
            double light = 1;
            if (activeDisasters != null)
                foreach (var current in activeDisasters) light *= 1 - current.Shade(year);
            return light;
        }

        private double DroughtWaterAt(int i, long year)
        {
            double water = 1;
            if (activeDisasters != null)
                foreach (var current in activeDisasters)
                    if (current.Kind == "megadrought" && current.Footprint!.TryGetValue(i, out double weight))
                        water *= 1 - .8 * weight * current.Remaining(year);
            return water;
        }

        private PlanetsDisasterCensus DisasterCensus(long year)
        {
            var cities = new PlanetsImpactReport();
            FoodWeb!.CensusImpact(cities, false);
            return new PlanetsDisasterCensus(RecordBiosphere(year), cities);
        }

        public PlanetsDisasterReport TriggerDisaster(string kind, int region) => TriggerDisaster(kind, region, 0);

        public PlanetsDisasterReport TriggerDisaster(string kind, int region = -1, int setting = 0)
        {
            string reason = DisasterBlockReason(kind, region);
            if (reason.Length > 0) throw PlanetsPlayerAction.Unavailable(reason);
            var current = StartDisaster(kind, region, setting, AgeYears, false);
            BeginSettlementObservations(AgeYears);
            RecordPlayerAction(kind, current.Region, setting);
            return current;
        }

        private PlanetsDisasterReport StartDisaster(string kind, int region, int setting, long year, bool automatic)
        {
            var web = FoodWeb!;
            region = DisasterSite(kind, region);
            int duration = DisasterDurationYears(kind, setting);
            var current = new PlanetsDisasterReport(kind, year, region, setting, duration,
                habitat.PressureAt(year / (double)MillionYears));
            current.Automatic = automatic;
            current.Before = DisasterCensus(year);
            if (region >= 0)
            {
                current.Footprint = LocalDisasterFootprint(kind, region, setting);
                current.AffectedRegions = current.Footprint.Count;
                if (kind == "tsunami") current.Tsunami = web.InundateCoast(current.Footprint, IsLiquidSea);
                if (kind == "megadrought")
                    current.Drought = new PlanetsMegadrought(year, current.EndYear, current.Footprint, web.Shore?.Plants.Population);
            }
            if (kind == "megadrought" || current.Shade(year) > 0)
                web.HoldPlantRecovery(current.EndYear, kind == "megadrought" ? current.Footprint : null);
            if (kind == "tsunami" || kind == "explosive_eruption") web.ApplyLocalDisaster(current, year, 1);
            if (kind == "explosive_eruption")
            {
                current.ReleasedCarbonPpm = habitat.ReleaseStoredCarbon(year);
                web.ExcavateCrater(region, SurfaceWaterInventory, PlanetsCraterKind.VolcanicCaldera);
            }
            if (kind == "nuclear_war" && solarFollowups == null) EndServiceRecovery();
            if (kind == "solar_storm") current.SolarStorm = new PlanetsSolarStorm(current);
            if (kind == "solar_storm" || kind == "nuclear_war") current.AffectedRegions = web.InterruptServices(current);
            if (current.SolarStorm != null && current.PowerOutages.Count > 0)
            {
                var prior = NetworkHistory;
                (solarFollowups ??= new()).Add(current);
                if (prior == null) serviceRecovery = current;
                (prior ?? current.Outages!).TracksStormRepairs = true;
                current.CheckingServiceRecovery = true;
                serviceRecoveryEpoch = year;
                nextServiceCheck = year + 1;
                ObserveSolarPower(year);
                prior?.ObserveLinks(web, year);
            }
            if (kind == "nuclear_war" && solarFollowups != null)
            {
                ObserveSolarPower(year);
                NetworkHistory?.ObserveLinks(web, year);
            }
            if (disasterReports == null)
            {
                disasterReports = new List<PlanetsDisasterReport>();
                DisasterHistory = disasterReports.AsReadOnly();
            }
            disasterReports.Add(current);
            if (duration > 0)
            {
                (activeDisasters ??= new List<PlanetsDisasterReport>()).Add(current);
                lastDisasterYear = year;
            }
            ResetSettlementFood(year);
            current.After = DisasterCensus(year);
            if (duration == 0) FinishDisaster(current, current.After);
            RecordDisasterClimate(year, current.ReleasedCarbonPpm);
            return current;
        }

        private Dictionary<int, double> LocalDisasterFootprint(string kind, int region, int setting)
        {
            var footprint = new Dictionary<int, double> { [region] = 1 };
            if (kind == "tsunami" && setting == 1) return footprint;
            var web = FoodWeb!;
            foreach (int neighbor in web.DisasterNeighbors(region))
                if (neighbor != region && SuitableDisasterSite(kind, neighbor)) footprint[neighbor] = .5;
            if (kind == "tsunami" && setting == 2)
                foreach (int neighbor in web.DisasterNeighbors(region))
                    if (footprint.TryGetValue(neighbor, out double weight) && weight == .5)
                        foreach (int next in web.DisasterNeighbors(neighbor))
                            if (!footprint.ContainsKey(next) && SuitableDisasterSite(kind, next)) footprint.Add(next, .25);
            return footprint;
        }

        private void FinishDisaster(PlanetsDisasterReport current, PlanetsDisasterCensus census)
        {
            if (current.Kind == "nuclear_war" && current.PowerOutages.Count > 0)
            {
                if (serviceRecovery == null)
                    serviceRecovery = current;
                else if (!ReferenceEquals(current, serviceRecovery))
                    (otherRecoveryReports ??= new()).Add(current);
                current.CheckingServiceRecovery = true;
                serviceRecoveryEpoch = current.EndYear;
                nextServiceCheck = current.EndYear + 1;
            }
            else if (current.SolarStorm == null || current.PowerOutages.Count == 0) current.Outages?.Close();
            current.AtEnd = census;
            current.Completed = true;
            current.Footprint = null;
        }

        private void EndServiceRecovery()
        {
            void Close(PlanetsDisasterReport report)
            {
                report.CheckingServiceRecovery = false;
                report.Outages!.Close();
            }
            if (solarFollowups != null)
                foreach (var report in solarFollowups)
                    if (!ReferenceEquals(report, serviceRecovery)) Close(report);
            if (otherRecoveryReports != null)
                foreach (var report in otherRecoveryReports) Close(report);
            if (serviceRecovery != null) Close(serviceRecovery);
            serviceRecovery = null;
            solarFollowups = otherRecoveryReports = null;
        }

        private void ObserveSolarPower(long year)
        {
            if (solarFollowups != null)
                foreach (var report in solarFollowups) report.Outages!.Observe(year, FoodWeb?.Societies);
        }

        private void CheckCivilianServices(long year, bool smoke)
        {
            if (serviceRecovery == null || nextServiceCheck != year) return;
            long elapsed = year - serviceRecoveryEpoch;
            nextServiceCheck = year + (elapsed < 100 ? 1 : elapsed);
            if (smoke || year == NextProductionBoundary()) return;
            double light = Math.Clamp(SunlightMultiplier * DisasterLightAt(year) * (impacts?.TransmissionAt(year) ?? 1), 0, 1);
            FoodWeb!.RecoverCivilianServices(serviceRecovery.Outages!, light, year);
            ObserveDigitalNetwork(year);
            ObserveSolarPower(year);
            FoodWeb.ResetSettlementFood(year, (impacts?.TransmissionAt(year) ?? 1) * DisasterLightAt(year));
        }

        private void RecordDisasterClimate(long year, double released = 0)
        {
            int last = climateSamples.Count - 1;
            double warming = released > 0 ? habitat.LastPlayerVolcanicWarming : 0;
            if (climateSamples[last].Year == year)
            {
                released += climateSamples[last].VolcanicReleasePpm;
                warming += climateSamples[last].VolcanicWarmingK;
            }
            var sample = new PlanetsClimateSample(year, habitat.SampleTemperature + gridTemperatureOffset
                - 12 * (1 - DisasterLightAt(year)) - (impacts?.Cooling(year) ?? 0), habitat.CarbonPpm, released, warming);
            if (climateSamples[last].Year == year) climateSamples[last] = sample;
            else climateSamples.Add(sample);
        }

        private long AfterDisasterClearing(long year)
        {
            if (activeDisasters != null)
                foreach (var current in activeDisasters)
                    if (current.EndYear > year) year = current.EndYear;
            return year;
        }

        private void AdvanceDisturbances(long through, bool production = false, bool workshop = false)
        {
            while (activeDisasters != null || activeConflicts.Count > 0 || serviceRecovery != null || nextTitleReview <= through)
            {
                long year = activeDisasters != null ? lastDisasterYear + 1 :
                    activeConflicts.Count > 0 ? lastConflictYear + 1 : long.MaxValue;
                if (serviceRecovery != null) year = Math.Min(year, nextServiceCheck);
                year = Math.Min(year, nextTitleReview);
                if (year > through) break;
                AdvanceImpactWinter(year);
                bool scheduled = serviceRecovery != null && year == nextServiceCheck ||
                    activeDisasters?.Exists(d => d.Kind == "nuclear_war") == true;
                bool beforeProduction = scheduled || year == NextProductionBoundary();
                MaintainNetworks(beforeProduction ? year - 1 : year);
                if (beforeProduction) FoodWeb?.Societies?.AgeSatellites(year);
                if (activeDisasters == null)
                {
                    FoodWeb!.ProjectPlantRecovery(year, habitat);
                    FoodWeb.ProjectSettlementFood(year);
                    CheckCivilianServices(year, false);
                    if (activeConflicts.Count > 0)
                    {
                        if (StepConflicts(year))
                            FoodWeb.ResetSettlementFood(year, (impacts?.TransmissionAt(year) ?? 1) * DisasterLightAt(year));
                        RecordBiosphere(year);
                    }
                    ReviewTitles(year);
                    continue;
                }
                lastDisasterYear = year;
                FoodWeb?.ProjectPlantRecovery(year, habitat);
                FoodWeb?.ProjectSettlementFood(year);
                bool ending = false;
                PlanetsDisasterReport? war = null;
                HashSet<int>? droughtRegions = null;
                foreach (var current in activeDisasters)
                {
                    if (current.Kind == "nuclear_war") war = current;
                    if (current.Kind == "megadrought")
                    {
                        (droughtRegions ??= new()).UnionWith(current.Footprint!.Keys);
                        FoodWeb!.ApplyLocalDisaster(current, year, current.Remaining(year - .5));
                    }
                    double shade = current.Shade(year - .5);
                    if (shade > 0)
                    {
                        disasterShadeYears += shade;
                        DisturbBasalLife(shade, false, year);
                        FoodWeb!.DisturbByImpact(year, -1, shade, false, current.EndYear, 12 * shade,
                            current.Kind == "nuclear_war" ? "wartime smoke" : "volcanic haze");
                    }
                    if (current.EndYear == year)
                        ending = true;
                }
                AdvanceScheduledFoodRoutes(year);
                FoodWeb?.DistributeRelief(year);
                if (war != null)
                {
                    double light = Math.Clamp(SunlightMultiplier * DisasterLightAt(year) * (impacts?.TransmissionAt(year) ?? 1), 0, 1);
                    FoodWeb!.OperateCivilianPower(serviceRecovery?.Outages ?? war.Outages!, light, year);
                }
                if (droughtRegions != null)
                {
                    PlanCivilWater(year);
                    DecideNeighborWater(year, droughtRegions);
                    DecideWaterClaims(year, droughtRegions);
                }
                ResetSettlementFood(year, droughtRegions != null);
                if (droughtRegions != null)
                {
                    RecordWaterAgreements(year);
                    FoodWeb!.RelocateHouseholds(year, GlobalSupplyCheck(year) ? null : droughtRegions, AvailableFreshwater);
                    FoodWeb.AssessDroughtSurvival(year, droughtRegions, AvailableFreshwater);
                    ReportWaterClaims(year);
                    FinishNeighborRequests(year);
                    CheckStandingWaterPartners(year);
                }
                CheckCivilianServices(year, war != null);
                if (StepConflicts(year))
                    FoodWeb!.ResetSettlementFood(year, (impacts?.TransmissionAt(year) ?? 1) * DisasterLightAt(year));
                if (droughtRegions != null) DiscoverConflicts(year, droughtRegions);
                ReviewTitles(year);
                RecordDisasterClimate(year);
                war?.Outages!.Observe(year, FoodWeb?.Societies);
                if (war != null) ObserveSolarPower(year);
                // A blackout can interrupt a previous recovery while no workshop shift is scheduled.
                // Keep the real procurement receipts if this year's work actually ran.
                var watched = NetworkHistory;
                if (watched != null && watched.NetworkObservedYear != year &&
                    (war != null || activeDisasters.Exists(d => d.SolarStorm != null && d.EndYear == year)))
                    watched.ObserveLinks(FoodWeb!, year);
                var life = RecordBiosphere(year);
                if (ending)
                {
                    var cities = new PlanetsImpactReport();
                    FoodWeb!.CensusImpact(cities, false);
                    var census = new PlanetsDisasterCensus(life, cities);
                    for (int i = activeDisasters.Count - 1; i >= 0; i--)
                        if (activeDisasters[i].EndYear == year)
                        {
                            FinishDisaster(activeDisasters[i], census);
                            activeDisasters.RemoveAt(i);
                        }
                    if (activeDisasters.Count == 0) activeDisasters = null;
                }
            }
            AdvanceImpactWinter(through);
            MaintainNetworks(production ? through - 1 : through, workshop);
            FoodWeb?.ProjectPlantRecovery(through, habitat);
            FoodWeb?.ProjectSettlementFood(through);
        }
    }
}

