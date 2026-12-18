using System;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsFoodWeb
    {
        internal static double InventionReadiness(PlanetsAnimal animal)
        {
            // The learner must copy four actions before demonstrating the technique alone.
            double reach = Math.Sqrt(animal.BodySize / (animal.BodySize + .5));
            double step = animal.Learning * Math.Min(1, animal.SequenceCapacity / 4.0) * reach;
            return step * step * step * step;
        }

        private double BankPrey(int i, out int donor)
        {
            double prey = ShorePrey(i, out donor);
            return donor < 0 ? 0 : Math.Min(prey, Math.Max(0, Grazers.Stock[donor] - founderStock));
        }

        private void TakeBankPrey(int donor, double caught)
        {
            if (caught <= 0) return;
            DebitHunterPrey(donor, caught);
            Shore!.GrazerSurplus[donor] = Math.Max(0, Shore.GrazerSurplus[donor] - caught);
            RefreshStockCensus(Grazers);
        }

        private void RepeatLandTrial(PlanetsSettlement site, PlanetsAnimal animal, FoodWebPopulation plants, double ration)
        {
            int i = site.Region;
            double available = plants.Established[i] ? Math.Max(0, plants.Stock[i] - founderStock) : 0;
            double prey = BankPrey(i, out int donor);
            double effort = .065 * site.Stock;
            double food = animal.PlantDiet * available + (1 - animal.PlantDiet) * prey;
            double success = site.MineralAccess * animal.Manipulation * food / (food + 4 * founderStock);
            double gathered = Math.Min(.12 * available, effort * success * animal.PlantDiet);
            double caught = Math.Min(.12 * prey, effort * success * (1 - animal.PlantDiet));
            double net = GrazingYield * (gathered + caught) - .035 * effort;
            if (net <= 0) return;
            plants.Harvest(i, gathered);
            plants.LocalGrowth[i] = Math.Max(0, plants.LocalGrowth[i] - gathered);
            TakeBankPrey(donor, caught);
            TeachTool(site, ration, animal.Learning, effort, gathered + caught, net);
        }

        private bool TeamHarvest(PlanetsSettlement site, double stock, double experienced, double material,
            double plantShare, ref double ediblePlant, ref double ediblePrey, ref double gain, out double teamPlants)
        {
            // One participant holds open a sheltered patch while the other takes the newly
            // accessible food. Harvest is limited by available partners, food and the ground.
            double team = Math.Min(.19 * stock, 2 * experienced);
            teamPlants = Math.Min(.15 * ediblePlant,
                team * material * plantShare * ediblePlant / (ediblePlant + 5 * founderStock));
            double teamPrey = Math.Min(.15 * ediblePrey,
                team * material * (1 - plantShare) * ediblePrey / (ediblePrey + 5 * founderStock));
            ediblePlant -= teamPlants;
            ediblePrey -= teamPrey;
            site.CooperativeCatch = teamPlants + teamPrey;
            site.CooperativeCost = .035 * team;
            double netTeam = GrazingYield * site.CooperativeCatch - site.CooperativeCost;
            gain += netTeam;
            if (netTeam > 0 && site.SuccessfulTeams < 2) site.SuccessfulTeams++;
            bool organized = site.SuccessfulTeams >= 2 && experienced >= .002 * stock;
            if (organized && netTeam > 0) site.LocalLevel = 2;
            // Which local resource is worth managing follows from *this* haul and this animal's
            // diet. Planted stands and live grazer pens both need labor and real local production.
            if (site.Nursery <= viableStock)
                site.ManagedCrop = plantShare * teamPlants >= (1 - plantShare) * teamPrey;
            double stocking = organized ? Math.Min(.34 * (site.ManagedCrop ? teamPlants : teamPrey),
                Math.Max(0, 3 * stock - site.Nursery)) : 0;
            site.BroodstockAdded = stocking;
            gain -= GrazingYield * stocking;
            site.Nursery += stocking;
            return organized;
        }

        // Additional returns on food left in the patch after ordinary foraging. All withdrawals
        // debit the resident vegetation or grazer population. Net gain already contains the
        // ordinary meal, the animal's maintenance and its travel costs.
        private double FeedLandSettlement(PlanetsAnimal animal, int region, double stock,
            double wildGain, double habitat, ref double ediblePlant, ref double ediblePrey)
        {
            var culture = societies;
            if (culture == null || habitat <= 0 || stock <= 0 || !animal.Population.Established[region])
                return wildGain;
            int slot = animal.CultureSlot * RegionCount + region;
            var site = culture.At(slot);
            double upkeep = stock * animal.Upkeep;
            double relief = stoneTrial!.Relief[region];
            double mineral = relief / (.25 + relief);
            double plantShare = animal.PlantDiet;
            double skill = animal.Manipulation;
            double usefulFood = plantShare * ediblePlant + (1 - plantShare) * ediblePrey;
            double material = mineral * skill;
            // Experimentation requires a fed local worker, a manipulable stone, and accessible
            // tough food. An unsuccessful experiment still consumes the worker's effort.
            bool canWork = usefulFood > viableStock && material > 0 && wildGain + upkeep > 0;
            bool works = canWork && (site?.WorkingToolUses > 0 ||
                culture.TriesTool(historySeed, Math.Min(.35, .06 * animal.Learning * material * stock / founderStock)
                    * InventionReadiness(animal)));
            double effort = works ? .065 * stock : 0;
            double success = works ? material * usefulFood / (usefulFood + 4 * founderStock) : 0;
            double toolPlants = Math.Min(.12 * ediblePlant, effort * success * plantShare);
            double toolPrey = Math.Min(.12 * ediblePrey, effort * success * (1 - plantShare));
            ediblePlant -= toolPlants;
            ediblePrey -= toolPrey;
            double toolFood = toolPrey + toolPlants;
            double gain = wildGain + GrazingYield * toolFood - .035 * effort;
            bool paid = GrazingYield * toolFood > .035 * effort;
            if (site == null)
            {
                if (!paid) return gain;
                site = culture.Add(slot, region, animal.SpeciesId, animal.Group, year);
            }
            site.Stock = stock;
            site.MineralAccess = mineral;
            double sun = initialFlux * (1 + brightening * (year / 1_000_000L)) * light[region];
            site.EnergyAccess = Math.Min(1, sun * exposed[regionBand[region]]);
            site.ToolEffort = effort;
            site.ToolHarvest = toolFood;
            if (paid && site.WorkingToolUses < 2) site.WorkingToolUses++;
            site.RepeatToolDue = paid && site.WorkingToolUses == 1 && site.Nursery <= 0;
            if (site.WorkingToolUses < 2)
            {
                IdleToolSite(site);
                return gain;
            }
            if (FirstToolUseYear < 0)
            {
                FirstToolUseYear = year;
                FirstToolUseRegion = region;
                FirstToolUseSpeciesId = animal.SpeciesId;
            }
            // Assess the previous harvest before adding seed from this meal.
            bool wild = Shore!.Plants.Population.Established[region];
            bool standingFarm = site.ManagedCrop ? CanCultivateSeed(site) :
                wild && site.LocalLevel >= 3 && site.ProductiveHarvests >= 2 &&
                site.Nursery > viableStock && relief > 0 && site.EnergyAccess > 0;
            site.LocalLevel = paid ? 1 : 0;
            bool teamRecentlyWorked = site.CooperativeCatch * GrazingYield > site.CooperativeCost || site.ManagedHarvest > 0;
            double experienced = Math.Min(.23 * stock, .91 * site.TrainedHelpers);
            // Handling practice or a working team provides actual demonstrators. New workers
            // can coordinate on the next meal only; charging apprentices takes available food.
            double teachers = (paid ? effort * animal.Learning : 0) + (teamRecentlyWorked ? experienced : 0);
            site.Apprentices = Math.Min(teachers, Math.Max(0, .23 * stock - experienced));
            site.TeachingEffort = .04 * site.Apprentices;
            site.TrainedHelpers = experienced + site.Apprentices;
            gain -= site.TeachingEffort;
            if (experienced < .002 * stock && site.Apprentices == 0) site.SuccessfulTeams = 0;

            bool organized = TeamHarvest(site, stock, experienced, material, plantShare,
                ref ediblePlant, ref ediblePrey, ref gain, out double teamPlants);
            site.FarmFeed = site.ManagedHarvest = site.FieldTending = 0;
            if (organized && site.Nursery > 0)
            {
                if (standingFarm)
                {
                    var (cultivated, gathered) = NurseryInputs(site, site.EnergyAccess, diversity!.Moisture[region],
                        wild ? ediblePlant : 0, Shore.FieldBudget[region], stock * (animal.Upkeep + animal.AddedDevelopmentCost));
                    Shore.FieldBudget[region] -= cultivated;
                    site.FarmFeed = cultivated + gathered;
                    ediblePlant -= gathered;
                }
                else if (site.ManagedCrop)
                {
                    // Starter plots still need a share of actual wild plant growth.
                    double unclaimedGrowth = Math.Max(0, diversity!.PlantProduction[region] - toolPlants - teamPlants);
                    double localGrowth = Math.Min(ediblePlant, unclaimedGrowth);
                    site.FarmFeed = Math.Min(.25 * localGrowth, site.Nursery * .80 * habitat);
                    ediblePlant -= site.FarmFeed;
                }
                else
                {
                    site.FarmFeed = Math.Min(.15 * ediblePlant,
                        .74 * site.Nursery * ediblePlant / (ediblePlant + 4 * founderStock));
                    ediblePlant -= site.FarmFeed;
                }
                double growthInput = site.ManagedCrop ? site.FarmFeed : GrazingYield * site.FarmFeed;
                double growth = growthInput - (site.ManagedCrop ? AlgalUpkeep : GrazerUpkeep) * site.Nursery;
                site.Nursery = Math.Max(0, site.Nursery + growth);
                double carry = standingFarm ? stock : 5 * stock;
                site.ManagedHarvest = Math.Min(site.Nursery, Math.Max(.48 * Math.Max(0, growth), site.Nursery - carry));
                site.Nursery -= site.ManagedHarvest;
                site.FieldTending = .007 * Math.Min(site.Nursery, stock);
                gain += GrazingYield * site.ManagedHarvest - site.FieldTending;
                if (site.FarmFeed > 0 && GrazingYield * site.ManagedHarvest > site.FieldTending) site.LocalLevel = 2;
            }
            else site.Nursery *= 1 - (site.ManagedCrop ? AlgalUpkeep : GrazerUpkeep);
            if (site.TrainedHelpers > 0)
            {
                site.LearnedForaging ??= new PlanetsLearnedForaging();
                site.LearnedForaging.Forage(site, year, stock, upkeep, wildGain, habitat, animal.Learning,
                    animal.Manipulation, plantShare * ediblePlant, (1 - plantShare) * ediblePrey, GrazingYield,
                    out double extraPlants, out double extraPrey, out double tuition);
                ediblePlant -= extraPlants; ediblePrey -= extraPrey;
                gain += GrazingYield * (extraPlants + extraPrey) - tuition;
            }
            if (site.FoodPress != null)
            {
                site.FoodPress.Harvest(year, upkeep, gain, site.Reserve, plantShare, ediblePlant, ediblePrey,
                    GrazingYield, out double groundPlants, out double shelled);
                ediblePlant -= groundPlants;
                ediblePrey -= shelled;
                gain += GrazingYield * (groundPlants + shelled);
            }
            gain += FollowSeason(site, stock, upkeep, wildGain, animal.Manipulation, animal.Learning, plantShare, animal.MovementRate);
            double remaining = ProvisionSettlement(site, upkeep, gain);
            // Extra field rations support residents and work, as on the workshop clock.
            return standingFarm ? Math.Min(remaining, Math.Max(0, gain - GrazingYield * site.ManagedHarvest)) : remaining;
        }
    }
}
