using System;

namespace HeatonLife.Planet
{
    public enum WedgeContact { Migration, ForagingVisit }

    /// <summary>A demonstrated local technique met an established, inexperienced community of the same species.</summary>
    public readonly struct WedgeLesson
    {
        public long Year { get; }
        public int SpeciesId { get; }
        public int TeacherRegion { get; }
        public int LearnerRegion { get; }
        public WedgeContact Contact { get; }
        public double TravelingBiomass { get; }
        public bool Taught { get; }

        internal WedgeLesson(long year, int speciesId, int teacher, int learner, WedgeContact contact, double mass, bool taught)
        {
            Year = year;
            SpeciesId = speciesId;
            TeacherRegion = teacher;
            LearnerRegion = learner;
            Contact = contact;
            TravelingBiomass = mass;
            Taught = taught;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private bool teachingEnabled;
        public event Action<WedgeLesson>? WedgeLessonOffered;

        /// <summary>A lesson cues one local attempt next interval. Learning alone earns no tool-use milestone.
        /// A listener can count eligible contacts in an otherwise identical control with teaching off.</summary>
        public void SetStoneTeaching(bool enabled)
        {
            if (enabled && stoneTrial == null) throw new InvalidOperationException("Enable the stone trial before teaching.");
            if (teachingEnabled && !enabled && stoneTrial != null)
                foreach (var practices in stoneTrial.Practices)
                    for (int i = 0; i < practices.Length; i++)
                        practices[i].InstructorPlusOne = 0;
            teachingEnabled = enabled;
        }

        private bool ObserveWedgeContacts => stoneTrial != null && (teachingEnabled || WedgeLessonOffered != null);

        private void OfferWedgeLesson(AquaticHunter hunter, int teacher, int learner, WedgeContact contact, double traveling)
        {
            var trial = stoneTrial!;
            var pop = hunter.Population;
            if (teacher == learner || traveling <= 0 || !pop.Established[teacher] || !pop.Established[learner]
                || pop.Stock[teacher] < viableStock || pop.Stock[learner] < viableStock) return;
            int h = hunter.Shelf ? 0 : 1;
            var practices = trial.Practices[h];
            if (practices[teacher].FunctionalUseIntervals < 2 || practices[learner].FunctionalUseIntervals > 0) return;
            bool taught = teachingEnabled && practices[learner].InstructorPlusOne == 0;
            if (taught) practices[learner].InstructorPlusOne = teacher + 1;
            WedgeLessonOffered?.Invoke(new WedgeLesson(year, hunter.SpeciesId, teacher, learner, contact, traveling, taught));
        }

        private void ObserveVisitingLearners(StoneTrialState trial, ForagingState routes)
        {
            for (int h = 0; h < hunters.Length; h++)
            {
                var hunter = hunters[h];
                for (int home = 0; home < RegionCount; home++)
                {
                    double effort = routes.Routes[h].Effort[home];
                    if (!hunter.Population.Established[home] || effort <= 0) continue;
                    int direction = routes.Routes[h].Direction[home];
                    if (direction < 0) continue;
                    int host = neighbors[home][direction];
                    // Residents demonstrate while visitors are physically at this feeding ground.
                    if (trial.Harvests[h][host].ShelteredCatch > 0)
                        OfferWedgeLesson(hunter, host, home, WedgeContact.ForagingVisit, effort);
                }
            }
        }
    }
}
