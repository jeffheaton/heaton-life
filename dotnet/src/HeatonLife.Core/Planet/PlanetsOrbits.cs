using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>One occupied orbital slot. For surveyed hardware LaunchYear is the observation date.</summary>
    public readonly struct PlanetsSatellite
    {
        public int CivilizationId { get; }
        public int Slot { get; }
        public int Region { get; }
        public long LaunchYear { get; }
        public long RetirementYear { get; }
        /// <summary>A staffed ground installation can hear the beacon, even before two-way service.</summary>
        public bool Active { get; }
        public bool Commissioned { get; }

        internal PlanetsSatellite(int civilization, int slot, int region, long year, long expiry, bool active, bool commissioned)
        {
            CivilizationId = civilization; Slot = slot; Region = region;
            LaunchYear = year; RetirementYear = expiry; Active = active; Commissioned = commissioned;
        }
    }

    /// <summary>Alternate channel carrying both working ground stations' current inventory messages.</summary>
    public readonly struct PlanetsSatelliteLink
    {
        public int CivilizationId { get; }
        public int From { get; }
        public int To { get; }
        public int Sent { get; }
        public int Received { get; }
        public long Year { get; }

        internal PlanetsSatelliteLink(PlanetsSettlement hub, PlanetsSettlement peer, long year)
        {
            CivilizationId = hub.CivilizationId; From = hub.Region; To = peer.Region;
            Sent = hub.Industry.SentPacketValue; Received = peer.Industry.SentPacketValue; Year = year;
        }
    }

    /// <summary>Fleet size and working channels at a civilization's orbital milestone.</summary>
    public readonly partial struct PlanetsSatelliteEvent
    {
        public long Year { get; }
        public int CivilizationId { get; }
        public string CivilizationName { get; }
        public string Phase { get; }
        public int Region { get; }
        public int Count { get; }
        public int Links { get; }

        internal PlanetsSatelliteEvent(long year, PlanetsCivilization owner, string phase, int region, int count, int links)
        {
            Year = year; CivilizationId = owner.Id; CivilizationName = owner.Name;
            Phase = phase; Region = region; Count = count; Links = links;
        }
    }

    /// <summary>One cumulative record per government and kind of completed coordination.</summary>
    public readonly partial struct PlanetsSatelliteBenefit
    {
        public int CivilizationId { get; }
        public string Kind { get; }
        public long Count { get; }
        public long FirstYear { get; }
        public int FirstFrom { get; }
        public int FirstTo { get; }
        public long Year { get; }
        public int From { get; }
        public int To { get; }

        internal PlanetsSatelliteBenefit(long year, string kind, PlanetsSettlement sender,
            PlanetsSettlement recipient, PlanetsSatelliteBenefit prior)
        {
            CivilizationId = sender.CivilizationId;
            Kind = kind;
            Count = prior.Count + 1;
            Year = year;
            From = sender.Region;
            To = recipient.Region;
            FirstYear = prior.Count == 0 ? year : prior.FirstYear;
            FirstFrom = prior.Count == 0 ? sender.Region : prior.FirstFrom;
            FirstTo = prior.Count == 0 ? recipient.Region : prior.FirstTo;
        }
    }

    public sealed partial class PlanetsSession
    {
        public PlanetsSatelliteBenefit[] SatelliteBenefits => World.FoodWeb!.Societies!.CaptureSatelliteBenefits();
        /// <summary>All surviving vehicles, including silent ones, in civilization and slot order.</summary>
        public PlanetsSatellite[] Satellites => World.FoodWeb!.Societies!.CaptureSatellites();
        public PlanetsSatelliteLink[] SatelliteLinks => World.FoodWeb!.Societies!.CaptureSatelliteLinks(AgeYears);
        public IReadOnlyList<PlanetsSatelliteEvent> SatelliteHistory => World.FoodWeb!.Societies!.OrbitalEvents.ToArray();
    }

    public sealed partial class PlanetsIndustry
    {
        // A one-time load uses idle electricity, without asking the generator to repeat
        // that load every shift. Recover offcuts and perishable food out of the ordinary
        // Wear() losses. The fitting budget excludes meals already promised for trade.
        internal bool LaunchSatellite(long year)
        {
            if (lastProductionYear != year || MachineOutput < .001 || ElectronicReadings <= 0 ||
                AvailableFittingLabor < .002 || electricity < .0001 ||
                .14 * RefinedMaterial < .001 || .35 * food < .0005) return false;
            labor -= .002;
            electricity -= .0001;
            return true;
        }

        internal bool CanReplaceSatellite => machine >= .001 && RegionalPort != null &&
            RegionalPort.Generation >= .0004 && RegionalPort.Technicians >= .002;
    }

    public sealed partial class PlanetsCivilization
    {
        internal bool HasLaunched, HadRelay, RecordedRetirement;
    }

    public sealed partial class PlanetsSocieties
    {
        internal readonly List<PlanetsSatelliteEvent> OrbitalEvents = new();
        // Only civilizations with surviving hardware need work during a time jump.
        private readonly List<Fleet> fleets = new();
        private readonly HashSet<int> groundRegions = new();

        private readonly Dictionary<(int, string), PlanetsSatelliteBenefit> satelliteBenefits = new();

        // Use the preceding completed service review. During production operators
        // clear and rebuild their terminals, so reading half a shift would bias orders.
        internal bool HasSatelliteService(int civilizationId)
        {
            foreach (var fleet in fleets)
                if (fleet.Owner.Id == civilizationId) return fleet.Links > 0;
            return false;
        }

        internal void RecordSatelliteUse(long year, string kind, PlanetsSettlement sender, PlanetsSettlement recipient)
        {
            var key = (sender.CivilizationId, kind);
            satelliteBenefits.TryGetValue(key, out var prior);
            satelliteBenefits[key] = new PlanetsSatelliteBenefit(year, kind, sender, recipient, prior);
        }

        internal PlanetsSatelliteBenefit[] CaptureSatelliteBenefits()
        {
            if (satelliteBenefits.Count == 0) return Array.Empty<PlanetsSatelliteBenefit>();
            var result = new PlanetsSatelliteBenefit[satelliteBenefits.Count];
            satelliteBenefits.Values.CopyTo(result, 0);
            Array.Sort(result, (a, b) => a.CivilizationId == b.CivilizationId ?
                string.CompareOrdinal(a.Kind, b.Kind) : a.CivilizationId.CompareTo(b.CivilizationId));
            return result;
        }

        private sealed partial class Fleet
        {
            internal readonly PlanetsCivilization Owner;
            internal readonly (int region, long launch, bool commissioned)[] Craft = new (int, long, bool)[8];
            internal int Count, Stations, Occupied, Renewable;
            internal long LastLaunch = -1;
            internal bool Beacon;
            internal int Links => Math.Min(Count / 2, Math.Max(0, Stations - 1));
            internal int PreviousLinks;
            internal Fleet(PlanetsCivilization owner) => Owner = owner;
            internal int FirstSlot(bool occupied)
            {
                int i = 0;
                while (i < Craft.Length && ((Occupied & (1 << i)) != 0) == occupied) i++;
                return i;
            }
        }

        private static int Period(int slot) => 24 + 2 * slot;
        private static bool Station(PlanetsSettlement site) => site.Stock > 0 &&
            site.Industry.PowerConsumed > 0 && site.Industry.ComputerOperations > 0 && site.Industry.PacketsReceived > 0;

        internal PlanetsSatellite[] CaptureSatellites()
        {
            if (fleets.Count == 0) return Array.Empty<PlanetsSatellite>();
            int count = 0;
            foreach (var fleet in fleets) count += fleet.Count;
            var result = new PlanetsSatellite[count];
            int index = 0;
            foreach (var fleet in fleets)
                for (int i = 0; i < fleet.Craft.Length; i++)
                {
                    if ((fleet.Occupied & (1 << i)) == 0) continue;
                    var craft = fleet.Craft[i];
                    result[index++] = new PlanetsSatellite(fleet.Owner.Id, i, craft.region, craft.launch,
                        craft.launch + Period(i), fleet.Beacon, craft.commissioned);
                }
            return result;
        }

        internal PlanetsSatelliteLink[] CaptureSatelliteLinks(long year)
        {
            if (fleets.Count == 0) return Array.Empty<PlanetsSatelliteLink>();
            var links = new List<PlanetsSatelliteLink>();
            var stations = new List<PlanetsSettlement>();
            foreach (var fleet in fleets)
            {
                if (fleet.Count < 2) continue;
                stations.Clear();
                foreach (var site in WorkshopSites(fleet.Owner.Id))
                    if (Station(site) && groundRegions.Add(site.Region)) stations.Add(site);
                groundRegions.Clear();
                for (int i = 1; i <= fleet.Count / 2 && i < stations.Count; i++)
                    links.Add(new PlanetsSatelliteLink(stations[0], stations[stations.Count - i], year));
            }
            return links.ToArray();
        }

        private void RecordOrbit(long year, Fleet fleet, string phase, int region)
        {
            var entry = new PlanetsSatelliteEvent(year, fleet.Owner, phase, region, fleet.Count, fleet.Links);
            // Different fleets may retire on different dates during the same long step.
            int index = OrbitalEvents.Count;
            while (index > 0)
            {
                var prior = OrbitalEvents[index - 1];
                if (prior.Year < year || prior.Year == year && prior.CivilizationId <= fleet.Owner.Id) break;
                index--;
            }
            OrbitalEvents.Insert(index, entry);
            if (OrbitalEvents.Count > 512) OrbitalEvents.RemoveAt(256);
        }

        internal void AgeSatellites(long year)
        {
            for (int f = fleets.Count - 1; f >= 0; f--)
            {
                var fleet = fleets[f];
                // A funded maintenance contract can span millions of years. Advance
                // whole replacements arithmetically, resolving only actual losses.
                while (fleet.Count > 0)
                {
                    long first = long.MaxValue;
                    int expired = -1;
                    for (int i = 0; i < fleet.Craft.Length; i++)
                    {
                        if ((fleet.Occupied & (1 << i)) == 0) continue;
                        var craft = fleet.Craft[i];
                        int period = Period(i);
                        long due = craft.launch + period;
                        if (due > year) continue;
                        if ((fleet.Renewable & (1 << i)) != 0)
                            fleet.Craft[i] = (craft.region, year - (year - craft.launch) % period, false);
                        else if (due < first) { first = due; expired = i; }
                    }
                    if (expired < 0) break;
                    int region = fleet.Craft[expired].region;
                    int prior = fleet.Links;
                    fleet.Occupied &= ~(1 << expired);
                    fleet.Count--;
                    if (prior > 0 && fleet.Links == 0) RecordOrbit(first, fleet, "offline", region);
                    if (fleet.Count == 0)
                    {
                        if (!fleet.Owner.RecordedRetirement) RecordOrbit(first, fleet, "last_retired", region);
                        fleet.Owner.RecordedRetirement = true;
                        fleets.RemoveAt(f);
                    }
                }
            }
        }

        private void TryLaunch(long year, PlanetsSettlement site, bool survey)
        {
            if (site.CurrentLevel < 8 || site.Stock <= 0 || site.TrainedHelpers <= 0) return;
            int f = 0;
            while (f < fleets.Count && fleets[f].Owner.Id < site.CivilizationId) f++;
            var fleet = f < fleets.Count && fleets[f].Owner.Id == site.CivilizationId ? fleets[f] : null;
            if (!survey && fleet?.LastLaunch == year) return;
            int slot = fleet?.FirstSlot(true) ?? 0;
            if (slot >= (site.CurrentLevel >= 9 ? 8 : 1)) return;
            var port = site.Industry.RegionalPort;
            if (survey ? site.CurrentLevel < 9 || port == null || !port.Installed || !port.Operating
                       : !site.Industry.LaunchSatellite(year)) return;
            if (fleet == null) fleets.Insert(f, fleet = new Fleet(site.Civilization));
            fleet.Craft[slot] = (site.Region, year, survey);
            fleet.Occupied |= 1 << slot;
            fleet.Count++;
            fleet.LastLaunch = year;
            if (!survey && !fleet.Owner.HasLaunched) RecordOrbit(year, fleet, "first_launch", site.Region);
            fleet.Owner.HasLaunched = true;
        }

        internal void RefreshSatellites(long year, List<PlanetsSettlement>? working = null, bool survey = false)
        {
            AgeSatellites(year);
            foreach (var fleet in fleets) fleet.PreviousLinks = fleet.Links;
            if (working != null && PeakLevel >= 8)
                foreach (var site in working) TryLaunch(year, site, survey);
            foreach (var fleet in fleets)
            {
                int firstStation = -1;
                fleet.Beacon = false;
                fleet.Renewable = 0;
                foreach (var site in WorkshopSites(fleet.Owner.Id))
                {
                    if (site.Stock <= 0 || site.Industry.PowerConsumed <= 0) continue;
                    if (site.Industry.ElectronicReadings > 0) fleet.Beacon = true;
                    if (!Station(site) || !groundRegions.Add(site.Region)) continue;
                    if (firstStation < 0) firstStation = site.Region;
                    if (!site.Industry.CanReplaceSatellite || site.MineralAccess <= 0 || site.AvailableNetworkSurplus < .005) continue;
                    for (int i = 0; i < fleet.Craft.Length; i++)
                        if (fleet.Craft[i].region == site.Region) fleet.Renewable |= 1 << i;
                }
                fleet.Stations = groundRegions.Count;
                groundRegions.Clear();
                if (fleet.Stations < 2) fleet.Renewable = 0;
                int home = fleet.Craft[fleet.FirstSlot(false)].region;
                if (survey) RecordOrbit(year, fleet, "survey", home);
                else if (fleet.PreviousLinks == 0 && fleet.Links > 0)
                    RecordOrbit(year, fleet, fleet.Owner.HadRelay ? "restored" : "online", firstStation);
                else if (fleet.PreviousLinks > 0 && fleet.Links == 0)
                    RecordOrbit(year, fleet, "offline", home);
                if (fleet.Links > 0)
                {
                    fleet.Owner.HadRelay = true;
                    fleet.Owner.RecordedRetirement = false;
                }
            }
        }
    }
}
