using System;

namespace HeatonLife
{
    /// <summary>
    /// Translation-aligned binary silhouettes for independent validation
    /// (spec/lenia-validation.md). Space is bounded independently of horizon.
    /// </summary>
    internal sealed class LeniaShapes
    {
        private readonly int _width, _bins;
        private readonly bool _bounded;
        private readonly bool[] _rows, _columns, _slices;
        private readonly double[][] _history = new double[96][];
        private readonly double[] _template, _first, _second;
        private int _count, _area, _a, _b;
        private bool _single;

        internal LeniaShapes(int width, int height, int depth = 1, bool bounded = false)
        {
            _width = width;
            _bounded = bounded;
            _bins = depth == 1 ? 32 : 16;
            int count = depth == 1 ? 1024 : 4096;
            _template = new double[count];
            _first = new double[count];
            _second = new double[count];
            _slices = new bool[depth];
            _rows = new bool[height];
            _columns = new bool[width];
        }

        internal int Matched { get; private set; }
        internal double[] Current => _history[_count - 1];

        private (int Start, int Size) Align(bool[] used)
        {
            int last = used.Length - 1;
            while (!used[last]) last--;
            if (_bounded)
            {
                int first = Array.IndexOf(used, true);
                return (first, last - first + 1);
            }
            int previous = last - used.Length;
            int gap = 0, start = 0;
            for (int i = 0; i <= last; i++)
            {
                if (!used[i]) continue;
                if (i - previous > gap)
                {
                    gap = i - previous;
                    start = i;
                }
                previous = i;
            }
            return (start, used.Length - gap + 1);
        }

        private void Fill(ReadOnlySpan<int> labels, int id, double[] output)
        {
            Array.Clear(_slices, 0, _slices.Length);
            Array.Clear(_columns, 0, _columns.Length);
            Array.Clear(_rows, 0, _rows.Length);
            Array.Clear(output, 0, output.Length);
            int plane = _rows.Length * _width;
            int count = 0;
            for (int i = 0; i < labels.Length; i++)
            {
                if (labels[i] == 0 || (id != 0 && labels[i] != id)) continue;
                _columns[i % _width] = _rows[i / _width % _rows.Length] = _slices[i / plane] = true;
                count++;
            }
            if (count == 0) return;
            var x = Align(_columns);
            var y = Align(_rows);
            var z = Align(_slices);
            int side = Math.Max(z.Size, Math.Max(x.Size, y.Size));
            for (int i = 0; i < labels.Length; i++)
            {
                if (labels[i] == 0 || (id != 0 && labels[i] != id)) continue;
                int dx = (i % _width + _width - x.Start) % _width;
                int dy = (i / _width + _rows.Length - y.Start) % _rows.Length;
                int dz = (i / plane + _slices.Length - z.Start) % _slices.Length;
                int row = (_bins * dz / side) * _bins + _bins * dy / side;
                output[row * _bins + _bins * dx / side]++;
            }
            for (int i = 0; i < output.Length; i++) output[i] /= count;
        }

        internal static double Similarity(double[] left, double[] right)
        {
            double difference = 0;
            bool a = false, b = false;
            for (int i = 0; i < left.Length; i++)
            {
                a |= left[i] != 0;
                b |= right[i] != 0;
                difference += Math.Abs(left[i] - right[i]);
            }
            return a && b ? Math.Max(0, 1 - 0.5 * difference) : 0;
        }

        private bool Comparable(int area) => area >= 4 && area * 4L >= 3L * _area && area * 4L <= 6L * _area;

        internal void Observe(LeniaSample sample, ReadOnlySpan<int> labels)
        {
            if (_count == _history.Length)
            {
                var reuse = _history[0];
                Array.Copy(_history, 1, _history, 0, _count - 1);
                _history[_count - 1] = reuse;
            }
            else
            {
                _history[_count++] = new double[_template.Length];
            }
            Fill(labels, 0, Current);
            var bodies = sample.Components;
            if (bodies.Count == 1 && _area == 0)
            {
                Current.CopyTo(_template, 0);
                _area = sample.Area;
            }
            bool split = _single && sample.Splits.Count != 0;
            _single = bodies.Count == 1;
            if (bodies.Count == 2)
            {
                int a = Math.Min(bodies[0].Id, bodies[1].Id), b = Math.Max(bodies[0].Id, bodies[1].Id);
                if (split || (_a == a && _b == b))
                {
                    _a = a;
                    _b = b;
                    if (Comparable(bodies[0].Area) && Comparable(bodies[1].Area))
                    {
                        Fill(labels, a, _first);
                        Fill(labels, b, _second);
                        if (Similarity(_first, _second) >= 0.6 - 1e-12 &&
                            Similarity(_template, _first) >= 0.6 - 1e-12 &&
                            Similarity(_template, _second) >= 0.6 - 1e-12)
                        {
                            Matched++;
                            return;
                        }
                    }
                    Matched = 0;
                    return;
                }
            }
            _a = _b = Matched = 0;
        }

        internal int Period(int cadence)
        {
            for (int lag = 2; lag <= _count / 3; lag++)
            {
                int start = _count - 3 * lag;
                double change = 0;
                for (int i = start; i < _count; i++)
                {
                    if (Array.TrueForAll(_history[i], x => x == 0)) return 0;
                    if (i > start) change += 1 - Similarity(_history[i - 1], _history[i]);
                }
                change /= 3 * lag - 1;
                if (change < 0.02 - 1e-12) continue;
                double errors = 0, peak = 0;
                for (int i = start + lag; i < _count; i++)
                {
                    double error = 1 - Similarity(_history[i - lag], _history[i]);
                    peak = Math.Max(peak, error);
                    errors += error;
                }
                if (peak <= 0.2 + 1e-12 && errors / (2 * lag) <= Math.Min(0.1, change / 4) + 1e-12)
                    return lag * cadence;
            }
            return 0;
        }
    }
}
