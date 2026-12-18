using System;
using System.Collections.Generic;
using System.Linq;

namespace HeatonLife.Planet
{
    /// <summary>Measured residents in a region who belong to a civilization other than its governing society.</summary>
    public sealed partial class SurveyedCivicPopulation
    {
        public int region, society;
        public long individuals;
        internal SurveyedCivicPopulation Copy() => (SurveyedCivicPopulation)MemberwiseClone();
    }

    /// <summary>A representative species in a regional opening. The stock selects an existing material reservoir.</summary>
    public sealed partial class SpeciesTemplate
    {
        public string name = "", group = "", stock = "", habit = "any";
        public double weight = 1;
        public double? individuals;
        public bool intelligent;
        public string? society;
        public string[]? society_capabilities;
        public string[]? society_names;
        public int[]? regional_societies;
        public SurveyedCivicPopulation[]? regional_society_populations;
        public double[]? regional_individuals;
        public string? opening_distribution;
        internal SpeciesTemplate Copy()
        {
            var copy = (SpeciesTemplate)MemberwiseClone();
            copy.society_capabilities = (string[]?)society_capabilities?.Clone();
            copy.society_names = (string[]?)society_names?.Clone();
            copy.regional_societies = (int[]?)regional_societies?.Clone();
            copy.regional_society_populations = regional_society_populations?.Select(p => p.Copy()).ToArray();
            copy.regional_individuals = (double[]?)regional_individuals?.Clone();
            return copy;
        }
        internal bool Same(SpeciesTemplate b) => name == b.name && group == b.group && stock == b.stock &&
            habit == b.habit && weight == b.weight && individuals == b.individuals && intelligent == b.intelligent && society == b.society &&
            opening_distribution == b.opening_distribution &&
            (society_capabilities == null || b.society_capabilities == null ? society_capabilities == b.society_capabilities : society_capabilities.SequenceEqual(b.society_capabilities)) &&
            (society_names == null || b.society_names == null ? society_names == b.society_names : society_names.SequenceEqual(b.society_names)) &&
            (regional_societies == null || b.regional_societies == null ? regional_societies == b.regional_societies : regional_societies.SequenceEqual(b.regional_societies)) &&
            (regional_society_populations == null || b.regional_society_populations == null
                ? regional_society_populations == b.regional_society_populations
                : regional_society_populations.Select(p => (p.region, p.society, p.individuals)).SequenceEqual(
                    b.regional_society_populations.Select(p => (p.region, p.society, p.individuals)))) &&
            (regional_individuals == null || b.regional_individuals == null ? regional_individuals == b.regional_individuals : regional_individuals.SequenceEqual(b.regional_individuals));
    }

    /// <summary>Persistent biological identity and regional demographic stocks. Population is in individuals, not density.</summary>
    public sealed class SpeciesRecord
    {
        public string name = "", group = "", habit = "";
        public double[]? population;
        public double[]? regional_capacity_scale;
        // For animals under the food-web model, the two realized intake rates and maintenance
        // demand occupy successive region-sized blocks, in material units per million years.
        public double[]? food_rates;
        public ForagingPractice? foraging;
        public int? food_partner;
        public double capacity_scale, births, deaths, migrants, divergence;
        public long intelligent_year = -1, learning_since = -1, society_since = -1;
        public int intelligent_cell = -1;
        internal SpeciesRecord Copy()
        {
            var copy = (SpeciesRecord)MemberwiseClone();
            copy.regional_capacity_scale = (double[]?)regional_capacity_scale?.Clone();
            copy.population = (double[]?)population?.Clone();
            copy.food_rates = (double[]?)food_rates?.Clone();
            copy.foraging = foraging?.Copy();
            return copy;
        }
    }

