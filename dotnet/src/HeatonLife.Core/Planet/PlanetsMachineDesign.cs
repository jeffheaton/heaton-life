using System;

namespace HeatonLife.Planet
{
    /// <summary>Handling and instruction available at this workshop today. Body size is the
    /// ecology's relative size, not kilograms. Staffing is a share of this community's biomass.</summary>
    public readonly struct PlanetsWorkshopCrew
    {
        public readonly double BodySize, Manipulation, Learning, Helpers, Apprentices;
        public readonly bool HasTools;
        public readonly int SequenceCapacity;

        public PlanetsWorkshopCrew(double bodySize, double manipulation, double learning,
            double helpers, double apprentices, bool hasTools, int sequenceCapacity = 0)
        {
            BodySize = Math.Max(0, bodySize);
            Manipulation = Fraction(manipulation);
            Learning = Fraction(learning);
            Helpers = Fraction(helpers);
            Apprentices = Fraction(apprentices);
            HasTools = hasTools;
            SequenceCapacity = sequenceCapacity > 0 ? sequenceCapacity : AncestralCapacity(BodySize, Learning);
        }

        // Relative size and learning are coarse inherited proxies for an ancestral worker's
        // capacity to coordinate cues. A descendant can inherit a different working capacity.
        public static int AncestralCapacity(double bodySize, double learning) =>
            Math.Min(5, Math.Max(2, (int)Math.Floor(1 + 2.4 * Fraction(learning) +
                1.45 * Math.Sqrt(Math.Max(0, bodySize)))));

        // Under similar proportions the force a muscle can apply scales with cross section.
        // Only a few trained handlers can grip the same coupling at once.
        internal double UnaidedForce => DetMath.Pow(BodySize, 2.0 / 3.0) * Manipulation *
            (1 + Math.Min(2, 6 * Helpers));
        private static double Fraction(double x) => Math.Max(0, Math.Min(1, x));
    }

    /// <summary>A local school of millwrights. The workshop demonstrates a hoist on a trial
    /// load, passes its actual rigging pattern to apprentices, and tests their replica before
    /// allowing it to lift a full mill coupling. Work, ore and meals are charged at the site.</summary>
    public sealed partial class PlanetsMachineDesign
    {
        // Each additional moving pulley doubles ideal purchase and adds friction and travel.
        // A hand workshop can thread up to four moving stages in the available frame.
        private const int MaximumRatio = 16;
        private int candidateRatio = 1;
        private long year;
        private partial struct Pattern
        {
            public int Ratio;
            public long Learned, Taught;
        }
        private Pattern instructor, apprentice, nextInstructor, nextApprentice, reproduced;
        private partial struct Installation
        {
            public int Ratio;
            public long Learned, Taught, Reproduced, Assembled;
            public double Unaided, Force, Load, Material, Labor;
        }
        private Installation installed, opening, operating;

        public int TimesTrialed { get; private set; }
        public int TimesLearned { get; private set; }
        public int TimesTaught { get; private set; }
        public int TimesReproduced { get; private set; }
        public int HandlingFailures { get; private set; }
        public int Assemblies { get; private set; }
        public bool HasBuilders => reproduced.Ratio > 0;
        /// <summary>Last proven milling pattern preserved by local instruction.</summary>
        public int RetainedRatio { get; internal set; }
        public int PlanRatio { get; private set; }
        public int TaughtRatio { get; private set; }
        public int BuiltRatio => installed.Ratio;
        public long LastLearnedYear { get; private set; } = -1;
        public long LastTaughtYear { get; private set; } = -1;
        public long LastReproducedYear { get; private set; } = -1;
        public long FirstAssemblyYear { get; private set; } = -1;
        public long LastAssemblyYear => installed.Ratio == 0 ? -1 : installed.Assembled;
        public long LastAssemblyLearnedYear => installed.Ratio == 0 ? -1 : installed.Learned;
        public long LastAssemblyTaughtYear => installed.Ratio == 0 ? -1 : installed.Taught;
        public long LastAssemblyReproducedYear => installed.Ratio == 0 ? -1 : installed.Reproduced;
        public double LastAssemblyUnaidedForce => installed.Unaided;
        public double LastAssemblyForce => installed.Force;
        public double LastAssemblyLoad => installed.Load;
        public double LastAssemblyMaterial => installed.Material;
        public double LastAssemblyLabor => installed.Labor;
        public double LastBlockedForce { get; private set; }
        public double LastBlockedLoad { get; private set; }
        public bool LastBlockedIsPrototype { get; private set; }

        // A receipt for the previously installed plant that actually milled ore this interval.
        public int OutputRatio => operating.Ratio;
        public long OutputLearnedYear => operating.Ratio == 0 ? -1 : operating.Learned;
        public long OutputTaughtYear => operating.Ratio == 0 ? -1 : operating.Taught;
        public long OutputReproducedYear => operating.Ratio == 0 ? -1 : operating.Reproduced;
        public long OutputAssemblyYear => operating.Ratio == 0 ? -1 : operating.Assembled;
        public double OutputUnaidedForce => operating.Unaided;
        public double OutputForce => operating.Force;
        public double OutputLoad => operating.Load;
        public double OutputMaterial => operating.Material;
        public double OutputLabor => operating.Labor;

