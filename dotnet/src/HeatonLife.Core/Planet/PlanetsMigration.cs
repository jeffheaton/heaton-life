using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A physical movement of living inhabitants to an existing settlement or a newly founded outpost.</summary>
    public readonly partial struct PlanetsSettlementMigration
    {
        public long Year { get; }
        public long FirstNeedYear { get; }
        public int FromRegion { get; }
        public int ToRegion { get; }
        public int SpeciesId { get; }
        public int FromCivilizationId { get; }
        public int ToCivilizationId { get; }
        public long Individuals { get; }
        public bool FoodShort { get; }
        public bool WaterShort { get; }
        /// <summary>True for a voluntary expedition to start a settlement funded by the home farm.</summary>
        public bool IsFounding => !FoodShort && !WaterShort;
        public long SourceBefore { get; }
        public long SourceAfter => SourceBefore - Individuals;
        public long TargetBefore { get; }
        public long TargetAfter => TargetBefore + Individuals;
        public double SourceFood { get; }
        public double SourceWater { get; }
        public double TargetFoodBefore { get; }
        public double TargetFoodAfter { get; }
        public double TargetWater { get; }
        public long HostCapacityBefore { get; }
        public double BiomassMoved { get; }
        public double FoodCarried { get; }

        internal PlanetsSettlementMigration(long year, long since, PlanetsSettlement from, PlanetsSettlement to, long individuals,
            bool foodShort, bool waterShort, long sourceBefore, long targetBefore, double food,
            double sourceWater, double targetFood, double targetWater, long places, double mass, double carried)
        {
            Year = year; FirstNeedYear = since; FromRegion = from.Region; ToRegion = to.Region; SpeciesId = from.SpeciesId;
            FromCivilizationId = from.CivilizationId; ToCivilizationId = to.CivilizationId; Individuals = individuals;
            FoodShort = foodShort; WaterShort = waterShort; SourceBefore = sourceBefore; TargetBefore = targetBefore;
            SourceFood = food; SourceWater = sourceWater; TargetFoodBefore = targetFood; TargetFoodAfter = to.HouseholdFood;
            TargetWater = targetWater; HostCapacityBefore = places; BiomassMoved = mass; FoodCarried = carried;
        }
    }

    public sealed partial class PlanetsSocieties
    {
        private readonly Queue<PlanetsSettlementMigration> migrations = new();
        public IReadOnlyCollection<PlanetsSettlementMigration> Migrations => migrations;
        public event Action<PlanetsSettlementMigration>? ResidentsMigrated;
        internal void RecordMigration(PlanetsSettlementMigration move)
        {
            if (migrations.Count == 512) migrations.Dequeue();
            migrations.Enqueue(move);
            ResidentsMigrated?.Invoke(move);
        }
    }

    public sealed partial class PlanetsSettlement
    {
        internal int ShortageRegion = -1;
        internal long LastShortageCheck = -1, LowFoodSince = -1, LowWaterSince = -1;
    }

    public sealed partial class PlanetsFoodWeb
    {
        private readonly struct MovingHouseholds
        {
            internal readonly PlanetsSettlement Site;
            internal readonly long Willing, Since;
            internal readonly double Water;
            internal readonly bool FoodShort, WaterShort;
            internal MovingHouseholds(PlanetsSettlement site, long willing, long since, double water, bool foodShort, bool waterShort)
            { Site = site; Willing = willing; Since = since; Water = water; FoodShort = foodShort; WaterShort = waterShort; }
        }

        private static long WholePlaces(double value) => value <= 0 ? 0 :
            value >= long.MaxValue ? long.MaxValue : (long)Math.Floor(value);

        internal static bool ShortOfFood(double pantry) => pantry < RationFloor - PantryTolerance;
        internal static bool ShortOfDrinkingWater(double access) => access < PlanetsEcology.BasicFreshwater - PantryTolerance;

        private MovingHouseholds? ObserveHouseholds(PlanetsSettlement site, long at, double water)
        {
            if (at == site.LastShortageCheck) return null;
            bool continuous = site.ShortageRegion == site.Region && site.LastShortageCheck >= 0 && at > site.LastShortageCheck &&
                at - site.LastShortageCheck <= 25; // Endpoint shortages more than a generation apart may be separate events.
            site.ShortageRegion = site.Region; site.LastShortageCheck = at;
            double food = site.HouseholdFood;
            long residents = RegionInhabitants(site);
            bool occupied = site.CurrentLevel > 0 && site.Stock > 0 && residents > 0;
            bool lowFood = occupied && ShortOfFood(food);
            bool lowWater = occupied && ShortOfDrinkingWater(water);
            bool persistentFood = continuous && lowFood && site.LowFoodSince >= 0;
            bool persistentWater = continuous && lowWater && site.LowWaterSince >= 0;
            if (!persistentFood) site.LowFoodSince = lowFood ? at : -1;
            if (!persistentWater) site.LowWaterSince = lowWater ? at : -1;
            if (!persistentFood && !persistentWater) return null;
            double gap = Math.Max(persistentFood ? 1 - food / RationFloor : 0,
                persistentWater ? 1 - water / PlanetsEcology.BasicFreshwater : 0);
            long willing = Math.Min(residents - 1, WholePlaces(.10 * gap * residents));
            if (willing < 1) return null;
            long since = Math.Min(persistentFood ? site.LowFoodSince : long.MaxValue, persistentWater ? site.LowWaterSince : long.MaxValue);
            return new MovingHouseholds(site, willing, since, water, persistentFood, persistentWater);
        }

        private double LocalCensusCapacity(PlanetsSettlement site)
        {
            var pop = SettlementPopulation(site);
            var species = censusSlots[pop].Species.Find(s => s.Id == site.SpeciesId)!;
            return pop.Stock[site.Region] * species.Fraction(site.Region) * (species.LocalScale?[site.Region] ?? species.BaseScale);
        }

        private static long Places(double capacity, double pantry, double water, long residents) =>
            Math.Max(0, WholePlaces(capacity * Math.Min(.50 + .85 * pantry, water / PlanetsEcology.BasicFreshwater)) - residents);

        // Provisions travel with the departing households. Check the host can still feed its entire population after dilution.
        private static long RoomAfterArrival(PlanetsSettlement from, long fromCount, PlanetsSettlement to, long toCount,
            long limit, double capacity, double water)
        {
            double food = from.HouseholdFood, pantry = to.HouseholdFood;
            if (limit <= 0 || food >= pantry) return limit;
            if (food < RationFloor)
                limit = Math.Min(limit, WholePlaces((pantry - RationFloor) * to.Stock / (RationFloor - food) / (from.Stock / fromCount)));
            long low = 0, high = limit;
            while (low < high)
            {
                long trial = low + (high - low) / 2 + 1;
                double stock = from.Stock * ((double)trial / fromCount);
                double after = (pantry * to.Stock + food * stock) / (to.Stock + stock);
                if (after >= RationFloor - PantryTolerance && Places(capacity, after, water, toCount) >= trial) low = trial;
                else high = trial - 1;
            }
            return low;
        }

        internal bool RelocateHouseholds(long year, HashSet<int>? affected, Func<int, long, double> availableWater)
        {
            if (societies == null || societies.Settlements.Count == 0) return false;
            List<MovingHouseholds>? origins = null;
            foreach (var site in societies.Settlements)
            {
                if (affected != null && !affected.Contains(site.Region) || site.LastShortageCheck == year) continue;
                var request = ObserveHouseholds(site, year, availableWater(site.Region, year));
                if (request.HasValue) (origins ??= new()).Add(request.Value);
            }
            if (origins == null) return false;
            origins.Sort((a, b) => CompareReliefSites(a.Site, b.Site));
            var totals = new Dictionary<int, double>();
            SumFarmOutputs(totals);
            var hosts = new Dictionary<(int region, int species), PlanetsSettlement>();
            foreach (var site in societies.Settlements)
                if (site.CurrentLevel > 0 && site.Stock > 0 && site.HouseholdFood >= RationFloor - PantryTolerance && RegionInhabitants(site) > 0)
                    hosts[(site.Region, site.SpeciesId)] = site;
            var remaining = new Dictionary<PlanetsSettlement, long>();
            bool moved = false;
            foreach (var origin in origins)
            {
                var from = origin.Site;
                long fromCount = RegionInhabitants(from);
                bool sea = DepthAt(from.Region) > 0;
                PlanetsSettlement? best = null;
                long admitted = 0, bestRoom = 0;
                double bestWater = 0;
                foreach (int region in neighbors[from.Region])
                {
                    if (region == from.Region || (DepthAt(region) > 0) != sea || !hosts.TryGetValue((region, from.SpeciesId), out var to)) continue;
                    double water = availableWater(region, year);
                    if (water < PlanetsEcology.BasicFreshwater - PantryTolerance || SettlementPopulation(to) != SettlementPopulation(from)) continue;
                    double capacity = LocalCapacity(to, LocalCensusCapacity(to), totals);
                    long residents = RegionInhabitants(to);
                    long places = Places(capacity, to.HouseholdFood, water, residents);
                    if (!remaining.TryGetValue(to, out long allowance)) remaining[to] = allowance = places;
                    places = Math.Min(places, allowance);
                    long count = RoomAfterArrival(from, fromCount, to, residents, Math.Min(origin.Willing, places), capacity, water);
                    if (count <= 0) continue;
                    bool domestic = to.CivilizationId == from.CivilizationId, priorDomestic = best?.CivilizationId == from.CivilizationId;
                    if (best == null || domestic && !priorDomestic ||
                        domestic == priorDomestic && (count > admitted || count == admitted && region < best.Region))
                    { best = to; admitted = count; bestRoom = places; bestWater = water; }
                }
                if (best == null) continue;
                remaining[best] -= admitted;
                MoveHouseholds(year, origin, best, fromCount, admitted, bestRoom, bestWater);
                moved = true;
            }
            return moved;
        }

        private void MoveHouseholds(long year, MovingHouseholds request, PlanetsSettlement to, long residents, long count,
            long places, double water, bool founding = false)
        {
            var from = request.Site;
            int origin = from.Region, target = to.Region;
            var pop = SettlementPopulation(from);
            var slot = censusSlots[pop];
            var species = slot.Species.Find(s => s.Id == from.SpeciesId)!;
            var census = species.Residents!;
            long targetBefore = census[target];
            from.MoveCivicResidents(to, residents, targetBefore, count);
            double share = (double)count / residents;
            double sourceFood = from.HouseholdFood, targetFood = to.HouseholdFood;
            double originalFrom = pop.Stock[origin], originalTo = pop.Stock[target];
            double originCohort = originalFrom * species.Fraction(origin), targetCohort = originalTo * species.Fraction(target);
            double mass = originCohort * share;
            double siteMass = founding ? mass : from.Stock * share, carried = siteMass * sourceFood;
            double sourceCapacity = LocalCensusCapacity(from), targetCapacity = LocalCensusCapacity(to);
            pop.Stock[origin] -= mass; pop.Stock[target] += mass;
            if (slot.Species.Count > 1)
                foreach (var member in slot.Species)
                {
                    double moved = member == species ? mass : 0;
                    member.Share![origin] = (originalFrom * member.Share[origin] - moved) / pop.Stock[origin];
                    member.Share[target] = (originalTo * member.Share[target] + moved) / pop.Stock[target];
                }
            if (founding)
            {
                // Preserve local capacity and bring the travelers' share from home.
                if (species.LocalScale != null)
                    species.LocalScale[target] = originalTo > 0
                        ? (targetCapacity + mass * species.LocalScale[origin]) / (originalTo + mass)
                        : species.LocalScale[origin];
            }
            else
            {
                // For emergency moves between existing towns, productive capacity stays in place.
                if (species.LocalScale == null)
                {
                    species.LocalScale = new double[RegionCount];
                    Array.Fill(species.LocalScale, species.BaseScale);
                }
                species.LocalScale[origin] = sourceCapacity / (originCohort - mass);
                species.LocalScale[target] = targetCapacity / (targetCohort + mass);
            }
            slot.PreviousStock[origin] = pop.Stock[origin]; slot.PreviousStock[target] = pop.Stock[target];
            census[origin] -= count; census[target] += count;
            double teachers = from.TrainedHelpers * share, apprentices = from.Apprentices * share;
            from.TrainedHelpers -= teachers; to.TrainedHelpers += teachers;
            from.Apprentices -= apprentices; to.Apprentices += apprentices;
            to.HouseholdFood = (targetFood * to.Stock + carried) / (to.Stock + siteMass);
            from.Stock -= siteMass; to.Stock += siteMass;
            from.HouseholdFood = sourceFood;
            if (founding)
            {
                pop.LocalGrowth[origin] = Math.Max(0, pop.LocalGrowth[origin] - mass);
                if (targetBefore == 0)
                {
                    pop.LocalGrowth[target] = 0;
                    SettlementPopulation(to, out var hunter, out var animal);
                    Commit(pop, hunter?.Loss ?? Shore!.Grazers.Loss, landAnimal: animal, onlyRegion: target);
                }
            }
            societies!.RecordMigration(new(year, request.Since, from, to, count, request.FoodShort, request.WaterShort,
                residents, targetBefore, sourceFood, request.Water, targetFood, water, places, mass, carried));
        }
    }
}
