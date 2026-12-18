using System;

namespace HeatonLife.Planet
{
    // A fed workshop can stamp an implement for a real unmet food order. Only the
    // following harvest can use its paid capacity. Hard plant matter and
    // shelled prey require different die settings. Each batch debits living food.
    public sealed partial class PlanetsFoodPress
    {
        private double requested, aperture = .5, batch, batchCost, oldAperture;
        private bool taught, profitable;
        private long supplied = -1;
        internal bool LocalBatch;
        public double Harvested, PaidWork, PaidPower, PaidMaterial;
        public int Orders, WorkingBatches, Demonstrations, Reproductions;
        public double LastPlantMeal, LastPreyMeal;

        internal void Harvest(long year, double upkeep, double gain, double reserve, double plantDiet,
            double plants, double prey, double intakeYield, out double groundPlants, out double shelledPrey,
            bool local = false)
        {
            double accessiblePlants = .24 * plantDiet * Math.Max(0, plants);
            double accessiblePrey = .22 * (1 - plantDiet) * Math.Max(0, prey);
            double accessible = accessiblePlants + accessiblePrey;
            bool due = local ? year > supplied && year - supplied < 1_000_000 : year - supplied == 1_000_000;
            double available = local == LocalBatch && due ? batch : 0;
            LocalBatch = false;
            groundPlants = shelledPrey = 0;
            LastPlantMeal = LastPreyMeal = 0;
            // Draw an actual shelter/ration shortfall, including headroom for the
            // pantry's existing maximum reserve. A prosperous full pantry needs no order.
            double target = local ? upkeep : 3 * upkeep;
            double demand = Math.Max(0, -gain) + Math.Max(0, target - reserve - Math.Max(0, gain));
            if (available > 0 && accessible > 0 && demand > 0)
            {
                double best = (.25 * accessiblePlants + .75 * accessiblePrey) / accessible;
                double accuracy = 1 / (1 + 8 * (aperture - best) * (aperture - best));
                double harvest = Math.Min(accessible, Math.Min(demand / intakeYield, available * accuracy));
                // Rounding a plant-only order cannot create a grazer charge with no donor.
                groundPlants = accessiblePrey == 0 ? harvest : Math.Min(harvest, harvest * accessiblePlants / accessible);
                shelledPrey = harvest - groundPlants;
                Harvested += harvest;
                WorkingBatches++;
                profitable = intakeYield * harvest > batchCost;
                if (profitable)
                {
                    if (taught && oldAperture == aperture) Reproductions++;
                    else Demonstrations++;
                    oldAperture = aperture;
                }
                else aperture = .5 * (aperture + best);
            }
            else profitable = false;
            LastPlantMeal = groundPlants;
            LastPreyMeal = shelledPrey;
            requested = Math.Min(Math.Max(0, demand / intakeYield - groundPlants - shelledPrey),
                Math.Max(0, accessible - groundPlants - shelledPrey));
            // A previously paid and profitable setting can be ordered again even if
            // it filled this morning's shortage: the next demand has not yet occurred.
            if (profitable) requested = Math.Max(requested, Math.Min(accessible, groundPlants + shelledPrey));
            batch = 0;
        }

        internal void Order(PlanetsSettlement site, long year, double foundingCohort, double? localRequest = null)
        {
            var shop = site.Industry;
            if (localRequest.HasValue) requested = localRequest.Value;
            if (site.Stock <= 0 || requested <= 0 || shop.MachineOutput <= 0 ||
                shop.Design?.OutputRatio <= 0 || site.TrainedHelpers <= 0) return;
            double material = .08;
            double energy = .18;
            double work = .12;
            // Without a trained replacement a workshop has to make a small sample.
            // One complete die has a fixed material cost. Stamping more costs in proportion.
            double lesson = profitable && site.Apprentices > 0 ? .00014 * foundingCohort / site.Stock : 0;
            taught = lesson > 0;
            double fixedDie = .00010 * foundingCohort / site.Stock;
            double size = Math.Min(requested / site.Stock, shop.MachineOutput * (taught ? 6 : 2));
            size = Math.Min(size, Math.Min((shop.RefinedMaterial - fixedDie) / material,
                Math.Min(shop.AvailablePower / energy, (shop.AvailableFittingLabor - lesson) / work)));
            if (size <= 0) return;
            // Batch size has already been limited by these inventories. Round the
            // converted debits back inside those same bounds before making payment.
            double laborPaid = Math.Min(shop.AvailableFittingLabor, size * work + lesson);
            double materialPaid = Math.Min(shop.RefinedMaterial, size * material + fixedDie);
            double powerPaid = Math.Min(shop.AvailablePower, size * energy);
            if (!shop.PayPrecisionWork(laborPaid, materialPaid, powerPaid)) return;
            supplied = year;
            LocalBatch = localRequest.HasValue;
            batch = size * site.Stock;
            batchCost = laborPaid * .25 * site.Stock;
            PaidWork += laborPaid * site.Stock;
            PaidMaterial += materialPaid * site.Stock;
            PaidPower += powerPaid * site.Stock;
            Orders++;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        // Order after ordinary expenses. Use the paid batch before the next local harvest.
        private void LocalPress(PlanetsSettlement site, AquaticHunter? hunter, PlanetsAnimal? animal, bool order)
        {
            int i = site.Region;
            double ration = site.Stock * (hunter?.Upkeep ?? animal!.Upkeep);
            if (order && site.Reserve >= ration) return;
            bool wet = DepthAt(i) > 0;
            bool aquatic = hunter != null || animal!.IsInherited && animal.ParentSlot == -1;
            if (wet != aquatic || site.LocalLevel < 3 || RegionInhabitants(site) <= 0) return;
            double share = 0, plants = 0, prey;
            int donor = -1;
            if (wet)
            {
                if (crevices == null) return;
                ref var pool = ref crevices[i];
                prey = Math.Min(pool.MatureSheltered, Math.Max(0, Grazers.Stock[i] - founderStock)) * pool.Access;
            }
            else
            {
                var stock = Shore!.Plants.Population;
                plants = stock.Established[i] ? Math.Max(0, stock.Stock[i] - founderStock) : 0;
                share = animal!.PlantDiet;
                prey = BankPrey(i, out donor);
            }
            if (order)
            {
                double request = Math.Min((ration - site.Reserve) / GrazingYield,
                    .24 * share * plants + .22 * (1 - share) * prey);
                if (request > 0)
                {
                    site.FoodPress ??= new PlanetsFoodPress();
                    site.FoodPress.Order(site, year, founderStock, request);
                }
                return;
            }
            site.FoodPress!.Harvest(year, ration, 0, site.Reserve, share, plants, prey,
                GrazingYield, out double ground, out double shelled, local: true);
            if (wet)
            {
                crevices![i].MatureSheltered -= shelled;
                crevices[i].TakenByTools += shelled;
                DebitHunterPrey(i, shelled);
                if (shelled > 0) RefreshStockCensus(Grazers);
            }
            else
            {
                var stock = Shore!.Plants.Population;
                stock.Harvest(i, ground);
                stock.LocalGrowth[i] = Math.Max(0, stock.LocalGrowth[i] - ground);
                TakeBankPrey(donor, shelled);
            }
            site.Reserve += GrazingYield * (ground + shelled);
        }
    }
}
