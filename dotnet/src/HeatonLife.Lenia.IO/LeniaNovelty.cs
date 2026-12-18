using System;
using System.Collections.Generic;
using System.Threading;

namespace HeatonLife.Lenia.IO
{
    /// <summary>Closest starting pattern from one source. See spec/lenia-discovery.md.</summary>
    public sealed class LeniaMatch
    {
        public string Id { get; }
        public string Label { get; }
        public double Distance { get; }
        public bool Exact { get; }
        public bool Near => Distance <= 0.02;

        internal LeniaMatch(string id, string label, double distance, bool exact)
        {
            Id = id;
            Label = label;
            Distance = distance;
            Exact = exact;
        }

        public override string ToString()
        {
            string kind = Exact ? "same start and rule" : Near ? "near duplicate" : "nearest";
            return FormattableString.Invariant($"{Label} · {kind} · distance {Distance:F6}");
        }
    }

    /// <summary>Compare cropped starting fields and dynamics, independently of search scores.</summary>
    public static class LeniaNovelty
    {
        private sealed class Crop
        {
            public readonly int Width, Height, Layers;
            public readonly double Peak;
            public readonly double[] Cells;

            public Crop(ReadOnlySpan<double> cells, int width, int height, bool volume = false, bool anchored = false)
            {
                int count = cells.Length / (width * height);
                int x0 = width, y0 = height, x1 = -1, y1 = -1;
                int z0 = volume ? count : 0, z1 = volume ? -1 : count - 1;
                for (int i = 0; i < cells.Length; i++)
                {
                    if (cells[i] == 0) continue;
                    int x = i % width, y = i / width % height;
                    int z = i / (width * height);
                    z0 = Math.Min(z0, z);
                    z1 = Math.Max(z1, z);
                    x0 = Math.Min(x0, x);
                    y0 = Math.Min(y0, y);
                    x1 = Math.Max(x1, x);
                    y1 = Math.Max(y1, y);
                    Peak = Math.Max(Peak, Math.Abs(cells[i]));
                }
                if (anchored)
                {
                    // Keep absolute positions relative to walls, rates and local strengths.
                    x0 = y0 = 0;
                    x1 = width - 1;
                    y1 = height - 1;
                }
                Width = Math.Max(0, x1 - x0 + 1);
                Height = Math.Max(0, y1 - y0 + 1);
                Layers = Math.Max(0, z1 - z0 + 1);
                Cells = new double[Width * Height * Layers];
                for (int c = 0; c < Layers; c++)
                    for (int y = 0; y < Height; y++)
                        cells.Slice(((c + z0) * height + y0 + y) * width + x0, Width)
                            .CopyTo(Cells.AsSpan((c * Height + y) * Width));
            }

            public double Distance(Crop other)
            {
                double scale = Math.Max(Peak, other.Peak);
                if (scale == 0) return 0;
                if (Peak == 0 || other.Peak == 0) return 1;
                double total = 0, common = 0;
                foreach (double v in Cells) total += Math.Abs(v / scale);
                foreach (double v in other.Cells) total += Math.Abs(v / scale);
                int width = Math.Min(Width, other.Width), height = Math.Min(Height, other.Height);
                int depth = Math.Min(Layers, other.Layers);
                int Offset(Crop a, int c, int y) => ((c + (a.Layers - depth) / 2) * a.Height + (a.Height - height) / 2 + y) * a.Width + (a.Width - width) / 2;
                for (int c = 0; c < depth; c++)
                    for (int y = 0; y < height; y++)
                    {
                        int a = Offset(this, c, y), b = Offset(other, c, y);
                        for (int x = 0; x < width; x++)
                        {
                            double left = Cells[a + x] / scale, right = other.Cells[b + x] / scale;
                            if ((left < 0) == (right < 0)) common += Math.Min(Math.Abs(left), Math.Abs(right));
                        }
                    }
                return Math.Max(0, 1 - 2 * common / total);
            }
        }

        private static double Delta(double x, double y) =>
            x == y ? 0 : Math.Min(1, Math.Abs(x - y) / Math.Max(Math.Abs(x), Math.Abs(y)));

        private static double RuleDistance(LeniaRule a, LeniaRule b)
        {
            if (a.Interactions.Count != b.Interactions.Count) return 1;
            double d = Math.Max(Delta(a.Radius, b.Radius), Delta(a.Dt, b.Dt));
            for (int i = 0; i < a.Interactions.Count; i++)
            {
                var x = a.Interactions[i];
                var y = b.Interactions[i];
                if (x.Source != y.Source || x.Destination != y.Destination || x.KernelId != y.KernelId ||
                    x.GrowthId != y.GrowthId || x.Weights.Count != y.Weights.Count) return 1;
                d = Math.Max(d, Delta(x.Mu, y.Mu));
                d = Math.Max(d, Delta(x.Sigma, y.Sigma));
                d = Math.Max(d, Delta(x.Strength, y.Strength));
                d = Math.Max(d, Delta(x.RadiusScale, y.RadiusScale));
                for (int k = 0; k < x.Weights.Count; k++) d = Math.Max(d, Delta(x.Weights[k], y.Weights[k]));
            }
            return d;
        }

