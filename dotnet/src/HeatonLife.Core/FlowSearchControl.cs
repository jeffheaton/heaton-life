using System;
using System.Collections.Generic;

namespace HeatonLife
{
    /// <summary>Immutable auxiliary start for extended trials (spec/lenia-flow-search.md).</summary>
    internal sealed class FlowSearchControl
    {
        private readonly double[] _environment;
        private readonly FlowEvent[] _events;
        private readonly int _wallOffset, _cells, _open;
        internal FlowTransport Transport { get; }

        internal FlowSearchControl(FlowLenia source)
        {
            Transport = source.Transport;
            _cells = source.Width * source.Height;
            _wallOffset = source.Parameters.Length;
            if ((long)source.State.Length + _wallOffset + 2L * _cells + 2 > 4194304)
                throw new ArgumentException("Flow control exceeds the portable experiment limit.", nameof(source));
            _environment = source.CopyEnvironment();
            foreach (double wall in source.Walls) if (wall == 0) _open++;
            _events = new FlowEvent[source.Events.Count];
            for (int i = 0; i < _events.Length; i++) _events[i] = source.Events[i];
        }

        // Only used when the selected plane is empty. Retain row-major indexing.
        internal int OpenIndex(uint draw)
        {
            if (_open == 0) return -1;
            int rank = (int)(draw % (uint)_open);
            if (_open == _cells) return rank;
            int i = 0;
            while (_environment[_wallOffset + i] != 0 || rank-- > 0) i++;
            return i;
        }

        internal void ReserveNoiseSeeds(HashSet<uint> used)
        {
            foreach (var e in _events) if (e.Kind == "noise") used.Add(e.Seed);
        }

        internal FlowLenia Open(LeniaSearchRecipe recipe, LeniaRule rule, ReadOnlySpan<double> density)
        {
            // First bind the original maps to the original field, then match the
            // complete sparse edit against this baseline exactly once.
            var world = new FlowLenia(recipe.Width, recipe.Height, rule, recipe.Theta!.Value,
                recipe.Initial, Transport, startGeneration: recipe.Generation, seed: recipe.WorldSeed);
            world.RestoreEnvironment(_environment);
            world.SetStart(density, recipe.Generation);
            world.Reset();
            foreach (var e in _events) world.Schedule(e);
            return world;
        }
    }
}
