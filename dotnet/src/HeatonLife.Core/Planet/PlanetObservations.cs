using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A single cell of the projected planetary surface at the displayed year.</summary>
    public readonly struct RegionObservation
    {
        public int Cell { get; }
        public long AgeYears { get; }
        public double TemperatureK { get; }
        public double WaterDepthKm { get; }
        public double LiquidAccess { get; }
        public double Biomass { get; }
        public double Knowledge { get; }
        public double StandingWorks { get; }
        public double BuriedWorks { get; }

        internal RegionObservation(int cell, long age, Environment environment, Biosphere state)
        {
            Cell = cell;
            AgeYears = age;
            TemperatureK = environment.temperature_k[cell];
            WaterDepthKm = environment.water_depth_km[cell];
            LiquidAccess = environment.wet[cell];
            double mass = 0;
            foreach (var lineage in state.lineages) mass += lineage.biomass[cell];
            Biomass = mass;
            Knowledge = state.knowledge[cell];
            StandingWorks = state.infrastructure[cell];
            BuriedWorks = state.trace[cell];
        }
    }

    public sealed partial class Engine
    {
        /// <summary>Detach an independent world, including its pending random proposals and interventions.</summary>
        public Engine Fork() => Restore(Snapshot());

        /// <summary>Apply a proposed global control to an independent world at the displayed year.</summary>
        public Engine PreviewIntervention(string control, double value)
        {
            var candidate = Fork();
            candidate.Intervene(control, value);
            return candidate;
        }

        /// <summary>Read the events from a zero-based cursor, in their original execution order.</summary>
        public IReadOnlyList<WorldEvent> EventsSince(int index)
        {
            if (index < 0 || index > events.Count) throw new ArgumentOutOfRangeException(nameof(index));
            var result = new WorldEvent[events.Count - index];
            for (int i = index; i < events.Count; i++) result[i - index] = events[i].Copy();
            return result;
        }

        /// <summary>Read historical observations by deterministic replay. This can take several steps.</summary>
        public Dictionary<string, double> MetricsAt(long year, Func<string?>? shouldStop = null) =>
            year == AgeYears ? Metrics() : RewindTo(year, shouldStop: shouldStop).Metrics();

        /// <summary>Observe a selected region at the displayed year, including its living and buried material.</summary>
        public RegionObservation GetRegion(int cell)
        {
            if (cell < 0 || cell >= config.bands * config.sectors)
                throw new ArgumentOutOfRangeException(nameof(cell));
            var state = View();
            return new RegionObservation(cell, AgeYears, EnvironmentAt(state, AgeYears), state);
        }
    }
}