        /// <summary>Closest selection score within 0.001 in this search. Lower IDs win ties.</summary>
        public static LeniaResult? NearTie(LeniaResult result, LeniaSearch archive)
        {
            if (result == null) throw new ArgumentNullException(nameof(result));
            if (archive == null) throw new ArgumentNullException(nameof(archive));
            if (!ReferenceEquals(result.Candidate.Recipe, archive.Recipe))
                throw new ArgumentException("Compare selection scores within one search.", nameof(result));
            LeniaResult? closest = null;
            double distance = 0.001, score = result.Score;
            foreach (var other in archive.Results)
            {
                if (other.Id == result.Id) continue;
                double delta = Math.Abs(other.Score - score);
                if (delta < distance || (closest == null && delta == distance))
                {
                    closest = other;
                    distance = delta;
                }
            }
            return closest;
        }

        /// <summary>Match against the Classic catalog and optionally this or another archive.
        /// An exact match has identical cropped starting cells and rule, regardless of board size.</summary>
        public static IReadOnlyList<LeniaMatch> Find(LeniaResult result, LeniaSearch? archive = null,
            CancellationToken cancellationToken = default)
        {
            if (result == null) throw new ArgumentNullException(nameof(result));
            cancellationToken.ThrowIfCancellationRequested();
            var matches = new List<LeniaMatch>();
            var recipe = result.Candidate.Recipe;
            var world = recipe.IsVolume ? null : result.CreateWorld();
            var target = new Crop(world == null ? result.CreateVolume().State : world.State,
                recipe.Width, recipe.Height, recipe.IsVolume, recipe.IsExtendedFlow);
            LeniaMatch? best = null;

            void Consider(string id, string label, LeniaRule rule, Crop field)
            {
                double d = RuleDistance(result.Rule, rule);
                if (best != null && d * .5 > best.Distance + 1e-12) return;
                bool exact = d == 0 && target.Width == field.Width && target.Height == field.Height && target.Layers == field.Layers &&
                    target.Cells.AsSpan().SequenceEqual(field.Cells);
                double distance = exact ? 0 : .5 * (target.Distance(field) + d);
                if (best == null || (!best.Exact && (exact || distance < best.Distance - 1e-12)))
                    best = new LeniaMatch(id, label, distance, exact);
            }

            if (recipe.IsVolume)
            {
                foreach (var entry in LeniaVolumeCatalog.BuiltIn)
                {
                    cancellationToken.ThrowIfCancellationRequested();
                    string name = entry.Name.Length == 0 ? entry.Code : entry.Name;
                    Consider(entry.Id, $"{name} ({entry.Id})", entry.Rule,
                        new Crop(entry.DecodedCells(), entry.Width, entry.Height, true));
                }
                if (best != null) matches.Add(best);
            }
            if (recipe.Family == "lenia-classic" && result.Rule.Channels == 1)
            {
                foreach (var entry in LeniaCatalog.BuiltIn)
                {
                    cancellationToken.ThrowIfCancellationRequested();
                    string name = entry.Name.Length == 0 ? entry.Code : entry.Name;
                    Consider(entry.Id, $"{name} ({entry.Id})", entry.Rule,
                        new Crop(entry.DecodedCells(), entry.Width, entry.Height));
                }
                if (best != null) matches.Add(best);
            }
            if (archive != null && archive.Recipe.Family == recipe.Family &&
                archive.Recipe.Rule.Channels == result.Rule.Channels && archive.Recipe.Theta == recipe.Theta)
            {
                best = null;
                var source = archive.Recipe;
                if (recipe.IsExtendedFlow != source.IsExtendedFlow) return matches;
                if (recipe.IsExtendedFlow && !ReferenceEquals(recipe, source) &&
                    !((FlowLenia)recipe.CreateWorld()).SameEnvironment((FlowLenia)source.CreateWorld())) return matches;
                var control = new Crop(source.Initial, source.Width, source.Height, recipe.IsVolume, recipe.IsExtendedFlow);
                foreach (var item in archive.Results)
                {
                    cancellationToken.ThrowIfCancellationRequested();
                    if (ReferenceEquals(item, result)) continue;
                    var field = item.Candidate.EditIndex < 0 ? control :
                        new Crop(recipe.IsVolume ? item.CreateVolume().State : item.CreateWorld().State,
                            source.Width, source.Height, recipe.IsVolume, recipe.IsExtendedFlow);
                    Consider($"candidate-{item.Id}", $"Candidate #{item.Id}", item.Rule, field);
                }
                if (best != null) matches.Add(best);
            }
            return matches;
        }
    }
}
