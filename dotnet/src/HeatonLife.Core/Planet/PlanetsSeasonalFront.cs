using System;

namespace HeatonLife.Planet
{
    // The season in a deep-time update represents repeated flowering or schooling
    // under that climate. Shares come out of actual regional production.
    public sealed partial class PlanetsSeasonalFront
    {
        internal double[][] Available, Next;
        internal int[] TakenBy;
        internal string?[] TakenGroup;
        public double Offered { get; internal set; }
        public double Eaten { get; internal set; }
        public double Expired { get; internal set; }
        public double Pending { get; internal set; }
        public double StillInSeason { get; internal set; }
        public double TravelCost { get; internal set; }
        public double GainsOverHome { get; internal set; }
        public double ProvisionedYoung { get; internal set; }
        public int FoodSupportedClasses { get; internal set; }
        public int Visits { get; internal set; }
        public int SharedRoutes { get; internal set; }
        public int AfterOtherSpecies { get; internal set; }
        public int AfterOtherGroup { get; internal set; }
        internal PlanetsSeasonalFront(int n)
        {
            Available = new[] { new double[n], new double[n] }; Next = new[] { new double[n], new double[n] };
            TakenBy = new int[n]; TakenGroup = new string?[n];
        }
        internal void Open()
        {
            Expired += StillInSeason; StillInSeason = Pending; Pending = 0;
            var old = Available; Available = Next; Next = old;
            foreach (var a in Next) Array.Clear(a, 0, a.Length);
            Array.Clear(TakenBy, 0, TakenBy.Length); Array.Clear(TakenGroup, 0, TakenGroup.Length);
        }
        internal void Supply(int type, int i, double stock)
        { if (stock <= 0) return; Next[type][i] += stock; Offered += stock; Pending += stock; }
    }

    public sealed partial class PlanetsFoodWeb
    {
        public void InitializeLegacySeasonalObservations()
        {
            if (societies == null) return;
            foreach (var settlement in societies.Settlements)
            {
                settlement.LastPaidFront = settlement.SeasonalRoute = -1;
                settlement.SeasonalDemonstration = -1;
            }
        }

        public PlanetsSeasonalFront? SeasonalFront { get; private set; }
        private void FlowerOrSpawn(bool plant, int region, double growth, double waterOrMoisture, FoodWebPopulation population)
        {
            if (societies == null || societies.Settlements.Count == 0 || growth <= 0 || waterOrMoisture <= 0) return;
            var fronts = SeasonalFront ??= new PlanetsSeasonalFront(RegionCount);
            double burst = Math.Min(.25 * growth * waterOrMoisture, Math.Max(0, population.Stock[region] - viableStock));
            if (!plant && crevices != null) burst = Math.Min(burst, Math.Max(0, population.Stock[region] - crevices[region].Sheltered));
            if (burst <= 0) return;
            population.Stock[region] -= burst;
            population.LocalGrowth[region] = Math.Max(0, population.LocalGrowth[region] - burst);
            if (!plant) { grazerSurplus[region] = Math.Max(0, grazerSurplus[region] - burst); if (Shore != null) Shore.GrazerSurplus[region] = Math.Max(0, Shore.GrazerSurplus[region] - burst); }
            else if (diversity != null) diversity.PlantProduction[region] = Math.Max(0, diversity.PlantProduction[region] - burst);
            int patch = region;
            if (!plant)
            {
                // Gather mobile spawning animals where the shallow nutrient return
                // meets a productive slope. Migrants travel at most one grid edge.
                double best = algalRate[region];
                foreach (int j in neighbors[region]) if (DepthAt(j) > 0 && algalRate[j] > best)
                { best = algalRate[j]; patch = j; }
            }
            fronts.Supply(plant ? 0 : 1, patch, burst);
        }

