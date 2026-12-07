using System;

namespace HeatonLife.Planet
{
    /// <summary>One observation at the shore-grazer founding decision, before any founder is paid for.</summary>
    public sealed class ShoreFounderObservation
    {
        public int ParentOrigin { get; internal set; }
        public int EstablishedDonors { get; internal set; }
        public int EdibleLandRegions { get; internal set; }
        public int AdjacentDonors { get; internal set; }
        public int LowSurplusOnly { get; internal set; }
        public int LowMobileStockOnly { get; internal set; }
        public int BothLow { get; internal set; }
        public int FundedDonors { get; internal set; }
        public int OccupiedShoreGrazerRegions { get; internal set; }
        public double FundedSurplus { get; internal set; }
        public double ClockCredit { get; internal set; }
        public double ThresholdLeft { get; internal set; }
    }

    public sealed partial class PlanetsFoodWeb
    {
        /// <summary>Opt-in accounting, including conditions while an existing land branch prevents founding.</summary>
        public event Action<ShoreFounderObservation>? ShoreGrazerFoundingChecked;

        private void ObserveShoreFounder(ShoreSpecies branch, FoodWebPopulation parent, double[] surplus)
        {
            var sample = new ShoreFounderObservation
            {
                ParentOrigin = parent.Births,
                EstablishedDonors = parent.Count,
                OccupiedShoreGrazerRegions = branch.Population.RawOccupied,
                ThresholdLeft = branch.Population.OpportunityLeft
            };
            for (int i = 0; i < RegionCount; i++)
            {
                if (branch.Suitable[i]) sample.EdibleLandRegions++;
                var status = AssessShoreDonor(branch, parent, i, surplus[i], includeShortfalls: true);
                if (status == ShoreDonorStatus.Unavailable) continue;
                sample.AdjacentDonors++;
                switch (status)
                {
                    case ShoreDonorStatus.Funded:
                        sample.FundedDonors++;
                        sample.FundedSurplus += surplus[i];
                        break;
                    case ShoreDonorStatus.LowSurplus: sample.LowSurplusOnly++; break;
                    case ShoreDonorStatus.LowStock: sample.LowMobileStockOnly++; break;
                    case ShoreDonorStatus.BothLow: sample.BothLow++; break;
                }
            }
            if (sample.OccupiedShoreGrazerRegions == 0)
                sample.ClockCredit = sample.FundedSurplus / ShoreInnovationCost(parent);
            ShoreGrazerFoundingChecked?.Invoke(sample);
        }
    }
}
