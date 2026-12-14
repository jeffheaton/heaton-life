using HeatonLife.Planet;

namespace PlanetsEarthComparison;

/// <summary>Observes the historical Solar Earth benchmark's ten consecutive updates of working Digital service.</summary>
internal sealed class DigitalService(string group)
{
    private const long UpdateYears = 1_000_000;
    internal const int RequiredUpdates = 10;
    private long lastSample = -1;

    public string Group { get; } = group;
    public long Last { get; private set; } = -1;
    public int Count { get; private set; }
    public int MaxUpdates { get; private set; }
    public long? FirstQualified { get; private set; }

    public void Observe(long year)
    {
        if (year < Last)
        {
            throw new InvalidDataException("A Digital update arrived out of order.");
        }
        if (year == Last)
        {
            return; // This species already has a verified pair delivering service on this update.
        }
        Last = year;
        // Short workshop cycles prove service, but only the historical million-year
        // checkpoints count toward the streak. Extra deliveries must not break it.
        if (year % UpdateYears != 0)
        {
            return;
        }
        Count = year - lastSample == UpdateYears ? Count + 1 : 1;
        lastSample = year;
        MaxUpdates = Math.Max(MaxUpdates, Count);
        if (Count == RequiredUpdates)
        {
            FirstQualified ??= year;
        }
    }

    // Read the production evidence on both settlements. Their display levels are published sequentially.
    public static bool Exchanged(PlanetsSettlement a, PlanetsSettlement b)
    {
        return a.SpeciesId == b.SpeciesId && a.Region != b.Region && PoweredTerminal(a) && PoweredTerminal(b)
            && a.Industry.LastPacketPeer == b.Region && b.Industry.LastPacketPeer == a.Region
            && a.Industry.SentPacketValue == b.Industry.LastPacketValue && b.Industry.SentPacketValue == a.Industry.LastPacketValue
            && (SignedShipment(a, b) || SuppliedPorts(a, b));
    }

    private static bool PoweredTerminal(PlanetsSettlement site)
    {
        var industry = site.Industry;
        return site.Stock > 0 && site.LocalLevel >= 3 && industry.PowerGenerated > 0 && industry.PowerConsumed > 0
            && (industry.MachineOutput > 0 || industry.PortOperating) && industry.ElectronicReadings > 0
            && industry.ComputerOperations > 0 && industry.PacketsReceived > 0 && industry.PacketsSent > 0;
    }

    private static bool SignedShipment(PlanetsSettlement a, PlanetsSettlement b)
    {
        var local = a.Industry;
        var peer = b.Industry;
        if (local.Records?.HasReaders != true || peer.Records?.HasReaders != true
            || (!local.Records.HasTradition && !peer.Records.HasTradition))
        {
            return false;
        }
        foreach (var sent in local.Shipments())
        {
            if (sent.Peer != b.Region || sent.Food <= 0 || sent.Ore <= 0)
            {
                continue;
            }
            foreach (var received in peer.Shipments())
            {
                if (received.Peer == a.Region && received.SentFood != sent.SentFood
                    && received.Food == sent.Food && received.Ore == sent.Ore)
                {
                    return true;
                }
            }
        }
        return false;
    }

    private static bool SuppliedPorts(PlanetsSettlement a, PlanetsSettlement b)
    {
        var local = a.Industry.RegionalPort;
        var peer = b.Industry.RegionalPort;
        return local is { Operating: true } && peer is { Operating: true }
            && local.Shipped == peer.Received && peer.Shipped == local.Received
            && local.PaidPower <= a.Industry.PowerConsumed && peer.PaidPower <= b.Industry.PowerConsumed
            && local.Technicians >= local.FittingTime && peer.Technicians >= peer.FittingTime
            && local.Supplier >= 0 && peer.Supplier >= 0 && local.Freight > 0 && peer.Freight > 0;
    }
}
