using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsSettlement
    {
        // A recovery shift cannot employ a town's retired public workshop crew.
        internal bool FarmCrewUnavailable(long year) =>
            KeepingFarms || (recovered && FarmLapse == null && LocalLevel < 3) ||
            (RenewalSurplus > 0 && FarmLapse is long due && year >= due);
    }

    public sealed partial class PlanetsFoodWeb
    {
        internal int[] DisasterNeighbors(int region) => neighbors[region];
        internal double DisasterTemperature(PlanetsHabitat habitat, int region) =>
            habitat.LocalTemperature(regionBand[region], region);

        internal void ApplyLocalDisaster(PlanetsDisasterReport report, long when, double strength)
        {
            year = when;
            bool drought = report.Kind == "megadrought", wave = report.Kind == "tsunami";
            var footprint = report.Footprint!;
            var sheltered = drought ? ShelteredResidents(footprint) : null;
            string reason = drought ? "Water shortages reduced food on land." :
                wave ? "Coastal flooding swept away local habitat and food." : "Volcanic deposits covered local habitat.";
            var causes = new string[RegionCount];
            Array.Fill(causes, reason);
            foreach (var body in ImpactPopulations())
            {
                var pop = body.Population;
                if (pop.RawOccupied == 0) continue;
                bool changed = false;
                Dictionary<int, HashSet<int>>? communities = null;
                sheltered?.TryGetValue(pop, out communities);
                foreach (var cell in footprint)
                {
                    int i = cell.Key;
                    double before = pop.Stock[i];
                    if (before <= 0) continue;
                    double retained = drought ? DetMath.Exp(-(body.Producer ? .12 : .035) * cell.Value * strength)
                        : 1 - (wave ? .55 : .4) * cell.Value;
                    if (communities != null && communities.TryGetValue(i, out var protectedIds))
                        ProtectResidents(pop, i, protectedIds, retained);
                    else pop.Stock[i] *= retained;
                    if (pop == Shore?.Plants.Population) RecordPlantLoss(i, before, pop.Stock[i], when, report.EndYear);
                    pop.LocalGrowth[i] = 0;
                    if (pop == Grazers && crevices != null)
                    {
                        crevices[i].MatureSheltered *= retained;
                        crevices[i].NewSheltered *= retained;
                    }
                    changed = true;
                }
                if (changed) Commit(pop, causes, body.Hunter != null, body.Animal, communities == null ? null : communities.ContainsKey);
            }
            UpdatePopulationCounts(shock: true);
            if (societies == null) return;
            societies.CurrentLevel = 0;
            for (int k = societies.Settlements.Count - 1; k >= 0; k--)
            {
                var site = societies.Settlements[k];
                if (!footprint.TryGetValue(site.Region, out double weight))
                {
                    societies.CurrentLevel = Math.Max(societies.CurrentLevel, site.CurrentLevel);
                    continue;
                }
                double retained = drought ? DetMath.Exp(-.12 * weight * strength) : 1 - (wave ? .70 : .40) * weight;
                site.HouseholdFood *= retained;
                site.Nursery *= retained; site.ReduceManagedHarvest(retained); site.Reserve *= retained;
                var pop = SettlementPopulation(site);
                if (sheltered != null && sheltered.TryGetValue(pop, out var communities) &&
                    communities.TryGetValue(site.Region, out var shelteredIds) && shelteredIds.Contains(site.SpeciesId))
                {
                    societies.CurrentLevel = Math.Max(societies.CurrentLevel, site.CurrentLevel);
                    continue;
                }
                double surviving = pop.Stock[site.Region];
                double share = site.Stock > 0 ? Math.Min(1, surviving / site.Stock) : 0;
                site.Stock = surviving; site.TrainedHelpers *= share; site.Apprentices *= share;
                if (!pop.IsEstablished(site.Region))
                {
                    societies.Report(when, site, 0, reason);
                    societies.Remove(k);
                    continue;
                }
                societies.CurrentLevel = Math.Max(societies.CurrentLevel, site.CurrentLevel);
            }
            societies.ResolveGridLosses(when);
        }

        internal int InterruptServices(PlanetsDisasterReport report)
        {
            if (societies == null) return 0;
            var affected = new HashSet<int>();
            societies.CurrentLevel = 0;
            report.Outages!.WatchLinks(societies);
            foreach (var site in societies.Settlements)
            {
                report.Outages.RecordLoss(site, report);
                if (report.Kind == "nuclear_war")
                {
                    site.HouseholdFood *= .5 + .25 * report.Setting;
                    site.Reserve *= .5 + .25 * report.Setting;
                    site.Nursery *= .5; site.ReduceManagedHarvest(.5);
                    site.Industry.InterruptForImpact();
                    site.LocalLevel = Math.Min(2, site.LocalLevel);
                    societies.Report(report.Year, site, Math.Min(site.CurrentLevel, site.LocalLevel),
                        "Wartime disruption interrupted supplies and civilian industry.");
                    affected.Add(site.Region);
                }
                else if (site.Industry.PowerGenerated > 0 || site.Industry.PowerConsumed > 0 || site.CurrentLevel >= 8 || site.Industry.GridRepairWork > 0)
                {
                    double latitude = Math.Abs((2.0 * (site.Region / Sectors) + 1) / (RegionCount / Sectors) - 1);
                    double damage = .05 * Math.Max(0, latitude - (.80 - .15 * report.Setting));
                    damage = site.Industry.SpendGridParts(damage);
                    site.Industry.TripStormGrid(site.CurrentLevel, damage, report.Year);
                    if (!site.FarmCrewUnavailable(report.Year))
                        societies.Report(report.Year, site, site.Industry.ObservedStormLevel(),
                            damage > 0 ? "Storm damage interrupted electrical service." :
                            "Grid protection restarted local power. Network terminals must reconnect.");
                    affected.Add(site.Region);
                }
                societies.CurrentLevel = Math.Max(societies.CurrentLevel, site.CurrentLevel);
            }
            societies.ResolveGridLosses(report.Year);
            report.Outages.ObserveLinks(this, report.Year);
            return affected.Count;
        }

        internal void OperateCivilianPower(PlanetsOutageHistory outages, double light, long year)
        {
            if (societies == null) return;
            foreach (var site in societies.Settlements)
            {
                var outage = outages.OriginalSite(site);
                if (outage != null)
                    site.Industry.OperateCivilianPower(site, outage.PowerBefore, light, RegionInhabitants(site) > 0, year);
            }
        }

        /// <summary>Current measured service at the original settlement, or null after follow-up ends.</summary>
        public bool? CurrentOutagePower(PlanetsStormSettlement outage)
        {
            var site = outage.OriginalSettlement;
            if (site == null) return null;
            return site.Region == outage.Region && ReferenceEquals(site, societies?.At(site.Slot)) &&
                site.Industry.PowerConsumed > 0 && RegionInhabitants(site) > 0;
        }

        internal void RecoverCivilianServices(PlanetsOutageHistory outages, double light, long year)
        {
            if (societies == null) return;
            foreach (var site in societies.Settlements)
                if (outages.OriginalSite(site) != null) site.Industry.ClearCivilianNetworkShift(year);
            OperateCivilianPower(outages, light, year);
            var demand = new Dictionary<PlanetsSettlement, double>();
            var shift = new PlanetsContactShift();
            var crews = new List<PlanetsIndustry.CivilianPortShift>();
            try
            {
                foreach (var site in societies.Settlements)
                {
                    var original = outages.OriginalSite(site);
                    if (original == null || site.Industry.PowerConsumed <= 0 || site.Industry.RegionalPort == null) continue;
                    var peer = societies.SiteInRegion(site, original.PreviousPeer);
                    double next = peer != null && outages.OriginalSite(peer)?.PreviousPeer == site.Region
                        ? .00020 * peer.Industry.Population / site.Industry.Population : 0;
                    demand.Add(site, next);
                    crews.Add(new PlanetsIndustry.CivilianPortShift(site));
                }

                var pairs = new List<(PlanetsSettlement First, PlanetsSettlement Second)>();
                var reservations = new List<PlanetsIndustry.CivilianTerminalReserve>();
                var funded = new List<PlanetsSettlement>();
                try
                {
                    foreach (var site in societies.Settlements)
                    {
                        var outage = outages.OriginalSite(site);
                        if (outage == null || outage.PreviousPeer <= site.Region || !demand.ContainsKey(site)) continue;
                        var peer = societies.SiteInRegion(site, outage.PreviousPeer);
                        if (peer == null || !demand.ContainsKey(peer) || outages.OriginalSite(peer)?.PreviousPeer != site.Region) continue;
                        pairs.Add((site, peer));
                        int before = reservations.Count;
                        PlanetsIndustry.ReserveDistrictTerminals(site.Industry, peer.Industry, light, reservations);
                        if (reservations.Count > before)
                        {
                            funded.Add(site);
                            funded.Add(peer);
                        }
                    }

                    foreach (var site in societies.Settlements)
                        if (demand.TryGetValue(site, out double next))
                            site.Industry.MakeCivilianContacts(Math.Max(.002, 2 * next), light);
                    TradeCivilianContacts(demand, shift);
                    foreach (var site in funded)
                        SeekRemoteContacts(societies, site, demand[site], year, demand, shift);
                    shift.MeasureStock(demand);
                }
                finally
                {
                    foreach (var reservation in reservations) reservation.Dispose();
                }

                foreach (var pair in pairs)
                    PlanetsIndustry.TryRestoreDistrictLink(pair.First, pair.Second, light);
                outages.ObserveLinks(this, year, shift);
                if (societies.Settlements.Count > 0 && outages.TracksStormRepairs)
                {
                    societies.CurrentLevel = 0;
                    foreach (var site in societies.Settlements)
                    {
                        if (site.Industry.GridRepairWork > 0 && outages.OriginalSite(site) != null &&
                            !site.FarmCrewUnavailable(year) && RegionInhabitants(site) > 0 &&
                            societies.HasSatelliteService(site.CivilizationId))
                        {
                            // Only after paying for local services. A repair completed now
                            // can restart at the next annual power check.
                            foreach (var (source, distance) in OrbitalSources(societies, site, 1, false))
                            {
                                if (demand.ContainsKey(source) && source.Industry.SendGridCrew(site.Industry, distance))
                                {
                                    societies.RecordSatelliteUse(year, "repair", source, site);
                                    break;
                                }
                            }
                        }
                        if (site.Industry.TracksStormLevel && !site.FarmCrewUnavailable(year))
                            societies.Report(year, site, site.Industry.ObservedStormLevel(),
                                "Crews checked local electricity and exchanged messages where both terminals worked.");
                        societies.CurrentLevel = Math.Max(societies.CurrentLevel, site.CurrentLevel);
                    }
                }
            }
            finally
            {
                foreach (var crew in crews) crew.Dispose();
            }
        }

        internal void TradeCivilianContacts(Dictionary<PlanetsSettlement, double> demand, PlanetsContactShift? shift = null)
        {
            if (societies == null) return;
            var farther = new List<int>();
            // Distant imports can leave a neighbor with new surplus for one last local order.
            ReadOnlySpan<int> distances = stackalloc int[] { 1, 2, 1 };
            foreach (int distance in distances)
            {
                foreach (var buyer in societies.Settlements)
                {
                    if (!demand.TryGetValue(buyer, out double next) ||
                        PlanetsIndustry.CoversOrder(buyer.Industry.RegionalPort!.Contacts, next)) continue;
                    var adjacent = neighbors[buyer.Region];
                    IReadOnlyList<int> sellers = adjacent;
                    if (distance == 2)
                    {
                        farther.Clear();
                        foreach (int middle in adjacent)
                        {
                            var connection = societies.SiteInRegion(buyer, middle);
                            if (connection == null || !demand.ContainsKey(connection)) continue;
                            foreach (int region in neighbors[middle])
                                if (region != buyer.Region && Array.IndexOf(adjacent, region) < 0 && !farther.Contains(region))
                                    farther.Add(region);
                        }
                        farther.Sort();
                        sellers = farther;
                    }
                    for (int i = 0; i < sellers.Count; i++)
                    {
                        var seller = societies.SiteInRegion(buyer, sellers[i]);
                        if (seller == null || !demand.TryGetValue(seller, out double keep)) continue;
                        double received = PlanetsIndustry.ShipCivilianContacts(seller.Industry, buyer.Industry, keep, 2 * next, distance);
                        if (received > 0) shift?.RecordDelivery(buyer, seller.Region, received / next);
                        if (PlanetsIndustry.CoversOrder(buyer.Industry.RegionalPort.Contacts, 2 * next)) break;
                    }
                }
            }
        }

    }

    public sealed partial class PlanetsIndustry
    {
        internal double GridRepairWork { get; private set; }
        private long lastGridRepairYear = -1;
        private int stormLevel = -1, stormIndustryLevel;
        internal bool TracksStormLevel => stormLevel >= 0;

        internal void TripStormGrid(int siteLevel, double damage, long when)
        {
            stormLevel = Math.Max(stormLevel, siteLevel);
            stormIndustryLevel = Math.Max(stormIndustryLevel, Level);
            GridRepairWork += damage;
            lastGridRepairYear = when;
            int readings = ElectronicReadings, operations = ComputerOperations;
            ClearCivilianNetworkShift(when);
            if (GridRepairWork > 0)
            {
                PowerGenerated = PowerConsumed = electricity = 0;
            }
            else
            {
                ElectronicReadings = readings;
                ComputerOperations = operations;
            }
            ObservedStormLevel();
        }

        internal int ObservedStormLevel()
        {
            int observed = PowerConsumed <= 0 ? 7 :
                ComputerOperations > 0 && PacketsReceived > 0 && PacketsSent > 0 ? 9 : 8;
            Level = Math.Min(stormIndustryLevel, observed);
            return Math.Min(stormLevel, observed);
        }

        // Crews have one repair shift each year and must leave household rations intact.
        private void RepairStormGrid(PlanetsSettlement site, long year)
        {
            if (GridRepairWork <= 0 || year <= lastGridRepairYear || site.Stock <= 0) return;
            lastGridRepairYear = year;
            double work = Math.Min(GridRepairWork, Math.Min(.005, .25 * Math.Max(0, site.TrainedHelpers / site.Stock)));
            work = Math.Min(work, 4 * Math.Max(0, site.HouseholdFood - PlanetsFoodWeb.RationFloor));
            work = Math.Min(work, 4 * Math.Max(0, ore));
            GridRepairWork -= work;
            if (GridRepairWork <= 1e-12) GridRepairWork = 0;
            site.HouseholdFood -= .25 * work;
            ore -= .25 * work;
        }

        // A working district can dispatch one outside shift per damaged grid.
        // Bill the traveling crew, parts and haul in the donor's population units.
        internal bool SendGridCrew(PlanetsIndustry target, int distance)
        {
            if (PowerConsumed <= 0 || PacketsReceived <= 0 || Population <= 0 || target.Population <= 0) return false;
            double scale = target.Population / Population;
            double work = Math.Min(.005, target.GridRepairWork) * scale;
            work = Math.Min(work, Math.Min(AvailableFittingLabor, 4 * AvailableShopOre));
            work = Math.Min(work, freight / distance);
            if (work <= 0 || !PayDesignWork(work, .25 * work)) return false;
            freight = Math.Max(0, freight - distance * work);
            target.GridRepairWork -= work / scale;
            if (target.GridRepairWork <= 1e-12) target.GridRepairWork = 0;
            return true;
        }

        // Operating a small local load uses the surviving plant and an annual paid crew.
        // A working terminal needs a second paid crew and an operating partner.
        internal void OperateCivilianPower(PlanetsSettlement site, double previousLoad, double light, bool inhabited, long year = -1)
        {
            PowerGenerated = PowerConsumed = 0;
            if (site.FarmCrewUnavailable(year)) return;
            if (inhabited) RepairStormGrid(site, year);
            if (GridRepairWork > 0) return;
            double capacity = CivilianGeneratorCapacity(light);
            double load = Math.Min(.00014, Math.Min(previousLoad, capacity));
            double work = 2 * load, meals = .25 * work, metal = .25 * load;
            if (!inhabited || load <= 0 || site.Stock <= 0 || site.TrainedHelpers < work * site.Stock ||
                site.HouseholdFood < PlanetsFoodWeb.RationFloor + meals || ore < metal) return;
            site.HouseholdFood -= meals;
            ore -= metal;
            PowerGenerated = PowerConsumed = load;
        }

        internal void ClearCivilianNetworkShift(long year)
        {
            ClearServiceBudget();
            messageShiftYear = year;
            ElectronicReadings = ComputerOperations = PacketsReceived = PacketsSent = 0;
            LastPacketPeer = -1;
            LastPacketValue = SentPacketValue = 0;
            if (RegionalPort is { } port)
            {
                port.ClearContactReceipts();
                port.PaidPower = port.FittingTime = port.Freight = 0;
                port.Shipped = port.Received = port.Repaired = 0;
            }
        }

        private double CivilianGeneratorCapacity(double light) => .10 * (generator + (RegionalPort?.Mounted ?? 0)) * light;

        internal void MakeCivilianContacts(double target, double light)
        {
            var port = RegionalPort;
            if (port == null || port.LessonFrom < 0 || port.Technicians <= 0 || PowerConsumed <= 0 || sitePopulation <= 0) return;
            // Mill the structural blank with the ordinary mill's ore yield, then cut the
            // conductive face. Spare boards and contacts each contain .15 conductor per unit.
            const double orePerPart = 1.05 / .78, workPerPart = orePerPart + .55, powerPerPart = .32 * orePerPart + .28;
            double conductor = (metalworking?.ConductorMass ?? 0) / (.15 * sitePopulation);
            double spareBoards = Math.Max(0, circuits - .00035);
            double headroom = CivilianGeneratorCapacity(light) - PowerConsumed - DistrictTerminalPower;
            double parts = Math.Min(target - port.Contacts, .01 * Math.Min(machine, instrument));
            parts = Math.Min(parts, Math.Min(conductor + spareBoards, port.Technicians / .55));
            parts = Math.Min(parts, Math.Min(AvailableFittingLabor / workPerPart, AvailableShopOre / orePerPart));
            parts = Math.Min(parts, headroom / powerPerPart);
            if (parts <= 0 || !PayDesignWork(workPerPart * parts, orePerPart * parts)) return;
            double fromMetal = Math.Min(parts, conductor);
            if (metalworking != null)
                metalworking.ConductorMass = Math.Max(0, metalworking.ConductorMass - .15 * fromMetal * sitePopulation);
            circuits -= parts - fromMetal;
            port.Contacts += parts;
            port.ContactsMade += parts;
            PowerGenerated += powerPerPart * parts;
            PowerConsumed += powerPerPart * parts;
        }

        // Physical orders use cargo and workers at both ends even if neither terminal can transmit.
        internal static double ShipCivilianContacts(PlanetsIndustry seller, PlanetsIndustry buyer, double keep, double target, int distance = 1)
        {
            var source = seller.RegionalPort;
            var dest = buyer.RegionalPort;
            if (source == null || dest == null || ReferenceEquals(seller, buyer) ||
                seller.PowerConsumed <= 0 || buyer.PowerConsumed <= 0 || CoversOrder(keep, source.Contacts)) return 0;
            double freightPerUnit = 2 * distance; // The parts shipment and its return payment travel the same route.
            double mass = Math.Min((source.Contacts - keep) * seller.sitePopulation,
                (target - dest.Contacts) * buyer.sitePopulation);
            mass = Math.Min(mass, Math.Min(seller.freight / freightPerUnit, seller.AvailableFittingLabor) * seller.sitePopulation);
            mass = Math.Min(mass, Math.Min(buyer.freight / freightPerUnit, Math.Min(buyer.AvailableFittingLabor, buyer.AvailableShopOre)) * buyer.sitePopulation);
            if (mass <= 0) return 0;
            double sent = mass / seller.sitePopulation, received = mass / buyer.sitePopulation;
            if (sent > seller.AvailableFittingLabor || received > buyer.AvailableFittingLabor || received > buyer.AvailableShopOre) return 0;
            seller.PayDesignWork(sent, 0);
            buyer.PayDesignWork(received, received);
            seller.freight -= freightPerUnit * sent;
            buyer.freight -= freightPerUnit * received;
            seller.ore += sent;
            source.Contacts -= sent;
            source.ContactsExported += sent;
            dest.Contacts += received;
            dest.SuppliedContacts += received;
            return received;
        }

        private bool CanPowerCivilianTerminal(double light) => PowerConsumed > 0 && RegionalPort != null &&
            CivilianGeneratorCapacity(light) >= PowerConsumed + DistrictTerminalPower;

        internal static void TryRestoreDistrictLink(PlanetsSettlement a, PlanetsSettlement b, double light)
        {
            if (a.Industry.CanPowerCivilianTerminal(light) && b.Industry.CanPowerCivilianTerminal(light))
                OperateDistrictLink(a.Industry, b.Industry);
        }

        private double TerminalCrew(double delivery) => TerminalHandling(delivery) +
            1.5 * (SleevePerUnit * PortSealsDue(RegionalPort!, DistrictTerminalPower));

        internal static void ReserveDistrictTerminals(PlanetsIndustry a, PlanetsIndustry b, double light,
            List<CivilianTerminalReserve> reservations)
        {
            if (a.sitePopulation <= 0 || b.sitePopulation <= 0 || a.PacketsReceived != 0 || b.PacketsReceived != 0 ||
                !a.CanPowerCivilianTerminal(light) || !b.CanPowerCivilianTerminal(light)) return;
            double sendA = .00020 * b.sitePopulation / a.sitePopulation;
            double sendB = .00020 * a.sitePopulation / b.sitePopulation;
            if (!a.CanServeDistrict(a.RegionalPort!, sendA, false) ||
                !b.CanServeDistrict(b.RegionalPort!, sendB, false)) return;
            double crewA = a.TerminalCrew(sendA), crewB = b.TerminalCrew(sendB);
            if (a.AvailableFittingLabor < crewA || b.AvailableFittingLabor < crewB) return;
            reservations.Add(new CivilianTerminalReserve(a, crewA, TerminalFreight(sendA)));
            reservations.Add(new CivilianTerminalReserve(b, crewB, TerminalFreight(sendB)));
        }

        // A hold limits contact orders. Only the later exchange is allowed to spend it.
        internal readonly struct CivilianTerminalReserve : IDisposable
        {
            private readonly PlanetsIndustry shop;
            private readonly double openingFood, openingLabor, openingFreight, crew, cargo;

            internal CivilianTerminalReserve(PlanetsIndustry shop, double crew, double cargo)
            {
                this.shop = shop;
                this.crew = crew;
                this.cargo = cargo;
                openingFood = shop.food; openingLabor = shop.labor; openingFreight = shop.freight;
                shop.food -= .25 * crew;
                shop.labor -= crew;
                shop.freight -= cargo;
            }

            public void Dispose()
            {
                // Restore an untouched budget exactly, even at the operating threshold.
                static double Release(double remaining, double opening, double held) =>
                    remaining == opening - held ? opening : remaining + held;
                shop.food = Release(shop.food, openingFood, .25 * crew);
                shop.labor = Release(shop.labor, openingLabor, crew);
                shop.freight = Release(shop.freight, openingFreight, cargo);
            }
        }

        // One household and carrier shift pays for all production, sales, purchases and
        // terminal use at a site. Its local food reserve remains available to households.
        internal readonly struct CivilianPortShift : IDisposable
        {
            private readonly PlanetsSettlement site;
            private readonly double storedFood, reservedFood, storedLabor, storedFreight, meals, crew;
            internal CivilianPortShift(PlanetsSettlement site)
            {
                this.site = site;
                var shop = site.Industry;
                storedFood = shop.food; reservedFood = shop.foodForSale;
                storedLabor = shop.labor; storedFreight = shop.freight;
                meals = Math.Max(0, site.HouseholdFood - PlanetsFoodWeb.RationFloor);
                crew = Math.Min(2 * meals, .5 * Math.Max(0, site.TrainedHelpers / site.Stock - 2 * shop.PowerConsumed));
                shop.food = meals; shop.foodForSale = 0;
                shop.freight = crew;
                shop.labor = Math.Min(crew, shop.RegionalPort!.Technicians);
            }
            public void Dispose()
            {
                var shop = site.Industry;
                site.HouseholdFood -= (meals - shop.food) + .25 * (crew - shop.freight);
                shop.food = storedFood; shop.foodForSale = reservedFood;
                shop.labor = storedLabor; shop.freight = storedFreight;
            }
        }

    }
}
