using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Text.Json;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsDriftRouteTests
    {
        private static PlanetsSession EarthAt(int myr, int seed = 20005)
        {
            var world = SolarFixture.Create(seed, PlanetsSession.OriginalModel);
            world.AdvanceTo(myr * 1_000_000L);
            return world;
        }

        private static int[] Shift(PlanetConfig config, int direction) =>
            Enumerable.Range(0, config.bands * config.sectors).Select(i =>
                i / config.sectors * config.sectors + (i % config.sectors + config.sectors + direction) % config.sectors).ToArray();

        private static int[][] Neighbors(PlanetConfig config) =>
            Enumerable.Range(0, config.bands * config.sectors).Select(i => Physics.Neighbors(config, i)).ToArray();

        [Fact]
        public void RememberedPartnersAndFoodRoutesFollowReachableParcels()
        {
            var file = Path.Combine(TestPaths.VectorRoot(), "planets", "plate-routes", "params.json");
            using var wave = JsonDocument.Parse(File.ReadAllText(file));
            var spec = wave.RootElement;
            var config = new PlanetConfig { bands = spec.GetProperty("bands").GetInt32(), sectors = spec.GetProperty("sectors").GetInt32() };
            var neighbors = Neighbors(config);
            int[] Values(JsonElement array) => array.EnumerateArray().Select(x => x.GetInt32()).ToArray();
            var from = Values(spec.GetProperty("source"));
            foreach (var sample in spec.GetProperty("cases").EnumerateArray())
            {
                var dest = Values(sample.GetProperty("destination"));
                var expected = Values(sample.GetProperty("remembered_peer"));
                var culture = new PlanetsSocieties(dest.Length);
                var sites = from.Select(r => culture.Add(r, r, 101, "Reptiles")).ToArray();
                for (int i = 0; i < sites.Length; i++)
                {
                    var site = sites[i];
                    site.SeasonalRoute = site.LastPaidFront = from[1 - i];
                    site.SeasonalDemonstration = 12_000_000; site.SeasonalPupils = .004;
                }
                culture.MoveWithCrust(dest, neighbors);
                for (int i = 0; i < sites.Length; i++)
                {
                    Assert.Equal(expected[i], sites[i].SeasonalRoute);
                    Assert.Equal(expected[i], sites[i].LastPaidFront);
                    Assert.Equal(expected[i] >= 0 ? 12_000_000 : -1, sites[i].SeasonalDemonstration);
                    Assert.Equal(expected[i] >= 0 ? .004 : 0, sites[i].SeasonalPupils);
                }
            }
        }

        [Theory]
        [InlineData(PlanetsDrift.LegacyTerrainProfile)]
        [InlineData(PlanetsDrift.TerrainProfile)]
        public void OpeningASavedProfileReplaysItsOriginalRules(string profile)
        {
            var config = PlanetsSession.Create("solar-earth", 20005).InitialConditions;
            config.terrain_profile = profile;
            var session = PlanetsSession.Create(config, 20005);
            session.AdvanceTo(2_998_000_000);
            using var stream = new MemoryStream();
            session.Save(stream);
            stream.Position = 0;
            var reopened = PlanetsSession.Load(stream);
            Assert.Equal(profile, reopened.InitialConditions.terrain_profile);
            Assert.Equal(session.World.FoodWeb!.Isolations.Count, reopened.World.FoodWeb!.Isolations.Count);
            Assert.Equal(session.Snapshot().WorkingDigitalLinks, reopened.Snapshot().WorkingDigitalLinks);
            Assert.Equal(session.ObserveSurface().elevation_km, reopened.ObserveSurface().elevation_km);
        }

        [Fact]
        public void UnchangedPhysicalGeographyRetainsTheActualNetworksAfterRelabeling()
        {
            static int[] Receipts(bool move, bool legacy = false)
            {
                var session = EarthAt(1201, 20001);
                session.AdvanceTo(1_201_011_475);
                var config = session.InitialConditions;
                var culture = session.World.FoodWeb!.Societies!;
                var payer = culture.Settlements.Single(s => s.Region == 453 && s.Industry.LastPacketPeer == 454);
                if (move)
                {
                    // Round trip before production: absolutely no habitat, pay, neighbor or coordinate differs.
                    var neighbors = legacy ? null : Neighbors(config);
                    culture.MoveWithCrust(Shift(config, 1), neighbors);
                    culture.MoveWithCrust(Shift(config, -1), neighbors);
                    // The old profile forgets the partner immediately. Both workshops can subsequently
                    // rediscover each other by paying a fresh dispatch on their still-connected coast.
                    Assert.Equal(legacy ? -1 : 454, payer.Industry.LastPacketPeer);
                }
                session.AdvanceTo(1_201_011_476);
                var links = culture.Settlements.Where(s => s.Industry.LastPacketPeer > s.Region)
                    .OrderBy(s => s.Region).ToList();
                foreach (var site in links)
                {
                    var peer = culture.SiteInRegion(site, site.Industry.LastPacketPeer)!;
                    Assert.True(Exchanged(site, peer));
                }
                return links.SelectMany(site => new[] { site.Region, site.Industry.LastPacketPeer }).ToArray();
            }
            int[] control = Receipts(false);
            Assert.Equal(new[] { 403, 404, 453, 454 }, control);
            Assert.Equal(control, Receipts(true));
            Assert.Equal(control, Receipts(true, legacy: true));
        }

        [Fact]
        public void AWorkingPairFollowsOneMovingEndpointAndForgetsASeparatedPartner()
        {
            var config = new PlanetConfig(1, bands: 3, sectors: 4);
            var neighbors = Neighbors(config);
            var culture = new PlanetsSocieties(neighbors.Length);
            var a = culture.Add(6, 6, 1, "Mammals");
            var b = culture.Add(5, 5, 1, "Mammals");
            foreach (var site in new[] { a, b })
            {
                site.Stock = .01;
                site.Industry.OpenSurvey(site, capability: 9, year: 1);
            }
            PlanetsIndustry.OperateDistrictLink(a.Industry, b.Industry);
            Assert.True(Exchanged(a, b));

            void Swap(int first, int second)
            {
                int[] destination = Enumerable.Range(0, neighbors.Length).ToArray();
                (destination[first], destination[second]) = (second, first);
                culture.MoveWithCrust(destination, neighbors);
            }
            Swap(6, 1); // Move from east to north of region 5. They still share an edge.
            Assert.Equal(5, a.Industry.LastPacketPeer);
            Assert.Equal(1, b.Industry.LastPacketPeer);
            Assert.True(Exchanged(a, b));
            Swap(1, 2); // The new parcels touch only diagonally.
            Assert.Equal(-1, a.Industry.LastPacketPeer);
            Assert.Equal(-1, b.Industry.LastPacketPeer);
            Assert.True(a.Industry.RegionalPort!.Contacts > 0 && b.Industry.RegionalPort!.Contacts > 0);
        }

        [Fact]
        public void MovingCitiesKeepTheirServiceWhileFloodingTheirOnlySupplierConsumesFiniteSpares()
        {
            var control = Market(Geography.Fixed);
            var shifted = Market(Geography.RigidShift);
            var flooded = Market(Geography.SupplierSeparated);
            Assert.Equal(control, shifted);
            Assert.All(control, r => Assert.True(r.Online));
            const int reserveShifts = 3;
            Assert.All(flooded.Take(reserveShifts), r => Assert.True(r.Online));
            Assert.All(flooded.Skip(reserveShifts), r => Assert.False(r.Online));
            Assert.Contains(control, r => r.Supplied > 0);
            Assert.All(flooded, r => Assert.Equal(0, r.Supplied));
            var firstMiss = flooded[reserveShifts];
            Assert.True(firstMiss.Contacts < firstMiss.ContactsPerDispatch);
            Assert.True(firstMiss.Generation >= .00030 && firstMiss.Technicians > .001);
        }

        private enum Geography { Fixed, RigidShift, SupplierSeparated }
        private sealed record MarketUpdate(bool Online, double Contacts, double Supplied, double ContactsPerDispatch,
            double Generation, double Technicians, double Mounted, double PaidPower);

        private static bool Exchanged(PlanetsSettlement a, PlanetsSettlement b) =>
            a.Industry.LastPacketPeer == b.Region && b.Industry.LastPacketPeer == a.Region &&
            a.Industry.PacketsSent == 1 && b.Industry.PacketsSent == 1 &&
            a.Industry.LastPacketValue == b.Industry.SentPacketValue && b.Industry.LastPacketValue == a.Industry.SentPacketValue &&
            a.Industry.RegionalPort!.PaidPower > 0 && b.Industry.RegionalPort!.PaidPower > 0;

        private static MarketUpdate[] Market(Geography mode)
        {
            const int seed = 20001;
            const long opening = 1_201_011_476;
            const int sendingRegion = 453, receivingRegion = 454, supplierRegion = 502, island = 550;
            var session = SolarFixture.Create(seed, PlanetsSession.OriginalModel);
            session.AdvanceTo(opening);
            var web = session.World.FoodWeb!;
            var culture = web.Societies!;
            var config = session.InitialConditions;
            int[][] neighbors = Neighbors(config);
            var a = culture.Settlements.Single(s => s.Region == sendingRegion && s.Industry.LastPacketPeer == receivingRegion);
            var b = culture.SiteInRegion(a, receivingRegion)!;
            Assert.Equal(supplierRegion, b.Industry.RegionalPort!.Supplier);
            var supplier = culture.SiteInRegion(b, supplierRegion)!;
            Assert.True(Exchanged(a, b));
            var market = new[] { a, b, supplier };
            var animal = web.TerrestrialAnimals.Single(p => p.SpeciesId == a.SpeciesId);

            // A three-parcel test coast using the three real workshops and their earned inventories.
            // The supplier sits on the end of the only land bridge. All other cells are ocean.
            var land = new bool[web.RegionCount];
            foreach (var site in market) land[site.Region] = true;
            var destination = mode == Geography.RigidShift ? Shift(config, 1) : Enumerable.Range(0, land.Length).ToArray();
            if (mode == Geography.SupplierSeparated)
                (destination[supplierRegion], destination[island]) = (island, supplierRegion); // Ocean enters the supplier's former cell.
            PlanetsSeaway.Transport(land, destination);
            culture.MoveWithCrust(destination, neighbors);
            bool Connected(PlanetsSettlement from, PlanetsSettlement to) =>
                land[from.Region] && land[to.Region] && Array.IndexOf(neighbors[from.Region], to.Region) >= 0;
            Assert.True(Connected(a, b));
            Assert.Equal(mode != Geography.SupplierSeparated, Connected(b, supplier));
            Assert.Equal(mode != Geography.SupplierSeparated, land[mode == Geography.RigidShift ? supplierRegion + 1 : supplierRegion]);

            // Repeat the opening's pay, population, apprentices, local ore and light in all three arms.
            // The subsystem being exercised is production, dispatch and terminal service; the food web
            // was used to earn the opening towns but is held still during this comparison.
            var updates = new List<MarketUpdate>();
            for (int tick = 1; tick <= 16; tick++)
            {
                bool standingRoute = Exchanged(a, b);
                foreach (var site in market)
                {
                    double ration = site.Stock * animal.Upkeep;
                    var crew = new PlanetsWorkshopCrew(animal.BodySize, animal.Manipulation, animal.Learning,
                        site.TrainedHelpers / site.Stock, site.WorkshopPupils, true, animal.SequenceCapacity);
                    site.Industry.Produce(site.PaidLabor / ration, site.PaidCargo / ration, site.MineralAccess,
                        site.EnergyAccess, site.Region, site.Stock, opening + tick * 1_000_000L, seed,
                        animal.SpeciesId, crew, site.EnergyAccess, materialGrade: site.MineralAccess);
                    site.Industry.OpenDistrict(site.Stock, Math.Min(1, site.EnergyAccess + site.Industry.SolarInputGain),
                        site.TrainedHelpers / site.Stock, site.WorkshopPupils, animal.Learning);
                }
                if (standingRoute) PlanetsIndustry.OperateDistrictLink(a.Industry, b.Industry);
                // Isolate the equipment contract from one-time orders on the wider market.
                foreach (var seller in market)
                    foreach (var buyer in market)
                        if (ReferenceEquals(buyer, seller) || Connected(seller, buyer))
                            PlanetsIndustry.SendReplacementOrder(seller.Industry, buyer.Industry);
                PlanetsIndustry.OperateDistrictLink(a.Industry, b.Industry);
                var port = b.Industry.RegionalPort!;
                updates.Add(new MarketUpdate(Exchanged(a, b), port.Contacts, port.SuppliedContacts,
                    .0002 * a.Stock / b.Stock, port.Generation, port.Technicians, port.Mounted, port.PaidPower));
            }
            return updates.ToArray();
        }
    }
}
