using System;

namespace HeatonLife.Planet
{
    // Experimental one-donor feeding rule. At a single feeding ground, ordinary local hunters
    // and incoming trips compete for exposed prey. Only local handlers can shape and use wedges.
    // Invoke once per ecology tick. The caller commits the resulting food and effort debits once.
    internal static partial class StoneWedgeTrial
    {
        internal const double FeedingYield = .40;
        private const double HandlingShare = .25;
        private const double ShapingCost = .025; // Biomass cost per unit assigned to stone work.

        internal readonly struct Ground
        {
            internal readonly double Access, ExposedPrey, ShelteredPrey, StoneCapacity;
            internal readonly int AreaUnits;
            internal double ShelterFraction => .60 * Access;

            private Ground(Ground habitat, double exposed, double sheltered, double stoneCapacity)
            {
                AreaUnits = habitat.AreaUnits;
                Access = habitat.Access;
                StoneCapacity = stoneCapacity;
                ExposedPrey = exposed;
                ShelteredPrey = sheltered;
            }

            internal Ground WithPrey(double exposed, double sheltered) => new Ground(this, exposed, sheltered, StoneCapacity);
            internal Ground WithRemainingStones(double used) =>
                new Ground(this, ExposedPrey, ShelteredPrey, Math.Max(0, StoneCapacity - used));

            internal Ground(double waterDepthKm, double neighborhoodReliefKm, int regionCount, double prey)
            {
                // Coarse depth and relief are proxies for a reachable, rough seafloor.
                // This does not imply the terrain data measured pebbles or crevices.
                AreaUnits = regionCount;
                double shallow = waterDepthKm > 0 ? Math.Max(0, 1 - waterDepthKm / .20) : 0;
                double relief = Math.Max(0, neighborhoodReliefKm);
                Access = shallow * relief / (relief + .25);
                ShelteredPrey = prey * (.60 * Access);
                ExposedPrey = prey - ShelteredPrey;
                // Loose pieces available to this community over a full interval, expressed
                // as the amount of handler biomass they can equip with replaceable wedges.
                StoneCapacity = .003 * Access / regionCount;
            }
        }

        internal partial struct Practice
        {
            internal bool SawBlockedFood, PreviousWedgePaid;
            internal int FunctionalUseIntervals, ProfitableIntervals, InstructorPlusOne;
            // One value per species and region. The host also clears it on local loss or a new origin.
            internal void Clear() => this = default;
        }

        internal readonly struct Community
        {
            // Local biomass remaining on this fishing ground after any foraging trips.
            // OpenDemand is ordinary local catch requested at this ground's EXPOSED prey density.
            internal readonly double ResidentEffort, OpenDemand;
            internal Community(double residentEffort, double openDemand)
            { ResidentEffort = residentEffort; OpenDemand = openDemand; }
        }

        internal readonly partial struct Harvest
        {
            internal readonly double OrdinaryCatch, CounterfactualCatch, Shaped, WorkCost, ShelteredCatch, NetGain;
            internal readonly bool DemonstratedToolUse, DemonstratedProfitablePractice;
            internal Harvest(double ordinaryCatch, double shaped, double shelteredCatch,
                double counterfactualCatch, Practice previous)
            {
                OrdinaryCatch = ordinaryCatch;
                CounterfactualCatch = counterfactualCatch;
                Shaped = shaped;
                WorkCost = ShapingCost * shaped;
                ShelteredCatch = shelteredCatch;
                // Marginal payoff against ordinary hunting by all consumers on this same donor
                // in this exact state; the matched full-history experiment estimates lasting effects.
                NetGain = FeedingYield * (ordinaryCatch + shelteredCatch - counterfactualCatch) - WorkCost;
                bool functional = shaped > 0 && shelteredCatch > 0;
                DemonstratedToolUse = functional && previous.FunctionalUseIntervals == 1;
                DemonstratedProfitablePractice = functional && NetGain > 0 && previous.ProfitableIntervals == 1;
            }
        }

