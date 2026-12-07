using System;

namespace HeatonLife.Planet
{
    internal static class PlanetMath
    {
        // Each historical model accumulates in row-major binary64 order.
        internal static double Sum(double[] values)
        {
            double result = 0;
            foreach (double value in values) result += value;
            return result;
        }

        internal static double[] Filled(int count, double value)
        {
            var result = new double[count];
            Array.Fill(result, value);
            return result;
        }
    }
}
