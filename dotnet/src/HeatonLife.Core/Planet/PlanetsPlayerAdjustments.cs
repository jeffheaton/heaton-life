using System;
using System.Collections.Generic;
using System.Linq;

namespace HeatonLife.Planet
{
    /// <summary>Water depth is expressed as km averaged over the planet, sea levels as elevation in km.</summary>
    public sealed class PlanetsWaterPreview
    {
        public double InventoryBefore { get; internal set; }
        public double InventoryAfter { get; internal set; }
        public double WaterlineBefore { get; internal set; }
        public double WaterlineAfter { get; internal set; }
        public int FloodedRegions { get; internal set; }
        public int ExposedRegions { get; internal set; }
    }

    /// <summary>Observation after the first ecology update following delivery. Inventory can also change through trade and production.</summary>
    public sealed partial class PlanetsGiftFollowUp
    {
        public PlanetsPlayerAction Gift { get; }
        public long Year { get; }
        public bool Inhabited { get; }
        public int Region { get; }
        public double Remaining { get; }
        public double PowerConsumed { get; }
        internal PlanetsGiftFollowUp(PlanetsPlayerAction gift, long year, PlanetsSettlement? site)
        {
            Gift = gift; Year = year; Inhabited = site != null; Region = site?.Region ?? gift.Region;
            Remaining = site?.SupplyInventory(gift.Kind.Substring(5)) ?? 0;
            PowerConsumed = site?.Industry.PowerConsumed ?? 0;
        }
    }

    public sealed partial class PlanetsPlayerAction
    {
        internal bool IsGift => Kind == "gift_food" || Kind == "gift_ore" || Kind == "gift_spare_parts";
        internal bool IsCrossing => Kind == "land_bridge" || Kind == "sea_channel";
        internal bool IsAdjustment => IsExchange || IsCrossing || IsGift || Kind == "set_water_relief" || Kind == "adjust_sunlight" || Kind == "adjust_water";
        internal int? RecordedPercent, RecordedSpecies;
        internal long? RecordedDuration;
        public int Percent => RecordedPercent ?? 0;
        public int SpeciesId => RecordedSpecies ?? 0;
        public long DurationYears => RecordedDuration ?? 0;
        public string? RecipientName { get; internal set; }
        /// <summary>Brightness multiplier, global-equivalent water depth, or the fraction of local storage occupied.</summary>
        public double Before { get; internal set; }
        public double After { get; internal set; }

        internal static bool ValidRecipient(string? name) =>
            name == null || (name.Length <= 256 && !string.IsNullOrWhiteSpace(name));

        internal static bool ValidPercent(string kind, int percent)
        {
            int minimum = kind == "adjust_sunlight" ? -90 : kind == "adjust_water" ? -100 : 1;
            return percent >= minimum && percent <= 100 && percent != 0;
        }

        internal bool ValidAdjustmentFields(bool enabled)
        {
            if (IsExchange) return enabled;
            if (Kind == "set_water_relief") return enabled && (RecordedPercent == 0 || RecordedPercent == 100) &&
                !RecordedSpecies.HasValue && !RecordedDuration.HasValue && RecipientName == null;
            if (IsCrossing && !enabled) return false;
            if (!IsAdjustment || IsCrossing)
                return !RecordedPercent.HasValue && !RecordedSpecies.HasValue && !RecordedDuration.HasValue && RecipientName == null;
            return enabled && RecordedPercent.HasValue && ValidPercent(Kind, Percent) &&
                (IsGift ? SpeciesId > 0 && ValidRecipient(RecipientName) : !RecordedSpecies.HasValue && RecipientName == null) &&
                (!RecordedDuration.HasValue || (Kind == "adjust_sunlight" && DurationYears > 0 && DurationYears <= Engine.MaxYear - Year));
        }
    }

    public sealed partial class PlanetsSession
    {
        public double SunlightMultiplier => World.SunlightMultiplier;
        public double SurfaceWaterInventory => World.SurfaceWaterInventory;
        public PlanetsPlayerAction AdjustSunlight(int percent, long durationYears = 0) => World.AdjustSunlight(percent, durationYears);
        public PlanetsWaterPreview PreviewWater(int percent) => World.PreviewWater(percent);
        public PlanetsPlayerAction AdjustWater(int percent) => World.AdjustWater(percent);
        public PlanetsPlayerAction GiveSettlementSupplies(int speciesId, int region, string resource, int percent,
            string? recipientName = null) => World.GiveSettlementSupplies(speciesId, region, resource, percent, recipientName);
    }

