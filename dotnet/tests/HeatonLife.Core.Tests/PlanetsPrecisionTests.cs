using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsPrecisionTests
    {
        [Fact]
        public void TheSameUnfamiliarContactSeparatesCopyingFromPaidAdaptation()
        {
            var parent = PlanetsPrecisionChallenge.Run(.08, .77, .49, 2, .52, .76, .979);
            var child = PlanetsPrecisionChallenge.Run(.08, .77, .49, 4, .52, .76, .979);
            Assert.Equal(parent.GaugeYear, child.GaugeYear);
            Assert.Equal(parent.TeachingYear, child.TeachingYear);
            Assert.True(parent.GaugeYear < parent.TeachingYear && parent.TeachingYear < parent.LastTrialYear);
            Assert.Equal(parent.LastTrialYear, child.AdaptationYear);
            Assert.True(parent.FitError > parent.FittingTolerance && child.FitError <= child.FittingTolerance);
            Assert.Equal(0, parent.PartsAccepted);
            Assert.True(child.PartsAccepted >= child.PartsRequired && child.PartsRequired > 0);
            Assert.Equal(parent.TrialMaterial, child.TrialMaterial);
            Assert.Equal(parent.TrialPower, child.TrialPower);
            Assert.Equal(parent.TrialLabor, child.TrialLabor);
            Assert.True(parent.TrialPower > 0 && parent.TrialLabor > 0 && parent.TrialMaterial > 0);
            Assert.Equal("contact outside fit tolerance", parent.Status);
            Assert.Equal("replacements fitted", child.Status);
        }

        [Fact]
        public void MaterialResponseAndToleranceDetermineWhichCorrectionsMatter()
        {
            var stable = PlanetsPrecisionChallenge.Run(.60, .75, .75, 3, .52, .76, .995);
            var shrinking = PlanetsPrecisionChallenge.Run(.60, .75, .75, 3, .52, .76, .970);
            Assert.Equal(3, stable.RequiredCues);
            Assert.Equal(4, shrinking.RequiredCues);
            Assert.True(stable.PartsAccepted > 0);
            Assert.Equal(0, shrinking.PartsAccepted);
        }

        [Fact]
        public void AWorkingGaugeCannotTeachWithoutAPupilOrThroughAnIdleCohort()
        {
            var school = new PlanetsPrecisionDesign();
            var staffed = new PlanetsWorkshopCrew(1, .8, .8, .22, .02, true, 4);
            var noPupil = new PlanetsWorkshopCrew(1, .8, .8, .22, 0, true, 4);
            void Shift(int tick, PlanetsWorkshopCrew crew)
            {
                school.Begin(tick * 1_000_000L);
                school.Operate(PlanetsIndustry.ProvisionPrecisionBench(), crew, .52, .76, .98, .0002, .02);
            }
            Shift(1, staffed);
            Shift(2, noPupil);
            Shift(3, staffed);
            Assert.Equal("calibrated gauge", school.Status);
            Assert.Equal(0, school.PartsAccepted);
            Shift(4, staffed);
            school.Begin(5_000_000);
            Shift(6, staffed);
            Assert.Equal("calibrated gauge", school.Status);
            Assert.Equal(0, school.AdaptedBatches);
        }
    }
}
