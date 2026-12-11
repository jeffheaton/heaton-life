using System;
using System.Collections.Generic;
using System.IO;

namespace HeatonLife.Planet
{
    /// <summary>A committed ecological transition. Keys are canonical inherited tuples, ages are Myr.</summary>
    public readonly struct Phase2aEvent
    {
        public readonly double AgeMyr, Amount;
        public readonly int Cell, Species, Parent;
        public readonly string Kind;
        internal Phase2aEvent(double age, string kind, int cell, int species, int parent, double amount)
        {
            AgeMyr = age; Kind = kind; Cell = cell; Species = species; Parent = parent; Amount = amount;
        }
    }

    /// <summary>CT2 ecology from a bare opening, with all civilizational channels disabled.</summary>
    public sealed partial class Phase2aEngine
    {
        private const string MembraneRule = Phase2aLaws.Prefix + "|MI1";
        private const string EqualSpeciesRule = MembraneRule + "|ES1";
        private const string TissueMembraneRule = Phase2aLaws.Prefix + "|MI2|ES1";
        private const string BalancedRule = TissueMembraneRule + "|CF2";
        private const string TissueOriginRule = BalancedRule + "|TO1";
        private const string PreySizeRule = TissueOriginRule + "|PS1";
        public const string Rule = PreySizeRule + "|WB1";
        public string RuleIdentity { get; }
        public bool UsesWorldwideExtinction { get; }
        private const double Tolerance = 1e-5, Floor = 1e-10, TimeTolerance = 1e-12;
        private readonly Phase2aLaws laws;
        private readonly PlanetConfig config;
        private readonly bool retainEvents;
        private double[] speciesBudWeights = Array.Empty<double>();
        private readonly int count;
        private readonly double opening, maxStep, shockRate;
        private readonly double[] physicalBoundaries;
        private readonly List<Phase2aEvent> journal = new List<Phase2aEvent>();
        private readonly Pcg32[] rng = new Pcg32[4];
        private readonly double[] waits = new double[4], spent = new double[4], hazard = new double[4];
        private readonly double[] first = { -1, -1, -1, -1, -1 };
        private Phase2aState anchor, full = null!, mid = null!, end = null!, display = null!;
        private Phase2aFlux whole = null!, left = null!, right = null!, last = null!, view = null!;
        private Phase2aFlux guardLeft = null!, guardMiddle = null!;
        private double time, nominal, pendingLength, pendingNominal;
        private int physicalIndex;
        private bool cachedEndpoint;
        private int pendingLimiter;
        public long[] AcceptedLimiter { get; } = new long[9];
        public long[] StepSizeBins { get; } = new long[15];
        // Overdraw, boundary, clock, oxygen, carbon, free nutrient, debris, stored chemical energy, and biomass.
        public long[] RetryReasons { get; } = new long[9];
        public Phase2aEcology Ecology { get; }
        public Phase2aState Current { get; private set; }
        public Phase2aFlux CurrentFlux { get; private set; }
        public double AgeMyr { get; private set; }
        public long Steps { get; private set; }
        public long Rejected { get; private set; }
        public long BudAttempts { get; private set; }
        public long Origins { get; private set; }
        public long SuccessfulBuds { get; private set; }
        public long Shocks { get; private set; }
        public double MaxMaterialDrift { get; private set; }
        public double MinStock { get; private set; }
        public double MaxRedoxError { get; private set; }
        public double MaxEnergyError { get; private set; }
        public IReadOnlyList<Phase2aEvent> Journal => journal;
        public event Action<Phase2aEvent>? Transition;
        public double[] FirstMyr => (double[])first.Clone();
        public double[] Exposures => (double[])spent.Clone();
        public double[] BudAxisExposure
        {
            get { var result = new double[10]; Array.Fill(result, spent[1] / 10); return result; }
        }

        /// <summary>Any requested-age subdivision has the same committed anchors and PCG states.</summary>
        public Phase2aEngine(PlanetConfig config, Phase2aLaws laws, bool retainEvents = true, bool halfResolution = false)
            : this(config, laws, retainEvents, halfResolution, Rule) { }

        private Phase2aEngine(PlanetConfig config, Phase2aLaws laws, bool retainEvents, bool halfResolution, string rule)
        {
            RuleIdentity = rule;
            UsesWorldwideExtinction = rule == Rule;
            if (config == null || laws == null) throw new ArgumentNullException();
            this.config = config.Clone();
            this.laws = laws = laws.Snapshot();
            Physics.Validate(this.config);
            if (this.config.opening?.species != null || this.config.opening?.producer_biomass != null || this.config.opening?.consumer_biomass != null ||
                this.config.opening?.settlement_density != null)
                throw new ArgumentException("Phase 2a accepts bare geography, without legacy biological openings.");
            var membrane = rule == Phase2aLaws.Prefix ? Phase2aMembranePolicy.Neutral :
                rule == MembraneRule || rule == EqualSpeciesRule ? Phase2aMembranePolicy.Compartmented : Phase2aMembranePolicy.Inherited;
            bool sizeLimitedPredation = UsesWorldwideExtinction || rule == PreySizeRule;
            var cellForm = sizeLimitedPredation || rule == TissueOriginRule ? Phase2aCellFormPolicy.TissueWithoutVeto :
                rule == BalancedRule ? Phase2aCellFormPolicy.Balanced : Phase2aCellFormPolicy.EqualForms;
            Ecology = new Phase2aEcology(this.config, laws, membrane, cellForm, sizeLimitedPredation);
            this.retainEvents = retainEvents;
            count = config.bands * config.sectors;
            opening = (config.opening?.age_years ?? 0) / 1e6;
            time = AgeMyr = opening;
            maxStep = halfResolution ? .5 : 1;
            nominal = maxStep;
            shockRate = laws.Lx * (1 + config.geological_activity);
            var boundaries = new List<double>();
            foreach (var ev in Physics.MoonEvents(config))
                if (ev.year / 1e6 > opening) boundaries.Add(ev.year / 1e6);
            physicalBoundaries = boundaries.ToArray();
            anchor = new Phase2aState(count, Array.Empty<int>());
            Array.Fill(anchor.D, laws.K);
            for (int j = 0; j < rng.Length; j++)
            {
                rng[j] = new Pcg32((ulong)config.seed, (ulong)(31 + j));
                waits[j] = -DetMath.Log(rng[j].Uniform());
            }
            AllocateWork();
            Current = display; CurrentFlux = view;
            ShowAnchor();
            InitializeIce(view);
        }