    public sealed partial class PlanetsEcology
    {
        private List<(PlanetsPlayerAction gift, PlanetsSettlement recipient)>? pendingGifts;
        private List<PlanetsGiftFollowUp>? giftFollowUps;
        public IReadOnlyList<PlanetsGiftFollowUp> GiftFollowUps =>
            giftFollowUps == null ? Array.Empty<PlanetsGiftFollowUp>() : giftFollowUps.AsReadOnly();
        private long sunlightEndYear;
        private double lastingSunlight = 1;
        private List<PlanetsPlayerAction>? sunlightRestorations;
        public IReadOnlyList<PlanetsPlayerAction> SunlightRestorations =>
            sunlightRestorations == null ? Array.Empty<PlanetsPlayerAction>() : sunlightRestorations.AsReadOnly();
        public double SunlightMultiplier => habitat.SunlightMultiplier;
        public double SurfaceWaterInventory => habitat.SurfaceWaterInventory;

        private void ApplySurfaceForcing(double sunlight, double water, bool updateShore)
        {
            habitat.SetSurfaceForcing(sunlight, water);
            FoodWeb?.RefreshSurfaceForcing(habitat, updateShore);
            ResetSettlementFood(AgeYears);
            BeginSettlementObservations(AgeYears);
            RecordDisasterClimate(AgeYears);
        }

        internal PlanetsPlayerAction AdjustSunlight(int percent, long durationYears)
        {
            const string kind = "adjust_sunlight";
            if (!PlanetsPlayerAction.ValidPercent(kind, percent)) throw new ArgumentOutOfRangeException(nameof(percent));
            if (durationYears < 0 || durationYears > Engine.MaxYear - AgeYears)
                throw new ArgumentOutOfRangeException(nameof(durationYears));
            double before = SunlightMultiplier;
            double after = Math.Max(.01, Math.Min(8, before * (1 + percent / 100.0)));
            if (after == before) throw PlanetsPlayerAction.Unavailable("Stellar brightness is already at this limit.");
            ApplySurfaceForcing(after, SurfaceWaterInventory, false);
            sunlightEndYear = durationYears > 0 ? AgeYears + durationYears : 0;
            if (durationYears == 0) lastingSunlight = after;
            var action = new PlanetsPlayerAction
            {
                Kind = kind,
                Year = AgeYears,
                Region = -1,
                RecordedPercent = percent,
                RecordedDuration = durationYears > 0 ? durationYears : (long?)null,
                Before = before,
                After = after
            };
            PlayerActions.Add(action);
            return action;
        }

        private void RestoreSunlight()
        {
            double before = SunlightMultiplier;
            sunlightEndYear = 0;
            ApplySurfaceForcing(lastingSunlight, SurfaceWaterInventory, false);
            (sunlightRestorations ??= new List<PlanetsPlayerAction>()).Add(new PlanetsPlayerAction
            {
                Kind = "sunlight_restored",
                Year = AgeYears,
                Region = -1,
                Before = before,
                After = lastingSunlight
            });
        }

        internal PlanetsWaterPreview PreviewWater(int percent)
        {
            if (!PlanetsPlayerAction.ValidPercent("adjust_water", percent)) throw new ArgumentOutOfRangeException(nameof(percent));
            double before = SurfaceWaterInventory;
            double after = before == 0 && percent > 0 ? .1 * percent / 100.0 : before * (1 + percent / 100.0);
            after = Math.Max(0, Math.Min(Math.Max(10, before), after));
            return FoodWeb!.PreviewWater(before, after);
        }

        internal PlanetsPlayerAction AdjustWater(int percent)
        {
            var preview = PreviewWater(percent);
            if (preview.InventoryBefore == preview.InventoryAfter)
                throw PlanetsPlayerAction.Unavailable("The water inventory is already at this limit.");
            ApplySurfaceForcing(SunlightMultiplier, preview.InventoryAfter, true);
            var action = new PlanetsPlayerAction
            {
                Kind = "adjust_water",
                Year = AgeYears,
                Region = -1,
                RecordedPercent = percent,
                Before = preview.InventoryBefore,
                After = SurfaceWaterInventory
            };
            PlayerActions.Add(action);
            return action;
        }

