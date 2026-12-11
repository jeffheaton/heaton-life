using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;

namespace HeatonLife.Planet
{
    // Endothermy trades a wider thermal range for higher food requirements.
    // Water conservation improves access to scant moisture but still needs liquid.
    internal readonly struct HabitatTraits
    {
        internal readonly double ThermalWidth, Upkeep;
        internal readonly bool WaterConserving;
        internal HabitatTraits(string group)
        {
            bool endotherm = group == "Mammals" || group == "Birds";
            ThermalWidth = endotherm ? 1.5 : 1;
            Upkeep = endotherm ? .045 : 0;
            WaterConserving = group == "Reptiles" || group == "Plants";
        }
    }

    internal static class Demography
    {
        private static readonly double[] Scales = { 1e15, 1e12, 1e11, 1e10, 1e11, 1e10 };
        internal static double AnimalScale(string group) => Scales[Array.IndexOf(SpeciesEcology.Groups, group) - 6];
        private static readonly int[] Generations = { 1, 4, 3, 9, 4, 12 };
        private static readonly ConcurrentDictionary<(int, int), int[][]> Meshes = new();
        internal static int[][] Adjacency(PlanetConfig cfg) => Meshes.GetOrAdd((cfg.bands, cfg.sectors),
            _ => Enumerable.Range(0, cfg.bands * cfg.sectors).Select(i => Physics.Neighbors(cfg, i)).ToArray());

        internal static Dictionary<string, double[]> Habitats(PlanetConfig cfg, Environment env)
        {
            int n = env.wet.Length;
            var map = SpeciesEcology.Habits.ToDictionary(name => name, _ => new double[n]);
            double film = Math.Min(.005, .1 * cfg.water_inventory);
            var water = Array.ConvertAll(env.water_depth_km, d => d - film > .0001);
            var neighbors = Adjacency(cfg);
            for (int i = 0; i < n; i++)
            {
                double sea = water[i] ? env.wet[i] : 0;
                double ground = water[i] ? 0 : Math.Min(1, 5 * env.wet[i]);
                bool coast = Array.Exists(neighbors[i], j => water[j] != water[i]);
                map["marine"][i] = sea;
                map["land"][i] = ground;
                map["shore"][i] = water[i] ? (env.water_depth_km[i] - film <= .25 || coast ? sea : 0) : (coast ? ground : 0);
                map["any"][i] = Math.Max(sea, ground);
            }
            return map;
        }

        private static double[] Weights(Lineage lin, Environment env, double[] habitat)
        {
            var weights = new double[habitat.Length];
            for (int i = 0; i < weights.Length; i++)
            {
                double offset = (env.temperature_k[i] - lin.optimum_k) / 40;
                weights[i] = lin.biomass[i] * habitat[i] * Math.Max(0, 1 - offset * offset);
            }
            return weights;
        }

        internal static void Initialize(Lineage lin, Environment env, double[] habitat, double? individuals, double[]? regionalIndividuals = null)
        {
            var s = lin.species!;
            int kind = Array.IndexOf(SpeciesEcology.Groups, s.group) - 6;
            if (kind < 0) return;
            var weights = Weights(lin, env, habitat);
            double total = PlanetMath.Sum(weights);
            if (individuals > 0 && total <= 0) throw new ArgumentException("Opening animal population has no suitable habitat");
            s.capacity_scale = individuals.HasValue && total > 0 ? individuals.Value * weights.Length / total : Scales[kind];
            if (regionalIndividuals != null)
            {
                // The survey supplies a local population-to-biomass conversion, calibrated once.
                // Future capacities still respond to changes in biomass, temperature and habitat.
                s.regional_capacity_scale = new double[weights.Length];
                for (int i = 0; i < weights.Length; i++)
                {
                    s.regional_capacity_scale[i] = weights[i] > 0 && regionalIndividuals[i] > 0
                        ? regionalIndividuals[i] * weights.Length / weights[i] : s.capacity_scale;
                    weights[i] = regionalIndividuals[i];
                }
            }
            else
                for (int i = 0; i < weights.Length; i++) weights[i] = weights[i] * s.capacity_scale / weights.Length;
            s.population = weights;
        }

        private static int Generation(SpeciesRecord species) =>
            species.intelligent_year >= 0 ? 25 : Generations[Array.IndexOf(SpeciesEcology.Groups, species.group) - 6];

