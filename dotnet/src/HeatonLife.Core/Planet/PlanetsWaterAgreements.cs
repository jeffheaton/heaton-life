using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A standing offer between two local civilizations to share spare drinking water.</summary>
    public sealed partial class PlanetsWaterAgreement
    {
        internal PlanetsSettlement RequesterSite, NeighborSite;
        public long FormedYear { get; }
        public int RequesterRegion { get; }
        public int NeighborRegion { get; }
        public int RequesterCivilizationId { get; }
        public int NeighborCivilizationId { get; }
        public string Status { get; internal set; } = "available";
        public long LastDeliveryYear { get; internal set; }
        public double LastDelivered { get; internal set; }

        internal PlanetsWaterAgreement(long year, PlanetsNeighborWaterEpisode shipment)
        {
            RequesterSite = shipment.Site;
            NeighborSite = shipment.Neighbor!;
            FormedYear = LastDeliveryYear = year;
            RequesterRegion = shipment.Region;
            NeighborRegion = shipment.NeighborRegion;
            RequesterCivilizationId = shipment.Site.CivilizationId;
            NeighborCivilizationId = shipment.Neighbor!.CivilizationId;
            LastDelivered = shipment.Delivered;
        }
    }

    public sealed partial class PlanetsWaterAgreementEvent
    {
        public long Year { get; }
        public long FormedYear { get; }
        public int RequesterRegion { get; }
        public int NeighborRegion { get; }
        public int RequesterCivilizationId { get; }
        public int NeighborCivilizationId { get; }
        public string Phase { get; }
        public string Reason { get; }
        public double RequesterBefore { get; }
        public double NeighborBefore { get; }
        public double Requested { get; }
        public double Delivered { get; }
        public double RequesterAfter { get; }
        public double NeighborAfter { get; }

        internal PlanetsWaterAgreementEvent(long year, PlanetsWaterAgreement route, string phase, string reason,
            double requesterBefore, double neighborBefore, double delivered)
        {
            Year = year; FormedYear = route.FormedYear;
            RequesterRegion = route.RequesterRegion; NeighborRegion = route.NeighborRegion;
            RequesterCivilizationId = route.RequesterCivilizationId; NeighborCivilizationId = route.NeighborCivilizationId;
            Phase = phase; Reason = reason;
            RequesterBefore = requesterBefore; NeighborBefore = neighborBefore;
            Requested = Math.Max(0, PlanetsEcology.BasicFreshwater - requesterBefore);
            Delivered = delivered;
            RequesterAfter = requesterBefore + delivered; NeighborAfter = neighborBefore - delivered;
        }
    }

    public sealed partial class PlanetsEcology
    {
        private readonly List<PlanetsWaterAgreement> waterAgreements = new();
        private readonly List<PlanetsWaterAgreementEvent> waterAgreementHistory = new();
        public IReadOnlyList<PlanetsWaterAgreement> WaterAgreements => waterAgreements;
        public IReadOnlyList<PlanetsWaterAgreementEvent> WaterAgreementHistory => waterAgreementHistory;
        public event Action<PlanetsWaterAgreementEvent>? WaterAgreementObserved;

        private readonly Dictionary<int, (long start, long last)> localDroughtPeriods = new();
        private readonly Dictionary<(int, int, int, int), long> firstWaterDeliveries = new();
        private readonly Dictionary<(int, int, int, int), PlanetsWaterAgreement> standingByParties = new();
        private readonly List<(PlanetsWaterAgreement route, string status, double home, double donor)> waterReviews = new();

        private static (int, int, int, int) Parties(PlanetsWaterAgreement route) =>
            (route.RequesterRegion, route.RequesterCivilizationId, route.NeighborRegion, route.NeighborCivilizationId);

        private void PublishWaterAgreement(long year, PlanetsWaterAgreement route, string phase, string reason,
            double home, double donor, double delivered)
        {
            var notice = new PlanetsWaterAgreementEvent(year, route, phase, reason, home, donor, delivered);
            waterAgreementHistory.Add(notice);
            WaterAgreementObserved?.Invoke(notice);
        }

        private void ReviewWaterAgreements(long year, HashSet<int> footprint,
            Dictionary<int, List<PlanetsSettlement>> eligible)
        {
            waterReviews.Clear();
            foreach (int region in footprint)
            {
                localDroughtPeriods.TryGetValue(region, out var previous);
                long start = previous.last == year - 1 && previous.start > 0 ? previous.start : year;
                localDroughtPeriods[region] = (start, year);
            }
            bool Present(int region, int civ) => eligible.TryGetValue(region, out var sites) &&
                sites.Exists(s => s.CivilizationId == civ);
            foreach (var route in waterAgreements)
            {
                int home = route.RequesterRegion, donor = route.NeighborRegion;
                if (!footprint.Contains(home) && !footprint.Contains(donor)) continue;
                double before = AvailableFreshwater(home, year), neighbor = AvailableFreshwater(donor, year);
                string status;
                if (!Present(home, route.RequesterCivilizationId) || !Present(donor, route.NeighborCivilizationId))
                    status = "settlement_lost";
                else if (HasDirectDiversion(home, donor)) status = "direct_canal";
                else status = ForeignWaterCapacity(donor, home, year, neighbor) > MinimumWaterFlow ? "available" : "suspended";
                waterReviews.Add((route, status, before, neighbor));
            }
        }

        private bool WaterPartyPresent(int region, int civilization, ref PlanetsSettlement site)
        {
            var culture = FoodWeb!.Societies!;
            if (site.Region == region && site.CivilizationId == civilization &&
                culture.SiteInRegion(site, region) == site && CanArrangeWater(site)) return true;
            foreach (var other in culture.Settlements)
                if (other.Region == region && other.CivilizationId == civilization && CanArrangeWater(other))
                {
                    site = other;
                    return true;
                }
            return false;
        }

        // Check only at existing food, intervention and survival updates. A treaty adds no new clock ticks.
        private void CheckStandingWaterPartners(long year)
        {
            for (int i = 0; i < waterAgreements.Count; i++)
            {
                var route = waterAgreements[i];
                string? reason = null;
                if (!WaterPartyPresent(route.RequesterRegion, route.RequesterCivilizationId, ref route.RequesterSite) ||
                    !WaterPartyPresent(route.NeighborRegion, route.NeighborCivilizationId, ref route.NeighborSite))
                    reason = "settlement_lost";
                else if (HasDirectDiversion(route.RequesterRegion, route.NeighborRegion)) reason = "direct_canal";
                if (reason != null)
                {
                    standingByParties.Remove(Parties(route));
                    waterAgreements.RemoveAt(i--);
                    PublishWaterAgreement(year, route, "ended", reason, AvailableFreshwater(route.RequesterRegion, year),
                        AvailableFreshwater(route.NeighborRegion, year), 0);
                }
                else if (route.Status == "suspended" && activeDisasters?.Exists(d => d.Kind == "megadrought" &&
                    (d.Footprint!.ContainsKey(route.RequesterRegion) || d.Footprint.ContainsKey(route.NeighborRegion))) != true)
                {
                    double donor = AvailableFreshwater(route.NeighborRegion, year);
                    if (Math.Min(donor, LandscapeFreshwater(route.NeighborRegion, year)) <= BasicFreshwater + MinimumWaterFlow) continue;
                    route.Status = "available";
                    PublishWaterAgreement(year, route, "resumed", "surplus_returned",
                        AvailableFreshwater(route.RequesterRegion, year), donor, 0);
                }
            }
        }

        // Claim negotiations may reallocate water. Credit the shipment that actually remains on the books.
        private void RecordWaterAgreements(long year)
        {
            var settled = new Dictionary<(int, int, int, int), PlanetsNeighborWaterEpisode>();
            foreach (var link in foreignWaterLinks)
            {
                var e = link.episode;
                if (e.Delivered <= MinimumWaterFlow || e.Neighbor == null) continue;
                settled.Add((link.to, e.Site.CivilizationId, link.from, e.Neighbor.CivilizationId), e);
            }
            foreach (var review in waterReviews)
            {
                var route = review.route;
                var key = Parties(route);
                if (!standingByParties.ContainsKey(key)) continue;
                settled.TryGetValue(key, out var shipment);
                double home = shipment?.RequesterBefore ?? review.home, donor = shipment?.NeighborBefore ?? review.donor;
                double quantity = shipment?.Delivered ?? 0;
                long priorDelivery = route.LastDeliveryYear;
                if (shipment != null)
                {
                    route.LastDeliveryYear = year;
                    route.LastDelivered = quantity;
                }
                if (review.status == "settlement_lost" || review.status == "direct_canal")
                {
                    standingByParties.Remove(key);
                    waterAgreements.Remove(route);
                    PublishWaterAgreement(year, route, "ended", review.status, home, donor, quantity);
                }
                else if (review.status != route.Status)
                {
                    route.Status = review.status;
                    bool resumed = route.Status == "available";
                    PublishWaterAgreement(year, route, resumed ? "resumed" : "suspended",
                        resumed ? "surplus_returned" : "supplier_shortage", home, donor, quantity);
                }
                else if (shipment != null && priorDelivery < year - 1)
                    PublishWaterAgreement(year, route, "supplying", "standing_request", home, donor, quantity);
            }
            foreach (var link in foreignWaterLinks)
            {
                var e = link.episode;
                if (e.Delivered <= MinimumWaterFlow || e.Neighbor == null) continue;
                var key = (link.to, e.Site.CivilizationId, link.from, e.Neighbor.CivilizationId);
                if (standingByParties.ContainsKey(key)) continue;
                long period = localDroughtPeriods[e.Region].start;
                if (!firstWaterDeliveries.TryGetValue(key, out long first))
                {
                    firstWaterDeliveries[key] = period;
                    continue;
                }
                if (first == period) continue;
                var route = new PlanetsWaterAgreement(year, e);
                firstWaterDeliveries.Remove(key);
                standingByParties.Add(key, route);
                waterAgreements.Add(route);
                e.Phase = "standing";
                PublishWaterAgreement(year, route, "formed", "repeated_deliveries", e.RequesterBefore, e.NeighborBefore, e.Delivered);
            }
        }
    }
}