        internal PlanetsPlayerAction GiveSettlementSupplies(int speciesId, int region, string resource, int percent, string? recipientName)
        {
            string kind = "gift_" + resource;
            var action = new PlanetsPlayerAction
            {
                Kind = kind,
                Year = AgeYears,
                Region = region,
                RecordedPercent = percent,
                RecordedSpecies = speciesId,
                RecipientName = recipientName
            };
            if (!action.IsGift) throw new ArgumentException("Choose food, ore, or spare parts.", nameof(resource));
            if (!PlanetsPlayerAction.ValidPercent(kind, percent)) throw new ArgumentOutOfRangeException(nameof(percent));
            if (!PlanetsPlayerAction.ValidRecipient(recipientName)) throw new ArgumentException("Invalid recipient name.", nameof(recipientName));
            if (speciesId <= 0) throw new ArgumentOutOfRangeException(nameof(speciesId));
            if (FoodWeb == null || (uint)region >= (uint)FoodWeb.RegionCount) throw new ArgumentOutOfRangeException(nameof(region));
            var site = FoodWeb.Societies?.Settlements.FirstOrDefault(s => s.Region == region && s.SpeciesId == speciesId);
            if (site == null || FoodWeb.RegionInhabitants(site) <= 0)
                throw PlanetsPlayerAction.Unavailable("There is no inhabited settlement of that species in this region.");
            (action.Before, action.After) = site.ReceiveSupplies(resource, percent / 100.0);
            if (resource == "food") ResetSettlementFood(AgeYears);
            BeginSettlementObservations(AgeYears);
            PlayerActions.Add(action);
            (pendingGifts ??= new List<(PlanetsPlayerAction, PlanetsSettlement)>()).Add((action, site));
            return action;
        }

        private void ObserveGiftRecipients(long year)
        {
            var web = FoodWeb!;
            var sites = web.Societies!.Settlements;
            giftFollowUps ??= new List<PlanetsGiftFollowUp>();
            foreach (var (gift, recipient) in pendingGifts!)
            {
                // Plate movement can carry the community into a different grid cell.
                bool inhabited = sites.Contains(recipient) && web.RegionInhabitants(recipient) > 0;
                giftFollowUps.Add(new PlanetsGiftFollowUp(gift, year, inhabited ? recipient : null));
            }
            pendingGifts = null;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private double WaterlineForInventory(double inventory) =>
            editedHeightsSorted != null ? SurfaceTerrain.Waterline(editedHeightsSorted, inventory) :
                drift?.Mobile == true ? drift.Sea(inventory) : terrain.Waterline(inventory);

        internal PlanetsWaterPreview PreviewWater(double before, double after)
        {
            double sea = WaterlineForInventory(after);
            var preview = new PlanetsWaterPreview
            {
                InventoryBefore = before,
                InventoryAfter = after,
                WaterlineBefore = waterline,
                WaterlineAfter = sea
            };
            foreach (double height in elevation)
            {
                if (height >= waterline && height < sea) preview.FloodedRegions++;
                if (height < waterline && height >= sea) preview.ExposedRegions++;
            }
            return preview;
        }

        internal void RefreshSurfaceForcing(PlanetsHabitat climate, bool updateShore)
        {
            initialFlux = formationFlux * climate.SunlightMultiplier;
            climate.BandSurfaceShare.CopyTo(exposed);
            if (updateShore)
            {
                waterline = WaterlineForInventory(climate.SurfaceWaterInventory);
                RefreshCrossings();
            }
        }
    }

    public sealed partial class PlanetsSettlement
    {
        internal double SupplyInventory(string resource) =>
            resource == "food" ? HouseholdFood : Industry.SupplyInventory(resource);
        internal (double before, double after) ReceiveSupplies(string resource, double amount)
        {
            if (resource != "food") return Industry.ReceiveSupplies(resource, amount);
            double before = HouseholdFood;
            double after = Math.Min(1, before + amount);
            if (after <= before) throw PlanetsPlayerAction.Unavailable("The settlement already has a full store of these supplies.");
            HouseholdFood = after;
            return (before, after);
        }
    }

    public sealed partial class PlanetsIndustry
    {
        internal double SupplyInventory(string resource) =>
            resource == "ore" ? ore : maintenance?.SpareParts ?? 0;

        internal (double before, double after) ReceiveSupplies(string resource, double amount)
        {
            double before = SupplyInventory(resource);
            double after = Math.Min(1, before + amount);
            if (after <= before) throw PlanetsPlayerAction.Unavailable("The settlement already has a full store of these supplies.");
            if (resource == "ore") { ClearServiceBudget(); ore = after; }
            else (maintenance ??= new PlanetsWorkshopMaintenance()).SpareParts = after;
            return (before, after);
        }
    }
}
