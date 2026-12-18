using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>One settlement's annual emergency food and water balance, measured after deliveries.</summary>
    public readonly partial struct PlanetsDroughtSurvival
    {
        public long Year { get; }
        public int Region { get; }
        public int CivilizationId { get; }
        public int SpeciesId { get; }
        public long PopulationBefore { get; }
        public long FoodDeaths { get; }
        public long WaterDeaths { get; }
        public long PopulationAfter => PopulationBefore - FoodDeaths - WaterDeaths;
        public double FoodReserve { get; }
        public double FreshwaterAccess { get; }
        public double FoodSufficiency { get; }
        public double WaterSufficiency { get; }

        internal PlanetsDroughtSurvival(long year, PlanetsSettlement site, long before, double water, ref double remainder)
        {
            Year = year; Region = site.Region; SpeciesId = site.SpeciesId; CivilizationId = site.CivilizationId;
            PopulationBefore = before;
            FoodReserve = site.HouseholdFood; FreshwaterAccess = water;
            FoodSufficiency = Math.Clamp(FoodReserve / PlanetsFoodWeb.RationFloor, 0, 1);
            WaterSufficiency = Math.Clamp(water / PlanetsEcology.BasicFreshwater, 0, 1);
            double foodHazard = .12 * (1 - FoodSufficiency);
            double waterHazard = .20 * (1 - WaterSufficiency);
            double hazard = foodHazard + waterHazard;
            double expected = hazard == 0 ? 0 : before * (1 - DetMath.Exp(-hazard)) + remainder;
            long losses = Math.Min(before, RoundCount(expected));
            FoodDeaths = hazard == 0 ? 0 : Math.Min(losses, RoundCount(losses * foodHazard / hazard));
            WaterDeaths = losses - FoodDeaths;
            remainder = expected - losses;
        }

        private static long RoundCount(double x) => checked((long)Math.Floor(Math.Max(0, x) + .5));
    }

    public sealed partial class PlanetsSettlement
    {
        internal long LastDroughtAssessment = -1;
        internal double DroughtDeathRemainder;
    }

    public sealed partial class PlanetsSocieties
    {
        private readonly Queue<PlanetsDroughtSurvival> droughtSurvival = new();
        public IReadOnlyCollection<PlanetsDroughtSurvival> DroughtSurvival => droughtSurvival;
        public event Action<PlanetsDroughtSurvival>? DroughtSurvivalObserved;
        internal void ObserveDrought(PlanetsDroughtSurvival reading)
        {
            if (droughtSurvival.Count == 512) droughtSurvival.Dequeue();
            droughtSurvival.Enqueue(reading);
            DroughtSurvivalObserved?.Invoke(reading);
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        // A shared ecological stock may contain both a settled species and unrelated wildlife.
        private Dictionary<FoodWebPopulation, Dictionary<int, HashSet<int>>> ShelteredResidents(IReadOnlyDictionary<int, double> footprint)
        {
            var sheltered = new Dictionary<FoodWebPopulation, Dictionary<int, HashSet<int>>>();
            if (societies == null) return sheltered;
            foreach (var site in societies.Settlements)
            {
                if (!footprint.ContainsKey(site.Region) || RegionInhabitants(site) <= 0) continue;
                var pop = SettlementPopulation(site);
                if (!sheltered.TryGetValue(pop, out var regions)) sheltered.Add(pop, regions = new());
                if (!regions.TryGetValue(site.Region, out var species)) regions.Add(site.Region, species = new());
                species.Add(site.SpeciesId);
            }
            return sheltered;
        }

        private void ProtectResidents(FoodWebPopulation pop, int region, HashSet<int> protectedIds, double wildSurvival)
        {
            var slot = censusSlots[pop];
            if (slot.Species.Count == 1) return;
            double retained = 0;
            foreach (var species in slot.Species)
                retained += species.Fraction(region) * (protectedIds.Contains(species.Id) ? 1 : wildSurvival);
            foreach (var species in slot.Species)
            {
                bool sheltered = protectedIds.Contains(species.Id);
                species.Share![region] *= (sheltered ? 1 : wildSurvival) / retained;
                if (!sheltered && species.Residents != null)
                    species.Residents[region] = Whole(species.Residents[region] * wildSurvival);
            }
            pop.Stock[region] *= retained;
            slot.PreviousStock[region] = pop.Stock[region]; // The affected wild cohorts were already counted individually.
        }

        private static void ApplyResidentLoss(PlanetsSettlement site, CensusSlot slot, CensusSpecies species,
            FoodWebPopulation pop, long residents, long after)
        {
            int region = site.Region;
            double survivorShare = (double)after / residents;
            double retained = 1 - species.Fraction(region) * (1 - survivorShare);
            if (slot.Species.Count == 1) retained = survivorShare;
            if (slot.Species.Count > 1 && retained > 0)
                foreach (var member in slot.Species)
                    member.Share![region] *= (member == species ? survivorShare : 1) / retained;
            pop.Stock[region] *= retained;
            slot.PreviousStock[region] = pop.Stock[region];
            species.Residents![region] = after;
            species.Total -= residents - after;
            site.Stock *= survivorShare;
            site.TrainedHelpers *= survivorShare;
            site.Apprentices *= survivorShare;
        }

        internal long ApplyConflictLoss(PlanetsSettlement site, double fraction, double exposureLimit)
        {
            var pop = SettlementPopulation(site);
            if (!censusSlots.TryGetValue(pop, out var slot)) return 0;
            var species = slot.Species.Find(s => s.Id == site.SpeciesId);
            if (species?.Residents == null) return 0;
            long residents = species.Residents[site.Region];
            long lost = Whole(fraction * Math.Min(residents, exposureLimit));
            if (lost > 0) ApplyResidentLoss(site, slot, species, pop, residents, residents - lost);
            return lost;
        }

        internal void AssessDroughtSurvival(long year, HashSet<int> regions, Func<int, long, double> availableWater)
        {
            if (societies == null) return;
            bool lostResidents = false;
            for (int i = societies.Settlements.Count - 1; i >= 0; i--)
            {
                var site = societies.Settlements[i];
                if (!regions.Contains(site.Region)) continue;
                var pop = SettlementPopulation(site);
                if (!censusSlots.TryGetValue(pop, out var slot)) continue;
                var species = slot.Species.Find(s => s.Id == site.SpeciesId);
                if (species?.Residents == null) continue;
                int region = site.Region;
                long residents = species.Residents[region];
                if (residents <= 0 || site.LastDroughtAssessment == year) continue;
                if (site.LastDroughtAssessment != year - 1) site.DroughtDeathRemainder = 0;
                site.LastDroughtAssessment = year;
                var reading = new PlanetsDroughtSurvival(year, site, residents, availableWater(region, year), ref site.DroughtDeathRemainder);
                if (reading.PopulationAfter < residents)
                {
                    ApplyResidentLoss(site, slot, species, pop, residents, reading.PopulationAfter);
                    lostResidents = true;
                    if (reading.PopulationAfter == 0)
                    {
                        societies.Report(year, site, 0, "The settlement lost its last residents to a shortage of food or drinking water.");
                        societies.Remove(i);
                        if (pop.Stock[region] == 0)
                        {
                            var causes = new string[RegionCount];
                            causes[region] = "The last local residents died during the drought.";
                            SettlementPopulation(site, out var hunter, out var animal);
                            Commit(pop, causes, hunter != null, animal, onlyRegion: region);
                        }
                    }
                }
                societies.ObserveDrought(reading);
            }
            if (lostResidents)
            {
                societies.ResolveGridLosses(year);
                UpdatePopulationCounts(shock: true);
                societies.CurrentLevel = 0;
                foreach (var site in societies.Settlements) societies.CurrentLevel = Math.Max(societies.CurrentLevel, site.CurrentLevel);
            }
        }
    }
}
