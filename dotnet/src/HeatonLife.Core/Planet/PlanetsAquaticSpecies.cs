using System;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsFoodWeb
    {
        // Expected eligible net grazer production per new hunting strategy, in planetary biomass units.
        private double HuntingInnovationBiomass => 160 * founderStock;
        private readonly AquaticHunter[] hunters;
        private readonly double[] grazerOpening, grazerSurplus;

        private void AdvanceHunters()
        {
            bool variantsFirst = (year / 1_000_000L) % 2 == 0;
            if (inheritance != null)
            {
                Array.Clear(inheritance.ShelfBrood, 0, RegionCount);
                Array.Clear(inheritance.StonesShaped, 0, RegionCount);
                if (variantsFirst) FeedInheritedSwimmers(false);
            }
            if (diversity != null) Array.Clear(diversity.FishReproduction, 0, RegionCount);
            if (foraging != null) FeedForagingHunters(foraging);
            else if (stoneTrial != null) FeedStoneHunters(stoneTrial);
            else FeedHuntersLocally();
            if (!variantsFirst) FeedInheritedSwimmers(true);

            foreach (var hunter in hunters)
            {
                var pop = hunter.Population;
                int birthplace = pop.RawOccupied == 0 ? ChooseHunterOrigin(hunter) : -1;
                Disperse(pop, hunter);
                if (birthplace >= 0)
                {
                    // The grazer and both potential daughters share one local reproductive budget.
                    Grazers.Stock[birthplace] -= founderStock;
                    Grazers.LocalGrowth[birthplace] = Math.Max(0, Grazers.LocalGrowth[birthplace] - founderStock);
                    grazerSurplus[birthplace] -= founderStock;
                    hunter.ParentId = GrazerSpeciesId;
                    hunter.SpeciesId = 3 * pop.Births + (hunter.Shelf ? 2 : 3);
                    DepositFounder(pop, birthplace);
                }
                Commit(pop, hunter.Loss, true);
            }
        }

        private double AvailableGrazerPrey(int region) => algalRate[region] > 0
            ? Math.Min(grazerOpening[region], Grazers.Stock[region]) : 0;

        private void DebitHunterPrey(int region, double removed)
        {
            double afterHunt = Grazers.Stock[region] - removed;
            if (Grazers.Stock[region] >= viableStock && afterHunt < viableStock)
                grazerLoss[region] = "Local hunters consumed the remaining grazer population.";
            Grazers.Stock[region] = afterHunt;
            Grazers.LocalGrowth[region] = Math.Max(0, Grazers.LocalGrowth[region] - removed);
            grazerSurplus[region] -= removed;
        }

        private void UpdateHunterSite(AquaticHunter hunter, int region)
        {
            double surplus = grazerSurplus[region];
            hunter.Sites[region] = Grazers.Established[region] && surplus >= founderStock
                && MobileGrazers(region) >= 2 * founderStock && hunter.CatchRate[region] * GrazingYield > hunter.Upkeep
                ? surplus : 0;
        }

        private void ApplyHunterCatch(AquaticHunter hunter, int region, double caught, double travel, double stoneWork = 0)
        {
            hunter.TotalPreyEaten += caught;
            var pop = hunter.Population;
            double stock = pop.Stock[region];
            if (stock <= 0) return;
            double gain = caught > 0 ? GrazingYield * caught - hunter.Upkeep * stock - travel - stoneWork : -stock;
            if (societies != null && stoneTrial != null)
                gain = FeedSettlement(societies, hunter, region, stock, caught, travel + stoneWork, gain);
            if (inheritance != null && hunter.Shelf) inheritance.ShelfBrood[region] = ReproductiveOutput(gain, stock * hunter.Upkeep);
            if (diversity != null && !hunter.Shelf) diversity.FishReproduction[region] = ReproductiveOutput(gain, stock * hunter.Upkeep);
            pop.Stock[region] = stock + gain;
            pop.LocalGrowth[region] = Math.Max(0, pop.LocalGrowth[region] + gain);
            if (pop.Stock[region] < viableStock)
                hunter.Loss[region] = algalRate[region] <= 0 ? "Usable liquid water disappeared from this region."
                    : caught == 0 ? (travel == 0 ? "No local grazer prey remained to eat." : "Neither local hunting nor the foraging trip returned food.")
                    : stoneWork > 0 ? "The catch could not cover maintenance and stone work."
                    : travel == 0 ? "The grazer catch was too small to cover upkeep."
                    : "The grazer catch was too small to cover upkeep and travel.";
        }

        private void FeedHuntersLocally()
        {
            for (int i = 0; i < RegionCount; i++)
            {
                double depth = DepthAt(i);
                // Grazers have already paid maintenance. New grazer growth is unavailable to hunters this tick.
                double prey = AvailableGrazerPrey(i);
                double requested = 0;
                foreach (var hunter in hunters)
                {
                    double rate = hunter.AttackRate(depth, prey, RegionCount);
                    hunter.CatchRate[i] = rate;
                    requested += hunter.Population.Stock[i] * rate;
                }
                double allocation = requested > prey ? prey / requested : 1;
                DebitHunterPrey(i, Math.Min(prey, requested));
                foreach (var hunter in hunters)
                {
                    double stock = hunter.Population.Stock[i];
                    double caught = stock * hunter.CatchRate[i] * allocation;
                    ApplyHunterCatch(hunter, i, caught, 0);
                    UpdateHunterSite(hunter, i);
                    if (stock > 0)
                        Foraged?.Invoke(new HunterForagingStep(year, hunter, i, -1, false, -1, stock, caught, 0, 0, 0));
                }
            }
        }

        private int ChooseHunterOrigin(AquaticHunter hunter)
        {
            double weight = 0;
            for (int i = 0; i < RegionCount; i++)
            {
                // Another daughter may already have claimed part of this interval's local surplus.
                hunter.Sites[i] = MobileGrazers(i) >= 2 * founderStock
                    ? Math.Min(hunter.Sites[i], grazerSurplus[i]) : 0;
                if (hunter.Sites[i] < founderStock) hunter.Sites[i] = 0;
                weight += hunter.Sites[i];
            }
            if (weight <= 0) return -1;
            var pop = hunter.Population;
            pop.OpportunityLeft -= weight / HuntingInnovationBiomass;
            if (pop.OpportunityLeft > 0) return -1;
            return ChooseWeightedSite(pop, hunter.Sites, weight);
        }
    }
}
