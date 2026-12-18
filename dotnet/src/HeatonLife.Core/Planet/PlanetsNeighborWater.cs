using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A decision about emergency drinking water between neighboring settlements (spec/planets.md).</summary>
    public sealed partial class PlanetsWaterRequestEvent
    {
        public long Year { get; }
        public long StartedYear { get; }
        public string Phase { get; }
        public string Reason { get; }
        public int RequesterRegion { get; }
        public int NeighborRegion { get; }
        public int RequesterCivilizationId { get; }
        public int NeighborCivilizationId { get; }
        public double RequesterBefore { get; }
        public double NeighborBefore { get; }
        public double Requested { get; }
        public double Delivered { get; }
        public double RequesterAfter { get; }
        public double NeighborAfter { get; }
        public double DomesticWater { get; }
        public IReadOnlyList<int> DomesticDonorRegions { get; }

        internal PlanetsWaterRequestEvent(long year, PlanetsNeighborWaterEpisode episode, string phase, string reason,
            double requesterBefore, double neighborBefore, double requested, double delivered, double requesterAfter,
            double neighborAfter, double domestic, int[] donors)
        {
            Year = year; StartedYear = episode.Started; Phase = phase; Reason = reason;
            RequesterRegion = episode.Region; NeighborRegion = episode.NeighborRegion;
            RequesterCivilizationId = episode.Site.CivilizationId; NeighborCivilizationId = episode.Neighbor?.CivilizationId ?? -1;
            RequesterBefore = requesterBefore; NeighborBefore = neighborBefore; Requested = requested; Delivered = delivered;
            RequesterAfter = requesterAfter; NeighborAfter = neighborAfter; DomesticWater = domestic;
            DomesticDonorRegions = Array.AsReadOnly(donors);
        }
    }

    internal sealed partial class PlanetsNeighborWaterEpisode
    {
        internal readonly PlanetsSettlement Site;
        internal readonly int Region;
        internal readonly long Started;
        internal PlanetsSettlement? Neighbor;
        internal int NeighborRegion = -1;
        internal string Phase = "";
        internal long LastConsidered;
        internal double Delivered, RequesterBefore, NeighborBefore;
        internal PlanetsNeighborWaterEpisode(PlanetsSettlement site, long year)
        {
            Site = site; Region = site.Region; Started = year; LastConsidered = year;
        }
    }

    public sealed partial class PlanetsEcology
    {
        private readonly List<PlanetsWaterRequestEvent> waterRequestHistory = new();
        public IReadOnlyList<PlanetsWaterRequestEvent> WaterRequestHistory => waterRequestHistory;
        public event Action<PlanetsWaterRequestEvent>? WaterRequestObserved;
        private readonly Dictionary<PlanetsSettlement, PlanetsNeighborWaterEpisode> neighborWaterNeeds = new();
        private readonly List<(int from, int to, PlanetsNeighborWaterEpisode episode)> foreignWaterLinks = new();
        private readonly Dictionary<(int donor, int recipient), double> foreignEdgeUse = new();
        private long neighborWaterYear = -1;

        // Domestic aid and existing water rights come first. Imported emergency water cannot be re-exported.
        private double ForeignWaterCapacity(int donor, int recipient, long year, double initial)
        {
            double local = LandscapeFreshwater(donor, year);
            foreignEdgeUse.TryGetValue((donor, recipient), out double used);
            double unusedCapacity = CivilWaterEdgeFraction * Math.Min(initial, local) - used;
            return Math.Max(0, Math.Min(unusedCapacity,
                Math.Min(AvailableFreshwater(donor, year), local) - BasicFreshwater));
        }

        private double DeliverForeignWater(int donor, int recipient, long year, double initial, PlanetsNeighborWaterEpisode episode)
        {
            episode.RequesterBefore = AvailableFreshwater(recipient, year);
            episode.NeighborBefore = AvailableFreshwater(donor, year);
            double amount = Math.Min(ForeignWaterCapacity(donor, recipient, year, initial),
                BasicFreshwater - AvailableFreshwater(recipient, year));
            if (amount <= MinimumWaterFlow) return 0;
            foreignEdgeUse.TryGetValue((donor, recipient), out double used);
            foreignEdgeUse[(donor, recipient)] = used + amount;
            TransferFreshwater(donor, recipient, amount, drinkingOnly: true);
            return amount;
        }

        private void RefreshNeighborWater(long year)
        {
            foreignEdgeUse.Clear();
            if (foreignWaterLinks.Count == 0 || year != neighborWaterYear) return;
            var initial = new Dictionary<int, double>();
            foreach (var link in foreignWaterLinks)
                if (!initial.ContainsKey(link.from)) initial.Add(link.from, AvailableFreshwater(link.from, year));
            foreach (var link in foreignWaterLinks)
            {
                var e = link.episode;
                e.Delivered = e.Neighbor == null || HasDirectDiversion(link.from, link.to) ||
                    e.Site.Region != link.to || e.Neighbor.Region != link.from ||
                    !CanArrangeWater(e.Site) || !CanArrangeWater(e.Neighbor) ? 0 :
                    DeliverForeignWater(link.from, link.to, year, initial[link.from], e);
            }
        }

        private double DomesticWaterDelivered(int region, int civilization)
        {
            double amount = 0;
            if (civilDiversions != null)
                foreach (var link in civilDiversions)
                    if (link.Target == region && link.To.CivilizationId == civilization) amount += link.Amount;
            return amount;
        }

        private (int region, int civilization, double amount) OutsideWaterAtDecision(int region, int civilization, long year)
        {
            foreach (var episode in neighborWaterNeeds.Values)
                if (episode.LastConsidered == year && episode.Region == region &&
                    episode.Site.CivilizationId == civilization && episode.Neighbor != null)
                    return (episode.NeighborRegion, episode.Neighbor.CivilizationId, episode.Delivered);
            return (-1, -1, 0);
        }

        private void PublishWaterRequest(long year, PlanetsNeighborWaterEpisode episode, string phase, string reason,
            double before, double neighborBefore, double requested, double delivered)
        {
            var donors = new List<int>();
            if (civilDiversions != null)
                foreach (var link in civilDiversions)
                    if (link.Target == episode.Region && link.To.CivilizationId == episode.Site.CivilizationId &&
                        link.Amount > MinimumWaterFlow && !donors.Contains(link.Source)) donors.Add(link.Source);
            donors.Sort();
            double domestic = DomesticWaterDelivered(episode.Region, episode.Site.CivilizationId);
            var notice = new PlanetsWaterRequestEvent(year, episode, phase, reason, before, neighborBefore,
                requested, delivered, AvailableFreshwater(episode.Region, year),
                episode.NeighborRegion < 0 ? 0 : AvailableFreshwater(episode.NeighborRegion, year), domestic, donors.ToArray());
            waterRequestHistory.Add(notice);
            WaterRequestObserved?.Invoke(notice);
        }

        private void CloseWaterRequest(long year, PlanetsNeighborWaterEpisode episode, string reason)
        {
            if (episode.Phase == "agreement" || episode.Phase == "declined")
                PublishWaterRequest(year, episode, "closed", reason, AvailableFreshwater(episode.Region, year),
                    AvailableFreshwater(episode.NeighborRegion, year), 0, 0);
            episode.Phase = "";
            episode.Neighbor = null;
            episode.NeighborRegion = -1;
        }

        private bool HasDirectDiversion(int a, int b) => exchanges?.Exists(r => r.Action.Kind == "divert_freshwater" &&
            (r.Action.Region == a && r.Action.TargetRegion == b || r.Action.Region == b && r.Action.TargetRegion == a)) == true;

        private void DecideNeighborWater(long year, HashSet<int> footprint)
        {
            var web = FoodWeb!;
            var culture = web.Societies;
            if (culture == null) return;
            neighborWaterYear = year;
            foreignWaterLinks.Clear();
            foreignEdgeUse.Clear();
            var sites = new List<PlanetsSettlement>();
            var neighbors = new Dictionary<int, List<PlanetsSettlement>>();
            var area = new HashSet<int>(footprint);
            foreach (int region in footprint) area.UnionWith(web.DisasterNeighbors(region));
            foreach (var site in culture.Settlements)
            {
                if (!area.Contains(site.Region) || !CanArrangeWater(site)) continue;
                if (!neighbors.TryGetValue(site.Region, out var group)) neighbors[site.Region] = group = new();
                group.Add(site);
                if (footprint.Contains(site.Region)) sites.Add(site);
            }
            int Compare(PlanetsSettlement a, PlanetsSettlement b)
            {
                int c = CompareWaterSites(a, b);
                return c != 0 ? c : a.CivilizationId.CompareTo(b.CivilizationId);
            }
            sites.Sort(Compare);
            var initial = new Dictionary<int, double>();
            foreach (int region in neighbors.Keys) initial.Add(region, AvailableFreshwater(region, year));
            ReviewWaterAgreements(year, footprint, neighbors);
            var represented = new HashSet<(int region, int civilization)>();
            foreach (var site in sites)
            {
                if (!represented.Add((site.Region, site.CivilizationId))) continue;
                int region = site.Region;
                neighborWaterNeeds.TryGetValue(site, out var episode);
                if (episode != null && episode.Region != region)
                {
                    CloseWaterRequest(year, episode, "settlement_lost");
                    neighborWaterNeeds.Remove(site);
                    episode = null;
                }
                if (episode != null) episode.LastConsidered = year;
                double raw = LandscapeFreshwater(region, year);
                raw += StoredWaterForHouseholds(region, year, raw);
                if (raw >= BasicFreshwater - MinimumWaterFlow)
                {
                    if (episode != null)
                    {
                        CloseWaterRequest(year, episode, "supply_restored");
                        neighborWaterNeeds.Remove(site);
                    }
                    continue;
                }
                PlanetsSettlement? best = null;
                double capacity = -1;
                PlanetsSettlement? preferred = null;
                double preferredCapacity = 0;
                bool previousAvailable = false;
                foreach (int other in web.DisasterNeighbors(region))
                {
                    if (other == region || !neighbors.TryGetValue(other, out var group) || HasDirectDiversion(region, other)) continue;
                    foreach (var candidate in group)
                    {
                        if (candidate.CivilizationId == site.CivilizationId) continue;
                        if (episode?.Neighbor == candidate && episode.NeighborRegion == other) previousAvailable = true;
                        double spare = ForeignWaterCapacity(other, region, year, initial[other]);
                        if (spare > MinimumWaterFlow && standingByParties.ContainsKey((region, site.CivilizationId, other, candidate.CivilizationId)) &&
                            (preferred == null || spare > preferredCapacity || spare == preferredCapacity && Compare(candidate, preferred) < 0))
                        {
                            preferred = candidate;
                            preferredCapacity = spare;
                        }
                        if (best == null || spare > capacity || spare == capacity && Compare(candidate, best) < 0)
                        {
                            best = candidate;
                            capacity = spare;
                        }
                    }
                }
                if (preferred != null)
                {
                    best = preferred;
                    capacity = preferredCapacity;
                }
                if (episode?.Neighbor != null && !previousAvailable)
                    CloseWaterRequest(year, episode, "settlement_lost");
                if (best == null)
                {
                    neighborWaterNeeds.Remove(site);
                    continue;
                }
                if (episode == null)
                {
                    episode = new PlanetsNeighborWaterEpisode(site, year);
                    neighborWaterNeeds.Add(site, episode);
                    if (preferred == null) continue;
                }
                double before = AvailableFreshwater(region, year), need = BasicFreshwater - before;
                if (need <= MinimumWaterFlow)
                {
                    if (episode.Neighbor != null) CloseWaterRequest(year, episode, "supply_restored");
                    else if (episode.Phase != "local" && initial[region] >= BasicFreshwater - MinimumWaterFlow &&
                        civilDiversions?.Exists(link => link.Target == region && link.To.CivilizationId == site.CivilizationId &&
                            link.Amount > MinimumWaterFlow) == true)
                        PublishWaterRequest(year, episode, "local", "domestic_relief", before, 0, BasicFreshwater - raw, 0);
                    episode.Phase = "local";
                    continue;
                }
                if (episode.Neighbor != null && capacity > MinimumWaterFlow && best != episode.Neighbor &&
                    (preferred != null || ForeignWaterCapacity(episode.NeighborRegion, region, year, initial[episode.NeighborRegion]) <= MinimumWaterFlow))
                    CloseWaterRequest(year, episode, "alternate_supplier");
                if (episode.Neighbor == null)
                {
                    episode.Neighbor = best;
                    episode.NeighborRegion = best.Region;
                    if (!standingByParties.ContainsKey((region, site.CivilizationId, best.Region, best.CivilizationId)))
                        PublishWaterRequest(year, episode, "request", "unmet_need", before,
                            AvailableFreshwater(best.Region, year), need, 0);
                }
                int donor = episode.NeighborRegion;
                double neighborBefore = AvailableFreshwater(donor, year);
                double delivered = DeliverForeignWater(donor, region, year, initial[donor], episode);
                episode.Delivered = delivered;
                string phase = delivered > 0 ? "agreement" : "declined";
                if (delivered > 0)
                {
                    foreignWaterLinks.Add((donor, region, episode));
                    web.RefreshWaterDiversions = RefreshWaterDiversions;
                }
                if (standingByParties.ContainsKey((region, site.CivilizationId, donor, episode.Neighbor.CivilizationId)))
                {
                    episode.Phase = "standing";
                    continue;
                }
                if (episode.Phase != phase)
                    PublishWaterRequest(year, episode, phase, delivered > 0 ? "spare_water" : "no_surplus",
                        before, neighborBefore, need, delivered);
                episode.Phase = phase;
            }
        }

        private void FinishNeighborRequests(long year)
        {
            if (neighborWaterNeeds.Count == 0) return;
            var ended = new List<PlanetsSettlement>();
            foreach (var entry in neighborWaterNeeds)
            {
                var episode = entry.Value;
                bool present = episode.LastConsidered == year && episode.Site.Region == episode.Region && CanArrangeWater(episode.Site) &&
                    FoodWeb!.Societies!.SiteInRegion(episode.Site, episode.Region) == episode.Site;
                bool continues = present && activeDisasters!.Exists(d => d.Kind == "megadrought" &&
                    d.EndYear > year && d.Footprint!.ContainsKey(episode.Region));
                if (continues) continue;
                CloseWaterRequest(year, episode, present ? "drought_ended" : "settlement_lost");
                ended.Add(entry.Key);
            }
            foreach (var site in ended) neighborWaterNeeds.Remove(site);
        }
    }
}