    /// <summary>A society retains the attribution for its built material even after collapse.</summary>
    public sealed class Civilization
    {
        public int id, founder_species, home_cell;
        public string[]? surveyed_capabilities;
        /// <summary>Highest consecutive technology stage demonstrated by the starting survey.</summary>
        public int SurveyedTechnologyLevel => TechnologySurvey.Level(surveyed_capabilities);
        public string name = "", stage = "building", peak_stage = "building";
        public long founding_year, advanced_year = -1, collapse_year = -1, stressed_since = -1;
        public long? food_observed_years;
        public long[]? food_surplus_years;
        public int[] member_species = Array.Empty<int>(), territory = Array.Empty<int>();
        public double[] standing = Array.Empty<double>(), buried = Array.Empty<double>();
        internal Civilization Copy()
        {
            var copy = (Civilization)MemberwiseClone();
            copy.surveyed_capabilities = (string[]?)surveyed_capabilities?.Clone();
            copy.food_surplus_years = (long[]?)food_surplus_years?.Clone();
            copy.territory = (int[])territory.Clone();
            copy.member_species = (int[])member_species.Clone();
            copy.standing = (double[])standing.Clone();
            copy.buried = (double[])buried.Clone();
            return copy;
        }
    }

    internal static class TechnologySurvey
    {
        private static readonly string[] Stages = { "toolmaking", "cooperative_work", "managed_food", "urban_trade",
            "public_works", "experimental_science", "powered_industry", "precision_electronics", "networked_computing", "planetary_management" };
        internal static bool Valid(string[] capabilities) => capabilities.Length != 0 &&
            capabilities.All(s => Array.IndexOf(Stages, s) >= 0) && capabilities.Distinct().Count() == capabilities.Length;
        internal static int Level(string[]? capabilities) =>
            capabilities == null ? 0 : Stages.TakeWhile(capabilities.Contains).Count();
    }

    internal static class SpeciesEcology
    {
        internal static readonly string[] Groups = { "Bacteria", "Archaea", "Protists", "Algae", "Fungi", "Plants",
            "Invertebrates", "Fish", "Amphibians", "Reptiles", "Birds", "Mammals" };
        private static readonly string[] GroupLabels = { "Bacterial", "Archaeal", "Protist", "Algal", "Fungal", "Plant",
            "Invertebrate", "Fish", "Amphibian", "Reptile", "Bird", "Mammal" };
        internal static readonly string[] Habits = { "any", "land", "marine", "shore" };
        internal static bool Animal(string group) => Array.IndexOf(Groups, group) >= 6;
        internal static void ValidateTemplate(SpeciesTemplate t)
        {
            if (t == null || (t.society_capabilities != null && ((t.society == null && t.society_names == null) || !TechnologySurvey.Valid(t.society_capabilities))) ||
                (t.opening_distribution != null && t.opening_distribution != "settled_land") || string.IsNullOrWhiteSpace(t.name) || !Groups.Contains(t.group) || !Habits.Contains(t.habit) ||
                !(t.weight > 0 && t.weight < double.PositiveInfinity) || !(t.stock == "producer" || t.stock == "consumer" || t.stock == "settlement") ||
                (t.individuals.HasValue && !(Animal(t.group) && t.individuals > 0 && t.individuals < double.PositiveInfinity)) ||
                (t.intelligent && !Animal(t.group)) || (t.society != null && (!t.intelligent || string.IsNullOrWhiteSpace(t.society))))
                throw new ArgumentException("Invalid regional species template");
        }