        internal readonly struct Meal
        {
            internal readonly Harvest First, Second;
            internal readonly double VisitorScale, Removed, ShelteredTaken;
            internal Meal(Harvest first, Harvest second, double visitorScale, double visitors, double shelteredTaken)
            {
                First = first; Second = second; VisitorScale = visitorScale;
                ShelteredTaken = shelteredTaken;
                Removed = visitors * visitorScale + first.OrdinaryCatch + second.OrdinaryCatch + shelteredTaken;
            }
        }

        private static double Share(double available, double requested) =>
            requested > available ? available / requested : 1;

        private static double StoneRequest(Community community, Practice practice, Ground ground, bool enabled, bool useProfitableCatch)
            => enabled && (practice.InstructorPlusOne > 0 || practice.SawBlockedFood || (useProfitableCatch && practice.PreviousWedgePaid))
                && ground.Access > 0 && ground.ShelteredPrey > 0
                ? HandlingShare * community.ResidentEffort : 0;

        private static double OpenRequest(Community community, double shaping)
            => community.ResidentEffort > 0 ? community.OpenDemand * (1 - shaping / community.ResidentEffort) : 0;

        private static double WedgeRequest(Ground ground, double shaping)
        {
            // Only prey actually sheltered here can be dislodged by a newly shaped wedge.
            double density = ground.ShelteredPrey * ground.AreaUnits;
            return shaping * .90 * ground.Access * density / (.0006 + density);
        }

        private static Harvest Finish(ref Practice practice, Community community, Ground ground,
            double openCatch, double shaping, double extra, double ordinaryScale)
        {
            var outcome = new Harvest(openCatch, shaping, extra, community.OpenDemand * ordinaryScale, practice);
            // A tool can do its job yet cost more to use than the food it adds. Keep the evidence distinct.
            if (shaping > 0 && extra > 0 && practice.FunctionalUseIntervals < 2)
                practice.FunctionalUseIntervals++;
            // A profitable meal is a fresh cue for the next interval at this site. Overwriting
            // the cue here also forgets it after a missed, empty, or unprofitable attempt.
            practice.InstructorPlusOne = 0;
            practice.PreviousWedgePaid = shaping > 0 && extra > 0 && outcome.NetGain > 0;
            if (practice.PreviousWedgePaid && practice.ProfitableIntervals < 2)
                practice.ProfitableIntervals++;
            // Ordinary foraging provides a separate cue when it encounters sheltered prey.
            practice.SawBlockedFood = ground.ShelteredPrey > 0 && community.OpenDemand > 0;
            return outcome;
        }

        internal static Meal Resolve(Ground ground, Community first, Community second,
            double visitingOpenDemand, bool firstCanTry, bool secondCanTry, ref Practice firstPractice, ref Practice secondPractice,
            bool useProfitableCatch = true)
        {
            double ordinaryScale = Share(ground.ExposedPrey,
                first.OpenDemand + second.OpenDemand + visitingOpenDemand);
            double shapeA = StoneRequest(first, firstPractice, ground, firstCanTry, useProfitableCatch);
            double shapeB = StoneRequest(second, secondPractice, ground, secondCanTry, useProfitableCatch);
            double stones = Share(ground.StoneCapacity, shapeA + shapeB);
            shapeA *= stones; shapeB *= stones;
            double openA = OpenRequest(first, shapeA), openB = OpenRequest(second, shapeB);
            double openScale = Share(ground.ExposedPrey, openA + openB + visitingOpenDemand);
            double wedgeA = WedgeRequest(ground, shapeA), wedgeB = WedgeRequest(ground, shapeB);
            double requested = wedgeA + wedgeB;
            double shelteredScale = Share(ground.ShelteredPrey, requested);
            return new Meal(
                Finish(ref firstPractice, first, ground, openA * openScale, shapeA, wedgeA * shelteredScale, ordinaryScale),
                Finish(ref secondPractice, second, ground, openB * openScale, shapeB, wedgeB * shelteredScale, ordinaryScale),
                openScale, visitingOpenDemand, Math.Min(ground.ShelteredPrey, requested));
        }
    }
}
