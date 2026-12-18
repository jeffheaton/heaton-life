using System;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsFoodWeb
    {
        private (double caught, double cost) PairedCatch(int region, double stock, double instructors, double leave)
        {
            if (instructors < .002 * stock || crevices == null) return (0, 0);
            ref var pool = ref crevices[region];
            double prey = Math.Min(Grazers.Stock[region] - leave, pool.MatureSheltered);
            if (prey <= 0 || pool.Access <= 0) return (0, 0);
            // One worker flushes the grazer and another catches it.
            double team = Math.Min(.12 * stock, 2 * instructors);
            double caught = Math.Min(prey, team * pool.Access * prey / (prey + .0003 / RegionCount));
            return (caught, .035 * team);
        }

        private void WorkShelfTeam(PlanetsSettlement site, double ration)
        {
            int i = site.Region;
            var (caught, cost) = PairedCatch(i, site.Stock, site.TrainedHelpers, founderStock);
            double surplus = GrazingYield * caught - cost;
            if (surplus <= 0) return;
            crevices![i].MatureSheltered -= caught;
            DebitHunterPrey(i, caught);
            RefreshStockCensus(Grazers);
            site.CooperativeCatch = caught;
            site.CooperativeCost = cost;
            site.SuccessfulTeams = Math.Min(2, site.SuccessfulTeams + 1);
            if (site.SuccessfulTeams >= 2)
            {
                site.LocalLevel = 2;
                if (Algae.Established[i] && Algae.Stock[i] > viableStock)
                {
                    site.BroodstockAdded = Math.Min(.3 * caught, surplus / GrazingYield);
                    site.Nursery += site.BroodstockAdded;
                    surplus -= GrazingYield * site.BroodstockAdded;
                }
            }
            site.Reserve = Math.Min(3 * ration, site.Reserve + surplus);
        }

        private void RepeatWedge(PlanetsSettlement site, AquaticHunter? hunter, PlanetsAnimal? animal, double ration, bool instructor = false)
        {
            int i = site.Region;
            var trial = stoneTrial!;
            if (crevices == null || !trial.CanExperiment || !trial.UseProfitableCatch ||
                trial.Species != 0 && trial.Species != site.SpeciesId || trial.Region != -1 && trial.Region != i) return;
            double prey = Math.Min(crevices[i].MatureSheltered, AvailableGrazerPrey(i) - founderStock);
            if (prey <= 0) return;

            int slot = site.Slot / RegionCount;
            var practices = hunter != null ? trial.Practices[slot] :
                inheritance!.WedgePractices[(slot / (hunters.Length + diversity!.Animals.Count) - 1) * hunters.Length +
                    slot % (hunters.Length + diversity.Animals.Count)];
            var practice = practices[i];
            if (instructor)
            {
                // Migrants bring a tool tradition, but still must demonstrate it locally.
                practice.FunctionalUseIntervals = 1;
                practice.ProfitableIntervals = 1;
                practice.InstructorPlusOne = i + 1;
            }
            else if (practice.FunctionalUseIntervals != 1 || !practice.PreviousWedgePaid) return;
            var ground = new StoneWedgeTrial.Ground(DepthAt(i), trial.Relief[i], RegionCount, prey);
            StoneWedgeTrial.Practice empty = default;
            var meal = StoneWedgeTrial.Resolve(ground.WithPrey(0, prey),
                new StoneWedgeTrial.Community(site.Stock, 0), default, 0, true, false, ref practice, ref empty);
            var tool = meal.First;
            if (!tool.DemonstratedProfitablePractice) return;
            practices[i] = practice;
            DebitStoneMeal(i, meal);
            RefreshStockCensus(Grazers);
            if (FirstProfitablePracticeYear < 0)
            {
                FirstProfitablePracticeYear = year;
                FirstProfitablePracticeSpeciesId = site.SpeciesId;
                FirstProfitablePracticeRegion = i;
            }
            TeachTool(site, ration, hunter?.Learning ?? animal!.Learning, tool.Shaped, tool.ShelteredCatch, tool.NetGain);
        }

        private void TeachTool(PlanetsSettlement site, double ration, double learning, double effort, double food, double net)
        {
            site.ToolEffort = effort;
            site.ToolHarvest = food;
            site.WorkingToolUses = 2;
            site.LocalLevel = 1;
            if (FirstToolUseYear < 0)
            {
                FirstToolUseYear = year;
                FirstToolUseRegion = site.Region;
                FirstToolUseSpeciesId = site.SpeciesId;
            }
            if (censusSlots.TryGetValue(SettlementPopulation(site), out var slot))
                foreach (var species in slot.Species)
                    if (species.Id == site.SpeciesId) species.Intelligent = true;
            site.Apprentices = Math.Min(effort * learning, .25 * net / .04);
            site.TeachingEffort = .04 * site.Apprentices;
            site.TrainedHelpers += site.Apprentices;
            site.Reserve = Math.Min(3 * ration, site.Reserve + net - site.TeachingEffort);
        }
    }
}