        private void AllocateWork()
        {
            cachedEndpoint = false;
            int[] keys = anchor.Keys;
            speciesBudWeights = new double[keys.Length];
            full = new Phase2aState(count, keys); mid = new Phase2aState(count, keys);
            end = new Phase2aState(count, keys); display = new Phase2aState(count, keys);
            whole = new Phase2aFlux(count, keys.Length); left = new Phase2aFlux(count, keys.Length);
            right = new Phase2aFlux(count, keys.Length); last = new Phase2aFlux(count, keys.Length);
            view = new Phase2aFlux(count, keys.Length);
            guardLeft = Ecology.TimeInvariantForcing ? whole : new Phase2aFlux(count, keys.Length);
            guardMiddle = Ecology.TimeInvariantForcing ? right : new Phase2aFlux(count, keys.Length);
        }

        private static void Blend(double[] target, double[] a, double[] b, double fraction)
        {
            if (fraction == 0) { Array.Copy(a, target, a.Length); return; }
            for (int i = 0; i < a.Length; i++) target[i] = a[i] + (b[i] - a[i]) * fraction;
        }

        private void Project(Phase2aState a, Phase2aState b, double fraction, double at)
        {
            Blend(display.D, a.D, b.D, fraction);
            Blend(display.Y, a.Y, b.Y, fraction);
            Blend(display.Jbuf, a.Jbuf, b.Jbuf, fraction);
            Blend(display.B, a.B, b.B, fraction);
            display.O = a.O + (b.O - a.O) * fraction;
            display.C = a.C + (b.C - a.C) * fraction;
            Ecology.Evaluate(display, at, view);
            Current = display; CurrentFlux = view; AgeMyr = at;
        }

        private void ShowAnchor() => Project(anchor, anchor, 0, time);

        public void AdvanceTo(double ageMyr)
        {
            if (!(ageMyr >= AgeMyr && ageMyr <= 10000)) throw new ArgumentOutOfRangeException(nameof(ageMyr));
            while (time < ageMyr)
            {
                if (pendingLength == 0) Prepare();
                double next = time + pendingLength;
                if (next <= ageMyr)
                {
                    Commit(next);
                    continue;
                }
                double position = (ageMyr - time) / pendingLength;
                if (position <= .5) Project(anchor, mid, 2 * position, ageMyr);
                else Project(mid, end, 2 * position - 1, ageMyr);
                return;
            }
            ShowAnchor();
        }

        private bool Euler(Phase2aState from, Phase2aState to, Phase2aFlux rates, double start, double h, bool evaluate = true)
        {
            if (evaluate) Ecology.Evaluate(from, start + .5 * h, rates);
            double cap = 2 * laws.Viable;
            for (int i = 0; i < count; i++)
            {
                if (h * rates.NutrientOut[i] > from.D[i] || h * rates.DebrisOut[i] > from.Y[i]) return false;
                to.D[i] = from.D[i] + h * rates.D[i];
                to.Y[i] = from.Y[i] + h * rates.Y[i];
                to.Jbuf[i] = Math.Max(0, Math.Min(cap, from.Jbuf[i] + h * rates.Jbuf[i]));
                if (!(to.D[i] >= 0 && to.Y[i] >= 0 && to.Jbuf[i] >= 0)) return false;
            }
            for (int k = 0; k < from.B.Length; k++)
            {
                if (h * rates.BodyOut[k] > from.B[k]) return false;
                to.B[k] = from.B[k] + h * rates.B[k];
                if (!(to.B[k] >= 0)) return false;
            }
            to.O = from.O + h * rates.O;
            to.C = Math.Max(1, Math.Min(1e6, (from.C + h * rates.CarbonSource) /
                                                   (1 + h * rates.CarbonSink / from.C)));
            return to.O >= 0 && double.IsFinite(to.C);
        }

        private static double Ratio(double a, double b, double scale)
            => Math.Abs(a - b) / (Tolerance * Math.Max(Math.Abs(a), Math.Abs(b)) + Floor * scale);

        private static double ArrayError(double[] a, double[] b, double scale, double maximum)
        {
            for (int i = 0; i < a.Length; i++)
            {
                maximum = Math.Max(maximum, Ratio(a[i], b[i], scale));
                if (maximum > 1) return maximum;
            }
            return maximum;
        }

