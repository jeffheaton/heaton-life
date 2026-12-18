using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>
    /// One immutable proposal (spec/lenia-search.md). Grid cells share the recipe's field.
    /// Descendants retain one sparse edit each and share their immutable ancestry.
    /// </summary>
    public sealed class LeniaCandidate
    {
        private readonly LeniaCandidate? _parent;
        public LeniaSearchRecipe Recipe { get; }
        public int Id { get; }
        public int ParentId => _parent?.Id ?? -1;
        public int EditIndex { get; }
        public double EditValue { get; }
        public LeniaRule Rule { get; }
        public LeniaInteraction Target => Rule.Interactions[Recipe.Interaction];

        private LeniaCandidate(LeniaSearchRecipe recipe, int id, LeniaRule rule,
            LeniaCandidate? parent = null, int editIndex = -1, double editValue = 0)
        {
            Recipe = recipe;
            Id = id;
            Rule = rule;
            _parent = parent;
            EditIndex = editIndex;
            EditValue = editValue;
        }

        internal static LeniaCandidate Grid(LeniaSearchRecipe recipe, int id)
        {
            int n = recipe.Size;
            double Axis(double low, double high, double center, int index)
            {
                if (n > 1 && index == 0) return low;
                if (n > 1 && index == n - 1) return high;
                double value = n == 1 ? low + (high - low) / 2 : low + (high - low) * index / (n - 1);
                return index == n / 2 && Math.Abs(center - value) <= 1e-14 ? center : value;
            }
            LeniaRule basis = recipe.Rule;
            var edge = recipe.Target;
            double mu = Axis(recipe.MuMin, recipe.MuMax, edge.Mu, id % n);
            double sigma = Axis(recipe.SigmaMin, recipe.SigmaMax, edge.Sigma, id / n);
            var rule = basis.WithInteraction(recipe.Interaction, edge.WithGrowth(mu, sigma));
            return new LeniaCandidate(recipe, id, rule);
        }

        // Per-ID streams make worker order irrelevant. The two streams never share draws.
        private static Pcg32 Stream(uint seed, int id, ulong sequence) =>
            new Pcg32(((ulong)seed << 32) | (uint)id, sequence);

        private static double Signed(Pcg32 rng) => rng.NextU32() / 2147483648.0 - 1;

        internal static LeniaCandidate Propose(LeniaSearchRecipe recipe, int id,
            IReadOnlyList<LeniaResult> elites, LeniaCandidate center, double[]? editBuffer, LeniaCmaEmitter? emitter)
        {
            var rng = Stream(recipe.Seed, id, 3);
            uint draw = rng.NextU32();
            bool restart = recipe.BatchSize > 1 && (id - recipe.GridCount) % recipe.BatchSize == 0;
            LeniaCandidate? parent = emitter != null ? emitter.Parent : restart ? null :
                elites.Count == 0 ? center : elites[(int)(draw % (uint)elites.Count)].Candidate;
            LeniaRule basis = recipe.Rule;
            LeniaRule original = parent?.Rule ?? basis;

            double Change(double value, double low, double high) =>
                Math.Clamp(value + Signed(rng) * ((high - low) / 4), low, high);
            var edge = original.Interactions[recipe.Interaction];
            var (mu, sigma) = emitter != null ? emitter.Sample(rng) :
                (Change(edge.Mu, recipe.MuMin, recipe.MuMax), Change(edge.Sigma, recipe.SigmaMin, recipe.SigmaMax));
            // Expanded searches and CMA leave the clock, network and all other edges fixed.
            var rule = emitter != null || basis.IsExpanded || recipe.IsExtendedFlow || recipe.IsVolume
                ? original.WithInteraction(recipe.Interaction, edge.WithGrowth(mu, sigma))
                : MutateSimple(recipe, original, mu, sigma, rng);
            if (!recipe.MutateCells) return new LeniaCandidate(recipe, id, rule, parent);
            double[] field = editBuffer!;
            recipe.Initial.CopyTo(field);
            parent?.ApplyEdits(field);
            int index = Edit(field, recipe, rng, 0.05);
            return new LeniaCandidate(recipe, id, rule, parent, index, field[index]);
        }

        private static LeniaRule MutateSimple(LeniaSearchRecipe recipe, LeniaRule original, double mu, double sigma, Pcg32 rng)
        {
            var basis = recipe.Rule;
            int radius = Math.Clamp(original.Radius + (int)(rng.NextU32() % 3) - 1,
                Math.Max(2, basis.Radius - 2), Math.Min((Math.Min(recipe.Width, recipe.Height) - 1) / 2, basis.Radius + 2));
            double dt = Math.Clamp(original.Dt * (1 + Signed(rng) * 0.125), basis.Dt * 0.5, basis.Dt * 2);

            var weights = new double[original.Weights.Count];
            double largest = 0;
            for (int i = 0; i < weights.Length; i++)
            {
                weights[i] = original.Weights[i];
                largest = Math.Max(largest, basis.Weights[i]);
            }
            if (weights.Length > 1)
            {
                int band = (int)(rng.NextU32() % (uint)weights.Length);
                weights[band] = Math.Clamp(weights[band] + Signed(rng) * 0.125 * largest, 0, 2 * largest);
                if (Array.TrueForAll(weights, v => v == 0)) weights[band] = original.Weights[band];
            }

            LeniaRule rule = LeniaRule.FromDt(radius, mu, sigma, dt, weights, basis.KernelId, basis.GrowthId);
            if (weights.Length > 1 && !rule.MatchesKernel(original))
            {
                // Very thin rings can miss every sample on a small discrete grid.
                try { RingKernel.Build(recipe.Width, recipe.Height, rule); }
                catch (ArgumentException)
                {
                    rule = LeniaRule.FromDt(original.Radius, mu, sigma, dt,
                        original.WeightText, basis.KernelId, basis.GrowthId);
                }
            }

            return rule;
        }

        private static int Edit(double[] field, LeniaSearchRecipe recipe, Pcg32 rng, double amplitude)
        {
            string family = recipe.Family;
            int n = recipe.CellCount;
            int offset = recipe.Channel * n;
            int count = 0;
            foreach (double value in field.AsSpan(offset, n)) if (value > 0) count++;
            uint draw = rng.NextU32();
            int index = (int)(draw % (uint)(count == 0 ? n : count));
            if (count != 0)
            {
                int rank = index;
                index = 0;
                while (field[offset + index] <= 0 || rank-- > 0) index++;
            }
            else if (recipe.Environment != null)
            {
                int open = recipe.Environment.OpenIndex(draw);
                if (open < 0)
                {
                    rng.NextU32();
                    return offset;
                }
                index = open;
            }
            index += offset;
            double old = field[index];
            field[index] = Math.Clamp(old + Signed(rng) * amplitude,
                family == "lenia-asymptotic" ? -1 : 0, family == "lenia-flow" ? Math.Max(1, old) : 1);
            return index;
        }

        private double[] InitialCells()
        {
            var cells = Recipe.Initial.ToArray();
            ApplyEdits(cells);
            return cells;
        }

        internal void PrepareTrial(double[] cells, uint? seed)
        {
            Recipe.Initial.CopyTo(cells);
            ApplyEdits(cells);
            if (seed.HasValue) Edit(cells, Recipe, Stream(seed.Value, Id, 4), 0.01);
        }

        private void ApplyEdits(double[] cells)
        {
            if (EditIndex < 0) return;
            // Apply oldest first so repeated edits of the same cell keep the newest value.
            var edits = new Stack<LeniaCandidate>();
            for (LeniaCandidate? p = this; p != null && p.EditIndex >= 0; p = p._parent) edits.Push(p);
            foreach (var p in edits) cells[p.EditIndex] = p.EditValue;
        }

        /// <summary>Start an independent, editable world with the exact field evaluated.</summary>
        public LeniaBase CreateWorld() => EditIndex < 0 ? Recipe.Open(Rule, Recipe.Initial) : Recipe.Open(Rule, InitialCells());

        /// <summary>Open an independently editable copy with all ancestor edits.</summary>
        public LeniaVolume CreateVolume() => OpenVolume(Rule);

        internal LeniaVolume OpenVolume(LeniaRule rule) =>
            Recipe.OpenVolume(rule, EditIndex < 0 ? Recipe.Initial : InitialCells());

        public LeniaVolume CreateValidationVolume(uint seed)
        {
            var field = new double[Recipe.Initial.Length];
            PrepareTrial(field, seed);
            return Recipe.OpenVolume(Rule, field);
        }

        /// <summary>Replay a held-out perturbation without modifying the archived start.</summary>
        public LeniaBase CreateValidationWorld(uint seed)
        {
            var field = new double[Recipe.Initial.Length];
            PrepareTrial(field, seed);
            return Recipe.Open(Rule, field);
        }
    }
}