        internal static void Populate(PlanetConfig cfg, Biosphere bio, Environment env, double?[]? landGrowth = null)
        {
            var opening = cfg.opening!;
            var habitats = Demography.Habitats(cfg, env);
            var templates = opening.species ?? new[] {
                new SpeciesTemplate { name="Photosynthetic microbes", group="Bacteria", stock="producer" },
                new SpeciesTemplate { name="Grazing protists", group="Protists", stock="consumer" },
                new SpeciesTemplate { name="Settled mammals", group="Mammals", stock="settlement", intelligent=true, society="Opening settlements" }
            };
            // The existing opening has already withdrawn material for each ecological stock.
            // Repartition its living matter and works locally without changing any reservoir.
            var stocks = new Dictionary<string, Lineage>();
            int next = 0;
            foreach (var item in new[] { ("producer", opening.producer_biomass), ("consumer", opening.consumer_biomass), ("settlement", opening.settlement_density) })
                if (item.Item2 != null && Array.Exists(item.Item2, v => v > 0)) stocks.Add(item.Item1, bio.lineages[next++]);
            bio.lineages.Clear();
            int n = bio.resource.Length;
            var coast = Demography.Adjacency(cfg);
            double OpeningWeight(SpeciesTemplate t, int i)
            {
                // A counted settlement demonstrates occupation even where the coarse regional
                // climate is too cold or dry for native grazers. Keep its surveyed buildings
                // on exposed land; later conditions still go through ordinary ecology.
                if (t.stock == "settlement" && t.habit == "land" && t.regional_individuals?[i] > 0 &&
                    env.water_depth_km[i] <= Math.Min(.005, .1 * cfg.water_inventory) + .0001)
                    return t.weight;
                double weight = t.weight * habitats[t.habit][i];
                // The provisional water film may be frozen even when the surveyed land is warm.
                if (landGrowth != null && weight == 0 && landGrowth[i] > 0 && (t.group == "Plants" || Animal(t.group)) &&
                    (t.habit == "any" || t.habit == "land" || (t.habit == "shore" && Array.Exists(coast[i], j => landGrowth[j] == null))))
                    weight = t.weight;
                return t.opening_distribution == "settled_land" && !(opening.settlement_density?[i] > 0) ? 0 : weight;
            }
            foreach (var key in new[] { "producer", "consumer", "settlement" })
            {
                if (!stocks.TryGetValue(key, out var source)) continue;
                var entries = templates.Where(t => t.stock == key).ToArray();
                if (entries.Length == 0) throw new ArgumentException("Missing species for populated opening stock " + key);
                var weights = new double[n];
                foreach (var t in entries)
                    for (int i = 0; i < n; i++) weights[i] += OpeningWeight(t, i);
                for (int i = 0; i < n; i++)
                    if (weights[i] == 0 && source.biomass[i] > 0)
                    {
                        // No template can live here. Its unused stock returns to local nutrients.
                        bio.resource[i] += source.biomass[i] + source.standing_built![i];
                        bio.infrastructure[i] -= source.standing_built[i];
                        if (key == "settlement")
                        {
                            bio.construction_flux[i] = 0;
                            bio.knowledge[i] = 0;
                        }
                    }
                foreach (var t in entries)
                {
                    var species = source.Copy();
                    species.species = new SpeciesRecord { name = t.name, group = t.group, habit = t.habit };
                    species.id = bio.lineages.Count + 1;
                    for (int i = 0; i < n; i++)
                    {
                        double fraction = weights[i] > 0 ? OpeningWeight(t, i) / weights[i] : 0;
                        // Leave other species' allocations alone when this share cannot grow.
                        if (landGrowth?[i] == 0 && (t.group == "Plants" || Animal(t.group)) && !(t.regional_individuals?[i] > 0))
                        {
                            bio.resource[i] += (species.biomass[i] + species.standing_built![i]) * fraction;
                            bio.infrastructure[i] -= species.standing_built[i] * fraction;
                            fraction = 0;
                        }
                        species.biomass[i] *= fraction;
                        species.standing_built![i] *= fraction;
                    }
                    int site = Array.IndexOf(species.biomass, species.biomass.Max());
                    if (species.biomass[site] <= 0) continue;
                    species.birth_cell = site;
                    bio.lineages.Add(species);
                    Demography.Initialize(species, env, habitats[t.habit], t.individuals, t.regional_individuals);
                    if (bio.prey_composition != null) CityNutrition.InitializeAnimal(species);
                    if (t.intelligent)
                    {
                        species.species.intelligent_year = opening.age_years;
                        species.species.intelligent_cell = site;
                        if (t.society != null) SpeciesSocieties.Opening(bio, species, t.society, opening.age_years, t.society_capabilities);
                    }
                }
            }
        }

        internal static bool Diverged(Lineage parent, int axis, double[] draws, long year)
        {
            var s = parent.species!;
            double change = Math.Abs(2 * draws[3] - 1) * (axis == 0 ? .4 : .42);
            s.divergence += change;
            if (year - parent.birth_year < 250_000 || s.divergence < .28) return false;
            s.divergence = 0;
            return true;
        }