        internal static long WaterlessExtinction(SpeciesRecord species)
        {
            double population = PlanetMath.Sum(species.population!);
            return population < .5 ? 1 : (long)Math.Floor(Generation(species) * DetMath.Log(2 * population)) + 1;
        }

        internal static void Advance(PlanetConfig cfg, Biosphere bio, Lineage lin, Environment env, double[] habitat,
                                     long years, Dictionary<int, ExtinctionBudget>? extinctions, bool ecology = false)
        {
            var s = lin.species!;
            var population = s.population;
            if (population == null) return;
            int n = population.Length;
            double before = PlanetMath.Sum(population);
            void RecordLoss(string cause)
            {
                if (extinctions == null) return;
                if (!extinctions.TryGetValue(lin.id, out var budget))
                    extinctions[lin.id] = budget = new ExtinctionBudget();
                budget.PopulationCause = cause;
                budget.PopulationBefore = before;
            }
            if (lin.extinct)
            {
                s.deaths += before;
                RecordLoss("biomass");
                Array.Clear(population, 0, n);
                return;
            }
            int generation = Generation(s);
            var capacity = Weights(lin, env, habitat);
            var room = new double[n];
            double scale = s.capacity_scale / n;
            bool occupiedHabitat = false, compatibleTemperature = false, occupiedCapacity = false;
            for (int i = 0; i < n; i++)
            {
                capacity[i] *= s.regional_capacity_scale != null ? s.regional_capacity_scale[i] / n : scale;
                if (population[i] > 0 && habitat[i] > 0)
                {
                    occupiedHabitat = true;
                    compatibleTemperature |= Math.Abs(env.temperature_k[i] - lin.optimum_k) < 40;
                    occupiedCapacity |= capacity[i] > 0;
                }
                room[i] = capacity[i] > 0 ? (capacity[i] - population[i]) / capacity[i] : -1;
            }
            double moveFraction = .2 * (1 - DetMath.Exp(-(double)years / (8 * generation)));
            var arrivals = new double[n];
            var adjacent = Adjacency(cfg);
            for (int i = 0; i < n; i++)
            {
                if (population[i] <= 0) continue;
                int best = -1;
                double headroom = Math.Max(0, room[i]);
                foreach (int j in adjacent[i])
                    if (room[j] > headroom) { best = j; headroom = room[j]; }
                // Birds can cross a single unsuitable cell to a viable breeding site.
                bool fly = ecology && s.group == "Birds";
                if (fly)
                    foreach (int barrier in adjacent[i])
                        if (habitat[barrier] <= 0)
                            foreach (int j in adjacent[barrier])
                                if (room[j] > headroom) { best = j; headroom = room[j]; }
                if (best < 0) continue;
                double moved = Math.Min(population[i] * moveFraction * Math.Min(1, headroom - room[i]), (fly ? 1.0 / 16 : .25) * (capacity[best] - population[best]));
                arrivals[best] += moved;
                arrivals[i] -= moved;
                s.migrants += moved;
            }
            double survival = DetMath.Exp(-(double)years / generation), relaxation = DetMath.Exp(-(double)years / (4 * generation));
            for (int i = 0; i < n; i++)
            {
                double start = population[i] + arrivals[i], k = capacity[i];
                if (start <= 0) { population[i] = 0; continue; }
                double end = k <= 0 ? start * survival : start / (relaxation + (start / k) * (1 - relaxation));
                // Several generations overlap in a healthy population. The shorter
                // generation time still controls its response to habitat loss.
                double replacements = k <= 0 ? 0 : Math.Min(start, end) * years / (3 * generation);
                s.births += replacements + Math.Max(0, end - start);
                s.deaths += replacements + Math.Max(0, start - end);
                population[i] = end;
            }
            double total = PlanetMath.Sum(population);
            if (total < .5)
            {
                RecordLoss(occupiedCapacity ? "carrying_capacity" : !occupiedHabitat ? "habitat" :
                           !compatibleTemperature ? "temperature" : "carrying_capacity");
                s.deaths += total;
                Array.Clear(population, 0, n);
                for (int i = 0; i < n; i++) { bio.resource[i] += lin.biomass[i]; lin.biomass[i] = 0; }
                lin.extinct = true;
            }
        }
    }
}