        private enum Surface { None, Charge, Nutrient, Oxygen, Biomass, Surplus, Temperature, WorldBiomass }

        private readonly struct Crossing
        {
            public readonly Surface Field;
            public readonly int Index;
            public readonly double Threshold;
            public Crossing(Surface field, int index, double threshold)
            { Field = field; Index = index; Threshold = threshold; }
            public double Read(Phase2aState state, Phase2aFlux flux)
            {
                switch (Field)
                {
                    case Surface.Charge: return state.Jbuf[Index];
                    case Surface.Nutrient: return state.D[Index];
                    case Surface.Oxygen: return state.O;
                    case Surface.Biomass: return state.B[Index];
                    case Surface.WorldBiomass: return state.TotalBiomass(Index);
                    case Surface.Surplus: return flux.Z[Index];
                    case Surface.Temperature: return flux.Climate.temperature_k[Index];
                    default: throw new InvalidOperationException("Missing crossing.");
                }
            }
        }

        private static void EarlierCross(double a, double b, double threshold, double length, Surface field, int i,
                                         ref double earliest, ref Crossing crossing)
        {
            if (a == b) return;
            if ((a < threshold && b >= threshold) || (a > threshold && b <= threshold) ||
                (field == Surface.WorldBiomass && a == threshold && b < threshold))
            {
                double at = length * ((threshold - a) / (b - a));
                if (at < earliest) { earliest = at; crossing = new Crossing(field, i, threshold); }
            }
        }

        private double Guard(Phase2aState state, Phase2aState finish, Phase2aFlux rates, Phase2aFlux after,
                             double h, ref Crossing crossing)
        {
            double b = laws.Viable, firstCross = double.PositiveInfinity;
            for (int i = 0; i < count; i++)
            {
                if (state.Jbuf[i] < 2 * b && rates.Jbuf[i] > 0)
                {
                    double fills = (2 * b - state.Jbuf[i]) / rates.Jbuf[i];
                    if (fills <= h && fills < firstCross)
                    { firstCross = fills; crossing = new Crossing(Surface.Charge, i, 2 * b); }
                }
                if (rates.Climate.wet[i] > 0 != (after.Climate.wet[i] > 0))
                {
                    double a = rates.Climate.temperature_k[i], z = after.Climate.temperature_k[i];
                    EarlierCross(a, z, 267, h, Surface.Temperature, i, ref firstCross, ref crossing);
                    EarlierCross(a, z, 379, h, Surface.Temperature, i, ref firstCross, ref crossing);
                }
                EarlierCross(state.D[i], finish.D[i], 2 * b, h, Surface.Nutrient, i, ref firstCross, ref crossing);
            }
            EarlierCross(state.O, finish.O, laws.K, h, Surface.Oxygen, -1, ref firstCross, ref crossing);
            for (int i = 0; i < state.B.Length; i++)
            {
                EarlierCross(state.B[i], finish.B[i], b, h, Surface.Biomass, i, ref firstCross, ref crossing);
                EarlierCross(state.B[i], finish.B[i], 2 * b, h, Surface.Biomass, i, ref firstCross, ref crossing);
                if (state.B[i] >= b)
                    EarlierCross(rates.Z[i], after.Z[i], 0, h, Surface.Surplus, i, ref firstCross, ref crossing);
            }
            if (UsesWorldwideExtinction)
                for (int s = 0; s < state.Keys.Length; s++)
                    EarlierCross(state.TotalBiomass(s), finish.TotalBiomass(s), b, h, Surface.WorldBiomass, s, ref firstCross, ref crossing);
            return firstCross;
        }

        private bool SideChanged(Phase2aState a, Phase2aState b, Phase2aFlux fa, Phase2aFlux fb)
        {
            static bool Changed(double a, double b, double threshold) => (a >= threshold) != (b >= threshold);
            double v = laws.Viable;
            if (Changed(a.O, b.O, laws.K)) return true;
            for (int i = 0; i < count; i++)
                if (Changed(a.Jbuf[i], b.Jbuf[i], 2 * v) || Changed(a.D[i], b.D[i], 2 * v) ||
                    (fa.Climate.wet[i] > 0) != (fb.Climate.wet[i] > 0)) return true;
            for (int i = 0; i < a.B.Length; i++)
                if (Changed(a.B[i], b.B[i], v) || Changed(a.B[i], b.B[i], 2 * v) ||
                    (a.B[i] >= v && Changed(fa.Z[i], fb.Z[i], 0))) return true;
            if (UsesWorldwideExtinction)
                for (int s = 0; s < a.Keys.Length; s++)
                    if (Changed(a.TotalBiomass(s), b.TotalBiomass(s), v)) return true;
            return false;
        }

        private double ChannelRate(int channel, Phase2aFlux f)
            => channel == 0 ? f.OriginRate : channel == 1 ? f.BudRate : channel == 3 ? shockRate : 0;

