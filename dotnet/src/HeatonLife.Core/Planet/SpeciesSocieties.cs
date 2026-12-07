using System;
using System.Collections.Generic;
using System.Linq;

namespace HeatonLife.Planet
{
    internal static class SpeciesSocieties
    {
        private static Civilization New(Biosphere bio, Lineage lin, int home, string name, long year)
        {
            var civ = new Civilization
            {
                id = bio.civilizations!.Count + 1,
                founder_species = lin.id,
                home_cell = home,
                name = name,
                founding_year = year,
                member_species = new[] { lin.id },
                standing = new double[bio.resource.Length],
                buried = new double[bio.resource.Length],
                territory = new[] { home }
            };
            if (bio.prey_composition != null) CityFood.Initialize(civ, bio.resource.Length);
            bio.civilizations.Add(civ);
            return civ;
        }

        internal static void Opening(Biosphere bio, Lineage lin, string name, long year, string[]? capabilities = null)
        {
            var civ = bio.civilizations!.Find(c => c.founding_year == year && c.name == name);
            if (civ == null)
            {
                civ = New(bio, lin, lin.birth_cell, name, year);
                civ.stage = civ.peak_stage = "advanced";
                civ.advanced_year = year;
            }
            else
            {
                civ.member_species = civ.member_species.Concat(new[] { lin.id }).ToArray();
            }
            if (capabilities != null)
                civ.surveyed_capabilities = (civ.surveyed_capabilities ?? Array.Empty<string>()).Union(capabilities).ToArray();
            var territory = new HashSet<int>(civ.territory);
            for (int i = 0; i < bio.resource.Length; i++)
                if (lin.species!.population![i] >= 1 && lin.standing_built![i] > 0)
                {
                    territory.Add(i);
                    civ.standing[i] += lin.standing_built[i];
                }
            civ.territory = territory.OrderBy(i => i).ToArray();
        }

        internal static void Inherit(Biosphere bio, Lineage parent, Lineage child)
        {
            if (child.species!.intelligent_year < 0) return;
            foreach (var society in bio.civilizations!)
                if (society.collapse_year < 0 && Array.IndexOf(society.member_species, parent.id) >= 0 &&
                    Array.IndexOf(society.territory, child.birth_cell) >= 0)
                    society.member_species = society.member_species.Concat(new[] { child.id }).ToArray();
        }

        internal static void Decay(Biosphere bio, double decay, double erosion)
        {
            foreach (var society in bio.civilizations!)
                for (int i = 0; i < society.standing.Length; i++)
                {
                    double rubble = society.standing[i] * decay;
                    society.standing[i] -= rubble;
                    society.buried[i] += .2 * rubble - erosion * society.buried[i];
                }
        }

        // For each community and region, at most one society receives new material.
        internal static Dictionary<int, Civilization?[]> Owners(Biosphere bio)
        {
            var owners = new Dictionary<int, Civilization?[]>();
            foreach (var civ in bio.civilizations!)
            {
                if (civ.collapse_year >= 0) continue;
                foreach (int id in civ.member_species)
                {
                    if (!owners.TryGetValue(id, out var cells)) owners[id] = cells = new Civilization?[bio.resource.Length];
                    foreach (int cell in civ.territory) cells[cell] = civ;
                }
            }
            return owners;
        }

        private static bool Building(Biosphere b, Lineage s, int i) =>
            s.species!.population![i] >= 100 && b.knowledge[i] >= .12 && s.standing_built![i] >= Math.Max(1e-12, .01 * s.biomass[i]) && b.construction_flux[i] > 0;

