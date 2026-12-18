using System;

namespace HeatonLife.Planet
{
    // A camp chooses how much equipment and time to take to a protected patch.
    // Paying for too much preparation wastes effort; too little leaves a real meal
    // behind. Juveniles compare a prediction with simply repeating the last trip.
    public sealed partial class PlanetsLearnedForaging
    {
        private double older, recent, pupils, adults, available;
        private double recentTrace, olderTrace;
        public double IncrementalFood { get; private set; }
        public int SchoolsSupportedByFood { get; private set; }
        private bool learnedClass;
        private double previousStipend;
        public double RationsFromWorkshop { get; private set; }
        public int SponsoredSuccessorClasses { get; private set; }
        // Share of locally recruited offspring raised through an extended dependent stage.
        // Adults either provision these pupils or invest the same food in prompt recruitment.
        private double broodShare = .08;
        public double LongDevelopmentShare => broodShare;
        public double ForgoneRecruitment { get; private set; }
        public double NetLearningReturn { get; private set; }
        public int SelectedForLongerDevelopment { get; private set; }
        public int SelectedForShorterDevelopment { get; private set; }
        public int PaidLaboratoryClasses { get; private set; }
        public int MentorsReceived { get; private set; }
        private int observations;
        private long lastYear = -1;
        public long WorkYear { get; private set; } = -1;
        public double SkilledShare { get; private set; }
        public double GuidedCrewFood { get; private set; }
        public int ProfitableGuidedHarvests { get; private set; }
        public int Probes { get; private set; }
        public int PaidPredictions { get; private set; }
        public int ProvedAdvantage { get; private set; }
        public int MaturedClasses { get; private set; }
        public double ExtraFood { get; private set; }
        public double JuvenileFood { get; private set; }
        public double PaidEffort { get; private set; }

