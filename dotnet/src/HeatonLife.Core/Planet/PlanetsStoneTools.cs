using System;

namespace HeatonLife.Planet
{
    /// <summary>Observed making and use of a stone wedge on one feeding ground.</summary>
    public readonly struct StoneWorkStep
    {
        public long Year { get; }
        public int SpeciesId { get; }
        public int Region { get; }
        public bool EstablishedAtStart { get; }
        public bool EligibleGround => GroundAccess > 0;
        public bool SawBlockedFoodPreviously { get; }
        private readonly bool profitableCatchCue;
        private readonly int instructorPlusOne;
        private readonly bool neededLesson;
        /// <summary>The community would have skipped this attempt without the lesson in the same local state.</summary>
        public bool LessonEnabledAttempt() => neededLesson;
        /// <summary>Region that supplied the preceding contact lesson, or -1 without a lesson.</summary>
        public int WedgeInstructorRegion() => instructorPlusOne - 1;
        /// <summary>The previous interval's profitable local wedge catch could prompt this community to try again.</summary>
        public bool HasProfitableCatchCue() => profitableCatchCue;
        public bool Shaped => ToolEffort > 0;
        public bool DemonstratedToolUse { get; }
        public bool DemonstratedProfitablePractice { get; }
        public int FunctionalUseIntervals { get; }
        public int ProfitableIntervals { get; }
        public double GroundAccess { get; }
        public double StoneCapacity { get; }
        public double OpeningStock { get; }
        public double ExposedPrey { get; }
        public double ShelteredPrey { get; }
        public double OrdinaryCatch { get; }
        public double CounterfactualCatch { get; }
        public double ToolEffort { get; }
        public double WorkCost { get; }
        public double ToolCatch { get; }
        public double NetGain { get; }

        internal StoneWorkStep(long year, int speciesId, FoodWebPopulation population, int region, StoneWedgeTrial.Ground ground,
            StoneWedgeTrial.Harvest harvest, StoneWedgeTrial.Practice previous, StoneWedgeTrial.Practice practice,
            bool useProfitableCatch, bool lessonEnabledAttempt)
        {
            Year = year;
            SpeciesId = speciesId;
            Region = region;
            EstablishedAtStart = population.Established[region];
            OpeningStock = population.Stock[region];
            GroundAccess = ground.Access;
            StoneCapacity = ground.StoneCapacity;
            ExposedPrey = ground.ExposedPrey;
            ShelteredPrey = ground.ShelteredPrey;
            OrdinaryCatch = harvest.OrdinaryCatch;
            CounterfactualCatch = harvest.CounterfactualCatch;
            ToolEffort = harvest.Shaped;
            WorkCost = harvest.WorkCost;
            ToolCatch = harvest.ShelteredCatch;
            NetGain = harvest.NetGain;
            SawBlockedFoodPreviously = previous.SawBlockedFood;
            instructorPlusOne = previous.InstructorPlusOne;
            neededLesson = lessonEnabledAttempt;
            profitableCatchCue = useProfitableCatch && previous.PreviousWedgePaid;
            FunctionalUseIntervals = practice.FunctionalUseIntervals;
            ProfitableIntervals = practice.ProfitableIntervals;
            DemonstratedToolUse = harvest.DemonstratedToolUse;
            DemonstratedProfitablePractice = harvest.DemonstratedProfitablePractice;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private readonly int historySeed;
        private StoneTrialState? stoneTrial;
        public event Action<StoneWorkStep>? StoneWorked;
        public long FirstToolUseYear { get; private set; } = -1;
        public int FirstToolUseRegion { get; private set; } = -1;
        public int FirstToolUseSpeciesId { get; private set; }
        public long FirstProfitablePracticeYear { get; private set; } = -1;
        public int FirstProfitablePracticeRegion { get; private set; } = -1;
        public int FirstProfitablePracticeSpeciesId { get; private set; }

        /// <summary>Use the same rough-bottom refuge in both trial arms. Permission affects only who can
        /// experiment with constructing and using a wedge. Zero species and region -1 include everyone. Persistent crevices retain their population
        /// when experimentation permissions change. Set persistentCrevices to false for historical instantaneous shelter.
        /// Set profitableCatchCue to false to replay the original cue based only on ordinary hunting.</summary>
        public void SetStoneTrial(bool canExperiment, int speciesId = 0, int region = -1, bool persistentCrevices = true,
            bool profitableCatchCue = true)
        {
            if (hunters.Length == 0) throw new InvalidOperationException("The stone trial requires aquatic hunting species.");
            if (speciesId < 0) throw new ArgumentOutOfRangeException(nameof(speciesId));
            if (region < -1 || region >= RegionCount) throw new ArgumentOutOfRangeException(nameof(region));
            stoneTrial ??= new StoneTrialState(elevation, neighbors);
            if (persistentCrevices && crevices == null) InitializeCrevices(stoneTrial);
            if (!persistentCrevices) crevices = null;
            stoneTrial.CanExperiment = canExperiment;
            stoneTrial.UseProfitableCatch = persistentCrevices && profitableCatchCue;
            stoneTrial.Species = speciesId;
            stoneTrial.Region = region;
        }

        public bool HasStonePractice(int speciesId, int region)
            => CurrentStonePractice(speciesId, region).FunctionalUseIntervals >= 2;

        public bool HasProfitableStonePractice(int speciesId, int region)
            => CurrentStonePractice(speciesId, region).ProfitableIntervals >= 2;

        private StoneWedgeTrial.Practice CurrentStonePractice(int speciesId, int region)
        {
            if (region < 0 || region >= RegionCount) throw new ArgumentOutOfRangeException(nameof(region));
            if (stoneTrial != null && speciesId > 0)
                for (int h = 0; h < hunters.Length; h++)
                    if (hunters[h].SpeciesId == speciesId && hunters[h].Population.IsEstablished(region))
                        return stoneTrial.Practices[h][region];
            if (inheritance != null && speciesId > 0)
                for (int i = 0; i < inheritance.WedgePractices.Length; i++)
                {
                    int planCount = hunters.Length + diversity!.Animals.Count;
                    var swimmer = inheritance.Animals[i / hunters.Length * planCount + i % hunters.Length];
                    if (swimmer.SpeciesId == speciesId && swimmer.Population.IsEstablished(region))
                        return inheritance.WedgePractices[i][region];
                }
            return default;
        }

        private sealed partial class StoneTrialState
        {
            public int Species, Region;
            public bool CanExperiment, UseProfitableCatch;
            public readonly double[] Relief, VisitingDemand;
            public readonly StoneWedgeTrial.Practice[][] Practices;
            public readonly StoneWedgeTrial.Harvest[][] Harvests;
            public StoneTrialState(double[] elevation, int[][] adjacent)
            {
                int size = elevation.Length;
                Relief = new double[size];
                VisitingDemand = new double[size];
                Practices = new[] { new StoneWedgeTrial.Practice[size], new StoneWedgeTrial.Practice[size] };
                Harvests = new[] { new StoneWedgeTrial.Harvest[size], new StoneWedgeTrial.Harvest[size] };
                RefreshRelief(elevation, adjacent);
            }

            internal void RefreshRelief(double[] elevation, int[][] adjacent)
            {
                Array.Clear(Relief, 0, Relief.Length);
                for (int i = 0; i < Relief.Length; i++)
                    foreach (int neighbor in adjacent[i])
                        Relief[i] = Math.Max(Relief[i], Math.Abs(elevation[i] - elevation[neighbor]));
            }
        }

        private StoneWedgeTrial.Ground StoneGround(StoneTrialState state, int i)
        {
            var ground = new StoneWedgeTrial.Ground(algalRate[i] > 0 ? DepthAt(i) : 0, state.Relief[i],
                RegionCount, AvailableGrazerPrey(i));
            if (crevices == null) return ground;
            var reserve = crevices[i];
            // New sheltered biomass is present but becomes available to hunters next interval.
            double protectedDonor = reserve.MatureSheltered;
            double openAtStart = Math.Max(0, grazerOpening[i] - reserve.OpeningSheltered + reserve.HabitatRelease);
            return ground.WithPrey(Math.Min(openAtStart, MobileGrazers(i)), protectedDonor);
        }

        private bool CanShape(StoneTrialState trial, int h, int i)
        {
            var hunter = hunters[h];
            if (!trial.CanExperiment || !hunter.Population.Established[i]
                || (trial.Species != 0 && trial.Species != hunter.SpeciesId)
                || (trial.Region != -1 && trial.Region != i)) return false;
            var practice = trial.Practices[h][i];
            return practice.InstructorPlusOne > 0 || TriesIndependently(hunter.SpeciesId, i, practice);
        }

        private bool TriesIndependently(int speciesId, int i, StoneWedgeTrial.Practice previous)
        {
            if (previous.ProfitableIntervals > 0) return true;
            int tick = (int)(year / 1_000_000);
            uint salt = unchecked((uint)historySeed * 0x6A09E667u + 0xA54FF53Au);
            return (RouteDraw(i, tick, speciesId, salt) & 3) == 0;
        }

        private StoneWedgeTrial.Meal ResolveStoneGround(StoneTrialState state, int i, StoneWedgeTrial.Ground ground,
            double firstResident, double secondResident, double visitors)
        {
            if (inheritance != null) ground = ground.WithRemainingStones(inheritance.StonesShaped[i]);
            var first = new StoneWedgeTrial.Community(firstResident, firstResident * hunters[0].CatchRate[i]);
            var second = new StoneWedgeTrial.Community(secondResident, secondResident * hunters[1].CatchRate[i]);
            var previousFirst = state.Practices[0][i];
            var previousSecond = state.Practices[1][i];
            var meal = StoneWedgeTrial.Resolve(ground, first, second, visitors, CanShape(state, 0, i),
                CanShape(state, 1, i), ref state.Practices[0][i], ref state.Practices[1][i], state.UseProfitableCatch);
            state.Harvests[0][i] = meal.First;
            state.Harvests[1][i] = meal.Second;
            for (int h = 0; h < hunters.Length; h++)
            {
                var hunter = hunters[h];
                if (hunter.Population.Stock[i] <= 0) continue;
                var harvest = state.Harvests[h][i];
                if (harvest.DemonstratedToolUse && FirstToolUseYear < 0)
                {
                    FirstToolUseYear = year;
                    FirstToolUseSpeciesId = hunter.SpeciesId;
                    FirstToolUseRegion = i;
                }
                if (harvest.DemonstratedProfitablePractice && FirstProfitablePracticeYear < 0)
                {
                    FirstProfitablePracticeYear = year;
                    FirstProfitablePracticeSpeciesId = hunter.SpeciesId;
                    FirstProfitablePracticeRegion = i;
                }
                if (StoneWorked != null)
                {
                    var previous = h == 0 ? previousFirst : previousSecond;
                    bool neededLesson = previous.InstructorPlusOne > 0 && harvest.Shaped > 0
                        && (!(previous.SawBlockedFood || (state.UseProfitableCatch && previous.PreviousWedgePaid))
                            || !TriesIndependently(hunter.SpeciesId, i, previous));
                    StoneWorked(new StoneWorkStep(year, hunter.SpeciesId, hunter.Population, i, ground, harvest, previous,
                        state.Practices[h][i], state.UseProfitableCatch, neededLesson));
                }
            }
            return meal;
        }

        private void FeedStoneHunters(StoneTrialState trial)
        {
            for (int i = 0; i < RegionCount; i++)
            {
                var ground = StoneGround(trial, i);
                foreach (var hunter in hunters)
                    hunter.CatchRate[i] = hunter.AttackRate(DepthAt(i), ground.ExposedPrey, RegionCount);
                var meal = ResolveStoneGround(trial, i, ground, hunters[0].Population.Stock[i],
                    hunters[1].Population.Stock[i], 0);
                DebitStoneMeal(i, meal);
                for (int h = 0; h < hunters.Length; h++)
                {
                    var hunter = hunters[h];
                    double stock = hunter.Population.Stock[i];
                    var harvest = trial.Harvests[h][i];
                    double caught = harvest.OrdinaryCatch + harvest.ShelteredCatch;
                    ApplyHunterCatch(hunter, i, caught, 0, harvest.WorkCost);
                    UpdateHunterSite(hunter, i);
                    if (stock > 0)
                        Foraged?.Invoke(new HunterForagingStep(year, hunter, i, -1, false, -1, stock, caught, 0, 0, 0));
                    if (hunter.Population.Stock[i] < viableStock) trial.Practices[h][i].Clear();
                }
            }
        }
    }
}
