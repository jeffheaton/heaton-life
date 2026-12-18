using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A paid delivery during the observed shift, as a share of the receiving terminal's repair.</summary>
    public readonly partial struct PlanetsContactDelivery
    {
        public int SenderRegion { get; }
        public double RepairShare { get; }
        internal PlanetsContactDelivery(int sender, double share) { SenderRegion = sender; RepairShare = share; }
    }

    public readonly partial struct PlanetsRecoveryTerminal
    {
        public int Region { get; }
        public bool Inhabited { get; }
        public bool Powered { get; }
        /// <summary>Share of the contacts for one exchange held before dispatch, capped at one. Null without a measurement.</summary>
        public double? RepairCoverage { get; }
        public IReadOnlyList<PlanetsContactDelivery> Deliveries { get; }

        internal PlanetsRecoveryTerminal(int region, bool inhabited, bool powered, double? coverage, IReadOnlyList<PlanetsContactDelivery> deliveries)
        {
            Region = region; Inhabited = inhabited; Powered = powered; RepairCoverage = coverage; Deliveries = deliveries;
        }
    }

    /// <summary>The most recent measured service of two original settlement terminals. Years are planet ages.</summary>
    public sealed partial class PlanetsRecoveryLink
    {
        public int SpeciesId { get; }
        public PlanetsRecoveryTerminal First { get; }
        public PlanetsRecoveryTerminal Second { get; }
        public bool Online { get; }
        public long ObservedYear { get; }
        public long? LastExchangeYear { get; }

        internal PlanetsRecoveryLink(int species, PlanetsRecoveryTerminal first, PlanetsRecoveryTerminal second,
            bool online, long observed, long? exchanged)
        {
            SpeciesId = species; First = first; Second = second; Online = online;
            ObservedYear = observed; LastExchangeYear = exchanged;
        }
    }

    // Kept only while the original services are under observation. Published snapshots retain
    // detached values, so looking back at an earlier frame cannot reveal the next year's receipts.
    internal sealed partial class PlanetsOutageHistory
    {
        private sealed partial class WatchedPair
        {
            internal readonly PlanetsSettlement A, B;
            internal long? LastExchange;
            internal WatchedPair(PlanetsSettlement a, PlanetsSettlement b)
            {
                A = a; B = b;
                if (a.Industry.LastMessageYear == b.Industry.LastMessageYear)
                    LastExchange = a.Industry.LastMessageYear;
            }
        }
        private readonly List<WatchedPair> pairs = new();
        internal IReadOnlyList<PlanetsRecoveryLink> LatestLinks { get; private set; } = Array.Empty<PlanetsRecoveryLink>();
        internal long? NetworkObservedYear { get; private set; }

        internal void WatchLinks(PlanetsSocieties societies)
        {
            foreach (var a in societies.Settlements)
            {
                int other = a.Industry.LastPacketPeer;
                if (other <= a.Region) continue;
                var b = societies.SiteInRegion(a, other);
                if (b != null && Exchanged(a, b)) pairs.Add(new WatchedPair(a, b));
            }
            pairs.Sort((x, y) => x.A.SpeciesId != y.A.SpeciesId ?
                x.A.SpeciesId.CompareTo(y.A.SpeciesId) : x.A.Region.CompareTo(y.A.Region));
        }

        private static bool Exchanged(PlanetsSettlement a, PlanetsSettlement b)
        {
            var x = a.Industry; var y = b.Industry;
            return x.PowerConsumed > 0 && y.PowerConsumed > 0 && x.ComputerOperations > 0 && y.ComputerOperations > 0 &&
                x.PacketsReceived > 0 && y.PacketsReceived > 0 && x.PacketsSent > 0 && y.PacketsSent > 0 &&
                x.LastPacketPeer == b.Region && y.LastPacketPeer == a.Region && x.SentPacketValue > 0 && y.SentPacketValue > 0 &&
                x.LastPacketValue == y.SentPacketValue && y.LastPacketValue == x.SentPacketValue;
        }

        internal void ObserveLinks(PlanetsFoodWeb web, long year, PlanetsContactShift? shift = null)
        {
            NetworkObservedYear = year;
            if (pairs.Count == 0) return;
            var rows = new PlanetsRecoveryLink[pairs.Count];
            PlanetsRecoveryTerminal Terminal(PlanetsSettlement site)
            {
                var outage = interrupted![site];
                bool inhabited = site.Region == outage.Region && ReferenceEquals(web.Societies?.At(site.Slot), site) && web.RegionInhabitants(site) > 0;
                return new PlanetsRecoveryTerminal(outage.Region, inhabited, inhabited && site.Industry.PowerConsumed > 0,
                    shift?.Coverage(site), shift?.Receipts(site) ?? Array.Empty<PlanetsContactDelivery>());
            }
            for (int i = 0; i < pairs.Count; i++)
            {
                var pair = pairs[i];
                var a = Terminal(pair.A); var b = Terminal(pair.B);
                bool online = a.Powered && b.Powered && Exchanged(pair.A, pair.B);
                if (online && pair.A.Industry.LastMessageYear == pair.B.Industry.LastMessageYear &&
                    pair.A.Industry.LastMessageYear.HasValue)
                    pair.LastExchange = pair.A.Industry.LastMessageYear;
                rows[i] = new PlanetsRecoveryLink(pair.A.SpeciesId, a, b, online, year, pair.LastExchange);
            }
            LatestLinks = Array.AsReadOnly(rows);
        }
    }

    internal sealed class PlanetsContactShift
    {
        private readonly Dictionary<PlanetsSettlement, double> stock = new();
        private readonly Dictionary<PlanetsSettlement, Dictionary<int, double>> deliveries = new();

        internal void RecordDelivery(PlanetsSettlement buyer, int sender, double share)
        {
            if (!deliveries.TryGetValue(buyer, out var sources)) deliveries.Add(buyer, sources = new());
            sources[sender] = sources.GetValueOrDefault(sender) + share;
        }

        internal void MeasureStock(Dictionary<PlanetsSettlement, double> demand)
        {
            foreach (var entry in demand)
                if (entry.Value > 0)
                {
                    double held = entry.Key.Industry.RegionalPort!.Contacts;
                    stock.Add(entry.Key, PlanetsIndustry.CoversOrder(held, entry.Value) ? 1 : Math.Max(0, held / entry.Value));
                }
        }

        internal double? Coverage(PlanetsSettlement site) => stock.TryGetValue(site, out double value) ? value : null;

        internal IReadOnlyList<PlanetsContactDelivery> Receipts(PlanetsSettlement site)
        {
            if (!deliveries.TryGetValue(site, out var sources)) return Array.Empty<PlanetsContactDelivery>();
            var receipts = new List<PlanetsContactDelivery>(sources.Count);
            foreach (var item in sources) receipts.Add(new PlanetsContactDelivery(item.Key, item.Value));
            receipts.Sort((x, y) => x.SenderRegion.CompareTo(y.SenderRegion));
            return receipts.AsReadOnly();
        }
    }
}
