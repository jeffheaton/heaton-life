using System;

namespace HeatonLife.Planet
{
    /// <summary>One shipment between settlements, measured in biomass.</summary>
    public readonly struct PlanetsHusbandryShipment
    {
        public PlanetsSettlement Sender { get; }
        public PlanetsSettlement Receiver { get; }
        public double Workers { get; }
        public double SeedSent { get; }
        public double SeedReceived { get; }
        public double FoodSent { get; }
        public double FoodReceived { get; }

        internal PlanetsHusbandryShipment(PlanetsSettlement sender, PlanetsSettlement receiver,
            double workers, double seed, double food)
        {
            Sender = sender;
            Receiver = receiver;
            Workers = workers;
            SeedSent = seed;
            SeedReceived = .85 * seed;
            FoodSent = food;
            FoodReceived = .8 * food;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private void StartNeighborFarm(PlanetsSettlement home)
        {
            if (home.LocalLevel < 3 || home.Nursery <= 0 || home.TrainedHelpers <= 0 ||
                home.Stock <= 0 || diversity == null || home.ManagedHarvest <= 0) return;
            var pop = SettlementPopulation(home, out var hunter, out var animal);
            if (hunter != null || DepthAt(home.Region) > 0) return;
            int key = home.Slot - home.Region;
            var plants = Shore!.Plants.Population;
            double best = 0;
            int target = -1;
            foreach (int j in neighbors[home.Region])
            {
                var peer = societies!.At(key + j);
                if (peer != null)
                {
                    if (peer.LocalLevel >= 3 || peer.Nursery > 0) continue;
                    if (peer.CivilizationId != home.CivilizationId) continue;
                }
                if (pop.Stock[j] < viableStock || DepthAt(j) > 0 ||
                    !plants.Established[j] || animal!.Suitability[j] <= 0) continue;
                double score = Math.Min(pop.Stock[j], plants.Stock[j]) * animal.Suitability[j];
                if (score > best && FounderFoodBalanceAt(diversity, animal, j) > 0)
                {
                    best = score;
                    target = j;
                }
            }
            if (target < 0 || !censusSlots.TryGetValue(pop, out var slot)) return;
            var residents = slot.Species.Find(s => s.Id == home.SpeciesId)?.Residents;
            if (residents == null || residents[target] <= 0 || residents[home.Region] <= 0) return;
            double seed = Math.Min(.16 * home.Nursery, .1 * pop.Stock[target]);
            double cost = Math.Min(.2 * home.Reserve, .25 * seed);
            if (seed <= viableStock || cost <= 0 || home.Reserve - cost < .12 * home.Stock * animal!.Upkeep)
                return;
            home.Nursery -= seed;
            home.Reserve -= cost;
            var away = societies!.At(key + target) ??
                societies.Add(key + target, target, home.SpeciesId, home.Group, year, founder: home);
            away.Stock = pop.Stock[target];
            away.Nursery += .85 * seed;
            away.ManagedCrop = home.ManagedCrop;
            away.TrainedHelpers += Math.Min(.1 * home.TrainedHelpers, Math.Min(cost * animal.Learning, .1 * away.Stock));
            away.WorkingToolUses = Math.Max(away.WorkingToolUses, 1);
        }

        private void GrowOutpost(PlanetsSettlement site, PlanetsAnimal animal)
        {
            int i = site.Region;
            var pop = animal.Population;
            var plants = Shore!.Plants.Population;
            if (site.Nursery <= 0 || site.TrainedHelpers <= 0 || pop.Stock[i] <= 0 ||
                animal.Suitability[i] <= 0 || !plants.Established[i] || DepthAt(i) > 0) return;
            // Sponsor a few generations of local feeding, never count seed as offspring.
            double growth = Math.Min(animal.Suitability[i] * pop.Stock[i], .05 * plants.Stock[i] * GrazingYield);
            double food = (growth + (animal.Upkeep + animal.AddedDevelopmentCost) * pop.Stock[i]) / GrazingYield;
            if (growth <= 0 || food > plants.Stock[i] - founderStock) return;
            plants.Stock[i] -= food;
            plants.LocalGrowth[i] = Math.Max(0, plants.LocalGrowth[i] - food);
            pop.Stock[i] += growth;
            pop.LocalGrowth[i] += growth;
            site.Stock = pop.Stock[i];
            Commit(pop, Shore.Grazers.Loss, landAnimal: animal, onlyRegion: i);
            if (censusSlots.TryGetValue(pop, out var slot)) slot.PreviousStock[i] = pop.Stock[i];
            RefreshStockCensus(pop);
        }

        // See spec/planets.md, Civilizations between ecology updates.
        // Grow seed already entrusted to this community, debiting local forage.
        private void TendNursery(PlanetsSettlement site, AquaticHunter? hunter, PlanetsAnimal? animal, double ration)
        {
            int i = site.Region;
            bool wet = DepthAt(i) > 0;
            if (site.Nursery > 0) site.ManagedHarvest = site.FarmFeed = site.FieldTending = 0;
            bool aquatic = hunter != null || animal!.IsInherited && animal.ParentSlot == -1;
            if (site.RepeatToolDue)
            {
                site.RepeatToolDue = false;
                if (site.Stock <= 0 || aquatic != wet || RegionInhabitants(site) <= 0) return;
                if (wet) RepeatWedge(site, hunter, animal, ration);
                else RepeatLandTrial(site, animal!, Shore!.Plants.Population, ration);
                return;
            }
            if (site.Stock <= 0 || site.TrainedHelpers <= 0 ||
                aquatic != wet || (!wet && diversity == null) || RegionInhabitants(site) <= 0) return;
            var plants = wet ? Algae : Shore!.Plants.Population;
            double relief = stoneTrial!.Relief[i];
            double sun = initialFlux * (1 + brightening * (year / 1_000_000L)) * light[i];
            double sunlight = Math.Min(1, sun * exposed[regionBand[i]]);
            if (sunlight <= 0 || relief <= 0) return;
            if (site.Nursery <= 0)
            {
                if (site.WorkingToolUses < 2 || site.LocalLevel < 1) return;
                if (wet) { WorkShelfTeam(site, ration); return; }
                double available = plants.Established[i] ? Math.Max(0, plants.Stock[i] - founderStock) : 0;
                double profit = 0;
                double prey = BankPrey(i, out int donor), before = prey;
                TeamHarvest(site, site.Stock, site.TrainedHelpers, animal!.Manipulation * site.MineralAccess,
                    animal.PlantDiet, ref available, ref prey, ref profit, out double caught);
                TakeBankPrey(donor, before - prey);
                plants.Stock[i] -= caught;
                plants.LocalGrowth[i] = Math.Max(0, plants.LocalGrowth[i] - caught);
                site.Reserve = Math.Max(0, Math.Min(3 * ration, site.Reserve + profit));
                return;
            }
            if (!plants.Established[i]) return;
            double moisture = wet ? algalRate[i] : diversity!.Moisture[i];
            double capacity = .8 * Math.Min(site.Nursery, site.Stock) * sunlight;
            double cultivated = capacity * Math.Min(1, 2 * moisture);
            double gathered = Math.Min(.15 * Math.Max(0, plants.Stock[i] - founderStock), capacity - cultivated);
            double feed = cultivated + gathered;
            double growth = feed * (site.ManagedCrop ? 1 : GrazingYield) -
                (site.ManagedCrop ? AlgalUpkeep : GrazerUpkeep) * site.Nursery;
            if (growth <= 0) return;
            double harvest = Math.Max(.48 * growth, site.Nursery + growth - site.Stock);
            double pupils = Math.Min(site.TrainedHelpers, Math.Max(0, .23 * site.Stock - site.TrainedHelpers));
            double work = .007 * Math.Min(site.Nursery, site.Stock);
            double net = GrazingYield * harvest - work;
            if (net <= 0) return;
            plants.Stock[i] -= gathered;
            plants.LocalGrowth[i] = Math.Max(0, plants.LocalGrowth[i] - gathered);
            if (wet && Shore != null) Shore.AlgalSurplus[i] = Math.Max(0, Shore.AlgalSurplus[i] - gathered);
            site.Nursery += growth - harvest;
            site.FarmFeed = feed;
            site.FieldTending = work;
            site.ManagedHarvest = harvest;
            site.MineralAccess = relief / (.25 + relief);
            if (wet)
                site.EnergyAccess = Math.Min(1, sun * exposed[regionBand[i]] * DetMath.Exp(-DepthAt(i) / .05));
            else
            {
                site.EnergyAccess = sunlight;
                if (site.WorkingToolUses < 2 && animal!.Manipulation * site.MineralAccess > 0)
                    site.WorkingToolUses++;
            }
            double instructors = site.TrainedHelpers;
            site.Apprentices = Math.Min(pupils, .25 * net / .04);
            site.TrainedHelpers += site.Apprentices;
            site.TeachingEffort = .04 * site.Apprentices;
            net -= site.TeachingEffort;
            site.Reserve = Math.Min(3 * ration, site.Reserve + net);
            if (GrazingYield * harvest > .05 * ration && site.ProductiveHarvests < 2) site.ProductiveHarvests++;
            if (site.LocalLevel < 2)
            {
                if (!wet && site.WorkingToolUses >= 2 && instructors >= .002 * site.Stock && net > 0)
                {
                    site.SuccessfulTeams = Math.Min(2, site.SuccessfulTeams + 1);
                    if (site.SuccessfulTeams >= 2) site.LocalLevel = 2;
                }
                return;
            }
            if (site.ProductiveHarvests >= 2 && site.Reserve > .12 * ration)
            {
                site.LocalLevel = 3;
                site.PaidLabor = Math.Max(site.PaidLabor, Math.Min(ration, .38 * net));
                site.PaidCargo = Math.Max(site.PaidCargo, Math.Min(ration, .23 * net));
            }
        }

        // Working farms can send skilled residents, planting stock and provisions to
        // a neighboring community. Recipients must obtain their own harvest afterward.
        private void ShareHusbandry(PlanetsSocieties culture)
        {
            int count = culture.Settlements.Count;
            for (int k = 0; k < count; k++)
            {
                var home = culture.Settlements[k];
                if (home.ProductiveHarvests < 2 || home.ManagedHarvest <= 0 || home.Nursery <= 0
                    || home.TrainedHelpers <= 0 || home.Reserve <= 0) continue;
                var population = SettlementPopulation(home, out var hunter, out var animal);
                int target = -1;
                double best = 0;
                foreach (int neighbor in neighbors[home.Region])
                {
                    if (!population.Established[neighbor]) continue;
                    var site = culture.SiteInRegion(home, neighbor);
                    if (site != null && (site.Nursery >= .4 * population.Stock[neighbor] ||
                        site.SuccessfulTeams >= 2 && site.ManagedCrop != home.ManagedCrop)) continue;
                    double stock = population.Stock[neighbor];
                    double food = hunter != null || (animal!.IsInherited && DepthAt(neighbor) > 0)
                        ? Algae.Stock[neighbor] : Shore!.Plants.Population.Stock[neighbor];
                    double score = Math.Min(stock, food) / (1 + (site?.Nursery ?? 0) / founderStock);
                    if (score > best) { best = score; target = neighbor; }
                }
                if (target < 0) continue;
                double parentStock = population.Stock[home.Region];
                double crew = Math.Min(.08 * home.TrainedHelpers,
                    Math.Min(.1 * Math.Max(0, parentStock - founderStock), home.Reserve));
                double seed = Math.Min(.12 * home.Nursery, 2 * crew);
                double packed = Math.Min(.10 * home.Reserve, crew);
                if (Math.Min(crew, seed) <= viableStock || packed <= viableStock) continue;
                var away = culture.SiteInRegion(home, target) ??
                    culture.Add(home.Slot - home.Region + target, target, home.SpeciesId, home.Group, year, founder: home);
                var cargo = new PlanetsHusbandryShipment(home, away, crew, seed, packed);
                population.Stock[home.Region] -= crew;
                population.Stock[target] += crew;
                home.Stock = population.Stock[home.Region];
                away.Stock = population.Stock[target];
                home.TrainedHelpers -= crew;
                away.TrainedHelpers += crew;
                home.Reserve -= cargo.FoodSent;
                away.Reserve += cargo.FoodReceived;
                home.Nursery -= cargo.SeedSent;
                away.Nursery += cargo.SeedReceived;
                away.ManagedCrop = home.ManagedCrop;
                // One experienced team can demonstrate a technique to its hosts.
                // A locally profitable use still has to be recorded in their own patch.
                if (away.WorkingToolUses == 0 && home.WorkingToolUses >= 2)
                    away.WorkingToolUses = 1;
                culture.ReportHusbandry(cargo);
            }
        }
    }
}
