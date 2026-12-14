using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsEcology
    {
        private void MaintainNetworks(long through)
        {
            if (PlanetsIndustry.MaintainNetworks(FoodWeb, through) is long lost)
                ObserveDigitalNetwork(lost);
        }
    }

    /// <summary>Paid interval operation under spec/planets.md, Service between workshop dates.</summary>
    public sealed partial class PlanetsIndustry
    {
        private ServiceBudget? serviceBudget;

        // Opening balances stay fixed between actual shifts. Splitting a time step
        // cannot round up a spare part or renew a previously exhausted allowance.
        private sealed class ServiceBudget
        {
            private const double Replacement = .00020 / 25;
            private const double Ore = 1.05 / .78, Work = Ore + .55, Power = .32 * Ore + .28;
            private readonly double boards;
            private readonly long start;
            private readonly double delivery, haul, handling, work, meals, metal, insulation;
            private readonly double contacts, pantry, stock, supply, installed, fitted;
            private readonly long years;
            private readonly double deficit;
            private readonly bool mill;
            internal readonly double Shipment;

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

            internal bool Unchanged(PlanetsSettlement site, long last)
            {
                var shop = site.Industry;
                if (mill != CanCut(shop, delivery) || deficit != Unfunded(site)) return false;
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
                port.FittingTime = handling;
                shop.PowerGenerated = port.Generation;
                port.PaidPower = DistrictTerminalPower;
                shop.PowerConsumed = port.PaidPower + Power * (port.ContactsMade + renewed * (.00035 / 25));
                shop.messageShiftYear = year;
                shop.ElectronicReadings = 1;
                shop.ComputerOperations = 3;
                shop.SendInventory();
            }
        }

        private ServiceBudget Budget(PlanetsSettlement site, PlanetsSettlement other, long last) =>
            serviceBudget != null && serviceBudget.Unchanged(site, last) ? serviceBudget : new ServiceBudget(site, other, last);

        internal static long? MaintainNetworks(PlanetsFoodWeb? web, long through)
        {
            var culture = web?.Societies;
            if (culture == null || culture.PeakLevel < 3) return null;
            List<(long year, int order, PlanetsSettlement site, bool lapse)>? missed = null;
            long lastOutage = -1;
            void Stop(long at, PlanetsSettlement site, bool lapse = false)
            {
                missed ??= new();
                missed.Add((at, missed.Count, site, lapse));
                if (!lapse) lastOutage = Math.Max(lastOutage, at);
            }
            foreach (var a in culture.Settlements)
            {
                var x = a.Industry;
                if (x.LastMessageYear is not long last || last >= through) continue;
                if (x.PacketsReceived == 0)
                {
                    if (a.CurrentLevel >= 9) Stop(last + 1, a);
                    continue;
                }
                var b = culture.SiteInRegion(a, x.LastPacketPeer);
                if (b == null || b.Industry.LastPacketPeer != a.Region || b.Industry.LastMessageYear != last ||
                    b.Industry.PacketsReceived == 0)
                {
                    Stop(last + 1, a);
                    continue;
                }
                if (a.Region > b.Region) continue;
                var y = b.Industry;
                var left = x.Budget(a, b, last);
                var right = y.Budget(b, a, last);
                long end = Math.Min(through, Math.Min(left.Through(a, last), right.Through(b, last)));
                if (a.RenewalSurplus > 0 && a.FarmLapse is long fa) end = Math.Min(end, Math.Max(last, fa - 1));
                if (b.RenewalSurplus > 0 && b.FarmLapse is long fb) end = Math.Min(end, Math.Max(last, fb - 1));
                if (end > last)
                {
                    left.Operate(a, end, right.Shipment);
                    right.Operate(b, end, left.Shipment);
                    x.Receive(y);
                    y.Receive(x);
                    x.serviceBudget = left;
                    y.serviceBudget = right;
                }
                if (end < through)
                {
                    Stop(end + 1, a);
                    Stop(end + 1, b);
                }
            }
            // Paid terminal crews prove continuity through the last exchange.
            foreach (var site in culture.Settlements)
            {
                if (site.FarmLapse is not long due || due > through || site.CurrentLevel < 3) continue;
                due = Math.Max(due, (site.Industry.LastMessageYear ?? 0) + 1);
                if (due <= through) Stop(due, site, true);
                int years = site.FarmEndowment().years;
                if (years > 0 && due + years <= through) Stop(due + years, site, true);
            }
            if (missed == null) return null;
            // Keep publication chronological and preserve encounter order on ties.
            missed.Sort((a, b) => a.year == b.year ? a.order.CompareTo(b.order) : a.year.CompareTo(b.year));
            foreach (var item in missed)
            {
                if (item.lapse)
                {
                    bool local = item.site.KeepingFarms;
                    int level = item.site.LoseFarming(item.year);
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
            culture.CurrentLevel = 0;
            foreach (var site in culture.Settlements)
                culture.CurrentLevel = Math.Max(culture.CurrentLevel, site.CurrentLevel);
            return lastOutage >= 0 && web!.FirstWorkingDigitalSite() == null ? lastOutage : null;
        }
    }
}
