using System;

namespace HeatonLife.Planet
{
    /// <summary>Cooperative foraging learned by local populations of one animal species.
    /// Skill is the participating share; dates and teaching sources describe its history in each region.</summary>
    public sealed class ForagingPractice
    {
        public double[] skill = Array.Empty<double>(), unaided_ratio = Array.Empty<double>(), aided_ratio = Array.Empty<double>();
        public double[] shortage_population_before = Array.Empty<double>(), shortage_population_after = Array.Empty<double>();
        public long[] learned_year = Array.Empty<long>(), shortage_year = Array.Empty<long>();
        public int[] source_cell = Array.Empty<int>();

        internal static ForagingPractice Create(int n)
        {
            var p = new ForagingPractice
            {
                skill = new double[n],
                unaided_ratio = new double[n],
                aided_ratio = new double[n],
                shortage_population_before = new double[n],
                shortage_population_after = new double[n],
                learned_year = new long[n],
                shortage_year = new long[n],
                source_cell = new int[n]
            };
            Array.Fill(p.learned_year, -1L);
            Array.Fill(p.shortage_year, -1L);
            Array.Fill(p.source_cell, -1);
            return p;
        }

        internal ForagingPractice Copy() => new ForagingPractice
        {
            skill = (double[])skill.Clone(),
            unaided_ratio = (double[])unaided_ratio.Clone(),
            aided_ratio = (double[])aided_ratio.Clone(),
            shortage_population_before = (double[])shortage_population_before.Clone(),
            shortage_population_after = (double[])shortage_population_after.Clone(),
            learned_year = (long[])learned_year.Clone(),
            shortage_year = (long[])shortage_year.Clone(),
            source_cell = (int[])source_cell.Clone()
        };

        // The ordinary food budget has already returned the unused portion of prey to the
        // local material pool. A practiced group can keep and use some of that portion.
        internal double AdjustHarvest(int cell, double primary, double grazed, double demand, double population, long endYear, bool usePractice, bool recordPractice = true)
        {
            // Dispersing biomass alone cannot carry a local population's learned behavior.
            if (population < 1) return 0;
            double cost = .015 * skill[cell] * grazed;
            double baseFood = primary + grazed - cost;
            double bonus = usePractice ? Math.Min(Math.Max(0, demand - baseFood), .30 * skill[cell] * grazed) : 0;
            if (recordPractice && demand > 0 && baseFood < demand)
            {
                shortage_year[cell] = endYear;
                shortage_population_before[cell] = population;
                unaided_ratio[cell] = baseFood / demand;
                aided_ratio[cell] = (baseFood + bonus) / demand;
            }
            return bonus - cost;
        }

        internal void AfterDemography(double[] population, long endYear, bool recordPractice)
        {
            // Demography has now included births, deaths, and moves in or out of the region.
            for (int cell = 0; cell < population.Length; cell++)
            {
                if (population[cell] < 1) skill[cell] = 0;
                if (recordPractice && shortage_year[cell] == endYear) shortage_population_after[cell] = population[cell];
            }
        }

        internal void Learn(Lineage lin, double[] habitat, int[][] adjacent, long years, long endYear, string variant, bool recordPractice = true)
        {
            var population = lin.species!.population!;
            var before = (double[])skill.Clone();
            double forgetting = DetMath.Exp(-years / 6000.0);
            bool exchange = variant != "no_exchange" && variant != "two_uses_no_exchange";
            for (int cell = 0; cell < before.Length; cell++)
            {
                double people = population[cell], supply = CityNutrition.Supply(lin, cell);
                if (people < 10 || habitat[cell] <= 0 || supply <= 0 || variant == "no_learning")
                {
                    skill[cell] = people < 1 ? 0 : before[cell] * forgetting;
                    continue;
                }
                // An established local breeding center can discover the practice. A smaller
                // population can copy it from a neighbor with living practitioners.
                bool center = true;
                int teacher = -1;
                foreach (int other in adjacent[cell])
                {
                    if (population[other] < 10 || habitat[other] <= 0) continue;
                    if (population[other] > people || (population[other] == people && other < cell)) center = false;
                    if (exchange && before[other] >= .5 && (teacher < 0 || before[other] > before[teacher] ||
                        (before[other] == before[teacher] && other < teacher))) teacher = other;
                }
                double rate = center || before[cell] >= .5 ? .00004 + .00016 * lin.learning!.Value : 0;
                double teaching = teacher < 0 ? 0 : .00055 * before[teacher];
                bool copied = teaching > rate;
                if (copied) rate = teaching;
                if (rate <= 0) continue;
                double demand = CityNutrition.Demand(lin, cell);
                double contact = people / (people + 100) * (demand > 0 ? Math.Min(1, supply / demand) : 1);
                skill[cell] = 1 - (1 - before[cell]) * DetMath.Exp(-years * contact * rate);
                if (recordPractice && learned_year[cell] < 0 && skill[cell] >= .5)
                {
                    learned_year[cell] = endYear;
                    source_cell[cell] = copied ? teacher : -1;
                }
            }
        }
    }
}
