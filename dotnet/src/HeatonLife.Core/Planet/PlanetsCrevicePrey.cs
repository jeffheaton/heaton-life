using System;

namespace HeatonLife.Planet
{
    /// <summary>One region's sheltered grazer biomass and transfers in the latest ecology interval.
    /// Sheltered and exposed are subsets of the same living grazer population.</summary>
    public partial struct CreviceStockStep
    {
        public double OpeningSheltered { get; internal set; }
        public double MaintenanceLoss { get; internal set; }
        public double HabitatRelease { get; internal set; }
        public double NewSheltered { get; internal set; }
        public double TakenByTools { get; internal set; }
        public double CutoffLoss { get; internal set; }
        public double Sheltered => MatureSheltered + NewSheltered;
        internal double MatureSheltered;
        public double Exposed { get; internal set; }
        internal double Access;
    }

    public sealed partial class PlanetsFoodWeb
    {
        private CreviceStockStep[]? crevices;

        public CreviceStockStep CreviceStockAt(int region)
        {
            if (region < 0 || region >= RegionCount) throw new ArgumentOutOfRangeException(nameof(region));
            var stock = crevices == null ? default : crevices[region];
            stock.Exposed = Grazers.Stock[region] - stock.Sheltered;
            return stock;
        }

        private void InitializeCrevices(StoneTrialState trial)
        {
            crevices = new CreviceStockStep[RegionCount];
            for (int i = 0; i < RegionCount; i++)
            {
                var ground = new StoneWedgeTrial.Ground(algalRate[i] > 0 ? DepthAt(i) : 0, trial.Relief[i],
                    RegionCount, Grazers.Stock[i]);
                // At the switch the former instantaneous partition already put this much living
                // stock in cover. Mark its membership once, without changing total biomass.
                crevices[i].OpeningSheltered = crevices[i].MatureSheltered = ground.ShelteredPrey;
                crevices[i].Access = ground.Access;
            }
        }

        private void BeginCreviceTick()
        {
            if (crevices == null) return;
            for (int i = 0; i < crevices.Length; i++)
            {
                var old = crevices[i];
                crevices[i] = new CreviceStockStep
                {
                    Access = old.Access,
                    OpeningSheltered = old.Sheltered,
                    MatureSheltered = old.Sheltered
                };
            }
        }

        private double FeedCreviceGrazers(int region, double growth, double fedClosingStock, bool ate)
        {
            ref var reserve = ref crevices![region];
            var ground = new StoneWedgeTrial.Ground(DepthAt(region), stoneTrial!.Relief[region], RegionCount, 0);
            if (reserve.Access > ground.Access)
                reserve.HabitatRelease = reserve.Sheltered * (1 - ground.Access / reserve.Access);
            reserve.Access = ground.Access;
            reserve.MatureSheltered -= reserve.HabitatRelease;
            reserve.MaintenanceLoss = reserve.Sheltered * GrazerUpkeep;
            reserve.MatureSheltered -= reserve.MaintenanceLoss;

            // Exposed grazers retain the existing one-interval starvation rule. Sheltered
            // survivors pay maintenance from their own biomass even on intervals with no intake.
            if (!ate) return reserve.Sheltered;

            // The standard grazer budget covers growth and maintenance for the whole population.
            // Only a share of newly synthesized tissue can refill cover. Existing exposed stock
            // does not become new food for the reserve simply because a wedge emptied it.
            double fraction = ground.ShelterFraction;
            double space = Math.Max(0, fraction * fedClosingStock - reserve.Sheltered);
            reserve.NewSheltered = Math.Min(growth * fraction, space);
            return fedClosingStock;
        }

        private double MobileGrazers(int region)
            => crevices == null ? Grazers.Stock[region] : Math.Max(0, Grazers.Stock[region] - crevices[region].Sheltered);

        private void DebitStoneMeal(int region, StoneWedgeTrial.Meal meal)
        {
            if (crevices != null)
            {
                ref var reserve = ref crevices[region];
                // Charge the donor before dividing the catch among hunters.
                double taken = Math.Min(reserve.MatureSheltered, meal.ShelteredTaken);
                reserve.TakenByTools += taken;
                reserve.MatureSheltered -= taken;
            }
            DebitHunterPrey(region, Math.Min(AvailableGrazerPrey(region), meal.Removed));
        }
    }
}
