using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A current, detached account of rights to a worked region. Residents keep their civic affiliation.</summary>
    public sealed class PlanetsTerritory
    {
        public int Region { get; }
        public int FirstCivilizationId { get; }
        public int SecondCivilizationId { get; }
        public int ClaimantCivilizationId { get; }
        public int ControllerCivilizationId { get; }
        public int GuarantorCivilizationId { get; }
        public string Term { get; }
        public string Leadership { get; }
        public string PublicSignal { get; }
        public int Trust { get; }
        public int Grievance { get; }
        public double Tribute { get; }
        public double AdministrationCost { get; }
        public long LastYear { get; }

        internal PlanetsTerritory(PlanetsLandRight r)
        {
            Region = r.Region; FirstCivilizationId = r.A.CivilizationId; SecondCivilizationId = r.B.CivilizationId;
            ClaimantCivilizationId = r.Claimant; ControllerCivilizationId = r.Controller; GuarantorCivilizationId = r.Guarantor;
            Term = r.Term; Leadership = r.Leadership; PublicSignal = r.Signal; Trust = r.Trust; Grievance = r.Grievance;
            Tribute = r.Tribute; AdministrationCost = r.Cost; LastYear = r.Last;
        }
    }

    internal sealed partial class PlanetsLandRight
    {
        internal readonly PlanetsSettlement A, B;
        internal readonly int Region;
        internal long Last, Reviewed, GuardUntil = -1, LastFreight = -1, LastLevyYear = -1;
        internal int Claimant, Controller, Guarantor, Trust, Grievance, Deliveries, PreviousA, PreviousB;
        internal long NextReview = long.MaxValue;
        internal int ReviewsLeft, MaterialLevies;
        internal bool PetitionHeard, JointClaim;
        internal double Tribute, Cost, Share, HarvestA, HarvestB, OpeningA, OpeningB;
        internal string Term = "shared_use", Leadership = "pragmatic", Signal = "stable_exchange";
        internal PlanetsLandRight(int region, PlanetsSettlement a, PlanetsSettlement b, long year)
        {
            Region = region; Last = year; Reviewed = -1;
            if (a.CivilizationId > b.CivilizationId) (a, b) = (b, a);
            A = a; B = b;
        }
        internal (int, int) Parties => (A.CivilizationId, B.CivilizationId);
        internal PlanetsSettlement Party(int id) => A.CivilizationId == id ? A : B;
        internal PlanetsSettlement Other(int id) => A.CivilizationId == id ? B : A;
    }

    public sealed partial class PlanetsEcology
    {
        private readonly SortedDictionary<int, PlanetsLandRight> landRights = new();
        private long nextTitleReview = long.MaxValue;
        private readonly Dictionary<int, int> administrations = new();
        private readonly Dictionary<int, long> lastCostlyConflict = new();
        public IReadOnlyList<PlanetsTerritory> Territories
        {
            get
            {
                var snapshot = new List<PlanetsTerritory>();
                foreach (var r in landRights.Values) if (r.Term != "shared_use") snapshot.Add(new PlanetsTerritory(r));
                return snapshot;
            }
        }

        private static int OrderSite(PlanetsSettlement a, PlanetsSettlement b) =>
            (a.Region, a.CivilizationId, a.SpeciesId).CompareTo((b.Region, b.CivilizationId, b.SpeciesId));

        // A civic assembly's generational temperament and its imperfect reading of public signals.
        // Separate salt domains avoid consuming biological or disaster draws on uneventful encounters.
        private uint CivicDraw(long year, int id, int place, uint salt)
        {
            unchecked
            {
                uint value = (uint)FoodWeb!.EvolutionSeed * 0x9e3779b9U ^ (uint)(year / 25) * 0x85ebca6bU ^
                    (uint)id * 0xc2b2ae35U ^ (uint)place * 0x27d4eb2fU ^ salt;
                return new Pcg32(value, 448).NextWord();
            }
        }

        private static int PublicStanding(PlanetsSettlement s)
        {
            int food = s.HouseholdFood < .42 ? -1 : s.HouseholdFood >= .68 ? 1 : 0;
            return food + (s.CurrentLevel >= 6 ? 1 : 0) - (s.PeakLevel - s.CurrentLevel >= 2 ? 1 : 0);
        }

        private string Council(PlanetsLandRight r, PlanetsSettlement s, long year)
        {
            int inclination = (int)(CivicDraw(year, s.CivilizationId, 0, 41) % 5) - 2;
            bool upheaval = s.PeakLevel - s.CurrentLevel >= 2 || s.HouseholdFood < .45 || r.Grievance > 0;
            if (inclination >= 1 && upheaval && r.Trust <= 0) return "coercive";
            if (inclination >= 1 && r.Trust < 2) return "assertive";
            if (inclination < 0 || r.Trust >= 2) return "conciliatory";
            return "pragmatic";
        }

        private bool IsPublicEmergency(int region)
        {
            if (activeDisasters != null)
                foreach (var d in activeDisasters)
                    if (d.Footprint?.ContainsKey(region) == true || d.Kind == "nuclear_war" || d.Kind == "solar_storm")
                        return true;
            return false;
        }

        private static double MoveSurplus(PlanetsSettlement from, PlanetsSettlement to, double offered, double floor)
        {
            double paid = Math.Min(offered, Math.Min(Math.Max(0, from.HouseholdFood - floor) * from.Stock,
                Math.Max(0, 1 - to.HouseholdFood) * to.Stock));
            if (paid > 0)
            {
                from.HouseholdFood -= paid / from.Stock;
                to.HouseholdFood += paid / to.Stock;
            }
            return paid;
        }

        private int Holdings(int id) => administrations.TryGetValue(id, out int n) ? n : 0;
        private void SetController(PlanetsLandRight r, int id)
        {
            if (r.Controller == id) return;
            if (r.Controller > 0) administrations[r.Controller] = Holdings(r.Controller) - 1;
            r.Controller = id;
            if (id > 0) administrations[id] = Holdings(id) + 1;
        }

        private void RightNotice(long year, PlanetsLandRight r, string phase, string reason)
        {
            r.Last = year;
            PublishConflict(year, new PlanetsConflict(year, r.A, r.B, null, r), phase, reason);
        }

        private bool MaintainRight(PlanetsLandRight r, long year)
        {
            if (r.LastLevyYear == year) return false;
            r.LastLevyYear = year;
            var governor = r.Party(r.Controller);
            var resident = r.Other(r.Controller);
            double due = (.014 + .014 * Holdings(r.Controller)) * resident.Stock;
            double paid = Math.Min(due, Math.Max(0, governor.HouseholdFood - .46) * governor.Stock);
            governor.HouseholdFood -= paid / governor.Stock;
            r.Cost += paid;
            if (paid < .999999 * due)
            {
                SetController(r, 0); r.Term = "restored"; r.Trust = 0; r.Grievance = 1;
                RightNotice(year, r, "settlement", "administration_failed");
                return paid > 0;
            }
            double collected = MoveSurplus(resident, governor, .075 * resident.Stock, .42);
            r.Tribute += collected;
            r.MaterialLevies = collected >= .04 * resident.Stock ? Math.Min(2, r.MaterialLevies + 1) : 0;
            return true;
        }

        internal bool CharterDelivery(PlanetsLandRight r, long year)
        {
            var from = r.A; var to = r.B;
            if (to.HouseholdFood > from.HouseholdFood) (from, to) = (to, from);
            // An integrated district pools reserves to cover the partner's shortfall, while protecting
            // emergency food at home. A charter only offers small voluntary surplus deliveries.
            bool pool = r.Term == "integration";
            double want = pool && to.HouseholdFood < .55
                ? Math.Min((.55 - to.HouseholdFood) * to.Stock, .12 * from.Stock)
                : Math.Min(from.Stock, to.Stock) * Math.Min(.03, .5 * (from.HouseholdFood - to.HouseholdFood));
            double amount = MoveSurplus(from, to, want, pool ? .47 : .55);
            if (amount <= 0) return false;
            FoodWeb!.Societies!.RecordRelief(new PlanetsFoodRelief(year, from, to, amount));
            return true;
        }

        private bool FindGuarantor(PlanetsLandRight r, long year, List<PlanetsSettlement>? witnesses)
        {
            if (witnesses == null) return false;
            var recipient = r.JointClaim ? r.Party(r.Claimant) : r.Other(r.Claimant);
            foreach (var third in witnesses)
            {
                if (third.CivilizationId == r.A.CivilizationId || third.CivilizationId == r.B.CivilizationId ||
                    third.CurrentLevel < 3 || third.HouseholdFood <= .58 || third.Stock <= 0 ||
                    third.ManagedHarvest + third.CooperativeCatch <= 0) continue;
                double pledge = Math.Min(recipient.Stock, third.Stock) * .025;
                if ((1 - recipient.HouseholdFood) * recipient.Stock < .5 * pledge ||
                    (third.HouseholdFood - .55) * third.Stock < .5 * pledge) continue;
                double amount = MoveSurplus(third, recipient, pledge, .55);
                FoodWeb!.Societies!.RecordRelief(new PlanetsFoodRelief(year, third, recipient, amount));
                r.Guarantor = third.CivilizationId; r.GuardUntil = year + 25;
                RightNotice(year, r, "agreement", "guarantee");
                return true;
            }
            return false;
        }

        private void RestoreJointAuthority(PlanetsLandRight r, long year)
        {
            SetController(r, 0);
            r.Term = "charter";
            r.Trust = Math.Max(1, r.Trust);
            r.JointClaim = false;
            RightNotice(year, r, "settlement", "joint_control_restored");
        }

        // A community may object to paying sustained dues even when everybody is well fed.
        // Each tenure gets one hearing. Unsuccessful petitions do not restart at every census.
        internal bool ReviewExclusiveRight(PlanetsLandRight r, long year, List<PlanetsSettlement>? witnesses)
        {
            if (r.LastLevyYear == year) return false;
            var incumbent = r.Party(r.Controller);
            var community = r.Other(r.Controller);
            if (r.MaterialLevies < 2 || r.PetitionHeard || community.HouseholdFood < .55 ||
                incumbent.HouseholdFood < .55 || activeConflicts.ContainsKey(r.Parties) ||
                settledConflicts.ContainsKey(r.Parties))
                return MaintainRight(r, year);

            r.PetitionHeard = r.JointClaim = true;
            r.Claimant = community.CivilizationId;
            r.Signal = "sustained_levy";
            r.Leadership = Council(r, incumbent, year);
            bool guarantee = FindGuarantor(r, year, witnesses);
            if (guarantee || r.Leadership == "conciliatory" ||
                r.Leadership == "pragmatic" && (r.Tribute <= r.Cost || Holdings(r.Controller) > 1))
            {
                RestoreJointAuthority(r, year);
                return guarantee;
            }

            r.Grievance = Math.Min(3, r.Grievance + 1);
            r.Term = "contested";
            r.OpeningA = r.A.HouseholdFood;
            r.OpeningB = r.B.HouseholdFood;
            r.Last = year;
            var episode = new PlanetsConflict(year, r.A, r.B, null, r);
            activeConflicts.Add(r.Parties, episode);
            lastConflictYear = year;
            PublishConflict(year, episode, "dispute", "levy_challenged");
            return false;
        }

        private bool ReviewRight(PlanetsLandRight r, long year, bool route, long freight, List<PlanetsSettlement>? witnesses)
        {
            if (r.Reviewed == year) return false;
            bool fresh = r.Reviewed < 0;
            bool arrived = route && freight > r.LastFreight;
            if (route) r.LastFreight = Math.Max(r.LastFreight, freight);
            long previousReview = r.Reviewed;
            bool recent = !fresh && year - previousReview <= 75;
            int a = PublicStanding(r.A), b = PublicStanding(r.B);
            double ah = r.A.ManagedHarvest + r.A.CooperativeCatch;
            double bh = r.B.ManagedHarvest + r.B.CooperativeCatch;
            double share = ah + bh > 0 ? ah / (ah + bh) : .5;
            bool displacedA = recent && r.Share - share >= .25 && ah < .80 * r.HarvestA && bh > r.HarvestB;
            bool displacedB = recent && share - r.Share >= .25 && bh < .80 * r.HarvestB && ah > r.HarvestA;
            bool fellA = recent && r.PreviousA - a >= 1;
            bool fellB = recent && r.PreviousB - b >= 1;
            if (!fresh && !recent) { r.Trust = 0; r.Grievance = 0; }
            if (year > r.GuardUntil) r.Guarantor = 0;
            r.Reviewed = year; r.PreviousA = a; r.PreviousB = b; r.Share = share; r.HarvestA = ah; r.HarvestB = bh;
            if (r.Term == "contested") return false;
            if (r.Controller > 0) return ReviewExclusiveRight(r, year, witnesses);
            var claimant = displacedA ? r.A : displacedB ? r.B : a >= b ? r.A : r.B;
            var other = claimant == r.A ? r.B : r.A;
            bool serviceGap = Math.Abs(r.A.CurrentLevel - r.B.CurrentLevel) >= 2 &&
                other.PeakLevel - other.CurrentLevel >= 2;
            bool costlyConflict = lastCostlyConflict.TryGetValue(other.CivilizationId, out long conflictYear) &&
                conflictYear > previousReview && year - conflictYear <= 25;
            bool exhausted = costlyConflict || other.HouseholdFood < .46 && other.PeakLevel > other.CurrentLevel;
            double useA = ah / r.A.Stock, useB = bh / r.B.Stock;
            // A newly documented overlapping use can already be disputed. A frontier survey millions of
            // years ago is not evidence of a recent shock. Both parties must still be materially using it.
            bool contestedNow = !route && Math.Max(useA, useB) >= .12 && Math.Min(useA, useB) <= .075 &&
                Math.Max(useA, useB) >= 2.5 * Math.Min(useA, useB) &&
                Math.Min(r.A.HouseholdFood, r.B.HouseholdFood) < .55 && Math.Max(r.A.HouseholdFood, r.B.HouseholdFood) >= .55;
            bool danger = IsPublicEmergency(other.Region) && (fellA || fellB || fresh && Math.Abs(a - b) >= 1);
            bool pressure = displacedA || displacedB || danger || costlyConflict || (fellA || fellB) && serviceGap ||
                fresh && contestedNow;
            r.Leadership = Council(r, claimant, year);
            if (activeConflicts.ContainsKey(r.Parties) || settledConflicts.ContainsKey(r.Parties)) return false;

            bool charter = r.Term == "charter" || r.Term == "integration";
            double cost = (.014 + .014 * (Holdings(claimant.CivilizationId) + 1)) * other.Stock;
            double take = Math.Min(.075 * other.Stock, Math.Min(Math.Max(0, other.HouseholdFood - .42) * other.Stock,
                Math.Max(0, 1 - claimant.HouseholdFood) * claimant.Stock));
            bool viable = Math.Max(0, claimant.HouseholdFood - .46) * claimant.Stock >= cost && take > cost;
            if (pressure && viable && claimant.HouseholdFood > .48 && r.Guarantor == 0)
            {
                int noise = (int)(CivicDraw(year, claimant.CivilizationId, r.Region, 73) % 3) - 1;
                int visible = Math.Clamp((claimant == r.A ? a - b : b - a) + noise, -2, 2);
                int impulse = (r.Leadership == "coercive" ? 2 : r.Leadership == "assertive" ? 1 :
                    r.Leadership == "conciliatory" ? -1 : 0) + (displacedA || displacedB ? 2 : 0) +
                    visible + Math.Min(2, r.Grievance) - r.Trust - Holdings(claimant.CivilizationId) - (charter ? 1 : 0);
                if (impulse >= 2)
                {
                    r.Claimant = claimant.CivilizationId;
                    r.Signal = noise != 0 && visible <= 0 ? "uncertain_report" : displacedA || displacedB ?
                        "harvest_shift" : danger ? "public_disruption" : exhausted ?
                        "exhausted" : serviceGap ? "unequal_services" : contestedNow ? "unequal_access" : "divided_authority";
                    if (charter) { r.Grievance = Math.Min(3, r.Grievance + 1); r.Trust = Math.Max(-2, r.Trust - 2); }
                    r.Term = "contested"; r.Last = year; r.OpeningA = r.A.HouseholdFood; r.OpeningB = r.B.HouseholdFood;
                    var episode = new PlanetsConflict(year, r.A, r.B, null, r);
                    activeConflicts.Add(r.Parties, episode); lastConflictYear = year;
                    PublishConflict(year, episode, "dispute", charter ? "charter_breached" : "overlapping_claim");
                    return (charter || Holdings(claimant.CivilizationId) > 0) && FindGuarantor(r, year, witnesses);
                }
            }
            if (!charter && (route || r.A.HouseholdFood >= .55 && r.B.HouseholdFood >= .55))
            {
                r.Term = "charter"; r.Trust = 1; r.Signal = "stable_exchange"; r.Claimant = 0;
                RightNotice(year, r, "agreement", "charter_signed");
                return CharterDelivery(r, year);
            }
            if (charter)
            {
                bool exchange = CharterDelivery(r, year);
                if (exchange || arrived)
                {
                    ++r.Deliveries; r.Trust = Math.Min(3, r.Trust + 1);
                    r.Grievance = Math.Max(0, r.Grievance - 1);
                    if (r.Deliveries >= 3 && r.Term == "charter" && r.A.CurrentLevel >= 4 && r.B.CurrentLevel >= 4)
                    {
                        r.Term = "integration";
                        RightNotice(year, r, "agreement", "integrated");
                    }
                }
                return exchange;
            }
            return false;
        }

        // Talks can reopen during hostilities if parties can see new evidence that an agreement
        // can work. A funded independent guarantee or an actual renewed delivery can secure peace.
        private string? MediateTerritory(PlanetsConflict e, long year)
        {
            var r = e.Right!;
            var web = FoodWeb!;
            if (e.WarYears < 2) return null;
            var witnesses = new List<PlanetsSettlement>();
            foreach (var s in web.Societies!.Settlements)
                if (s.Region == r.Region && CanUseLand(s)) witnesses.Add(s);
            witnesses.Sort(OrderSite);
            if (FindGuarantor(r, year, witnesses)) return "guaranteed_use";
            if (r.A.HouseholdFood < r.OpeningA + .08 && r.B.HouseholdFood < r.OpeningB + .08) return null;
            if (r.Leadership == "coercive" && r.Trust <= 0 && r.Grievance > 0) return null;
            return CharterDelivery(r, year) ? "supplies_restored" : null;
        }

        private bool CanUseLand(PlanetsSettlement s) => s.CurrentLevel >= 3 && s.Stock > 0 &&
            FoodWeb!.RegionInhabitants(s) > 0;

        private sealed class LandContact
        {
            internal readonly PlanetsSettlement A, B;
            internal readonly bool Route;
            internal readonly long Freight;
            internal LandContact(PlanetsSettlement a, PlanetsSettlement b, bool route, long freight = -1)
            { A = a; B = b; Route = route; Freight = freight; }
        }

        // Only an existing, paid title can get follow-up hearings between harvests.
        private void ReviewTitles(long year)
        {
            if (year != nextTitleReview) return;
            nextTitleReview = long.MaxValue;
            var web = FoodWeb!;
            var culture = web.Societies!;
            bool changed = false;
            foreach (int region in new List<int>(landRights.Keys))
            {
                var r = landRights[region];
                if (r.Controller == 0 || r.PetitionHeard) continue;
                if (r.NextReview == year)
                {
                    r.NextReview = --r.ReviewsLeft > 0 ? year + 10 : long.MaxValue;
                    bool Eligible(PlanetsSettlement s) => culture.At(s.Slot) == s && CanUseLand(s) &&
                        !culture.AdministrationChanged(s.CivilizationId, r.Last);
                    if (!Eligible(r.A) || !Eligible(r.B))
                    {
                        SetController(r, 0);
                        landRights.Remove(region);
                        r.Term = "restored";
                        RightNotice(year, r, "settlement", "access_ended");
                        continue;
                    }
                    var witnesses = new List<PlanetsSettlement>();
                    foreach (var site in culture.Settlements)
                        if (site.Region == region && CanUseLand(site)) witnesses.Add(site);
                    witnesses.Sort(OrderSite);
                    changed |= ReviewExclusiveRight(r, year, witnesses);
                }
                if (r.Controller > 0 && !r.PetitionHeard)
                    nextTitleReview = Math.Min(nextTitleReview, r.NextReview);
            }
            if (changed) web.ResetSettlementFood(year, (impacts?.TransmissionAt(year) ?? 1) * DisasterLightAt(year));
        }

        private void ReviewTerritories(long year, HashSet<int>? regions)
        {
            var web = FoodWeb!;
            var local = new SortedDictionary<int, List<PlanetsSettlement>>();
            foreach (var site in web.Societies!.Settlements)
            {
                if (regions != null && !regions.Contains(site.Region) || !CanUseLand(site)) continue;
                if (!local.TryGetValue(site.Region, out var group)) local.Add(site.Region, group = new());
                group.Add(site);
            }
            var contacts = new SortedDictionary<int, LandContact>();
            void ConsiderRoute(int region, LandContact candidate)
            {
                if (contacts.TryGetValue(region, out var selected))
                {
                    if (!landRights.TryGetValue(region, out var incumbent)) return;
                    bool Incumbent(LandContact c) => c.A == incumbent.A && c.B == incumbent.B ||
                        c.A == incumbent.B && c.B == incumbent.A;
                    if (Incumbent(selected) || !Incumbent(candidate)) return;
                }
                contacts[region] = candidate;
            }
            foreach (var p in local)
            {
                p.Value.Sort(OrderSite);
                LandContact? chosen = null;
                double best = -1;
                landRights.TryGetValue(p.Key, out var incumbent);
                for (int i = 0; i < p.Value.Count; i++)
                    for (int j = i + 1; j < p.Value.Count; j++)
                    {
                        var a = p.Value[i]; var b = p.Value[j];
                        double harvestA = a.ManagedHarvest + a.CooperativeCatch, harvestB = b.ManagedHarvest + b.CooperativeCatch;
                        if (a.CivilizationId == b.CivilizationId || a.ManagedCrop != b.ManagedCrop ||
                            harvestA < .04 * a.Stock || harvestB < .04 * b.Stock) continue;
                        // Compare the extent of real use by both communities. Existing parties have first
                        // claim on an ongoing agreement while both are still working the site.
                        bool holding = incumbent != null && (incumbent.A == a && incumbent.B == b || incumbent.A == b && incumbent.B == a);
                        double stake = holding ? double.PositiveInfinity : Math.Min(harvestA, harvestB);
                        if (stake <= best) continue;
                        chosen = new LandContact(a, b, false);
                        best = stake;
                    }
                if (chosen != null) contacts[p.Key] = chosen;
            }
            // Actually worked seasonal grounds or delivered cross-border freight can establish a shared site.
            foreach (var p in local)
                foreach (var site in p.Value)
                {
                    int reach = site.SeasonalRoute;
                    if (reach < 0 || year - site.SeasonalDemonstration > 75 || !local.TryGetValue(reach, out var group) ||
                        Array.IndexOf(web.DisasterNeighbors(site.Region), reach) < 0) continue;
                    foreach (var other in group) if (other.CivilizationId != site.CivilizationId &&
                        site.LastPaidFront == reach && other.ManagedHarvest + other.CooperativeCatch > 0)
                    { ConsiderRoute(reach, new LandContact(site, other, true, site.SeasonalDemonstration)); }
                }
            if (exchanges != null)
                foreach (var x in exchanges)
                {
                    if (!x.Active || x.Deliveries == 0 || year - x.LastDeliveryYear > 75 || x.Action.Kind != "open_trade_route" || x.Sender == null || x.Receiver == null ||
                        x.Sender.CivilizationId == x.Receiver.CivilizationId || !CanUseLand(x.Sender) || !CanUseLand(x.Receiver) ||
                        !local.ContainsKey(x.Receiver.Region) || Array.IndexOf(web.DisasterNeighbors(x.Sender.Region), x.Receiver.Region) < 0) continue;
                    ConsiderRoute(x.Receiver.Region, new LandContact(x.Sender, x.Receiver, true, x.LastDeliveryYear));
                }
            foreach (int region in new List<int>(landRights.Keys))
            {
                if (regions != null && !regions.Contains(region)) continue;
                var old = landRights[region];
                if (contacts.TryGetValue(region, out var c) && (old.A == c.A && old.B == c.B || old.A == c.B && old.B == c.A) &&
                    (old.Term == "shared_use" || !web.Societies!.AdministrationChanged(old.A.CivilizationId, old.Last) &&
                        !web.Societies.AdministrationChanged(old.B.CivilizationId, old.Last))) continue;
                if (old.Term == "contested") continue;
                SetController(old, 0); landRights.Remove(region);
                if (old.Term != "shared_use") { old.Term = "restored"; RightNotice(year, old, "settlement", "access_ended"); }
            }
            bool changed = false;
            foreach (var p in contacts)
            {
                if (!landRights.TryGetValue(p.Key, out var record))
                    landRights.Add(p.Key, record = new PlanetsLandRight(p.Key, p.Value.A, p.Value.B, year));
                local.TryGetValue(p.Key, out var group);
                changed |= ReviewRight(record, year, p.Value.Route, p.Value.Freight, group);
            }
            if (changed) web.ResetSettlementFood(year, (impacts?.TransmissionAt(year) ?? 1) * DisasterLightAt(year));
        }

        internal bool SettleTerritory(PlanetsConflict episode, long year, string reason)
        {
            var r = episode.Right!;
            if (r.JointClaim)
            {
                if (reason == "provisions_exhausted" && episode.Withdrawal == r.Claimant)
                {
                    r.Term = "exclusive";
                    r.JointClaim = false;
                    RightNotice(year, r, "settlement", "jurisdiction_retained");
                }
                else if (reason == "capacity_lost" || reason == "settlement_lost")
                {
                    SetController(r, 0);
                    r.Term = "restored";
                    r.JointClaim = false;
                    RightNotice(year, r, "settlement", "access_ended");
                }
                else RestoreJointAuthority(r, year);
                return false;
            }
            bool conquest = episode.WarYears > 0 && reason == "provisions_exhausted" && episode.Withdrawal != r.Claimant;
            r.Last = year;
            if (conquest)
            {
                SetController(r, r.Claimant); r.MaterialLevies = 0; r.PetitionHeard = false; r.Term = "exclusive"; r.Trust = -1; r.Grievance = Math.Min(3, r.Grievance + 1);
                MaintainRight(r, year);
                if (r.Controller > 0)
                {
                    r.ReviewsLeft = 3;
                    r.NextReview = year + 10;
                    nextTitleReview = Math.Min(nextTitleReview, r.NextReview);
                    RightNotice(year, r, "settlement", "jurisdiction_conceded");
                }
            }
            else
            {
                r.Term = reason == "settlement_lost" || reason == "capacity_lost" ? "restored" : "charter";
                r.Trust = Math.Min(3, r.Trust + 1);
            }
            return conquest;
        }
    }
}
