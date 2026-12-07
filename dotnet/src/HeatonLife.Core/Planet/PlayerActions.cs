using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed class PulsePreview
    {
        public int cell, cells;
        public double fraction, surface_fraction, available_rock, released;
    }

    public sealed class InterventionComparison
    {
        public long year;
        public WorldEvent action = new WorldEvent();
        public InhabitantComparison[] inhabitants = Array.Empty<InhabitantComparison>();
        public Dictionary<string, double> played = new(), untouched = new(), difference = new();
    }

    public sealed partial class Engine
    {
        private IEnumerable<(int cell, double weight)> PulseFootprint(int center) => Spatial.Footprint(config, center);

        private PulsePreview PlanRegionalPulse(int cell, double fraction, List<(int cell, double amount)>? transfers)
        {
            if (!HasTerrainReference(ModelVersion)) throw new ArgumentException("Geographic pulses require model 0.5.0");
            if (cell < 0 || cell >= bio.rock.Length) throw new ArgumentOutOfRangeException(nameof(cell));
            if (!(fraction >= 0 && fraction <= 1)) throw new ArgumentOutOfRangeException(nameof(fraction));
            var rock = View().rock;
            var preview = new PulsePreview { cell = cell, fraction = fraction, surface_fraction = 1.0 / 32 };
            foreach (var (i, weight) in PulseFootprint(cell))
            {
                double available = rock[i] * weight;
                double amount = rock[i] - (rock[i] - available * fraction);
                preview.cells++;
                preview.available_rock += available;
                preview.released += amount;
                if (amount > 0) transfers?.Add((i, amount));
            }
            preview.available_rock /= rock.Length;
            preview.released /= rock.Length;
            return preview;
        }

        public PulsePreview PreviewRegionalPulse(int cell, double fraction = 0.25) =>
            PlanRegionalPulse(cell, fraction, null);

        public PulsePreview RegionalPulse(int cell, double fraction = 0.25)
        {
            var transfers = new List<(int cell, double amount)>();
            var preview = PlanRegionalPulse(cell, fraction, transfers);
            if (transfers.Count == 0) return preview;
            if (AgeYears > anchor) Accept(AgeYears, false);
            foreach (var (i, amount) in transfers)
            {
                bio.rock[i] -= amount;
                bio.resource[i] += amount;
            }
            Record("regional_pulse", "EXT", cell, "rock_to_resource", preview.available_rock,
                   preview.available_rock - preview.released, fraction);
            return preview;
        }

        private Dictionary<string, double> ComparisonMeasures(WorldEvent action)
        {
            var metrics = Metrics();
            var values = new Dictionary<string, double>();
            foreach (var key in new[] { "temperature_mean_k", "mean_liquid_access", "rock", "resource",
                                        "biomass", "diversity", "occupied_fraction", "built_fraction", "trace" })
                values[key] = metrics[key];
            if (HasSpecies(ModelVersion))
                foreach (var key in new[] { "intelligent_species", "intelligent_population", "active_civilizations" })
                    values[key] = metrics[key];
            if (action.kind == "regional_pulse" || action.kind == "geological_pulse" || action.kind == "chicxulub_impact")
            {
                var state = View();
                double weightSum = 0, biomass = 0, resource = 0;
                var sites = action.kind == "regional_pulse"
                    ? PulseFootprint(action.cell) : new[] { (cell: action.cell, weight: 1.0) };
                foreach (var (i, weight) in sites)
                {
                    weightSum += weight;
                    double localMass = 0;
                    foreach (var lineage in state.lineages) localMass += lineage.biomass[i];
                    biomass += weight * localMass;
                    resource += weight * state.resource[i];
                }
                values["local_biomass"] = biomass / weightSum;
                values["local_resource"] = resource / weightSum;
            }
            return values;
        }

        public InterventionComparison UntouchedComparison(Func<string?>? shouldStop = null)
        {
            var action = events.FindLast(e => e.rule == "EXT");
            if (action == null) throw new ArgumentException("Make an intervention before comparing its outcome.");
            var control = ReplayTo(AgeYears, false, shouldStop, action);
            var played = ComparisonMeasures(action);
            var untouched = control.ComparisonMeasures(action);
            var differences = new Dictionary<string, double>();
            foreach (var item in played) differences.Add(item.Key, item.Value - untouched[item.Key]);
            return new InterventionComparison
            {
                year = AgeYears,
                action = action.Copy(),
                played = played,
                untouched = untouched,
                difference = differences,
                inhabitants = CompareInhabitants(control)
            };
        }
    }
}
