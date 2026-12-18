using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>One civil diversion's observed flow, measured as a share of local water access on equal-area land cells.</summary>
    public readonly partial struct PlanetsCivilWaterTransfer
    {
        public long Year { get; }
        public long FirstNeedYear { get; }
        public int CivilizationId { get; }
        public int FromRegion { get; }
        public int ToRegion { get; }
        public int FromSpeciesId { get; }
        public int ToSpeciesId { get; }
        public double Amount { get; }
        public double SourceBefore { get; }
        public double SourceAfter { get; }
        public double TargetBefore { get; }
        public double TargetAfter { get; }
        public bool Active => Amount > 0;

        internal PlanetsCivilWaterTransfer(long year, long firstNeed, PlanetsSettlement from, int source,
            PlanetsSettlement to, int target, double amount, double sourceBefore, double targetBefore)
        {
            Year = year; FirstNeedYear = firstNeed; CivilizationId = to.CivilizationId;
            FromRegion = source; ToRegion = target; FromSpeciesId = from.SpeciesId; ToSpeciesId = to.SpeciesId;
            Amount = amount; SourceBefore = sourceBefore; SourceAfter = sourceBefore - amount;
            TargetBefore = targetBefore; TargetAfter = targetBefore + amount;
        }
    }

    public sealed partial class PlanetsSettlement
    {
        internal int CivilWaterNeedRegion = -1;
        internal long CivilWaterNeedYear = -1;
    }

    public sealed partial class PlanetsSocieties
    {
        private readonly Queue<PlanetsCivilWaterTransfer> civilWaterTransfers = new();
        public IReadOnlyCollection<PlanetsCivilWaterTransfer> CivilWaterTransfers => civilWaterTransfers;
        public event Action<PlanetsCivilWaterTransfer>? CivilWaterTransferred;
        internal void ObserveCivilWater(PlanetsCivilWaterTransfer reading)
        {
            if (civilWaterTransfers.Count == 512) civilWaterTransfers.Dequeue();
            civilWaterTransfers.Enqueue(reading);
            CivilWaterTransferred?.Invoke(reading);
        }
    }

    public sealed partial class PlanetsSession
    {
        /// <summary>Accept or decline the civilization's emergency drinking-water deliveries to a region.</summary>
        public PlanetsPlayerAction SetWaterRelief(int region, bool accept) => World.SetWaterRelief(region, accept);
    }

    public sealed partial class PlanetsEcology
    {
        public const double BasicFreshwater = .40;
        private const double CivilWaterEdgeFraction = .25, MinimumWaterFlow = 1e-12;

        // Physical works are at fixed coordinates. A new settlement on a vacated parcel must arrange its own transfer.
        private sealed partial class CivilDiversion
        {
            internal readonly PlanetsSettlement From, To;
            internal readonly int Source, Target;
            internal readonly long FirstNeed;
            internal double Amount;
            internal CivilDiversion(PlanetsSettlement from, PlanetsSettlement to)
            {
                From = from; To = to; Source = from.Region; Target = to.Region; FirstNeed = to.CivilWaterNeedYear;
            }
            internal PlanetsCivilWaterTransfer Reading(long year, double amount, double supply, double receiving) =>
                new(year, FirstNeed, From, Source, To, Target, amount, supply, receiving);
        }

        private List<CivilDiversion>? civilDiversions;
        private long lastCivilWaterPlan = -1;
        private readonly HashSet<int> declinedWaterRelief = new();

        internal PlanetsPlayerAction SetWaterRelief(int region, bool accept)
        {
            if (FoodWeb == null || (uint)region >= (uint)FoodWeb.RegionCount)
                throw new ArgumentOutOfRangeException(nameof(region));
            bool previouslyAccepted = !declinedWaterRelief.Contains(region);
            if (accept) declinedWaterRelief.Remove(region);
            else declinedWaterRelief.Add(region);
            if (previouslyAccepted != accept && civilDiversions != null)
                RefreshWaterDiversions(AgeYears);
            if (previouslyAccepted != accept) UpdateWaterReserves(AgeYears);
            var action = new PlanetsPlayerAction
            {
                Kind = "set_water_relief",
                Year = AgeYears,
                Region = region,
                RecordedPercent = accept ? 100 : 0,
                Before = previouslyAccepted ? 1 : 0,
                After = accept ? 1 : 0
            };
            PlayerActions.Add(action);
            return action;
        }

        private bool CanArrangeWater(PlanetsSettlement site) =>
            site.CurrentLevel >= 3 && site.Stock > 0 && FoodWeb!.DepthAt(site.Region) <= 0 && FoodWeb.RegionInhabitants(site) > 0;

        private static int CompareWaterSites(PlanetsSettlement a, PlanetsSettlement b)
        {
            int region = a.Region.CompareTo(b.Region);
            return region != 0 ? region : a.SpeciesId.CompareTo(b.SpeciesId);
        }

        private static double ExportableWater(double initial, double current) =>
            Math.Min(initial * CivilWaterEdgeFraction, current - BasicFreshwater);

        private double DeliverCivilWater(CivilDiversion link, long at, double initialSupply, bool observe)
        {
            double source = AvailableFreshwater(link.Source, at), target = AvailableFreshwater(link.Target, at);
            double q = Math.Min(ExportableWater(initialSupply, source), BasicFreshwater - target);
            link.Amount = q <= MinimumWaterFlow ? 0 : q;
            if (link.Amount == 0) return 0;
            TransferFreshwater(link.Source, link.Target, q, drinkingOnly: true);
            if (observe) FoodWeb!.Societies!.ObserveCivilWater(link.Reading(at, q, source, target));
            return q;
        }

        // Regulate existing works when a manual right or the coastline changes between decisions.
        private void RefreshCivilWater(long at)
        {
            if (civilDiversions == null) return;
            var baseline = new Dictionary<int, double>();
            foreach (var link in civilDiversions)
                if (!baseline.ContainsKey(link.Source)) baseline.Add(link.Source, AvailableFreshwater(link.Source, at));
            foreach (var link in civilDiversions)
            {
                link.Amount = 0;
                if (link.From.Region == link.Source && link.To.Region == link.Target && !declinedWaterRelief.Contains(link.Target) &&
                    CanArrangeWater(link.From) && CanArrangeWater(link.To) &&
                    FoodWeb!.Societies!.SiteInRegion(link.From, link.Source) == link.From &&
                    FoodWeb.Societies.SiteInRegion(link.To, link.Target) == link.To)
                    DeliverCivilWater(link, at, baseline[link.Source], false);
            }
        }

        private void PlanCivilWater(long at)
        {
            var web = FoodWeb;
            var culture = web?.Societies;
            if (lastCivilWaterPlan == at || culture == null) return;
            lastCivilWaterPlan = at;
            var old = civilDiversions;
            bool hadForeignWater = foreignWaterLinks.Count > 0;
            foreignWaterLinks.Clear();
            civilDiversions = null;
            if (old != null || web!.RefreshWaterDiversions != null) RefreshWaterDiversions(at);
            if (old == null && culture.Settlements.Count == 0) return;
            var requests = new List<PlanetsSettlement>();
            foreach (var site in culture.Settlements)
            {
                if (!CanArrangeWater(site) || declinedWaterRelief.Contains(site.Region) || AvailableFreshwater(site.Region, at) >= BasicFreshwater - MinimumWaterFlow)
                { site.CivilWaterNeedYear = -1; continue; }
                if (site.CivilWaterNeedYear < 0 || site.CivilWaterNeedRegion != site.Region)
                {
                    site.CivilWaterNeedYear = at;
                    site.CivilWaterNeedRegion = site.Region;
                }
                else if (site.CivilWaterNeedYear < at) requests.Add(site);
            }
            if (requests.Count == 0 && old == null)
            {
                if (hadForeignWater && exchanges?.Exists(r => r.Action.Kind == "divert_freshwater") != true)
                    web!.RefreshWaterDiversions = null;
                return;
            }
            requests.Sort(CompareWaterSites);
            var donors = new Dictionary<(int region, int civ), PlanetsSettlement>();
            var initial = new Dictionary<int, double>();
            foreach (var site in culture.Settlements)
            {
                if (!CanArrangeWater(site)) continue;
                int region = site.Region;
                if (!initial.TryGetValue(region, out double water))
                    initial.Add(region, water = AvailableFreshwater(region, at));
                if (water <= BasicFreshwater + MinimumWaterFlow) continue;
                var key = (region, site.CivilizationId);
                if (!donors.TryGetValue(key, out var prior) || site.SpeciesId < prior.SpeciesId) donors[key] = site;
            }

            var used = new HashSet<(int source, int target)>();
            var nearby = new List<(PlanetsSettlement site, double surplus)>();
            foreach (var to in requests)
            {
                nearby.Clear();
                foreach (int region in web!.DisasterNeighbors(to.Region))
                {
                    if (region == to.Region || !donors.TryGetValue((region, to.CivilizationId), out var from)) continue;
                    double surplus = ExportableWater(initial[region], AvailableFreshwater(region, at));
                    if (surplus > MinimumWaterFlow) nearby.Add((from, surplus));
                }
                nearby.Sort((a, b) => a.surplus != b.surplus ? b.surplus.CompareTo(a.surplus) : CompareWaterSites(a.site, b.site));
                foreach (var candidate in nearby)
                {
                    if (AvailableFreshwater(to.Region, at) >= BasicFreshwater - MinimumWaterFlow) break;
                    var link = new CivilDiversion(candidate.site, to);
                    if (!used.Add((link.Source, link.Target))) continue;
                    if (DeliverCivilWater(link, at, initial[link.Source], true) > 0)
                        (civilDiversions ??= new()).Add(link);
                }
            }
            if (old != null)
            {
                var surviving = new HashSet<(PlanetsSettlement, int, PlanetsSettlement, int)>();
                if (civilDiversions != null)
                    foreach (var link in civilDiversions) surviving.Add((link.From, link.Source, link.To, link.Target));
                foreach (var link in old)
                    if (!surviving.Contains((link.From, link.Source, link.To, link.Target)))
                        culture.ObserveCivilWater(link.Reading(at, 0, AvailableFreshwater(link.Source, at), AvailableFreshwater(link.Target, at)));
            }
            if (civilDiversions != null) web!.RefreshWaterDiversions = RefreshWaterDiversions;
            if ((old != null || hadForeignWater) && civilDiversions == null && exchanges?.Exists(r => r.Action.Kind == "divert_freshwater") != true)
                web!.RefreshWaterDiversions = null;
        }
    }
}
