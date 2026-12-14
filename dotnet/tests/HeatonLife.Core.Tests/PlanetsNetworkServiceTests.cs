using System.IO;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsNetworkServiceTests
    {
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
            site.RenewFarming(year + 2 - term, surveyed: true);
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
