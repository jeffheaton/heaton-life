using System;

namespace HeatonLife.Planet
{
    // A workshop can buy a sample of a neighbor's material and the result of a load
    // test. Its pupils have to make a working combined joint for a different load.
    public sealed partial class PlanetsWorkshopSchool
    {
        private long experimentYear = -1, lessonYear = -1;
        private double localCompliance, foreignCompliance, foreignMaterial;
        private double firstObservation, secondObservation, referenceLoad;
        private int peer = -1;
        private bool taughtExperiment;
        public long? FirstSampleYear { get; private set; }
        public int SamplesReceived { get; private set; }
        public int ImportedAssays { get; private set; }
        public int RecordsReceived { get; private set; }
        private double trialLoad, trialError, correction;
        private long trialYear = -1, fittedYear = -1;
        private bool taughtCorrection;
        public bool Transferred { get; private set; }
        public int LocalExperiments { get; private set; }
        public int Lessons { get; private set; }
        public int RemoteTests { get; private set; }
        public int AcceptedJoints { get; private set; }
        private long classYear = -1;
        private double classLoad, classStock;
        public int ClassesFunded { get; private set; }
        public int ClassesGraduated { get; private set; }
        public long? FirstGraduationYear { get; private set; }
        public long? FirstJointYear { get; private set; }

        // Reproduce the previous class's verified prediction under a different load.
        internal double TrainResearchers(PlanetsIndustry shop, PlanetsWorkshopCrew crew, long year, double shortage)
        {
            if (shortage <= 0 || !crew.HasTools || crew.Learning <= 0 || crew.Manipulation <= 0 || year <= classYear)
                return 0;
            // Trained helpers already include the apprentices. Each pupil needs a separate teacher.
            double seats = Math.Min(shortage, Math.Min(crew.Apprentices, crew.Helpers - crew.Apprentices));
            if (seats <= 0 || !shop.PayDesignWork(seats / crew.Learning, .1 * seats)) return 0;
            double trained = 0;
            if (classYear == shop.PreviousRound(year) && classStock > 0 && classLoad != shop.TestLoad)
            {
                trained = Math.Min(seats, classStock / shop.Population);
                ClassesGraduated++;
                FirstGraduationYear ??= year;
            }
            classStock = seats * shop.Population;
            classLoad = shop.TestLoad;
            classYear = year;
            ClassesFunded++;
            return trained;
        }

        // Effective compliance includes die and stock. Use two different local loads
        // to distinguish spring-back from the fixed offset in the work holder.
        private const double Offset = .012;
        // The trained investigator interprets a new observation or an unexplained
        // error. The people who learned the completed task may repeat ordinary fits.
        internal bool HasOpenInquiry(double mineral)
            => experimentYear < 0 || Math.Abs(localCompliance - (.018 + .12 * mineral)) > .0002 ||
               peer >= 0 && foreignCompliance <= 0 ||
               trialYear >= 0 && !taughtCorrection && peer >= 0;

        internal bool Practice(PlanetsIndustry shop, PlanetsWorkshopCrew crew, long year, double mineral)
        {
            if (crew.Helpers <= 0 || crew.Apprentices <= 0 || !crew.HasTools) return false;
            double actual = .018 + .12 * mineral;
            double writing = (.00075 + .00075 * shop.FixedRigShare) / (crew.Learning * crew.Manipulation);
            if (experimentYear < 0 || Math.Abs(localCompliance - actual) > .0002)
            {
                if (!shop.PayDesignWork(writing, .00055)) return false;
                // A replacement local material needs its own lessons and fit.
                taughtExperiment = Transferred = taughtCorrection = false;
                trialYear = fittedYear = lessonYear = -1;
                if (peer >= 0)
                {
                    if (Math.Abs(actual - foreignMaterial) < .0005) peer = -1;
                    else SetReferenceLoad(actual);
                }
                firstObservation = Offset + .25 * actual;
                secondObservation = Offset + .75 * actual;
                localCompliance = (secondObservation - firstObservation) / .50;
                experimentYear = year;
                LocalExperiments++;
                return false;
            }
            if (experimentYear >= year) return false;
            // A tester, an instructor and a pupil can distribute a longer procedure
            // between them. Detailed written instructions take additional paid work.
            double instruction = writing * 4 / Math.Max(1, crew.SequenceCapacity);
            if (Math.Min(crew.Helpers, crew.Apprentices) < instruction ||
                !shop.PayDesignWork(instruction, .00010))
            {
                lessonYear = -1;
                Transferred = false;
                return false;
            }
            bool pupil = lessonYear >= 0 && lessonYear == shop.PreviousRound(year);
            lessonYear = year;
            taughtExperiment = true;
            Lessons++;
            // A quarry can supply a specimen even when it cannot provide a test record.
            if (peer >= 0 && foreignCompliance <= 0)
            {
                if (shop.PayDesignWork(writing, .00055))
                {
                    double first = Offset + .25 * foreignMaterial;
                    double second = Offset + .75 * foreignMaterial;
                    foreignCompliance = (second - first) / .5;
                    ImportedAssays++;
                }
                return false;
            }
            if (!pupil) { Transferred = false; return false; }
            if (Transferred) return true;
            if (peer < 0 || foreignMaterial <= 0 || !shop.PayDesignWork(writing, .00028)) return false;
            RemoteTests++;
            // The two materials flex in series. The pupil uses the local and imported
            // readings to set the stop. A copied local setting cannot solve the test.
            double changedLoad = trialYear < 0 ? .5 * referenceLoad : referenceLoad;
            double stop = changedLoad * 2 * localCompliance + 2 * Offset;
            if (taughtCorrection && fittedYear < year) stop += changedLoad * correction;
            double observed = changedLoad * (actual + foreignMaterial) + 2 * Offset;
            double error = observed - stop;
            if (trialYear < 0)
            {
                trialLoad = changedLoad;
                trialError = error;
                trialYear = year;
                return false;
            }
            if (!taughtCorrection)
            {
                // Compare a new reading at double the load with the earlier apprentice's
                // failed fit. A measured slope supplies the new material correction.
                correction = (error - trialError) / (changedLoad - trialLoad);
                if (Math.Abs(correction - (foreignCompliance - localCompliance)) > .00025)
                    return false;
                fittedYear = year;
                taughtCorrection = true;
                return false;
            }
            if (fittedYear >= year || Math.Abs(error) > .00025) return false;
            AcceptedJoints++;
            FirstJointYear ??= year;
            return Transferred = true;
        }