        internal static void Observe(PlanetConfig config, Biosphere bio, long year, Action<string, int, int, string?> record,
                                     bool ecology = false)
        {
            int n = bio.resource.Length;
            var neighbors = Demography.Adjacency(config);
            var owners = Owners(bio);
            foreach (var lin in bio.lineages)
            {
                var s = lin.species!;
                if (lin.extinct || s.population == null) continue;
                if (s.intelligent_year < 0)
                {
                    // A sampled animal needs an inherited ability, a viable population and
                    // sustained shared learning in at least one inhabited region.
                    int site = -1;
                    if (lin.learning >= .4)
                        for (int i = 0; i < n; i++)
                        {
                            if (s.population[i] < 1000 || bio.knowledge[i] < .12) continue;
                            // Shared knowledge can arrive from neighbors. A species also
                            // needs to feed its own community throughout the learning window.
                            if (ecology)
                            {
                                double demand = CityNutrition.Demand(lin, i);
                                if (demand <= 0 || CityNutrition.Supply(lin, i) < demand) continue;
                            }
                            if (site < 0 || s.population[i] > s.population[site]) site = i;
                        }
                    if (site < 0) { s.learning_since = -1; continue; }
                    if (s.learning_since < 0) s.learning_since = year;
                    if (year - s.learning_since < 100_000) continue;
                    s.intelligent_year = year; s.intelligent_cell = site;
                    record("species_intelligent", lin.id, site, null);
                }
                if (!owners.TryGetValue(lin.id, out var claimed)) owners[lin.id] = claimed = new Civilization?[n];
                // Settlements may extend an existing polity across shared borders.
                // Disconnected centers can found independent societies of the same species.
                foreach (var civ in bio.civilizations!.Where(c => c.collapse_year < 0 && c.founder_species == lin.id))
                {
                    var found = new HashSet<int>(civ.territory);
                    var frontier = new Queue<int>(civ.territory);
                    while (frontier.Count > 0)
                        foreach (int c in neighbors[frontier.Dequeue()])
                            if (claimed[c] == null && Building(bio, lin, c)
                                && civ.member_species.All(id => owners[id][c] == null) && found.Add(c))
                            {
                                foreach (int id in civ.member_species) owners[id][c] = civ;
                                frontier.Enqueue(c);
                            }
                    if (found.Count != civ.territory.Length) civ.territory = found.OrderBy(i => i).ToArray();
                }
                int home = -1;
                for (int i = 0; i < n; i++)
                    if (claimed[i] == null && Building(bio, lin, i) && (home < 0 || s.population[i] > s.population[home])) home = i;
                if (home < 0 || bio.civilizations!.Count(c => c.founder_species == lin.id && c.collapse_year < 0) >= 8)
                    s.society_since = -1;
                else if (s.society_since < 0) s.society_since = year;
                else if (year - s.society_since >= 500)
                {
                    var civ = New(bio, lin, home, s.name + " society " + (bio.civilizations!.Count + 1), year);
                    claimed[home] = civ; s.society_since = -1;
                    record("society_founded", civ.id, home, null);
                }
            }
            foreach (var civ in bio.civilizations!)
            {
                if (civ.collapse_year >= 0) continue;
                bool viable = false, skilled = false;
                int fedCity = -1;
                foreach (int id in civ.member_species)
                {
                    var lin = bio.lineages[id - 1];
                    if (lin.extinct) continue;
                    foreach (int i in civ.territory)
                        if (Building(bio, lin, i))
                        {
                            viable = true;
                            if (bio.knowledge[i] >= .25 && lin.standing_built![i] >= Math.Max(1e-11, .08 * lin.biomass[i]))
                            {
                                skilled = true;
                                if (fedCity < 0 && civ.food_surplus_years != null && civ.food_surplus_years[i] >= CityFood.RequiredYears)
                                    fedCity = i;
                            }
                        }
                }
                if (!viable)
                {
                    if (civ.stage == "advanced" && civ.food_observed_years >= CityFood.RequiredYears &&
                        !civ.territory.Any(i => civ.food_surplus_years![i] >= CityFood.RequiredYears))
                        civ.stage = "established";
                    if (civ.stressed_since < 0) civ.stressed_since = year;
                    if (year - civ.stressed_since >= 500)
                    {
                        civ.stage = "collapsed"; civ.collapse_year = year;
                        record("society_collapsed", civ.id, civ.home_cell, CollapseCause(bio, civ));
                    }
                }
                else
                {
                    civ.stressed_since = -1;
                    long age = year - civ.founding_year;
                    bool usesFood = civ.food_surplus_years != null;
                    // Surveyed and upgraded societies keep their recorded stage while the
                    // model collects its first full window of local food observations.
                    bool calibrating = civ.stage == "advanced" && civ.food_observed_years < CityFood.RequiredYears;
                    bool fed = !usesFood || fedCity >= 0 || calibrating;
                    bool meetsOtherRequirements = skilled && (age >= 2000 || civ.advanced_year >= 0);
                    string previous = civ.stage;
                    string stage = meetsOtherRequirements && fed ? "advanced" : age >= 500 || (usesFood && civ.advanced_year >= 0) ? "established" : "building";
                    civ.stage = stage;
                    if (previous == "advanced" && meetsOtherRequirements && !fed)
                        record("society_food_shortfall", civ.id, civ.home_cell, "food_surplus");
                    if (stage == "advanced" && civ.advanced_year < 0)
                    {
                        civ.advanced_year = year;
                        record("society_advanced", civ.id, fedCity >= 0 ? fedCity : civ.home_cell, usesFood ? "steady_food" : null);
                    }
                    else if (usesFood && stage == "advanced" && previous != "advanced")
                        record("society_advanced_again", civ.id, fedCity, "steady_food");
                    if (stage == "advanced" || (stage == "established" && civ.peak_stage == "building")) civ.peak_stage = stage;
                }
            }
        }

        private static string CollapseCause(Biosphere bio, Civilization society)
        {
            // Name the last unmet requirement shared by all of the society's territories.
            int deepest = 0;
            foreach (int id in society.member_species)
            {
                var lin = bio.lineages[id - 1];
                foreach (int i in society.territory)
                {
                    if (lin.species!.population![i] < 100) continue;
                    deepest = Math.Max(deepest, 1);
                    if (bio.knowledge[i] < .12) continue;
                    deepest = Math.Max(deepest, 2);
                    if (lin.standing_built![i] >= Math.Max(1e-12, .01 * lin.biomass[i])) return "construction";
                }
            }
            return deepest == 2 ? "standing_works" : deepest == 1 ? "knowledge" : "population";
        }

        internal static long NextBoundary(PlanetConfig cfg, Biosphere bio, long year, long end)
        {
            void At(long due) { if (due > year && due < end) end = due; }
            foreach (var lin in bio.lineages)
            {
                var s = lin.species!;
                if (lin.extinct) continue;
                if (cfg.water_inventory == 0 && s.population != null)
                    At(year + Demography.WaterlessExtinction(s));
                if (s.intelligent_year < 0 && s.learning_since >= 0) At(s.learning_since + 100_000);
                if (s.society_since >= 0) At(s.society_since + 500);
            }
            foreach (var civ in bio.civilizations!)
                if (civ.collapse_year < 0)
                {
                    // Animal food intake is zero without water. Only the existing extinction
                    // and collapse deadlines can change the outcome until water returns.
                    if (cfg.water_inventory > 0) end = CityFood.NextCheck(civ, year, end);
                    if (civ.stressed_since >= 0) At(civ.stressed_since + 500);
                    if (civ.peak_stage != "advanced") { At(civ.founding_year + 500); At(civ.founding_year + 2000); }
                }
            return end;
        }
    }
}
