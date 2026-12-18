using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsFoodWeb
    {
        // A casualty leaves an observed local ceiling, shared by successive or overlapping injuries.
        private sealed partial class RecoveringPlants
        {
            internal double Ceiling, AnchorStock, LastStock, Rate;
            internal long AnchorYear, LastYear;
        }

        private Dictionary<int, RecoveringPlants>? recoveringPlants;
        internal bool PlantRecoverySinceTick { get; private set; }
        private readonly List<int> finishedPlantRecovery = new();

        private void RecordPlantLoss(int region, double before, double after, long yearOfLoss, long clearYear)
        {
            if (after >= before) return;
            if (after < viableStock)
            {
                recoveringPlants?.Remove(region);
                return;
            }
            PlantRecoverySinceTick = true;
            recoveringPlants ??= new();
            if (!recoveringPlants.TryGetValue(region, out var cell))
                recoveringPlants.Add(region, cell = new RecoveringPlants());
            cell.Ceiling = Math.Max(cell.Ceiling, before);
            cell.AnchorYear = Math.Max(cell.AnchorYear, clearYear);
            cell.AnchorStock = cell.LastStock = after;
            cell.LastYear = yearOfLoss;
            cell.Rate = -1;
        }

        internal void HoldPlantRecovery(long until, Dictionary<int, double>? footprint = null)
        {
            if (recoveringPlants == null || Shore == null) return;
            foreach (var entry in recoveringPlants)
            {
                if (footprint != null && (!footprint.TryGetValue(entry.Key, out double weight) || weight <= 0)) continue;
                var cell = entry.Value;
                cell.AnchorYear = cell.LastYear = Math.Max(cell.AnchorYear, until);
                cell.AnchorStock = cell.LastStock = Shore.Plants.Population.Stock[entry.Key];
                cell.Rate = -1;
            }
        }

        private double LocalPlantRecoveryRate(int region, PlanetsHabitat habitat)
        {
            if (DepthAt(region) > 0) return 0;
            double temperature = habitat.LocalTemperature(regionBand[region], region);
            double flux = initialFlux * (1 + brightening * habitat.SampledTick);
            double lightShare = Math.Clamp(light[region] * flux, 0, 1);
            double water = Math.Clamp(habitat.SurfaceWaterInventory / .15, 0, 1);
            double warmth = Math.Clamp((temperature - 271) / 13, 0, 1) *
                Math.Clamp((360 - temperature) / 35, 0, 1) *
                Math.Clamp((habitat.SampleBoilingPoint - temperature) / 5, 0, 1);
            return .30 * lightShare * water * warmth;
        }

        // Integrate r * min(B, K/4) until the surviving patch fills its former footprint.
        // Reading an intermediate year does not change the starting point of the next projection.
        private static double RecoveredStock(RecoveringPlants cell, long year)
        {
            long years = year - cell.AnchorYear;
            if (years <= 0 || cell.Rate <= 0) return cell.AnchorStock;
            double stock = cell.AnchorStock, quarter = .25 * cell.Ceiling;
            double grown;
            if (stock < quarter)
            {
                double reachQuarter = DetMath.Log(quarter / stock) / cell.Rate;
                grown = years < reachQuarter ? stock * DetMath.Exp(cell.Rate * years) :
                    quarter * (1 + cell.Rate * (years - reachQuarter));
            }
            else grown = stock + quarter * cell.Rate * years;
            return Math.Min(cell.Ceiling, grown);
        }

        internal void ProjectPlantRecovery(long year, PlanetsHabitat habitat)
        {
            if (recoveringPlants == null || Shore == null) return;
            var pop = Shore.Plants.Population;
            bool changed = false;
            finishedPlantRecovery.Clear();
            foreach (var entry in recoveringPlants)
            {
                int i = entry.Key;
                var cell = entry.Value;
                double stock = pop.Stock[i];
                if (!pop.Present[i] || stock <= 0 || stock >= cell.Ceiling)
                {
                    finishedPlantRecovery.Add(i);
                    continue;
                }
                double rate = LocalPlantRecoveryRate(i, habitat);
                if (cell.Rate != rate || stock != cell.LastStock)
                {
                    cell.AnchorYear = Math.Max(cell.AnchorYear, cell.LastYear);
                    cell.AnchorStock = stock;
                    cell.Rate = rate;
                }
                cell.LastYear = year;
                cell.LastStock = RecoveredStock(cell, year);
                if (cell.LastStock != stock)
                {
                    pop.Stock[i] = cell.LastStock;
                    changed = true;
                }
                if (cell.LastStock >= cell.Ceiling) finishedPlantRecovery.Add(i);
            }
            foreach (int region in finishedPlantRecovery) recoveringPlants.Remove(region);
            if (recoveringPlants.Count == 0) recoveringPlants = null;
            if (changed) RefreshStockCensus(pop);
        }

        internal void EndPlantRecovery()
        {
            recoveringPlants = null;
            PlantRecoverySinceTick = false;
        }
    }
}
