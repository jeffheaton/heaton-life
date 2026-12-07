using System;
using System.Linq;

namespace HeatonLife.Planet
{
    internal static class SpeciesValidation
    {
        private static bool Natural(double v) => v >= 0 && v < double.PositiveInfinity;
        private static bool ArrayValid(double[]? data, int n) => data != null && data.Length == n && data.All(Natural);
        internal static void Validate(Biosphere bio, PlanetConfig config, int n, long anchor, string model)
        {
            if (bio == null || bio.lineages == null) throw new ArgumentException("Missing biosphere");
            bool nutrition = Engine.HasCityNutrition(model);
            if (nutrition ? !ArrayValid(bio.prey_composition, n * SpeciesEcology.Groups.Length) : bio.prey_composition != null)
                throw new ArgumentException("Invalid regional food-web record.");
            if (!Engine.HasSpecies(model))
            {
                if (bio.civilizations != null || bio.lineages.Any(l => l?.species != null))
                    throw new ArgumentException("Species/civilization histories require model 0.8.0");
                return;
            }
            if (bio.civilizations == null) throw new ArgumentException("Missing civilization history");
            foreach (var lin in bio.lineages)
            {
                var s = lin?.species;
                if (lin == null || s == null || string.IsNullOrWhiteSpace(s.name) || !SpeciesEcology.Groups.Contains(s.group) ||
                    !SpeciesEcology.Habits.Contains(s.habit) || !(Natural(s.capacity_scale) && Natural(s.births) && Natural(s.deaths) &&
                    Natural(s.migrants) && Natural(s.divergence)) || s.learning_since < -1 || s.learning_since > anchor ||
                    s.society_since < -1 || s.society_since > anchor || s.intelligent_year < -1 || s.intelligent_year > anchor)
                    throw new ArgumentException("Invalid species record");
                if (SpeciesEcology.Animal(s.group) ? !ArrayValid(s.population, n) || s.capacity_scale <= 0 : s.population != null || s.capacity_scale != 0)
                    throw new ArgumentException("Invalid regional species populations");
                if (s.regional_capacity_scale != null && (s.population == null || !ArrayValid(s.regional_capacity_scale, n)))
                    throw new ArgumentException("Invalid surveyed regional carrying capacities");
                if ((nutrition && s.population != null) ? !ArrayValid(s.food_rates, n * 3) : s.food_rates != null)
                    throw new ArgumentException("Invalid animal food budget.");
                if (s.foraging is ForagingPractice p)
                {
                    if (!Engine.HasPractices(model) || s.population == null ||
                        !ArrayValid(p.skill, n) || !ArrayValid(p.unaided_ratio, n) || !ArrayValid(p.aided_ratio, n) ||
                        !ArrayValid(p.shortage_population_before, n) || !ArrayValid(p.shortage_population_after, n) ||
                        p.learned_year?.Length != n || p.source_cell?.Length != n || p.shortage_year?.Length != n)
                        throw new ArgumentException("Invalid foraging practice records.");
                    var ends = Demography.Adjacency(config);
                    for (int cell = 0; cell < n; cell++)
                    {
                        long learned = p.learned_year[cell], shortage = p.shortage_year[cell];
                        int source = p.source_cell[cell];
                        if (p.skill[cell] > 1 || ((lin.extinct || s.population[cell] < 1) && p.skill[cell] > 0) ||
                            (learned == -1 ? (p.skill[cell] >= .5 || source != -1) : (learned < lin.birth_year || learned > anchor)) ||
                            (source != -1 && (Array.IndexOf(ends[cell], source) < 0 ||
                                p.learned_year[source] < 0 || p.learned_year[source] >= learned)) ||
                            (shortage == -1 ? (p.unaided_ratio[cell] != 0 || p.aided_ratio[cell] != 0 ||
                                p.shortage_population_before[cell] != 0 || p.shortage_population_after[cell] != 0) :
                                (shortage < lin.birth_year || shortage > anchor || p.shortage_population_before[cell] < 1 || p.unaided_ratio[cell] > 1 ||
                                p.aided_ratio[cell] + 1e-12 < p.unaided_ratio[cell] || p.aided_ratio[cell] > 1 + 1e-12)))
                            throw new ArgumentException("Inconsistent regional foraging history.");
                    }
                }
                if (s.food_partner is int partner && (!nutrition || s.population == null || partner < 1 || partner > bio.lineages.Count ||
                    !CityNutrition.EligiblePartner(bio.lineages[partner - 1], allowExtinct: true)))
                    throw new ArgumentException("Invalid microbial food partner.");
                if ((s.intelligent_year < 0 && s.intelligent_cell != -1) || (s.intelligent_year >= 0 &&
                   (s.intelligent_year < lin.birth_year || s.population == null || s.intelligent_cell < 0 || s.intelligent_cell >= n)))
                    throw new ArgumentException("Inconsistent species intelligence record");
                if (lin.extinct && s.population != null && Array.Exists(s.population, x => x != 0))
                    throw new ArgumentException("Extinct species has surviving inhabitants");
            }
            string[] stages = { "building", "established", "advanced" };
            int expected = 1;
            var claims = new System.Collections.Generic.HashSet<(int, int)>();
            var standing = new double[n];
            var buried = new double[n];
            foreach (var c in bio.civilizations)
            {
                if (c == null || c.surveyed_capabilities != null && !TechnologySurvey.Valid(c.surveyed_capabilities) || c.id != expected++ || c.founder_species < 1 || c.founder_species > bio.lineages.Count ||
                   string.IsNullOrWhiteSpace(c.name) || c.home_cell < 0 || c.home_cell >= n || c.founding_year < 0 || c.founding_year > anchor ||
                   c.advanced_year < -1 || c.advanced_year > anchor || c.collapse_year < -1 || c.collapse_year > anchor ||
                   c.stressed_since < -1 || c.stressed_since > anchor || !stages.Contains(c.peak_stage) ||
                   (c.collapse_year >= 0 ? c.stage != "collapsed" : !stages.Contains(c.stage)) ||
                   c.member_species == null || !c.member_species.Contains(c.founder_species) || c.member_species.Any(id => id < 1 || id > bio.lineages.Count) ||
                   c.member_species.Distinct().Count() != c.member_species.Length || c.territory == null ||
                   c.territory.Any(i => i < 0 || i >= n) || c.territory.Distinct().Count() != c.territory.Length ||
                   !ArrayValid(c.standing, n) || !ArrayValid(c.buried, n))
                    throw new ArgumentException("Invalid civilization history");
                if (bio.prey_composition != null)
                {
                    var years = c.food_surplus_years;
                    long observed = c.food_observed_years ?? -1;
                    if (years == null || years.Length != n || observed < 0 || observed > (c.collapse_year >= 0 ? c.collapse_year : anchor) - c.founding_year ||
                        years.Any(value => value < 0 || value > observed))
                        throw new ArgumentException("Invalid city food observation history");
                    var territory = new System.Collections.Generic.HashSet<int>(c.territory);
                    for (int i = 0; i < n; i++)
                        if (years[i] != 0 && !territory.Contains(i))
                            throw new ArgumentException("Food surplus recorded outside the society's territory");
                }
                else if (c.food_observed_years != null || c.food_surplus_years != null)
                    throw new ArgumentException("City food observations require a food history");
                var founder = bio.lineages[c.founder_species - 1].species!;
                if (founder.intelligent_year < 0 || founder.intelligent_year > c.founding_year
                    || !c.territory.Contains(c.home_cell)
                    || c.advanced_year >= 0 && (c.advanced_year < c.founding_year || c.peak_stage != "advanced")
                    || c.advanced_year < 0 && (c.stage == "advanced" || c.peak_stage == "advanced")
                    || c.collapse_year >= 0 && (c.collapse_year < c.founding_year || c.collapse_year < c.advanced_year)
                    || c.member_species.Any(id => bio.lineages[id - 1].species!.intelligent_year < 0))
                    throw new ArgumentException("Inconsistent civilization chronology or territory");
                foreach (int region in c.territory)
                    if (c.collapse_year < 0)
                        foreach (int id in c.member_species)
                            if (!claims.Add((id, region)))
                                throw new ArgumentException("A population belongs to two active societies in this region");
                for (int i = 0; i < n; i++)
                {
                    standing[i] += c.standing[i];
                    buried[i] += c.buried[i];
                }
            }
            if (bio.infrastructure == null || bio.infrastructure.Length != n || bio.trace == null || bio.trace.Length != n)
                throw new ArgumentException("Missing regional structure totals");
            for (int i = 0; i < n; i++)
                if (standing[i] > bio.infrastructure[i] + 1e-9 || buried[i] > bio.trace[i] + 1e-9)
                    throw new ArgumentException("Attributed society structures exceed regional totals");

        }
    }
}
