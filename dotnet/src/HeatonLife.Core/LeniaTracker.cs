using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace HeatonLife
{
    /// <summary>
    /// Immutable observation of a single generation (spec/lenia-behavior.md).
    /// Distances are in cells, time in simulated units, angles in radians with positive y down.
    /// Missing values indicate insufficient history or ambiguous geometry.
    /// </summary>
    public sealed class LeniaSample
    {
        internal LeniaSample() { }

        public string Topology { get; internal set; } = "torus";
        public int Channel { get; internal set; }
        public int Channels { get; internal set; }
        public int Generation { get; internal set; }
        public double Time { get; internal set; }
        public double Dt { get; internal set; }
        public int Cadence { get; internal set; }
        public string Family { get; internal set; } = "";
        public string SpecimenId { get; internal set; } = "";
        public uint Seed { get; internal set; }
        public int Revision { get; internal set; }
        public double Threshold { get; internal set; }
        public double RunawayFraction { get; internal set; }
        public double Mass { get; internal set; }
        public int Area { get; internal set; }
        public double Peak { get; internal set; }
        public double? X { get; internal set; }
        public double? Y { get; internal set; }
        public double? DisplacementX { get; internal set; }
        public double? DisplacementY { get; internal set; }
        public double? Speed { get; internal set; }
        public double? Heading { get; internal set; }
        public double? Orientation { get; internal set; }
        public double? AngularSpeed { get; internal set; }
        public double? Period { get; internal set; }
        public double? Confidence { get; internal set; }
        public IReadOnlyList<LeniaComponent> Components { get; internal set; } = Array.Empty<LeniaComponent>();
        /// <summary>Previous IDs overlapping multiple current bodies.</summary>
        public IReadOnlyList<int> Splits { get; internal set; } = Array.Empty<int>();
        /// <summary>Current IDs overlapping multiple previous bodies.</summary>
        public IReadOnlyList<int> Merges { get; internal set; } = Array.Empty<int>();
        public bool Extinct => Area == 0;
        public bool Runaway { get; internal set; }
        public string Events => (Splits.Count > 0 ? "Split " + string.Join(", ", Splits) : "") +
            (Splits.Count > 0 && Merges.Count > 0 ? " · " : "") +
            (Merges.Count > 0 ? "Merge " + string.Join(", ", Merges) : "");
    }

    /// <summary>
    /// One worker-owned, bounded tracker per independent run (spec/lenia-behavior.md).
    /// Feed the initial generation, then call Observe after each update. Published samples
    /// can cross threads. A tracker retains only its latest sample, labels and 128 mass values.
    /// </summary>
    public sealed class LeniaTracker
    {
        private const double Snap = 1e-10;
        private const double Tau = 2 * Math.PI;
        private readonly int _width, _height;
        private readonly string _topology;
        private readonly (double Cos, double Sin)[] _xAxis, _yAxis;
        private readonly LeniaComponents _components;
        private readonly (double Mass, double Time)[] _history = new (double, double)[128];
        private int _count;
        private int _lastGeneration, _revision, _pending;
        private LeniaRule? _rule;
        private double? _theta;
        private double _elapsed;
        private LeniaSample? _last;

        /// <summary>Latest immutable observation, or null before a run starts.</summary>
        public LeniaSample? Last => _last;

        // Discovery validates the proposed lag against the same bounded, revision-local window.
        internal ReadOnlySpan<(double Mass, double Time)> History => _history.AsSpan(0, _count);

        /// <summary>
        /// The current component IDs in row-major order. Background cells are zero.
        /// The view is valid until the next measurement or reset. Copy it to retain it.
        /// </summary>
        public ReadOnlySpan<int> Labels => _last == null ? ReadOnlySpan<int>.Empty : _components.Labels;

        public int Channel { get; }
        public int Cadence { get; }
        public double Threshold { get; }
        public double RunawayFraction { get; }

        public LeniaTracker(int width, int height, int cadence = 1, double threshold = 0.05, double runaway = 0.8, int channel = 0)
            : this(width, height, "auto", cadence, threshold, runaway, channel) { }

        /// <summary>Choose auto (follow Flow transport), torus or wall. Raw fields default to torus.</summary>
        public LeniaTracker(int width, int height, string topology, int cadence = 1, double threshold = 0.05, double runaway = 0.8, int channel = 0)
        {
            if (topology != "auto" && topology != "torus" && topology != "wall")
                throw new ArgumentException("Expected auto, torus or wall topology.", nameof(topology));
            _topology = topology;
            if (width <= 0 || height <= 0) throw new ArgumentException("Expected positive dimensions.");
            if (cadence <= 0) throw new ArgumentOutOfRangeException(nameof(cadence));
            if (!double.IsFinite(threshold) || threshold < 0) throw new ArgumentOutOfRangeException(nameof(threshold));
            if (!double.IsFinite(runaway) || runaway <= 0 || runaway > 1) throw new ArgumentOutOfRangeException(nameof(runaway));
            if ((uint)channel >= LeniaRule.MaxChannels) throw new ArgumentOutOfRangeException(nameof(channel));
            Channel = channel;
            _width = width;
            _height = height;
            Cadence = cadence;
            Threshold = threshold;
            RunawayFraction = runaway;
            _components = new LeniaComponents(width, height);
            _xAxis = Axis(width);
            _yAxis = Axis(height);
        }

        internal static (double Cos, double Sin)[] Axis(int length)
        {
            var axis = new (double, double)[length];
            for (int i = 0; i < length; i++)
            {
                double angle = Tau * i / length;
                axis[i] = (Math.Cos(angle), Math.Sin(angle));
            }
            return axis;
        }

        /// <summary>Clear identity, motion, cadence and the elapsed-time origin.</summary>
        public void Reset()
        {
            _components.Reset();
            _count = _lastGeneration = _revision = _pending = 0;
            _elapsed = 0;
            _last = null;
            _rule = null;
            _theta = null;
        }

        /// <summary>
        /// Capture an initial sample, then every Cadence generations. Calls between sample
        /// boundaries still record changes of dt and rule. Feed every step when changing dt.
        /// </summary>
        public LeniaSample? Observe(LeniaBase world, string specimenId = "", uint? seed = null)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            if (world.Width != _width || world.Height != _height || Channel >= world.Channels)
                throw new ArgumentException("World dimensions differ from the tracker.", nameof(world));
            string topology = _topology == "auto" ? (world as FlowLenia)?.Transport.Boundary ?? "torus" : _topology;
            string family = world is ClassicLenia ? "lenia-classic" : world is FlowLenia ? "lenia-flow" : "lenia-asymptotic";
            if (_last != null && (_last.Topology != topology || _last.Family != family || _last.Channels != world.Channels))
                throw new ArgumentException("Reset before observing a different family, topology or layout.", nameof(world));
            int gap = _last == null ? 0 : world.Generation - _lastGeneration;
            if (world.Generation < 0 || (_last != null && (gap <= 0 || gap > Cadence - _pending)))
                throw new ArgumentException("Observe increasing generations without skipping a sample boundary.", nameof(world));
            double? theta = (world as FlowLenia)?.Theta;
            int revision = _revision;
            if (_rule != null && (!_rule.Matches(world.Rule) || _theta != theta)) revision++;
            double elapsed = _elapsed + gap * world.Dt;
            if (!double.IsFinite(elapsed) || (gap > 0 && elapsed <= _elapsed))
                throw new ArgumentException("Elapsed time exceeded available precision.", nameof(world));
            LeniaSample? current = null;
            if (_last == null || _pending + gap == Cadence)
            {
                if (string.IsNullOrEmpty(specimenId)) specimenId = (world as ClassicLenia)?.Source?.Id ?? "";
                current = Read(world.Plane(Channel), world.Generation, elapsed, world.Dt, revision, family, specimenId, seed ?? world.Seed, world.Channels, topology);
            }
            _pending = current != null ? 0 : _pending + gap;
            _lastGeneration = world.Generation;
            _elapsed = elapsed;
            _revision = revision;
            _rule = world.Rule;
            _theta = theta;
            return current;
        }

        /// <summary>
        /// Analyze a captured trace with explicit sample times. Pass all planar channels per sample.
        /// The caller increments revision when a rule or time step changes.
        /// </summary>
        public LeniaSample Measure(ReadOnlySpan<double> field, int generation, double elapsed, int revision = 0)
        {
            int n = _width * _height;
            int channels = field.Length / n;
            if (field.Length % n != 0 || channels <= Channel || channels > LeniaRule.MaxChannels ||
                (_last != null && _last.Channels != channels))
                throw new ArgumentException("Invalid or inconsistent planar field length.", nameof(field));
            if (_rule != null) throw new InvalidOperationException("Reset before starting a captured trace.");
            if (generation < 0 || (_last != null && generation <= _last.Generation))
                throw new ArgumentOutOfRangeException(nameof(generation));
            if (!double.IsFinite(elapsed) || elapsed < 0 || (_last != null && elapsed <= _last.Time))
                throw new ArgumentOutOfRangeException(nameof(elapsed));
            if (revision < 0) throw new ArgumentOutOfRangeException(nameof(revision));
            double dt = _last == null ? 0 : (elapsed - _last.Time) / (generation - _last.Generation);
            return Read(field.Slice(Channel * n, n), generation, elapsed, dt, revision, "field", "", 0, channels, _topology == "wall" ? "wall" : "torus");
        }

        private LeniaSample Read(ReadOnlySpan<double> field, int generation, double elapsed, double dt,
            int revision, string family, string specimenId, uint seed, int channels, string topology)
        {
            var sample = new LeniaSample
            {
                Topology = topology,
                Channel = Channel,
                Channels = channels,
                Generation = generation,
                Time = elapsed,
                Dt = dt,
                Revision = revision,
                Cadence = Cadence,
                Family = family,
                SpecimenId = specimenId,
                Seed = seed,
                Threshold = Threshold,
                RunawayFraction = RunawayFraction
            };
            MeasureField(field, sample);
            _components.Measure(field, sample);
            MeasurePeriod(sample);
            _last = sample;
            return sample;
        }

        internal static double MinImage(double delta, double size)
        {
            double offset = delta - size * Math.Floor(delta / size + 0.5);
            if (Math.Abs(offset) <= Snap) return 0;
            return Math.Abs(Math.Abs(offset) - size / 2) <= Snap ? -size / 2 : offset;
        }

        internal static double Position(double cos, double sin, int size)
        {
            double p = Math.Atan2(sin, cos) * size / Tau;
            if (p < 0) p += size;
            return size - p <= Snap || p <= Snap ? 0 : p;
        }

        private void MeasureField(ReadOnlySpan<double> field, LeniaSample sample)
        {
            bool wall = sample.Topology == "wall";
            double mass = 0, peak = double.NegativeInfinity, weight = 0;
            double cx = 0, sx = 0, cy = 0, sy = 0;
            int area = 0, i = 0;
            for (int y = 0; y < _height; ++y)
            {
                for (int x = 0; x < _width; ++x)
                {
                    double value = field[i++];
                    if (!double.IsFinite(value)) throw new ArgumentException("Expected finite samples.", nameof(field));
                    mass += value;
                    if (value > peak) peak = value;
                    if (value > Threshold) ++area;
                    if (value <= 0) continue;
                    weight += value;
                    if (wall)
                    {
                        cx += value * x;
                        cy += value * y;
                        continue;
                    }
                    cx += value * _xAxis[x].Cos;
                    sx += value * _xAxis[x].Sin;
                    cy += value * _yAxis[y].Cos;
                    sy += value * _yAxis[y].Sin;
                }
            }
            if (!double.IsFinite(mass) || !double.IsFinite(weight))
                throw new ArgumentException("Total mass exceeds available precision.", nameof(field));
            sample.Mass = mass;
            sample.Peak = peak;
            sample.Area = area;
            sample.Runaway = (double)area / field.Length >= RunawayFraction;
            if (weight == 0) return;
            cx /= weight;
            sx /= weight;
            cy /= weight;
            sy /= weight;
            if (!wall && (cx * cx + sx * sx <= 1e-12 || cy * cy + sy * sy <= 1e-12)) return;
            if (wall && (!double.IsFinite(cx) || !double.IsFinite(cy)))
                throw new ArgumentException("Centroid exceeds available precision.", nameof(field));

            double px = wall ? cx : Position(cx, sx, _width), py = wall ? cy : Position(cy, sy, _height);
            sample.X = px;
            sample.Y = py;
            sample.DisplacementX = sample.DisplacementY = 0;
            if (_last?.X != null && _last.Y != null)
            {
                double dx = wall ? px - _last.X.Value : MinImage(px - _last.X.Value, _width);
                double dy = wall ? py - _last.Y.Value : MinImage(py - _last.Y.Value, _height);
                sample.DisplacementX = _last.DisplacementX + dx;
                sample.DisplacementY = _last.DisplacementY + dy;
                double distance = Math.Sqrt(dx * dx + dy * dy);
                sample.Speed = distance / (sample.Time - _last.Time);
                if (distance > Snap) sample.Heading = Math.Atan2(dy, dx);
            }

            double xx = 0, xy = 0, yy = 0;
            i = 0;
            for (int y = 0; y < _height; ++y)
            {
                double dy = wall ? y - py : MinImage(y - py, _height);
                for (int x = 0; x < _width; ++x)
                {
                    double value = field[i++];
                    if (value <= 0) continue;
                    double dx = wall ? x - px : MinImage(x - px, _width);
                    xx += value * dx * dx;
                    xy += value * dx * dy;
                    yy += value * dy * dy;
                }
            }
            double trace = xx + yy;
            if (trace == 0) return;
            double a = (xx - yy) / trace, b = 2 * xy / trace;
            if (a * a + b * b <= 1e-12) return;
            double orientation = Math.Atan2(b, a) * 0.5;
            if (orientation < 0) orientation += Math.PI;
            if (Math.PI - orientation <= Snap || orientation <= Snap) orientation = 0;
            sample.Orientation = orientation;
            if (_last?.Orientation != null)
                sample.AngularSpeed = MinImage(orientation - _last.Orientation.Value, Math.PI) / (sample.Time - _last.Time);
        }

        private void MeasurePeriod(LeniaSample sample)
        {
            if (_last?.Revision != sample.Revision) _count = 0;
            if (_count == _history.Length)
            {
                --_count;
                Array.Copy(_history, 1, _history, 0, _count);
            }
            _history[_count++] = (sample.Mass, sample.Time);
            FindPeriod(sample, History);
        }

        internal static void FindPeriod(LeniaSample sample, ReadOnlySpan<(double Mass, double Time)> history)
        {
            if (history.Length < 6) return;

            double mean = 0;
            int direction = 0, reversals = 0, rises = 0, falls = 0;
            for (int i = 0; i < history.Length; i++)
            {
                mean += history[i].Mass;
                if (i == 0) continue;
                int sign = history[i].Mass.CompareTo(history[i - 1].Mass);
                if (sign == 0) continue;
                if (sign > 0) rises++;
                else falls++;
                if (direction != 0 && sign != direction) reversals++;
                direction = sign;
            }
            // Nearby points on a steady growth curve also fit a short lag closely.
            // Require repeated changes of direction before testing recurrence.
            if (reversals < 4 || rises < 2 || falls < 2 || !double.IsFinite(mean)) return;
            mean /= history.Length;
            for (int lag = 2; lag <= history.Length / 3; lag++)
            {
                double variance = 0, residual = 0;
                for (int i = lag; i < history.Length; i++)
                {
                    double deviation = history[i].Mass - mean;
                    double difference = history[i].Mass - history[i - lag].Mass;
                    variance += deviation * deviation;
                    residual += difference * difference;
                }
                if (!double.IsFinite(variance) || variance <= 1e-20) continue;
                double score = 1.0 - residual / variance;
                if (score >= 0.9 && (!sample.Confidence.HasValue || score > sample.Confidence.Value + Snap))
                {
                    sample.Period = sample.Time - history[history.Length - 1 - lag].Time;
                    sample.Confidence = score;
                }
            }
        }

        /// <summary>Invariant CSV. Missing measurements are empty. The arm label is optional.</summary>
        public static string ToCsv(IEnumerable<LeniaSample> samples, string arm = "")
        {
            if (samples == null) throw new ArgumentNullException(nameof(samples));
            var rows = samples as IReadOnlyList<LeniaSample> ?? new List<LeniaSample>(samples);
            bool multichannel = false;
            foreach (var sample in rows)
                if (sample.Channels > 1) { multichannel = true; break; }
            bool hasWall = false;
            foreach (var sample in rows)
                if (sample.Topology == "wall") { hasWall = true; break; }
            bool named = !string.IsNullOrEmpty(arm);
            var csv = new StringBuilder("generation,elapsed,dt,cadence,family,specimen_id,seed,revision,threshold,runaway_fraction,")
                .Append("mass,area,peak,x,y,displacement_x,displacement_y,speed,heading,orientation,angular_speed,")
                .Append("period,confidence,component_count,component_ids,splits,merges,extinct,runaway,units")
                .Append(multichannel ? ",channels,channel" : "")
                .Append(hasWall ? ",topology" : "")
                .Append(named ? ",arm\n" : "\n");
            static string Text(string value)
            {
                // A specimen ID can be imported. Keep it literal in spreadsheet programs.
                string trimmed = value.TrimStart();
                if (trimmed.Length > 0 && "=+-@".IndexOf(trimmed[0]) >= 0) value = "'" + value;
                return "\"" + value.Replace("\"", "\"\"") + "\"";
            }
            static string Number(double? value) => value.HasValue ? LeniaRule.FormatNumber(value.Value) : "";
            static string Int(int value) => value.ToString(CultureInfo.InvariantCulture);
            foreach (var s in rows)
            {
                var ids = new string[s.Components.Count];
                for (int i = 0; i < ids.Length; ++i) ids[i] = Int(s.Components[i].Id);
                csv.Append(string.Join(",", Int(s.Generation), Number(s.Time), Number(s.Dt), Int(s.Cadence), s.Family,
                    Text(s.SpecimenId), s.Seed.ToString(CultureInfo.InvariantCulture), Int(s.Revision), Number(s.Threshold),
                    Number(s.RunawayFraction), Number(s.Mass), Int(s.Area), Number(s.Peak), Number(s.X), Number(s.Y),
                    Number(s.DisplacementX), Number(s.DisplacementY), Number(s.Speed), Number(s.Heading), Number(s.Orientation),
                    Number(s.AngularSpeed), Number(s.Period), Number(s.Confidence), Int(ids.Length), string.Join(";", ids),
                    string.Join(";", s.Splits), string.Join(";", s.Merges), s.Extinct ? "1" : "0", s.Runaway ? "1" : "0",
                    "cell|sim_time|rad"));
                if (multichannel) csv.Append(',').Append(Int(s.Channels)).Append(',').Append(Int(s.Channel));
                if (hasWall) csv.Append(',').Append(s.Topology);
                if (named) csv.Append(',').Append(Text(arm));
                csv.Append('\n');
            }
            return csv.ToString();
        }
    }
}
