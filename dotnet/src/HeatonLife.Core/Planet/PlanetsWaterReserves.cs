using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>One regional household water balance. Quantities are water-access years on the shared
    /// water ledger; divide by BasicFreshwater for years of full basic drinking supply.</summary>
    public readonly partial struct PlanetsWaterReserveReading
    {
        public long Year { get; }
        public int Region { get; }
        public double LocalSupply { get; }
        public double Capacity { get; }
        public double Opening { get; }
        public double Stored { get; }
        public double Withdrawn { get; }
        public double Remaining { get; }
        public string Phase { get; }

        internal PlanetsWaterReserveReading(long year, int region, double local, double capacity,
            double opening, double stored, double drawn, string phase = "")
        {
            Year = year; Region = region; LocalSupply = local; Capacity = capacity;
            Opening = opening; Stored = stored; Withdrawn = drawn;
            Remaining = opening + stored - drawn; Phase = phase;
        }
    }

    public sealed partial class PlanetsEcology
    {
        private sealed partial class RegionalWaterStore
        {
            internal PlanetsWaterReserveReading Last;
            internal double Local, Rate, Deficit;
            internal bool DrewPreviousYear;

            // The opening stock for a given year is independent of the number of clock advances.
            internal double Opening(long year) => year == Last.Year ? Last.Opening :
                Math.Clamp(Last.Remaining + (year - Last.Year - 1) * (Rate - Deficit), 0, Last.Capacity);
            internal PlanetsWaterReserveReading Project(long year)
            {
                if (year == Last.Year) return Last;
                double open = Opening(year);
                return new PlanetsWaterReserveReading(year, Last.Region, Local, Last.Capacity, open,
                    Math.Min(Last.Capacity - open, Rate), Math.Min(open, Deficit));
            }
        }

        private double waterReserveCapacity;
        private readonly Dictionary<int, RegionalWaterStore> waterStores = new();
        private readonly List<PlanetsWaterReserveReading> waterReserveHistory = new();
        public IReadOnlyList<PlanetsWaterReserveReading> WaterReserveHistory => waterReserveHistory;
        public event Action<PlanetsWaterReserveReading>? WaterReserveObserved;

        /// <summary>Read the current local drinking-water store. A region without an eligible settlement has zero capacity.</summary>
        public PlanetsWaterReserveReading WaterReserveAt(int region)
        {
            if (FoodWeb == null || (uint)region >= (uint)FoodWeb.RegionCount)
                throw new ArgumentOutOfRangeException(nameof(region));
            return waterStores.TryGetValue(region, out var store) ? store.Project(AgeYears) :
                new PlanetsWaterReserveReading(AgeYears, region, 0, 0, 0, 0, 0);
        }

        private double StoredWaterForHouseholds(int region, long year, double local)
        {
            if (local >= BasicFreshwater || !waterStores.TryGetValue(region, out var store)) return 0;
            return Math.Min(store.Opening(year), BasicFreshwater - local);
        }

        // Ordinary boundaries close a constant-supply interval. Droughts use the measured
        // supply of each year, after all canal trials and relief flows have been settled.
        private void UpdateWaterReserves(long year, bool droughtAssessment = false)
        {
            var culture = FoodWeb?.Societies;
            if (waterReserveCapacity <= 0 || culture == null || culture.Settlements.Count == 0 && waterStores.Count == 0) return;
            var eligible = new SortedSet<int>();
            foreach (var s in culture.Settlements)
                if (CanArrangeWater(s)) eligible.Add(s.Region);
            if (waterStores.Count != 0)
            {
                List<int>? lost = null;
                foreach (int r in waterStores.Keys)
                    if (!eligible.Contains(r)) (lost ??= new()).Add(r);
                if (lost != null) foreach (int r in lost) waterStores.Remove(r);
            }
            foreach (int r in eligible)
            {
                double local = LandscapeFreshwater(r, year);
                double deficit = Math.Max(0, BasicFreshwater - local);
                // Bank only uncommitted local runoff. Household imports cannot refill a store.
                double unused = local + Math.Min(0, FoodWeb!.CivilDrinkingWaterAt(r));
                double rate = .25 * Math.Max(0, unused - BasicFreshwater);
                waterStores.TryGetValue(r, out var store);
                if (store != null && year > store.Last.Year)
                    store.DrewPreviousYear = store.Project(year - 1).Withdrawn > MinimumWaterFlow;
                if (store == null)
                {
                    store = new RegionalWaterStore { Last = new PlanetsWaterReserveReading(year, r, local, waterReserveCapacity, 0, 0, 0) };
                    waterStores.Add(r, store);
                }
                else if (droughtAssessment)
                {
                    double opening = store.Opening(year);
                    double drawn = Math.Min(opening, deficit), saved = Math.Min(waterReserveCapacity - opening, rate);
                    string phase = drawn <= MinimumWaterFlow ? "" : opening - drawn <= MinimumWaterFlow ?
                        "depleted" : !store.DrewPreviousYear ? "drawing" : "";
                    store.Last = new PlanetsWaterReserveReading(year, r, local, waterReserveCapacity, opening, saved, drawn, phase);
                    if (phase.Length != 0)
                    {
                        waterReserveHistory.Add(store.Last);
                        WaterReserveObserved?.Invoke(store.Last);
                    }
                }
                else store.Last = store.Project(year);
                store.Local = local;
                store.Rate = rate;
                store.Deficit = deficit;
            }
        }
    }
}
