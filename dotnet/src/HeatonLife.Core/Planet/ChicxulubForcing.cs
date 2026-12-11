using System;

namespace HeatonLife.Planet
{
    /// <summary>Idealized dust clearing and surface cooling after a Chicxulub-scale impact.
    /// Senel et al. (2023), doi:10.1038/s41561-023-01290-4, motivate a short photosynthesis
    /// crisis and a longer cooling tail. The response is shared by both planet models.</summary>
    public static class ChicxulubForcing
    {
        public const int ClearingYears = 20;

        public static double OpticalDepth(double yearsSinceImpact, double initialOpticalDepth)
        {
            if (yearsSinceImpact < 0 || yearsSinceImpact >= ClearingYears) return 0;
            return initialOpticalDepth * DetMath.Exp(-yearsSinceImpact / 2.5) * (1 - yearsSinceImpact / ClearingYears);
        }

        public static double Transmission(double yearsSinceImpact, double initialOpticalDepth) =>
            DetMath.Exp(-OpticalDepth(yearsSinceImpact, initialOpticalDepth));

        public static double ThermalResponse(double yearsSinceImpact)
        {
            if (yearsSinceImpact < 0 || yearsSinceImpact >= ClearingYears) return 0;
            return (1 - DetMath.Exp(-yearsSinceImpact)) * DetMath.Exp(-yearsSinceImpact / 7)
                * (1 - yearsSinceImpact / ClearingYears);
        }
    }
}
