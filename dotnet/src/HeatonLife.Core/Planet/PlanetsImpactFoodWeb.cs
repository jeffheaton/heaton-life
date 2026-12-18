using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsFoodWeb
    {
        private readonly partial struct ImpactPopulation
        {
            internal readonly FoodWebPopulation Population;
            internal readonly string Group;
            internal readonly double Size, PlantDiet, Upkeep;
            internal readonly bool Producer, Aquatic;
            internal readonly AquaticHunter? Hunter;
            internal readonly PlanetsAnimal? Animal;
            internal ImpactPopulation(FoodWebPopulation population, string group, double size, double plants,
                double upkeep, bool producer, bool aquatic, AquaticHunter? hunter = null, PlanetsAnimal? animal = null)
            {
                Population = population; Group = group; Size = size; PlantDiet = plants; Upkeep = upkeep;
                Producer = producer; Aquatic = aquatic; Hunter = hunter; Animal = animal;
            }
        }

        private IEnumerable<ImpactPopulation> ImpactPopulations()
        {
            yield return new ImpactPopulation(Algae, "Algae", 0, 0, AlgalUpkeep, true, true);
            yield return new ImpactPopulation(Grazers, "Invertebrates", .12, 1, GrazerUpkeep, false, true);
            foreach (var h in hunters)
                yield return new ImpactPopulation(h.Population, h.Group, h.BodySize, 0, h.Upkeep, false, true, h);
            if (Shore != null)
            {
                yield return new ImpactPopulation(Shore.Plants.Population, "Plants", 0, 0, AlgalUpkeep, true, false);
                yield return new ImpactPopulation(Shore.Grazers.Population, "Invertebrates", .12, 1, GrazerUpkeep, false, false);
            }
            if (diversity != null)
                foreach (var a in diversity.Animals)
                    yield return new ImpactPopulation(a.Population, a.Group, a.BodySize, a.PlantDiet, a.Upkeep,
                        false, false, animal: a);
            if (inheritance != null)
                foreach (var a in inheritance.Animals)
                    yield return new ImpactPopulation(a.Population, a.Group, a.BodySize, a.PlantDiet, a.Upkeep,
                        false, a.ParentSlot < 0, animal: a);
        }

        private double ImpactFootprint(int region, int anchor)
        {
            if (region == anchor) return 1;
            int bands = RegionCount / Sectors;
            double y = (2.0 * (region / Sectors) + 1) / bands - 1;
            double other = (2.0 * (anchor / Sectors) + 1) / bands - 1;
            double angle = 2 * Math.PI * (region % Sectors - anchor % Sectors) / Sectors;
            double dot = y * other + Math.Sqrt((1 - y * y) * (1 - other * other)) * DetMath.Cos(angle);
            // A localized physical shock, with a small distal heat/ejecta contribution.
            return .015 + .985 * DetMath.Exp(-Math.Max(0, 1 - dot) / .009);
        }

        private bool IsWorkingDigitalLink(PlanetsSettlement site)
        {
            var port = site.Industry;
            if (port.PacketsSent == 0 || port.PacketsReceived == 0 || port.LastPacketPeer <= site.Region) return false;
            var peer = societies!.SiteInRegion(site, port.LastPacketPeer);
            return peer?.Industry.PacketsReceived > 0 && peer.Industry.LastPacketPeer == site.Region;
        }

        /// <summary>Live two-way connections in settlement order. Each pair appears once, lower region first.</summary>
        public IEnumerable<(int From, int To)> WorkingDigitalPairs()
        {
            if (societies == null) yield break;
            foreach (var site in societies.Settlements)
                if (IsWorkingDigitalLink(site)) yield return (site.Region, site.Industry.LastPacketPeer);
        }

        /// <summary>One endpoint of an operating link, using the same reciprocal exchanges as the world census.</summary>
        public PlanetsSettlement? FirstWorkingDigitalSite()
        {
            if (societies != null)
                foreach (var site in societies.WorkshopRoster)
                    if (IsWorkingDigitalLink(site)) return site;
            return null;
        }

        internal void CensusImpact(PlanetsImpactReport receipt, bool after)
        {
            foreach (var body in ImpactPopulations())
            {
                double stock = 0;
                foreach (double local in body.Population.Stock) stock += local;
                receipt.Observe(body.Group, stock, after);
            }
            if (societies == null) return;
            int sites = societies.Settlements.Count, links = 0;
            double managed = 0;
            foreach (var site in societies.Settlements)
            {
                managed += site.Reserve + site.Nursery;
                if (IsWorkingDigitalLink(site)) links++;
            }
            if (after) { receipt.SettlementsAfter = sites; receipt.WorkingLinksAfter = links; receipt.ManagedFoodAfter = managed; }
            else { receipt.SettlementsBefore = sites; receipt.WorkingLinksBefore = links; receipt.ManagedFoodBefore = managed; }
        }

        internal void DisturbByImpact(long when, int anchor, double exposure, bool blast, long clearYear, double coolingKelvin = 0, string? haze = null)
        {
            year = when;
            var localShock = blast ? new double[RegionCount] : Array.Empty<double>();
            if (blast) for (int i = 0; i < RegionCount; i++) localShock[i] = ImpactFootprint(i, anchor);
            var paid = new Dictionary<(FoodWebPopulation, int), double>();
            var interrupted = new HashSet<PlanetsSettlement>();
            if (societies != null)
            {
                foreach (var site in societies.Settlements)
                {
                    int i = site.Region;
                    var pop = SettlementPopulation(site);
                    if (blast)
                    {
                        site.HouseholdFood *= 1 - .82 * localShock[i];
                        site.Reserve *= 1 - .82 * localShock[i];
                        site.Nursery *= 1 - localShock[i] * (site.ManagedCrop ? 1 : .85);
                        site.ReduceManagedHarvest(1 - localShock[i]);
                        if (localShock[i] > .5) interrupted.Add(site);
                    }
                    else
                    {
                        double loss = 1 - DetMath.Exp(-exposure * (site.ManagedCrop ? .68 : .34));
                        site.Nursery *= 1 - loss;
                        site.ReduceManagedHarvest(1 - loss);
                        double need = pop.Stock[i] * .08 * exposure;
                        double householdFood = site.HouseholdFood;
                        double meal = Math.Min(site.Reserve, need);
                        site.Reserve -= meal;
                        // In a shortage, standing crops or breeding stock can be eaten once.
                        // Liquidating the nursery to cover today's rations reduces next year's harvest.
                        double harvested = Math.Min(site.Nursery, Math.Max(0, need - meal) / GrazingYield);
                        site.Nursery -= harvested;
                        meal += GrazingYield * harvested;
                        if (need > meal && site.Stock > 0)
                        {
                            double drawn = Math.Min(householdFood * site.Stock, need - meal);
                            site.HouseholdFood = householdFood - drawn / site.Stock;
                            meal += drawn;
                        }
                        if (need > 0) paid[(pop, i)] = Math.Min(1, meal / need);
                        if (meal < need * (1 - 1e-12)) interrupted.Add(site);
                    }
                }
                // Either endpoint losing its paid crew interrupts the same physical link.
                foreach (var site in societies.Settlements)
                    if (site.Industry.PacketsReceived > 0)
                    {
                        var peer = societies.SiteInRegion(site, site.Industry.LastPacketPeer);
                        if (peer != null && interrupted.Contains(peer)) interrupted.Add(site);
                    }
            }
            var causes = new string[RegionCount];
            Array.Fill(causes, blast ? "The impact destroyed this population's local habitat."
                : haze == null ? "During the impact winter local food and reserves failed to sustain this population."
                : $"During {haze} local food and reserves failed to sustain this population.");
            foreach (var body in ImpactPopulations())
            {
                var pop = body.Population;
                if (pop.RawOccupied == 0) continue;
                for (int i = 0; i < RegionCount; i++)
                {
                    double stock = pop.Stock[i];
                    if (stock <= 0) continue;
                    double refuge = body.Aquatic ? .35 * (1 - DetMath.Exp(-DepthAt(i) / .20)) : 0;
                    // Only grazers already occupying a crevice receive the extra shelter.
                    double protectedMass = pop == Grazers && crevices != null ? Math.Min(stock, crevices[i].Sheltered) : 0;
                    double survival, sheltered;
                    if (blast)
                    {
                        survival = 1 - localShock[i] * (1 - refuge);
                        sheltered = 1 - localShock[i] * (1 - refuge) * .35;
                    }
                    else
                    {
                        paid.TryGetValue((pop, i), out double fed);
                        double metabolism = body.Producer ? (body.Aquatic ? .72 : .53) :
                            .22 + .30 * (1 - body.PlantDiet) + .32 * body.Size / (1 + body.Size) + 2 * body.Upkeep;
                        // Mixed diets can switch between the remaining food sources.
                        double breadth = 2 * Math.Min(body.PlantDiet, 1 - body.PlantDiet);
                        double dose = exposure * metabolism * (1 - .30 * breadth) * (1 - refuge) * (1 - fed);
                        // Water buffers the short cold pulse. On land the existing cold
                        // tolerance of the body plan matters during each cold year.
                        double coldExposure = body.Aquatic ? .12 : 1 - (body.Animal?.ColdTolerance ?? .4);
                        dose += .07 * coolingKelvin / 15 * coldExposure;
                        survival = DetMath.Exp(-dose);
                        sheltered = DetMath.Exp(-.65 * dose);
                    }
                    pop.Stock[i] = (stock - protectedMass) * survival + protectedMass * sheltered;
                    if (pop == Shore?.Plants.Population) RecordPlantLoss(i, stock, pop.Stock[i], when, clearYear);
                    pop.LocalGrowth[i] = 0;
                    if (pop == Grazers && crevices != null)
                    {
                        double surviving = protectedMass * sheltered;
                        crevices[i].NewSheltered = Math.Min(crevices[i].NewSheltered, surviving);
                        crevices[i].MatureSheltered = surviving - crevices[i].NewSheltered;
                    }
                }
                Commit(pop, causes, body.Hunter != null, body.Animal);
            }
            UpdatePopulationCounts(shock: true);
            if (societies == null) return;
            societies.CurrentLevel = 0;
            for (int k = societies.Settlements.Count - 1; k >= 0; k--)
            {
                var site = societies.Settlements[k];
                var pop = SettlementPopulation(site);
                double surviving = pop.Stock[site.Region];
                double share = site.Stock > 0 ? Math.Min(1, surviving / site.Stock) : 0;
                site.Stock = surviving; site.TrainedHelpers *= share; site.Apprentices *= share;
                if (!pop.IsEstablished(site.Region))
                {
                    societies.Report(when, site, 0, haze == null ? "The impact left no established residents at this settlement."
                        : $"Food shortages during {haze} left no established residents at this settlement.");
                    societies.Remove(k); continue;
                }
                if (interrupted.Contains(site))
                {
                    site.Industry.InterruptForImpact();
                    site.LocalLevel = Math.Min(2, site.LocalLevel);
                    societies.Report(when, site, Math.Min(site.CurrentLevel, site.LocalLevel),
                        blast ? "Impact damage interrupted work at this settlement or its trading partner."
                            : haze == null ? "The settlement or its trading partner could no longer feed its working crew during the impact winter."
                            : $"The settlement or its trading partner could no longer feed its working crew during {haze}.");
                }
                societies.CurrentLevel = Math.Max(societies.CurrentLevel, site.CurrentLevel);
            }
            societies.ResolveGridLosses(when);
        }
    }

    public sealed partial class PlanetsIndustry
    {
        // Suspend current deliveries and production. Durable works, tools and the
        // trained staff that survived can be used in the next ordinary paid shift.
        internal void InterruptForImpact()
        {
            stormLevel = -1;
            stormIndustryLevel = 0;
            NewInterval();
            if (RegionalPort != null) RegionalPort.PaidPower = 0;
            Level = 0;
        }
    }
}
