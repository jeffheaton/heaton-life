using System.Collections.Generic;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsLandCommunityTests
    {
        [Fact]
        public void LivingAnimalSettlementsEarnTheirToolsHarvestsAndTradeReceipts()
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            var world = PlanetsEcology.WithCoastalCommunities(config, 20001);
            var web = world.FoodWeb!;
            var societies = web.Societies!;
            var checkedLevels = new HashSet<(string Group, int Level)>();
            bool sawDecline = false;
            societies.Changed += change =>
            {
                var site = change.Site;
                var animal = web.Diversity!.Animals.Concat(web.InheritedAnimals)
                    .SingleOrDefault(a => a.SpeciesId == change.SpeciesId);
                if (animal == null || web.DepthAt(change.Region) > 0 || site.WorkingToolUses != 2) return;
                if (change.Level < change.PreviousLevel) sawDecline = true;
                if (change.Level <= change.PreviousLevel || !checkedLevels.Add((change.Group, change.Level))) return;
                Assert.True(animal.Population.IsEstablished(change.Region));
                Assert.True(animal.Population.BiomassAt(change.Region) > 0);
                if (change.Level == 1)
                    Assert.True(site.ToolEffort > 0 && .40 * site.ToolHarvest > .035 * site.ToolEffort);
                if (change.Level >= 2)
                    Assert.True(site.TrainedHelpers > 0 && site.SuccessfulTeams >= 2);
                if (change.Level >= 3)
                    Assert.True(site.ManagedHarvest > 0 && site.ProductiveHarvests >= 2 && site.Reserve > 0);
                if (change.Level < 4) return;
                Assert.True(site.Labor > 0 && site.FoodForTrade > 0);
                if (site.Industry.LocalProductionLevel >= 4)
                {
                    var records = Assert.IsType<PlanetsRecordkeeping>(site.Industry.Records);
                    Assert.True(site.Industry.PhysicalTrades >= site.Industry.RecordedTrades);
                    if (site.Industry.LocalProductionLevel >= 6)
                    {
                        Assert.True(site.Industry.ResearchLabor > 0);
                        Assert.Equal(2, site.Industry.ConfirmedPredictions);
                    }
                    if (!site.Industry.OperatingAccounts)
                    {
                        // Local research can keep an established town working after trade lapses.
                        Assert.True(site.Industry.PublicWorks >= .012 && site.Industry.ResearchLabor > 0);
                        Assert.Equal(1, site.Industry.Experiments);
                    }
                    else if (site.Industry.RecordedTrades == 0)
                    {
                        Assert.True(records.OperatingGranary);
                        Assert.True(records.StoredRations > 0 && records.IssuedRations > 0);
                    }
                    else
                    {
                        Assert.True(records.HasReaders);
                        Assert.True(site.Industry.TradeSent > 0 && site.Industry.TradeReceived > 0);
                    }
                }
                else
                {
                    // A regional terminal can earn Digital with a supplied district link.
                    Assert.Equal(9, change.Level);
                    Assert.True(site.Industry.PortOperating);
                }
                foreach (var shipment in site.Industry.Shipments())
                {
                    // Carriers can also ship along an occupied corridor of up to four edges.
                    var reachable = new HashSet<int> { change.Region };
                    for (int step = 0; step < 4; step++)
                    {
                        var next = reachable.SelectMany(r => Physics.Neighbors(config, r))
                            .Where(animal.Population.IsEstablished).ToArray();
                        reachable.UnionWith(next);
                    }
                    Assert.Contains(shipment.Peer, reachable);
                    var peer = societies.SiteInRegion(site, shipment.Peer);
                    Assert.NotNull(peer);
                    Assert.True(peer.Stock > 0 && peer.Labor > 0 && peer.ManagedHarvest > 0);
                    Assert.Equal(site.SpeciesId, peer.SpeciesId);
                    Assert.True(peer.Industry.Records?.HasReaders);
                    Assert.True(site.Industry.Records!.HasTradition || peer.Industry.Records!.HasTradition);
                    Assert.True(shipment.Food > 0 && shipment.Ore > 0);
                    bool matched = false;
                    foreach (var other in peer.Industry.Shipments())
                        if (other.Peer == site.Region && other.Food == shipment.Food &&
                            other.Ore == shipment.Ore && other.SentFood != shipment.SentFood) matched = true;
                    Assert.True(matched);
                }
                // A supplied regional terminal can operate without manufacturing its parts locally.
                if (site.Industry.LocalProductionLevel >= 7)
                {
                    var design = site.Industry.Design;
                    Assert.NotNull(design);
                    Assert.True(design.HasBuilders && design.Assemblies > 0);
                    Assert.True(design.LastAssemblyTaughtYear < design.LastAssemblyReproducedYear);
                    Assert.True(design.LastAssemblyForce >= design.LastAssemblyLoad);
                    Assert.True(design.LastAssemblyMaterial > 0 && site.Industry.MachineOutput > 0);
                }
                if (change.Level == 9)
                {
                    var peer = societies.SiteInRegion(site, site.Industry.LastPacketPeer);
                    Assert.NotNull(peer);
                    Assert.True(site.Industry.PowerConsumed > 0 && peer.Industry.PowerConsumed > 0);
                    Assert.True(site.Industry.ComputerOperations > 0 && peer.Industry.ComputerOperations > 0);
                    Assert.Equal(site.Industry.SentPacketValue, peer.Industry.LastPacketValue);
                    Assert.Equal(peer.Industry.SentPacketValue, site.Industry.LastPacketValue);
                }
            };
            world.AdvanceTo(5_000_000_000);
            for (int level = 1; level <= 4; level++)
                Assert.Contains(checkedLevels, item => item.Level == level);
            Assert.Contains(checkedLevels, item => item.Level == 9);
            Assert.True(sawDecline);
        }
    }
}