        private void SetReferenceLoad(double local) =>
            referenceLoad = .55 + .9 * Math.Min(1, Math.Abs(foreignMaterial - local) / .12);

        internal bool NeedsSample(long year) => lessonYear == year && !Transferred && peer < 0;

        internal void ReceiveSample(PlanetsIndustry sender, PlanetsIndustry receiver,
            int region, long year, double grade, int edges, double reserved)
        {
            if (!NeedsSample(year)) return;
            double material = .018 + .12 * grade;
            if (Math.Abs(material - localCompliance) < .0005) return;
            double mass = .00006 * Math.Min(sender.Population, receiver.Population);
            if (!sender.PaySchoolCargo(mass, edges, reserved)) return;
            peer = region;
            foreignMaterial = material;
            foreignCompliance = 0;
            SetReferenceLoad(localCompliance);
            var record = ReferenceEquals(sender, receiver) ? null : sender.School;
            if (record != null && record.taughtExperiment && Math.Abs(record.localCompliance - material) <= 1e-12)
            {
                foreignCompliance = (record.secondObservation - record.firstObservation) / .5;
                RecordsReceived++;
            }
            SamplesReceived++;
            FirstSampleYear ??= year;
        }

        private double markedScale, markedYield;
        private long markingYear = -1;
        public int TrialCards { get; private set; }
        public int CheckedCards { get; private set; }

        // A pupil learns from the actual miss on an earlier customer's order.
        // A near-empty site still has to provision one complete physical master.
        // A later crew must measure and apply the written setting to a new order.
        internal double UseCard(PlanetsIndustry shop, PlanetsWorkshopCrew crew, double change,
            double yield, long year)
        {
            if (!Transferred || markingYear < 0 || markingYear >= year ||
                Math.Abs(markedYield - yield) > .0005 || change <= 0) return 0;
            double effort = .00016 * (1 + shop.FixedRigShare) / crew.Manipulation;
            if (Math.Min(crew.Helpers, crew.Apprentices) < effort ||
                !shop.PayPrecisionWork(effort, .00010 * shop.FixedRigShare, .00001)) return 0;
            CheckedCards++;
            return markedScale * change;
        }
        internal void StudyFailedFit(PlanetsIndustry shop, PlanetsWorkshopCrew crew, double change,
            double observedError, double yield, long year)
        {
            if (!Transferred || change <= 0) return;
            double lesson = .00028 * (1 + shop.FixedRigShare) / (crew.Manipulation * crew.Learning);
            if (Math.Min(crew.Helpers, crew.Apprentices) < lesson ||
                !shop.PayPrecisionWork(lesson, .00020 * shop.FixedRigShare, .00002)) return;
            markedScale = Math.Round(4096 * observedError / change) / 4096;
            markedYield = yield;
            markingYear = year;
            TrialCards++;
        }

        internal void Close()
        {
            classStock = 0;
            classYear = lessonYear = markingYear = -1;
            Transferred = false;
        }
    }
}
