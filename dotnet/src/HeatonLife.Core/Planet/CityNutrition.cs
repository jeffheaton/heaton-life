using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Food actually assimilated by a local animal population over the latest interval.
    /// Rates are regional material units per million years, comparable to replacement demand.</summary>
    public static class CityNutrition
    {
        public const string PartnershipSource = "Microbial partnership";

        internal static void Initialize(Biosphere bio)
        {
            int cells = bio.resource.Length;
            bio.prey_composition = new double[cells * SpeciesEcology.Groups.Length];
            foreach (var lineage in bio.lineages) InitializeAnimal(lineage);
            foreach (var society in bio.civilizations!) CityFood.Initialize(society, cells);
        }

        internal static void InitializeAnimal(Lineage animal)
        {
            if (animal.species?.population != null) animal.species.food_rates = new double[3 * animal.biomass.Length];
        }

        internal static bool EligiblePartner(Lineage? lineage, bool allowExtinct = false)
        {
            if (lineage?.species == null || (!allowExtinct && lineage.extinct)) return false;
            string group = lineage.species.group;
            return (group == "Bacteria" || group == "Algae" || group == "Protists") && lineage.trophic < 1;
        }

        public static string? PartnerName(Biosphere bio, Lineage animal) =>
            animal.species?.food_partner is int id ? bio.lineages[id - 1].species?.name : null;

        private static double Rate(Lineage animal, int cell, int block)
        {
            if (animal.extinct || animal.species?.food_rates == null) return 0;
            int n = animal.biomass.Length;
            if (cell < 0 || cell >= n) throw new ArgumentOutOfRangeException(nameof(cell));
            return animal.species.food_rates[block * n + cell];
        }

        public static double Supply(Lineage animal, int cell) => Rate(animal, cell, 0) + Rate(animal, cell, 1);
        public static double Demand(Lineage animal, int cell) => Rate(animal, cell, 2);

        public static IReadOnlyDictionary<string, double> Sources(Biosphere bio, Lineage animal, int cell)
        {
            var result = new Dictionary<string, double>();
            if (bio.prey_composition == null) return result;
            double partnership = Rate(animal, cell, 0);
            if (partnership > 0) result.Add(PartnershipSource, partnership);
            double grazed = Rate(animal, cell, 1);
            if (grazed <= 0) return result;
            int count = SpeciesEcology.Groups.Length, start = count * cell;
            double total = 0;
            for (int g = 0; g < count; g++) total += bio.prey_composition[start + g];
            for (int g = 0; g < count; g++)
            {
                double group = bio.prey_composition[start + g];
                if (group > 0) result.Add(SpeciesEcology.Groups[g], grazed * group / total);
            }
            return result;
        }
    }

    // All grazers withdraw from the same regional pool. Record its composition before
    // grazing alters anyone's biomass, using exactly the weights used for the withdrawal.
    internal sealed class RegionalFoodWeb
    {
        private readonly List<Lineage> living;
        private readonly double[] composition;
        private readonly int[] groups, partners;
        private readonly double[]? groupExposure;
        private readonly double[] hostRequests, combinedRequests, allocatedShare;
        private readonly bool[] animals;

        internal RegionalFoodWeb(Biosphere bio, List<Lineage> living, bool ecology = false)
        {
            this.living = living;
            composition = bio.prey_composition!;
            groupExposure = ecology ? new double[SpeciesEcology.Groups.Length] : null;
            int n = living.Count;
            groups = new int[n];
            partners = new int[n];
            animals = new bool[n];
            hostRequests = new double[n];
            combinedRequests = new double[n];
            allocatedShare = new double[n];
            var byId = new Dictionary<int, int>();
            for (int j = 0; j < n; j++) byId.Add(living[j].id, j);
            for (int j = 0; j < n; j++)
            {
                var species = living[j].species!;
                groups[j] = Array.IndexOf(SpeciesEcology.Groups, species.group);
                animals[j] = species.population != null;
                partners[j] = species.food_partner is int id && byId.TryGetValue(id, out int index) ? index : -1;
            }
        }

        internal double MeasurePrey(int cell)
        {
            int groupsCount = SpeciesEcology.Groups.Length;
            int offset = cell * groupsCount;
            Array.Clear(composition, offset, groupsCount);
            double total = 0;
            for (int j = 0; j < living.Count; j++)
            {
                double accessible = living[j].biomass[cell] * (1 - living[j].trophic);
                total += accessible;
                composition[offset + groups[j]] += accessible;
            }
            if (groupExposure != null)
            {
                // Predators encounter sparse prey less often. All species of the same
                // group share the refuge, so splitting a species creates no extra food.
                total = 0;
                for (int g = 0; g < groupsCount; g++)
                {
                    double prey = composition[offset + g];
                    groupExposure[g] = .15 + .85 * prey / (.08 + prey);
                    composition[offset + g] = prey * groupExposure[g];
                    total += composition[offset + g];
                }
            }
            return total;
        }

        internal double PreyFraction(int j) => (1 - living[j].trophic) * (groupExposure?[groups[j]] ?? 1);

        // Animals without a partnership rely entirely on feeding. Partners divide
        // foraging effort between feeding and tending the producer.
        internal double GrazingEffort(int j) => animals[j] && living[j].species!.food_partner == null ? 1 : living[j].trophic;
        internal double ProductionShare(int j) => allocatedShare[j];

        internal void ShareProduction(double[] fixation)
        {
            // First remove the host's potential requests: only producers fix new
            // material. A host may receive part of its partner's local harvest.
            Array.Clear(combinedRequests, 0, combinedRequests.Length);
            for (int j = 0; j < living.Count; j++)
            {
                if (!animals[j]) continue;
                hostRequests[j] = fixation[j];
                fixation[j] = 0;
                if (partners[j] >= 0) combinedRequests[partners[j]] += hostRequests[j];
            }
            for (int j = 0; j < living.Count; j++)
            {
                double requests = combinedRequests[j];
                if (requests <= 0) continue;
                double transfer = Math.Min(requests, .4 * fixation[j]);
                allocatedShare[j] = transfer / requests;
                fixation[j] -= transfer;
            }
            for (int j = 0; j < living.Count; j++)
            {
                if (!animals[j]) continue;
                int partner = partners[j];
                allocatedShare[j] = partner >= 0 && combinedRequests[partner] > 0 ? allocatedShare[partner] : 0;
                fixation[j] = hostRequests[j] * allocatedShare[j];
            }
        }
    }
}
