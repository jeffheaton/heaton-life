using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>The food actually received by a settlement's living member species in one region.</summary>
    public sealed class CityFood
    {
        public const long RequiredYears = 500;
        public const double MinimumSurplusFraction = .10;

        public bool Inhabited { get; private set; }
        public bool Measured => Need > 0;
        public double Supply { get; private set; }
        public double Need { get; private set; }
        public long SurplusYears { get; private set; }
        public bool HasSurplus => Enough(Supply, Need);
        public bool Sustained => HasSurplus && SurplusYears >= RequiredYears;
        public IReadOnlyDictionary<string, double> Sources { get; private set; } = new Dictionary<string, double>();

        private static bool Enough(double supply, double need) =>
            need > 0 && supply >= need + need * MinimumSurplusFraction;

        // During simulation, aggregate the rates without constructing any UI source lists.
        private static void Totals(Biosphere bio, Civilization civ, int cell, out bool inhabited, out double supply, out double need)
        {
            inhabited = false;
            supply = 0;
            need = 0;
            foreach (int id in civ.member_species)
            {
                var animal = bio.lineages[id - 1];
                if (animal.extinct || animal.species!.population![cell] < 1) continue;
                inhabited = true;
                supply += CityNutrition.Supply(animal, cell);
                need += CityNutrition.Demand(animal, cell);
            }
        }

        public static CityFood ForRegion(Biosphere bio, Civilization civ, int cell)
        {
            var result = new CityFood();
            if (civ.collapse_year >= 0 || cell < 0 || cell >= bio.resource.Length ||
                Array.IndexOf(civ.territory, cell) < 0) return result;
            Totals(bio, civ, cell, out bool inhabited, out double supply, out double need);
            result.Inhabited = inhabited;
            result.Supply = supply;
            result.Need = need;
            result.SurplusYears = civ.food_surplus_years?[cell] ?? 0;
            if (!result.Measured) return result;
            var sources = new Dictionary<string, double>();
            foreach (int id in civ.member_species)
            {
                var animal = bio.lineages[id - 1];
                if (animal.extinct || animal.species!.population![cell] < 1) continue;
                foreach (var pair in CityNutrition.Sources(bio, animal, cell))
                {
                    sources.TryGetValue(pair.Key, out double previous);
                    sources[pair.Key] = previous + pair.Value;
                }
            }
            result.Sources = sources;
            return result;
        }

        internal static void Initialize(Civilization civ, int cells)
        {
            civ.food_observed_years = 0;
            civ.food_surplus_years = new long[cells];
        }

        // These are elapsed years in a single settled region. Annexing a well-fed neighbor
        // or switching between alternating surpluses cannot transfer credit between regions.
        internal static void AccountInterval(Biosphere bio, long years)
        {
            foreach (var civ in bio.civilizations!)
            {
                if (civ.collapse_year >= 0) continue;
                var duration = civ.food_surplus_years!;
                civ.food_observed_years += years;
                foreach (int cell in civ.territory)
                {
                    Totals(bio, civ, cell, out _, out double supply, out double need);
                    // A single long average after a shortfall cannot demonstrate a steady
                    // supply. Require a second measured interval before the city can qualify.
                    duration[cell] = !Enough(supply, need) ? 0 : duration[cell] > 0 ?
                        duration[cell] + years : Math.Min(years, RequiredYears / 2);
                }
            }
        }

        internal static long NextCheck(Civilization civ, long year, long end)
        {
            var duration = civ.food_surplus_years;
            if (duration == null) return end;
            long observed = civ.food_observed_years!.Value;
            if (observed < RequiredYears)
            {
                long next = observed < RequiredYears / 2 ? RequiredYears / 2 : RequiredYears;
                end = Math.Min(end, year + next - observed);
            }
            foreach (int cell in civ.territory)
                if (duration[cell] > 0 && duration[cell] < RequiredYears)
                    end = Math.Min(end, year + RequiredYears - duration[cell]);
            return end;
        }
    }
}
