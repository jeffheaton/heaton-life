using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Compact, inherited body plans. Ecological work uses the numeric traits;
    /// the public group name describes the anatomy to observers.</summary>
    public sealed partial class PlanetsAnimal
    {
        public string Group { get; }
        public string Trait { get; }
        public string Diet { get; }
        public int CultureSlot { get; }
        public int SpeciesId { get; internal set; }
        public int ParentId { get; internal set; }
        public double Upkeep { get; }
        public double PlantDiet { get; }
        public double Manipulation { get; }
        public double Learning { get; }
        public FoodWebPopulation Population { get; }
        internal readonly int ParentSlot;
        public readonly double BodySize;
        internal PlanetsInheritanceTrait? inheritanceTrait;
        public bool IsInherited => inheritanceTrait != null;
        public int ParentCapacity => inheritanceTrait?.ParentCapacity ?? SequenceCapacity;
        public int SequenceCapacity => inheritanceTrait?.Capacity ?? BasalCapacity;
        public int BasalCapacity => PlanetsWorkshopCrew.AncestralCapacity(BodySize, Learning);
        public double AddedDevelopmentCost => inheritanceTrait?.DevelopmentCost ?? 0;
        public double DevelopmentFoodPaid => inheritanceTrait?.FoodPaid ?? 0;
        public double FoodUnlocked => inheritanceTrait?.FoodUnlocked ?? 0;
        public long FoundingYear => inheritanceTrait?.Year ?? -1;
        public int FoundingRegion => inheritanceTrait?.Region ?? -1;
        public double FounderBiomass => inheritanceTrait?.FounderBiomass ?? 0;
        public double ParentStockBefore => inheritanceTrait?.ParentStockBefore ?? 0;

        internal readonly double MoistureTolerance, ColdTolerance, MovementRate;
        internal readonly double[] Reproduction, Sites, Suitability;

        internal PlanetsAnimal(int index, int parent, int regions, int seed, string group, string trait, string diet,
            double bodySize, double plantDiet, double moistureTolerance, double coldTolerance, double movement, double upkeep,
            double manipulation, double learning)
        {
            CultureSlot = 2 + index; ParentSlot = parent; Group = group; Trait = trait; Diet = diet;
            BodySize = bodySize; PlantDiet = plantDiet; MoistureTolerance = moistureTolerance; ColdTolerance = coldTolerance;
            MovementRate = movement; Upkeep = upkeep; Manipulation = manipulation; Learning = learning;
            Population = new FoodWebPopulation(regions, group, seed, (ulong)(530 + index));
            Reproduction = new double[regions]; Sites = new double[regions]; Suitability = new double[regions];
        }
    }

    public readonly struct PlanetsLandEvent
    {
        public long Year { get; }
        public int Region { get; }
        public int SpeciesId { get; }
        public int ParentId { get; }
        public string Group { get; }
        public string Trait { get; }
        public string Diet { get; }
        public string Kind { get; }
        public bool Inherited { get; }
        public int ParentCapacity { get; }
        public int SequenceCapacity { get; }
        public double AddedDevelopmentCost { get; }
        public double BodySize { get; }
        public double Manipulation { get; }
        public double Learning { get; }
        public double FounderBiomass { get; }
        public double ParentStockBefore { get; }
        /// <summary>Region that paid for this founder, or -1 outside a founding event.</summary>
        public int DonorRegion { get; }
        /// <summary>Biomass withdrawn at birth, including any loss during migration.</summary>
        public double DonorDebit { get; }
        internal PlanetsLandEvent(long year, int region, PlanetsAnimal animal, string kind,
            int donorRegion = -1, double parentStockBefore = 0, double founderBiomass = 0, double donorDebit = 0)
        {
            Year = year; Region = region; SpeciesId = animal.SpeciesId; ParentId = animal.ParentId;
            Group = animal.Group; Trait = animal.Trait; Diet = animal.Diet; Kind = kind;
            Inherited = animal.IsInherited; ParentCapacity = animal.ParentCapacity; SequenceCapacity = animal.SequenceCapacity;
            AddedDevelopmentCost = animal.AddedDevelopmentCost; BodySize = animal.BodySize;
            Manipulation = animal.Manipulation; Learning = animal.Learning;
            FounderBiomass = animal.inheritanceTrait?.FounderBiomass ?? founderBiomass;
            ParentStockBefore = animal.inheritanceTrait?.ParentStockBefore ?? parentStockBefore;
            DonorRegion = kind == "founder" ? (donorRegion >= 0 ? donorRegion : region) : -1;
            DonorDebit = kind == "founder" ? (animal.inheritanceTrait?.FounderBiomass ?? donorDebit) : 0;
        }
    }

    public sealed partial class PlanetsDiversity
    {
        private readonly PlanetsAnimal[] animals;
        public IReadOnlyList<PlanetsAnimal> Animals => animals;
        internal readonly double[] Moisture, Warmth, PlantProduction, ShoreReproduction, FishReproduction;
        internal int FirstFeeder;
        internal PlanetsDiversity(int n, int seed, double[]? plantProduction = null)
        {
            Moisture = new double[n]; Warmth = new double[n]; PlantProduction = plantProduction ?? new double[n]; ShoreReproduction = new double[n]; FishReproduction = new double[n];
            // Ancestry follows related structures, including two independent reproductive solutions
            // from a moisture-dependent tetrapod. Names stand for analogues on other planets.
            animals = new[] {
                new PlanetsAnimal(0, -1, n, seed, "Invertebrates", "Grasping mouthparts and a jointed outer shell protect a small ground forager.",
                    "Seeds, fallen vegetation and small shore grazers", .08, .80, .58, .30, .055, .045, .77, .49),
                new PlanetsAnimal(1, -2, n, seed, "Amphibians", "Air breathing and weight-bearing fins open moist ground; exposed eggs dry out on high banks.",
                    "Shore grazers and ground arthropods and streamside vegetation", .8, .32, .10, .28, .08, .050, .58, .48),
                new PlanetsAnimal(2, 1, n, seed, "Reptiles", "Water-retaining scales and protected eggs allow an amphibious ancestor to feed and nest away from the water.",
                    "Grazers, ground arthropods, seeds and ground vegetation", 1.2, .56, .86, .14, .075, .055, .61, .55),
                new PlanetsAnimal(3, 2, n, seed, "Birds", "Flight and insulating feathers carry a reptile descendant between scattered feeding patches; flight raises maintenance.",
                    "Seeds and exposed small grazers and arthropods", .6, .77, .70, .72, .24, .076, .75, .75),
                new PlanetsAnimal(4, 1, n, seed, "Mammals", "An insulated, internally brooding tetrapod can forage in cooler, drier habitats; sustained body heat costs food.",
                    "Vegetation, seeds, grazers and ground arthropods", 1.5, .64, .80, .90, .12, .077, .80, .79)
            };
        }
        internal bool HasLivingStock
        {
            get
            {
                foreach (var animal in animals) if (animal.Population.RawOccupied > 0) return true;
                return false;
            }
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private PlanetsDiversity? diversity;
        public PlanetsDiversity? Diversity => diversity;
        public event Action<PlanetsLandEvent>? LandSpeciesChanged;

        public PlanetsDiversity EnableDiversity()
        {
            if (Shore == null || hunters.Length == 0) throw new InvalidOperationException("Terrestrial branches require living aquatic ancestry and a shore food web.");
            return diversity ??= new PlanetsDiversity(RegionCount, historySeed, Shore.PlantProduction);
        }

        internal static double LandHabitat(PlanetsAnimal animal, double moisture, double warmth)
        {
            if (moisture <= 0) return 0;
            // An amphibious skin loses much more water on a high bank; insulation protects against
            // cold but all animals still pay its continuing maintenance, including on warm ground.
            double availableWater = moisture / (moisture + .30 * (1 - animal.MoistureTolerance));
            double thermal = warmth + (1 - warmth) * animal.ColdTolerance;
            return availableWater * thermal;
        }

        internal static void FeedingRates(PlanetsAnimal animal, double habitat, double plantEncounter, double preyEncounter,
            out double plantRate, out double preyRate)
        {
            double bite = .90 * habitat;
            plantRate = bite * animal.PlantDiet * plantEncounter;
            preyRate = bite * (1 - animal.PlantDiet) * preyEncounter;
        }

        // A first cohort must actually find and handle the exposed part of its food.
        // Its expected intake can be lower than an infinitesimal forager's encounter rate.
        internal static double FounderFoodBalance(PlanetsAnimal animal, double habitat, double plants,
            double prey, double cohort)
        {
            FeedingRates(animal, habitat, plants / (plants + 4 * cohort), prey / (prey + 2 * cohort),
                out double plantRate, out double preyRate);
            double meal = GrazerIntake(.22 * plants, cohort * plantRate, true)
                + GrazerIntake(.25 * prey, cohort * preyRate, true);
            return GrazingYield * meal / cohort - animal.Upkeep;
        }

        internal static double ReachableShorePrey(double height, double depth, double mobileStock)
        {
            if (height < 0 || depth <= 0 || mobileStock <= 0) return 0;
            return (ShelfDepthKm / (ShelfDepthKm + height + depth)) * mobileStock;
        }

        // Shore foragers can reach part of a neighboring aquatic grazer population.
        // High banks and deep water leave a smaller fraction accessible. Use just the
        // best patch within one edge, and debit it when food is actually taken.
        private double ShorePrey(int region, out int donor)
        {
            donor = -1;
            double height = elevation[region] - Math.Max(lastWaterline, waterline);
            if (height < 0) return 0;
            double best = 0;
            foreach (int neighbor in neighbors[region])
            {
                if (algalRate[neighbor] <= 0) continue;
                double exposedPrey = ReachableShorePrey(height, DepthAt(neighbor), MobileGrazers(neighbor));
                if (exposedPrey <= best) continue;
                best = exposedPrey;
                donor = neighbor;
            }
            return best;
        }

        private double FounderFoodBalanceAt(PlanetsDiversity land, PlanetsAnimal animal, int target)
        {
            var shore = Shore!;
            var groundForager = land.Animals[0];
            double prey = shore.Grazers.Population.Stock[target] + ShorePrey(target, out _);
            if (animal.BodySize >= 3 * groundForager.BodySize)
                prey += .50 * (groundForager.Population.Stock[target] + (inheritance?.Animals[2].Population.Stock[target] ?? 0)
                    + (LaterLandDescendant(2)?.Population.Stock[target] ?? 0));
            double habitat = LandHabitat(animal, land.Moisture[target], land.Warmth[target]);
            return FounderFoodBalance(animal, habitat, shore.Plants.Population.Stock[target], prey, founderStock);
        }

        private double RecruitmentReturn(PlanetsDiversity land, PlanetsAnimal animal, int target)
        {
            if (animal.Suitability[target] <= 0) return 0;
            double balance = FounderFoodBalanceAt(land, animal, target);
            return balance > 0 ? 1 + balance / animal.Upkeep : 0;
        }

        private void AdvanceLand(ShoreFoodWeb shore, PlanetsDiversity land)
        {
            if (shore.Plants.Population.RawOccupied == 0 && !land.HasLivingStock && inheritance?.HasLivingStock != true && hunters[1].Population.Count == 0)
                return;
            int n = land.Animals.Count;
            // Alternate the first feeder so no body plan is always first at a shared food patch.
            land.FirstFeeder = (land.FirstFeeder + 1) % n;
            for (int j = 0; j < n; j++)
            {
                var animal = land.Animals[(j + land.FirstFeeder) % n];
                int plan = animal.CultureSlot;
                var daughter = inheritance?.Animals[plan];
                var grandchild = LaterLandDescendant(plan);
                long tick = year / 1_000_000L + plan;
                if (grandchild?.Population.RawOccupied > 0)
                {
                    int first = (int)(tick % 3);
                    for (int k = 0; k < 3; k++)
                    {
                        int generation = (first + k) % 3;
                        var relative = generation == 0 ? animal : generation == 1 ? daughter! : grandchild;
                        if (generation == 0 || relative.Population.RawOccupied > 0) FeedLandBody(shore, land, relative);
                    }
                }
                else
                {
                    bool daughterFirst = tick % 2 == 0;
                    if (daughterFirst && daughter?.Population.RawOccupied > 0) FeedLandBody(shore, land, daughter);
                    FeedLandBody(shore, land, animal);
                    if (!daughterFirst && daughter?.Population.RawOccupied > 0) FeedLandBody(shore, land, daughter);
                }
            }
            // A larger predator may have fed after the arthropods' turn. Resolve the remaining
            // tiny stocks before settlements sample which residents are actually present.
            if (land.Animals[0].Population.RawOccupied != 0)
                Commit(land.Animals[0].Population, shore.Grazers.Loss, landAnimal: land.Animals[0]);
            var secondaryForager = inheritance?.Animals[2];
            if (secondaryForager?.Population.RawOccupied > 0)
                Commit(secondaryForager.Population, shore.Grazers.Loss, landAnimal: secondaryForager);
            var laterForager = LaterLandDescendant(2);
            if (laterForager?.Population.RawOccupied > 0)
                Commit(laterForager.Population, shore.Grazers.Loss, landAnimal: laterForager);
        }

        private PlanetsAnimal? LaterLandDescendant(int plan)
        {
            int slot = hunters.Length + diversity!.Animals.Count + plan;
            return inheritance != null && slot < inheritance.Animals.Length ? inheritance.Animals[slot] : null;
        }

        private static void DebitGroundPrey(PlanetsAnimal? prey, int region, double eaten)
        {
            if (prey == null || eaten <= 0) return;
            prey.Population.Stock[region] = Math.Max(0, prey.Population.Stock[region] - eaten);
            prey.Population.LocalGrowth[region] = Math.Max(0, prey.Population.LocalGrowth[region] - eaten);
            prey.Reproduction[region] = Math.Max(0, prey.Reproduction[region] - eaten);
        }

        internal bool ProvisionedGrowers(PlanetsAnimal animal, int i, double stock, double budget)
        {
            if (societies == null || !animal.Population.Established[i]) return false;
            var site = societies.At(animal.CultureSlot * RegionCount + i);
            if (site == null || site.SpeciesId != animal.SpeciesId || site.CurrentLevel < 3 ||
                site.ProductiveHarvests < 2 || ShortOfFood(site.HouseholdFood) ||
                .91 * site.TrainedHelpers < .002 * stock || !CanCultivateSeed(site, stock)) return false;
            double needs = stock * (animal.Upkeep + animal.AddedDevelopmentCost);
            if (GrazingYield * site.ManagedHarvest - site.FieldTending < needs) return false;
            double sun = initialFlux * (1 + brightening * (year / 1_000_000L)) * light[i];
            double sunlight = Math.Min(1, sun * exposed[regionBand[i]]);
            double capacity = .8 * Math.Min(site.Nursery, stock) * sunlight;
            double cultivated = Math.Min(budget, capacity * Math.Min(1, 2 * diversity!.Moisture[i]));
            return CropCoversNeeds(site, stock, cultivated, needs);
        }

        private void FeedLandBody(ShoreFoodWeb shore, PlanetsDiversity land, PlanetsAnimal animal)
        {
            var pop = animal.Population;
            bool vacant = pop.RawOccupied == 0;
            var parents = default((StructuralBrood native, StructuralBrood daughter, StructuralBrood granddaughter));
            if (vacant)
                parents = StructuralParents(shore, land, animal);
            if (!animal.IsInherited && animal.ParentSlot == -2 && FishCoastObserved != null)
                ObserveFishCoasts(shore, land, animal);
            if (vacant && (animal.IsInherited || !(parents.native.EstablishedAnywhere
                || parents.daughter.EstablishedAnywhere || parents.granddaughter.EstablishedAnywhere))) return;
            for (int i = 0; i < RegionCount; i++)
            {
                double habitat = LandHabitat(animal, land.Moisture[i], land.Warmth[i]);
                double plants = shore.Plants.Population.Stock[i], grazers = shore.Grazers.Population.Stock[i];
                // A grounded arthropod is edible to larger mouths. Count only exposed adults;
                // the sheltered fraction cannot be caught by a hunter, herder, or tool maker.
                var forager = land.Animals[0];
                var smallerRelative = inheritance?.Animals[2];
                var laterForager = LaterLandDescendant(2);
                double allForagers = forager.Population.Stock[i] + (smallerRelative?.Population.Stock[i] ?? 0)
                    + (laterForager?.Population.Stock[i] ?? 0);
                double insects = animal.BodySize >= 3 * forager.BodySize ? .50 * allForagers : 0;
                int waterRegion = -1;
                double shorePrey = habitat > 0 ? ShorePrey(i, out waterRegion) : 0;
                double prey = grazers + insects + shorePrey;
                double plantEncounter = plants / (plants + founderStock * 4);
                double preyEncounter = prey / (prey + founderStock * 2);
                FeedingRates(animal, habitat, plantEncounter, preyEncounter, out double plantRate, out double preyRate);
                animal.Suitability[i] = GrazingYield * (plantRate + preyRate) - animal.Upkeep - animal.AddedDevelopmentCost;
                animal.Reproduction[i] = 0;
                double stock = pop.Stock[i];
                if (stock <= 0) continue;
                if (habitat <= 0) { pop.Stock[i] = pop.LocalGrowth[i] = 0; continue; }
                // Only exposed parts of each stock can be found; a scarce plant or grazer
                // survives in root stores or crevices. No competing strategy can eat the same biomass.
                double accessible = plants;
                if (shore.Tended[i] && plants < founderStock && shore.Plants.Population.Established[i])
                    accessible *= plants / founderStock;
                if (plants > 0 && ProvisionedGrowers(animal, i, stock, shore.FieldBudget[i]))
                {
                    accessible = Math.Min(accessible, land.PlantProduction[i]);
                    shore.ForageCeiling[i] = Math.Max(shore.ForageCeiling[i], plants);
                }
                double sheltered = plants - accessible;
                plants = accessible;
                double eatenPlant = GrazerIntake(.22 * plants, stock * plantRate, true);
                double eatenPrey = GrazerIntake(.25 * prey, stock * preyRate, true);
                double extraPlants = 0, extraPrey = 0;
                if (animal.IsInherited)
                {
                    extraPlants = SequenceMeal(animal, habitat, plants - eatenPlant, stock * animal.PlantDiet);
                    extraPrey = SequenceMeal(animal, habitat, prey - eatenPrey, stock * (1 - animal.PlantDiet));
                    animal.inheritanceTrait!.FoodUnlocked += extraPlants + extraPrey;
                }
                eatenPlant += extraPlants;
                eatenPrey += extraPrey;
                double plantsAfterWildMeal = plants - eatenPlant;
                shore.Plants.Population.Stock[i] = plantsAfterWildMeal;
                shore.Plants.Population.LocalGrowth[i] = Math.Max(0, shore.Plants.Population.LocalGrowth[i] - eatenPlant);
                land.PlantProduction[i] = Math.Max(0, land.PlantProduction[i] - eatenPlant);
                double remainingPrey = prey - eatenPrey;
                shore.PlantsEaten += eatenPlant;
                double gain = GrazingYield * (eatenPlant + eatenPrey) - animal.Upkeep * stock;
                gain = ChargeDevelopment(animal, stock, gain);
                if (societies != null && pop.Established[i])
                    gain = FeedLandSettlement(animal, i, stock, gain, habitat,
                        ref shore.Plants.Population.Stock[i], ref remainingPrey);
                double removed = prey - remainingPrey;
                double insectsEaten = prey > 0 ? removed * (insects / prey) : 0;
                double caughtAtBank = prey > 0 ? removed * (shorePrey / prey) : 0;
                if (caughtAtBank > 0)
                {
                    DebitHunterPrey(waterRegion, caughtAtBank);
                    shore.GrazerSurplus[waterRegion] = Math.Max(0, shore.GrazerSurplus[waterRegion] - caughtAtBank);
                }
                double grazersEaten = Math.Max(0, removed - insectsEaten - caughtAtBank);
                shore.Grazers.Population.Stock[i] = Math.Max(0, grazers - grazersEaten);
                if (insectsEaten > 0)
                {
                    double secondary = insectsEaten * ((smallerRelative?.Population.Stock[i] ?? 0) / allForagers);
                    double late = insectsEaten * ((laterForager?.Population.Stock[i] ?? 0) / allForagers);
                    DebitGroundPrey(smallerRelative, i, secondary);
                    DebitGroundPrey(laterForager, i, late);
                    DebitGroundPrey(forager, i, insectsEaten - secondary - late);
                }
                double tendedPlants = plantsAfterWildMeal - shore.Plants.Population.Stock[i];
                shore.Plants.Population.Stock[i] += sheltered;
                shore.Plants.Population.LocalGrowth[i] = Math.Max(0, shore.Plants.Population.LocalGrowth[i] - tendedPlants);
                land.PlantProduction[i] = Math.Max(0, land.PlantProduction[i] - tendedPlants);
                shore.Grazers.Population.LocalGrowth[i] = Math.Max(0, shore.Grazers.Population.LocalGrowth[i] -
                    grazersEaten);
                land.ShoreReproduction[i] = Math.Max(0, land.ShoreReproduction[i] - grazersEaten);
                pop.Stock[i] = Math.Max(0, stock + gain);
                pop.LocalGrowth[i] = Math.Max(0, pop.LocalGrowth[i] + gain);
                animal.Reproduction[i] = ReproductiveOutput(gain, animal.Upkeep * stock);
            }
            if (vacant) FoundLandAnimal(land, animal, parents);
            if (pop.Count > 0) DisperseAnimal(animal, LandDispersed);
            Commit(pop, shore.Grazers.Loss, landAnimal: animal);
        }

        private void DisperseAnimal(PlanetsAnimal animal, Action<long, int, int, int, double>? observe)
        {
            var pop = animal.Population;
            Array.Clear(pop.Movement, 0, RegionCount);
            for (int i = 0; i < RegionCount; i++)
            {
                if (!pop.Established[i]) continue;
                foreach (int t in neighbors[i])
                {
                    if (animal.Suitability[t] <= 0) continue;
                    double mass = animal.MovementRate * (pop.Stock[i] - pop.Stock[t]) / neighbors[i].Length;
                    if (mass < viableStock) continue;
                    pop.Movement[i] -= mass;
                    pop.Movement[t] += .98 * mass; // movement work is paid in transit
                    if (earthworks != null) ObservePassageTransfer(pop, i, t);
                    observe?.Invoke(year, animal.SpeciesId, i, t, .98 * mass);
                }
            }
            for (int i = 0; i < RegionCount; i++) pop.Stock[i] += pop.Movement[i];
        }

        // At steady biomass adults still die and are replaced. Credit a quarter of fed
        // maintenance as replacement offspring only when this patch can meet adult upkeep.
        // Every successful founder is removed from the living donor population.
        internal static double ReproductiveOutput(double gain, double maintenance) =>
            gain >= 0 ? gain + .25 * maintenance : 0;

        // Schooling swimmers can carry offspring through one neighbor containing usable
        // water to reach a spawning bank. Local spawning has no detour. Only the mobile
        // fraction makes the longer trip; losses in transit are paid by the donor.
        private double MigratoryBank(PlanetsDiversity land, PlanetsAnimal animal, int donor,
            out int bank, out int via)
        {
            bank = via = -1;
            double best = 0;
            foreach (int channel in neighbors[donor])
            {
                if (algalRate[channel] <= 0 || DepthAt(channel) <= 0) continue;
                foreach (int target in neighbors[channel])
                {
                    if (target == donor || land.Moisture[target] <= 0) continue;
                    double value = RecruitmentReturn(land, animal, target)
                        * hunters[1].MovementFraction * SpawningSurvival;
                    if (value <= best) continue;
                    best = value;
                    bank = target;
                    via = channel;
                }
            }
            return best;
        }
        private const double SpawningSurvival = .98; // same one-edge transit loss as terrestrial dispersal
        public event Action<long, int, int, int, double>? SpawningTrip;

        // This is a view of existing state for the current update. The structural branch
        // has one mutation clock shared by all compatible producers of actual offspring.
        private readonly struct StructuralBrood
        {
            public readonly int SpeciesId;
            public readonly FoodWebPopulation? Population;
            public readonly double[]? Production;

            public StructuralBrood(int id, FoodWebPopulation population, double[] production)
            {
                SpeciesId = id;
                Population = population;
                Production = production;
            }

            public StructuralBrood(PlanetsAnimal? animal)
            {
                SpeciesId = animal?.SpeciesId ?? 0;
                Population = animal?.Population;
                Production = animal?.Reproduction;
            }

            public bool EstablishedAnywhere => Population?.Count > 0;

            public double EligibleMass(int region, double founder)
            {
                if (Population == null || !Population.Established[region] || Population.Stock[region] < 2 * founder)
                    return 0;
                return Math.Min(Production![region], .25 * Population.Stock[region]);
            }
        }

        private (StructuralBrood native, StructuralBrood daughter, StructuralBrood granddaughter)
            StructuralParents(ShoreFoodWeb shore, PlanetsDiversity land, PlanetsAnimal target)
        {
            if (target.ParentSlot == -1)
            {
                var grazers = shore.Grazers.Population;
                return (new StructuralBrood(ShoreGrazerId(grazers), grazers, land.ShoreReproduction), default, default);
            }

            bool fromWater = target.ParentSlot == -2;
            var native = fromWater
                ? new StructuralBrood(hunters[1].SpeciesId, hunters[1].Population, land.FishReproduction)
                : new StructuralBrood(land.Animals[target.ParentSlot]);
            int plan = fromWater ? 1 : land.Animals[target.ParentSlot].CultureSlot;
            return (native, new StructuralBrood(inheritance?.Animals[plan]), new StructuralBrood(LaterLandDescendant(plan)));
        }

        private void FoundLandAnimal(PlanetsDiversity land, PlanetsAnimal animal,
            (StructuralBrood native, StructuralBrood daughter, StructuralBrood granddaughter) parents)
        {
            bool amphibiousOrigin = animal.ParentSlot == -2;
            double migrationStock = founderStock + founderStock / SpawningSurvival;
            (double native, double daughter, double granddaughter) Weights(int region)
            {
                double a = parents.native.EligibleMass(region, founderStock);
                double b = parents.daughter.EligibleMass(region, founderStock);
                double c = parents.granddaughter.EligibleMass(region, founderStock);
                if (a + b + c <= 0) return default;

                double nearby;
                double distant = 0;
                bool CanMigrate(StructuralBrood source, double mass) =>
                    mass > 0 && source.Population!.Stock[region] >= migrationStock;

                if (amphibiousOrigin)
                {
                    nearby = 0;
                    foreach (int targetRegion in neighbors[region])
                        nearby = Math.Max(nearby, RecruitmentReturn(land, animal, targetRegion));
                    if (CanMigrate(parents.native, a) || CanMigrate(parents.daughter, b) || CanMigrate(parents.granddaughter, c))
                        distant = MigratoryBank(land, animal, region, out _, out _);
                }
                else nearby = RecruitmentReturn(land, animal, region);

                double Weight(StructuralBrood source, double mass) =>
                    mass * (distant > nearby && CanMigrate(source, mass) ? distant : nearby);
                return (Weight(parents.native, a), Weight(parents.daughter, b), Weight(parents.granddaughter, c));
            }

            double weight = 0;
            for (int region = 0; region < RegionCount; region++)
            {
                var w = Weights(region);
                animal.Sites[region] = w.native + w.daughter + w.granddaughter;
                weight += animal.Sites[region];
            }
            var pop = animal.Population;
            if (amphibiousOrigin) FishFoundingDecision?.Invoke(year, weight / HuntingInnovationBiomass, pop.OpportunityLeft);
            if (weight <= 0) return;
            pop.OpportunityLeft -= weight / HuntingInnovationBiomass;
            if (pop.OpportunityLeft > 0) return;

            // One draw picks a (region, contributor) pair. Reuse its position inside
            // that region instead of drawing again because a relative happened to be present.
            int donor = ChooseWeightedSite(pop, animal.Sites, weight, out double withinRegion);
            var donorWeights = Weights(donor);
            var actual = parents.native;
            if (donorWeights.native == 0 || withinRegion > donorWeights.native)
            {
                if (donorWeights.daughter > 0 && (donorWeights.granddaughter == 0
                    || withinRegion <= donorWeights.native + donorWeights.daughter))
                    actual = parents.daughter;
                else if (donorWeights.granddaughter > 0)
                    actual = parents.granddaughter;
            }
            var parent = actual.Population!;
            int target = donor;
            int via = -1;
            double founderDebit = founderStock;
            if (amphibiousOrigin)
            {
                // The weighted donor assessment used its best viable feeding ground. Choose
                // among equally good banks using the existing placement draw.
                double best = 0;
                int choices = 0;
                foreach (int t in neighbors[donor])
                {
                    double value = RecruitmentReturn(land, animal, t);
                    if (value > best) { best = value; choices = 1; }
                    else if (value == best && value > 0) choices++;
                }
                double remote = MigratoryBank(land, animal, donor, out int bank, out int channel);
                int choice = (int)(pop.Random.Uniform() * choices);
                if (remote > best && parent.Stock[donor] >= founderStock + founderStock / SpawningSurvival)
                {
                    target = bank;
                    via = channel;
                    founderDebit = founderStock / SpawningSurvival;
                }
                else
                {
                    foreach (int t in neighbors[donor])
                        if (RecruitmentReturn(land, animal, t) == best && choice-- == 0) { target = t; break; }
                }
            }
            double parentStockBefore = parent.Stock[donor];
            parent.Stock[donor] -= founderDebit;
            parent.LocalGrowth[donor] = Math.Max(0, parent.LocalGrowth[donor] - founderDebit);
            animal.ParentId = actual.SpeciesId;
            actual.Production![donor] = Math.Max(0, actual.Production[donor] - founderDebit);
            if (via >= 0) SpawningTrip?.Invoke(year, donor, via, target, founderDebit);
            pop.Stock[target] += founderStock;
            pop.Births++;
            animal.SpeciesId = 1_000_000 + 16 * pop.Births + animal.CultureSlot - 2;
            LandSpeciesChanged?.Invoke(new PlanetsLandEvent(year, target, animal, "founder",
                donor, parentStockBefore, founderStock, founderDebit));
        }
    }
}
