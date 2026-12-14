using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Bounded work between harvests. See spec/planets.md, Civilizations between ecology updates.</summary>
    public sealed partial class PlanetsEcology
    {
        private const int MaximumRounds = 96, QuietRounds = 40, ServiceRounds = 16;
        private readonly Dictionary<int, (long due, int rounds, int quiet, bool rebuilding)> workshops = new();

        /// <summary>Next scheduled workshop opportunity in planet years, or long.MaxValue when none is pending.</summary>
        public long NextCivilizationYear { get; private set; } = long.MaxValue;

        /// <summary>First farm lapse or restart during an idle interval. Null during active work or with no review pending.</summary>
        public long? NextCivilizationReviewYear
        {
            get
            {
                foreach (var clock in workshops.Values)
                    if (!clock.rebuilding || clock.rounds != 0) return null;
                var web = FoodWeb;
                if (web?.Societies == null || web.FirstWorkingDigitalSite() != null) return null;
                long next = NextCivilizationYear;
                foreach (var site in web.Societies.Settlements)
                {
                    if (site.CurrentLevel < 3 || site.FarmLapse is not long due) continue;
                    due = Math.Max(due, (site.Industry.LastMessageYear ?? 0) + 1);
                    if (due > AgeYears) next = Math.Min(next, due);
                }
                return next == long.MaxValue ? null : next;
            }
        }

        private static bool WorkshopProgress(PlanetsSettlement site, long year)
        {
            var port = site.Industry.RegionalPort;
            if (port?.FirstTerminalYear == year || port?.FirstOperatorYear == year) return true;
            var school = site.Industry.School;
            return site.NewWorkshopPeak || school?.FirstGraduationYear == year ||
                school?.FirstSampleYear == year || school?.FirstJointYear == year;
        }

        private void ScheduleWorkshops(long at)
        {
            workshops.Clear();
            NextCivilizationYear = long.MaxValue;
            if (FoodWeb?.Societies == null) return;
            foreach (var site in FoodWeb.Societies.Settlements)
            {
                // A town still seeking science can reopen work from a fresh harvest.
                if ((site.RepeatToolDue || WorkshopProgress(site, at) || site.CurrentLevel >= 4 && site.PeakLevel < 6) &&
                    !workshops.ContainsKey(site.CivilizationId))
                    ScheduleCivilization(at, site.CivilizationId, 0, 0);
            }
            foreach (var site in FoodWeb.Societies.Settlements)
            {
                if (workshops.ContainsKey(site.CivilizationId)) continue;
                if (site.CurrentLevel == 3 && site.CanReplant && site.Labor > 0)
                    ScheduleCivilization(at, site.CivilizationId, 1, 0, true);
                else if (site.RenewalSurplus > 0)
                    ScheduleReplanting(at, site.CivilizationId, true);
            }
        }

        private void ScheduleCivilization(long at, int civId, int rounds, int quiet, bool rebuilding = false)
        {
            if (rebuilding && rounds >= 8)
            {
                bool activeLab = false, operating = false;
                if (rounds < 24)
                    foreach (var site in FoodWeb!.Societies!.Settlements)
                    {
                        if (site.CivilizationId != civId || site.RenewalSurplus <= 0) continue;
                        activeLab |= site.CurrentLevel >= 6;
                        operating |= site.CurrentLevel >= 9;
                    }
                if (!activeLab || operating) { ScheduleReplanting(at, civId, true); return; }
            }
            int delay = FoodWeb!.WorkshopDelay(civId, planning: true);
            if (delay != int.MaxValue && rounds < MaximumRounds && quiet < QuietRounds &&
                (quiet < ServiceRounds || delay != 1))
            {
                if (at + delay >= NextProductionBoundary()) return;
                workshops[civId] = (at + delay, rounds, quiet, rebuilding);
                NextCivilizationYear = Math.Min(NextCivilizationYear, at + delay);
                return;
            }
            ScheduleReplanting(at, civId, rebuilding || rounds == 0);
        }

        private void ScheduleReplanting(long at, int civId, bool requireSurplus)
        {
            long last = at;
            bool ready = false;
            foreach (var site in FoodWeb!.Societies!.Settlements)
                if (site.CivilizationId == civId && site.CurrentLevel >= 3)
                {
                    last = Math.Max(last, site.FarmLapse ?? at);
                    ready |= site.CanReplant && (!requireSurplus || site.RenewalSurplus > 0);
                }
            if (ready && last + 100 < NextProductionBoundary())
            {
                workshops[civId] = (last + 100, 0, 0, true);
                NextCivilizationYear = Math.Min(NextCivilizationYear, last + 100);
            }
        }

        private void AdvanceWorkshops(long at)
        {
            AdvanceDisturbances(at, production: true);
            NextCivilizationYear = long.MaxValue;
            // An emergency already has an operator and a maintenance budget.
            if (activeDisasters != null || activeConflicts.Count > 0 || serviceRecovery != null ||
                impacts != null && impacts.TransmissionAt(at) < 1)
            {
                workshops.Clear();
                return;
            }

            var due = new HashSet<int>();
            foreach (var pair in workshops)
                if (pair.Value.due == at) due.Add(pair.Key);
                else NextCivilizationYear = Math.Min(NextCivilizationYear, pair.Value.due);

            // Recheck after projecting household needs. A community may have lost its surplus.
            var web = FoodWeb!;
            var working = new List<PlanetsSettlement>();
            foreach (int civId in due)
            {
                var clock = workshops[civId];
                if (clock.rebuilding && clock.rounds == 0)
                {
                    bool ready = false;
                    foreach (var site in web.Societies!.Settlements)
                    {
                        if (site.CivilizationId != civId) continue;
                        if (site.CurrentLevel >= 3) { ready = false; break; }
                        ready |= site.CurrentLevel == 2 && site.CanReplant;
                    }
                    if (!ready) { workshops.Remove(civId); continue; }
                }
                if (web.WorkshopDelay(civId, planning: true) == int.MaxValue) workshops.Remove(civId);
            }
            foreach (var site in web.Societies!.Settlements)
                if (due.Contains(site.CivilizationId) && workshops.ContainsKey(site.CivilizationId))
                    working.Add(site);
            if (working.Count > 0) web.WorkBetweenHarvests(at, oxidant, working);
            MaintainNetworks(at);
            if (working.Count == 0) return;
            RecordBiosphere(at);
            foreach (int civId in due)
            {
                if (!workshops.TryGetValue(civId, out var clock)) continue;
                workshops.Remove(civId);
                bool progress = false;
                foreach (var site in working)
                    if (site.CivilizationId == civId && WorkshopProgress(site, at)) { progress = true; break; }
                ScheduleCivilization(at, civId, clock.rounds + 1, progress ? 0 : clock.quiet + 1, clock.rebuilding);
            }
        }
    }

    public sealed partial class PlanetsSettlement
    {
        internal long? FarmLapse { get; private set; }
        private bool recovered;
        internal double RenewalSurplus { get; set; }
        private double lostFarmIncome;
        internal double AvailableNetworkSurplus => Math.Max(0, RenewalSurplus - lostFarmIncome);

        // Disruption reduces ongoing income without changing the trained crew's term.
        internal void ReduceManagedHarvest(double retained)
        {
            double previous = ManagedHarvest;
            ManagedHarvest *= retained;
            if (Stock > 0 && RenewalSurplus > 0)
                lostFarmIncome += .4 * Math.Max(0, previous - ManagedHarvest) / Stock;
        }

        internal int LocalSupport { get; private set; }
        internal bool KeepingFarms { get; private set; }

        // Project trained organizers from demonstrated work, independent of observation dates.
        internal void RenewFarming(long year, bool surveyed = false)
        {
            RenewalSurplus = 0;
            lostFarmIncome = 0;
            if (CurrentLevel < 3) { FarmLapse = null; return; }
            FarmLapse ??= year + 1;
            if (Stock <= 0 || ManagedHarvest <= 0 || !surveyed && Labor <= 0) return;
            double share = Math.Min(.23, TrainedHelpers / Stock);
            double support = Math.Min(1, Math.Min(Reserve / (.10 * Stock), ManagedHarvest / (.05 * Stock)));
            double loss = -DetMath.Log(.95 + .03 * support);
            int years = (int)(25 * DetMath.Log(Math.Max(1, share / .002)) / loss);
            FarmLapse = year + years + 1;
            LocalSupport = 0;
            KeepingFarms = false;
            // A second crew can take over the fields as the first retires.
            double replacements = share * (.05 - .03 * support);
            double pupils = recovered ? Math.Max(Apprentices, .1 * TrainedHelpers) : Apprentices;
            double surplus = (.4 * ManagedHarvest - FieldTending) / Stock - .04 * replacements - .007;
            if (CurrentLevel >= 4 && ProductiveHarvests >= 2 && Industry.PublicWorks >= .012 &&
                Nursery > 0 && share >= .002 && pupils >= replacements * Stock &&
                Reserve >= .07 * Stock && surplus > .01)
            {
                RenewalSurplus = surplus;
                // Each extra class reduces the risk of a missing skill at handoff.
                double seats = share * (.06 + .015 * Math.Min(1, surplus / .10));
                double classes = Math.Min(pupils / Stock, seats) / replacements;
                double missed = 1 / (1 + classes * classes);
                double attrition = -DetMath.Log(1 - (.05 - .03 * support) * missed);
                FarmLapse = year + 1 + (long)(25 * DetMath.Log(share / .002) / attrition);
                return;
            }
            if (recovered && CurrentLevel >= 4 && CanReplant)
            {
                // The teaching allocation has already come out of this harvest.
                double retirement = .002 * Stock * (.05 - .03 * support);
                double tuition = Math.Min(TeachingEffort, .04 * Apprentices);
                if (retirement > 0 && ManagedHarvest * .4 > FieldTending + tuition)
                    LocalSupport = 25 * (int)(Math.Min(.2 * Reserve, tuition) / (.04 * retirement));
            }
        }

        internal bool CanReplant => PeakLevel >= 4 && Stock > 0 && TrainedHelpers >= .002 * Stock &&
            Nursery > 0 && Reserve >= .05 * Stock;

        internal (int years, double cost) FarmEndowment()
        {
            if (LocalSupport == 0 || !CanReplant) return (0, 0);
            double fee = .04 * .002 * Stock * .02;
            double extra = Math.Min(Math.Max(0, Reserve - .1 * Stock), .04 * Apprentices);
            int cohorts = (int)(extra / fee);
            return (LocalSupport + 25 * cohorts, fee * cohorts);
        }

        internal int LoseFarming(long year)
        {
            FarmLapse = null;
            RenewalSurplus = 0;
            lostFarmIncome = 0;
            if (FoodPress != null) FoodPress.LocalBatch = false;
            AgeKnowledge(year);
            Industry.CloseAdministration(year);
            var (years, cost) = FarmEndowment();
            if (years > 0)
            {
                Reserve -= cost;
                FarmLapse = year + years;
                LocalSupport = 0;
                KeepingFarms = true;
                LocalLevel = 3;
                return 3;
            }
            recovered = true;
            KeepingFarms = false;
            LocalSupport = 0;
            ProductiveHarvests = 0;
            PaidLabor = PaidCargo = Labor = FoodForTrade = 0;
            NewWorkshopPeak = false;
            LocalLevel = TrainedHelpers > 0 ? 2 : 1;
            return LocalLevel;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private static int PreparationYears(int level) => level switch
        {
            3 => 1000,
            4 => 500,
            5 => 250,
            6 => 50,
            7 => 25,
            8 => 5,
            _ => 1
        };

        internal int WorkshopDelay(int civId, bool planning = false)
        {
            int delay = int.MaxValue;
            foreach (var site in societies!.Settlements)
            {
                if (site.CivilizationId != civId) continue;
                if (site.RepeatToolDue) { delay = Math.Min(delay, 1000); continue; }
                if (site.CurrentLevel < 1) continue;
                SettlementPopulation(site, out var hunter, out var animal);
                if (site.LocalLevel < 3)
                {
                    if (site.WorkingToolUses >= 2 && site.TrainedHelpers > 0)
                    {
                        if ((hunter != null || animal!.IsInherited && animal.ParentSlot == -1) && site.Nursery <= 0)
                        {
                            if (site.LocalLevel >= 2 && !Algae.Established[site.Region]) continue;
                            var (caught, cost) = PairedCatch(site.Region, site.Stock, site.TrainedHelpers, founderStock);
                            if (GrazingYield * caught <= cost) continue;
                        }
                        delay = Math.Min(delay, site.LocalLevel < 2 ? 1000 : 100);
                    }
                    continue;
                }
                double ration = site.Stock * (hunter?.Upkeep ?? animal!.Upkeep);
                // The household may replenish its pantry before the next appointment.
                // At the appointment the actual budget is mandatory, including for these sites.
                bool canPlan = planning && site.PaidLabor > 0 && site.ManagedHarvest > 0 &&
                    site.PeakLevel < 9;
                if (WorkshopBudget(site, ration, out _) <= 0 && !canPlan) continue;
                int years = site.CurrentLevel >= 9 || site.Industry.DistrictRetryDue ? 1 :
                    (int)(PreparationYears(site.CurrentLevel) * (2 - Math.Min(1, site.Labor)) + .5);
                delay = Math.Min(years, delay);
            }
            return delay;
        }

        private double WorkshopBudget(PlanetsSettlement site, double ration, out double pantry)
        {
            pantry = 0;
            if (site.Stock <= 0 || site.ManagedHarvest <= 0 || site.PaidLabor <= 0 || RegionInhabitants(site) <= 0)
                return 0;
            pantry = Math.Max(0, site.HouseholdFood - DonorReserve) * site.Stock;
            double granary = site.Industry.Records?.AvailableRations ?? 0;
            double available = pantry + Math.Max(0, site.Reserve - .12 * ration) + granary;
            // Annual service has a recurring payroll. Preserve food for the following shifts.
            if (site.CurrentLevel >= 9 || site.Industry.DistrictRetryDue)
                available = Math.Min(available, Math.Max(.15 * ration, .25 * available));
            // Leave some surplus for successors while they learn to manage the stores.
            if (site.CurrentLevel == 3 && granary > 0)
                available = Math.Min(available, Math.Max(.04 * ration, .25 * available));
            // A subtraction at the reserve floor can leave a few ulps. Never turn
            // that rounding residue into an earlier shift for an entire civilization.
            return available <= 1e-12 * ration ? 0 : Math.Min(site.PaidLabor + site.PaidCargo, available);
        }

        private double PayWorkshop(PlanetsSettlement site, double ration, out double issued)
        {
            double paid = WorkshopBudget(site, ration, out double pantry);
            issued = 0;
            if (paid <= 0) return 0;
            issued = site.Industry.Records?.IssueRations(paid) ?? 0;
            double food = Math.Min(paid - issued, pantry);
            site.HouseholdFood -= food / site.Stock;
            site.Reserve -= paid - issued - food;
            return paid / (site.PaidLabor + site.PaidCargo);
        }

        internal void WorkBetweenHarvests(long at, double oxidant, List<PlanetsSettlement> working)
        {
            long harvestYear = year;
            year = at;
            try
            {
                // A neighboring settlement of the same species may be on a different clock.
                var participants = new HashSet<int>();
                foreach (var site in working) participants.Add(site.CivilizationId);
                societies!.WorkingCivilizations = participants;
                WorkAndTrade(societies, oxidant, working, harvestYear, true);
                foreach (var home in working) StartNeighborFarm(home);
                RefreshStockCensus(Algae);
                if (Shore != null) RefreshStockCensus(Shore.Plants.Population);
                ResetSettlementFood(at, foodSunlight);
            }
            finally
            {
                societies!.WorkingCivilizations = null;
                year = harvestYear;
            }
        }
    }
}
