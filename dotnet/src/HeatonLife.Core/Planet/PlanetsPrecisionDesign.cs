using System;

namespace HeatonLife.Planet
{
    /// <summary>A gauge maker measures the dimensional change of finished stock. A successor
    /// learns the gauge setting, cuts contacts for another socket and checks them for a running
    /// fit. All dimensions and shop inputs are relative simulation measures.</summary>
    public sealed partial class PlanetsPrecisionDesign
    {
        private long year, instructorYear = -1, pupilYear = -1;
        private double referenceSetting, measuredYield;

        public int SequenceCapacity { get; private set; }
        public int RequiredCues { get; private set; }
        public long GaugeYear { get; private set; } = -1;
        public long TeachingYear { get; private set; } = -1;
        public long AdaptationYear { get; private set; } = -1;
        public long LastTrialYear { get; private set; } = -1;
        public long LastLessonYear { get; private set; } = -1;
        public long LastAdaptedYear { get; private set; } = -1;
        public double ReferenceWidth { get; private set; }
        public double TargetWidth { get; private set; }
        public double MaterialYield { get; private set; }
        public double AssembledWidth { get; private set; }
        public double FitError { get; private set; }
        public double RoughWidth => LastTrialYear == year ? FinishContact(SequenceCapacity, TargetWidth, MaterialYield) : 0;
        public bool HandFinished => LastTrialYear == year && PartsAccepted > 0 && Math.Abs(AssembledWidth - RoughWidth) > 1e-10;
        public double FittingTolerance { get; private set; }
        public double PartsRequired { get; private set; }
        public double PartsAccepted { get; private set; }
        internal double UnallocatedContacts { get; private set; }
        internal void AssignContacts(double quantity) =>
            UnallocatedContacts = Math.Max(0, UnallocatedContacts - quantity);
        public double TrialLabor { get; private set; }
        public double TrialMaterial { get; private set; }
        public double TrialPower { get; private set; }
        public int AdaptedBatches { get; private set; }
        public int UnfamiliarFits { get; private set; }
        private double lastAcceptedSocket;
        private int result;
        public string Status => result switch
        {
            1 => "calibrated gauge",
            2 => "taught gauge setting",
            3 => "no trained successor",
            4 => "too little tooling or shop supply",
            5 => "contact outside fit tolerance",
            6 => "accepted batch below replacement demand",
            7 => "replacements fitted",
            _ => "no productive trial this interval"
        };

        internal void Begin(long age)
        {
            year = age >= 0 ? age : year + 1_000_000;
            UnallocatedContacts = 0;
            PartsRequired = PartsAccepted = TrialMaterial = TrialLabor = TrialPower = 0;
            result = 0;
        }

        private bool Spend(PlanetsIndustry shop, double work, double material, double power)
        {
            if (!shop.PayPrecisionWork(work, material, power)) return false;
            TrialLabor += work;
            TrialMaterial += material;
            TrialPower += power;
            return true;
        }

        // A gauge retains the master cut mechanically. Copying it is possible with a short
        // sequence. Adapting it requires holding more relations during a single worker's trial.
        // The material and allowed fit determine whether missing a correction actually matters.
        private double FinishContact(int cues, double target, double yield)
        {
            double change = target - ReferenceWidth;
            double setting = referenceSetting;
            if (cues >= 2) setting += change;                  // transfer the measured change in socket width
            if (cues >= 3) setting -= .06 * change;            // preserve running clearance at the new width
            if (cues >= 4) setting += .94 * change * (1 / measuredYield - 1); // correct stock contraction
            return setting * yield;
        }

