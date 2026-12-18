using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A paid delivery. Both quantities are stored-food biomass in the same units as settlement stock.</summary>
    public readonly partial struct PlanetsFoodRelief
    {
        public long Year { get; }
        public int FromCivilizationId { get; }
        public int ToCivilizationId { get; }
        public int FromSpeciesId { get; }
        public int ToSpeciesId { get; }
        public int FromRegion { get; }
        public int ToRegion { get; }
        public double FoodSent { get; }
        public double FoodReceived => FoodSent;

        internal PlanetsFoodRelief(long year, PlanetsSettlement from, PlanetsSettlement to, double amount)
        {
            Year = year;
            FromCivilizationId = from.CivilizationId;
            ToCivilizationId = to.CivilizationId;
            FromRegion = from.Region;
            ToRegion = to.Region;
            FromSpeciesId = from.SpeciesId;
            ToSpeciesId = to.SpeciesId;
            FoodSent = amount;
        }
    }

    public sealed partial class PlanetsSocieties
    {
        private readonly Queue<PlanetsFoodRelief> foodRelief = new();
        /// <summary>Latest 256 deliveries. Subscribe to FoodReliefSent to audit an entire experiment.</summary>
        public IReadOnlyCollection<PlanetsFoodRelief> FoodRelief => foodRelief;
        public event Action<PlanetsFoodRelief>? FoodReliefSent;

        internal void RecordRelief(PlanetsFoodRelief delivery)
        {
            if (foodRelief.Count == 256) foodRelief.Dequeue();
            foodRelief.Enqueue(delivery);
            FoodReliefSent?.Invoke(delivery);
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private long lastReliefYear = -1;
        internal const double RationFloor = .55;
        private const double DonorReserve = .60, CarryFraction = .04;

        private static int CompareReliefSites(PlanetsSettlement a, PlanetsSettlement b)
        {
            int region = a.Region.CompareTo(b.Region);
            return region != 0 ? region : a.SpeciesId.CompareTo(b.SpeciesId);
        }

        // Run only at shared physical checkpoints. Looking at an intermediate year cannot dispatch extra food.
        private bool DistributeLocalRelief(long at)
        {
            if (societies == null) return false;
            List<PlanetsSettlement>? requests = null;
            foreach (var site in societies.Settlements)
                if (site.CurrentLevel > 0 && site.Stock > 0 && site.HouseholdFood < RationFloor && RegionInhabitants(site) > 0)
                    (requests ??= new List<PlanetsSettlement>()).Add(site);
            if (requests == null) return false;

            var depots = new Dictionary<int, List<PlanetsSettlement>>();
            foreach (var site in societies.Settlements)
            {
                if (site.CurrentLevel <= 0 || site.Stock <= 0 || site.HouseholdFood <= DonorReserve || RegionInhabitants(site) == 0)
                    continue;
                if (!depots.TryGetValue(site.Region, out var sites))
                    depots.Add(site.Region, sites = new List<PlanetsSettlement>());
                sites.Add(site);
            }
            if (depots.Count == 0) return false;
            requests.Sort(CompareReliefSites);
            var nearby = new List<PlanetsSettlement>();
            bool delivered = false;
            for (int pass = 0; pass < 2; pass++)
                foreach (var to in requests)
                {
                    if (to.HouseholdFood >= RationFloor) continue;
                    nearby.Clear();
                    foreach (var region in neighbors[to.Region])
                        if (region != to.Region && depots.TryGetValue(region, out var sites))
                            nearby.AddRange(sites);
                    nearby.Sort(CompareReliefSites);
                    PlanetsSettlement? previous = null;
                    foreach (var from in nearby)
                    {
                        if (ReferenceEquals(previous, from)) continue; // Some small grids wrap to the same neighbor twice.
                        previous = from;
                        if ((from.CivilizationId == to.CivilizationId) != (pass == 0)) continue;
                        double surplus = (from.HouseholdFood - DonorReserve) * from.Stock;
                        double missing = (RationFloor - to.HouseholdFood) * to.Stock;
                        double carry = CarryFraction * Math.Min(from.Stock, to.Stock);
                        double amount = Math.Min(carry, Math.Min(surplus, missing));
                        if (amount <= 0) continue;
                        from.HouseholdFood -= amount / from.Stock;
                        to.HouseholdFood += amount / to.Stock;
                        societies.RecordRelief(new PlanetsFoodRelief(at, from, to, amount));
                        delivered = true;
                    }
                }
            return delivered;
        }
    }
}
