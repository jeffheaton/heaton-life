using System;

namespace HeatonLife.Planet
{
    /// <summary>One home population's feeding ledger before permanent dispersal, in planetary biomass units.</summary>
    public readonly struct HunterForagingStep
    {
        public long Year { get; }
        public int SpeciesId { get; }
        public int Region { get; }
        public int Destination { get; }
        public bool UsedMemory { get; }
        public bool EstablishedAtStart { get; }
        public long LastSuccessfulVisitYear { get; }
        public double OpeningStock { get; }
        public double StockAfterFeeding { get; }
        public double LocalCatch { get; }
        public double AwayCatch { get; }
        public double AwayEffort { get; }
        public double TravelCost { get; }

        internal HunterForagingStep(long year, AquaticHunter hunter, int region, int destination,
            bool usedMemory, long previousVisit, double openingStock, double localCatch, double awayCatch,
            double awayEffort, double travelCost)
        {
            Year = year;
            SpeciesId = hunter.SpeciesId;
            Region = region;
            Destination = destination;
            UsedMemory = usedMemory;
            EstablishedAtStart = hunter.Population.Established[region];
            LastSuccessfulVisitYear = previousVisit;
            OpeningStock = openingStock;
            StockAfterFeeding = hunter.Population.Stock[region];
            LocalCatch = localCatch;
            AwayCatch = awayCatch;
            AwayEffort = awayEffort;
            TravelCost = travelCost;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        // A productive route represents experience retained by a local community across deep time.
        // One tick is a million years. These rates govern regional population flows, not individual journeys.
        private const int RouteRetentionSteps = 12;
        private const double RouteTravelPerEffort = .024;
        private ForagingState? foraging;
        public event Action<HunterForagingStep>? Foraged;

        /// <summary>Enable adjacent hunting trips, optionally directing them by local experience.
        /// Switching between the two policies retains what each living population has observed.</summary>
        public void SetForagingMemory(bool enabled, int speciesId = 0, int region = -1)
        {
            if (hunters.Length == 0) throw new InvalidOperationException("Foraging requires aquatic hunting species.");
            if (speciesId < 0) throw new ArgumentOutOfRangeException(nameof(speciesId));
            if (region < -1 || region >= RegionCount) throw new ArgumentOutOfRangeException(nameof(region));
            foraging ??= new ForagingState(RegionCount, hunters.Length);
            foraging.UseMemory = enabled;
            foraging.FocalSpecies = speciesId;
            foraging.FocalRegion = region;
        }

        private sealed partial class ForagingState
        {
            public readonly double[] Demand, Allocation;
            public readonly HunterRoutes[] Routes;
            public bool UseMemory;
            public int FocalSpecies, FocalRegion;

            public ForagingState(int regions, int species)
            {
                Demand = new double[regions];
                Allocation = new double[regions];
                Routes = new HunterRoutes[species];
                for (int i = 0; i < species; i++) Routes[i] = new HunterRoutes(regions);
            }
        }

        private sealed partial class HunterRoutes
        {
            // All arrays are reused. A home remembers at most the four edges of its grid region.
            public readonly int[] Direction, LastSuccess;
            public readonly double[] Effort, ExperiencedReturn;
            public readonly bool[] Remembered;
            public HunterRoutes(int regions)
            {
                Direction = new int[regions];
                Effort = new double[regions];
                Remembered = new bool[regions];
                LastSuccess = new int[regions * 4];
                ExperiencedReturn = new double[regions * 4];
            }

            public void Forget(int region)
            {
                Array.Clear(LastSuccess, region * 4, 4);
                Array.Clear(ExperiencedReturn, region * 4, 4);
            }
        }

        private void FeedForagingHunters(ForagingState state)
        {
            int tick = (int)(year / 1_000_000);
            Array.Clear(state.Demand, 0, RegionCount);
            if (stoneTrial != null) Array.Clear(stoneTrial.VisitingDemand, 0, RegionCount);
            for (int i = 0; i < RegionCount; i++)
            {
                double prey = stoneTrial == null ? AvailableGrazerPrey(i) : StoneGround(stoneTrial, i).ExposedPrey;
                foreach (var hunter in hunters) hunter.CatchRate[i] = hunter.AttackRate(DepthAt(i), prey, RegionCount);
            }
            for (int h = 0; h < hunters.Length; h++)
            {
                var hunter = hunters[h];
                var routes = state.Routes[h];
                for (int home = 0; home < RegionCount; home++)
                {
                    double stock = hunter.Population.Stock[home];
                    if (stock <= 0) continue;
                    int direction = -1;
                    bool remembered = false;
                    bool hungry = hunter.CatchRate[home] * GrazingYield < hunter.Upkeep;
                    // Well-fed communities scout on one of every four steps. The scheduled step
                    // in each block is independent of the route choice; food shortages override it.
                    // Python's floor division and modulo: the first million years (tick 0) is the
                    // last step of block -1. Past it, truncation and flooring agree.
                    int block = tick > 0 ? (tick - 1) / 4 : -1;
                    int phase = tick > 0 ? (tick - 1) % 4 : 3;
                    bool scout = phase == (RouteDraw(home, block, hunter.SpeciesId, 0xD1B54A35u) & 3);
                    if (algalRate[home] > 0 && (hungry || scout))
                    {
                        bool canRemember = state.UseMemory && (state.FocalSpecies == 0 || state.FocalSpecies == hunter.SpeciesId)
                            && (state.FocalRegion == -1 || state.FocalRegion == home);
                        direction = ChooseRoute(hunter, routes, home, tick, canRemember, out remembered);
                    }
                    double effort = 0;
                    if (direction >= 0)
                    {
                        // A hungry population searches farther afield. Both policies send exactly this share
                        // of their own opening biomass and pay the same round-trip cost, even on failed trips.
                        effort = stock * (hungry ? .45 : .15);
                        int away = neighbors[home][direction];
                        double request = effort * hunter.CatchRate[away];
                        state.Demand[away] += request;
                        if (stoneTrial != null) stoneTrial.VisitingDemand[away] += request;
                    }
                    state.Demand[home] += (stock - effort) * hunter.CatchRate[home];
                    routes.Direction[home] = direction;
                    routes.Effort[home] = effort;
                    routes.Remembered[home] = remembered;
                }
            }
            // Residents and visitors of both species compete against exactly one prey budget per destination.
            for (int i = 0; i < RegionCount; i++)
            {
                double prey = AvailableGrazerPrey(i);
                if (stoneTrial == null)
                {
                    double demand = state.Demand[i];
                    state.Allocation[i] = demand > prey ? prey / demand : 1;
                    DebitHunterPrey(i, Math.Min(prey, demand));
                }
                else
                {
                    var meal = ResolveStoneGround(stoneTrial, i, StoneGround(stoneTrial, i),
                        Math.Max(0, hunters[0].Population.Stock[i] - state.Routes[0].Effort[i]),
                        Math.Max(0, hunters[1].Population.Stock[i] - state.Routes[1].Effort[i]), stoneTrial.VisitingDemand[i]);
                    state.Allocation[i] = meal.VisitorScale;
                    DebitStoneMeal(i, meal);
                }
            }
            for (int h = 0; h < hunters.Length; h++)
            {
                var hunter = hunters[h];
                var routes = state.Routes[h];
                for (int home = 0; home < RegionCount; home++)
                {
                    UpdateHunterSite(hunter, home);
                    double stock = hunter.Population.Stock[home];
                    if (stock <= 0) continue;
                    int direction = routes.Direction[home];
                    double effort = routes.Effort[home], travel = RouteTravelPerEffort * effort;
                    double local = (stock - effort) * hunter.CatchRate[home] * state.Allocation[home];
                    int away = -1;
                    long previousVisit = -1;
                    double caughtAway = 0;
                    if (direction >= 0)
                    {
                        away = neighbors[home][direction];
                        caughtAway = effort * hunter.CatchRate[away] * state.Allocation[away];
                        int edge = home * 4 + direction;
                        if (routes.LastSuccess[edge] != 0) previousVisit = routes.LastSuccess[edge] * 1_000_000L;
                        double net = GrazingYield * caughtAway / effort - RouteTravelPerEffort;
                        if (net > hunter.Upkeep)
                        {
                            routes.LastSuccess[edge] = tick;
                            routes.ExperiencedReturn[edge] = net;
                        }
                        else routes.ExperiencedReturn[edge] *= .5;
                    }
                    double stoneWork = 0;
                    if (stoneTrial != null)
                    {
                        var harvest = stoneTrial.Harvests[h][home];
                        local = harvest.OrdinaryCatch + harvest.ShelteredCatch;
                        stoneWork = harvest.WorkCost;
                    }
                    ApplyHunterCatch(hunter, home, local + caughtAway, travel, stoneWork);
                    Foraged?.Invoke(new HunterForagingStep(year, hunter, home, away, routes.Remembered[home],
                        previousVisit, stock, local, caughtAway, effort, travel));
                    // An immigrant arriving during dispersal cannot inherit a dead resident's route memory.
                    if (hunter.Population.Stock[home] < viableStock)
                    {
                        routes.Forget(home);
                        if (stoneTrial != null) stoneTrial.Practices[h][home].Clear();
                    }
                }
            }
            if (ObserveWedgeContacts) ObserveVisitingLearners(stoneTrial!, state);
        }

        private static uint RouteDraw(int home, int time, int speciesId, uint salt)
        {
            uint draw = unchecked((uint)home * 0x9E3779B9u + (uint)time * 0x85EBCA6Bu + (uint)speciesId + salt);
            draw ^= draw >> 16;
            draw = unchecked(draw * 0x7FEB352Du);
            return draw ^ (draw >> 15);
        }

        private int ChooseRoute(AquaticHunter hunter, HunterRoutes routes, int home, int tick, bool useMemory,
            out bool remembered)
        {
            remembered = false;
            var adjacent = neighbors[home];
            int known = -1, choices = 0;
            double best = 0;
            for (int d = 0; d < adjacent.Length; d++)
            {
                if (algalRate[adjacent[d]] <= 0) continue;
                choices++;
                int edge = home * 4 + d;
                int age = tick - routes.LastSuccess[edge];
                if (!useMemory || routes.LastSuccess[edge] == 0 || age > RouteRetentionSteps) continue;
                double score = routes.ExperiencedReturn[edge] * (RouteRetentionSteps + 1 - age) / RouteRetentionSteps;
                if (score > best) { best = score; known = d; }
            }
            if (choices == 0) return -1;
            // Stable exploratory choices depend on identity, location and time only. Route choices
            // never advance a founder's random stream or depend on unobserved prey in a neighboring cell.
            uint draw = RouteDraw(home, tick, hunter.SpeciesId, 0);
            if (known >= 0 && (draw & 3) != 0)
            {
                remembered = true;
                return known;
            }
            int choice = (int)((draw >> 2) % (uint)choices);
            for (int d = 0; d < adjacent.Length; d++)
                if (algalRate[adjacent[d]] > 0 && choice-- == 0) return d;
            throw new InvalidOperationException("A selected neighboring route disappeared during the feeding interval.");
        }
    }
}
