using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsEcology
    {
        private double NaturalFreshwater(int region, long at)
        {
            int band = FoodWeb!.ClimateBand(region);
            return Math.Clamp(habitat.BandHabitat[band] * habitat.BandSurfaceShare[band] * DroughtWaterAt(region, at), 0, 1);
        }

        private double LandscapeFreshwater(int region, long at) =>
            Math.Clamp(NaturalFreshwater(region, at) + FoodWeb!.DivertedWaterAt(region), 0, 1);

        internal double AvailableFreshwater(int region, long at)
        {
            double local = LandscapeFreshwater(region, at);
            return Math.Clamp(local + StoredWaterForHouseholds(region, at, local) + FoodWeb!.CivilDrinkingWaterAt(region), 0, 1);
        }

        private double FreshwaterFlow(PlanetsPlayerAction action, long at)
        {
            var web = FoodWeb!;
            if (web.DepthAt(action.Region) > 0 || web.DepthAt(action.TargetRegion) > 0) return 0;
            return Math.Min(LandscapeFreshwater(action.Region, at) * action.Percent / 100,
                1 - LandscapeFreshwater(action.TargetRegion, at));
        }

        private void TransferFreshwater(int source, int target, double amount, bool drinkingOnly = false)
        {
            FoodWeb!.ChangeDivertedWater(source, -amount, drinkingOnly);
            FoodWeb.ChangeDivertedWater(target, amount, drinkingOnly);
        }

        private void RefreshWaterDiversions(long at)
        {
            var web = FoodWeb!;
            web.ClearDivertedWater();
            if (exchanges == null) { RefreshCivilWater(at); RefreshNeighborWater(at); return; }
            foreach (var r in exchanges)
            {
                var a = r.Action;
                if (a.Kind != "divert_freshwater") continue;
                double q = FreshwaterFlow(a, at);
                if (r.WaterControl == "contested") q *= .5;
                else if (r.WaterControl == "shared")
                    q = Math.Min(q, Math.Max(0, LandscapeFreshwater(a.Region, at) - BasicFreshwater));
                if (q <= 1e-12) q = 0;
                TransferFreshwater(a.Region, a.TargetRegion, q);
                r.Amount = q; r.Active = q > 0; r.LastYear = at;
                if (r.WaterControl == "shared")
                    r.Status = r.Active ? "The agreement reserves upstream drinking water and sends the available surplus downstream." :
                        "The agreement reserves the available upstream water for drinking.";
                else if (r.WaterControl == "contested" && r.Active)
                    r.Status = "The freshwater dispute has cut the diversion's normal flow in half.";
                else
                    r.Status = r.Active ? "Freshwater is flowing from the source to the receiving land." :
                        "Flow is paused because the source, destination, or coastline changed.";
            }
            RefreshCivilWater(at);
            RefreshNeighborWater(at);
            foreach (var r in exchanges)
                if (r.Action.Kind == "divert_freshwater")
                {
                    r.SourceWater = AvailableFreshwater(r.Action.Region, at);
                    r.TargetWater = AvailableFreshwater(r.Action.TargetRegion, at);
                }
            ObserveDiversionStocks();
        }

        private void ObserveDiversionStocks()
        {
            var shore = FoodWeb!.Shore;
            if (shore == null) return;
            foreach (var r in exchanges!)
            {
                if (r.Action.Kind != "divert_freshwater") continue;
                r.SourceStock = shore.Plants.Population.BiomassAt(r.Action.Region);
                r.TargetStock = shore.Plants.Population.BiomassAt(r.Action.TargetRegion);
                r.SourceGrazers = shore.Grazers.Population.BiomassAt(r.Action.Region);
                r.TargetGrazers = shore.Grazers.Population.BiomassAt(r.Action.TargetRegion);
            }
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        internal Action<long>? RefreshWaterDiversions;
        private Dictionary<int, double>? divertedWater, civilDrinkingWater;
        internal int ClimateBand(int region) => regionBand[region];
        internal void ClearDivertedWater()
        {
            divertedWater?.Clear();
            civilDrinkingWater?.Clear();
        }

        internal double CivilDrinkingWaterAt(int region) =>
            civilDrinkingWater != null && civilDrinkingWater.TryGetValue(region, out double water) ? water : 0;
        internal double DivertedWaterAt(int region) => divertedWater != null &&
            divertedWater.TryGetValue(region, out double water) ? water : 0;
        internal void ChangeDivertedWater(int region, double delta, bool drinkingOnly = false)
        {
            var ledger = drinkingOnly ? (civilDrinkingWater ??= new()) : (divertedWater ??= new());
            ledger[region] = ledger.TryGetValue(region, out double current) ? current + delta : delta;
        }
        internal bool PracticeHarvest(PlanetsSettlement target, bool land, double pupils)
        {
            var crop = land ? Shore!.Plants.Population : Algae;
            int i = target.Region;
            double sample = Math.Min(.01 * target.Stock, .10 * Math.Max(0, crop.Stock[i] - viableStock));
            if (sample < .10 * pupils) return false;
            crop.Stock[i] -= sample;
            double seed = Math.Min(.5 * sample, Math.Max(0, .4 * target.Stock - target.Nursery));
            double harvest = sample - seed;
            target.Nursery += seed;
            target.Reserve += GrazingYield * harvest;
            target.ManagedHarvest = Math.Max(target.ManagedHarvest, harvest);
            target.ProductiveHarvests = Math.Min(2, target.ProductiveHarvests + 1);
            target.ManagedCrop = land;
            return true;
        }

        internal bool CanPracticeExchange(PlanetsSettlement target, string skill, bool land)
        {
            int i = target.Region;
            if (skill == "farming")
                return land == (DepthAt(i) <= 0) &&
                    (land ? Shore?.Plants.Population.BiomassAt(i) ?? 0 : Algae.BiomassAt(i)) > viableStock;
            if (target.Industry.OreInventory > 0) return true;
            double low = elevation[i], high = elevation[i];
            foreach (int n in neighbors[i]) { low = Math.Min(low, elevation[n]); high = Math.Max(high, elevation[n]); }
            return high - low > .025;
        }
    }
}