        private double FollowSeason(PlanetsSettlement site, double stock, double upkeep, double ordinaryGain,
            double manipulation, double learning, double plantDiet, double mobility)
        {
            var f = SeasonalFront;
            if (f == null || site.TrainedHelpers <= 0 || stock <= 0) return 0;
            int home = site.Region;
            bool visitorCanEat(int t) => DepthAt(home) > 0 ? DepthAt(t) > 0 || (plantDiet > 0 && ShorePrey(t, out _) > 0)
                : DepthAt(t) <= 0 || DepthAt(t) <= ShelfDepthKm;
            double Valuable(int t) => (plantDiet * f.Available[0][t] + (1 - plantDiet) * f.Available[1][t]);
            double CrewCatch(double food, double effort) => food > 0 && effort > 0 ? effort * food / (food + effort + 2 * founderStock) : 0;
            double homeFood = Valuable(home); int destination = home; double best = homeFood;
            // A returning party can teach the next generation which connected site
            // had a productive gathering. Scouting uncovers only a mobility-limited
            // share of the signs at an unfamiliar destination.
            foreach (int j in neighbors[home])
            {
                if (!visitorCanEat(j)) continue;
                double signal = Valuable(j) * (j == site.SeasonalRoute ? 1 : mobility / (mobility + .07));
                if (signal > best) { best = signal; destination = j; }
            }
            if (best <= 0) { site.SeasonalPupils = 0; return 0; }
            double people = Math.Min(.12 * stock, site.TrainedHelpers);
            double effort = people * manipulation;
            double travel = destination == home ? 0 : .007 * people / Math.Max(.03, Math.Sqrt(mobility));
            double novice = GrazingYield * CrewCatch(homeFood, effort);
            double replacement = Math.Max(0, ordinaryGain + upkeep) * people / stock;
            double food = Valuable(destination);
            double ripe = CrewCatch(food, effort);
            if (GrazingYield * ripe <= travel + replacement) { site.SeasonalPupils = 0; return 0; }
            f.Available[0][destination] -= ripe * plantDiet * f.Available[0][destination] / food;
            f.Available[1][destination] -= ripe * (1 - plantDiet) * f.Available[1][destination] / food;
            if (f.TakenBy[destination] != 0 && f.TakenBy[destination] != site.SpeciesId) f.AfterOtherSpecies++;
            if (f.TakenGroup[destination] != null && f.TakenGroup[destination] != site.Group) f.AfterOtherGroup++;
            f.TakenBy[destination] = site.SpeciesId; f.TakenGroup[destination] = site.Group;
            f.Eaten += ripe; f.StillInSeason -= ripe; f.TravelCost += travel;
            double returned = GrazingYield * ripe - travel - replacement;
            double advantage = Math.Max(0, GrazingYield * ripe - travel - Math.Max(novice, replacement));
            if (destination != home)
            {
                f.Visits++; f.GainsOverHome += advantage;
                var hosts = societies!.SiteInRegion(site, destination);
                int witnessed = site.LastPaidFront;
                if (hosts != null && witnessed >= 0 && witnessed != destination && hosts.SeasonalRoute != witnessed
                    && site.SeasonalDemonstration == year - 1_000_000
                    && Array.IndexOf(neighbors[destination], witnessed) >= 0)
                {
                    // The visitor personally brought food back from this site. The
                    // receiving camp can reach it along one of its own edges.
                    hosts.SeasonalRoute = witnessed; f.SharedRoutes++;
                }
            }
            double tuition = .060 + .016 / learning;
            if (site.SeasonalDemonstration == year - 1_000_000 && site.LastPaidFront == destination &&
                advantage >= site.SeasonalPupils * tuition && site.SeasonalPupils > 0 && destination != home)
            {
                site.LearnedForaging ??= new PlanetsLearnedForaging();
                site.LearnedForaging.GraduateFieldClass(year, stock, site.SeasonalPupils);
                f.FoodSupportedClasses++;
            }
            site.SeasonalPupils = destination == home ? 0 : Math.Min(.12 * people, Math.Min(advantage, returned) / tuition);
            double provision = site.SeasonalPupils * tuition;
            f.ProvisionedYoung += provision; site.SeasonalDemonstration = year; site.SeasonalRoute = site.LastPaidFront = destination;
            return returned - provision;
        }
    }
}
