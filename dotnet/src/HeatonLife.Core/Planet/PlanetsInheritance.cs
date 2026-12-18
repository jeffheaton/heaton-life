using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    // A daughter inherits one body plan and varies the length of development available
    // for learning. These values persist through reproduction and migration in every region.
    internal sealed partial class PlanetsInheritanceTrait
    {
        internal int ParentCapacity, Capacity;
        internal long Year;
        internal int Region;
        internal double FounderBiomass, ParentStockBefore, DevelopmentCost, FoodPaid, FoodUnlocked;
    }

    internal sealed partial class PlanetsInheritance
    {
        internal PlanetsAnimal[] Animals;
        internal readonly double[] ShelfBrood, StonesShaped;
        internal StoneWedgeTrial.Practice[][] WedgePractices;
        internal bool HasLivingStock
        {
            get
            {
                foreach (var a in Animals) if (a.Population.RawOccupied > 0) return true;
                return false;
            }
        }
        internal PlanetsInheritance(int n, int seed, IReadOnlyList<AquaticHunter> swimmers,
            IReadOnlyList<PlanetsAnimal> land)
        {
            Animals = Array.Empty<PlanetsAnimal>();
            ShelfBrood = new double[n];
            StonesShaped = new double[n];
            WedgePractices = Array.Empty<StoneWedgeTrial.Practice[]>();
            EnsureTwoGenerations(n, seed, swimmers, land);
        }
        internal void EnsureTwoGenerations(int n, int seed, IReadOnlyList<AquaticHunter> swimmers,
            IReadOnlyList<PlanetsAnimal> land)
        {
            int plans = swimmers.Count + land.Count;
            if (Animals.Length == 2 * plans) return;
            int existing = Animals.Length, practices = WedgePractices.Length;
            Array.Resize(ref Animals, 2 * plans);
            Array.Resize(ref WedgePractices, 2 * swimmers.Count);
            for (int i = practices; i < WedgePractices.Length; i++) WedgePractices[i] = new StoneWedgeTrial.Practice[n];
            for (int slot = existing; slot < Animals.Length; slot++)
            {
                int index = land.Count + slot, plan = slot % plans;
                if (plan < swimmers.Count)
                {
                    var a = swimmers[plan];
                    Animals[slot] = new PlanetsAnimal(index, -1, n, seed, a.Group, a.Trait, a.Diet,
                        a.BodySize, 0, 0, 0, a.MovementFraction, a.Upkeep, a.Manipulation, a.Learning);
                }
                else
                {
                    var a = land[plan - swimmers.Count];
                    Animals[slot] = new PlanetsAnimal(index, plan - swimmers.Count, n, seed, a.Group, a.Trait, a.Diet,
                        a.BodySize, a.PlantDiet, a.MoistureTolerance, a.ColdTolerance, a.MovementRate,
                        a.Upkeep, a.Manipulation, a.Learning);
                }
            }
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private PlanetsInheritance? inheritance;
        public IReadOnlyList<PlanetsAnimal> InheritedAnimals =>
            inheritance?.Animals ?? Array.Empty<PlanetsAnimal>();

        // Investment in a longer dependent juvenile stage consumes parental provisioning
        // in proportion to offspring biomass. Smaller bodies have less carrying capacity.
        internal static double DevelopmentCost(double bodySize, int extraSteps) =>
            .010 * extraSteps * (1 + .22 / Math.Sqrt(bodySize));

        private static double ChargeDevelopment(PlanetsAnimal animal, double stock, double gain)
        {
            var trait = animal.inheritanceTrait;
            if (trait == null) return gain;
            double paid = Math.Min(Math.Max(0, stock + gain), stock * trait.DevelopmentCost);
            trait.FoodPaid += paid;
            return gain - paid;
        }

        // A longer sequence can combine locating, opening and extracting a second food
        // fraction. The return saturates with accessible stock and is debited from that stock.
        private double SequenceMeal(PlanetsAnimal animal, double access, double food, double workers)
        {
            int steps = animal.SequenceCapacity - animal.BasalCapacity;
            double work = .14 * steps * animal.Manipulation * access * workers;
            return GrazerIntake(.18 * food, work * food / (food + 4 * founderStock), true);
        }

        private void AdvanceInheritance(PlanetsDiversity land)
        {
            if (inheritance == null)
            {
                if (!land.HasLivingStock && hunters[0].Population.Count == 0 && hunters[1].Population.Count == 0) return;
                inheritance = new PlanetsInheritance(RegionCount, historySeed, hunters, land.Animals);
            }
            inheritance.EnsureTwoGenerations(RegionCount, historySeed, hunters, land.Animals);
            int plans = hunters.Length + land.Animals.Count;
            for (int slot = 0; slot < inheritance.Animals.Length; slot++)
            {
                var daughter = inheritance.Animals[slot];
                if (daughter.Population.RawOccupied > 0) continue;
                int plan = slot % plans;
                var hunter = slot == plan && plan < hunters.Length ? hunters[plan] : null;
                var relative = slot >= plans ? inheritance.Animals[plan]
                    : hunter == null ? land.Animals[plan - hunters.Length] : null;
                var parent = hunter?.Population ?? relative!.Population;
                if (parent.Count == 0) continue;
                var offspring = hunter == null ? relative!.Reproduction
                    : hunter.Shelf ? inheritance.ShelfBrood : land.FishReproduction;
                int parentCapacity = relative?.SequenceCapacity ?? daughter.BasalCapacity;
                BudLearner(daughter, parent, hunter?.SpeciesId ?? relative!.SpeciesId,
                    parentCapacity, offspring, slot, plans);
            }
        }

        // Treat a living inherited swimmer as a participant in the same finite food and
        // stone patch. Alternate the first generations so neither always eats its fill first.
        private void FeedInheritedSwimmers(bool ancestorsFed)
        {
            var state = inheritance;
            if (state == null) return;
            int plans = hunters.Length + diversity!.Animals.Count;
            int generations = state.Animals.Length / plans;
            int first = (int)((year / 1_000_000L / 2) % generations);
            for (int g = 0; g < generations; g++)
                for (int h = 0; h < hunters.Length; h++)
                {
                    int generation = (first + g) % generations;
                    var animal = state.Animals[generation * plans + h];
                    if (animal.Population.RawOccupied > 0)
                        FeedInheritedSwimmer(animal, hunters[h], generation * hunters.Length + h, ancestorsFed);
                }
        }

        private void BudLearner(PlanetsAnimal daughter, FoodWebPopulation parent, int parentId, int parentCapacity,
            double[] offspring, int slot, int plans)
        {
            var pop = daughter.Population;
            double total = 0;
            for (int i = 0; i < RegionCount; i++)
            {
                double available = parent.Established[i] && parent.Stock[i] >= 2 * founderStock
                    ? Math.Min(.25 * parent.Stock[i], offspring[i]) : 0;
                daughter.Sites[i] = available;
                total += available;
            }
            if (total <= 0) return;
            // Throughput of actual viable broods determines mutation opportunities. A new
            // independent waiting draw is taken after every birth, including failed daughters.
            pop.OpportunityLeft -= total / (240 * founderStock);
            if (pop.OpportunityLeft > 0) return;
            int region = ChooseWeightedSite(pop, daughter.Sites, total);
            int capacityDifference = parentCapacity - daughter.BasalCapacity;
            int extra = pop.Random.Uniform() < .20 ? 2 : 1;
            daughter.inheritanceTrait = new PlanetsInheritanceTrait
            {
                Year = year,
                Region = region,
                ParentCapacity = parentCapacity,
                Capacity = parentCapacity + extra,
                DevelopmentCost = DevelopmentCost(daughter.BodySize, capacityDifference + extra),
                ParentStockBefore = parent.Stock[region],
                FounderBiomass = founderStock
            };
            parent.Stock[region] -= founderStock;
            parent.LocalGrowth[region] = Math.Max(0, parent.LocalGrowth[region] - founderStock);
            offspring[region] = Math.Max(0, offspring[region] - founderStock);
            int plan = slot % plans;
            if (plan < hunters.Length)
                Array.Clear(inheritance!.WedgePractices[slot / plans * hunters.Length + plan], 0, RegionCount);
            daughter.ParentId = parentId;
            pop.Births++;
            daughter.SpeciesId = 2_000_000 + 16 * pop.Births + slot;
            pop.Stock[region] = founderStock;
            pop.LocalGrowth[region] = 0;
            pop.ResetOpportunity();
            Emit(pop, region, "founder", "A brood with longer juvenile development separated from its parent population.", daughter);
            Commit(pop, Shore!.Grazers.Loss, landAnimal: daughter);
        }

        private void FeedInheritedSwimmer(PlanetsAnimal animal, AquaticHunter body, int h, bool ancestorsFed)
        {
            var pop = animal.Population;
            var trial = stoneTrial!;
            var practices = inheritance!.WedgePractices[h];
            for (int i = 0; i < RegionCount; i++)
            {
                animal.Reproduction[i] = 0;
                double used = ancestorsFed ? trial.Harvests[0][i].Shaped + trial.Harvests[1][i].Shaped : 0;
                var ground = StoneGround(trial, i).WithRemainingStones(used + inheritance.StonesShaped[i]);
                double access = body.AttackRate(DepthAt(i), ground.ExposedPrey, RegionCount);
                animal.Suitability[i] = GrazingYield * access - animal.Upkeep - animal.AddedDevelopmentCost;
                double stock = pop.Stock[i];
                if (stock <= 0) { practices[i].Clear(); continue; }
                var previous = practices[i];
                bool independent = TriesIndependently(animal.SpeciesId, i, previous);
                bool canTry = trial.CanExperiment && pop.Established[i] && (previous.InstructorPlusOne != 0 || independent)
                    && (trial.Species == 0 || trial.Species == animal.SpeciesId) && (trial.Region < 0 || trial.Region == i);
                var resident = new StoneWedgeTrial.Community(stock, stock * access);
                var vacant = default(StoneWedgeTrial.Practice);
                var meal = StoneWedgeTrial.Resolve(ground, resident, default, 0, canTry, false,
                    ref practices[i], ref vacant, trial.UseProfitableCatch);
                var tool = meal.First;
                inheritance.StonesShaped[i] += tool.Shaped;
                DebitStoneMeal(i, meal);

                // A practiced sequence can use the shaped stone to extract additional prey.
                // The community must make its own wedge and catch a sheltered animal first.
                double extra = 0;
                if (tool.ShelteredCatch > 0 && crevices != null)
                {
                    ref var pool = ref crevices[i];
                    double difficult = Math.Min(Grazers.Stock[i], pool.MatureSheltered);
                    extra = SequenceMeal(animal, ground.Access, difficult, tool.Shaped);
                    pool.MatureSheltered -= extra;
                    pool.TakenByTools += extra;
                    DebitHunterPrey(i, extra);
                    animal.inheritanceTrait!.FoodUnlocked += extra;
                }
                double caught = tool.OrdinaryCatch + tool.ShelteredCatch + extra;
                double gain = caught > 0 ? GrazingYield * caught - stock * animal.Upkeep - tool.WorkCost : -stock;
                gain = FeedAquaticSettlement(societies!, animal.CultureSlot, animal.SpeciesId, animal.Group,
                    pop, animal.Upkeep, i, stock, caught, tool.WorkCost, gain, practices[i], tool);
                gain = ChargeDevelopment(animal, stock, gain);
                if (tool.DemonstratedToolUse && FirstToolUseYear < 0)
                { FirstToolUseYear = year; FirstToolUseRegion = i; FirstToolUseSpeciesId = animal.SpeciesId; }
                if (tool.DemonstratedProfitablePractice && FirstProfitablePracticeYear < 0)
                { FirstProfitablePracticeYear = year; FirstProfitablePracticeRegion = i; FirstProfitablePracticeSpeciesId = animal.SpeciesId; }
                if (StoneWorked != null)
                {
                    bool neededLesson = previous.InstructorPlusOne > 0 && tool.Shaped > 0 && (!independent
                        || !(previous.SawBlockedFood || (trial.UseProfitableCatch && previous.PreviousWedgePaid)));
                    StoneWorked(new StoneWorkStep(year, animal.SpeciesId, pop, i, ground, tool, previous,
                        practices[i], trial.UseProfitableCatch, neededLesson));
                }
                pop.Stock[i] = Math.Max(0, stock + gain);
                pop.LocalGrowth[i] = Math.Max(0, pop.LocalGrowth[i] + gain);
                animal.Reproduction[i] = ReproductiveOutput(gain, stock * animal.Upkeep);
                if (pop.Stock[i] < viableStock) practices[i].Clear();
            }
            if (pop.Count > 0) DisperseAnimal(animal, null);
            Commit(pop, body.Loss, landAnimal: animal);
        }
    }
}