        private void Prepare()
        {
            while (physicalIndex < physicalBoundaries.Length && physicalBoundaries[physicalIndex] <= time) physicalIndex++;
            double ceiling = Math.Min(10000 - time, nominal);
            if (physicalIndex < physicalBoundaries.Length) ceiling = Math.Min(ceiling, physicalBoundaries[physicalIndex] - time);
            double h = ceiling;
            bool truncated = false, bisect = false;
            double lower = 0, upper = 0;
            Crossing witness = default;
            double precision = Math.Max(TimeTolerance,
                BitConverter.Int64BitsToDouble(BitConverter.DoubleToInt64Bits(time) + 1) - time);
            if (Ecology.TimeInvariantForcing)
            {
                if (cachedEndpoint) { var old = whole; whole = last; last = old; }
                else Ecology.Evaluate(anchor, time, whole);
                left = whole;
            }
            for (; ; )
            {
                if (time + h <= time) throw new ArithmeticException("Phase 2a time cannot advance.");
                if (!Euler(anchor, full, whole, time, h, !Ecology.TimeInvariantForcing) || !Euler(anchor, mid, left, time, h * .5, !Ecology.TimeInvariantForcing) ||
                    !Euler(mid, end, right, time + h * .5, h * .5))
                {
                    Rejected++; RetryReasons[0]++; h *= .5; truncated = bisect = false; upper = 0; continue;
                }
                // The accepted path is two half steps. Locate discrete changes before
                // comparing errors on a path that would mix incompatible regimes.
                bool evaluatedEnd = false;
                void EnsureEnd()
                {
                    if (!evaluatedEnd)
                    {
                        Ecology.Evaluate(end, time + h, last);
                        evaluatedEnd = true;
                    }
                }
                if (Ecology.TimeInvariantForcing) { guardLeft = left; guardMiddle = right; }
                else
                {
                    Ecology.Evaluate(anchor, time, guardLeft);
                    Ecology.Evaluate(mid, time + .5 * h, guardMiddle);
                }
                Crossing target = default;
                double limit = Guard(anchor, mid, guardLeft, guardMiddle, h * .5, ref target);
                if (double.IsPositiveInfinity(limit))
                {
                    EnsureEnd();
                    limit = h * .5 + Guard(mid, end, guardMiddle, last, h * .5, ref target);
                }
                bool clockArrives = false;
                double err = 0;
                for (int j = 0; j < 4; j++)
                {
                    double rl = ChannelRate(j, left), rr = ChannelRate(j, right);
                    double leftExposure = h * .5 * rl;
                    hazard[j] = leftExposure + h * .5 * rr;
                    if (hazard[j] >= waits[j])
                    {
                        double at = waits[j] <= leftExposure ? waits[j] / rl : h * .5 + (waits[j] - leftExposure) / rr;
                        clockArrives = true;
                        if (at < limit) { limit = at; target = default; }
                    }
                    err = Math.Max(err, Ratio(h * ChannelRate(j, whole), hazard[j], 1));
                }
                if (bisect)
                {
                    EnsureEnd();
                    // Check every competing physical switch and firing on the actual binary64 path.
                    bool crossed = clockArrives || SideChanged(anchor, mid, guardLeft, guardMiddle) ||
                                   SideChanged(mid, end, guardMiddle, last);
                    if (crossed) upper = h; else lower = h;
                    if (!crossed || upper - lower > precision)
                    {
                        h = upper - lower <= precision ? upper : lower + .5 * (upper - lower);
                        Rejected++; RetryReasons[1]++; continue;
                    }
                }
                else if (limit + 2 * TimeTolerance < h)
                {
                    if (target.Field != Surface.None)
                    {
                        double t = target.Threshold;
                        bool startSide = target.Read(anchor, guardLeft) >= t;
                        bool crossed = (target.Read(mid, guardMiddle) >= t) != startSide;
                        if (!crossed)
                        {
                            EnsureEnd();
                            crossed = (target.Read(end, last) >= t) != startSide;
                        }
                        if (crossed) { upper = h; witness = target; }
                    }
                    h = Math.Min(h, Math.Max(TimeTolerance, limit + TimeTolerance));
                    truncated = true; RetryReasons[1]++; Rejected++; continue;
                }
                else if (truncated && upper > h)
                {
                    EnsureEnd();
                    double a = witness.Read(anchor, guardLeft);
                    if (witness.Read(mid, guardMiddle) == a && witness.Read(end, last) == a &&
                        !clockArrives && !SideChanged(anchor, mid, guardLeft, guardMiddle) &&
                        !SideChanged(mid, end, guardMiddle, last))
                    {
                        // Both shorter half increments rounded back to the starting stock. The
                        // longer trial actually crossed. Locate its first representable post-side
                        // endpoint, instead of repeatedly committing an unchanged guarded stock.
                        lower = h; bisect = true;
                        h = upper - lower <= precision ? upper : lower + .5 * (upper - lower);
                        Rejected++; RetryReasons[1]++; continue;
                    }
                }
                int reason = 2;
                double previous = err;
                if (err <= 1) { err = Math.Max(err, Ratio(full.O, end.O, laws.K)); if (err > previous) reason = 3; previous = err; }
                if (err <= 1) { err = Math.Max(err, Ratio(full.C, end.C, 280)); if (err > previous) reason = 4; previous = err; }
                if (err <= 1) { err = ArrayError(full.D, end.D, laws.K, err); if (err > previous) reason = 5; previous = err; }
                if (err <= 1) { err = ArrayError(full.Y, end.Y, laws.K, err); if (err > previous) reason = 6; previous = err; }
                if (err <= 1) { err = ArrayError(full.Jbuf, end.Jbuf, laws.K, err); if (err > previous) reason = 7; previous = err; }
                if (err <= 1) { err = ArrayError(full.B, end.B, laws.K, err); if (err > previous) reason = 8; }
                pendingLimiter = reason;
                if (err > 1 && h > 2 * TimeTolerance)
                { Rejected++; RetryReasons[reason]++; h *= .5; truncated = bisect = false; upper = 0; continue; }
                if (double.IsNaN(err)) throw new ArithmeticException("Non-finite Phase 2a trial.");
                EnsureEnd();
                pendingLength = h;
                // A threshold cut never permanently replaces the clock's nominal step.
                pendingNominal = truncated ? nominal : Math.Min(maxStep, h * (err < .25 ? 2 : 1));
                return;
            }
        }

