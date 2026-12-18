using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A dated consignment from a civilization's freight network, or the closure of a previously supplied request.</summary>
    public readonly partial struct PlanetsDistantFoodRelief : IEquatable<PlanetsDistantFoodRelief>
    {
        public long Year { get; }
        public long FirstNeedYear { get; }
        public long FirstDeliveryYear { get; }
        public int CivilizationId { get; }
        public int FromRegion => Route.Count == 0 ? -1 : Route[0];
        public int ToRegion => Route.Count == 0 ? -1 : Route[Route.Count - 1];
        public int FromSpeciesId { get; }
        public int ToSpeciesId { get; }
        public double FoodSent { get; }
        public double FoodReceived => FoodSent;
        private readonly IReadOnlyList<int>? route;
        public IReadOnlyList<int> Route => route ?? Array.Empty<int>();
        public int Distance => Math.Max(0, Route.Count - 1);
        public double RouteCapacity { get; }
        public double SourceBefore { get; }
        public double SourceAfter { get; }
        public double TargetBefore { get; }
        public double TargetAfter { get; }
        public bool Active => FoodSent > 0;
        public bool FirstDelivery => Active && FirstDeliveryYear == Year;
        public bool RationMet => TargetAfter >= PlanetsFoodWeb.RationFloor - PlanetsFoodWeb.PantryTolerance;

        internal PlanetsDistantFoodRelief(long year, long firstNeed, long firstDispatch, PlanetsSettlement sender,
            PlanetsSettlement recipient, IReadOnlyList<int> route, double amount, double capacity,
            double sourceBefore, double sourceAfter, double targetBefore, double targetAfter)
        {
            Year = year; FirstNeedYear = firstNeed; FirstDeliveryYear = firstDispatch; CivilizationId = recipient.CivilizationId;
            FromSpeciesId = sender.SpeciesId; ToSpeciesId = recipient.SpeciesId; this.route = route;
            FoodSent = amount; RouteCapacity = capacity; SourceBefore = sourceBefore; SourceAfter = sourceAfter;
            TargetBefore = targetBefore; TargetAfter = targetAfter;
        }

        public bool Equals(PlanetsDistantFoodRelief other) => Year == other.Year && FirstNeedYear == other.FirstNeedYear &&
            FirstDeliveryYear == other.FirstDeliveryYear && CivilizationId == other.CivilizationId &&
            FromSpeciesId == other.FromSpeciesId && ToSpeciesId == other.ToSpeciesId && FoodSent == other.FoodSent &&
            RouteCapacity == other.RouteCapacity && SourceBefore == other.SourceBefore && SourceAfter == other.SourceAfter &&
            TargetBefore == other.TargetBefore && TargetAfter == other.TargetAfter &&
            SameRoute(other.Route);
        private bool SameRoute(IReadOnlyList<int> other)
        {
            if (Route.Count != other.Count) return false;
            for (int i = 0; i < Route.Count; i++) if (Route[i] != other[i]) return false;
            return true;
        }
        public override bool Equals(object? obj) => obj is PlanetsDistantFoodRelief receipt && Equals(receipt);
        public override int GetHashCode() => HashCode.Combine(Year, FirstNeedYear, CivilizationId, FromSpeciesId, ToSpeciesId, FoodSent);
    }

    public sealed partial class PlanetsSocieties
    {
        private readonly Queue<PlanetsDistantFoodRelief> distantFoodRelief = new();
        public IReadOnlyCollection<PlanetsDistantFoodRelief> DistantFoodRelief => distantFoodRelief;
        public event Action<PlanetsDistantFoodRelief>? DistantFoodReliefObserved;
        internal void ObserveDistantFood(PlanetsDistantFoodRelief entry)
        {
            if (distantFoodRelief.Count == 256) distantFoodRelief.Dequeue();
            distantFoodRelief.Enqueue(entry);
            DistantFoodReliefObserved?.Invoke(entry);
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        internal const double PantryTolerance = 1e-12;
        private const double MinimumFreight = 1e-18;
        private const int MaxReliefDistance = 6;

        private sealed partial class DistrictRequest
        {
            internal readonly int Region;
            internal readonly long Since;
            internal long FirstDispatch = -1, LastSeen;
            internal PlanetsSettlement? Supplier;
            internal IReadOnlyList<int>? LastPath;

            internal DistrictRequest(int region, long year) { Region = region; Since = LastSeen = year; }
        }
        private readonly Dictionary<PlanetsSettlement, DistrictRequest> districtRequests = new();

        private bool FreightSite(PlanetsSettlement site) => site.CurrentLevel >= 4 && site.Stock > 0 &&
            site.Industry.PublicWorks > 0 && RegionInhabitants(site) > 0;

        private void EndDistrictRequest(long at, PlanetsSettlement to, DistrictRequest need)
        {
            if (need.Supplier == null || need.LastPath == null) return;
            var from = need.Supplier;
            bool StillThere(PlanetsSettlement site, int region)
            {
                if (site.Region != region || RegionInhabitants(site) <= 0) return false;
                foreach (var current in societies!.Settlements) if (current == site) return true;
                return false;
            }
            double sender = StillThere(from, need.LastPath[0]) ? from.HouseholdFood : 0;
            double receiver = StillThere(to, need.Region) ? to.HouseholdFood : 0;
            societies!.ObserveDistantFood(new(at, need.Since, need.FirstDispatch, from, to, need.LastPath,
                0, 0, sender, sender, receiver, receiver));
        }

        private static bool FoodRadio(PlanetsSettlement site) => site.CurrentLevel >= 8 &&
            site.Industry.PowerConsumed > 0 && site.Industry.ElectronicReadings > 0;

        private bool DispatchDistantFood(long at)
        {
            var ready = new List<PlanetsSettlement>();
            List<PlanetsSettlement>? early = null;
            foreach (var site in societies!.Settlements)
            {
                if (site.HouseholdFood >= RationFloor - PantryTolerance || !FreightSite(site)) continue;
                if (!districtRequests.TryGetValue(site, out var request) || request.Region != site.Region)
                {
                    if (request != null) EndDistrictRequest(at, site, request);
                    districtRequests[site] = new(site.Region, at);
                    if (FoodRadio(site) && societies.HasSatelliteService(site.CivilizationId))
                        (early ??= new()).Add(site);
                    continue;
                }
                request.LastSeen = at;
                if (at > request.Since) ready.Add(site);
            }
            if (districtRequests.Count > 0)
            {
                List<PlanetsSettlement>? ended = null;
                foreach (var pair in districtRequests)
                    if (pair.Value.LastSeen != at) (ended ??= new()).Add(pair.Key);
                if (ended != null)
                {
                    ended.Sort(CompareReliefSites);
                    foreach (var site in ended)
                    {
                        EndDistrictRequest(at, site, districtRequests[site]);
                        districtRequests.Remove(site);
                    }
                }
            }
            if (ready.Count == 0 && early == null) return false;
            ready.Sort(CompareReliefSites);
            // A radio request cannot preempt previously confirmed freight.
            if (early != null)
            {
                early.Sort(CompareReliefSites);
                ready.AddRange(early);
            }
            var hubs = new Dictionary<(int civ, int region), List<PlanetsSettlement>>();
            var capacity = new Dictionary<PlanetsSettlement, double>();
            foreach (var site in societies.Settlements)
            {
                if (!FreightSite(site)) continue;
                double mass = site.Stock * Math.Min(.10, site.Industry.PublicWorks);
                if (mass <= MinimumFreight) continue;
                var key = (site.CivilizationId, site.Region);
                if (!hubs.TryGetValue(key, out var locals)) hubs.Add(key, locals = new());
                locals.Add(site);
                capacity.Add(site, mass);
            }
            bool delivered = false;
            foreach (var to in ready)
                if (capacity.TryGetValue(to, out double space) && space > MinimumFreight)
                    delivered |= SendDistantCargo(at, to, hubs, capacity);
            return delivered;
        }

        private sealed class ReliefStop
        {
            internal readonly PlanetsSettlement Site;
            internal readonly ReliefStop? Prior;
            internal readonly int Edges;
            internal readonly double Space;
            internal ReliefStop(PlanetsSettlement site, ReliefStop? prior, double space)
            { Site = site; Prior = prior; Edges = prior == null ? 0 : prior.Edges + 1; Space = space; }
        }

        private bool SendDistantCargo(long at, PlanetsSettlement to,
            Dictionary<(int civ, int region), List<PlanetsSettlement>> hubs,
            Dictionary<PlanetsSettlement, double> capacity)
        {
            var request = districtRequests[to];
            bool immediate = request.Since == at;
            var seen = new HashSet<int> { to.Region };
            var frontier = new List<ReliefStop> { new(to, null, capacity[to]) };
            var approaches = new Dictionary<int, ReliefStop>();
            var nextRegions = new List<int>();
            ReliefStop? best = null;
            double most = MinimumFreight;
            double missing = (RationFloor - to.HouseholdFood) * to.Stock;
            bool water = DepthAt(to.Region) > 0;
            for (int distance = 1; frontier.Count > 0 && distance <= MaxReliefDistance; distance++)
            {
                // Complete a whole distance layer before choosing which predecessor can carry the most cargo.
                approaches.Clear();
                foreach (var stop in frontier)
                    foreach (int next in neighbors[stop.Site.Region])
                    {
                        if (seen.Contains(next) || (DepthAt(next) > 0) != water || !hubs.ContainsKey((to.CivilizationId, next))) continue;
                        if (!approaches.TryGetValue(next, out var prior) || stop.Space > prior.Space)
                            approaches[next] = stop;
                    }
                nextRegions.Clear(); nextRegions.AddRange(approaches.Keys); nextRegions.Sort();
                frontier.Clear();
                foreach (int next in nextRegions)
                {
                    seen.Add(next);
                    var previous = approaches[next];
                    PlanetsSettlement? relay = null;
                    foreach (var site in hubs[(to.CivilizationId, next)])
                    {
                        double room = capacity[site];
                        if (room <= MinimumFreight) continue;
                        if (relay == null || room > capacity[relay] || room == capacity[relay] && site.SpeciesId < relay.SpeciesId)
                            relay = site;
                        if (previous.Edges == 0) continue; // Direct neighbors already answered the local request.
                        if (immediate && !FoodRadio(site)) continue;
                        double pathCapacity = Math.Min(previous.Space, room);
                        double mass = Math.Min(missing, Math.Min((site.HouseholdFood - DonorReserve) * site.Stock, pathCapacity));
                        if (mass > most || best != null && mass == most && (previous.Edges + 1 < best.Edges ||
                            previous.Edges + 1 == best.Edges && CompareReliefSites(site, best.Site) < 0))
                        {
                            best = new ReliefStop(site, previous, pathCapacity);
                            most = mass;
                        }
                    }
                    if (relay != null && previous.Edges + 1 < MaxReliefDistance)
                        frontier.Add(new ReliefStop(relay, previous, Math.Min(previous.Space, capacity[relay])));
                }
            }
            if (best == null) return false;
            var from = best.Site;
            double sourceBefore = from.HouseholdFood, targetBefore = to.HouseholdFood;
            from.HouseholdFood -= most / from.Stock;
            to.HouseholdFood += most / to.Stock;
            var path = new int[best.Edges + 1];
            int index = 0;
            for (ReliefStop? stop = best; stop != null; stop = stop.Prior)
            {
                capacity[stop.Site] -= most;
                path[index++] = stop.Site.Region;
            }
            request.Supplier = from;
            request.LastPath = Array.AsReadOnly(path);
            if (request.FirstDispatch < 0) request.FirstDispatch = at;
            if (immediate) societies!.RecordSatelliteUse(at, "food", from, to);
            societies!.ObserveDistantFood(new(at, request.Since, request.FirstDispatch, from, to, request.LastPath,
                most, best.Space, sourceBefore, from.HouseholdFood, targetBefore, to.HouseholdFood));
            return true;
        }

        internal bool DistributeRelief(long at)
        {
            if (lastReliefYear == at || societies == null) return false;
            lastReliefYear = at;
            bool local = societies.Settlements.Count > 1 && DistributeLocalRelief(at);
            if (societies.Settlements.Count == 0 && districtRequests.Count == 0) return local;
            return DispatchDistantFood(at) || local;
        }
    }
}
