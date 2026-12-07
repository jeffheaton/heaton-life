using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed class Lineage
    {
        public SpeciesRecord? species;
        public int id, parent_id, birth_cell;
        public long birth_year;
        public double optimum_k, trophic, skill;
        public double[] biomass = Array.Empty<double>();
        public bool extinct;
        public double? mobility, learning;
        public double[]? standing_built, buried_built;
        public double[]? primary_intake, grazing_intake;

        internal Lineage Copy()
        {
            var clone = (Lineage)MemberwiseClone();
            clone.species = species?.Copy();
            clone.biomass = (double[])biomass.Clone();
            clone.standing_built = (double[]?)standing_built?.Clone();
            clone.buried_built = (double[]?)buried_built?.Clone();
            clone.primary_intake = (double[]?)primary_intake?.Clone();
            clone.grazing_intake = (double[]?)grazing_intake?.Clone();
            return clone;
        }
    }

    public sealed class Biosphere
    {
        public double[] resource = Array.Empty<double>();
        public double[] rock = Array.Empty<double>();
        public double[] knowledge = Array.Empty<double>();
        public double[] infrastructure = Array.Empty<double>();
        public double[] trace = Array.Empty<double>();
        public double[] primary_flux = Array.Empty<double>();
        public double[] construction_flux = Array.Empty<double>();
        public List<Civilization>? civilizations;
        public List<Lineage> lineages = new List<Lineage>();
        public long capacity_refusals;
        public double[]? knowledge_received;
        public double[]? communication_works, grazing_flux;
        public double[]? prey_composition;
        public double? atmospheric_co2_ppm;
    }

    // A read-only accounting of growth and losses in the final accepted interval.
    internal sealed class ExtinctionBudget
    {
        private static readonly string[] Names = { "replacement", "grazing", "water", "cold", "heat" };
        private static readonly string[] Inputs = { "water", "cold", "heat", "light", "material", "prey" };
        private readonly double[] losses = new double[Names.Length];
        private readonly double[] limits = new double[Inputs.Length];
        private double total, growth;
        internal double Thermal, Mortality, PopulationBefore;
        internal string? PopulationCause;

        internal void AssessGrowth(double producer, double grazer, double light, double material,
                                   double prey, double wet, bool cold)
        {
            // Extra retained growth with JUST this input fully favorable, using
            // the same local community and allocation shares as this step.
            double food = producer * light * material + grazer * prey;
            limits[0] += (1 - wet) * Thermal * food;
            limits[cold ? 1 : 2] += (1 - Thermal) * wet * food;
            double fit = wet * Thermal;
            limits[3] += fit * producer * (1 - light) * material;
            limits[4] += fit * producer * light * (1 - material);
            limits[5] += fit * grazer * (1 - prey);
        }

        internal void Add(double eaten, double deaths, double gained, double wet, bool cold)
        {
            // Divide the actual deaths by their competing hazards. Water and
            // temperature enter fitness as a product; split their overlap equally.
            double scale = 0.35 * deaths / Mortality;
            double water = scale * (1 - wet) * (1 + Thermal) / 2;
            double temperature = scale * (1 - Thermal) * (1 + wet) / 2;
            losses[0] += deaths - water - temperature;
            losses[1] += eaten;
            losses[2] += water;
            losses[cold ? 3 : 4] += temperature;
            total += eaten + deaths;
            growth += gained;
        }

        internal void Describe(WorldEvent entry)
        {
            if (PopulationCause != null)
            {
                entry.cause = PopulationCause;
                entry.population_before = PopulationBefore;
                entry.population_after = 0;
            }
            if (total <= 0) return;
            int largest = 0;
            for (int i = 1; i < losses.Length; i++)
                if (losses[i] > losses[largest]) largest = i;
            entry.extinction_pressure = Names[largest];
            entry.before = total;
            entry.after = growth;
            entry.fraction = Math.Min(1, losses[largest] / total);
            int best = 0;
            double runnerUp = 0;
            for (int i = 1; i < limits.Length; i++)
            {
                if (limits[i] > limits[best]) { runnerUp = limits[best]; best = i; }
                else runnerUp = Math.Max(runnerUp, limits[i]);
            }
            if (limits[best] > 1.1 * runnerUp) entry.extinction_growth_limit = Inputs[best];
        }
    }

    public static class Dynamics
    {
        public static Biosphere Initial(PlanetConfig config) => Initial(config, Engine.PreviousModel);

        public static Biosphere Initial(PlanetConfig config, string model)
        {
            int n = config.bands * config.sectors;
            return new Biosphere
            {
                civilizations = Engine.HasSpecies(model) ? new List<Civilization>() : null,
                atmospheric_co2_ppm = Engine.HasNativeCarbon(model) ? CarbonCycle.ReferencePpm : (double?)null,
                prey_composition = Engine.HasCityNutrition(model) ? new double[n * SpeciesEcology.Groups.Length] : null,
                resource = PlanetMath.Filled(n, 0.8),
                rock = PlanetMath.Filled(n, 2.2),
                knowledge = new double[n],
                infrastructure = new double[n],
                trace = new double[n],
                primary_flux = new double[n],
                construction_flux = new double[n],
                knowledge_received = Engine.HasCulture(model) ? new double[4 * n] : null,
                communication_works = Engine.HasFeeding(model) ? new double[n] : null,
                grazing_flux = Engine.HasFeeding(model) ? new double[n] : null
            };
        }

        public static Biosphere Copy(Biosphere b) => new Biosphere
        {
            atmospheric_co2_ppm = b.atmospheric_co2_ppm,
            civilizations = b.civilizations?.ConvertAll(c => c.Copy()),
            prey_composition = (double[]?)b.prey_composition?.Clone(),
            resource = (double[])b.resource.Clone(),
            rock = (double[])b.rock.Clone(),
            knowledge = (double[])b.knowledge.Clone(),
            infrastructure = (double[])b.infrastructure.Clone(),
            trace = (double[])b.trace.Clone(),
            primary_flux = (double[])b.primary_flux.Clone(),
            construction_flux = (double[])b.construction_flux.Clone(),
            knowledge_received = (double[]?)b.knowledge_received?.Clone(),
            communication_works = (double[]?)b.communication_works?.Clone(),
            grazing_flux = (double[]?)b.grazing_flux?.Clone(),
            lineages = b.lineages.ConvertAll(x => x.Copy()),
            capacity_refusals = b.capacity_refusals
        };

        public static bool Active(Biosphere bio) =>
            bio.lineages.Exists(lin => !lin.extinct) || Array.Exists(bio.infrastructure, w => w >= 1e-8);

        public static double[] Cover(Biosphere bio)
        {
            var surface = new double[bio.resource.Length];
            foreach (var lin in bio.lineages)
                if (!lin.extinct)
                    for (int i = 0; i < surface.Length; i++)
                        surface[i] += lin.biomass[i] * (1 - lin.trophic);
            for (int i = 0; i < surface.Length; i++)
                surface[i] = surface[i] / (0.25 + surface[i]);
            return surface;
        }

        private static double BoundedTrait(double parent, double u)
        {
            double x = parent + 0.42 * (2 * u - 1);
            return 1 - Math.Abs(1 - Math.Abs(x));
        }

        public static string Proposal(PlanetConfig config, Biosphere bio, Environment env, int cell,
                                      string kind, double[] draws, long year, int lineageCap = 0)
            => Proposal(config, bio, env, cell, kind, draws, year, lineageCap, ecology: false);

        internal static string Proposal(PlanetConfig config, Biosphere bio, Environment env, int cell,
                                        string kind, double[] draws, long year, int lineageCap, bool ecology)
        {
            var living = bio.lineages.FindAll(lin => !lin.extinct);
            int n = bio.resource.Length;
            double packet, optimum, trophic, skill;
            bool culture = bio.knowledge_received != null;
            double? mobility = null, learning = null;
            double[] donor;
            int parentId;
            if (kind == "origin")
            {
                double suitability = env.wet[cell] * Math.Max(0, 1 - Math.Abs(env.temperature_k[cell] - 296) / 32);
                packet = 0.00012 * n;
                if (draws[0] >= suitability || bio.resource[cell] < packet) return "";
                parentId = 0;
                optimum = 285 + 28 * draws[1];
                trophic = 0.08 * draws[2];
                skill = 0.12 * draws[3];
                if (culture) { mobility = 0.5; learning = 0.08; }
                donor = bio.resource;
            }
            else if (kind == "mutation")
            {
                double total = 0;
                foreach (var lineage in living) total += lineage.biomass[cell];
                if (total <= 0 || draws[0] >= total / (0.10 + total)) return "";
                // A common local species supplies more founders, with diminishing returns
                // once a breeding population is large. A viable minority can still branch.
                double ParentWeight(Lineage l)
                {
                    double local = l.biomass[cell];
                    if (!ecology) return local;
                    return .07 * local < 1e-7 * n ? 0 : local / (.10 + local);
                }
                double totalWeight = total;
                if (ecology)
                {
                    totalWeight = 0;
                    foreach (var candidate in living) totalWeight += ParentWeight(candidate);
                }
                if (totalWeight <= 0) return "";
                double marker = draws[1] * totalWeight, cumulative = 0;
                Lineage parent = living[living.Count - 1];
                foreach (var candidate in living)
                {
                    cumulative += ParentWeight(candidate);
                    if (marker < cumulative) { parent = candidate; break; }
                }
                packet = 0.07 * parent.biomass[cell];
                if (packet < 1e-7 * n) return "";
                parentId = parent.id;
                int axis = (int)(draws[2] * (culture ? 5 : 3));
                optimum = parent.optimum_k + (axis == 0 ? 12 * (2 * draws[3] - 1) : 0);
                trophic = axis == 1 ? BoundedTrait(parent.trophic, draws[3]) : parent.trophic;
                skill = axis == 2 ? BoundedTrait(parent.skill, draws[3]) : parent.skill;
                if (culture)
                {
                    mobility = axis == 3 ? BoundedTrait(parent.mobility!.Value, draws[3]) : parent.mobility;
                    learning = axis == 4 ? BoundedTrait(parent.learning!.Value, draws[3]) : parent.learning;
                }
                donor = parent.biomass;
            }
            else throw new ArgumentException("Unknown proposal kind");
            if (bio.civilizations != null && parentId == 0)
            {
                string founderGroup = draws[2] < .5 ? "Bacteria" : "Archaea";
                if (bio.lineages.Exists(l => l.species!.group == founderGroup)) return "";
            }
            if (lineageCap > 0 && living.Count >= lineageCap) { bio.capacity_refusals++; return ""; }
            if (bio.civilizations != null && parentId > 0 &&
                !SpeciesEcology.Diverged(bio.lineages[parentId - 1], (int)(draws[2] * 5), draws, year)) return "";
            var biomass = new double[n];
            if (bio.civilizations != null && parentId > 0)
            {
                // A distinct species represents a breeding population in a geographic
                // pocket. Refining the grid subdivides its area and its individuals.
                foreach (var (site, overlap) in Spatial.Footprint(config, cell))
                {
                    biomass[site] = donor[site] * .07 * overlap;
                    donor[site] -= biomass[site];
                }
            }
            else
            {
                donor[cell] -= packet;
                biomass[cell] = packet;
            }
            bio.lineages.Add(new Lineage
            {
                id = bio.lineages.Count + 1,
                parent_id = parentId,
                birth_year = year,
                birth_cell = cell,
                optimum_k = optimum,
                trophic = trophic,
                skill = skill,
                biomass = biomass,
                mobility = mobility,
                learning = learning,
                standing_built = culture ? new double[n] : null,
                buried_built = culture ? new double[n] : null,
                primary_intake = bio.grazing_flux != null ? new double[n] : null,
                grazing_intake = bio.grazing_flux != null ? new double[n] : null
            });
            if (bio.civilizations != null)
            {
                var child = bio.lineages[bio.lineages.Count - 1];
                SpeciesEcology.Identified(config, bio, env, child, draws, ecology);
                if (parentId > 0) SpeciesSocieties.Inherit(bio, bio.lineages[parentId - 1], child);
            }
            return kind;
        }

        public static void Evolve(PlanetConfig config, Biosphere bio, Environment env, long dt_years, string variant)
            => Evolve(config, bio, env, dt_years, variant, exactGeology: false);

        public static void Evolve(PlanetConfig config, Biosphere bio, Environment env, long dt_years,
                                  string variant, bool exactGeology)
            => Evolve(config, bio, env, dt_years, variant, exactGeology, linearDispersal: false);

        internal static void Evolve(PlanetConfig config, Biosphere bio, Environment env, long dt_years,
                                    string variant, bool exactGeology, bool linearDispersal, bool sphericalDispersal = false,
                                    Dictionary<int, ExtinctionBudget>? extinctions = null, bool ecology = false,
                                    bool practices = false, long endYear = 0, bool recordPractice = true)
        {
            if (dt_years <= 0) throw new ArgumentOutOfRangeException(nameof(dt_years));
            double h = dt_years / 1_000_000.0;
            int n = bio.resource.Length;
            var living = bio.lineages.FindAll(lin => !lin.extinct);
            if (practices)
                foreach (var animal in living)
                    if (animal.species?.population != null) animal.species.foraging ??= ForagingPractice.Create(n);
            var habitatMap = bio.civilizations != null ? Demography.Habitats(config, env) : null;
            var habitats = habitatMap != null ? living.ConvertAll(l => habitatMap[l.species!.habit]) : null;
            var owners = bio.civilizations is { Count: > 0 } ? SpeciesSocieties.Owners(bio) : null;
            var budgets = new ExtinctionBudget?[living.Count];
            if (extinctions != null)
            {
                // Grazers cannot consume the trophic fraction of a population.
                // Even the harshest mortality rate is below 1/Myr. Skip families
                // certain to survive, with a generous margin for roundoff.
                double survivalFloor = Math.Exp(-h);
                for (int j = 0; j < living.Count; j++)
                    if (PlanetMath.Sum(living[j].biomass) * living[j].trophic * survivalFloor <= 2e-8 * n)
                        budgets[j] = new ExtinctionBudget();
            }
            double traceErosion = 1 - Math.Exp(-0.003 * h), sorption = 1 - Math.Exp(-0.020 * h);
            double decay = 1 - Math.Exp(-0.09 * h);
            if (owners != null) SpeciesSocieties.Decay(bio, decay, traceErosion);
            bool culture = bio.knowledge_received != null;
            bool twoUses = variant == "two_uses" || variant == "two_uses_no_exchange";
            if ((twoUses || variant == "no_exchange") && bio.grazing_flux == null)
                throw new ArgumentException("This variant requires model 0.4.0", nameof(variant));
            var previousKnowledge = twoUses ? (double[])bio.knowledge.Clone() : null;
            var previousCommunication = twoUses ? (double[])bio.communication_works!.Clone() : null;
            var contact = culture ? new double[n] : null;
            if (culture)
            {
                // An extinct lineage's structures and buried material keep aging in place.
                foreach (var lin in bio.lineages)
                {
                    for (int i = 0; i < n; i++)
                    {
                        double rubble = lin.standing_built![i] * decay;
                        lin.standing_built![i] -= rubble;
                        lin.buried_built![i] -= lin.buried_built![i] * traceErosion;
                        lin.buried_built![i] += 0.20 * rubble;
                    }
                }
            }
            var foodWeb = bio.prey_composition != null ? new RegionalFoodWeb(bio, living, ecology) : null;
            var niches = ecology ? living.ConvertAll(l => new HabitatTraits(l.species!.group)) : null;
            var fix = new double[living.Count];
            var grazing = new double[living.Count];
            var survival = new double[living.Count];
            for (int i = 0; i < n; i++)
            {
                double eroded = bio.trace[i] * traceErosion;
                if (exactGeology)
                {
                    double releaseRate = 0.016 * config.geological_activity * env.mixing[i];
                    double totalRate = releaseRate + 0.020;
                    double x = totalRate * h;
                    // Resolve 1 - exp(-x) at very short intervals on .NET Standard.
                    double fraction = x < 1e-5 ? x * (1 - x * (0.5 - x / 6)) : 1 - Math.Exp(-x);
                    double transfer = (releaseRate * bio.rock[i] - 0.020 * bio.resource[i]) * fraction / totalRate;
                    bio.rock[i] += eroded - transfer;
                    bio.resource[i] += transfer;
                }
                else
                {
                    double released = bio.rock[i] * (1 - Math.Exp(-0.016 * h * config.geological_activity * env.mixing[i]));
                    double buried = bio.resource[i] * sorption;
                    bio.rock[i] += buried + eroded - released;
                    bio.resource[i] += released - buried;
                }
                bio.trace[i] -= eroded;
                double stock = bio.resource[i], k = bio.knowledge[i], works = bio.infrastructure[i];
                double processing = twoUses ? works - previousCommunication![i] : works;
                double accessible = 0;
                if (foodWeb == null)
                    foreach (var lineage in living) accessible += lineage.biomass[i] * (1 - lineage.trophic);
                else
                    accessible = foodWeb.MeasurePrey(i);
                for (int j = 0; j < living.Count; j++)
                {
                    var lin = living[j];
                    double b = lin.biomass[i], t = lin.trophic, s = lin.skill;
                    double width = (15 + 20 * s) * (niches == null ? 1 : niches[j].ThermalWidth);
                    double offset = (env.temperature_k[i] - lin.optimum_k) / width;
                    double thermal = Math.Max(0, 1 - offset * offset);
                    double wet = habitats == null ? env.wet[i] : habitats[j][i];
                    if (niches != null && niches[j].WaterConserving) wet = Math.Sqrt(wet);
                    double fit = wet * thermal;
                    double light = env.light[i] / (0.5 + env.light[i]);
                    double capture = (1 + 0.45 * processing / (0.08 + processing)) * light;
                    fix[j] = h * b * 1.8 * fit * (1 - t) * capture * stock / (0.15 + stock);
                    double grazingEffort = foodWeb?.GrazingEffort(j) ?? t;
                    grazing[j] = h * b * 2.0 * fit * grazingEffort * accessible / (0.08 + accessible);
                    double mortality = 0.18 + 0.14 * s * s + 0.10 * t * t + 0.35 * (1 - fit);
                    if (niches != null) mortality += niches[j].Upkeep;
                    if (culture) mortality += 0.08 * lin.mobility!.Value * lin.mobility!.Value;
                    survival[j] = Math.Exp(-h * mortality);
                    var budget = budgets[j];
                    if (budget != null) { budget.Thermal = thermal; budget.Mortality = mortality; }
                }

                foodWeb?.ShareProduction(fix);
                double requested = PlanetMath.Sum(fix), fixedStock = Math.Min(stock, requested);
                double fixScale = requested > 0 ? fixedStock / requested : 0;
                double requestedFood = PlanetMath.Sum(grazing), food = Math.Min(accessible, requestedFood);
                double foodScale = requestedFood > 0 ? food / requestedFood : 0;
                double preyShare = accessible > 0 ? food / accessible : 0;
                double returned = 0.55 * food, build = 0, study = 0, support = 0, sharedLearning = 0;
                double assimilatedGrazing = 0;
                for (int j = 0; j < living.Count; j++)
                {
                    var lin = living[j];
                    double b = lin.biomass[i];
                    double exposure = foodWeb?.PreyFraction(j) ?? (1 - lin.trophic);
                    double remaining = b * (1 - exposure * preyShare);
                    double loss = remaining * (1 - survival[j]);
                    double primary = fix[j] * fixScale, grazed = 0.45 * grazing[j] * foodScale;
                    if (practices && lin.species?.foraging is ForagingPractice practice)
                    {
                        double kept = practice.AdjustHarvest(i, primary, grazed, loss + (b - remaining),
                            lin.species.population![i], endYear, variant != "without_foraging", recordPractice);
                        grazed += kept;
                        returned -= kept;
                    }
                    double intake = primary + grazed;
                    if (lin.species?.food_rates is double[] rates)
                    {
                        rates[i] = primary / h;
                        rates[n + i] = grazed / h;
                        // Replacing tissue eaten locally is also a cost. Consuming the
                        // city's own animals can never, by itself, fund a surplus.
                        rates[2 * n + i] = (loss + (b - remaining)) / h;
                    }
                    if (bio.grazing_flux != null)
                    {
                        lin.primary_intake![i] += primary;
                        lin.grazing_intake![i] += grazed;
                        assimilatedGrazing += grazed;
                    }
                    double learning = lin.learning ?? lin.skill;
                    if (lin.species?.population is double[] population && population[i] >= 1)
                    {
                        // Local exchange of learned behavior depends on the number of
                        // interacting animals, even when each individual's biomass is small.
                        double people = population[i];
                        double encounters = people / (people + 10000);
                        if (ecology) encounters = Math.Min(encounters, b / (.02 + b));
                        sharedLearning = Math.Max(sharedLearning, ecology ? learning * learning * encounters :
                            learning * learning * people / (people + 10000));
                    }
                    double effort = intake * 0.24 * learning;
                    var budget = budgets[j];
                    if (budget != null)
                    {
                        bool cold = env.temperature_k[i] < lin.optimum_k;
                        double wet = habitats == null ? env.wet[i] : habitats[j][i];
                        if (niches != null && niches[j].WaterConserving) wet = Math.Sqrt(wet);
                        budget.Add(b - remaining, loss, intake - effort, wet, cold);
                        double retained = h * b * (1 - 0.24 * learning);
                        double producer = retained * 1.8 * (1 - lin.trophic) * (1 + 0.45 * processing / (0.08 + processing));
                        if (foodWeb != null && lin.species!.population != null)
                            producer *= foodWeb.ProductionShare(j);
                        double grazer = retained * 0.45 * 2.0 * (foodWeb?.GrazingEffort(j) ?? lin.trophic);
                        budget.AssessGrowth(producer * (requested > 0 ? fixScale : 1), grazer * (requestedFood > 0 ? foodScale : 1),
                            env.light[i] / (0.5 + env.light[i]), stock / (0.15 + stock), accessible / (0.08 + accessible), wet, cold);
                    }
                    double construction = effort * k / (0.35 + k);
                    if (habitatMap != null && (lin.species!.intelligent_year < 0 || habitatMap["land"][i] <= 0))
                        construction = 0;
                    build += 0.60 * construction;
                    if (owners != null && owners.TryGetValue(lin.id, out var claims) && claims[i] is Civilization civ) civ.standing[i] += .60 * construction;
                    if (culture) lin.standing_built![i] += 0.60 * construction;
                    study += effort - construction;
                    returned += loss + effort - 0.60 * construction;
                    lin.biomass[i] = remaining - loss + intake - effort;
                    support += learning * lin.biomass[i];
                }
                double rubble = works * decay;
                bio.trace[i] += 0.20 * rubble;
                bio.resource[i] = stock - fixedStock + returned + 0.80 * rubble;
                bio.infrastructure[i] = works - rubble + build;
                if (bio.grazing_flux != null) bio.grazing_flux[i] = assimilatedGrazing / h;
                if (twoUses)
                {
                    double gap = 0;
                    foreach (int neighbor in Physics.Neighbors(config, i))
                        gap = Math.Max(gap, previousKnowledge![neighbor] - k);
                    double communicationNeed = gap / (0.10 + gap);
                    double processingNeed = 0.15 / (0.15 + stock);
                    double share = communicationNeed / (communicationNeed + processingNeed);
                    bio.communication_works![i] = previousCommunication![i] * (1 - decay) + share * build;
                }
                double innovation = variant == "no_learning" ? 0 : 3.0 * study / h + .15 * sharedLearning;
                double forgetting = 0.08 / (1 + 3 * support), rate = innovation + forgetting;
                double target = innovation / rate;
                bio.knowledge[i] = k + (target - k) * (1 - Math.Exp(-h * rate));
                bio.primary_flux[i] = fixedStock / h;
                bio.construction_flux[i] = build / h;
                if (culture) contact![i] = support / (0.1 + support);
            }

            if (living.Count == 0) return;
            if (culture && variant != "no_learning" && variant != "no_exchange" && variant != "two_uses_no_exchange")
            {
                if (sphericalDispersal) KnowledgeFront.Copy(config, bio, contact!, h, previousCommunication);
                else SpreadKnowledge(config, bio, contact!, h, previousCommunication);
            }
            var sphere = sphericalDispersal ? SphericalMesh.Get(config.bands, config.sectors) : null;
            var edges = new List<(int, int)>();
            if (sphere == null)
            {
                for (int i = 0; i < n; i++)
                    foreach (int j in Physics.Neighbors(config, i))
                        if (i < j) edges.Add((i, j));
            }
            for (int family = 0; family < living.Count; family++)
            {
                var lin = living[family];
                if (practices)
                    lin.species?.foraging?.Learn(lin, habitats![family], Demography.Adjacency(config), dt_years, endYear, variant, recordPractice);
                double mobility = culture ? 0.25 + 1.5 * lin.mobility!.Value : 1.0;
                if (sphere != null) sphere.Disperse(lin.biomass, h, mobility,
                    ecology && lin.species!.habit != "any" && lin.species.group != "Birds" ? habitats![family] : null);
                else
                {
                    double edgeRate = 0.012 * (n / 24.0) * mobility;
                    int passes = linearDispersal ? Math.Max(1, (int)Math.Ceiling(8 * edgeRate * h)) : 1;
                    double exchange = linearDispersal ? edgeRate * h / passes : (1 - Math.Exp(-4 * edgeRate * h)) / 4;
                    for (int pass = 0; pass < passes; pass++)
                    {
                        var old = (double[])lin.biomass.Clone();
                        foreach (var (i, j) in edges)
                        {
                            double moved = exchange * (old[i] - old[j]);
                            lin.biomass[i] -= moved;
                            lin.biomass[j] += moved;
                        }
                    }
                }
                if (PlanetMath.Sum(lin.biomass) < 1e-8 * n)
                {
                    for (int i = 0; i < n; i++)
                    {
                        bio.resource[i] += lin.biomass[i];
                        lin.biomass[i] = 0;
                    }
                    lin.extinct = true;
                    if (budgets[family] is ExtinctionBudget budget) extinctions![lin.id] = budget;
                }
                if (habitats != null) Demography.Advance(config, bio, lin, env, habitats[family], dt_years, extinctions, ecology);
                if (practices && lin.species?.foraging is ForagingPractice observedPractice)
                    observedPractice.AfterDemography(lin.species.population!, endYear, recordPractice);
            }
        }

        private static void SpreadKnowledge(PlanetConfig config, Biosphere bio, double[] contact, double h,
                                            double[]? previousCommunication)
        {
            int n = bio.resource.Length;
            var known = (double[])bio.knowledge.Clone();
            double rate = (1 - Math.Exp(-4 * 0.02 * (n / 24.0) * h)) / 4;
            for (int i = 0; i < n; i++)
            {
                if (contact[i] == 0) continue;
                // Neighbors is always in west/east/south/north order with absent polar faces omitted.
                int slot = 0;
                foreach (int j in Physics.Neighbors(config, i))
                {
                    if (slot == 2 && i < config.sectors) slot = 3;
                    if (known[j] > known[i])
                    {
                        double edgeRate = rate;
                        if (previousCommunication != null)
                        {
                            double a = previousCommunication![i], b = previousCommunication![j];
                            double boost = 1 + Math.Min(a / (0.08 + a), b / (0.08 + b));
                            edgeRate = (1 - Math.Exp(-4 * 0.02 * (n / 24.0) * h * boost)) / 4;
                        }
                        double copied = edgeRate * Math.Min(contact[i], contact[j]) * (known[j] - known[i]);
                        bio.knowledge[i] += copied;
                        bio.knowledge_received![4 * i + slot] += copied;
                    }
                    slot++;
                }
            }
        }

        public static Dictionary<string, double> Metrics(Biosphere bio)
        {
            int n = bio.resource.Length;
            var living = bio.lineages.FindAll(lin => !lin.extinct);
            var siteBiomass = new double[n];
            double consumer = 0, totalMass = 0, squaredMass = 0;
            foreach (var lin in living)
            {
                double mass = PlanetMath.Sum(lin.biomass);
                totalMass += mass;
                squaredMass += mass * mass;
                consumer += mass * lin.trophic;
                for (int i = 0; i < n; i++) siteBiomass[i] += lin.biomass[i];
            }
            double biomass = PlanetMath.Sum(siteBiomass) / n;
            double pools = PlanetMath.Sum(bio.resource) / n + PlanetMath.Sum(bio.rock) / n
                         + PlanetMath.Sum(bio.infrastructure) / n + PlanetMath.Sum(bio.trace) / n;
            double material = biomass + pools;
            int built = 0, occupied = 0;
            for (int i = 0; i < n; i++)
            {
                if (siteBiomass[i] >= 0.001) occupied++;
                if (bio.knowledge[i] >= 0.15 && bio.infrastructure[i] >= 0.015 && bio.construction_flux[i] >= 0.003)
                    built++;
            }
            return new Dictionary<string, double>
            {
                ["biomass"] = biomass,
                ["occupied_fraction"] = (double)occupied / n,
                ["consumer_fraction"] = biomass > 0 ? (consumer / n) / biomass : 0,
                ["diversity"] = living.Count,
                ["knowledge"] = PlanetMath.Sum(bio.knowledge) / n,
                ["effective_diversity"] = squaredMass > 0 ? totalMass * totalMass / squaredMass : 0,
                ["infrastructure"] = PlanetMath.Sum(bio.infrastructure) / n,
                ["construction_rate"] = PlanetMath.Sum(bio.construction_flux) / n,
                ["built_fraction"] = (double)built / n,
                ["trace"] = PlanetMath.Sum(bio.trace) / n,
                ["resource"] = PlanetMath.Sum(bio.resource) / n,
                ["rock"] = PlanetMath.Sum(bio.rock) / n,
                ["material"] = material,
                ["material_error"] = material - 3.0,
                ["primary_rate"] = PlanetMath.Sum(bio.primary_flux) / n,
                ["capacity_refusals"] = bio.capacity_refusals
            };
        }
    }
}
