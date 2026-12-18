using System;

namespace HeatonLife
{
    /// <summary>
    /// Asymptotic Lenia (Kawaguchi et al. 2021): relax toward a target, no clipping.
    /// T(u) = (G(u) + 1) / 2 in [0, 1]; A &lt;- A + dt * (T(K ⊛ A) - A). With dt &lt;= 1
    /// the update is a convex combination, so A stays in [0, 1] naturally.
    /// </summary>
    public sealed class AsymptoticLenia : LeniaBase
    {
        public AsymptoticLenia(
            int width,
            int height,
            int radius = 13,
            double mu = 0.15,
            double sigma = 0.017,
            double dt = 0.1)
            : base(width, height, LeniaRule.FromDt(radius, mu, sigma, dt))
        {
            SeedBlobs(40, 0); // the Python constructor's default init
        }

        /// <summary>Start at a saved reset point with its own clock and seed metadata.</summary>
        public AsymptoticLenia(int width, int height, LeniaRule rule, ReadOnlySpan<double> initial, int startGeneration = 0, uint seed = 0)
            : base(width, height, rule)
        {
            InitializeStart(initial, startGeneration, seed);
        }

        private protected override void StepOnce(LeniaDiagnostics? output, bool advance)
        {
            double[] potential = Potential();
            if (output != null) potential.CopyTo(output.Potential, 0);
            double[] destination = advance ? _state : output!.Next;
            for (int i = 0; i < _state.Length; i++)
            {
                double growth = Growth(potential[i]);
                if (output != null) output.Growth[i] = growth;
                double target = (growth + 1.0) / 2.0;
                destination[i] = _state[i] + Dt * (target - _state[i]);
            }
        }
    }
}
