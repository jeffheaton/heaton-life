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
