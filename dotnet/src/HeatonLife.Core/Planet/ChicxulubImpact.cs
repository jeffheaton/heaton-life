using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class Engine
    {
        // Annual response envelope for a Chicxulub-scale event. Senel et al. (2023),
        // doi:10.1038/s41561-023-01290-4, motivate a short production crisis and
        // a longer cooling tail. This is a game-scale approximation.
        private const int ImpactWinterYears = ChicxulubForcing.ClearingYears;
        private readonly List<WorldEvent> impacts = new List<WorldEvent>();

        private bool InImpactWinter(long year) => impacts.Count > 0 &&
            year >= impacts[impacts.Count - 1].year && year - impacts[impacts.Count - 1].year < ImpactWinterYears;

        private void ImpactForcing(double year, out double transmission, out double cooling)
        {
            double opacity = 0, thermalResponse = 0;
            for (int j = impacts.Count - 1; j >= 0; j--)
            {
                double years = year - impacts[j].year;
                if (years >= ImpactWinterYears) break;
                if (years < 0) continue;
                opacity += ChicxulubForcing.OpticalDepth(years, 6);
                thermalResponse += ChicxulubForcing.ThermalResponse(years);
            }
            transmission = DetMath.Exp(-opacity);
            // Overlapping plumes can prolong exposure. A finite surface heat reservoir
            // bounds the cooling even when the player makes repeated impacts.
            cooling = 25 * (1 - DetMath.Exp(-1.25 * thermalResponse));
        }

        private static double[] StandingFood(Biosphere state)
        {
            var stock = new double[state.resource.Length];
            foreach (var lineage in state.lineages)
                if (!lineage.extinct)
                    for (int i = 0; i < stock.Length; i++) stock[i] += lineage.biomass[i];
            return stock;
        }

        private static double? CountAnimals(Biosphere state)
        {
            double? count = null;
            foreach (var lineage in state.lineages)
                if (lineage.species?.population != null)
                    count = (count ?? 0) + PlanetMath.Sum(lineage.species.population);
            return count;
        }

        private static void RemoveLivingStock(Biosphere state, Lineage lineage, int i, double retained)
        {
            double original = lineage.biomass[i];
            lineage.biomass[i] *= retained;
            state.resource[i] += original - lineage.biomass[i];
            var species = lineage.species;
            if (species?.population == null) return;
            double people = species.population[i];
            species.population[i] *= retained;
            species.deaths += people - species.population[i];
            if (species.population[i] < 1 && species.foraging != null) species.foraging.skill[i] = 0;
        }

        private static double WaterRefuge(Environment env, int i)
        {
            // Water buffers a heat pulse. The thin global moisture film offers
            // negligible protection; deep water cannot supply missing edible biomass.
            double water = env.water_depth_km[i];
            return water / (water + .12);
        }

        private void ApplyImpactWinter(Biosphere state, Environment env, long start, long end,
                                       HashSet<int>? cutoffCrossings)
        {
            if (!InImpactWinter(start)) return;
            ImpactForcing(start + .5 * (end - start), out double light, out double cooling);
            var stock = StandingFood(state);
            var reference = impacts[impacts.Count - 1].impact_food_before!;
            // Overlapping strikes share the strongest outstanding regional food deficit;
            // a second strike cannot reset the remembered intact food web to its damaged state.
            double[]? combined = null;
            for (int j = impacts.Count - 2; j >= 0 && start - impacts[j].year < ImpactWinterYears; j--)
            {
                combined ??= (double[])reference.Clone();
                for (int i = 0; i < combined.Length; i++) combined[i] = Math.Max(combined[i], impacts[j].impact_food_before![i]);
            }
            reference = combined ?? reference;
            foreach (var lineage in state.lineages)
            {
                if (lineage.extinct) continue;
                double beforeMass = 0, afterMass = 0, beforeCount = 0, afterCount = 0;
                var species = lineage.species;
                for (int i = 0; i < stock.Length; i++)
                {
                    double mass = lineage.biomass[i];
                    if (mass <= 0 && (species?.population?[i] ?? 0) <= 0) continue;
                    double primaryShare = 1 - lineage.trophic;
                    var rates = species?.food_rates;
                    if (rates != null && rates[i] + rates[stock.Length + i] > 0)
                        primaryShare = rates[i] / (rates[i] + rates[stock.Length + i]);
                    double preyShortage = reference[i] > 0 ? Math.Max(0, 1 - stock[i] / reference[i]) : 0;
                    double refuge = WaterRefuge(env, i);
                    // Primary feeders lose light immediately. Consumers lose standing food
                    // in later years, as the local food web declines. Cold-adapted organisms
                    // experience less additional cold stress at the same temperature.
                    double cold = Math.Min(cooling / 20, Math.Max(0, (lineage.optimum_k - env.temperature_k[i]) / 30));
                    double hunger = primaryShare * (1 - light) + (1 - primaryShare) * preyShortage;
                    double hazard = .52 * hunger + .18 * cold * (1 - .7 * refuge);
                    beforeMass += mass;
                    beforeCount += species?.population?[i] ?? 0;
                    RemoveLivingStock(state, lineage, i, DetMath.Exp(-hazard * (end - start)));
                    afterMass += lineage.biomass[i];
                    afterCount += species?.population?[i] ?? 0;
                }
                double threshold = 1e-8 * stock.Length;
                if (beforeMass >= threshold && afterMass < threshold || beforeCount >= .5 && afterCount < .5)
                    cutoffCrossings?.Add(lineage.id);
            }
        }

        /// <summary>Strike the selected region now with a Chicxulub-scale asteroid. The atmosphere clears over subsequent years.</summary>
        public WorldEvent ChicxulubImpact(int cell)
        {
            if (cell < 0 || cell >= bio.resource.Length) throw new ArgumentOutOfRangeException(nameof(cell));
            if (AgeYears != anchor) Accept(AgeYears, false);
            var env = EnvironmentAt(bio, anchor);
            var food = StandingFood(bio);
            double before = PlanetMath.Sum(food) / food.Length;
            var impact = Record("chicxulub_impact", "EXT", cell, "asteroid", before);
            impact.impact_food_before = food;
            impact.population_before = CountAnimals(bio);
            double centerSin = (2.0 * (cell / config.sectors) + 1) / config.bands - 1;
            double centerCos = Math.Sqrt(1 - centerSin * centerSin);
            for (int i = 0; i < food.Length; i++)
            {
                double sin = (2.0 * (i / config.sectors) + 1) / config.bands - 1;
                double longitude = (2 * Math.PI / config.sectors) * (i % config.sectors - cell % config.sectors);
                double dot = centerSin * sin + centerCos * Math.Sqrt(1 - sin * sin) * DetMath.Cos(longitude);
                double radians = DetMath.Acos(Math.Max(-1, Math.Min(1, dot)));
                double shock = .97 * DetMath.Exp(-.5 * radians * radians / (.13 * .13));
                double retained = 1 - shock * (1 - .45 * WaterRefuge(env, i));
                foreach (var lineage in bio.lineages)
                {
                    if (!lineage.extinct) RemoveLivingStock(bio, lineage, i, retained);
                    if (lineage.standing_built == null) continue;
                    double buried = lineage.standing_built[i] * shock;
                    lineage.standing_built[i] -= buried;
                    lineage.buried_built![i] += buried;
                }
                double rubble = bio.infrastructure[i] * shock;
                bio.infrastructure[i] -= rubble;
                bio.trace[i] += rubble;
                bio.construction_flux[i] *= 1 - shock;
                if (bio.communication_works != null) bio.communication_works[i] *= 1 - shock;
                if (bio.civilizations != null)
                    foreach (var society in bio.civilizations)
                    {
                        double buried = society.standing[i] * shock;
                        society.standing[i] -= buried;
                        society.buried[i] += buried;
                    }
            }
            impacts.Add(impact);
            impact.after = PlanetMath.Sum(StandingFood(bio)) / food.Length;
            impact.population_after = CountAnimals(bio);
            impact.cause = "The impact struck this region. Dust blocks sunlight worldwide. As producers lose light, less food remains for animals. The dust thins and temperatures recover over the following years.";
            if (bio.civilizations != null)
                SpeciesSocieties.Observe(config, bio, anchor, (kind, id, region, cause) =>
                    Record(kind, "SP", region, id.ToString(System.Globalization.CultureInfo.InvariantCulture)).cause = cause, ecology: HasEcology(ModelVersion));
            Observe();
            return impact.Copy();
        }

        private void RestoreImpacts()
        {
            foreach (var entry in events)
            {
                if (entry.kind != "chicxulub_impact") continue;
                if (entry.rule != "EXT" || entry.year > anchor || entry.cell < 0 || entry.cell >= bio.resource.Length ||
                    entry.impact_food_before == null || entry.impact_food_before.Length != bio.resource.Length ||
                    Array.Exists(entry.impact_food_before, x => !(x >= 0) || double.IsInfinity(x)))
                    throw new ArgumentException("Invalid asteroid impact history.");
                double mean = PlanetMath.Sum(entry.impact_food_before) / entry.impact_food_before.Length;
                if (!entry.before.HasValue || !(entry.after >= 0 && entry.after <= mean + 1e-10) ||
                    Math.Abs(entry.before.Value - mean) > 1e-10 * Math.Max(1, mean) || double.IsNaN(entry.before.Value))
                    throw new ArgumentException("Invalid pre-impact or post-impact biomass.");
                impacts.Add(entry);
            }
        }
    }
}
