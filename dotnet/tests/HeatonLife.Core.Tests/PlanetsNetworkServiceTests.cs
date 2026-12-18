using System.Collections.Generic;
using System.IO;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsNetworkServiceTests
    {
        private static (PlanetsFoodWeb web, long year, PlanetsSettlement home, PlanetsSettlement peer)
            FundedLink()
        {
            var world = PlanetsSession.Create("earth-modern", 20005);
            var web = world.World.FoodWeb!;
            var culture = web.Societies!;
            var home = culture.Settlements.First(s => s.CurrentLevel == 9 && s.Region < s.Industry.LastPacketPeer);
            var peer = culture.SiteInRegion(home, home.Industry.LastPacketPeer)!;
            home.MineralAccess = peer.MineralAccess = .9;
            home.RenewalSurplus = peer.RenewalSurplus = .02;
            return (web, world.OpeningYear, home, peer);
        }

        // Match the Python recurring-service fixture. Three separate pairs in one
        // government span five steps and receive no detailed workshop shifts.
        private static PlanetsFoodWeb FundedGrid()
        {
            var web = PlanetsSession.Create("solar-earth", 20005).World.FoodWeb!;
            var culture = web.Societies!;
            for (int region = 0; region < 6; region++)
            {
                var site = culture.Add(region, region, 1, "Mammals", surveyName: "A");
                site.LocalLevel = 3;
                site.Stock = 1;
                site.TrainedHelpers = .15;
                site.ManagedHarvest = .12;
                site.MineralAccess = .9;
                site.RenewalSurplus = .02;
                site.Industry.OpenSurvey(site, 9, 100);
                culture.Report(100, site, 9, "Commissioned terminal");
            }
            var sites = culture.Settlements;
            for (int i = 0; i < sites.Count; i += 2)
                PlanetsIndustry.OperateDistrictLink(sites[i].Industry, sites[i + 1].Industry);
            culture.CurrentLevel = 9;
            return web;
        }

        [Theory]
        [InlineData(false, false)]
        [InlineData(true, false)]
        [InlineData(true, true)]
        public void PaidRecoveryDatesPlanetaryToTheLastFullPairEvenOnALongAdvance(bool split, bool workshop)
        {
            var web = FundedGrid();
            var culture = web.Societies!;
            var events = new List<PlanetsSocietyChange>();
            culture.Changed += events.Add;
            if (split)
            {
                foreach (int year in new[] { 101, 149, 230, 349 })
                    Assert.Null(PlanetsIndustry.MaintainNetworks(web, year, workshop));
                Assert.Empty(events);
                Assert.Equal(.996, culture.Settlements[0].PlanetaryReadiness, 12);
            }
            Assert.Null(PlanetsIndustry.MaintainNetworks(web, 10_000, workshop));
            Assert.Equal(Enumerable.Repeat((350L, 9, 10), 6), events.Select(e => (e.Year, e.PreviousLevel, e.Level)));
            Assert.Equal(10, culture.CurrentLevel);
            Assert.All(culture.Settlements, site =>
            {
                var shop = site.Industry;
                var port = shop.RegionalPort!;
                Assert.Equal(.001, shop.GridParts);
                Assert.Equal((3, 4), (site.CoordinatedLinks, site.CoordinatedReach));
                Assert.Equal(.000414, port.FittingTime, 12);
                Assert.Equal(.000302, port.PaidPower, 12);
                Assert.True(shop.PowerConsumed > port.PaidPower);
                Assert.Equal(10_000L, shop.LastMessageYear);
            });
        }

        [Theory]
        [InlineData("power")]
        [InlineData("technicians")]
        [InlineData("surplus")]
        public void DeliveringMessagesDoesNotGuaranteeEnoughResourcesToRecoverContacts(string shortage)
        {
            var web = FundedGrid();
            var culture = web.Societies!;
            var first = culture.Settlements[0];
            var peer = culture.Settlements[1];
            var port = first.Industry.RegionalPort!;
            var events = new List<PlanetsSocietyChange>();
            culture.Changed += events.Add;
            PlanetsIndustry.MaintainNetworks(web, 200);
            if (shortage == "power") port.Generation = .0005;
            // Enough for handling plus either cutting or recovery, but not both jobs.
            else if (shortage == "technicians") port.Technicians = .00042;
            else first.RenewalSurplus = .002;
            PlanetsIndustry.MaintainNetworks(web, 350);
            Assert.Empty(events);
            Assert.Equal(.4, first.PlanetaryReadiness, 12);
            Assert.Equal(1, peer.PlanetaryReadiness);
            Assert.False(peer.PlanetaryLinkReady);
            Assert.Equal(.0003, port.PaidPower, 12);
            Assert.Equal(350L, first.Industry.LastMessageYear);

            port.Generation = .006;
            port.Technicians = .015;
            first.RenewalSurplus = .02;
            PlanetsIndustry.MaintainNetworks(web, 1000);
            Assert.Equal(Enumerable.Repeat((500L, 10), 6), events.Select(e => (e.Year, e.Level)));
        }

        [Theory]
        [InlineData(350)]
        [InlineData(351)]
        public void FailedPairsLeaveBeforeNewPairsJoinOnTheSameDate(int outage)
        {
            var web = FundedGrid();
            var culture = web.Societies!;
            var events = new List<PlanetsSocietyChange>();
            culture.Changed += events.Add;
            // The first pair fills in year 250, the other two in year 350.
            foreach (var site in culture.Settlements.Take(2)) site.Industry.GridParts = .0004;
            PlanetsIndustry.MaintainNetworks(web, outage - 1);
            culture.Settlements[0].Industry.RegionalPort!.Technicians = 0;
            PlanetsIndustry.MaintainNetworks(web, 1000);
            Assert.Equal(Enumerable.Repeat(350L, outage == 351 ? 6 : 0),
                events.Where(e => e.Level == 10).Select(e => e.Year));
            Assert.Equal(9, culture.CurrentLevel);
            Assert.False(culture.Settlements[0].PlanetaryLinkReady);
            Assert.All(culture.Settlements.Skip(2), site => Assert.Equal(9, site.CurrentLevel));
        }

        [Fact]
        public void ModernEarthKeepsAllSixGridsAcrossAReplayOneYearBeforeCompletion()
        {
            var world = PlanetsSession.Create("earth-modern", 58104);
            long start = world.OpeningYear;
            world.AdvanceTo(start + 249);
            var before = world.Snapshot();
            Assert.Equal(9, before.CurrentLevel);
            Assert.DoesNotContain(before.Settlements, s => s.PlanetaryLinkReady);
            Assert.Equal(.996, before.Settlements.Max(s => s.PlanetaryReadiness), 12);
            using var save = new MemoryStream();
            world.Save(save);
            save.Position = 0;
            var replay = PlanetsSession.Load(save);
            var changes = new List<PlanetsSocietyChange>();
            replay.World.FoodWeb!.Societies!.Changed += changes.Add;
            replay.AdvanceTo(start + 250);
            var snapshot = replay.Snapshot();
            var planetary = snapshot.Settlements.Where(s => s.CurrentLevel == 10).ToArray();
            Assert.Equal(1_954, planetary.Length);
            Assert.Equal(6, planetary.Select(s => s.CivilizationId).Distinct().Count());
            Assert.All(planetary, s =>
            {
                Assert.True(s.PlanetaryLinkReady);
                Assert.True(s.CoordinatedLinks >= PlanetsSocieties.RequiredLinks);
                Assert.Equal(PlanetsSocieties.RequiredReach(snapshot.Sectors), s.CoordinatedReach);
            });

            var direct = PlanetsSession.Create("earth-modern", 58104);
            direct.AdvanceTo(start + 10_000);
            replay.AdvanceTo(start + 10_000);
            Assert.Equal(Enumerable.Repeat(start + 250, 1_954), changes.Where(e => e.Level == 10).Select(e => e.Year));
            Assert.DoesNotContain(changes, e => e.PreviousLevel == 10);
            var final = replay.Snapshot();
            Assert.Equal(6, final.CivilizationLevels.Count(c => c.CurrentLevel == 10));
            Assert.Equal(direct.Snapshot().Settlements.Select(Grid), final.Settlements.Select(Grid));
            Assert.Equal(direct.SatelliteBenefits, replay.SatelliteBenefits);

            static (int, int, double, int, int) Grid(PlanetsSettlementSnapshot site) =>
                (site.Region, site.CurrentLevel, site.PlanetaryReadiness, site.CoordinatedLinks, site.CoordinatedReach);
        }

        [Theory]
        [InlineData(false)]
        [InlineData(true)]
        public void RepeatedServiceReportsOreDeliveredToThePeerAndStopsWhenItsGridTrips(bool workshop)
        {
            var (web, year, home, peer) = FundedLink();
            var a = home.Industry;
            var b = peer.Industry;

            void Exchange(int offset)
            {
                PlanetsIndustry.MaintainNetworks(web, year + offset, workshop);
                Assert.Equal(year + offset, a.LastMessageYear);
                Assert.Equal(year + offset, b.LastMessageYear);
                Assert.Equal(b.SentPacketValue, a.LastPacketValue);
                Assert.Equal(a.SentPacketValue, b.LastPacketValue);
            }

            // Let both ports repeat an unchanged shift before each interruption.
            Exchange(1);
            Exchange(2);
            Exchange(3);
            int previous = a.LastPacketValue;
            var delivery = peer.ReceiveSupplies("ore", .25);
            Exchange(4);
            Assert.Equal(delivery.after, b.OreInventory);
            Assert.NotEqual(previous, a.LastPacketValue);
            Assert.Equal((int)System.Math.Round(1023 * delivery.after), a.LastPacketValue & 1023);

            Exchange(5);
            Exchange(6);
            b.TripStormGrid(peer.CurrentLevel, .01, year + 7);
            PlanetsIndustry.MaintainNetworks(web, year + 7, workshop);
            foreach (var shop in new[] { a, b })
            {
                Assert.Equal(year + 6, shop.LastMessageYear);
                Assert.Equal(0, shop.PacketsReceived);
                Assert.Equal(0, shop.PowerConsumed);
            }
        }

        [Theory]
        [InlineData(false)]
        [InlineData(true)]
        public void RepeatedServiceStopsAtTheEarlierFarmDeadline(bool workshop)
        {
            var (web, year, home, peer) = FundedLink();
            long term = peer.FarmLapse!.Value - year;
            peer.RenewFarming(year + 6 - term, surveyed: true, peer: home);
            Assert.Equal(year + 6, peer.FarmLapse);
            Assert.True(peer.RenewalSurplus > 0 && home.FarmLapse > year + 6);

            foreach (int offset in new[] { 1, 2, 3, 8 })
                PlanetsIndustry.MaintainNetworks(web, year + offset, workshop);

            foreach (var site in new[] { home, peer })
            {
                Assert.Equal(year + 5, site.Industry.LastMessageYear);
                Assert.True(site.CurrentLevel < 9);
                Assert.Equal(0, site.Industry.PowerConsumed);
            }
        }

        [Fact]
        public void DroughtForcesTheDamagedTerminalToSpendStoresWithoutRetiringItsCrew()
        {
            var world = PlanetsSession.Create("earth-modern", 20005);
            long year = world.OpeningYear;
            var web = world.World.FoodWeb!;
            var culture = web.Societies!;
            var a = culture.Settlements.First(s => s.CurrentLevel == 9);
            var b = culture.SiteInRegion(a, a.Industry.LastPacketPeer)!;
            a.MineralAccess = b.MineralAccess = .9;
            long? lapse = a.FarmLapse;
            double surplus = a.RenewalSurplus;
            Assert.True(surplus > 0 && lapse > year + 25);

            static (double food, double ore, double contacts) Balances(PlanetsSettlement site) =>
                (site.Industry.FoodInventory, site.Industry.OreInventory, site.Industry.RegionalPort!.Contacts);

            var opening = Balances(a);
            var unaffected = Balances(b);
            // Apply the annual crop loss at one endpoint, isolating it from migration and relief.
            var drought = new PlanetsDisasterReport("megadrought", year, a.Region, 0, 40, 1)
            {
                Footprint = new() { [a.Region] = 1 }
            };
            for (int i = 1; i <= 24; i++)
            {
                PlanetsIndustry.MaintainNetworks(web, year + i);
                if (i == 1) Assert.Equal(opening, Balances(a));
                web.ApplyLocalDisaster(drought, year + i, drought.Remaining(year + i - .5));
            }

            // The crop no longer covers field operations. Working terminals must spend stored supplies.
            Assert.True(.4 * a.ManagedHarvest < .007 * a.Stock);
            Assert.Equal(lapse, a.FarmLapse);
            Assert.Equal(surplus, a.RenewalSurplus);
            var before = Balances(a);
            PlanetsIndustry.MaintainNetworks(web, year + 25);
            Assert.Equal(year + 25, a.Industry.LastMessageYear);
            Assert.Equal(year + 25, b.Industry.LastMessageYear);
            var after = Balances(a);
            Assert.True(after.food < before.food && after.contacts < before.contacts);
            Assert.Equal(.25 * .00030, before.ore - after.ore, 12);
            Assert.Equal(0, a.Industry.RegionalPort!.ContactsMade);
            Assert.Equal(unaffected, Balances(b));
            Assert.True(b.Industry.RegionalPort!.ContactsMade > 0);
        }

        [Fact]
        public void EmergencyServiceCannotRenewAnExpiredFarmCrew()
        {
            var world = PlanetsSession.Create("earth-modern", 20005);
            var culture = world.World.FoodWeb!.Societies!;
            var site = culture.Settlements.First(s => s.Region > 4700 && s.Region < 4850 && s.CurrentLevel == 9);
            var peer = culture.SiteInRegion(site, site.Industry.LastPacketPeer)!;
            long year = world.OpeningYear;
            // Move the existing training term so it expires on the second annual repair shift.
            long term = site.FarmLapse!.Value - year;
            site.RenewFarming(year + 2 - term, surveyed: true, peer: peer);
            Assert.True(site.RenewalSurplus > 0 && site.FarmLapse == year + 2);
            world.TriggerDisaster("solar_storm", setting: 2);
            world.AdvanceTo(year + 1);
            Assert.True(site.CurrentLevel == 9 && site.Industry.PowerConsumed > 0);
            Assert.Equal(year + 1, site.Industry.LastMessageYear);
            foreach (int offset in new[] { 2, 3, 5 })
            {
                world.AdvanceTo(year + offset);
                Assert.True(site.FarmCrewUnavailable(year + offset));
                Assert.True(site.CurrentLevel < 3 && site.Industry.PowerConsumed == 0);
                Assert.Equal(year + 1, site.Industry.LastMessageYear);
                Assert.Equal(year + 1, peer.Industry.LastMessageYear);
                Assert.True(peer.CurrentLevel < 9 && peer.Industry.PowerConsumed > 0);
            }
        }

        [Fact]
        public void PaidRenewalsClearContactReceiptsAndStopWhenOnePortLosesItsCrew()
        {
            var world = PlanetsSession.Create("earth-modern", 20005);
            var web = world.World.FoodWeb!;
            var culture = web.Societies!;
            var a = culture.Settlements.First(s => s.CurrentLevel == 9);
            var b = culture.SiteInRegion(a, a.Industry.LastPacketPeer)!;
            foreach (var site in new[] { a, b })
            {
                site.RenewalSurplus = .02;
                site.MineralAccess = .9;
            }

            long first = world.OpeningYear + 1;
            PlanetsIndustry.MaintainNetworks(web, first);
            double pantry = a.Industry.FoodInventory;
            PlanetsIndustry.MaintainNetworks(web, first + 1);
            Assert.Equal(pantry, a.Industry.FoodInventory);
            var left = a.Industry.RegionalPort!;
            var right = b.Industry.RegionalPort!;
            // A trade outside the shift can leave receipts without altering the pantry.
            left.SuppliedContacts = right.ContactsExported = .0001;
            PlanetsIndustry.MaintainNetworks(web, first + 2);
            Assert.Equal(0, left.SuppliedContacts);
            Assert.Equal(0, right.ContactsExported);
            Assert.Equal(first + 2, a.Industry.LastMessageYear);
            Assert.Equal(first + 2, b.Industry.LastMessageYear);

            right.Technicians = 0;
            PlanetsIndustry.MaintainNetworks(web, first + 3);
            foreach (var site in new[] { a, b })
            {
                Assert.Equal(first + 2, site.Industry.LastMessageYear);
                Assert.Equal(0, site.Industry.PowerConsumed);
                Assert.True(site.CurrentLevel < 9);
            }
        }

        [Fact]
        public void RepeatedMessagesTrackBothCrustMovementAndFallingInventory()
        {
            var world = PlanetsSession.Create("earth-modern", 20005);
            var config = world.InitialConditions;
            var web = world.World.FoodWeb!;
            var culture = web.Societies!;
            var a = culture.Settlements.First(s => s.CurrentLevel == 9);
            var b = culture.SiteInRegion(a, a.Industry.LastPacketPeer)!;
            foreach (var site in new[] { a, b })
            {
                site.RenewalSurplus = .02;
                site.MineralAccess = .9;
            }

            void Exchange(int years)
            {
                long year = world.OpeningYear + years;
                PlanetsIndustry.MaintainNetworks(web, year);
                Assert.Equal(year, b.Industry.LastMessageYear);
                int reading = (int)System.Math.Round(1023 * System.Math.Clamp(a.Industry.FoodInventory, 0, 1));
                int inventory = (int)System.Math.Round(1023 * System.Math.Clamp(a.Industry.OreInventory, 0, 1));
                int message = ((reading + 1) << 20) | ((a.Region & 1023) << 10) | inventory;
                Assert.Equal(message, a.Industry.SentPacketValue);
                Assert.Equal(message, b.Industry.LastPacketValue);
            }

            Exchange(1);
            int first = a.Industry.SentPacketValue;
            Exchange(2);
            Assert.Equal(first, a.Industry.SentPacketValue);

            var cells = Enumerable.Range(0, config.bands * config.sectors);
            culture.MoveWithCrust(cells.Select(i => i / config.sectors * config.sectors +
                (i + 1) % config.sectors).ToArray(), cells.Select(i => Physics.Neighbors(config, i)).ToArray());
            Exchange(3);
            int moved = a.Industry.SentPacketValue;
            Assert.NotEqual(first, moved);
            a.MineralAccess = 0;
            Exchange(4);
            Exchange(100);
            Assert.NotEqual(moved, a.Industry.SentPacketValue);
        }

        [Fact]
        public void NetworkRenewalSpendsNewProductionAndOnlyDrawsTheShortfall()
        {
            var world = PlanetsSession.Create("earth-modern", 20005);
            long year = world.OpeningYear;
            var web = world.World.FoodWeb!;
            var culture = web.Societies!;
            var a = culture.Settlements.First(s => s.CurrentLevel == 9);
            var b = culture.SiteInRegion(a, a.Industry.LastPacketPeer)!;
            var pair = new[] { a, b };

            static double[] Balances(PlanetsSettlement site) => new[] {
                site.Industry.FoodInventory, site.Industry.OreInventory, site.Industry.RegionalPort!.Contacts
            };

            foreach (var site in pair)
            {
                site.RenewalSurplus = .02;
                site.MineralAccess = .9;
            }
            var opening = pair.Select(Balances).ToArray();
            PlanetsIndustry.MaintainNetworks(web, year + 5000);
            foreach (var site in pair)
            {
                var shop = site.Industry;
                Assert.Equal(year + 5000, shop.LastMessageYear);
                Assert.True(shop.RegionalPort!.ContactsMade > 0);
                Assert.True(shop.PowerConsumed > shop.RegionalPort.PaidPower);
            }
            Assert.Equal(opening[0], Balances(a));
            Assert.Equal(opening[1], Balances(b));

            // A smaller surplus still pays part of the bill. The other end is independent.
            a.RenewalSurplus = .002;
            PlanetsIndustry.MaintainNetworks(web, year + 5001);
            var part = Balances(a);
            Assert.Equal(opening[1], Balances(b));
            Assert.True(a.Industry.RegionalPort!.ContactsMade > 0);
            a.MineralAccess = 0;
            PlanetsIndustry.MaintainNetworks(web, year + 5002);
            Assert.Equal(0, a.Industry.RegionalPort.ContactsMade);
            var after = Balances(a);
            for (int i = 0; i < part.Length; i++)
            {
                double debit = opening[0][i] - part[i];
                Assert.True(debit > 0 && debit < part[i] - after[i]);
            }
            Assert.Equal(opening[1], Balances(b));

            // Once stored contacts run out, spare boards are useful only with power for milling.
            PlanetsIndustry.MaintainNetworks(web, year + 5150);
            Assert.Equal(0, a.Industry.RegionalPort.Contacts);
            Assert.True(a.Industry.RegionalPort.ContactsMade > 0);
            a.Industry.RegionalPort.Generation = a.Industry.RegionalPort.PaidPower;
            PlanetsIndustry.MaintainNetworks(web, year + 5151);
            foreach (var site in pair)
            {
                Assert.Equal(year + 5150, site.Industry.LastMessageYear);
                Assert.True(site.CurrentLevel < 9);
            }
        }

        [Fact]
        public void PaidServiceIsIndependentOfStepSizeAndNeedsTrainingAtBothEnds()
        {
            var world = PlanetsSession.Create("earth-modern", 20005);
            long year = world.OpeningYear;
            int count = world.Snapshot().WorkingDigitalLinks;
            var culture = world.World.FoodWeb!.Societies!;
            var a = culture.Settlements.First(s => s.CurrentLevel == 9);
            var b = culture.SiteInRegion(a, a.Industry.LastPacketPeer)!;
            var pair = new[] { a, b };

            static double[] Balances(PlanetsSettlement site) => new[] {
                site.Industry.FoodInventory, site.Industry.OreInventory, site.Industry.RegionalPort!.Contacts
            };

            var opening = pair.Select(Balances).ToArray();
            world.AdvanceTo(year + 73);
            using var save = new MemoryStream();
            world.Save(save);
            world.AdvanceTo(year + 100);
            save.Position = 0;
            var replay = PlanetsSession.Load(save);
            for (int n = 74; n <= 100; n++) replay.AdvanceTo(year + n);
            var reloaded = replay.World.FoodWeb!.Societies!;
            for (int i = 0; i < pair.Length; i++)
            {
                var site = pair[i];
                var twin = reloaded.Settlements.Single(s => s.Region == site.Region && s.SpeciesId == site.SpeciesId);
                var paid = Balances(site);
                Assert.Equal(Balances(twin), paid);
                Assert.Equal((int)System.Math.Round(1023 * site.Industry.OreInventory),
                    site.Industry.SentPacketValue & 1023);
                for (int j = 0; j < paid.Length; j++)
                    Assert.True(paid[j] >= 0 && paid[j] <= opening[i][j]);
                Assert.Equal(year + 100, site.Industry.LastMessageYear);
                Assert.True(site.Industry.PowerConsumed > 0);
            }
            Assert.Equal(count, world.Snapshot().WorkingDigitalLinks);

            // An empty class at one end prevents a renewal at both. Do not charge either side.
            var prior = pair.SelectMany(Balances).ToArray();
            a.Industry.RegionalPort!.Students = 0;
            world.AdvanceTo(year + 101);
            Assert.Equal(count - 1, world.Snapshot().WorkingDigitalLinks);
            Assert.Equal(prior, pair.SelectMany(Balances));
            foreach (var site in pair)
            {
                Assert.Equal(year + 100, site.Industry.LastMessageYear);
                Assert.True(site.CurrentLevel < 9);
                Assert.Equal(0, site.Industry.PowerConsumed);
            }
        }
    }
}
