using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsFoodWeb
    {
        // A surviving relay can locate a spare farther away. Every stop on
        // the physical route must still have power and working residents.
        private static bool FreightStop(PlanetsSettlement site) =>
            site.Stock > 0 && site.Industry.PowerConsumed > 0;

        // Search actual routes, with region order breaking equal-distance ties.
        // Repair vans can pass through inhabited districts with a dark grid.
        private IEnumerable<(PlanetsSettlement site, int distance)> OrbitalSources(
            PlanetsSocieties culture, PlanetsSettlement buyer, int minimum, bool requirePower)
        {
            var seen = new HashSet<int> { buyer.Region };
            var frontier = new List<int> { buyer.Region };
            var next = new List<int>();
            for (int distance = 1; distance <= 5 && frontier.Count > 0; distance++)
            {
                next.Clear();
                foreach (int stop in frontier)
                    foreach (int region in neighbors[stop])
                    {
                        if (!seen.Add(region)) continue;
                        var site = culture.SiteInRegion(buyer, region);
                        if (site != null && site.CivilizationId == buyer.CivilizationId && site.Stock > 0 &&
                            (!requirePower || site.Industry.PowerConsumed > 0))
                            next.Add(region);
                    }
                (frontier, next) = (next, frontier);
                if (distance < minimum) continue;
                frontier.Sort();
                foreach (int region in frontier)
                    yield return (culture.SiteInRegion(buyer, region)!, distance);
            }
        }

        private void SeekRemoteContacts(PlanetsSocieties culture, PlanetsSettlement buyer, double target,
            long at, Dictionary<PlanetsSettlement, double>? emergency = null, PlanetsContactShift? shift = null)
        {
            var dest = buyer.Industry.RegionalPort!;
            if (!dest.Installed || !FreightStop(buyer) || PlanetsIndustry.CoversOrder(dest.Contacts, target) ||
                !culture.HasSatelliteService(buyer.CivilizationId)) return;
            foreach (var (seller, distance) in OrbitalSources(culture, buyer, emergency == null ? 2 : 3, true))
            {
                var origin = seller.Industry;
                if (origin.RegionalPort?.Installed != true) continue;
                double reserve;
                if (emergency != null)
                {
                    if (!emergency.TryGetValue(seller, out reserve)) continue;
                }
                else
                {
                    // Only staffed, working ports can advertise a spare after meeting local orders.
                    if (!origin.PortOperating) continue;
                    reserve = origin.RegionalPort.Shipped / origin.Population;
                }
                double received = PlanetsIndustry.ShipCivilianContacts(origin, buyer.Industry, reserve, target, distance);
                if (received <= 0) continue;
                shift?.RecordDelivery(buyer, seller.Region, received / target);
                culture.RecordSatelliteUse(at, emergency == null ? "parts" : "repair", seller, buyer);
                if (PlanetsIndustry.CoversOrder(dest.Contacts, target)) return;
            }
        }

        internal void SupplyRemoteContacts(PlanetsSocieties culture, List<PlanetsSettlement> sites)
        {
            foreach (var a in sites)
            {
                var x = a.Industry;
                if (a.LocalLevel < 3 || x.RegionalPort?.Installed != true || x.PacketsReceived != 0 ||
                    !FreightStop(a) || !culture.HasSatelliteService(a.CivilizationId)) continue;
                foreach (int region in neighbors[a.Region])
                {
                    if (region <= a.Region) continue;
                    var b = culture.SiteInRegion(a, region);
                    if (b == null || b.CivilizationId != a.CivilizationId || b.LocalLevel < 3 || !FreightStop(b)) continue;
                    var y = b.Industry;
                    if (y.PacketsReceived != 0 || y.RegionalPort?.Installed != true) continue;
                    double dueA = .0002 * y.Population / x.Population, dueB = .0002 * x.Population / y.Population;
                    if (PlanetsIndustry.CoversOrder(x.RegionalPort.Contacts, dueA) &&
                        PlanetsIndustry.CoversOrder(y.RegionalPort.Contacts, dueB)) continue;
                    using (var holdA = x.ReserveRenewal(dueA))
                    using (var holdB = y.ReserveRenewal(dueB))
                    {
                        if (!holdA.HasValue || !holdB.HasValue) continue;
                        SeekRemoteContacts(culture, a, dueA, year);
                        SeekRemoteContacts(culture, b, dueB, year);
                    }
                    PlanetsIndustry.OperateDistrictLink(x, y);
                    if (x.PacketsReceived > 0) break;
                }
            }
        }
    }
}