        private void Record(string kind, int cell = -1, int species = -1, int parent = -1, double amount = 0)
            => RecordAt(time, kind, cell, species, parent, amount);

        private void RecordAt(double age, string kind, int cell = -1, int species = -1, int parent = -1, double amount = 0)
        {
            bool ancestry = kind == "origin" || kind == "bud" || kind == "extinction" ||
                            kind == "group-first" || kind == "group-loss" || kind == "group-return";
            if (!retainEvents && !ancestry && Transition == null) return;
            var e = new Phase2aEvent(age, kind, cell, species, parent, amount);
            if (retainEvents || ancestry) journal.Add(e);
            Transition?.Invoke(e);
        }

        private void Commit(double next)
        {
            var before = anchor;
            double h = pendingLength;
            ObserveIceSegment(time, .5 * h, anchor.C, mid.C, guardLeft, guardMiddle);
            ObserveIceSegment(time + .5 * h, .5 * h, mid.C, end.C, guardMiddle, last);
            time = next;
            nominal = pendingNominal;
            pendingLength = 0;
            for (int j = 0; j < waits.Length; j++)
            {
                waits[j] -= hazard[j];
                spent[j] += hazard[j];
            }
            double physicalTolerance = Math.Max(TimeTolerance, time * 2.220446049250313e-16);
            while (physicalIndex < physicalBoundaries.Length && physicalBoundaries[physicalIndex] <= time)
            {
                Record("moon-change");
                physicalIndex++;
            }
            AccumulateShortages(left, right, h);
            anchor = end;
            end = before;
            Steps++;
            double boundChange = 0;
            for (int i = 0; i < count; i++) boundChange += anchor.Y[i] - before.Y[i];
            for (int i = 0; i < anchor.B.Length; i++) boundChange += anchor.B[i] - before.B[i];
            MaxEnergyError = Math.Max(MaxEnergyError, Math.Abs(boundChange - .5 * h * (left.BoundEnergyNet + right.BoundEnergyNet)) / count);
            MaxRedoxError = Math.Max(MaxRedoxError, Math.Abs(anchor.O - before.O - .5 * h * (left.RedoxNet + right.RedoxNet)));
            if (MaxRedoxError > Floor * laws.K || MaxEnergyError > Floor * laws.K)
                throw new ArithmeticException("Phase 2a energy or redox budget failed.");
            for (int i = 0; i < count; i++)
                for (int s = 0; s < anchor.Keys.Length; s++)
                {
                    int k = s * count + i;
                    bool old = before.B[k] >= laws.Viable, now = anchor.B[k] >= laws.Viable;
                    if (old != now) Record(now ? "local-entry" : "local-loss", i, anchor.Keys[s], -1, anchor.B[k]);
                }
            if ((anchor.O >= laws.K) != (before.O >= laws.K))
                Record(anchor.O >= laws.K ? "oxidant-rise" : "oxidant-fall", amount: anchor.O);
            MarkFirst(last);
            Cull();
            for (int j = 0; j < 4; j++)
                if (hazard[j] > 0 && waits[j] <= physicalTolerance * (hazard[j] / h))
                {
                    Ecology.Evaluate(anchor, time, last);
                    Fire(j);
                    waits[j] = -DetMath.Log(rng[j].Uniform());
                    Cull();
                    Ecology.Evaluate(anchor, time, last);
                    MarkFirst(last);
                }
            // If pruning changed the sparse layout, refresh the endpoint before reusing it.
            if (!ReferenceEquals(before.Keys, anchor.Keys)) Ecology.Evaluate(anchor, time, last);
            ObserveFood(last);
            cachedEndpoint = Ecology.TimeInvariantForcing;
            AcceptedLimiter[pendingLimiter]++;
            StepSizeBins[Math.Min(14, Math.Max(0, (int)Math.Ceiling(-DetMath.Log10(h))))]++;
            Audit();
        }

        private void MarkFirst(Phase2aFlux rates)
        {
            if (first[2] < 0 && anchor.O >= laws.K) first[2] = time;
            if (first[1] >= 0 && first[3] >= 0 && first[4] >= 0) return;
            for (int s = 0; s < anchor.Keys.Length; s++)
            {
                var trait = Phase2aTrait.Decode(anchor.Keys[s]);
                for (int i = 0; i < count; i++)
                {
                    int k = s * count + i;
                    if (anchor.B[k] < laws.Viable) continue;
                    if (first[1] < 0 && trait.Energy == 1 && !trait.Host && rates.Intake[k] > 0) first[1] = time;
                    if (first[3] < 0 && trait.Cell == 2) first[3] = time;
                    if (first[4] < 0 && trait.Cell == 3) first[4] = time;
                }
            }
        }