        private static string ChildGroup(string group, double roll, bool sea, bool damp, bool coast)
        {
            if (roll < .30) return group;
            switch (group)
            {
                case "Bacteria": case "Archaea": return damp ? "Protists" : group;
                case "Protists": return sea ? (roll < .65 ? "Algae" : "Invertebrates") : (roll < .65 ? "Fungi" : "Invertebrates");
                case "Algae": return !sea || coast ? "Plants" : group;
                case "Invertebrates": return sea ? "Fish" : group;
                case "Fish": return damp && (!sea || coast) ? "Amphibians" : group;
                case "Amphibians": return !sea || coast ? "Reptiles" : group;
                case "Reptiles": return !sea ? (roll < .65 ? "Birds" : "Mammals") : group;
                default: return group;
            }
        }

        internal static void Identified(PlanetConfig cfg, Biosphere bio, Environment env, Lineage child, double[] draws, bool ecology = false)
        {
            int cell = child.birth_cell;
            var parent = child.parent_id > 0 ? bio.lineages[child.parent_id - 1] : null;
            double film = Math.Min(.005, .1 * cfg.water_inventory);
            bool Sea(int i) => env.water_depth_km[i] - film > .0001;
            bool coast = Array.Exists(Demography.Adjacency(cfg)[cell], i => Sea(i) != Sea(cell));
            string group = parent == null ? (draws[2] < .5 ? "Bacteria" : "Archaea") :
                ChildGroup(parent.species!.group, draws[3], Sea(cell), env.wet[cell] > .05, coast);
            string habit = group == parent?.species?.group ? parent.species.habit :
                ecology && group == "Invertebrates" ? (coast ? "shore" : Sea(cell) ? "marine" : "land") :
                group == "Fish" || group == "Algae" ? "marine" : group == "Amphibians" ? "shore" :
                group == "Mammals" || group == "Birds" || group == "Reptiles" || group == "Plants" || group == "Fungi" ? "land" : "any";
            var s = child.species = new SpeciesRecord { group = group, habit = habit, name = GroupLabels[Array.IndexOf(Groups, group)] + " species " + child.id };
            // A change in ecological strategy changes feeding physiology in the same step.
            if (group != parent?.species?.group && parent != null)
            {
                if (group == "Algae" || group == "Plants") child.trophic = .05;
                else if (group == "Fungi" || group == "Protists") child.trophic = .35;
                else if (Animal(group))
                {
                    child.trophic = Math.Max(.55, child.trophic);
                    if (!Animal(parent.species!.group))
                        child.learning = ecology ? Math.Min(.20, child.learning!.Value) : Math.Max(child.learning!.Value, .16 + .42 * draws[2]);
                }
            }
            if (parent?.species?.population != null)
            {
                var previous = parent.species;
                s.capacity_scale = ecology && group != previous.group ? Demography.AnimalScale(group) : previous.capacity_scale;
                if (group == previous.group)
                    s.regional_capacity_scale = (double[]?)previous.regional_capacity_scale?.Clone();
                s.population = new double[child.biomass.Length];
                foreach (var (site, overlap) in Spatial.Footprint(cfg, cell))
                {
                    s.population[site] = previous.population[site] * .07 * overlap;
                    previous.population[site] -= s.population[site];
                    if (previous.population[site] < 1 && previous.foraging != null) previous.foraging.skill[site] = 0;
                }
                if (previous.intelligent_year >= 0)
                {
                    s.intelligent_year = child.birth_year;
                    s.intelligent_cell = cell;
                }
            }
            else Demography.Initialize(child, env, Demography.Habitats(cfg, env)[s.habit], null);
            if (bio.prey_composition != null && s.population != null)
            {
                CityNutrition.InitializeAnimal(child);
                // A feeding partnership is inherited. An unpartnered descendant can acquire
                // one where a food-producing microbe already lives at the site of divergence.
                s.food_partner = parent?.species?.food_partner;
                if (s.food_partner == null && draws[0] < .25)
                {
                    Lineage? partner = null;
                    foreach (var candidate in bio.lineages)
                        if (CityNutrition.EligiblePartner(candidate) && candidate.biomass[cell] > 0 &&
                            (partner == null || candidate.biomass[cell] > partner.biomass[cell]))
                            partner = candidate;
                    s.food_partner = partner?.id;
                }
            }
        }
    }
}
