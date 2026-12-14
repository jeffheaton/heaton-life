using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsWarServiceTests
    {
        [Fact]
        public void ClearingReportMatchesActualSettlementPowerAndSharedAnnualObservations()
        {
            using var spec = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(),
                "planets", "nuclear-war-services", "params.json")));
            var data = spec.RootElement;
            var session = PlanetsSession.Create(data.GetProperty("scenario").GetString()!, data.GetProperty("seed").GetInt32());
            var opening = session.Snapshot().Settlements.Where(s => s.PowerConsumed > 0)
                .ToDictionary(s => (s.Region, s.SpeciesId));
            var report = session.TriggerDisaster("nuclear_war", setting: data.GetProperty("setting").GetInt32());
            Assert.Equal(data.GetProperty("settlement_count").GetInt32(), report.PowerOutages.Count);
            Assert.Equal(data.GetProperty("affected_regions").GetInt32(), report.AffectedRegions);
            Assert.Equal(opening.Count, report.PowerOutages.Count);
            foreach (var s in report.PowerOutages)
            {
                Assert.True(s.IsPoweredAt(report.Year - 1));
                Assert.Equal(opening[(s.Region, s.SpeciesId)].PowerConsumed, s.PowerBefore);
            }
            var firstReturn = new Dictionary<(int, int), long>();
            foreach (var observation in data.GetProperty("observations").EnumerateArray())
            {
                long year = report.Year + observation.GetProperty("year_offset").GetInt32();
                session.AdvanceTo(year);
                var snapshot = session.Snapshot();
                var powered = snapshot.Settlements.Where(s => s.Inhabitants > 0 && s.PowerConsumed > 0)
                    .Select(s => (s.Region, s.SpeciesId)).ToHashSet();
                Assert.Equal(observation.GetProperty("powered").GetInt32(), powered.Count);
                Assert.Equal(observation.GetProperty("working_links").GetInt32(), snapshot.WorkingDigitalLinks);
                Assert.Equal(observation.GetProperty("spread").GetDouble(), report.SmokeSpreadAt(year), 12);
                Assert.Equal(observation.GetProperty("sunlight_loss").GetDouble(), report.SmokeSunlightLossAt(year), 12);
                foreach (var s in report.PowerOutages)
                {
                    var key = (s.Region, s.SpeciesId);
                    Assert.Equal(powered.Contains(key), s.IsPoweredAt(year));
                    if (powered.Contains(key)) firstReturn.TryAdd(key, year);
                    Assert.Equal(firstReturn.TryGetValue(key, out long at) ? (long?)at : null, s.RestoredYear);
                }
            }
            foreach (var sample in data.GetProperty("sample_settlements").EnumerateArray())
            {
                var s = Assert.Single(report.PowerOutages, s => s.Region == sample.GetProperty("region").GetInt32() &&
                    s.SpeciesId == sample.GetProperty("species_id").GetInt32());
                Assert.Equal(sample.GetProperty("civilization_id").GetInt32(), s.CivilizationId);
                Assert.Equal(sample.GetProperty("power_before").GetDouble(), s.PowerBefore, 12);
                Assert.Equal(sample.GetProperty("powered_at_clearing").GetBoolean(), s.IsPoweredAt(report.EndYear));
            }

            using var bytes = new MemoryStream();
            session.Save(bytes);
            bytes.Position = 0;
            var reopened = PlanetsSession.Load(bytes);
            var historical = Assert.Single(reopened.World.DisasterHistory);
            // The replay goes straight from onset to the saved age.
            Assert.Equal(report.PowerOutages.Select(s => s.RestoredYear), historical.PowerOutages.Select(s => s.RestoredYear));
            for (long year = report.Year; year <= report.EndYear; year++)
                Assert.Equal(report.PowerOutages.Select(s => s.IsPoweredAt(year)), historical.PowerOutages.Select(s => s.IsPoweredAt(year)));
            var rewound = reopened.ReplayTo(report.Year, includeActionsAtYear: false);
            Assert.Empty(rewound.World.DisasterHistory);
            Assert.Equal(opening.Count, rewound.Snapshot().Settlements.Count(s => s.PowerConsumed > 0));
        }

        [Fact]
        public void FollowupReplaysWithOriginalSettlementsRealMessagesAndFrozenClearingReport()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var war = session.TriggerDisaster("nuclear_war");
            session.AdvanceTo(war.EndYear);
            var web = session.World.FoodWeb!;
            using var vector = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(),
                "planets", "nuclear-war-services", "params.json")));
            var expected = vector.RootElement.GetProperty("post_smoke");
            var observations = expected.GetProperty("observations").EnumerateArray()
                .ToDictionary(s => s.GetProperty("years_after_clearing").GetInt32());
            var sample = expected.GetProperty("first_link");
            var dark = war.PowerOutages.Where(s => !s.IsPoweredAt(war.EndYear)).ToArray();
            Assert.Equal(expected.GetProperty("dark_at_clearing").GetInt32(), dark.Length);
            Assert.True(war.CheckingServiceRecovery);
            Assert.All(dark, s => Assert.False(web.CurrentOutagePower(s)));
            Assert.Equal(0, war.WorkingLinksAtEnd);

            var everRelit = new HashSet<PlanetsStormSettlement>();
            long? firstLink = null;
            for (int elapsed = 1; elapsed <= 100; elapsed++)
            {
                session.AdvanceTo(war.EndYear + elapsed);
                foreach (var outage in dark)
                    if (web.CurrentOutagePower(outage) == true) everRelit.Add(outage);
                int links = session.Snapshot().WorkingDigitalLinks;
                if (observations.TryGetValue(elapsed, out var row))
                {
                    Assert.Equal(row.GetProperty("working_links").GetInt32(), links);
                    var sites = web.Societies!.Settlements;
                    Assert.Equal(row.GetProperty("contact_workshops").GetInt32(),
                        sites.Count(s => s.Industry.RegionalPort?.ContactsMade > 0));
                    Assert.Equal(row.GetProperty("contact_exporters").GetInt32(),
                        sites.Count(s => s.Industry.RegionalPort?.ContactsExported > 0));
                    Assert.Equal(row.GetProperty("contact_importers").GetInt32(),
                        sites.Count(s => s.Industry.RegionalPort?.SuppliedContacts > 0));
                    double shipped = sites.Sum(s => (s.Industry.RegionalPort?.ContactsExported ?? 0) * s.Industry.Population);
                    double delivered = sites.Sum(s => (s.Industry.RegionalPort?.SuppliedContacts ?? 0) * s.Industry.Population);
                    Assert.Equal(shipped, delivered, 10);
                    Assert.Equal(row.GetProperty("total_powered").GetInt32(),
                        war.PowerOutages.Count(s => web.CurrentOutagePower(s) == true));
                    Assert.Equal(row.GetProperty("formerly_dark_powered").GetInt32(),
                        dark.Count(s => web.CurrentOutagePower(s) == true));
                    Assert.Equal(row.GetProperty("formerly_dark_ever_powered").GetInt32(), everRelit.Count);
                }
                if (links > 0 && firstLink == null)
                {
                    firstLink = elapsed;
                    var first = Assert.Single(web.Societies!.Settlements, s =>
                        s.Region == sample.GetProperty("region_a").GetInt32() &&
                        s.SpeciesId == sample.GetProperty("species_id").GetInt32());
                    Assert.Equal(sample.GetProperty("region_b").GetInt32(), first.Industry.LastPacketPeer);
                    var peer = web.Societies.SiteInRegion(first, first.Industry.LastPacketPeer)!;
                    Assert.Equal(first.Region, peer.Industry.LastPacketPeer);
                    Assert.Equal(sample.GetProperty("sent_a").GetInt32(), first.Industry.SentPacketValue);
                    Assert.Equal(sample.GetProperty("sent_b").GetInt32(), peer.Industry.SentPacketValue);
                    Assert.Equal(first.Industry.SentPacketValue, peer.Industry.LastPacketValue);
                    Assert.Equal(peer.Industry.SentPacketValue, first.Industry.LastPacketValue);
                    Assert.True(first.Industry.ComputerOperations > 0 && peer.Industry.ComputerOperations > 0);
                    Assert.True(first.Industry.RegionalPort!.Operating && peer.Industry.RegionalPort!.Operating);
                    Assert.True(first.Industry.RegionalPort.Shipped > 0 && first.Industry.RegionalPort.Shipped == peer.Industry.RegionalPort.Received);
                    Assert.All(new[] { first, peer }, s => Assert.True(s.CurrentLevel < 9));
                }
            }
            Assert.Equal(sample.GetProperty("years_after_clearing").GetInt64(), firstLink);
            Assert.All(dark, s => Assert.False(s.IsPoweredAt(war.EndYear + 100)));
            Assert.Equal(0, war.WorkingLinksAtEnd);

            using var bytes = new MemoryStream();
            session.Save(bytes);
            bytes.Position = 0;
            var reopened = PlanetsSession.Load(bytes);
            var jump = session.ReplayTo(war.EndYear + 100);
            static object State(PlanetsSettlementSnapshot s) =>
                (s.Region, s.SpeciesId, s.Inhabitants, s.PowerConsumed, s.FoodInventory, s.OreInventory);
            foreach (var other in new[] { jump, reopened })
                Assert.Equal(session.Snapshot().Settlements.Select(State), other.Snapshot().Settlements.Select(State));

            // Well beyond the annual checks, direct and stepped projection still agree.
            const long later = 100_000;
            session.AdvanceTo(war.EndYear + later);
            var lateReplay = session.ReplayTo(war.EndYear + later);
            Assert.Equal(session.Snapshot().Settlements.Select(State), lateReplay.Snapshot().Settlements.Select(State));
            Assert.True(war.CheckingServiceRecovery);
            var surviving = everRelit.First(s => web.CurrentOutagePower(s) == true);
            var old = surviving.OriginalSettlement!;
            var culture = web.Societies!;
            int index = culture.Settlements.ToList().IndexOf(old);
            culture.Remove(index);
            culture.Add(old.Slot, old.Region, old.SpeciesId, old.Group);
            Assert.False(web.CurrentOutagePower(surviving));

            lateReplay.AdvanceTo(war.Year + 1_000_000);
            var journal = Assert.Single(lateReplay.World.DisasterHistory);
            Assert.False(journal.CheckingServiceRecovery);
            Assert.Null(lateReplay.World.FoodWeb!.CurrentOutagePower(journal.PowerOutages[0]));
            Assert.Equal(0, journal.WorkingLinksAtEnd);
        }

        [Fact]
        public void OfflineLinkRecordsConfirmedTransactionsAndThePreviousExchangeThroughReplay()
        {
            using var vector = JsonDocument.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(),
                "planets", "nuclear-war-services", "params.json")));
            var recipe = vector.RootElement;
            var sample = recipe.GetProperty("link_evidence_sample");
            var ends = sample.GetProperty("terminals").EnumerateArray().ToArray();
            var session = PlanetsSession.Create(recipe.GetProperty("scenario").GetString()!, recipe.GetProperty("seed").GetInt32());
            long opening = session.AgeYears;
            session.AdvanceTo(opening + 3); // The maintained terminals send a fresh message before the interruption.
            var war = session.TriggerDisaster("nuclear_war", setting: recipe.GetProperty("setting").GetInt32());
            PlanetsRecoveryLink Find(PlanetsSession s) => Assert.Single(s.Snapshot().RecoveryLinks, link =>
                link.SpeciesId == sample.GetProperty("species_id").GetInt32() &&
                link.First.Region == ends[0].GetProperty("region").GetInt32() &&
                link.Second.Region == ends[1].GetProperty("region").GetInt32());
            var onset = Find(session);
            Assert.False(onset.Online);
            Assert.False(onset.First.Powered);
            Assert.Null(onset.First.RepairCoverage);
            Assert.Empty(onset.First.Deliveries);
            Assert.Equal(opening + 3, onset.LastExchangeYear);

            session = session.ReplayTo(opening);
            war = session.TriggerDisaster("nuclear_war", setting: recipe.GetProperty("setting").GetInt32());
            long end = war.EndYear + sample.GetProperty("years_after_clearing").GetInt64();
            long last = war.EndYear + sample.GetProperty("last_exchange_after_clearing").GetInt64();
            session.AdvanceTo(last);
            var served = Find(session);
            Assert.True(served.Online);
            Assert.Equal(last, served.LastExchangeYear);
            session.AdvanceTo(end);
            void Check(PlanetsSession s)
            {
                var observation = s.Snapshot();
                Assert.Equal(observation.WorkingDigitalLinks, observation.RecoveryLinks.Count(link => link.Online));
                var link = Find(s);
                Assert.Equal(sample.GetProperty("online").GetBoolean(), link.Online);
                Assert.Equal(end, link.ObservedYear);
                Assert.Equal(last, link.LastExchangeYear);
                var stations = new[] { link.First, link.Second };
                for (int i = 0; i < stations.Length; i++)
                {
                    var endpoint = stations[i];
                    Assert.Equal(ends[i].GetProperty("inhabited").GetBoolean(), endpoint.Inhabited);
                    Assert.Equal(ends[i].GetProperty("powered").GetBoolean(), endpoint.Powered);
                    Assert.Equal(ends[i].GetProperty("repair_coverage").GetDouble(), endpoint.RepairCoverage!.Value, 13);
                    var deliveries = ends[i].GetProperty("deliveries").EnumerateArray().ToArray();
                    Assert.Equal(deliveries.Length, endpoint.Deliveries.Count);
                    for (int j = 0; j < deliveries.Length; j++)
                    {
                        Assert.Equal(deliveries[j].GetProperty("sender_region").GetInt32(), endpoint.Deliveries[j].SenderRegion);
                        Assert.Equal(deliveries[j].GetProperty("repair_share").GetDouble(), endpoint.Deliveries[j].RepairShare, 13);
                    }
                }
            }
            Check(session);
            Assert.True(served.Online);
            Assert.True(Find(session.ReplayTo(last)).Online);
            using var save = new MemoryStream();
            session.Save(save); save.Position = 0;
            Check(PlanetsSession.Load(save));
        }

        [Fact]
        public void OverlappingStormPreservesIntactGridsAndRestartsLinksThroughOneRecoveryRoster()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var war = session.TriggerDisaster("nuclear_war");
            session.AdvanceTo(war.EndYear + 1);
            var previous = session.Snapshot().RecoveryLinks.ToDictionary(s => (s.First.Region, s.Second.Region, s.SpeciesId));
            Assert.Contains(previous.Values, s => s.Online);
            var solar = session.TriggerDisaster("solar_storm", setting: 2);
            var onset = session.Snapshot();
            var lit = onset.Settlements.Where(s => s.PowerConsumed > 0).Select(s => (s.Region, s.SpeciesId)).ToHashSet();
            Assert.InRange(lit.Count, 1, solar.PowerOutages.Count - 1);
            Assert.Equal(previous.Count, onset.RecoveryLinks.Count);
            foreach (var link in onset.RecoveryLinks)
            {
                var before = previous[(link.First.Region, link.Second.Region, link.SpeciesId)];
                Assert.False(link.Online);
                Assert.Equal(before.LastExchangeYear, link.LastExchangeYear);
                foreach (var end in new[] { link.First, link.Second })
                {
                    Assert.Equal(lit.Contains((end.Region, link.SpeciesId)), end.Powered);
                    Assert.Null(end.RepairCoverage);
                    Assert.Empty(end.Deliveries);
                }
            }
            session.AdvanceTo(solar.EndYear);
            var restored = session.Snapshot();
            Assert.Contains(restored.RecoveryLinks, s => s.Online && s.LastExchangeYear == solar.EndYear);
            Assert.All(restored.RecoveryLinks.Where(s => s.Online), s => Assert.True(s.First.Powered && s.Second.Powered));
            Assert.Equal(0, war.WorkingLinksAtEnd);
        }

        [Fact]
        public void PoweredWorkshopPaysForCuttingBlanksAndUsesAvailableConductorFirst()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var site = session.World.FoodWeb!.Societies!.Settlements.First(s => s.Industry.RegionalPort != null);
            var shop = site.Industry;
            var port = shop.RegionalPort!;
            shop.InterruptForImpact();
            site.HouseholdFood = 1;
            shop.OperateCivilianPower(site, .0003, 1, true);
            port.Contacts = 0;
            var metals = shop.ConfigureMetalworking(0);
            metals.ConductorMass = .001 * shop.Population;
            double conductor = metals.ConductorMass;
            double ore = shop.OreInventory;
            double food = site.HouseholdFood;
            double power = shop.PowerConsumed;
            using (new PlanetsIndustry.CivilianPortShift(site))
            {
                shop.MakeCivilianContacts(.002, 0);
                Assert.Equal(0, port.ContactsMade);
                int lesson = port.LessonFrom;
                port.LessonFrom = -1;
                shop.MakeCivilianContacts(.002, 1);
                Assert.Equal(0, port.ContactsMade);
                port.LessonFrom = lesson;
                shop.MakeCivilianContacts(.002, 1);
            }
            double made = port.ContactsMade;
            Assert.True(made > 0);
            Assert.Equal(made, port.Contacts);
            Assert.Equal(1.05 / .78 * made, ore - shop.OreInventory, 12);
            Assert.Equal((.28 + .32 * 1.05 / .78) * made, shop.PowerConsumed - power, 12);
            Assert.Equal(.25 * (.55 + 1.05 / .78) * made, food - site.HouseholdFood, 12);
            Assert.Equal(.15 * made * shop.Population, conductor - metals.ConductorMass, 12);
        }

        [Theory]
        [InlineData(1)]
        [InlineData(2)]
        public void PhysicalContactSalePreservesSellerReserveAndBalancesOreAndCargoWithNetworkOffline(int distance)
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var culture = session.World.FoodWeb!.Societies!;
            var a = culture.Settlements.First(s => s.Industry.LastPacketPeer > s.Region);
            var b = culture.SiteInRegion(a, a.Industry.LastPacketPeer)!;
            foreach (var site in new[] { a, b })
            {
                site.Industry.InterruptForImpact();
                site.HouseholdFood = 1;
                site.Industry.OperateCivilianPower(site, .0003, 1, true);
                Assert.Equal(0, site.Industry.PacketsReceived);
            }
            var source = a.Industry.RegionalPort!;
            var dest = b.Industry.RegionalPort!;
            const double keep = .0001, available = .00001;
            source.Contacts = keep + available;
            dest.Contacts = 0;
            double sellerOre = a.Industry.OreInventory, buyerOre = b.Industry.OreInventory;
            double foodAtA = a.HouseholdFood, foodAtB = b.HouseholdFood;
            using (new PlanetsIndustry.CivilianPortShift(a))
            using (new PlanetsIndustry.CivilianPortShift(b))
            {
                PlanetsIndustry.ShipCivilianContacts(a.Industry, b.Industry, keep, .02, distance);
                PlanetsIndustry.ShipCivilianContacts(a.Industry, b.Industry, keep, .02, distance);
            }
            Assert.Equal(keep, source.Contacts, 12);
            Assert.Equal(available, source.ContactsExported, 12);
            Assert.Equal(source.ContactsExported * a.Industry.Population, dest.SuppliedContacts * b.Industry.Population, 12);
            Assert.Equal(dest.SuppliedContacts, dest.Contacts, 12);
            Assert.Equal(source.ContactsExported, a.Industry.OreInventory - sellerOre, 12);
            Assert.Equal(dest.SuppliedContacts, buyerOre - b.Industry.OreInventory, 12);
            Assert.Equal(.25 * (1 + 2 * distance) * source.ContactsExported, foodAtA - a.HouseholdFood, 12);
            Assert.Equal(.25 * (1 + 2 * distance) * dest.SuppliedContacts, foodAtB - b.HouseholdFood, 12);
            Assert.Equal(0, a.Industry.PacketsReceived + b.Industry.PacketsReceived);
        }

        [Fact]
        public void DistrictPortsCanUseRoundedReservationsWithoutShippingMissingStock()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var culture = session.World.FoodWeb!.Societies!;
            var a = culture.Settlements.First(s => s.Industry.LastPacketPeer > s.Region);
            var b = culture.SiteInRegion(a, a.Industry.LastPacketPeer)!;
            foreach (var site in new[] { a, b })
            {
                site.Industry.InterruptForImpact();
                site.HouseholdFood = 1;
                site.Industry.OperateCivilianPower(site, .0003, 1, true);
            }
            var sender = a.Industry.RegionalPort!;
            var receiver = b.Industry.RegionalPort!;
            double required = .00020 * b.Industry.Population / a.Industry.Population;
            using var crewA = new PlanetsIndustry.CivilianPortShift(a);
            using var crewB = new PlanetsIndustry.CivilianPortShift(b);
            foreach (double realShortage in new[] { 0.0, required * (1 - 1e-9) })
            {
                sender.Contacts = realShortage;
                PlanetsIndustry.OperateDistrictLink(a.Industry, b.Industry);
                Assert.Equal(realShortage, sender.Contacts);
                Assert.Equal(0, b.Industry.PacketsReceived);
            }
            double held = required * (1 - 1.2e-15);
            Assert.True(held < required);
            sender.Contacts = held;
            PlanetsIndustry.OperateDistrictLink(a.Industry, b.Industry);
            Assert.Equal(1, a.Industry.PacketsReceived);
            Assert.Equal(1, b.Industry.PacketsReceived);
            Assert.InRange(sender.Contacts, 0, required * 1e-15);
            Assert.Equal(held * a.Industry.Population, sender.Shipped);
            Assert.Equal(sender.Shipped, receiver.Received);
        }

        [Fact]
        public void TwoStepContactOrdersNeedAPoweredIntermediaryAndWaitForAdjacentBuyers()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var web = session.World.FoodWeb!;
            var existing = web.Societies!.Settlements.ToDictionary(site => site.Region);
            // Four consecutive inhabited cells in a single latitude band give an unambiguous local route.
            var farBuyer = existing.Values.First(site => site.Region % 128 < 125 &&
                Enumerable.Range(site.Region, 4).All(existing.ContainsKey));
            var middle = existing[farBuyer.Region + 1];
            var seller = existing[farBuyer.Region + 2];
            var nearBuyer = existing[farBuyer.Region + 3];
            var route = new[] { farBuyer, middle, seller, nearBuyer };
            foreach (var site in route)
            {
                site.Industry.InterruptForImpact();
                site.HouseholdFood = 1;
                site.Industry.OperateCivilianPower(site, .0003, 1, true);
                Assert.True(site.Industry.PowerConsumed > 0);
                site.Industry.RegionalPort!.Contacts = 0;
            }
            var demand = route.ToDictionary(site => site, site => 0.0);
            double mass = 1e-6 * route.Min(site => site.Industry.Population);
            demand[farBuyer] = mass / farBuyer.Industry.Population;
            demand[nearBuyer] = mass / nearBuyer.Industry.Population;
            double supply = mass / seller.Industry.Population;
            using var crew1 = new PlanetsIndustry.CivilianPortShift(farBuyer);
            using var crew2 = new PlanetsIndustry.CivilianPortShift(middle);
            using var crew3 = new PlanetsIndustry.CivilianPortShift(seller);
            using var crew4 = new PlanetsIndustry.CivilianPortShift(nearBuyer);
            seller.Industry.RegionalPort!.Contacts = supply;
            web.TradeCivilianContacts(demand);
            Assert.Equal(0, farBuyer.Industry.RegionalPort!.Contacts);
            Assert.Equal(mass / nearBuyer.Industry.Population, nearBuyer.Industry.RegionalPort!.Contacts, 12);

            // Isolate the two-step route. The direct buyer already received its order.
            demand.Remove(nearBuyer);
            demand.Remove(middle);
            seller.Industry.RegionalPort.Contacts = supply;
            web.TradeCivilianContacts(demand);
            Assert.Equal(0, farBuyer.Industry.RegionalPort.Contacts);
            demand.Add(middle, 0);
            web.TradeCivilianContacts(demand);
            Assert.Equal(mass / farBuyer.Industry.Population, farBuyer.Industry.RegionalPort.Contacts, 12);
        }

        [Theory]
        [InlineData(0.5)]
        [InlineData(1.0)]
        public void FinalLocalOrderUsesSurplusFromDistantImportsAndOnlyRemainingFreight(double localFraction)
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var web = session.World.FoodWeb!;
            var sites = web.Societies!.Settlements.ToDictionary(site => site.Region);
            // The distant source is two steps from the importer and three from the final buyer.
            var buyer = sites.Values.First(site => site.Region % 128 < 125 &&
                Enumerable.Range(site.Region, 4).All(sites.ContainsKey));
            var importer = sites[buyer.Region + 1];
            var middle = sites[buyer.Region + 2];
            var source = sites[buyer.Region + 3];
            var route = new[] { buyer, importer, middle, source };
            foreach (var site in route)
            {
                site.Industry.InterruptForImpact();
                site.HouseholdFood = 1;
                site.Industry.OperateCivilianPower(site, .0003, 1, true);
                site.Industry.RegionalPort!.Contacts = 0;
            }
            double mass = 1e-6 * route.Min(site => site.Industry.Population);
            double importerNeed = mass / importer.Industry.Population;
            var demand = route.ToDictionary(site => site, site => 0.0);
            demand[buyer] = mass / buyer.Industry.Population;
            demand[importer] = importerNeed;
            source.Industry.RegionalPort!.Contacts = 2 * mass / source.Industry.Population;
            // Importing two contact lots costs eight lots of distant freight. The rest funds the local sale.
            double freightBudget = (8 + 2 * localFraction) * importerNeed;
            importer.TrainedHelpers = (2 * importer.Industry.PowerConsumed + 2 * freightBudget) * importer.Stock;
            double startFood = importer.HouseholdFood;
            using (new PlanetsIndustry.CivilianPortShift(buyer))
            using (new PlanetsIndustry.CivilianPortShift(importer))
            using (new PlanetsIndustry.CivilianPortShift(middle))
            using (new PlanetsIndustry.CivilianPortShift(source))
                web.TradeCivilianContacts(demand);

            var port = importer.Industry.RegionalPort!;
            Assert.Equal(2, port.SuppliedContacts / importerNeed, 8);
            Assert.Equal(localFraction, port.ContactsExported / importerNeed, 8);
            Assert.Equal(2 - localFraction, port.Contacts / importerNeed, 8);
            Assert.Equal(localFraction, buyer.Industry.RegionalPort!.Contacts / demand[buyer], 8);
            // Meals pay for handling at each sale, plus freight at the actual distance of each trip.
            Assert.Equal(.25 * (2 + localFraction + 8 + 2 * localFraction) * importerNeed,
                startFood - importer.HouseholdFood, 12);
        }

        [Fact]
        public void BuyingContactsUsesSpareCrewAndFreightAndStillLeavesBothTerminalsFunded()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var culture = session.World.FoodWeb!.Societies!;
            var a = culture.Settlements.First(s => s.Industry.LastPacketPeer > s.Region);
            var b = culture.SiteInRegion(a, a.Industry.LastPacketPeer)!;
            double sendA = .00020 * b.Industry.Population / a.Industry.Population;
            double sendB = .00020 * a.Industry.Population / b.Industry.Population;
            foreach (var site in new[] { a, b })
            {
                site.Industry.InterruptForImpact();
                site.HouseholdFood = 1;
                site.Industry.OperateCivilianPower(site, .0003, 1, true);
                // A modest surplus funds a real shipment, but cannot cover a full stock order.
                double send = site == a ? sendA : sendB;
                double operatingCrew = System.Math.Max(send + .00020, .75 * (send + .00020) + .00025);
                site.TrainedHelpers = (2 * site.Industry.PowerConsumed + 2 * (operatingCrew + .00010)) * site.Stock;
            }
            var source = a.Industry.RegionalPort!;
            var destination = b.Industry.RegionalPort!;
            source.Contacts = sendA + .05;
            destination.Contacts = sendB - .00000001;
            double openingA = a.HouseholdFood, openingB = b.HouseholdFood;
            using (new PlanetsIndustry.CivilianPortShift(a))
            using (new PlanetsIndustry.CivilianPortShift(b))
            {
                var holds = new List<PlanetsIndustry.CivilianTerminalReserve>();
                PlanetsIndustry.ReserveDistrictTerminals(a.Industry, b.Industry, 1, holds);
                Assert.Equal(2, holds.Count);
                PlanetsIndustry.ShipCivilianContacts(a.Industry, b.Industry, sendA, .05);
                Assert.True(source.ContactsExported > 0 && destination.SuppliedContacts > .00000001);
                Assert.True(destination.Contacts < .05);
                foreach (var hold in holds) hold.Dispose();
                PlanetsIndustry.TryRestoreDistrictLink(a, b, 1);
            }
            Assert.Equal(1, a.Industry.PacketsReceived);
            Assert.Equal(1, b.Industry.PacketsReceived);
            // Each shipment uses one fitter and two freight shifts per contact.
            Assert.Equal(.25 * (source.FittingTime + source.Freight + 3 * source.ContactsExported),
                openingA - a.HouseholdFood, 12);
            Assert.Equal(.25 * (destination.FittingTime + destination.Freight + 3 * destination.SuppliedContacts),
                openingB - b.HouseholdFood, 12);
        }

        [Theory]
        [InlineData("no power")]
        [InlineData("no staff")]
        [InlineData("no equipment")]
        public void IncapablePartnerTiesUpNeitherSettlementsOperatingBudget(string cause)
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var culture = session.World.FoodWeb!.Societies!;
            var a = culture.Settlements.First(s => s.Industry.LastPacketPeer > s.Region);
            var b = culture.SiteInRegion(a, a.Industry.LastPacketPeer)!;
            foreach (var site in new[] { a, b })
            {
                site.Industry.InterruptForImpact();
                site.HouseholdFood = 1;
                site.Industry.OperateCivilianPower(site, .0003, site == b && cause == "no power" ? 0 : 1, true);
            }
            if (cause == "no staff") b.TrainedHelpers = 2 * b.Industry.PowerConsumed * b.Stock;
            if (cause == "no equipment") b.Industry.RegionalPort!.Mounted = 0;
            using var crewA = new PlanetsIndustry.CivilianPortShift(a);
            using var crewB = new PlanetsIndustry.CivilianPortShift(b);
            double available = a.Industry.AvailableFittingLabor;
            var holds = new List<PlanetsIndustry.CivilianTerminalReserve>();
            PlanetsIndustry.ReserveDistrictTerminals(a.Industry, b.Industry, 1, holds);
            Assert.Empty(holds);
            Assert.Equal(available, a.Industry.AvailableFittingLabor);
        }

        [Fact]
        public void BothPortShiftsMustBeAffordableAndContactsAreConsumedByActualMessages()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var culture = session.World.FoodWeb!.Societies!;
            var a = culture.Settlements.First(s => s.Industry.LastPacketPeer > s.Region);
            var b = culture.SiteInRegion(a, a.Industry.LastPacketPeer)!;
            foreach (var site in new[] { a, b })
            {
                site.Industry.InterruptForImpact();
                site.HouseholdFood = 1;
                site.Industry.OperateCivilianPower(site, .0003, 1, true);
            }
            void Exchange(double light)
            {
                using var first = new PlanetsIndustry.CivilianPortShift(a);
                using var second = new PlanetsIndustry.CivilianPortShift(b);
                var holds = new List<PlanetsIndustry.CivilianTerminalReserve>();
                PlanetsIndustry.ReserveDistrictTerminals(a.Industry, b.Industry, light, holds);
                Assert.Equal(light > 0 ? 2 : 0, holds.Count);
                foreach (var hold in holds) hold.Dispose();
                PlanetsIndustry.TryRestoreDistrictLink(a, b, light);
            }
            double food = a.HouseholdFood;
            double stock = b.Industry.RegionalPort!.Contacts;
            b.Industry.RegionalPort.Contacts = 0;
            Exchange(1);
            Assert.Equal(food, a.HouseholdFood);
            Assert.Equal(0, a.Industry.PacketsSent);
            Assert.Equal(0, b.Industry.PacketsReceived);
            b.Industry.RegionalPort.Contacts = stock;
            Exchange(0);
            Assert.Equal(0, a.Industry.PacketsSent);
            Exchange(1);
            Assert.Equal(1, a.Industry.PacketsSent);
            Assert.True(a.HouseholdFood < food);
            Assert.True(b.Industry.RegionalPort.Contacts < stock);
        }

        [Fact]
        public void RenewedOutageKeepsTheEarlierSuccessfulShiftInTheHistory()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var war = session.TriggerDisaster("nuclear_war");
            session.AdvanceTo(war.Year + 6);
            var previous = war.PowerOutages.Where(s => s.IsPoweredAt(war.Year + 6))
                .Select(s => (Site: s, Restored: s.RestoredYear, PriorYear: s.IsPoweredAt(war.Year + 5))).ToList();
            var storm = session.TriggerDisaster("solar_storm", setting: 1);
            Assert.InRange(session.Snapshot().Settlements.Count(s => s.PowerConsumed > 0), 1, previous.Count - 1);
            session.AdvanceTo(storm.EndYear);
            var frame = session.Snapshot();
            Assert.Equal(0, frame.WorkingDigitalLinks); // The smoke is still present.
            var powered = frame.Settlements.Where(s => s.PowerConsumed > 0).Select(s => (s.Region, s.SpeciesId)).ToHashSet();
            Assert.True(powered.SetEquals(war.PowerOutages.Where(s => s.IsPoweredAt(storm.EndYear))
                .Select(s => (s.Region, s.SpeciesId))));
            foreach (var prior in previous)
            {
                Assert.Equal(prior.Restored, prior.Site.RestoredYear);
                Assert.Equal(prior.PriorYear, prior.Site.IsPoweredAt(war.Year + 5));
            }
        }

        [Fact]
        public void CivilianServicePaysForFuelingItsLocalCrewAndKeepingEquipmentInService()
        {
            var session = PlanetsSession.Create("earth-modern", 58104);
            var site = session.World.FoodWeb!.Societies!.Settlements.First(s => s.Industry.PowerConsumed > 0);
            var industry = site.Industry;
            double original = industry.PowerConsumed;
            industry.InterruptForImpact();
            site.HouseholdFood = PlanetsFoodWeb.RationFloor;
            double ore = industry.OreInventory;
            industry.OperateCivilianPower(site, original, 1, true);
            Assert.Equal(0, industry.PowerConsumed);
            Assert.Equal(ore, industry.OreInventory);
            site.HouseholdFood = 1;
            industry.OperateCivilianPower(site, original, 1, true);
            Assert.Equal(.00014, industry.PowerConsumed, 12);
            Assert.Equal(industry.PowerConsumed, industry.PowerGenerated);
            Assert.Equal(ore - .25 * .00014, industry.OreInventory, 12);
            Assert.Equal(1 - .5 * .00014, site.HouseholdFood, 12);
            Assert.Equal(0, industry.PacketsReceived);
            var dim = new PlanetsDisasterReport("nuclear_war", 100, -1, 0, 8, 0);
            Assert.Equal(0, dim.SmokeSpreadAt(102));
            Assert.Equal(0, dim.SmokeSunlightLossAt(102));
        }
    }
}