        private void Audit()
        {
            double total = 0;
            void Sum(double[] values)
            {
                for (int i = 0; i < values.Length; i++)
                {
                    double v = values[i];
                    if (!(v >= 0 && !double.IsInfinity(v))) throw new ArithmeticException("Invalid ecological stock.");
                    MinStock = Math.Min(MinStock, v);
                    total += v;
                }
            }
            Sum(anchor.D); Sum(anchor.Y); Sum(anchor.B);
            double drift = Math.Abs(total / count - laws.K);
            MaxMaterialDrift = Math.Max(MaxMaterialDrift, drift);
            if (drift > 1e-9 * laws.K) throw new ArithmeticException("Phase 2a material budget failed.");
        }

        private void Resize(int[] keys)
        {
            var next = new Phase2aState(count, keys) { O = anchor.O, C = anchor.C };
            Array.Copy(anchor.D, next.D, count); Array.Copy(anchor.Y, next.Y, count);
            Array.Copy(anchor.Jbuf, next.Jbuf, count);
            for (int s = 0; s < anchor.Keys.Length; s++)
            {
                int dest = Array.BinarySearch(keys, anchor.Keys[s], Phase2aTrait.SpeciesOrder);
                if (dest >= 0) Array.Copy(anchor.B, s * count, next.B, dest * count, count);
            }
            UpdateGroupCounts(keys);
            anchor = next;
            AllocateWork();
        }

        private void CreditSpecies(int key, int cell, double amount)
        {
            int s = Array.BinarySearch(anchor.Keys, key, Phase2aTrait.SpeciesOrder);
            if (s < 0)
            {
                s = ~s;
                var keys = new int[anchor.Keys.Length + 1];
                Array.Copy(anchor.Keys, keys, s);
                keys[s] = key;
                Array.Copy(anchor.Keys, s, keys, s + 1, keys.Length - s - 1);
                Resize(keys);
            }
            int k = s * count + cell;
            bool arrival = anchor.B[k] < laws.Viable;
            anchor.B[k] += amount;
            if (arrival && anchor.B[k] >= laws.Viable) Record("local-entry", cell, key, -1, anchor.B[k]);
        }

        private void Cull()
        {
            List<int>? survivors = null;
            for (int s = 0; s < anchor.Keys.Length; s++)
            {
                bool living;
                if (UsesWorldwideExtinction)
                    living = anchor.TotalBiomass(s) >= laws.Viable;
                else
                {
                    living = false;
                    for (int i = 0; i < count && !living; i++) living = anchor.B[s * count + i] >= laws.Viable;
                }
                if (living) { survivors?.Add(anchor.Keys[s]); continue; }
                if (survivors == null) survivors = new List<int>(new ArraySegment<int>(anchor.Keys, 0, s));
                double recycled = 0;
                for (int i = 0; i < count; i++)
                {
                    double tissue = anchor.B[s * count + i];
                    recycled += tissue;
                    anchor.Y[i] += tissue;
                }
                Record("extinction", -1, anchor.Keys[s], -1, recycled);
            }
            if (survivors != null) Resize(survivors.ToArray());
        }

        // Every species with a positive regional rate occupies one equal interval of the mark.
        // Its fractional position within that interval selects a region by its original rate.
        internal static int ChooseEqualSpecies(double[] regionalRates, int regions, double[] speciesTotals, double mark)
        {
            int eligible = 0;
            for (int s = 0; s < speciesTotals.Length; s++)
            {
                double total = 0;
                int start = s * regions;
                for (int i = 0; i < regions; i++) total += regionalRates[start + i];
                speciesTotals[s] = total;
                if (total > 0) eligible++;
            }
            double position = mark * eligible;
            int rank = (int)position;
            double within = position - rank;
            for (int s = 0; s < speciesTotals.Length; s++)
            {
                if (speciesTotals[s] <= 0) continue;
                if (rank > 0) { rank--; continue; }
                double threshold = within * speciesTotals[s], cumulative = 0;
                int fallback = -1;
                for (int i = 0; i < regions; i++)
                {
                    int k = s * regions + i;
                    if (regionalRates[k] <= 0) continue;
                    fallback = k;
                    cumulative += regionalRates[k];
                    if (cumulative > threshold) return k;
                }
                return fallback;
            }
            return -1;
        }

        private int Choose(Phase2aFlux rates, int channel)
        {
            double unitMark = rng[channel].Uniform();
            if (channel == 1 && (RuleIdentity != Phase2aLaws.Prefix && RuleIdentity != MembraneRule))
                return ChooseEqualSpecies(rates.Bud, count, speciesBudWeights, unitMark);
            double mark = unitMark * ChannelRate(channel, rates), cumulative = 0;
            int fallback = -1;
            int n = channel == 0 ? 1 : anchor.Keys.Length;
            for (int i = 0; i < count; i++)
                for (int s = 0; s < n; s++)
                {
                    int k = s * count + i;
                    double weight = channel == 0 ? rates.Origin[i] : rates.Bud[k];
                    if (weight <= 0) continue;
                    fallback = k;
                    cumulative += weight;
                    if (cumulative > mark) return k;
                }
            return fallback;
        }

