using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>Local rule fields, environment and deterministic disturbance log (spec/lenia-flow.md).</summary>
    public sealed partial class FlowLenia
    {
        private readonly double[] _walls, _resources, _startEnvironment;
        private readonly List<FlowEvent> _events = new List<FlowEvent>();
        private int _wallCount;
        public ReadOnlySpan<double> Parameters => _parameters;
        public ReadOnlySpan<double> Resources => _resources;
        public ReadOnlySpan<double> Walls => _walls;
        public IReadOnlyList<FlowEvent> Events { get; }
        public double Injected { get; private set; }
        public double Removed { get; private set; }

        public double Mass
        {
            get
            {
                double mass = 0;
                foreach (double value in _state) mass += value;
                return mass;
            }
        }

        /// <summary>Two local strength vectors embedded in the same two-kernel rule.</summary>
        public static FlowLenia Example(int width = 64, int height = 64)
        {
            if (width < 32 || height < 32) throw new ArgumentException("The example needs at least 32 by 32 cells.");
            var rule = LeniaRule.FromDt(8, 0.2, 1, new[]
            {
                new LeniaInteraction(0, 0, 1, 0.15, 0.03, 1, "1,1,1"),
                new LeniaInteraction(0, 0, 0.7, 0.27, 0.05, 1, "1,1,1"),
            });
            var transport = new FlowTransport("plantec", "torus", 1, 0.65, 2.35, "average");
            transport.Validate(width, height, rule);
            var world = new FlowLenia(width, height, rule, 2, new double[width * height], transport);
            for (int p = 0; p < 2; p++)
            {
                int cx = width / 2 + (p == 0 ? -6 : 6), cy = height / 2;
                for (int dy = -5; dy <= 5; dy++)
                    for (int dx = -5; dx <= 5; dx++)
                    {
                        if (dx * dx + dy * dy > 25) continue;
                        int i = (cy + dy) * width + cx + dx;
                        world._state[i] = 0.6;
                        world._parameters[p * width * height + i] = 1;
                        world._parameters[(1 - p) * width * height + i] = 0.1;
                    }
            }
            world.SetStart();
            return world;
        }

        private void RequireEnvironment()
        {
            if (!IsExtended) throw new InvalidOperationException("Open an extended Flow experiment to use environment fields.");
        }

        private static void Nonnegative(double value)
        {
            if (!double.IsFinite(value) || value < 0) throw new ArgumentOutOfRangeException(nameof(value));
        }

        private int Cell(int x, int y)
        {
            RequireEnvironment();
            if ((uint)x >= Width || (uint)y >= Height) throw new ArgumentException("Coordinates outside the Flow grid.");
            return y * Width + x;
        }

        private double Density(ReadOnlySpan<double> field, int i)
        {
            double value = 0;
            for (; i < field.Length; i += _n) value += field[i];
            return value;
        }

        private void InitializeParameters(ReadOnlySpan<double> field)
        {
            for (int k = 0; k < _parameters.Length; k += _n)
            {
                double strength = Rule.Interactions[k / _n].Strength;
                for (int i = 0; i < _n; i++)
                    _parameters[k + i] = Density(field, i) == 0 ? 0 : strength;
            }
        }

        internal void Seeded()
        {
            Array.Clear(_walls, 0, _n);
            Array.Clear(_resources, 0, _n);
            _wallCount = 0;
            Injected = Removed = 0;
            InitializeParameters(_state);
            CaptureStart();
        }

        /// <summary>Adding a wall removes its density and clears its resource rate.</summary>
        public void SetWall(int x, int y, bool blocked = true)
        {
            int i = Cell(x, y);
            if (blocked == (_walls[i] == 1)) return;
            _walls[i] = blocked ? 1 : 0;
            _wallCount += blocked ? 1 : -1;
            if (!blocked) return;
            _resources[i] = 0;
            Removed += Density(_state, i);
            for (int j = i; j < _state.Length; j += _n) _state[j] = 0;
            for (int j = i; j < _parameters.Length; j += _n) _parameters[j] = 0;
        }

        public void ClearWalls()
        {
            RequireEnvironment();
            Array.Clear(_walls, 0, _n);
            _wallCount = 0;
        }

        public void SetResource(int x, int y, double rate)
        {
            int i = Cell(x, y);
            if (!double.IsFinite(rate) || (_walls[i] != 0 && rate != 0))
                throw new ArgumentException("Use a finite resource rate on an open cell.");
            _resources[i] = rate;
        }

        public void Schedule(FlowEvent item)
        {
            if (item == null) throw new ArgumentNullException(nameof(item));
            Cell(item.X, item.Y);
            if (item.Channel >= Channels || _events.Count >= 128)
                throw new ArgumentException("Expected a valid channel and at most 128 disturbances.");
            int i = _events.Count;
            while (i > 0 && _events[i - 1].Generation > item.Generation) i--;
            _events.Insert(i, item);
        }

        public void ClearEvents() => _events.Clear();

        public void WriteIdentity(Span<double> output)
        {
            if (!Transport.Embedded) throw new InvalidOperationException("Identity requires local strengths.");
            if (output.Length != _n) throw new ArgumentException("Expected one identity plane.");
            for (int i = 0; i < _n; i++)
            {
                double total = Density(_parameters, i);
                output[i] = total > 0 ? _parameters[i] / total : 0;
            }
        }

        /// <summary>Add a population sharing this world's graph and kernel ordering.</summary>
        public void PlacePopulation(int x, int y, double mass, ReadOnlySpan<double> strengths, int channel = 0)
        {
            int i = Cell(x, y);
            if (!Transport.Embedded || strengths.Length != Rule.Interactions.Count || (uint)channel >= Channels || _walls[i] != 0)
                throw new ArgumentException("Expected an open cell, compatible local strengths and a valid channel.");
            Nonnegative(mass);
            foreach (double value in strengths) Nonnegative(value);
            AddMass(_state, _parameters, i, channel, mass, strengths);
            Injected += mass;
        }

        private void AddMass(double[] field, double[] parameters, int i, int channel, double mass, ReadOnlySpan<double> strengths)
        {
            if (mass == 0) return;
            double previous = Density(field, i);
            Nonnegative(previous + mass);
            for (int j = 0; j < parameters.Length; j += _n)
            {
                double incoming = strengths.IsEmpty ? Rule.Interactions[j / _n].Strength : strengths[j / _n];
                parameters[i + j] += (incoming - parameters[i + j]) * (mass / (previous + mass));
            }
            field[i + channel * _n] += mass;
        }

        private double Drain(double[] field, double[] parameters, int i, int channel, double amount)
        {
            int index = i + channel * _n;
            double actual = Math.Min(field[index], amount);
            field[index] -= actual;
            if (Density(field, i) == 0)
                for (int j = i; j < parameters.Length; j += _n) parameters[j] = 0;
            return actual;
        }

        internal void EditDensity(int i, int channel, double value)
        {
            Nonnegative(value);
            if (_walls[i] != 0 && value > 0)
                throw new ArgumentException("A blocked cell cannot contain mass.", nameof(value));
            int index = channel * _n + i;
            double change = value - _state[index];
            if (change > 0)
            {
                AddMass(_state, _parameters, i, channel, change, default);
                Injected += change;
            }
            else Removed -= change;
            // Assign the requested value exactly. Subtracting a rounded difference can
            // erase a small positive density and its local strengths.
            _state[index] = value;
            if (value == 0 && Density(_state, i) == 0)
                for (int j = i; j < _parameters.Length; j += _n) _parameters[j] = 0;
        }

        private void ApplyEnvironment(ref double injected, ref double removed)
        {
            foreach (var e in _events)
            {
                if (e.Generation < Generation) continue;
                if (e.Generation > Generation) break;
                if (e.Kind == "noise")
                {
                    var random = new Pcg32(e.Seed);
                    for (int j = 0; j < _n; j++)
                    {
                        double amount = random.NextU32() / 4294967296.0 * e.Amount;
                        if (_walls[j] != 0) continue;
                        AddMass(_scratch, _nextParameters, j, e.Channel, amount, default);
                        injected += amount;
                    }
                    continue;
                }
                int i = e.Y * Width + e.X;
                if (_walls[i] != 0) continue;
                if (e.Kind == "inject")
                {
                    AddMass(_scratch, _nextParameters, i, e.Channel, e.Amount, default);
                    injected += e.Amount;
                }
                else removed += Drain(_scratch, _nextParameters, i, e.Channel, e.Amount);
            }
            for (int i = 0; i < _n; i++)
            {
                double rate = _resources[i];
                if (rate < 0) removed += Drain(_scratch, _nextParameters, i, 0, -rate);
                if (rate > 0)
                {
                    AddMass(_scratch, _nextParameters, i, 0, rate, default);
                    injected += rate;
                }
            }
        }

        private void CopyEnvironment(Span<double> payload)
        {
            _parameters.CopyTo(payload);
            _walls.CopyTo(payload.Slice(_parameters.Length));
            _resources.CopyTo(payload.Slice(_parameters.Length + _n));
            payload[^2] = Injected;
            payload[^1] = Removed;
        }

        internal void CaptureStart() => CopyEnvironment(_startEnvironment);

        // A raw density replacement retains local strengths in occupied cells. Validate
        // every channel and wall before modifying either the live or the reset maps.
        internal void MatchDensity(ReadOnlySpan<double> density, bool start, ReadOnlySpan<double> previous = default)
        {
            if (previous.IsEmpty) previous = _state;
            for (int i = 0; i < density.Length; i++)
            {
                Nonnegative(density[i]);
                if (density[i] != 0 && _walls[i % _n] != 0)
                    throw new ArgumentException("A blocked cell cannot contain mass.", nameof(density));
            }
            if (start) CaptureStart();
            if (!Transport.Embedded) return;
            var fields = start ? _startEnvironment : _parameters;
            for (int i = 0; i < _n; i++)
            {
                bool occupied = Density(density, i) > 0;
                if (occupied && Density(previous, i) > 0) continue;
                for (int j = i; j < _parameters.Length; j += _n)
                    fields[j] = occupied ? Rule.Interactions[j / _n].Strength : 0;
            }
        }

        private void LoadEnvironment(ReadOnlySpan<double> payload)
        {
            payload.Slice(0, _parameters.Length).CopyTo(_parameters);
            payload.Slice(_parameters.Length, _n).CopyTo(_walls);
            payload.Slice(_parameters.Length + _n, _n).CopyTo(_resources);
            Injected = payload[^2];
            Removed = payload[^1];
            _wallCount = 0;
            foreach (double value in _walls) if (value != 0) _wallCount++;
        }

        internal void ApplyStartWalls(double[] density)
        {
            for (int i = 0; i < _n; i++)
                if (_startEnvironment[_parameters.Length + i] != 0)
                    for (int j = i; j < density.Length; j += _n) density[j] = 0;
        }

        internal void ResetEnvironment(double[]? previous = null)
        {
            LoadEnvironment(_startEnvironment);
            if (previous == null) return;
            MatchDensity(_state, start: false, previous: previous);
            CaptureStart();
        }

        /// <summary>Reset would preserve density, clock, auxiliary maps and mass counters.</summary>
        public bool MatchesStart => Generation == StartGeneration && State.SequenceEqual(CopyStart()) &&
            (!IsExtended || (_parameters.AsSpan().SequenceEqual(_startEnvironment.AsSpan(0, _parameters.Length)) &&
                _walls.AsSpan().SequenceEqual(_startEnvironment.AsSpan(_parameters.Length, _n)) &&
                _resources.AsSpan().SequenceEqual(_startEnvironment.AsSpan(_parameters.Length + _n, _n)) &&
                Injected == _startEnvironment[^2] && Removed == _startEnvironment[^1]));

        /// <summary>Compare transport, clock, maps, ledger and events independently of density and rule.</summary>
        public bool SameEnvironment(FlowLenia other)
        {
            if (other == null || IsExtended != other.IsExtended || Theta != other.Theta ||
                Generation != other.Generation || Width != other.Width || Height != other.Height || Channels != other.Channels ||
                Injected != other.Injected || Removed != other.Removed || Events.Count != other.Events.Count)
                return false;
            var a = Transport;
            var b = other.Transport;
            if (a.Profile != b.Profile || a.Boundary != b.Boundary || a.Mixing != b.Mixing ||
                a.HalfWidth != b.HalfWidth || a.Diffusion != b.Diffusion || a.Cap != b.Cap)
                return false;
            for (int i = 0; i < Events.Count; i++)
            {
                var x = Events[i];
                var y = other.Events[i];
                if (x.Generation != y.Generation || x.Kind != y.Kind || x.X != y.X || x.Y != y.Y ||
                    x.Amount != y.Amount || x.Seed != y.Seed || x.Channel != y.Channel)
                    return false;
            }
            return Parameters.SequenceEqual(other.Parameters) && Walls.SequenceEqual(other.Walls) &&
                Resources.SequenceEqual(other.Resources);
        }

        /// <summary>Copy the current or original maps and mass counters for lossless storage.</summary>
        public double[] CopyEnvironment(bool start = false)
        {
            RequireEnvironment();
            if (start) return (double[])_startEnvironment.Clone();
            var fields = new double[_startEnvironment.Length];
            CopyEnvironment(fields);
            return fields;
        }

        /// <summary>Validate the full map before replacing either the current or the reset environment.</summary>
        public void RestoreEnvironment(ReadOnlySpan<double> fields, bool start = false)
        {
            RequireEnvironment();
            if (fields.Length != _startEnvironment.Length) throw new ArgumentException("Invalid Flow environment length.");
            var density = start ? CopyStart() : _state;
            for (int i = 0; i < _n; i++)
            {
                double mass = Density(density, i);
                double wall = fields[_parameters.Length + i], rate = fields[_parameters.Length + _n + i];
                if ((wall != 0 && wall != 1) || !double.IsFinite(rate) || (wall == 1 && (mass > 0 || rate != 0)))
                    throw new ArgumentException("Invalid Flow obstacle or resource.");
                for (int j = i; j < _parameters.Length; j += _n)
                {
                    Nonnegative(fields[j]);
                    if (mass == 0 && fields[j] != 0) throw new ArgumentException("Parameters in an empty cell.");
                }
            }
            Nonnegative(fields[^2]);
            Nonnegative(fields[^1]);
            if (start) fields.CopyTo(_startEnvironment);
            else LoadEnvironment(fields);
        }

        /// <summary>Copy this experiment, using its current complete field as the fork's reset point.</summary>
        public FlowLenia Fork(double? diffusion = null) =>
            ForkWithRule(Rule, Theta, Seed, diffusion);

        internal FlowLenia ForkWithRule(LeniaRule rule, double theta, uint seed, double? diffusion = null)
        {
            RequireEnvironment();
            var copy = new FlowLenia(Width, Height, rule, theta, _state,
                diffusion.HasValue ? Transport.WithDiffusion(diffusion.Value) : Transport, _parameters, Generation, seed);
            copy.LoadEnvironment(CopyEnvironment());
            copy.CaptureStart();
            copy._events.AddRange(_events);
            return copy;
        }

        /// <summary>Restore a compatible experiment, including its reset maps, clock and event list.</summary>
        public void RestoreFrom(FlowLenia source) => RestoreFrom(source, keepStart: false);

        /// <summary>Use keepStart for timeline playback to retain this world's reset field, clock and seed.</summary>
        public void RestoreFrom(FlowLenia source, bool keepStart)
        {
            RequireEnvironment();
            if (source == null || !source.IsExtended || Width != source.Width || Height != source.Height ||
                Channels != source.Channels || Rule.Interactions.Count != source.Rule.Interactions.Count ||
                Transport.Profile != source.Transport.Profile || Transport.Mixing != source.Transport.Mixing)
                throw new ArgumentException("Incompatible Flow layout.");
            if (source == this) return;
            Reconfigure(source.Rule, source.Theta);
            TransportProfile = source.Transport;
            if (!keepStart)
            {
                InitializeStart(source.CopyStart(), source.StartGeneration, source.Seed);
                source._startEnvironment.CopyTo(_startEnvironment, 0);
            }
            // Discard this world's old obstacles before applying the new live field.
            ClearWalls();
            SetState(source.State, source.Generation, keepStart: true);
            LoadEnvironment(source.CopyEnvironment());
            _events.Clear();
            _events.AddRange(source._events);
        }
    }
}