        internal void Begin(long age)
        {
            year = age >= 0 ? age : year + 1_000_000;
            opening = installed;
            operating = default;
            instructor = nextInstructor;
            apprentice = nextApprentice;
            reproduced = nextInstructor = nextApprentice = default;
        }

        internal void Idle()
        {
            Begin(-1);
            instructor = apprentice = default;
            candidateRatio = 1;
        }

        private static int Stages(int ratio) => ratio switch { 16 => 4, 8 => 3, 4 => 2, 2 => 1, _ => 0 };

        private static double Lift(double unaided, int ratio) => unaided * ratio / (1 + .22 * Stages(ratio));

        internal bool Practice(PlanetsIndustry site, PlanetsWorkshopCrew crew, double load)
        {
            if (!crew.HasTools || crew.Learning <= 0 || crew.Manipulation <= 0 ||
                crew.BodySize <= 0 || crew.Helpers <= 0) return false;
            double unaided = crew.UnaidedForce;
            // Before a full coupling is risked, a small rig must lift a half-load proof weight.
            double proof = .5 * load;
            if (apprentice.Ratio > 0 && apprentice.Taught < year)
            {
                if (!TestPattern(site, crew, apprentice.Ratio, unaided, proof)) return false;
                reproduced = apprentice;
                LastReproducedYear = year;
                TimesReproduced++;
                instructor = reproduced;
                if (Lift(unaided, reproduced.Ratio) < load)
                {
                    RecordFailure(reproduced.Ratio, unaided, load, false);
                    reproduced = instructor = default;
                    return false;
                }
            }
            if (instructor.Ratio > 0 && instructor.Learned < year)
            {
                // A practiced instructor must have an actual pupil. Threading more moving
                // pulleys requires more instruction and more material for the teaching rig.
                double lesson = .00060 * (1 + .85 * Stages(instructor.Ratio)) / crew.Learning;
                if (Math.Min(crew.Apprentices, crew.Helpers) >= lesson &&
                    site.PayDesignWork(lesson, .12 * lesson))
                {
                    nextApprentice = instructor;
                    nextApprentice.Taught = year;
                    LastTaughtYear = year;
                    TaughtRatio = instructor.Ratio;
                    TimesTaught++;
                }
                return HasBuilders;
            }
            // After a closure the remembered rig is a starting point for a new paid proof.
            int trialRatio = Math.Max(candidateRatio, RetainedRatio);
            if (TestPattern(site, crew, trialRatio, unaided, proof))
            {
                // The setting that moved the weight is the instruction a demonstrator can pass on.
                PlanRatio = trialRatio;
                LastLearnedYear = year;
                TimesLearned++;
                nextInstructor = new Pattern { Ratio = trialRatio, Learned = year };
            }
            return false;
        }

        private bool TestPattern(PlanetsIndustry site, PlanetsWorkshopCrew crew, int ratio,
            double unaided, double proof)
        {
            double parts = .0007 * (1 + Stages(ratio));
            double work = .0010 * (1 + .60 * Stages(ratio)) / (crew.Manipulation * crew.Learning);
            if (!site.PayDesignWork(work, parts)) return false;
            TimesTrialed++;
            if (Lift(unaided, ratio) >= proof) return true;
            RecordFailure(ratio, unaided, proof, true);
            return false;
        }

        private void RecordFailure(int ratio, double unaided, double load, bool prototype)
        {
            HandlingFailures++;
            LastBlockedForce = Lift(unaided, ratio);
            LastBlockedLoad = load;
            LastBlockedIsPrototype = prototype;
            candidateRatio = Math.Min(MaximumRatio, ratio * 2);
        }

        internal double Assemble(PlanetsIndustry site, PlanetsWorkshopCrew crew, double load, double budget)
        {
            if (!HasBuilders || !crew.HasTools) return 0;
            double unaided = crew.UnaidedForce;
            double force = Lift(unaided, reproduced.Ratio);
            if (force < load) return 0;
            int stages = Stages(reproduced.Ratio);
            // Greater purchase moves the same weight through a longer pull and requires extra
            // sheaves and cord. A fractional frame below the smallest working unit cannot mill.
            double workPerUnit = (1 + .50 * stages) / crew.Manipulation;
            double orePerUnit = .35 + .12 * stages;
            double units = Math.Min(budget / workPerUnit, site.BuildableUnits(workPerUnit, orePerUnit));
            if (units < .0005 || !site.PayDesignWork(units * workPerUnit, units * orePerUnit)) return 0;
            installed = new Installation
            {
                Ratio = reproduced.Ratio,
                Learned = reproduced.Learned,
                Taught = reproduced.Taught,
                Reproduced = year,
                Assembled = year,
                Unaided = unaided,
                Force = force,
                Load = load,
                Material = units * orePerUnit,
                Labor = units * workPerUnit
            };
            if (FirstAssemblyYear < 0) FirstAssemblyYear = year;
            Assemblies++;
            return units;
        }

        internal bool HasOpeningInstallation => opening.Ratio > 0 && opening.Assembled < year;

        internal void RecordOutput()
        {
            if (HasOpeningInstallation) operating = opening;
        }
    }
}
