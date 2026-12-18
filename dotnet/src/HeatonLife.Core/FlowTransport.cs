using System;

namespace HeatonLife
{
    /// <summary>Transport parameters for one Flow torus (spec/lenia-flow.md).</summary>
    public sealed class FlowTransport
    {
        internal static readonly FlowTransport Default = new FlowTransport();
        public string Profile { get; }
        public string Boundary { get; }
        public double Diffusion { get; }
        public double HalfWidth { get; }
        public double Cap { get; }
        public string Mixing { get; }
        public bool Embedded => Mixing != "none";

        public FlowTransport(string profile = "central", string boundary = "torus", double diffusion = 1,
            double halfWidth = 0.5, double cap = 0.9, string mixing = "none")
        {
            if (profile != "central" && profile != "plantec") throw new ArgumentException("Unknown Flow profile.", nameof(profile));
            if (boundary != "torus" && boundary != "wall") throw new ArgumentException("Unknown Flow boundary.", nameof(boundary));
            if (mixing != "none" && mixing != "average" && mixing != "softmax") throw new ArgumentException("Unknown Flow mixing.", nameof(mixing));
            if (!(diffusion >= 0 && diffusion <= 10)) throw new ArgumentOutOfRangeException(nameof(diffusion));
            if (!(halfWidth >= 0.25 && halfWidth <= 1)) throw new ArgumentOutOfRangeException(nameof(halfWidth));
            if (!(cap > 0 && cap <= 8)) throw new ArgumentOutOfRangeException(nameof(cap));
            Profile = profile;
            Boundary = boundary;
            Diffusion = diffusion;
            HalfWidth = halfWidth;
            Cap = cap;
            Mixing = mixing;
        }

        internal FlowTransport WithDiffusion(double diffusion) =>
            new FlowTransport(Profile, Boundary, diffusion, HalfWidth, Cap, Mixing);

        public long EstimateBytes(int width, int height, LeniaRule rule)
        {
            if (width < 1 || height < 1 || rule == null) throw new ArgumentException("Expected positive dimensions and a rule.");
            int planes = (Embedded ? 5 : 2) * rule.Interactions.Count + 16 * rule.Channels + 20;
            return checked((long)width * height * sizeof(double) * planes);
        }

        internal void Validate(int width, int height, LeniaRule rule)
        {
            if (rule.GrowthId != 2 || rule.Interactions.Count > 16 || rule.Channels > 4)
                throw new ArgumentException("Flow supports Gaussian growth, up to four channels and sixteen interactions.");
            if (Profile == "plantec")
                for (int i = 0; i < rule.Interactions.Count; i++)
                    if (rule.Interactions[i].Weights.Count != 3)
                        throw new ArgumentException("A Plantec kernel needs three band weights.");
            if (2 * (Cap + HalfWidth) >= Math.Min(width, height))
                throw new ArgumentException("The Flow footprint can wrap onto itself.");
            if (EstimateBytes(width, height, rule) > LeniaRule.MaxBytes)
                throw new ArgumentException("The estimated Flow workspace exceeds 1 GiB.");
        }

        internal static void FillKernel(int width, int height, int radius, LeniaInteraction edge, double[] kernel)
        {
            double total = 0;
            for (int y = 0; y < height; y++)
            {
                double dy = Math.Min(y, height - y);
                for (int x = 0; x < width; x++)
                {
                    double dx = Math.Min(x, width - x);
                    double d = Math.Sqrt(dx * dx + dy * dy) / (radius * edge.RadiusScale);
                    double radial = 0;
                    for (int b = 0; b < 3; b++)
                    {
                        double delta = d - 0.25 * (b + 1);
                        radial += edge.Weights[b] * Math.Exp(-delta * delta / 0.04);
                    }
                    double value = (Math.Tanh((1 - d) * 5) + 1) * 0.5 * radial;
                    kernel[y * width + x] = value;
                    total += value;
                }
            }
            if (!(total > 0) || !double.IsFinite(total)) throw new ArgumentException("Degenerate Flow kernel.");
            for (int i = 0; i < kernel.Length; i++) kernel[i] /= total;
        }
    }

    /// <summary>One external change after transport from generation g to g+1, before resource changes.</summary>
    public sealed class FlowEvent
    {
        public int Generation { get; }
        public string Kind { get; }
        public int X { get; }
        public int Y { get; }
        public double Amount { get; }
        public uint Seed { get; }
        public int Channel { get; }

        public FlowEvent(int generation, string kind, int x, int y, double amount, uint seed = 0, int channel = 0)
        {
            if (generation < 0) throw new ArgumentOutOfRangeException(nameof(generation));
            if (kind != "inject" && kind != "drain" && kind != "noise") throw new ArgumentException("Unknown Flow event.", nameof(kind));
            if (x < 0 || y < 0 || (kind == "noise" && (x != 0 || y != 0)))
                throw new ArgumentException("Expected nonnegative coordinates and (0,0) for noise.");
            if (!double.IsFinite(amount) || amount < 0) throw new ArgumentOutOfRangeException(nameof(amount));
            if (channel < 0 || channel >= 4) throw new ArgumentOutOfRangeException(nameof(channel));
            Generation = generation;
            Kind = kind;
            X = x;
            Y = y;
            Amount = amount;
            Seed = seed;
            Channel = channel;
        }
    }
}
