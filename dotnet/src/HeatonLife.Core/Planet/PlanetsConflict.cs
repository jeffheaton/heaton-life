using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A dated decision and the cumulative regional and home-front costs of one dispute.</summary>
    public sealed partial class PlanetsConflictEvent
    {
        public long Year { get; }
        public long StartedYear => episodeDetails?.StartedYear ?? Year;
        public string Phase { get; }
        public string Reason { get; }
        public string Cause { get; }
        public int FirstCivilizationId { get; }
        public int SecondCivilizationId { get; }
        public int FirstRegion { get; }
        public int SecondRegion { get; }
        public int PressureYears => episodeDetails?.PressureYears ?? 1;
        /// <summary>The side withdrawing its claim, or zero when neither side withdrew.</summary>
        public int WithdrawingCivilizationId => episodeDetails?.WithdrawingCivilizationId ?? 0;
        /// <summary>The side that delivered a negotiated share of its food, or zero.</summary>
        public int SharingCivilizationId => episodeDetails?.SharingCivilizationId ?? 0;
        public double SharedFood => episodeDetails?.SharedFood ?? 0;
        /// <summary>The enforceable canal allocation agreed at withdrawal, if the dispute concerned a canal.</summary>
        public string WaterTerm => episodeDetails?.WaterTerm ?? "";
        public int TerritoryRegion { get; }
        public int ClaimantCivilizationId { get; }
        public int ControllerCivilizationId { get; }
        public int GuarantorCivilizationId { get; }
        public string TerritoryTerm { get; }
        public string Leadership { get; }
        public string PublicSignal { get; }
        public int Trust { get; }
        public int Grievance { get; }
        public double Tribute { get; }
        public double AdministrationCost { get; }
        public long FirstDeaths => episodeDetails?.FirstDeaths ?? 0;
        public long SecondDeaths => episodeDetails?.SecondDeaths ?? 0;
        public double FirstFoodLost => episodeDetails?.FirstFoodLost ?? 0;
        public double SecondFoodLost => episodeDetails?.SecondFoodLost ?? 0;
        public double FirstSupportFood => episodeDetails?.FirstSupportFood ?? 0;
        public double SecondSupportFood => episodeDetails?.SecondSupportFood ?? 0;

        internal PlanetsConflictEvent(long year, PlanetsConflict episode, string phase, string reason)
        {
            var right = episode.Right;
            TerritoryRegion = right?.Region ?? -1; ClaimantCivilizationId = right?.Claimant ?? 0;
            ControllerCivilizationId = right?.Controller ?? 0; GuarantorCivilizationId = right?.Guarantor ?? 0;
            TerritoryTerm = right?.Term ?? ""; Leadership = right?.Leadership ?? ""; PublicSignal = right?.Signal ?? "";
            Trust = right?.Trust ?? 0; Grievance = right?.Grievance ?? 0;
            Tribute = right?.Tribute ?? 0; AdministrationCost = right?.Cost ?? 0;
            Year = year; Phase = phase; Reason = reason; Cause = episode.Cause;
            FirstCivilizationId = episode.First.Site.CivilizationId; SecondCivilizationId = episode.Second.Site.CivilizationId;
            FirstRegion = episode.First.Region; SecondRegion = episode.Second.Region;
            if (episode.Start != year || episode.PressureYears != 1 || episode.Withdrawal != 0 ||
                episode.Sharer != 0 || episode.WaterTerm.Length != 0 || episode.First.Deaths != 0 ||
                episode.Second.Deaths != 0 || BitConverter.DoubleToInt64Bits(episode.SharedFood) != 0 ||
                BitConverter.DoubleToInt64Bits(episode.First.Food) != 0 || BitConverter.DoubleToInt64Bits(episode.Second.Food) != 0 ||
                BitConverter.DoubleToInt64Bits(episode.First.Support) != 0 || BitConverter.DoubleToInt64Bits(episode.Second.Support) != 0)
                episodeDetails = new EpisodeDetails(episode);
        }

        // Most territory agreements have no losses, relief or dispute duration.
        // Store the extra fields only for episodes that need them. Receipts must
        // never reference the mutable parties or a living settlement.
        private readonly EpisodeDetails? episodeDetails;

        private sealed partial class EpisodeDetails
        {
            internal readonly long StartedYear, FirstDeaths, SecondDeaths;
            internal readonly int PressureYears, WithdrawingCivilizationId, SharingCivilizationId;
            internal readonly double SharedFood, FirstFoodLost, SecondFoodLost, FirstSupportFood, SecondSupportFood;
            internal readonly string WaterTerm;

            internal EpisodeDetails(PlanetsConflict episode)
            {
                StartedYear = episode.Start;
                FirstDeaths = episode.First.Deaths; SecondDeaths = episode.Second.Deaths;
                FirstFoodLost = episode.First.Food; SecondFoodLost = episode.Second.Food;
                FirstSupportFood = episode.First.Support; SecondSupportFood = episode.Second.Support;
                PressureYears = episode.PressureYears; WithdrawingCivilizationId = episode.Withdrawal;
                SharingCivilizationId = episode.Sharer; SharedFood = episode.SharedFood; WaterTerm = episode.WaterTerm;
            }
        }
    }

    internal sealed partial class PlanetsConflictParty
    {
        internal readonly PlanetsSettlement Site;
        internal readonly int Region;
        internal long Deaths;
        internal double Food, Support, Commitment;
        internal PlanetsConflictParty(PlanetsSettlement site) { Site = site; Region = site.Region; }
    }

    internal sealed partial class PlanetsConflict
    {
        internal readonly long Start;
        internal readonly PlanetsConflictParty First, Second;
        internal readonly PlanetsExchangeRecord? Canal;
        internal readonly PlanetsLandRight? Right;
        internal string Cause => Right != null ? "territory" : Canal == null ? "harvest" : "canal";
        internal string Phase = "dispute", WaterTerm = "";
        internal long Last, Truce;
        internal int PressureYears = 1, WarYears, Withdrawal, Sharer;
        internal double SharedFood;
        internal (int, int) Parties => (First.Site.CivilizationId, Second.Site.CivilizationId);

        internal PlanetsConflict(long year, PlanetsSettlement a, PlanetsSettlement b, PlanetsExchangeRecord? canal, PlanetsLandRight? right = null)
        {
            Start = Last = year; Canal = canal; Right = right;
            if (a.CivilizationId > b.CivilizationId) (a, b) = (b, a);
            First = new PlanetsConflictParty(a); Second = new PlanetsConflictParty(b);
        }

        internal int CompareSite(PlanetsConflict other)
        {
            if ((Canal == null) != (other.Canal == null)) return Canal == null ? 1 : -1;
            return (First.Region, Second.Region, First.Site.SpeciesId, Second.Site.SpeciesId).CompareTo(
                (other.First.Region, other.Second.Region, other.First.Site.SpeciesId, other.Second.Site.SpeciesId));
        }
    }

    public sealed partial class PlanetsEcology
    {
        private readonly List<PlanetsConflictEvent> conflictHistory = new();
        public IReadOnlyList<PlanetsConflictEvent> ConflictHistory => conflictHistory;
        public event Action<PlanetsConflictEvent>? ConflictObserved;
        private readonly SortedDictionary<(int, int), PlanetsConflict> activeConflicts = new();
        // A truce over an unresolved resource holds until the original cause is observed to clear.
        private readonly Dictionary<(int, int), PlanetsConflict> settledConflicts = new();
        private readonly Pcg32 conflictRandom;
        private long lastConflictYear;

        private void PublishConflict(long year, PlanetsConflict episode, string phase, string reason)
        {
            if (phase == "ceasefire")
            {
                foreach (var party in new[] { episode.First, episode.Second })
                    if (party.Food > .025 * party.Site.Stock && party.Food > 0)
                        lastCostlyConflict[party.Site.CivilizationId] = year;
            }
            var receipt = new PlanetsConflictEvent(year, episode, phase, reason);
            conflictHistory.Add(receipt);
            ConflictObserved?.Invoke(receipt);
        }

        private bool ConflictSitePresent(PlanetsConflictParty party)
        {
            var site = party.Site;
            return site.Region == party.Region && site.Stock > 0 &&
                FoodWeb!.Societies!.SiteInRegion(site, party.Region) == site && FoodWeb.RegionInhabitants(site) > 0;
        }

        private bool ContestedHarvest(PlanetsSettlement a, PlanetsSettlement b)
        {
            if (a.Region != b.Region || a.ManagedCrop != b.ManagedCrop || a.HouseholdFood >= PlanetsFoodWeb.RationFloor ||
                b.HouseholdFood >= PlanetsFoodWeb.RationFloor) return false;
            double harvest = a.ManagedHarvest + b.ManagedHarvest;
            if (harvest <= 0 || harvest >= .30 * (a.Stock + b.Stock)) return false;
            if (a.ManagedHarvest / a.Stock < b.ManagedHarvest / b.Stock) (a, b) = (b, a);
            double high = a.ManagedHarvest / a.Stock, low = b.ManagedHarvest / b.Stock;
            // Two hungry communities can coexist. A claim needs unequal access to a meaningful shared harvest.
            if (low < .01 || high < .09 || high < 2 * low || a.HouseholdFood - b.HouseholdFood < .025) return false;
            var web = FoodWeb!;
            return (web.DepthAt(a.Region) > 0 ? web.Algae : web.Shore?.Plants.Population)?.BiomassAt(a.Region) > 0;
        }

        private string? ConflictResolution(PlanetsConflict episode)
        {
            if (!ConflictSitePresent(episode.First) || !ConflictSitePresent(episode.Second)) return "settlement_lost";
            var a = episode.First.Site;
            var b = episode.Second.Site;
            if (a.CurrentLevel < 3 || b.CurrentLevel < 3) return "capacity_lost";
            if (episode.Right != null)
                return episode.Right.Guarantor != 0 && episode.Last <= episode.Right.GuardUntil ? "guaranteed_use" : null;
            if (episode.Canal == null)
            {
                if (a.HouseholdFood >= PlanetsFoodWeb.RationFloor || b.HouseholdFood >= PlanetsFoodWeb.RationFloor)
                    return "food_recovered";
                return ContestedHarvest(a, b) ? null : "access_changed";
            }
            if (episode.Canal.WaterClaim?.Phase == "conflict" && episode.Canal.WaterControl == "contested") return null;
            return episode.Canal.WaterControl == "shared" ? "shared_access" : "water_restored";
        }

        private void DiscoverConflicts(long year, HashSet<int>? regions)
        {
            var societies = FoodWeb?.Societies;
            if (societies == null || societies.Civilizations.Count < 2) return;
            if (settledConflicts.Count > 0)
                foreach (var key in new List<(int, int)>(settledConflicts.Keys))
                    if (ConflictResolution(settledConflicts[key]) != null) settledConflicts.Remove(key);
            var candidates = new SortedDictionary<(int, int), PlanetsConflict>();
            void Consider(PlanetsSettlement a, PlanetsSettlement b, PlanetsExchangeRecord? canal)
            {
                if (a.CivilizationId == b.CivilizationId || a.CurrentLevel < 3 || b.CurrentLevel < 3) return;
                var key = (Math.Min(a.CivilizationId, b.CivilizationId), Math.Max(a.CivilizationId, b.CivilizationId));
                if (activeConflicts.ContainsKey(key) || settledConflicts.ContainsKey(key)) return;
                var episode = new PlanetsConflict(year, a, b, canal);
                if ((!candidates.TryGetValue(key, out var existing) || episode.CompareSite(existing) < 0)
                    && ConflictResolution(episode) == null) candidates[key] = episode;
            }
            foreach (var claim in waterClaims)
                if (claim.Phase == "conflict") Consider(claim.Source, claim.Target, claim.Route);

            var local = new Dictionary<int, List<PlanetsSettlement>>();
            foreach (var site in societies.Settlements)
            {
                if (site.CurrentLevel < 3 || site.Stock <= 0 || site.HouseholdFood >= PlanetsFoodWeb.RationFloor ||
                    regions != null && !regions.Contains(site.Region)) continue;
                if (!local.TryGetValue(site.Region, out var group)) local.Add(site.Region, group = new());
                foreach (var other in group)
                    if (ContestedHarvest(other, site)) Consider(other, site, null);
                group.Add(site);
            }
            foreach (var candidate in candidates)
            {
                activeConflicts.Add(candidate.Key, candidate.Value);
                PublishConflict(year, candidate.Value, "dispute", candidate.Value.Canal == null ? "unequal_harvest" : "contested_water");
            }
            if (activeConflicts.Count > 0) lastConflictYear = year;
            ReviewTerritories(year, regions);
        }

        private bool ShareHarvest(long year, PlanetsConflict episode)
        {
            var from = episode.First.Site;
            var to = episode.Second.Site;
            if (from.ManagedHarvest / from.Stock < to.ManagedHarvest / to.Stock) (from, to) = (to, from);
            double deficit = (PlanetsFoodWeb.RationFloor - to.HouseholdFood) * to.Stock;
            double amount = Math.Min((from.HouseholdFood - .50) * from.Stock, .5 * deficit);
            if (amount <= 0 || amount < .25 * deficit) return false;
            from.HouseholdFood -= amount / from.Stock;
            to.HouseholdFood += amount / to.Stock;
            episode.SharedFood = amount; episode.Sharer = from.CivilizationId;
            FoodWeb!.Societies!.RecordRelief(new PlanetsFoodRelief(year, from, to, amount));
            return true;
        }

        private double AvailableSupport(PlanetsSettlement site, bool opening, out PlanetsSettlement? donor)
        {
            donor = null;
            double spare = 0;
            foreach (var other in FoodWeb!.Societies!.Settlements)
            {
                if (other.Region == site.Region || other.CivilizationId != site.CivilizationId ||
                    other.CurrentLevel < 1 || other.Stock <= 0 || other.HouseholdFood <= PlanetsFoodWeb.RationFloor) continue;
                if (Array.IndexOf(FoodWeb.DisasterNeighbors(site.Region), other.Region) < 0) continue;
                double available = (other.HouseholdFood - PlanetsFoodWeb.RationFloor) * other.Stock;
                double annualHaul = .04 * Math.Min(site.Stock, other.Stock);
                available = Math.Min(available, (opening ? 6 : 1) * annualHaul);
                if ((available > spare || available == spare && donor != null &&
                    (other.Region, other.SpeciesId).CompareTo((donor.Region, donor.SpeciesId)) < 0) &&
                    FoodWeb.RegionInhabitants(other) > 0) { donor = other; spare = available; }
            }
            return spare;
        }

        private double ProvisionedYears(PlanetsConflictParty party, bool opening)
        {
            var site = party.Site;
            double pantry = Math.Max(0, site.HouseholdFood - .36) * site.Stock;
            double support = Math.Min((opening ? .12 : .02) * site.Stock, AvailableSupport(site, opening, out _));
            // The opening budget is how much the community can commit without drawing down emergency rations.
            // Continuing costs count against that commitment, even when the next harvest replenishes local food.
            if (opening) party.Commitment = pantry + support;
            return Math.Min(party.Commitment, pantry + support) / (.04 * site.Stock);
        }

        private bool CanSustainWar(PlanetsConflict e, bool opening)
        {
            double a = ProvisionedYears(e.First, opening), b = ProvisionedYears(e.Second, opening);
            if (Math.Min(a, b) >= (opening ? 2 : 1)) return true;
            e.Withdrawal = (a <= b ? e.First : e.Second).Site.CivilizationId;
            return false;
        }

        private void PayConflictCosts(PlanetsConflictParty party, bool war, double exposureLimit)
        {
            var site = party.Site;
            double lost = war ? Math.Min(Math.Max(0, site.HouseholdFood - .36), Math.Max(.04, site.HouseholdFood * .07))
                : site.HouseholdFood * .02;
            double spent = lost * site.Stock;
            site.HouseholdFood -= lost;
            if (war)
            {
                double spare = AvailableSupport(site, false, out var donor);
                if (donor != null)
                {
                    double levy = Math.Min(.02 * site.Stock, spare);
                    donor.HouseholdFood -= levy / donor.Stock;
                    spent += levy; party.Support += levy;
                }
                party.Commitment -= spent;
            }
            party.Food += spent;
            party.Deaths += FoodWeb!.ApplyConflictLoss(site, war ? .004 : .001, exposureLimit);
        }

        private void ConcedeWaterClaim(long year, PlanetsConflict episode)
        {
            var route = episode.Canal;
            var claim = route?.WaterClaim;
            if (claim == null || route!.WaterControl != "contested") return;
            bool upstreamWithdrew = episode.Withdrawal == claim.Source.CivilizationId;
            episode.WaterTerm = upstreamWithdrew ? "original_diversion" : "upstream_drinking_first";
            claim.Phase = "armistice";
            SetWaterControl(route, upstreamWithdrew ? "existing_diversion" : "shared", year);
            PublishWaterDecision(year, claim, "armistice", upstreamWithdrew ? "upstream_withdrew" : "downstream_withdrew");
        }

        private void EndHostilities(long year, PlanetsConflict e, string reason)
        {
            if (e.Right != null && e.Phase != "ceasefire")
                SettleTerritory(e, year, reason);
            if (e.Phase == "dispute" || reason == "settlement_lost" || reason == "capacity_lost" || e.Phase == "ceasefire")
            {
                activeConflicts.Remove(e.Parties);
                if (e.Right == null && (reason == "food_shared" || reason == "truce_held" && ConflictResolution(e) == null))
                    settledConflicts[e.Parties] = e;
                PublishConflict(year, e, "peace", reason);
            }
            else
            {
                e.Phase = "ceasefire"; e.Truce = year;
                PublishConflict(year, e, "ceasefire", reason);
            }
        }

        private bool StepConflicts(long year)
        {
            if (activeConflicts.Count == 0) return false;
            lastConflictYear = year;
            bool losses = false;
            foreach (var pair in new List<(int, int)>(activeConflicts.Keys))
            {
                var e = activeConflicts[pair];
                if (e.Last >= year) continue;
                e.Last = year;
                string? resolved = ConflictResolution(e);
                if (e.Phase == "ceasefire")
                {
                    bool ended = resolved == "settlement_lost" || resolved == "capacity_lost";
                    if (ended || year >= e.Truce + 3) EndHostilities(year, e, ended ? resolved! : "truce_held");
                    continue;
                }
                if (resolved == null && e.Right != null && e.Phase == "war")
                {
                    resolved = MediateTerritory(e, year);
                    losses |= resolved != null;
                }
                if (resolved != null) { EndHostilities(year, e, resolved); continue; }
                if (e.Phase == "dispute" && e.Right == null && e.Canal == null && ShareHarvest(year, e))
                {
                    losses = true;
                    EndHostilities(year, e, "food_shared");
                    continue;
                }
                e.PressureYears++;
                if (e.Phase == "dispute" && e.PressureYears < 3) continue;
                bool firstClash = e.Phase == "dispute";
                if (firstClash) e.Phase = "clash";
                bool declared = e.Phase == "clash" && e.PressureYears >= 6;
                if (declared)
                {
                    if (!CanSustainWar(e, true)) { EndHostilities(year, e, "insufficient_provisions"); continue; }
                    double truce = .45;
                    if (e.Right != null)
                    {
                        var r = e.Right;
                        truce = Math.Clamp(.55 + .10 * r.Trust - .08 * r.Grievance +
                            (r.Leadership == "conciliatory" ? .16 : r.Leadership == "coercive" ? -.16 : 0), .12, .90);
                    }
                    if (conflictRandom.Uniform() < truce) { EndHostilities(year, e, "negotiated"); continue; }
                    e.Phase = "war";
                }
                else if (e.Phase == "war" && !CanSustainWar(e, false))
                {
                    ConcedeWaterClaim(year, e);
                    if (e.WaterTerm.Length > 0 || e.Right != null) losses = true;
                    EndHostilities(year, e, "provisions_exhausted");
                    continue;
                }
                bool war = e.Phase == "war";
                double limit = 4.0 * Math.Min(FoodWeb!.RegionInhabitants(e.First.Site), FoodWeb.RegionInhabitants(e.Second.Site));
                PayConflictCosts(e.First, war, limit);
                PayConflictCosts(e.Second, war, limit);
                losses = true;
                if (firstClash) PublishConflict(year, e, "clash", "persistent_claim");
                if (!war) continue;
                ++e.WarYears;
                if (declared) PublishConflict(year, e, "war", "failed_talks");
                else if (e.WarYears == 4 && e.First.Site.CurrentLevel >= 8 && e.Second.Site.CurrentLevel >= 8 &&
                    DisasterBlockReason("nuclear_war").Length == 0 && year <= Engine.MaxYear - DisasterDurationYears("nuclear_war") &&
                    conflictRandom.Uniform() < .01)
                {
                    StartDisaster("nuclear_war", -1, 0, year, true);
                    PublishConflict(year, e, "nuclear", "prolonged_war");
                    EndHostilities(year, e, "nuclear_exhaustion");
                }
                else PublishConflict(year, e, "war_year", "continuing_claim");
            }
            return losses;
        }

        /// <summary>Advance through ordinary checkpoints, stopping exactly when a new war or nuclear escalation starts.</summary>
        public PlanetsConflictEvent? AdvanceToNextWar(long target)
        {
            if (target < AgeYears || target > Engine.MaxYear) throw new ArgumentOutOfRangeException(nameof(target));
            while (AgeYears < target)
            {
                int from = conflictHistory.Count;
                long next = target;
                if (activeConflicts.Count > 0 || activeDisasters != null) next = AgeYears + 1;
                else
                {
                    next = Math.Min(next, Math.Min(nextTitleReview, NextProductionBoundary()));
                    if (nextSettlementCheckpoint < SettlementCheckpoints.Length)
                        next = Math.Min(next, settlementObservationYear + SettlementCheckpoints[nextSettlementCheckpoint]);
                }
                AdvanceTo(Math.Min(target, next));
                for (int j = from; j < conflictHistory.Count; j++)
                    if (conflictHistory[j].Phase == "war" || conflictHistory[j].Phase == "nuclear")
                        return conflictHistory[j];
            }
            return null;
        }
    }
}