        internal void Forage(PlanetsSettlement site, long year, double stock, double upkeep,
            double ordinaryGain, double access, double learning, double manipulation,
            double firstPatch, double secondPatch, double yield,
            out double plantMeal, out double preyMeal, out double expense)
        {
            plantMeal = preyMeal = expense = 0;
            if (lastYear != year - 1_000_000) { adults = pupils = 0; observations = 0; broodShare = .08; }
            lastYear = year;
            adults = Math.Min(.22 * stock, .80 * adults);
            bool job = site.Industry.Experiments > 0 && site.Industry.ConfirmedPredictions >= 2 && site.PaidLabor > 0;
            double protectedPlant = .18 * Math.Max(0, firstPatch);
            double protectedPrey = .18 * Math.Max(0, secondPatch);
            double food = protectedPlant + protectedPrey;
            double ordinaryMeal = Math.Max(0, ordinaryGain + upkeep);
            double pressure = Math.Max(0, 1 - ordinaryMeal / (1.25 * upkeep));
            // The small sentinel harvest tells the camp how many prey signs and
            // edible shoots are visible. A prior harvest calibrates their predictive value.
            double trace = (Math.Sqrt(protectedPlant) + Math.Sqrt(protectedPrey)) > 0
                ? Math.Sqrt(protectedPlant) / (Math.Sqrt(protectedPlant) + Math.Sqrt(protectedPrey)) : .5;
            double actual = food > 0 ? protectedPlant / food : .5;
            double previousPupils = Math.Min(.22 * stock, pupils);
            bool previousProfessional = learnedClass;
            double previousPayment = previousStipend; previousStipend = 0;
            learnedClass = false;
            pupils = 0;
            // One class has to eat through its dependent stage and have practicing
            // carers. Productive millwrights can later employ an established school.
            double probe = Math.Min(broodShare * .22 * stock * pressure, .65 * site.TrainedHelpers);
            if (job && adults > 0) probe = Math.Max(probe, Math.Min(.06 * stock, .8 * adults));
            double budget = Math.Min(ordinaryMeal * .12 + Math.Min(site.Reserve, .10 * upkeep),
                Math.Max(0, stock + ordinaryGain));
            double classSize = Math.Min(probe, budget / (.060 + .016 / learning));
            if (classSize > 0 && (food > 0 || job))
            {
                pupils = classSize; learnedClass = job && adults > 0;
                double provisions = .060 * classSize, tutoring = .016 * classSize / learning;
                expense += provisions + tutoring; JuvenileFood += provisions; PaidEffort += tutoring;
                if (learnedClass)
                {
                    // An active measuring shop buys the people-hours of a trained
                    // teacher and provides food for the students' longer childhood.
                    // Support never exceeds a real, previously available payroll.
                    double researchShift = .0015 * (1 + site.Industry.FixedRigShare) * stock / learning;
                    double targeted = Math.Min(classSize, Math.Max(.20 * adults, researchShift - adults));
                    double wanted = targeted * (.060 + .016 / learning + ordinaryMeal / stock);
                    double paid = site.Industry.PayApprenticeRations(Math.Min(wanted, site.PaidLabor), upkeep / stock);
                    previousStipend = paid; RationsFromWorkshop += paid;
                    expense -= paid;
                    if (paid > 0) SponsoredSuccessorClasses++;
                }
                Probes++;
            }
            // A successor tests the previous measured trend without seeing today's
            // extraction return. The actual yield bounds both the trial and its
            // comparison to a novice who packed for the last observed patch.
            double value = 0;
            if ((previousPupils > 0 || adults > 0) && food > 0 && observations >= 2)
            {
                double slope = Math.Abs(recentTrace - olderTrace) > .005
                    ? (recent - older) / (recentTrace - olderTrace) : 0;
                double prediction = Math.Max(0, Math.Min(1, recent + slope * (trace - recentTrace)));
                // A graduate also works. It can guide additional available hands to
                // the next patch, provided the general camp actually trained helpers.
                double assistants = Math.Min(4 * (adults + previousPupils),
                    Math.Max(0, site.TrainedHelpers - adults - previousPupils));
                double crew = previousPupils + adults + assistants;
                // Each crew assigns a limited number of people to two distinct
                // feeding grounds. Many hands pursuing the same remaining food
                // encounter one another and give diminishing returns.
                double workCapacity = crew * access * manipulation;
                // Hard food occurs along a narrow feeding front between the two
                // patch types. Only part of a crew searching off that front finds
                // the available stock. Successful repeated maps are a valid tactic.
                double width = .04 + .12 * food / (food + stock);
                double skillError = (prediction - actual) / width, routineError = (recent - actual) / width;
                double forecastWork = workCapacity / (1 + skillError * skillError);
                double repeatedWork = workCapacity / (1 + routineError * routineError);
                double fromFirst = CollectPatch(protectedPlant, forecastWork * prediction, stock);
                double fromSecond = CollectPatch(protectedPrey, forecastWork * (1 - prediction), stock);
                double forecastCatch = fromFirst + fromSecond;
                double repeatCatch = CollectPatch(protectedPlant, repeatedWork * recent, stock)
                    + CollectPatch(protectedPrey, repeatedWork * (1 - recent), stock);
                double work = .018 * crew;
                double immediate = ordinaryMeal / stock * previousPupils;
                ForgoneRecruitment += immediate;
                double advantage = yield * (forecastCatch - repeatCatch);
                IncrementalFood += forecastCatch - repeatCatch;
                double tuition = previousPupils * (.060 + .016 / learning);
                value = advantage - immediate;
                if (adults > 0 && advantage > work && yield * forecastCatch > work) ProfitableGuidedHarvests++;
                GuidedCrewFood += forecastCatch * (adults + assistants) / crew;
                expense += work; PaidEffort += work; PaidPredictions++;
                if (previousPupils > 0 && advantage > tuition && yield * forecastCatch > work + tuition)
                { adults += previousPupils; ProvedAdvantage++; MaturedClasses++; SchoolsSupportedByFood++; }
                plantMeal = fromFirst; preyMeal = fromSecond;
            }
            if (job && previousProfessional && adults > 0 && previousPupils > 0)
            {
                // Later schools can practice the same observation-and-test method on
                // a measured instrument. This job includes an actual confirmed load test.
                double graduates = Math.Min(previousPupils, adults);
                adults = Math.Min(.22 * stock, adults + graduates);
                MaturedClasses++; PaidLaboratoryClasses++;
                // Employment can pay for long development after the food niche changes.
                value += previousPayment;
            }
            if (previousPupils > 0)
            {
                double cost = previousPupils * (.060 + .016 / learning);
                NetLearningReturn += value - cost;
                if (value > cost) SelectedForLongerDevelopment++;
                else SelectedForShorterDevelopment++;
                // Keep the two routes in the local breeding population. Reproductive
                // returns alter the share of the next brood, with low-level exploration.
                // Equal returns are neutral even when a tiny cohort's scaling term underflows to zero.
                double relative = value == cost ? 1 : Math.Max(.2, Math.Min(3, 1 + (value - cost) / (.12 * previousPupils)));
                double adjusted = broodShare * relative;
                broodShare = .004 + .992 * adjusted / (1 - broodShare + adjusted);
            }
            if (pupils > 0 || adults > 0)
            {
                olderTrace = recentTrace; recentTrace = trace; older = recent; recent = actual; observations = Math.Min(2, observations + 1);
            }
            else observations = 0;
            ExtraFood += plantMeal + preyMeal;
            WorkYear = year;
            SkilledShare = Math.Min(.22, adults / stock); available = .15 * adults;
        }
        internal void GraduateFieldClass(long year, double stock, double young)
        {
            adults = Math.Min(.22 * stock, adults + young);
            WorkYear = year; SkilledShare = adults / stock; MaturedClasses++; SchoolsSupportedByFood++;
        }
        private static double CollectPatch(double food, double work, double stock)
        {
            if (food <= 0 || work <= 0) return 0;
            // Searching at low density uses time. At higher density the crew rapidly
            // saturates: a patch cannot supply more actual biomass than it holds.
            return work * food / (food + work + .025 * stock);
        }
        internal double OfferMentor(double wanted) => Math.Min(available, Math.Min(adults, wanted));
        internal void SendMentor(PlanetsLearnedForaging recipient, double people, long year)
        {
            if (people <= 0 || people > adults || people > available) return;
            adults -= people; available -= people;
            double prior = recipient.adults;
            recipient.broodShare = (recipient.broodShare * prior + broodShare * people) / (prior + people);
            recipient.adults += people; recipient.lastYear = year; recipient.MentorsReceived++;
        }
    }
}
