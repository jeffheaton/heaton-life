using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsEcology
    {
        private void MaintainNetworks(long through, bool workshop = false)
        {
            if (PlanetsIndustry.MaintainNetworks(FoodWeb, through, workshop) is long lost)
                ObserveDigitalNetwork(lost, refreshSpaceflight: false);
            FoodWeb?.Societies?.AgeSatellites(through);
        }
    }

    public sealed partial class PlanetsSocieties
    {
        internal readonly ServiceIndex Service = new();

        // The workshop clock usually advances a single community. Keep the global
        // review in the same site order, skipping blocks without a terminal or a
        // pending farm event. The index contains no references back to the world.
        internal sealed partial class ServiceIndex
        {
            internal uint[] Terminals = Array.Empty<uint>();
            internal long[] Earliest = Array.Empty<long>();
            private readonly int[] levels = new int[11];

            // A proof applies only to unchanged links between consecutive workshop
            // dates. No validity survives a roster change, service event or other turn.
            internal long Revision { get; private set; } = 1;
            internal void Invalidate() => Revision++;

            internal void Register(PlanetsSettlement site, int index)
            {
                Invalidate();
                int block = index / 32;
                if (block >= Terminals.Length)
                {
                    Array.Resize(ref Terminals, 2 * (block + 1));
                    Array.Resize(ref Earliest, Terminals.Length);
                }
                site.Industry.Services = this;
                site.Industry.ServiceIndex = index;
                ChangeLevel(site, 0);
            }

            internal void Remove(PlanetsSettlement site)
            {
                Invalidate();
                int index = site.Industry.ServiceIndex;
                Terminals[index / 32] &= ~(1u << (index % 32));
                if (site.CurrentLevel > 0) levels[site.CurrentLevel]--;
                site.Industry.Services = null;
            }

            internal void ChangeLevel(PlanetsSettlement site, int previous)
            {
                if (previous > 0) levels[previous]--;
                if (site.CurrentLevel > 0) levels[site.CurrentLevel]++;
                if (site.CurrentLevel >= 9 || site.Industry.PacketsReceived != 0)
                    MarkTerminal(site.Industry.ServiceIndex);
                CheckFarm(site);
            }

            internal int HighestLevel()
            {
                for (int level = levels.Length - 1; level > 0; level--)
                    if (levels[level] != 0) return level;
                return 0;
            }

            internal void MarkTerminal(int index) => Terminals[index / 32] |= 1u << (index % 32);

            // A canceled or postponed appointment can leave an early lower bound.
            // Refresh the block on that date. Never let an earlier appointment slip.
            internal void CheckFarm(PlanetsSettlement site)
            {
                int block = site.Industry.ServiceIndex / 32;
                if (site.NextPlanting is long trial && trial < Earliest[block]) Earliest[block] = trial;
                if (site.CurrentLevel >= 3 && site.FarmLapse is long due && due < Earliest[block]) Earliest[block] = due;
            }
        }

        internal readonly List<(long year, int order, PlanetsSettlement site, PlanetsIndustry.ServiceEvent action)>
            ServiceEvents = new();
    }

    /// <summary>Paid interval operation under spec/planets.md, Service between workshop dates.</summary>
    public sealed partial class PlanetsIndustry
    {
        internal PlanetsSocieties.ServiceIndex? Services;
        internal int ServiceIndex;
        private ServiceBudget? serviceBudget;
        // During a series of workshop reviews, the same two untouched terminals
        // can repeat a fully validated shift up to the earlier service deadline.
        // The lower region updates both ends, exactly as in the full check.
        private long verifiedRevision, verifiedThrough;
        private int verifiedPeer;

        internal void InvalidateShift() => verifiedRevision = 0;

        private void ClearServiceBudget()
        {
            InvalidateShift();
            serviceBudget = null;
        }

        // Opening balances stay fixed between actual shifts. Splitting a time step
        // cannot round up a spare part or renew a previously exhausted allowance.
        private sealed partial class ServiceBudget
        {
            private const double Replacement = .00020 / 25;
            private const double Ore = 1.05 / .78, Work = Ore + .55, Power = .32 * Ore + .28;
            private readonly double boards;
            private const double Recovered = .5 * Replacement;
            private readonly double openingGridParts;
            private readonly bool recycles;
            private double FittingTime => recycles ? handling + 2 * Recovered : handling;
            private double TerminalLoad => recycles ? DistrictTerminalPower + .5 * Recovered : DistrictTerminalPower;
            private readonly long start;
            private readonly double delivery, haul, handling, work, meals, metal, insulation;
            private readonly double contacts, pantry, stock, supply, installed, fitted;
            private readonly long years;
            private readonly double deficit;
            private readonly bool mill;
            internal readonly double Shipment;
            // Repeat shifts often report identical stores. Only reuse the encoding.
            // Staffing, payment and delivery still happen on every shift.
            private double packetFood, packetOre;
            private int packet, packetRegion;

            // A fully funded shift can exactly replace what it spends. Keep its
            // proven service horizon only while both ends reproduce that shift.
            // A change invalidates the projection, never the opening balances.
            private long paidThrough;
            private double population, helpers, harvest, mineral, surplus, generation, technicians;
            private double students, consumed;
            private int peer;

            internal void RememberShift(PlanetsSettlement site, long limit)
            {
                if (deficit != 0 || insulation != 0) return;
                var shop = site.Industry;
                var port = shop.RegionalPort!;
                paidThrough = limit;
                population = site.Stock;
                helpers = site.TrainedHelpers;
                harvest = site.ManagedHarvest;
                mineral = site.MineralAccess;
                surplus = site.AvailableNetworkSurplus;
                generation = port.Generation;
                technicians = port.Technicians;
                students = port.Students;
                consumed = shop.PowerConsumed;
                peer = shop.LastPacketPeer;
            }

            internal long RepeatLimit(PlanetsSettlement site) =>
                site.RenewalSurplus > 0 && site.FarmLapse is long due
                    ? Math.Min(paidThrough, due - 1) : paidThrough;

            internal bool Repeats(PlanetsSettlement site, long through, ServiceBudget partner)
            {
                if (through > paidThrough || paidThrough == 0) return false;
                var shop = site.Industry;
                var port = shop.RegionalPort!;
                return site.Stock == population && site.LocalLevel >= 3 && site.TrainedHelpers == helpers &&
                    site.ManagedHarvest == harvest && site.MineralAccess == mineral &&
                    site.AvailableNetworkSurplus == surplus && shop.GridRepairWork <= 0 &&
                    shop.region == packetRegion && shop.LastPacketPeer == peer &&
                    shop.food == packetFood && shop.ore == packetOre && shop.circuits == boards &&
                    shop.SentPacketValue == packet && shop.LastPacketValue == partner.packet &&
                    port.Contacts == contacts && port.Installed && port.Generation == generation &&
                    port.Technicians == technicians && port.Students == students &&
                    port.Received == partner.Shipment && port.Shipped == Shipment && port.Operating &&
                    port.SuppliedContacts == 0 && port.ContactsExported == 0 && port.RepairPeer == peer &&
                    port.PaidPower == TerminalLoad && port.FittingTime == FittingTime &&
                    shop.PowerGenerated == generation && shop.PowerConsumed == consumed &&
                    (site.RenewalSurplus <= 0 || site.FarmLapse is not long due || through < due);
            }

            internal ServiceBudget(PlanetsSettlement site, PlanetsSettlement other, long first)
            {
                var shop = site.Industry;
                var port = shop.RegionalPort;
                start = first;
                if (port == null || !port.Operating || !port.Installed || port.Generation < DistrictTerminalPower ||
                    shop.sitePopulation <= 0 || other.Industry.sitePopulation <= 0) return;
                Shipment = Replacement * other.Industry.sitePopulation;
                delivery = Shipment / shop.sitePopulation;
                haul = TerminalFreight(delivery);
                handling = TerminalHandling(delivery);
                double sleeve = shop.SleevePerUnit * PortSealsDue(port, DistrictTerminalPower);
                // Replace retiring fitters, staff the generator, and haul the load.
                work = handling + handling / 25 + 2 * (haul + DistrictTerminalPower) + 1.5 * sleeve;
                meals = .25 * work;
                metal = .25 * DistrictTerminalPower;
                contacts = port.Contacts;
                pantry = shop.food;
                stock = shop.ore;
                insulation = sleeve * shop.sitePopulation;
                if (insulation > 0)
                {
                    if (shop.metalworking == null) return;
                    supply = shop.metalworking.InsulatorMass;
                    installed = shop.electricalMaterials?.InsulationMass ?? 0;
                    fitted = shop.electricalMaterials?.InsulationWork ?? 0;
                }
                boards = shop.circuits;
                mill = CanCut(shop, delivery);
                // Both the initial stock and the total including paid replacement work must cover the interval.
                double spare = mill ? Math.Max(0, boards - .00035) : 0;
                double freeFood = pantry - shop.foodForSale, freeOre = stock - shop.oreForSale;
                double funded = Math.Min((contacts + spare) / delivery,
                    Math.Min((freeFood + contacts * (.25 * Work)) / (meals + delivery * (.25 * Work)),
                        (freeOre + contacts * Ore) / (metal + delivery * Ore)));
                deficit = Unfunded(site);
                openingGridParts = shop.GridParts;
                recycles = CanRecycle(site);
                double yearsFromStores = Math.Max(0, Math.Min(funded, Math.Min(freeFood / meals, freeOre / metal)));
                double limit = deficit > 0 ? yearsFromStores / deficit : double.PositiveInfinity;
                if (insulation > 0) limit = Math.Min(limit, supply / insulation);
                years = limit < long.MaxValue - start ? (long)limit : long.MaxValue - start;
            }

            private static bool CanCut(PlanetsIndustry shop, double amount)
            {
                var port = shop.RegionalPort;
                return port != null && amount <= .01 * Math.Min(shop.machine, shop.instrument) &&
                    amount * Power <= port.Generation - DistrictTerminalPower && amount * .55 <= port.Technicians;
            }

            private double Unfunded(PlanetsSettlement site)
            {
                double cut = delivery + .00035 / 25;
                double income = site.AvailableNetworkSurplus;
                if (site.MineralAccess <= 0 || income <= 0 || !CanCut(site.Industry, cut))
                    return 1;
                double extraction = (metal + cut * Ore) / (.24 * site.MineralAccess);
                double crew = work + cut * Work + extraction;
                if (site.TrainedHelpers < crew * site.Stock || site.ManagedHarvest < .25 * crew * site.Stock)
                    return 1;
                return 1 - Math.Min(1, Math.Min(.23 * income / (.25 * crew), .38 * income / crew));
            }

            // Surplus after this year's ordinary replacement, generation, cutting
            // and mining pays for rotating the reserve, even once its bins are full.
            private bool CanRecycle(PlanetsSettlement site)
            {
                if (deficit != 0 || site.MineralAccess <= 0 || site.CurrentLevel < 9) return false;
                var port = site.Industry.RegionalPort!;
                double cut = delivery + .00035 / 25;
                if (!port.Operating || !port.Installed || site.Industry.sitePopulation <= 0 ||
                    port.Students <= 0 || port.Generation < 2 * DistrictTerminalPower ||
                    port.Technicians < handling + cut * .55 + 2 * Recovered ||
                    cut * Power + .5 * Recovered > port.Generation - DistrictTerminalPower) return false;
                double extraction = (metal + cut * Ore) / (.24 * site.MineralAccess);
                double crew = work + cut * Work + extraction + 2 * Recovered;
                double income = site.AvailableNetworkSurplus;
                return site.TrainedHelpers >= crew * site.Stock && site.ManagedHarvest >= .25 * crew * site.Stock &&
                    .38 * income >= crew && .23 * income >= .25 * crew;
            }

            // Project from opening mass, never the rounded result of a previous
            // observation. A paid recurring shift replaces 1/25 of a contact set.
            internal long Recover(PlanetsIndustry shop, long last, long end)
            {
                if (!recycles) return 0;
                double target = .001 * shop.sitePopulation;
                if (CoversOrder(shop.GridParts, target)) return 0;
                double Mass(long years) => openingGridParts + years * Recovered * shop.sitePopulation;
                shop.GridParts = Math.Min(target, Mass(end - start));
                if (!CoversOrder(shop.GridParts, target)) return 0;
                shop.GridParts = target;
                long elapsed = Math.Max(last + 1 - start,
                    (long)((target - openingGridParts) / (Recovered * shop.sitePopulation)));
                while (elapsed > last + 1 - start && CoversOrder(Mass(elapsed - 1), target)) elapsed--;
                while (elapsed < end - start && !CoversOrder(Mass(elapsed), target)) elapsed++;
                return start + Math.Min(elapsed, end - start);
            }

            internal bool Unchanged(PlanetsSettlement site, long last)
            {
                var shop = site.Industry;
                if (mill != CanCut(shop, delivery) || deficit != Unfunded(site) ||
                    recycles != CanRecycle(site)) return false;
                double elapsed = (last - start) * deficit;
                double made = Math.Max(0, elapsed * delivery - contacts);
                return shop.food == Math.Max(0, pantry - elapsed * meals - .25 * Work * made) &&
                    shop.ore == Math.Max(0, stock - elapsed * metal - Ore * made) &&
                    shop.circuits == boards - made && shop.RegionalPort != null &&
                    shop.RegionalPort.Contacts == Math.Max(0, contacts - elapsed * delivery) &&
                    (insulation == 0 || shop.metalworking?.InsulatorMass == Math.Max(0, supply - (last - start) * insulation));
            }

            internal long Through(PlanetsSettlement site, long last)
            {
                var shop = site.Industry;
                var port = shop.RegionalPort;
                if (years == 0 || site.Stock <= 0 || site.LocalLevel < 3 || shop.GridRepairWork > 0 ||
                    port == null || !port.Installed || port.Generation < DistrictTerminalPower ||
                    port.Technicians < handling || port.Students < handling / 25 ||
                    site.TrainedHelpers < work * site.Stock || site.ManagedHarvest < meals * site.Stock)
                    return last;
                if (site.TrainedHelpers < (work + Work * delivery) * site.Stock ||
                    site.ManagedHarvest < (meals + .25 * Work * delivery) * site.Stock)
                    return Math.Max(last, start + Math.Min(years, (int)(contacts / delivery)));
                return start + years;
            }

            internal void Operate(PlanetsSettlement site, long year, double received)
            {
                var shop = site.Industry;
                var port = shop.RegionalPort!;
                double elapsed = (year - start) * deficit;
                double made = Math.Max(0, elapsed * delivery - contacts);
                shop.food = Math.Max(0, pantry - elapsed * meals - .25 * Work * made);
                shop.ore = Math.Max(0, stock - elapsed * metal - Ore * made);
                shop.circuits = boards - made;
                port.Contacts = Math.Max(0, contacts - elapsed * delivery);
                if (insulation > 0)
                {
                    var ledger = shop.electricalMaterials ??= new PlanetsElectricalLedger();
                    double used = (year - start) * insulation;
                    shop.metalworking!.InsulatorMass = Math.Max(0, supply - used);
                    ledger.InsulationMass = installed + used;
                    ledger.InsulationWork = fitted + 1.5 * used;
                }
                port.ClearContactReceipts();
                double renewed = 1 - deficit;
                port.ContactsMade = renewed * delivery + Math.Min(deficit * delivery, made);
                port.Shipped = Shipment;
                port.Received = received;
                port.Repaired = received / shop.sitePopulation;
                port.Freight = haul;
                port.FittingTime = FittingTime;
                shop.PowerGenerated = port.Generation;
                port.PaidPower = TerminalLoad;
                shop.PowerConsumed = port.PaidPower + Power * (port.ContactsMade + renewed * (.00035 / 25));
                shop.messageShiftYear = year;
                shop.ElectronicReadings = 1;
                shop.ComputerOperations = 3;
                if (packet != 0 && packetRegion == shop.region &&
                    packetFood == shop.food && packetOre == shop.ore)
                    shop.SentPacketValue = packet;
                else
                {
                    shop.SendInventory();
                    packetFood = shop.food;
                    packetOre = shop.ore;
                    packet = shop.SentPacketValue;
                    packetRegion = shop.region;
                }
            }
        }

        private ServiceBudget Budget(PlanetsSettlement site, PlanetsSettlement other, long last) =>
            serviceBudget != null && serviceBudget.Unchanged(site, last) ? serviceBudget : new ServiceBudget(site, other, last);

        internal enum ServiceEvent { Terminal, Crew, Planting, ReadyPair }

        internal static long? MaintainNetworks(PlanetsFoodWeb? web, long through, bool workshop = false)
        {
            var culture = web?.Societies;
            if (culture == null || culture.PeakLevel < 3) return null;
            var missed = culture.ServiceEvents;
            var service = culture.Service;
            if (!workshop) service.Invalidate();
            long revision = service.Revision;
            long lastOutage = -1;
            void Schedule(long at, PlanetsSettlement site, ServiceEvent action = ServiceEvent.Terminal)
            {
                missed.Add((at, missed.Count, site, action));
                if (action == ServiceEvent.Terminal) lastOutage = Math.Max(lastOutage, at);
            }
            void Recycle(PlanetsSettlement first, PlanetsSettlement second, long last, long end)
            {
                var one = first.Industry;
                var two = second.Industry;
                long a = one.serviceBudget!.Recover(one, last, end);
                long b = two.serviceBudget!.Recover(two, last, end);
                if ((a != 0 || b != 0) && first.CivilizationId == second.CivilizationId &&
                    first.CurrentLevel >= 9 && second.CurrentLevel >= 9 && !first.PlanetaryLinkReady &&
                    first.PlanetaryReadiness == 1 && second.PlanetaryReadiness == 1)
                    Schedule(Math.Max(a, b), first, ServiceEvent.ReadyPair);
            }
            int count = culture.Settlements.Count;
            var active = new PlanetsFoodWeb.SiteMask(service.Terminals);
            for (int i = active.Next(); i >= 0; i = active.Next())
            {
                var a = culture.SiteByIndex(i);
                var x = a.Industry;
                if (x.LastMessageYear is not long last || x.PacketsReceived == 0 && a.CurrentLevel < 9)
                {
                    service.Terminals[i / 32] &= ~(1u << (i % 32));
                    continue;
                }
                if (last >= through) continue;
                if (x.PacketsReceived == 0)
                {
                    if (a.CurrentLevel >= 9) Schedule(last + 1, a);
                    continue;
                }
                if (x.verifiedRevision == revision && x.verifiedThrough >= through)
                {
                    var peer = culture.SiteByIndex(x.verifiedPeer).Industry;
                    if (peer.verifiedRevision == revision && peer.verifiedPeer == i)
                    {
                        Recycle(a, culture.SiteByIndex(x.verifiedPeer), last, through);
                        x.LastMessageYear = x.messageShiftYear = through;
                        peer.LastMessageYear = peer.messageShiftYear = through;
                        continue;
                    }
                }
                var b = culture.SiteInRegion(a, x.LastPacketPeer);
                if (b == null || b.Industry.LastPacketPeer != a.Region || b.Industry.LastMessageYear != last ||
                    b.Industry.PacketsReceived == 0)
                {
                    Schedule(last + 1, a);
                    continue;
                }
                if (a.Region > b.Region) continue;
                var y = b.Industry;
                if (x.serviceBudget is ServiceBudget prior && y.serviceBudget is ServiceBudget partner &&
                    prior.Repeats(a, through, partner) && partner.Repeats(b, through, prior))
                {
                    if (workshop)
                    {
                        x.verifiedPeer = y.ServiceIndex;
                        y.verifiedPeer = i;
                        y.verifiedThrough = 0;
                        x.verifiedThrough = Math.Min(prior.RepeatLimit(a), partner.RepeatLimit(b));
                        x.verifiedRevision = y.verifiedRevision = revision;
                    }
                    Recycle(a, b, last, through);
                    // The recurring costs and both messages are unchanged. Both endpoints
                    // still complete this shift on the requested date.
                    x.LastMessageYear = x.messageShiftYear = through;
                    y.LastMessageYear = y.messageShiftYear = through;
                    continue;
                }
                x.InvalidateShift();
                y.InvalidateShift();
                var left = x.Budget(a, b, last);
                var right = y.Budget(b, a, last);
                long leftLimit = left.Through(a, last), rightLimit = right.Through(b, last);
                long end = Math.Min(through, Math.Min(leftLimit, rightLimit));
                if (a.RenewalSurplus > 0 && a.FarmLapse is long fa) end = Math.Min(end, Math.Max(last, fa - 1));
                if (b.RenewalSurplus > 0 && b.FarmLapse is long fb) end = Math.Min(end, Math.Max(last, fb - 1));
                if (end > last)
                {
                    // A restart changes how much food the local farms can grow.
                    if (x.PowerConsumed <= 0) web!.InvalidateFoodRegion(a.Region);
                    if (y.PowerConsumed <= 0) web!.InvalidateFoodRegion(b.Region);
                    left.Operate(a, end, right.Shipment);
                    right.Operate(b, end, left.Shipment);
                    x.Receive(y);
                    y.Receive(x);
                    left.RememberShift(a, leftLimit);
                    right.RememberShift(b, rightLimit);
                    x.serviceBudget = left;
                    y.serviceBudget = right;
                    Recycle(a, b, last, end);
                }
                if (end < through)
                {
                    Schedule(end + 1, a);
                    Schedule(end + 1, b);
                }
            }
            // Paid terminal crews prove continuity through the last exchange.
            for (int offset = 0; offset < count; offset += 32)
            {
                int block = offset / 32;
                if (service.Earliest[block] > through) continue;
                service.Earliest[block] = long.MaxValue;
                int end = Math.Min(count, offset + 32);
                for (int i = offset; i < end; i++)
                {
                    var site = culture.SiteByIndex(i);
                    service.CheckFarm(site);
                    long? retry = site.NextPlanting;
                    if (site.FarmLapse is long due && due <= through && site.CurrentLevel >= 3)
                    {
                        due = Math.Max(due, (site.Industry.LastMessageYear ?? 0) + 1);
                        if (due <= through)
                        {
                            Schedule(due, site, ServiceEvent.Crew);
                            int years = site.FarmEndowment().years;
                            if (years > 0 && due + years <= through)
                                Schedule(due + years, site, ServiceEvent.Crew);
                            else if (!site.KeepingFarms && years == 0) retry = due + 100;
                        }
                    }
                    // A long step can contain both trials. Only a paid first crop confirms the second.
                    if (retry is long trial && trial <= through)
                    {
                        Schedule(trial, site, ServiceEvent.Planting);
                        if (trial + 100 <= through) Schedule(trial + 100, site, ServiceEvent.Planting);
                    }
                }
            }
            if (missed.Count == 0) return null;
            try
            {
                service.Invalidate();
                return ApplyServiceEvents(web!, culture, lastOutage);
            }
            finally
            {
                missed.Clear();
            }
        }

        private static long? ApplyServiceEvents(PlanetsFoodWeb web, PlanetsSocieties culture, long lastOutage)
        {
            var missed = culture.ServiceEvents;
            // On ties, close terminals before replacing crews and then tend local nurseries.
            missed.Sort((a, b) =>
            {
                if (a.year != b.year) return a.year.CompareTo(b.year);
                if (a.action != b.action) return a.action.CompareTo(b.action);
                return a.order.CompareTo(b.order);
            });
            long prior = missed[0].year;
            bool ordinary = false;
            foreach (var item in missed)
            {
                if (item.action == ServiceEvent.Planting && item.site.NextPlanting != item.year) continue;
                if (item.action != ServiceEvent.ReadyPair)
                {
                    web.FinishHouseholds(item.year);
                    web.InvalidateFoodRegion(item.site.Region);
                }
                if (prior != item.year)
                {
                    culture.ResolveGridLosses(prior);
                    if (ordinary) culture.RefreshSatellites(prior);
                    ordinary = false;
                }
                prior = item.year;
                if (item.action == ServiceEvent.ReadyPair)
                {
                    culture.RegisterReadyPair(item.site);
                    continue;
                }
                ordinary = true;
                if (item.action == ServiceEvent.Planting)
                {
                    item.site.Replant(web, item.year);
                    continue;
                }
                if (item.action == ServiceEvent.Crew)
                {
                    bool local = item.site.KeepingFarms;
                    int level = item.site.LoseFarming(item.year, web);
                    culture.Report(item.year, item.site, level, level == 3
                        ? "The town lost its workshops, but apprentices kept the farms running."
                        : local ? "The farmers ran out of provisions set aside to train replacements."
                        : "Too few trained organizers remained to keep the farms and public workshops running.");
                    continue;
                }
                var shop = item.site.Industry;
                shop.ClearCivilianNetworkShift(item.year);
                shop.PowerGenerated = shop.PowerConsumed = 0;
                int fallback = shop.Finish();
                if (shop.PublicWorks >= .012 && item.site.Stock > 0 && item.site.TrainedHelpers > 0)
                    fallback = Math.Max(fallback, 5);
                shop.Level = Math.Min(item.site.CurrentLevel, fallback);
                culture.Report(item.year, item.site, shop.Level,
                    "The two settlements could no longer pay for staffed terminals and deliveries.");
            }
            culture.ResolveGridLosses(prior);
            if (ordinary) culture.RefreshSatellites(prior);
            culture.CurrentLevel = culture.Service.HighestLevel();
            return lastOutage >= 0 && web.FirstWorkingDigitalSite() == null ? lastOutage : null;
        }
    }
}
