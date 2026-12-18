using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A decision over a running diversion and its two participating settlements (spec/planets.md).</summary>
    public sealed partial class PlanetsWaterDisputeEvent
    {
        public long Year { get; }
        public long StartedYear { get; }
        public string Phase { get; }
        public string Reason { get; }
        public string Control { get; }
        public int SourceRegion { get; }
        public int TargetRegion { get; }
        public int SourceCivilizationId { get; }
        public int TargetCivilizationId { get; }
        public double SourceDomesticWater { get; }
        public double TargetDomesticWater { get; }
        public int SourceOutsideRegion { get; }
        public int TargetOutsideRegion { get; }
        public int SourceOutsideCivilizationId { get; }
        public int TargetOutsideCivilizationId { get; }
        public double SourceOutsideWater { get; }
        public double TargetOutsideWater { get; }
        public double? SharedSourceAccess { get; }
        public double? SharedTargetAccess { get; }
        public double SourceBeforeDecision { get; }
        public double TargetBeforeDecision { get; }
        public double RequestedReturn { get; }
        public double Flow { get; }
        public double SourceAccess { get; }
        public double TargetAccess { get; }
        public long Deaths { get; }
        public long MovedOut { get; }
        public long MovedIn { get; }

        internal PlanetsWaterDisputeEvent(long year, PlanetsWaterClaim claim, string phase, string reason,
            double sourceWater, double targetWater)
        {
            Year = year; StartedYear = claim.Started; Phase = phase; Reason = reason; Control = claim.Route.WaterControl;
            SourceRegion = claim.Route.Action.Region; TargetRegion = claim.Route.Action.TargetRegion;
            SourceCivilizationId = claim.Source.CivilizationId; TargetCivilizationId = claim.Target.CivilizationId;
            SourceDomesticWater = claim.SourceDomesticWater; TargetDomesticWater = claim.TargetDomesticWater;
            SourceOutsideRegion = claim.SourceOutside.region; TargetOutsideRegion = claim.TargetOutside.region;
            SourceOutsideCivilizationId = claim.SourceOutside.civilization; TargetOutsideCivilizationId = claim.TargetOutside.civilization;
            SourceOutsideWater = claim.SourceOutside.amount; TargetOutsideWater = claim.TargetOutside.amount;
            SharedSourceAccess = claim.SharedSourceAccess; SharedTargetAccess = claim.SharedTargetAccess;
            SourceBeforeDecision = claim.SourceBefore; TargetBeforeDecision = claim.TargetBefore; RequestedReturn = claim.RequestedReturn;
            Flow = claim.Route.Amount; SourceAccess = sourceWater; TargetAccess = targetWater;
            Deaths = claim.Deaths; MovedOut = claim.MovedOut; MovedIn = claim.MovedIn;
        }
    }

    internal sealed partial class PlanetsWaterClaim
    {
        internal readonly PlanetsExchangeRecord Route;
        internal readonly PlanetsSettlement Source, Target;
        internal readonly long Started;
        internal string Phase = "claim", PendingReason = "diversion_shortage";
        internal long Deaths, MovedIn, MovedOut;
        internal (int region, int civilization, double amount) SourceOutside, TargetOutside;
        internal double? SharedSourceAccess, SharedTargetAccess;
        internal double SourceBefore, TargetBefore, RequestedReturn, SourceDomesticWater, TargetDomesticWater;
        internal PlanetsWaterClaim(PlanetsExchangeRecord route, PlanetsSettlement source, PlanetsSettlement target, long year)
        {
            Route = route; Source = source; Target = target; Started = year;
        }

        internal bool Contains(int region, int civilization) =>
            (region == Route.Action.Region && civilization == Source.CivilizationId) ||
            (region == Route.Action.TargetRegion && civilization == Target.CivilizationId);
    }

    public sealed partial class PlanetsEcology
    {
        private readonly List<PlanetsWaterDisputeEvent> waterDisputeHistory = new();
        private readonly List<PlanetsWaterClaim> waterClaims = new();
        public IReadOnlyList<PlanetsWaterDisputeEvent> WaterDisputeHistory => waterDisputeHistory;
        public event Action<PlanetsWaterDisputeEvent>? WaterDisputeObserved;

        private PlanetsSettlement? WaterParty(int region)
        {
            if (FoodWeb!.DepthAt(region) > 0) return null;
            PlanetsSettlement? best = null;
            long largest = 0;
            foreach (var site in FoodWeb.Societies!.Settlements)
            {
                if (site.Region != region || site.CurrentLevel < 1 || site.Stock <= 0) continue;
                long count = FoodWeb.RegionInhabitants(site);
                if (count > 0 && (count > largest || count == largest && (site.CivilizationId < best!.CivilizationId ||
                    site.CivilizationId == best.CivilizationId && site.SpeciesId < best.SpeciesId)))
                {
                    largest = count;
                    best = site;
                }
            }
            return best;
        }

        private bool ClaimantsPresent(PlanetsWaterClaim claim)
        {
            bool Present(PlanetsSettlement site, int region) => site.Region == region && site.CurrentLevel > 0 &&
                FoodWeb!.DepthAt(region) <= 0 && FoodWeb.Societies!.SiteInRegion(site, region) == site &&
                FoodWeb.RegionInhabitants(site) > 0;
            return Present(claim.Source, claim.Route.Action.Region) && Present(claim.Target, claim.Route.Action.TargetRegion);
        }

        private void CountClaimDeaths(PlanetsDroughtSurvival reading)
        {
            foreach (var claim in waterClaims)
                if (claim.Contains(reading.Region, reading.CivilizationId)) claim.Deaths += reading.FoodDeaths + reading.WaterDeaths;
        }

        private void CountClaimMovement(PlanetsSettlementMigration reading)
        {
            foreach (var claim in waterClaims)
            {
                if (claim.Contains(reading.FromRegion, reading.FromCivilizationId)) claim.MovedOut += reading.Individuals;
                if (claim.Contains(reading.ToRegion, reading.ToCivilizationId)) claim.MovedIn += reading.Individuals;
            }
        }

        private void SetWaterControl(PlanetsExchangeRecord route, string control, long year)
        {
            if (route.WaterControl == control) return;
            route.WaterControl = control;
            RefreshWaterDiversions(year);
        }

        // Reflow each proposed agreement through the same water ledger as the actual works.
        // These checks move no households and make no new relief or political decisions.
        private bool BothHaveDrinkingWater(PlanetsWaterClaim claim, long year) =>
            AvailableFreshwater(claim.Route.Action.Region, year) >= BasicFreshwater - MinimumWaterFlow &&
            AvailableFreshwater(claim.Route.Action.TargetRegion, year) >= BasicFreshwater - MinimumWaterFlow;

        private (double source, double target) AssessSharedWater(PlanetsWaterClaim claim, long year)
        {
            SetWaterControl(claim.Route, "shared", year);
            double source = AvailableFreshwater(claim.Route.Action.Region, year);
            double target = AvailableFreshwater(claim.Route.Action.TargetRegion, year);
            claim.SharedSourceAccess = source;
            claim.SharedTargetAccess = target;
            return (source, target);
        }

        private void TrySettleWaterClaim(PlanetsWaterClaim claim, long year)
        {
            SetWaterControl(claim.Route, "existing_diversion", year);
            if (BothHaveDrinkingWater(claim, year))
            {
                claim.Phase = "settled";
                claim.PendingReason = "supply_restored";
                return;
            }
            var shared = AssessSharedWater(claim, year);
            double sourceGain = Math.Min(BasicFreshwater, shared.source) -
                Math.Min(BasicFreshwater, claim.SourceBefore);
            double targetGain = Math.Min(BasicFreshwater, shared.target) -
                Math.Min(BasicFreshwater, claim.TargetBefore);
            if (BothHaveDrinkingWater(claim, year) ||
                sourceGain >= -MinimumWaterFlow && targetGain >= -MinimumWaterFlow &&
                (sourceGain > MinimumWaterFlow || targetGain > MinimumWaterFlow))
            {
                claim.Phase = "settled";
                claim.PendingReason = "shared_access";
                return;
            }
            SetWaterControl(claim.Route, "contested", year);
        }

        private void DecideWaterClaims(long year, HashSet<int> droughtRegions)
        {
            if (exchanges == null || FoodWeb?.Societies == null) return;
            foreach (var route in exchanges)
            {
                var action = route.Action;
                if (action.Kind != "divert_freshwater" || !droughtRegions.Contains(action.Region)) continue;
                var claim = route.WaterClaim;
                double sourceAccess = AvailableFreshwater(action.Region, year);
                bool shortOfWater = sourceAccess < BasicFreshwater - MinimumWaterFlow;
                if (claim == null)
                {
                    if (!shortOfWater || route.Amount <= MinimumWaterFlow || route.WaterControl == "shared") continue;
                    var source = WaterParty(action.Region);
                    var target = WaterParty(action.TargetRegion);
                    if (source == null || target == null || source.CivilizationId == target.CivilizationId) continue;
                    if (waterClaims.Count == 0)
                    {
                        FoodWeb.Societies.DroughtSurvivalObserved += CountClaimDeaths;
                        FoodWeb.Societies.ResidentsMigrated += CountClaimMovement;
                    }
                    claim = new PlanetsWaterClaim(route, source, target, year);
                    waterClaims.Add(claim);
                    route.WaterClaim = claim;
                }
                claim.SourceDomesticWater = DomesticWaterDelivered(action.Region, claim.Source.CivilizationId);
                claim.TargetDomesticWater = DomesticWaterDelivered(action.TargetRegion, claim.Target.CivilizationId);
                claim.SourceOutside = OutsideWaterAtDecision(action.Region, claim.Source.CivilizationId, year);
                claim.TargetOutside = OutsideWaterAtDecision(action.TargetRegion, claim.Target.CivilizationId, year);
                claim.SharedSourceAccess = claim.SharedTargetAccess = null;
                claim.SourceBefore = sourceAccess;
                claim.TargetBefore = AvailableFreshwater(action.TargetRegion, year);
                claim.RequestedReturn = Math.Min(route.Amount, Math.Max(0, BasicFreshwater - sourceAccess));
                if (claim.Started == year || !ClaimantsPresent(claim)) continue;
                if (claim.Phase == "claim")
                {
                    if (!shortOfWater || route.Amount <= MinimumWaterFlow)
                    {
                        claim.Phase = "peace";
                        claim.PendingReason = shortOfWater ? "diversion_stopped" : "supply_restored";
                    }
                    else
                    {
                        var shared = AssessSharedWater(claim, year);
                        if (shared.target >= BasicFreshwater - MinimumWaterFlow && shared.source >= sourceAccess - MinimumWaterFlow)
                        {
                            claim.Phase = "peace";
                            claim.PendingReason = "spare_water";
                            continue;
                        }
                        claim.Phase = "conflict";
                        claim.PendingReason = "competing_need";
                        SetWaterControl(route, "contested", year);
                    }
                }
                else if (claim.Phase == "conflict")
                    TrySettleWaterClaim(claim, year);
                else if ((claim.Phase == "peace" || claim.Phase == "settled") && route.WaterControl == "existing_diversion" &&
                         shortOfWater && route.Amount > MinimumWaterFlow)
                {
                    claim.Phase = "claim";
                    claim.PendingReason = "diversion_shortage";
                }
            }
        }

        private void PublishWaterDecision(long year, PlanetsWaterClaim claim, string phase, string reason)
        {
            var report = new PlanetsWaterDisputeEvent(year, claim, phase, reason,
                AvailableFreshwater(claim.Route.Action.Region, year), AvailableFreshwater(claim.Route.Action.TargetRegion, year));
            waterDisputeHistory.Add(report);
            WaterDisputeObserved?.Invoke(report);
        }

        private void ReportWaterClaims(long year)
        {
            for (int i = 0; i < waterClaims.Count;)
            {
                var claim = waterClaims[i];
                if (claim.PendingReason.Length > 0)
                {
                    PublishWaterDecision(year, claim, claim.Phase, claim.PendingReason);
                    claim.PendingReason = "";
                }
                bool present = ClaimantsPresent(claim);
                bool continues = present && activeDisasters!.Exists(d => d.Kind == "megadrought" && d.EndYear > year &&
                    d.Footprint!.ContainsKey(claim.Route.Action.Region));
                if (continues) { i++; continue; }
                if (!present || claim.Route.WaterControl == "contested" || claim.Phase == "armistice")
                    SetWaterControl(claim.Route, "existing_diversion", year);
                PublishWaterDecision(year, claim, "closed", present ? "drought_ended" : "settlement_lost");
                claim.Route.WaterClaim = null;
                waterClaims.RemoveAt(i);
                if (waterClaims.Count == 0)
                {
                    FoodWeb!.Societies!.DroughtSurvivalObserved -= CountClaimDeaths;
                    FoodWeb.Societies.ResidentsMigrated -= CountClaimMovement;
                }
            }
        }
    }
}