        private void Fire(int channel)
        {
            if (!(ChannelRate(channel, last) > 0)) return;
            if (channel == 0)
            {
                int i = Choose(last, 0);
                if (i < 0) return;
                int key = Ecology.Founder(i, last, rng[0].Uniform());
                double amount = 2 * laws.Viable;
                anchor.D[i] -= amount; anchor.Jbuf[i] -= amount;
                Origins++;
                if (first[0] < 0) first[0] = time;
                Record("origin", i, key, -1, amount);
                CreditSpecies(key, i, amount);
            }
            else if (channel == 1)
            {
                int k = Choose(last, 1);
                if (k < 0) return;
                int s = k / count, i = k % count, parent = anchor.Keys[s];
                BudAttempts++;
                int key = Ecology.Propose(parent, i, anchor, last, s, rng[1].Uniform);
                if (key < 0) return;
                var traits = Phase2aTrait.Decode(parent);
                double half = anchor.B[k] * .5;
                double amount = half + (traits.Provisioned ? traits.Cooperation * Math.Max(0, half - laws.Viable) : 0);
                // Preserve the last viable budget when a fully provisioning parent gives the rest away.
                amount = Math.Min(amount, anchor.B[k] - laws.Viable);
                anchor.B[k] -= amount;
                SuccessfulBuds++;
                Record("bud", i, key, parent, amount);
                CreditSpecies(key, i, amount);
            }
            else if (channel == 3)
            {
                bool impact = rng[3].Uniform() * shockRate < laws.Lx;
                int epicenter = (int)(rng[3].Uniform() * count);
                double severity = rng[3].Uniform(), radius = DetMath.Acos(1 - 2 * laws.Ax);
                Shocks++;
                Record(impact ? "impact" : "volcanic", epicenter, amount: severity);
                for (int i = 0; i < count; i++)
                {
                    double damage = severity * Math.Max(0, 1 - Ecology.Distance(i, epicenter) / radius);
                    if (damage == 0) continue;
                    for (int s = 0; s < anchor.Keys.Length; s++)
                    {
                        var trait = Phase2aTrait.Decode(anchor.Keys[s]);
                        int k = s * count + i;
                        double old = anchor.B[k];
                        double loss = damage * old / (1 + trait.Mobility(Ecology.Land[i]) + trait.Z +
                                      (trait.Brace ? 1 - trait.Size : 0) + (trait.Protected ? 1 : 0));
                        anchor.B[k] -= loss;
                        if (shortages.TryGetValue(PopulationId(anchor.Keys[s], i), out var shortage)) shortage.ShockLoss += loss;
                        anchor.Y[i] += loss;
                        if (old >= laws.Viable && anchor.B[k] < laws.Viable)
                            Record("local-loss", i, anchor.Keys[s], -1, loss);
                    }
                }
            }
        }

        private byte[] OpeningFingerprint()
        {
            using var buffer = new MemoryStream();
            using var w = new BinaryWriter(buffer, System.Text.Encoding.UTF8, true);
            w.Write(RuleIdentity); w.Write(laws.ToString()); w.Write(config.seed); w.Write(config.terrain_seed); w.Write(config.terrain_profile ?? "");
            w.Write(config.bands); w.Write(config.sectors);
            foreach (double item in new[] { config.stellar_mass_solar, config.stellar_luminosity_solar,
                config.orbit_au, config.geological_activity, config.water_inventory, config.formation_heat_k,
                laws.Gamma, laws.Chi, laws.Beta, laws.Lv, laws.K, laws.G, laws.M, laws.Eta, laws.Dm,
                laws.WT, laws.F, laws.Lo, laws.Lx, laws.Ax, laws.TauO }) w.Write(item);
            w.Write(config.opening != null);
            if (config.opening != null)
            {
                w.Write(config.opening.age_years); w.Write(config.opening.greenhouse_k);
                WriteValues(w, config.opening.elevation_km);
            }
            var moons = new List<MoonConfig>(config.moons);
            moons.Sort((a, b) => string.CompareOrdinal(a.moon_id, b.moon_id));
            w.Write(moons.Count);
            foreach (var moon in moons)
            {
                w.Write(moon.moon_id); w.Write(moon.origin); w.Write(moon.arrival_year);
                w.Write(moon.mass_lunar); w.Write(moon.orbit_radii); w.Write(moon.drift_radii_per_myr);
            }
            w.Flush();
            using var sha = System.Security.Cryptography.SHA256.Create();
            return sha.ComputeHash(buffer.ToArray());
        }

        private static void WriteValues(BinaryWriter w, double[] data)
        {
            foreach (double v in data) w.Write(v);
        }

        private static void ReadValues(BinaryReader r, double[] data)
        {
            for (int i = 0; i < data.Length; i++)
            {
                data[i] = r.ReadDouble();
                if (!double.IsFinite(data[i])) throw new InvalidDataException("Non-finite checkpoint value.");
            }
        }

