using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsIndustry
    {
        internal double GridParts;

        internal double PlanetaryReadiness
        {
            get
            {
                double target = .001 * sitePopulation;
                if (target <= 0) return 0;
                return CoversOrder(GridParts, target) ? 1 : GridParts / target;
            }
        }

        // Reclaim material from the contacts replaced at this detailed shift.
        internal void RecoverGridParts(long year)
        {
            var port = RegionalPort;
            double held = GridParts;
            GridParts = 0;
            if (port == null || !port.Operating || !port.Installed || port.Students <= 0 ||
                LastMessageYear != year || lastProductionYear != year ||
                port.Generation < 2 * DistrictTerminalPower) return;
            double metal = .5 * port.Repaired;
            double work = 2 * metal;
            double power = .5 * metal;
            if (metal <= 0 || port.Technicians < port.FittingTime + work ||
                port.Generation < port.PaidPower + power || !PayDesignWork(work, 0)) return;
            port.FittingTime += work;
            port.PaidPower += power;
            PowerConsumed += power;
            GridParts = Math.Min(.001 * sitePopulation, held + metal * sitePopulation);
        }

        // Storm preparations can offset repair work once, with the usual metal bill.
        internal double SpendGridParts(double damage)
        {
            double held = GridParts;
            GridParts = 0;
            return sitePopulation <= 0 ? damage : Math.Max(0, damage - 4 * held / sitePopulation);
        }
    }

    public sealed partial class PlanetsSettlement
    {
        internal PlanetsSettlement? PlanetaryPartner;
        /// <summary>Fraction of the local emergency grid reserve in stock, recovered from worn contacts.</summary>
        public double PlanetaryReadiness => Industry.PlanetaryReadiness;
        /// <summary>Both endpoints of this working domestic link have full grid reserves.</summary>
        public bool PlanetaryLinkReady => PlanetaryPartner != null;
        /// <summary>Number of reserve-backed pairs in this connected domestic network.</summary>
        public int CoordinatedLinks { get; internal set; }
        /// <summary>Network span in grid steps, capped at the required reach.</summary>
        public int CoordinatedReach { get; internal set; }
    }

    public sealed partial class PlanetsSocieties
    {
        internal const string LostReserve = "The backup network lost a ready district. Digital service continues here.";

        // A detailed shift includes all sites under each participating government.
        internal Dictionary<int, int>? PrepareGridReserves(long year, IReadOnlyList<PlanetsSettlement> sites)
        {
            // A harvest can remove sites before this all-government review.
            gridLosses.Clear();
            Dictionary<int, int>? ready = null;
            bool anyReady = false;
            for (int index = 0; index < sites.Count; index++)
            {
                var site = sites[index];
                site.PlanetaryPartner = null;
                site.CoordinatedLinks = site.CoordinatedReach = 0;
                if (site.LocalLevel < 3 || site.Industry.PacketsReceived == 0) continue;
                site.Industry.RecoverGridParts(year);
                anyReady |= site.PlanetaryReadiness == 1;
            }
            if (!anyReady) return null;
            for (int index = 0; index < sites.Count; index++)
            {
                var site = sites[index];
                if (site.PlanetaryReadiness < 1 || site.Industry.LastPacketPeer <= site.Region) continue;
                var peer = SiteInRegion(site, site.Industry.LastPacketPeer);
                if (peer == null || peer.CivilizationId != site.CivilizationId || peer.PlanetaryReadiness != 1 ||
                    peer.Industry.LastPacketPeer != site.Region || peer.Industry.LastMessageYear != year ||
                    site.Industry.LastMessageYear != year) continue;
                site.PlanetaryPartner = peer;
                peer.PlanetaryPartner = site;
                ready ??= new Dictionary<int, int>();
                int key = site.CivilizationId;
                ready[key] = ready.GetValueOrDefault(key) + 1;
            }
            if (ready != null) CoordinateReserves(year, sites);
            return ready;
        }

        private readonly HashSet<int> gridLosses = new();
        private readonly int gridSectors;
        public const int RequiredLinks = 3;
        public static int RequiredReach(int sectors) => Math.Max(3, (sectors + 11) / 12);
        internal bool HasCoordination(PlanetsSettlement site) =>
            site.CoordinatedLinks >= RequiredLinks && site.CoordinatedReach >= RequiredReach(gridSectors);

        // Crews on a working domestic pair share their repair plans with adjoining
        // reserve-backed crews. Each site belongs to at most one reciprocal pair.
        private readonly List<PlanetsSettlement> component = new List<PlanetsSettlement>();
        private void CoordinateReserves(long year, IReadOnlyList<PlanetsSettlement> sites)
        {
            if (adjacentRegions == null || gridSectors <= 0) return;
            int limit = RequiredReach(gridSectors);
            for (int i = 0; i < sites.Count; i++)
                sites[i].CoordinatedLinks = sites[i].CoordinatedReach = 0;
            for (int index = 0; index < sites.Count; index++)
            {
                var root = sites[index];
                if (!root.PlanetaryLinkReady || root.CoordinatedLinks != 0) continue;
                component.Add(root);
                root.CoordinatedLinks = -1; // queued
                int reach = 0, next = 0;
                for (int i = 0; i < component.Count; i++)
                {
                    var site = component[i];
                    if (reach < limit)
                    {
                        int row = site.Region / gridSectors, col = site.Region % gridSectors;
                        for (int j = 0; j < i && reach < limit; j++)
                        {
                            int other = component[j].Region;
                            int dx = Math.Abs(col - other % gridSectors);
                            int distance = Math.Abs(row - other / gridSectors) + Math.Min(dx, gridSectors - dx);
                            reach = Math.Min(limit, Math.Max(reach, distance));
                        }
                    }
                    var peer = site.PlanetaryPartner!;
                    if (peer.CoordinatedLinks == 0)
                    {
                        peer.CoordinatedLinks = -1;
                        component.Add(peer);
                    }
                    foreach (int region in adjacentRegions[site.Region])
                    {
                        var neighbor = SiteInRegion(site, region);
                        if (neighbor == null || !neighbor.PlanetaryLinkReady ||
                            neighbor.CivilizationId != root.CivilizationId || neighbor.CoordinatedLinks != 0)
                            continue;
                        neighbor.CoordinatedLinks = -1;
                        component.Add(neighbor);
                    }
                    // Exhaust local paths before broadcasting to one crew in the next
                    // disconnected group. A relay cannot substitute for a ground pair.
                    if (i + 1 < component.Count || !HasSatelliteService(root.CivilizationId)) continue;
                    var members = WorkshopSites(root.CivilizationId);
                    while (next < members.Count)
                    {
                        var remote = members[next++];
                        if (!remote.PlanetaryLinkReady || remote.CoordinatedLinks != 0) continue;
                        RecordSatelliteUse(year, "grid", root, remote);
                        remote.CoordinatedLinks = -1;
                        component.Add(remote);
                        break;
                    }
                }
                foreach (var member in component)
                {
                    member.CoordinatedLinks = component.Count / 2;
                    member.CoordinatedReach = reach;
                }
                component.Clear();
            }
        }

        // Recurring shifts project many years together. Only add a pair on the
        // date both crews actually have the stock. Other pairs may finish later.
        private readonly HashSet<int> gridGains = new();
        internal void RegisterReadyPair(PlanetsSettlement site)
        {
            var peer = SiteInRegion(site, site.Industry.LastPacketPeer);
            if (peer == null || peer.CivilizationId != site.CivilizationId ||
                peer.Industry.LastPacketPeer != site.Region || site.CurrentLevel < 9 ||
                peer.CurrentLevel < 9 || site.PlanetaryReadiness != 1 || peer.PlanetaryReadiness != 1)
                return;
            site.PlanetaryPartner = peer;
            peer.PlanetaryPartner = site;
            gridGains.Add(site.CivilizationId);
            gridLosses.Add(site.CivilizationId);
        }

        // Resolve all simultaneous losses and completed reserve orders together.
        internal void ResolveGridLosses(long year)
        {
            if (gridLosses.Count == 0) return;
            AgeSatellites(year);
            // An outage elsewhere cannot trigger another government's broadcasts
            // or shorten the life of its previously agreed repair plan.
            foreach (int government in gridLosses)
                CoordinateReserves(year, WorkshopSites(government));
            CurrentLevel = 0;
            for (int index = 0; index < sites.Count; index++)
            {
                var site = sites[index];
                if (site.CurrentLevel == 10 && gridLosses.Contains(site.CivilizationId) && !HasCoordination(site))
                    Report(year, site, 9, LostReserve);
                else if (site.CurrentLevel == 9 && gridGains.Contains(site.CivilizationId) && HasCoordination(site))
                    Report(year, site, 10, PlanetsFoodWeb.DescribeChange(site, 10));
                CurrentLevel = Math.Max(CurrentLevel, site.CurrentLevel);
            }
            gridLosses.Clear();
            gridGains.Clear();
        }
    }
}