        internal void Operate(PlanetsIndustry shop, PlanetsWorkshopCrew crew, double reference,
            double target, double yield, double demand, double specialists, double customerDemand = 0)
        {
            SequenceCapacity = crew.SequenceCapacity;
            TargetWidth = target;
            MaterialYield = yield;
            PartsRequired = demand;
            FittingTolerance = .0022 + .0012 * crew.Manipulation;
            if (!crew.HasTools || crew.Learning <= 0 || crew.Manipulation <= 0 || specialists <= 0)
            { result = 4; return; }
            bool receivedLesson = pupilYear == shop.PreviousRound(year) && pupilYear >= 0;
            if (!receivedLesson && (instructorYear != shop.PreviousRound(year) || instructorYear < 0))
            {
                // Cut a test blank to a known length; measure it cooled in the master gauge.
                if (!Spend(shop, .00022 / crew.Manipulation, .00014, .000020))
                { result = 4; return; }
                ReferenceWidth = reference;
                double measured = Math.Round(reference * yield * 65536) / 65536;
                measuredYield = measured / reference;
                referenceSetting = .94 * reference / measuredYield;
                GaugeYear = instructorYear = year;
                TeachingYear = AdaptationYear = -1;
                result = 1;
                return;
            }

            long receivedFrom = pupilYear;
            // A worker who has received a lesson can teach its use to the next cohort.
            // Without a pupil now, today's knowledge cannot silently authorize future output.
            double lesson = .00015 / crew.Learning;
            bool taught = Math.Min(crew.Apprentices, specialists) >= lesson &&
                Spend(shop, lesson, .12 * lesson, .000008);
            if (taught) LastLessonYear = pupilYear = year;
            if (!receivedLesson) { result = taught ? 2 : 3; return; }

            TeachingYear = receivedFrom;
            double workPerPart = .55 / crew.Manipulation;
            double parts = Math.Min(Math.Max(demand * 1.3, demand + customerDemand), Math.Min(specialists / workPerPart,
                Math.Min(Math.Min(shop.RefinedMaterial / 1.05, shop.AvailableFittingLabor / workPerPart),
                    shop.AvailablePower / .28)));
            parts = shop.ElectricalCapacity(ElectricalPart.Contact, parts, workPerPart);
            if (parts <= 0 || !Spend(shop, parts * workPerPart, 1.05 * parts, .28 * parts))
            { result = 4; return; }
            // Every cut blank used real conductive facing, including trial pieces rejected below.
            shop.FitElectrical(ElectricalPart.Contact, parts);
            TrialMaterial += .15 * parts;
            LastTrialYear = year;
            double wanted = .94 * target;
            AssembledWidth = FinishContact(SequenceCapacity, target, yield);
            double beforeCard = AssembledWidth;
            if (Math.Abs(beforeCard - wanted) > FittingTolerance && shop.School != null)
                AssembledWidth += shop.School.UseCard(shop, crew, target - reference, yield, year);
            FitError = Math.Abs(AssembledWidth - wanted);
            RequiredCues = 1;
            while (RequiredCues <= 4 && Math.Abs(FinishContact(RequiredCues, target, yield) - wanted) > FittingTolerance)
                RequiredCues++;
            // The shop can read a go/no-go gauge and finish a near miss by one
            // division. A high contact is lapped; a low contact requires a shim.
            // A new cut is needed for a larger error. The second pass uses fresh
            // stock, power, labor and specialist time from this same shift.
            if (FitError > FittingTolerance && FitError <= 2 * FittingTolerance)
            {
                double fittingWork = .40 / crew.Manipulation;
                double fittingMaterial = .12 + FittingTolerance / target;
                double skilledTime = Math.Max(0, specialists - parts * workPerPart);
                double finished = Math.Min(parts, Math.Min(skilledTime / fittingWork,
                    Math.Min(shop.AvailableFittingLabor / fittingWork,
                        Math.Min(shop.RefinedMaterial / fittingMaterial, shop.AvailablePower / .15))));
                if (finished > 0 && Spend(shop, fittingWork * finished, fittingMaterial * finished, .15 * finished))
                {
                    AssembledWidth += Math.Sign(wanted - AssembledWidth) * FittingTolerance;
                    FitError = Math.Abs(wanted - AssembledWidth);
                    parts = finished;
                }
            }
            if (FitError > FittingTolerance)
            {
                shop.School?.StudyFailedFit(shop, crew, target - reference, wanted - beforeCard, yield, year);
                result = 5;
                // A stock change can invalidate even a completely followed recipe.
                // Recalibrate before attempting another order in that case.
                if (RequiredCues > 4) pupilYear = instructorYear = -1;
                return;
            }
            PartsAccepted = parts;
            // Contacts fitted to today's regulator cannot be installed a second time in a new circuit or rack.
            UnallocatedContacts = Math.Max(0, parts - demand);
            if (parts < demand) { result = 6; return; }
            if (AdaptationYear < 0) AdaptationYear = year;
            if (Math.Abs(lastAcceptedSocket - target) > FittingTolerance) UnfamiliarFits++;
            lastAcceptedSocket = target;
            AdaptedBatches++;
            LastAdaptedYear = year;
            result = 7;
        }
    }

    public static class PlanetsPrecisionChallenge
    {
        /// <summary>Three equally provisioned shifts: calibration, instruction and independent
        /// fitting to the supplied unfamiliar socket. Only the specified crew traits vary.</summary>
        public static PlanetsPrecisionDesign Run(double bodySize, double manipulation, double learning,
            int sequenceCapacity, double referenceWidth, double targetWidth, double materialYield)
        {
            if (referenceWidth <= 0 || targetWidth <= 0 || materialYield <= 0 || materialYield > 1 ||
                Math.Abs(targetWidth - referenceWidth) < .01)
                throw new ArgumentOutOfRangeException(nameof(targetWidth));
            var design = new PlanetsPrecisionDesign();
            var crew = new PlanetsWorkshopCrew(bodySize, manipulation, learning, .22, .02, true, sequenceCapacity);
            for (int shift = 1; shift <= 3; shift++)
            {
                design.Begin(shift * 1_000_000L);
                design.Operate(PlanetsIndustry.ProvisionPrecisionBench(), crew, referenceWidth,
                    targetWidth, materialYield, .00020, .02);
            }
            return design;
        }
    }
}
