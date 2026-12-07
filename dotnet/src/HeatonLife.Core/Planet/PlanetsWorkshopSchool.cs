using System;

namespace HeatonLife.Planet
{
    // A workshop can buy a sample of a neighbor's material and the result of a load
    // test. Its pupils have to make a working combined joint for a different load.
    public sealed class PlanetsWorkshopSchool
    {
        private long experimentYear = -1, lessonYear = -1;
        private double localCompliance, foreignCompliance, foreignMaterial;
        private double firstObservation, secondObservation, referenceLoad;
        private int peer = -1;
        private double trialLoad, trialError, correction;
        private long trialYear = -1, fittedYear = -1;
        private bool taughtCorrection;
        public bool Transferred { get; private set; }
        public int LocalExperiments { get; private set; }
        public int Lessons { get; private set; }
        public int RemoteTests { get; private set; }
        public int AcceptedJoints { get; private set; }

        // Effective compliance includes die and stock. Use two different local loads
        // to distinguish spring-back from the fixed offset in the work holder.
        private const double Offset = .012;
        // The trained investigator interprets a new observation or an unexplained
        // error. The people who learned the completed task may repeat ordinary fits.
        internal bool HasOpenInquiry(double mineral)
            => experimentYear < 0 || Math.Abs(localCompliance - (.018 + .12 * mineral)) > .0002 ||
               trialYear >= 0 && !taughtCorrection && peer >= 0;

        internal bool Practice(PlanetsIndustry shop, PlanetsWorkshopCrew crew, long year, double mineral)
        {
            if (crew.Helpers <= 0 || crew.Apprentices <= 0 || !crew.HasTools) return false;
            double actual = .018 + .12 * mineral;
            double writing = (.00075 + .00075 * shop.FixedRigShare) / (crew.Learning * crew.Manipulation);
            if (experimentYear < 0 || Math.Abs(localCompliance - actual) > .0002)
            {
                if (!shop.PayDesignWork(writing, .00055)) return false;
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
            bool pupil = lessonYear == year - 1_000_000;
            lessonYear = year;
            Lessons++;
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
            return Transferred = true;
        }

        internal void SendSample(PlanetsIndustry sender, PlanetsIndustry receiver,
            PlanetsWorkshopSchool other, int region, long year)
        {
            if (experimentYear < 0 || experimentYear >= year || lessonYear < year - 1_000_000 ||
                other.Transferred || other.peer >= 0 || other.experimentYear < 0 ||
                Math.Abs(localCompliance - other.localCompliance) < .0005) return;
            // Reserve a sample and a marking tablet in addition to the ordinary paid shipment.
            double sampleMass = .00006 * Math.Min(sender.Population, receiver.Population);
            if (!sender.PaySchoolCargo(sampleMass)) return;
            other.peer = region;
            other.foreignCompliance = (secondObservation - firstObservation) / .50;
            other.foreignMaterial = localCompliance;
            other.referenceLoad = .55 + .9 * Math.Min(1, Math.Abs(localCompliance - other.localCompliance) / .12);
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

        internal void Close() { lessonYear = markingYear = -1; Transferred = false; }
    }
}
