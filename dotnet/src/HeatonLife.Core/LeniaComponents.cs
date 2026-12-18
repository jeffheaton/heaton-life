using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>A connected body in a plane or volume (spec/lenia-behavior.md and spec/lenia-volume-search.md).</summary>
    public readonly struct LeniaComponent
    {
        public int Id { get; }
        public int Area { get; }

        internal LeniaComponent(int id, int area)
        {
            Id = id;
            Area = area;
        }
    }

    /// <summary>
    /// Label each sample in scan order, then assign persistent IDs by largest overlap
    /// (spec/lenia-behavior.md). Reuse the queue and both label planes between observations.
    /// </summary>
    internal sealed class LeniaComponents
    {
        private readonly int _width, _height, _depth;
        private int[] _labels, _previous;
        private readonly int[] _queue;
        private readonly List<int> _areas = new List<int>();
        private readonly List<(int Count, int Id, int Index)> _edges = new List<(int, int, int)>();
        private readonly Dictionary<int, int> _overlap = new Dictionary<int, int>();
        private readonly Dictionary<int, int> _successors = new Dictionary<int, int>();
        private readonly HashSet<int> _assigned = new HashSet<int>();
        private readonly List<int> _merged = new List<int>();
        private int _nextId;

        internal LeniaComponents(int width, int height, int depth = 1)
        {
            _width = width;
            _height = height;
            _depth = depth;
            _labels = new int[checked(width * height * depth)];
            _previous = new int[_labels.Length];
            _queue = new int[_labels.Length];
            _nextId = 1;
        }

        internal ReadOnlySpan<int> Labels => _previous;

        internal void Reset()
        {
            Array.Clear(_previous, 0, _previous.Length);
            _nextId = 1;
        }

        internal void Measure(ReadOnlySpan<double> field, LeniaSample sample)
        {
            _edges.Clear();
            _areas.Clear();
            _assigned.Clear();
            _successors.Clear();
            _merged.Clear();
            Array.Clear(_labels, 0, _labels.Length);

            // Count overlaps during flood fill, before replacing provisional labels by IDs.
            for (int i = 0; i < field.Length; ++i)
            {
                if (field[i] <= sample.Threshold || _labels[i] != 0) continue;
                int index = _areas.Count;
                _overlap.Clear();
                _areas.Add(Flood(i, index + 1, field, sample.Threshold, sample.Topology == "wall"));
                if (_overlap.Count > 1) _merged.Add(index);
                foreach (var link in _overlap)
                {
                    _edges.Add((link.Value, link.Key, index));
                    _successors.TryGetValue(link.Key, out int count);
                    _successors[link.Key] = count + 1;
                }
            }

            // Ties favor the smaller prior ID, then the earlier new scan index.
            _edges.Sort((a, b) =>
            {
                int order = b.Count.CompareTo(a.Count);
                if (order != 0) return order;
                return a.Id == b.Id ? a.Index.CompareTo(b.Index) : a.Id.CompareTo(b.Id);
            });
            var bodies = new LeniaComponent[_areas.Count];
            foreach (var edge in _edges)
            {
                if (bodies[edge.Index].Id == 0 && _assigned.Add(edge.Id))
                    bodies[edge.Index] = new LeniaComponent(edge.Id, _areas[edge.Index]);
            }
            for (int i = 0; i < bodies.Length; ++i)
                if (bodies[i].Id == 0) bodies[i] = new LeniaComponent(_nextId++, _areas[i]);

            if (bodies.Length > 0) sample.Components = Array.AsReadOnly(bodies);
            if (_edges.Count > _successors.Count)
            {
                var split = new List<int>();
                foreach (var pair in _successors)
                    if (pair.Value > 1) split.Add(pair.Key);
                split.Sort();
                sample.Splits = split.AsReadOnly();
            }
            if (_merged.Count > 0)
            {
                var merged = new int[_merged.Count];
                for (int i = 0; i < merged.Length; ++i) merged[i] = bodies[_merged[i]].Id;
                Array.Sort(merged);
                sample.Merges = Array.AsReadOnly(merged);
            }

            for (int i = 0; i < _labels.Length; ++i)
                if (_labels[i] != 0) _labels[i] = bodies[_labels[i] - 1].Id;
            (_previous, _labels) = (_labels, _previous);
        }

        private int Flood(int start, int label, ReadOnlySpan<double> field, double threshold, bool wall)
        {
            int end = 1;
            _queue[0] = start;
            _labels[start] = label;
            for (int cursor = 0; cursor < end; ++cursor)
            {
                int i = _queue[cursor];
                int oldId = _previous[i];
                if (oldId != 0)
                {
                    _overlap.TryGetValue(oldId, out int count);
                    _overlap[oldId] = count + 1;
                }
                int x = i % _width, y = i / _width % _height, z = i / (_width * _height);
                int extent = _depth == 1 ? 0 : 1;
                for (int dz = -extent; dz <= extent; ++dz)
                {
                    if (wall && (uint)(z + dz) >= _depth) continue;
                    int plane = (z + dz + _depth) % _depth * _height * _width;
                    for (int dy = -1; dy <= 1; ++dy)
                    {
                        if (wall && (uint)(y + dy) >= _height) continue;
                        int row = plane + (y + dy + _height) % _height * _width;
                        for (int dx = -1; dx <= 1; ++dx)
                        {
                            if (wall && (uint)(x + dx) >= _width) continue;
                            int next = row + (x + dx + _width) % _width;
                            if (_labels[next] != 0 || field[next] <= threshold) continue;
                            _labels[next] = label;
                            _queue[end++] = next;
                        }
                    }
                }
            }
            return end;
        }
    }
}