        /// <summary>Write the last committed anchor and requested frame, leaving the stream open.</summary>
        public void SaveCheckpoint(Stream target)
        {
            using var w = new BinaryWriter(target, System.Text.Encoding.UTF8, true);
            w.Write(RuleIdentity); w.Write(4); w.Write(OpeningFingerprint());
            w.Write(retainEvents); w.Write(maxStep == .5); w.Write(time); w.Write(AgeMyr); w.Write(nominal);
            w.Write(Steps); w.Write(Rejected); w.Write(Origins); w.Write(BudAttempts); w.Write(SuccessfulBuds); w.Write(Shocks);
            w.Write(MaxMaterialDrift); w.Write(MinStock); w.Write(MaxRedoxError); w.Write(MaxEnergyError);
            w.Write(physicalIndex);
            foreach (long value in AcceptedLimiter) w.Write(value);
            foreach (long value in StepSizeBins) w.Write(value);
            foreach (long value in RetryReasons) w.Write(value);
            for (int j = 0; j < 4; j++) { w.Write(rng[j].State); w.Write(waits[j]); w.Write(spent[j]); }
            WriteValues(w, first); w.Write(anchor.O); w.Write(anchor.C);
            w.Write(anchor.Keys.Length);
            foreach (int key in anchor.Keys) w.Write(key);
            WriteValues(w, anchor.D); WriteValues(w, anchor.Y); WriteValues(w, anchor.Jbuf); WriteValues(w, anchor.B);
            WriteHistory(w);
            w.Write(journal.Count);
            foreach (var e in journal)
            {
                w.Write(e.AgeMyr); w.Write(e.Kind); w.Write(e.Cell); w.Write(e.Species); w.Write(e.Parent); w.Write(e.Amount);
            }
        }

        /// <summary>Restore the canonical trajectory using the same physical opening and laws.</summary>
        public static Phase2aEngine RestoreCheckpoint(PlanetConfig config, Phase2aLaws laws, Stream source)
        {
            using var r = new BinaryReader(source, System.Text.Encoding.UTF8, true);
            string rule = r.ReadString();
            if ((rule != Rule && rule != PreySizeRule && rule != TissueOriginRule && rule != BalancedRule && rule != TissueMembraneRule && rule != EqualSpeciesRule && rule != MembraneRule && rule != Phase2aLaws.Prefix) || r.ReadInt32() != 4)
                throw new InvalidDataException("Unknown Phase 2a policy or checkpoint.");
            byte[] fingerprint = r.ReadBytes(32);
            var e = new Phase2aEngine(config, laws, r.ReadBoolean(), r.ReadBoolean(), rule);
            if (!System.Linq.Enumerable.SequenceEqual(fingerprint, e.OpeningFingerprint()))
                throw new InvalidDataException("The opening, seed, or laws differ from the checkpoint.");
            e.time = r.ReadDouble(); double age = r.ReadDouble(); e.nominal = r.ReadDouble();
            if (!(e.time >= e.opening && e.time <= age && age <= 10000 && e.nominal > 0 && e.nominal <= e.maxStep))
                throw new InvalidDataException("Invalid Phase 2a clock.");
            e.Steps = r.ReadInt64(); long rejected = r.ReadInt64();
            e.Origins = r.ReadInt64(); e.BudAttempts = r.ReadInt64(); e.SuccessfulBuds = r.ReadInt64(); e.Shocks = r.ReadInt64();
            e.MaxMaterialDrift = r.ReadDouble(); e.MinStock = r.ReadDouble();
            e.MaxRedoxError = r.ReadDouble(); e.MaxEnergyError = r.ReadDouble();
            e.physicalIndex = r.ReadInt32();
            for (int i = 0; i < e.AcceptedLimiter.Length; i++) e.AcceptedLimiter[i] = r.ReadInt64();
            for (int i = 0; i < e.StepSizeBins.Length; i++) e.StepSizeBins[i] = r.ReadInt64();
            var retries = new long[e.RetryReasons.Length];
            for (int i = 0; i < retries.Length; i++) retries[i] = r.ReadInt64();
            for (int j = 0; j < 4; j++) { e.rng[j].State = r.ReadUInt64(); e.waits[j] = r.ReadDouble(); e.spent[j] = r.ReadDouble(); }
            ReadValues(r, e.first);
            double oxygen = r.ReadDouble(), carbon = r.ReadDouble();
            int n = r.ReadInt32();
            int keyLimit = rule != Phase2aLaws.Prefix ? Phase2aTrait.KeyLimit : Phase2aTrait.TraitCombinations;
            if (n < 0 || n > Math.Min(keyLimit, e.count / laws.F)) throw new InvalidDataException("Invalid species count.");
            int[] keys = new int[n];
            for (int s = 0; s < n; s++)
            {
                keys[s] = r.ReadInt32();
                if (!Phase2aTrait.ValidKey(keys[s], e.Ecology.MembranePolicy) ||
                    !Phase2aTrait.Decode(keys[s]).Compatible || s > 0 && Phase2aTrait.SpeciesOrder.Compare(keys[s - 1], keys[s]) >= 0)
                    throw new InvalidDataException("Invalid species key order or combination.");
            }
            e.anchor = new Phase2aState(e.count, keys) { O = oxygen, C = carbon };
            ReadValues(r, e.anchor.D); ReadValues(r, e.anchor.Y); ReadValues(r, e.anchor.Jbuf); ReadValues(r, e.anchor.B);
            e.journal.Clear(); // The persisted observations include any milestones present at opening.
            e.ReadHistory(r);
            int records = r.ReadInt32();
            if (records < 0) throw new InvalidDataException("Invalid journal size.");
            for (int i = 0; i < records; i++)
                e.journal.Add(new Phase2aEvent(r.ReadDouble(), r.ReadString(), r.ReadInt32(), r.ReadInt32(), r.ReadInt32(), r.ReadDouble()));
            e.Audit();
            e.AllocateWork(); e.ShowAnchor(); e.AdvanceTo(age); e.Rejected = rejected; Array.Copy(retries, e.RetryReasons, retries.Length);
            return e;
        }
    }
}
