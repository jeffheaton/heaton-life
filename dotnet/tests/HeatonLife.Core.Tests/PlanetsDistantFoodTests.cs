using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsDistantFoodTests
    {
        [Fact]
        public void TheUnorderedFamineFreightMatchesSharedReceiptsPopulationAndReplay()
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(), "planets", "distant-food", "params.json")));
            var spec = doc.RootElement;
            int region = spec.GetProperty("region").GetInt32();
            var session = PlanetsSession.Create(spec.GetProperty("starter").GetString()!, spec.GetProperty("seed").GetInt32());
            long opening = session.OpeningYear;
            var societies = session.World.FoodWeb!.Societies!;
            var audit = new List<PlanetsDistantFoodRelief>();
            var survival = new List<PlanetsDroughtSurvival>();
            societies.DistantFoodReliefObserved += r => { if (r.ToRegion == region) audit.Add(r); };
            societies.DroughtSurvivalObserved += r => { if (r.Region == region) survival.Add(r); };
            session.TriggerDisaster("megadrought", region);
            foreach (var mark in spec.GetProperty("observations").EnumerateArray())
            {
                session.AdvanceTo(opening + mark.GetProperty("year").GetInt32());
                var site = session.InspectRegion(region).Settlements.Single();
                Assert.Equal(mark.GetProperty("inhabitants").GetInt64(), site.Inhabitants);
                Assert.Equal(mark.GetProperty("food").GetDouble(), site.FoodInventory, 12);
            }
            Assert.Equal(spec.GetProperty("food_deaths").GetInt64(), survival.Sum(r => r.FoodDeaths));
            Assert.Equal(spec.GetProperty("water_deaths").GetInt64(), survival.Sum(r => r.WaterDeaths));
            var rows = spec.GetProperty("receipts").EnumerateArray().ToArray();
            Assert.Equal(rows.Length, audit.Count);
            for (int i = 0; i < rows.Length; i++)
            {
                var d = audit[i]; var e = rows[i];
                Assert.Equal(opening + e.GetProperty("year").GetInt64(), d.Year);
                Assert.Equal(opening + e.GetProperty("first_need_year").GetInt64(), d.FirstNeedYear);
                Assert.Equal(opening + e.GetProperty("first_delivery_year").GetInt64(), d.FirstDeliveryYear);
                Assert.Equal(e.GetProperty("civilization_id").GetInt32(), d.CivilizationId);
                Assert.Equal(e.GetProperty("from_region").GetInt32(), d.FromRegion);
                Assert.Equal(e.GetProperty("to_region").GetInt32(), d.ToRegion);
                Assert.Equal(e.GetProperty("from_species_id").GetInt32(), d.FromSpeciesId);
                Assert.Equal(e.GetProperty("to_species_id").GetInt32(), d.ToSpeciesId);
                Assert.Equal(e.GetProperty("food_sent").GetDouble(), d.FoodSent, 15);
                Assert.Equal(e.GetProperty("food_received").GetDouble(), d.FoodReceived, 15);
                Assert.Equal(e.GetProperty("route_capacity").GetDouble(), d.RouteCapacity, 15);
                Assert.Equal(e.GetProperty("route").EnumerateArray().Select(p => p.GetInt32()), d.Route);
                Assert.Equal(e.GetProperty("distance").GetInt32(), d.Distance);
                Assert.Equal(e.GetProperty("active").GetBoolean(), d.Active);
                Assert.Equal(e.GetProperty("first_delivery").GetBoolean(), d.FirstDelivery);
                Assert.Equal(e.GetProperty("ration_met").GetBoolean(), d.RationMet);
                Assert.Equal(e.GetProperty("source_before").GetDouble(), d.SourceBefore, 12);
                Assert.Equal(e.GetProperty("source_after").GetDouble(), d.SourceAfter, 12);
                Assert.Equal(e.GetProperty("target_before").GetDouble(), d.TargetBefore, 12);
                Assert.Equal(e.GetProperty("target_after").GetDouble(), d.TargetAfter, 12);
            }
            Assert.Equal("megadrought", Assert.Single(session.Actions).Kind);
            Assert.Empty(session.World.Exchanges);
            using var saved = new MemoryStream();
            session.ReplayTo(audit[0].Year).Save(saved); saved.Position = 0;
            var relaunch = PlanetsSession.Load(saved);
            var old = Encoding.UTF8.GetString(saved.ToArray()).Replace(PlanetsSession.Model, "planets-coastal/7");
            var migrated = PlanetsSession.Load(new MemoryStream(Encoding.UTF8.GetBytes(old)));
            Assert.Equal("planets-coastal/7", migrated.UpgradedFromModel);
            foreach (var other in new[] { relaunch, migrated, session.ReplayTo(audit[0].FirstNeedYear) })
            {
                for (long year = other.AgeYears + 1; year <= session.AgeYears; year++) other.AdvanceTo(year);
                Assert.Equal(societies.DistantFoodRelief.ToArray(), other.World.FoodWeb!.Societies!.DistantFoodRelief.ToArray());
                Assert.Equal(session.Snapshot().IntelligentPopulation, other.Snapshot().IntelligentPopulation);
            }
        }

        private static (PlanetsSession session, PlanetsFoodWeb web, Dictionary<int, PlanetsSettlement> sites) FoodChain(params int[] supported)
        {
            var session = PlanetStarters.Open("earth-modern");
            var web = session.World.FoodWeb!;
            var sites = web.Societies!.Settlements.ToDictionary(s => s.Region);
            foreach (var s in sites.Values)
            {
                s.CurrentLevel = supported.Contains(s.Region) ? 5 : 3;
                s.HouseholdFood = .58; // No opportunistic donors among the surrounding neighbors.
            }
            return (session, web, sites);
        }

        [Fact]
        public void WidestOfTwoEquallyShortRoutesCanBypassANarrowRelay()
        {
            var (session, web, sites) = FoodChain(5409, 5410, 5537, 5538);
            var donor = sites[5409]; donor.HouseholdFood = .90;
            var receiver = sites[5538]; receiver.HouseholdFood = .10;
            web.DistributeRelief(session.OpeningYear + 1);
            Assert.Empty(web.Societies!.DistantFoodRelief);
            web.DistributeRelief(session.OpeningYear + 2);
            var r = Assert.Single(web.Societies.DistantFoodRelief);
            Assert.True(sites[5537].Stock > sites[5410].Stock);
            Assert.Equal(new[] { 5409, 5537, 5538 }, r.Route.ToArray());
            Assert.Equal(.1 * sites[5537].Stock, r.RouteCapacity, 15);
            Assert.Equal(r.RouteCapacity, r.FoodSent);
            Assert.Equal(r.FoodSent, (r.TargetAfter - r.TargetBefore) * receiver.Stock, 15);
            Assert.Equal(r.FoodSent, (r.SourceBefore - r.SourceAfter) * donor.Stock, 15);
            Assert.True(r.SourceAfter >= .60 && !r.RationMet);
            Assert.False(web.DistributeRelief(session.OpeningYear + 2));
        }

        [Fact]
        public void CompetingRecipientsCannotBookTheSameTransportCapacityTwice()
        {
            var (session, web, sites) = FoodChain(5409, 5537, 5538, 5665);
            var donor = sites[5409]; donor.HouseholdFood = .95;
            var relay = sites[5537]; var first = sites[5538]; var second = sites[5665];
            double throughput = .1 * relay.Stock;
            first.HouseholdFood = .55 - .60 * throughput / first.Stock;
            second.HouseholdFood = .10;
            web.DistributeRelief(session.OpeningYear + 1);
            web.DistributeRelief(session.OpeningYear + 2);
            var shipments = web.Societies!.DistantFoodRelief.ToArray();
            Assert.Equal(new[] { first.Region, second.Region }, shipments.Select(r => r.ToRegion));
            Assert.All(shipments, r => Assert.Contains(relay.Region, r.Route));
            Assert.Equal(.60 * throughput, shipments[0].FoodSent, 15);
            Assert.Equal(.40 * throughput, shipments[1].FoodSent, 15);
            Assert.Equal(throughput, shipments.Sum(r => r.FoodSent), 15);
            Assert.True(shipments[0].RationMet);
            Assert.False(shipments[1].RationMet);
        }

        [Fact]
        public void ALostRelayBlocksTheShipmentUntilAnOperatingConnectionExistsAgain()
        {
            var (session, web, sites) = FoodChain(5409, 5665);
            sites[5409].HouseholdFood = .95;
            sites[5665].HouseholdFood = .1;
            web.DistributeRelief(session.OpeningYear + 1);
            web.DistributeRelief(session.OpeningYear + 2);
            Assert.Empty(web.Societies!.DistantFoodRelief);
            sites[5537].CurrentLevel = 5;
            web.DistributeRelief(session.OpeningYear + 3);
            var first = Assert.Single(web.Societies.DistantFoodRelief);
            Assert.True(first.FirstDelivery);
            Assert.Equal(session.OpeningYear + 1, first.FirstNeedYear);
            Assert.Equal(new[] { 5409, 5537, 5665 }, first.Route.ToArray());
            sites[5665].HouseholdFood = .80;
            web.DistributeRelief(session.OpeningYear + 4);
            Assert.False(web.Societies.DistantFoodRelief.Last().Active);
        }

        [Theory]
        [InlineData(6, true, true)]
        [InlineData(7, true, false)]
        [InlineData(6, false, false)]
        public void LongRoutesRespectRangeAndCivilAffiliation(int distance, bool sameCivilization, bool delivered)
        {
            const int first = 1961;
            var chain = Enumerable.Range(first, distance + 1).ToArray();
            var (session, web, sites) = FoodChain(chain);
            var sender = sites[chain[0]];
            var recipient = sites[chain[distance]];
            if (!sameCivilization) sender.Civilization = sites[5664].Civilization;
            sender.HouseholdFood = .9;
            recipient.HouseholdFood = .1;
            web.DistributeRelief(session.OpeningYear + 1);
            web.DistributeRelief(session.OpeningYear + 2);
            if (delivered) Assert.Equal(chain, Assert.Single(web.Societies!.DistantFoodRelief).Route);
            else Assert.Empty(web.Societies!.DistantFoodRelief);
        }

        [Fact]
        public void ExplicitFoodCargoPrecedesAdditionalEmergencyFreight()
        {
            var world = PlanetStarters.Open("earth-modern");
            const int region = 5665, supplier = 6186;
            int species = world.InspectRegion(region).Settlements.Single().SpeciesId;
            world.TriggerDisaster("megadrought", region);
            world.ApplyExchange("open_trade_route", supplier, region, species, species, "food");
            world.AdvanceTo(world.OpeningYear + 40);
            Assert.True(Assert.Single(world.World.Exchanges).Deliveries > 0);
            Assert.DoesNotContain(world.World.FoodWeb!.Societies!.DistantFoodRelief, r => r.ToRegion == region);
        }
    }
}
