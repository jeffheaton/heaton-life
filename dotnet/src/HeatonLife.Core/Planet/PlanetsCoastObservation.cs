using System;

namespace HeatonLife.Planet
{
    /// <summary>One exposed land cell bordering usable water, before the first
    /// land vertebrate feeds or is founded in this update. All quantities are observations.</summary>
    public readonly struct PlanetsCoastObservation
    {
        public readonly long Year;
        public readonly int Region;
        public readonly double FounderNetFood, MaxBroodInFounderUnits;
        public readonly bool AdjacentFish, StockedFish, CanFound;
        internal PlanetsCoastObservation(long year, int region, double netFood, bool fish,
            bool stocked, double fundedStock, bool canFound)
        {
            Year = year; Region = region; FounderNetFood = netFood; AdjacentFish = fish;
            StockedFish = stocked; MaxBroodInFounderUnits = fundedStock;
            CanFound = canFound;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        public event Action<PlanetsCoastObservation>? FishCoastObserved;

        public event Action<long, double, double>? FishFoundingDecision;

        private void ObserveFishCoasts(ShoreFoodWeb shore, PlanetsDiversity land, PlanetsAnimal animal)
        {
            var observer = FishCoastObserved;
            if (observer == null) return;
            var parents = StructuralParents(shore, land, animal);
            for (int t = 0; t < RegionCount; t++)
            {
                if (land.Moisture[t] <= 0) continue;
                bool coast = false, fish = false, stocked = false;
                double largestBrood = 0;
                foreach (int i in neighbors[t])
                {
                    if (algalRate[i] <= 0) continue;
                    coast = true;
                    void Observe(StructuralBrood source)
                    {
                        if (source.Population == null || !source.Population.Established[i]) return;
                        fish = true;
                        if (source.Population.Stock[i] < 2 * founderStock) return;
                        stocked = true;
                        largestBrood = Math.Max(largestBrood, source.Production![i]);
                    }
                    Observe(parents.native);
                    Observe(parents.daughter);
                    Observe(parents.granddaughter);
                }
                if (!coast) continue;
                double balance = FounderFoodBalanceAt(land, animal, t);
                observer(new PlanetsCoastObservation(year, t, balance, fish, stocked, largestBrood / founderStock,
                    animal.Population.RawOccupied == 0));
            }
        }
    }
}
