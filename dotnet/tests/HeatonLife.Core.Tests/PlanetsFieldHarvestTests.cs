using System;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Full ecology harvests on land. Mirrored by test_planets_field_harvest.py.</summary>
    public sealed class PlanetsFieldHarvestTests
    {
        private const long Boundary = 4_001_000_000L;
        private const double Founder = .0001 / 8;

        private static (PlanetsSession session, PlanetsFoodWeb web, PlanetsSettlement site) Harvest(
            double plants = 1, bool crop = true, int level = 3, bool competitor = false, bool lapsed = false,
            double? pantry = null)
        {
            // Only region zero has wild plants, so total gross growth belongs to that patch.
            var config = new PlanetConfig(7, bands: 2, sectors: 4, waterInventory: .1)
            {
                opening = new RegionalOpening
                {
                    age_years = Boundary - 1,
                    elevation_km = new[] { .5, .1, .1, -.5, .1, .1, .1, .1 }
                }
            };
            var session = PlanetsSession.Create(config, 7);
            var web = session.World.FoodWeb!;

            void Populate(FoodWebPopulation pop, double units)
            {
                pop.Stock[0] = pop.LocalGrowth[0] = units * Founder;
                pop.Present[0] = pop.Established[0] = true;
                pop.RawOccupied = pop.Count = 1;
            }

            PlanetsSettlement Farm(string group, int speciesId, int units)
            {
                var animal = web.Diversity!.Animals.Single(a => a.Group == group);
                animal.SpeciesId = speciesId;
                Populate(animal.Population, units);
                var site = web.Societies!.Add(animal.CultureSlot * 8, 0, speciesId, group);
                site.Stock = site.Nursery = animal.Population.Stock[0];
                site.Reserve = site.ManagedHarvest = site.TrainedHelpers = .2 * site.Stock;
                site.ManagedCrop = crop;
                site.ProductiveHarvests = site.WorkingToolUses = site.SuccessfulTeams = 2;
                site.LocalLevel = level;
                web.Societies.Report(Boundary - 1, site, level, "Surveyed farm.");
                return site;
            }

            if (plants > 0) Populate(web.Shore!.Plants.Population, plants);
            var mammals = Farm("Mammals", 42, 10);
            if (pantry.HasValue)
            {
                mammals.HouseholdFood = pantry.Value;
                mammals.ManagedHarvest = mammals.Stock;
            }
            if (lapsed)
            {
                mammals.LocalLevel = 2;
                mammals.ProductiveHarvests = 0;
                web.Societies!.Report(Boundary - 1, mammals, 2, "Farming lapsed.");
            }
            if (competitor) Farm("Birds", 43, 30);
            // This season's rain must be applied before deciding which stands are tended.
            web.Diversity!.Moisture[0] = 0;
            session.AdvanceTo(Boundary);
            return (session, web, mammals);
        }

        [Fact]
        public void HarvestBetweenTwoShiftsChangesReportedBiomassOnlyOnce()
        {
            var (_, web, _) = Harvest();
            var plants = web.Shore!.Plants.Population;
            // Isolate the workshop census from ecology and household growth.
            double Sample(int years)
            {
                web.WorkBetweenHarvests(Boundary + years, .21, new());
                return web.IncludeRegionalLife(default, null).Biomass;
            }
            double opening = Sample(1);
            double amount = plants.BiomassAt(0) * .25;
            Assert.True(amount > 0);
            plants.Harvest(0, amount);
            double after = Sample(2);
            Assert.Equal(opening - amount, after, 12);
            Assert.Equal(after, Sample(3));
        }

        [Theory]
        [InlineData(true)]
        [InlineData(false)]
        public void WorkingFarmCultivatesAfterWildGrowthIsEaten(bool crop)
        {
            var (_, web, site) = Harvest(crop: crop);
            var shore = web.Shore!;
            Assert.True(shore.PlantGrowth > 0);
            Assert.Equal(0, shore.PlantProduction[0]);
            Assert.True(shore.Plants.Population.Stock[0] < Founder);
            // No wild supplement is available. The field can still grow from its own stock.
            double opening = 10 * Founder;
            double cultivated = .8 * opening * site.EnergyAccess * Math.Min(1, 2 * web.Diversity!.Moisture[0]);
            Assert.Equal(cultivated, site.FarmFeed, 15);
            Assert.Equal(shore.ForageBudget[0] - shore.PlantGrowth - cultivated, shore.FieldBudget[0], 15);
            double nursery = opening + site.BroodstockAdded;
            double growth = cultivated * (crop ? 1 : .4) - nursery * (crop ? .06 : .08);
            Assert.Equal(nursery + growth - opening, site.ManagedHarvest, 15);
            Assert.Equal(opening, site.Nursery, 15);
            Assert.Equal(.007 * opening, site.FieldTending, 15);
            Assert.True(site.CurrentLevel >= 3);
        }

        [Fact]
        public void SparseRootsAreProtectedThroughBothGrazingAndOrganizedGathering()
        {
            // Below one patch. Too little stock to send even one viable seed to a neighbor.
            var (_, web, site) = Harvest(plants: .05);
            var shore = web.Shore!;
            double bloom = web.SeasonalFront?.Offered ?? 0;
            double before = .94 * .05 * Founder + shore.PlantGrowth - bloom;
            double accessible = before * (before / Founder);
            Assert.True(shore.Tended[0]);
            Assert.True(shore.PlantsEaten > 0 && shore.PlantsEaten <= .22 * accessible);
            Assert.True(site.CooperativeCatch > 0);
            double remaining = shore.Plants.Population.Stock[0];
            Assert.True(remaining >= before - accessible && remaining < before - shore.PlantsEaten);
            Assert.Equal(remaining, shore.Plants.Population.LocalGrowth[0], 15);

            // An animal pen alone does not protect nearby roots.
            var (_, pens, _) = Harvest(plants: .05, crop: false);
            Assert.False(pens.Shore!.Tended[0]);
            Assert.True(pens.Shore.PlantsEaten > .22 * accessible);
            Assert.True(pens.Shore.Plants.Population.Stock[0] < remaining);
        }

        [Fact]
        public void FedGrowersTakeOnlyNewGrowthAndResumeForagingDuringAShortage()
        {
            var (_, fed, site) = Harvest(pantry: .55);
            var (_, hungry, _) = Harvest(pantry: .54);
            Assert.True(fed.Shore!.ForageCeiling[0] > 0);
            Assert.Equal(0, hungry.Shore!.ForageCeiling[0]);
            // All preexisting vegetation stays in place when the field covers maintenance.
            Assert.True(fed.Shore.Plants.Population.Stock[0] >= Founder);
            Assert.True(hungry.Shore.Plants.Population.Stock[0] < Founder);
            Assert.True(fed.Shore.PlantsEaten > 0 && fed.Shore.PlantsEaten < hungry.Shore.PlantsEaten);
            Assert.True(site.ManagedHarvest > 0);
        }

        [Fact]
        public void PreviousAndProjectedHarvestMustBothCoverNeedsAfterTending()
        {
            var (_, web, site) = Harvest(plants: 0);
            var animal = web.Diversity!.Animals.Single(a => a.Group == "Mammals");
            site.HouseholdFood = 1;
            site.Nursery = site.ManagedHarvest = site.Stock;
            Assert.True(web.ProvisionedGrowers(animal, 0, site.Stock, site.Stock));
            // Liquidating excess seed is not production.
            site.Nursery = 2 * site.Stock;
            Assert.False(web.ProvisionedGrowers(animal, 0, site.Stock, 0));
            site.Nursery = site.Stock;
            // A previous harvest just covering upkeep before field labor was insufficient.
            site.ManagedHarvest = animal.Upkeep * site.Stock / .4;
            Assert.True(site.FieldTending > 0);
            Assert.False(web.ProvisionedGrowers(animal, 0, site.Stock, site.Stock));
        }

        [Fact]
        public void AProvenCropCanRestartWithoutWildPlants()
        {
            var (_, web, site) = Harvest(plants: 0, lapsed: true);
            Assert.Equal(0, web.Shore!.PlantGrowth);
            Assert.True(site.ManagedHarvest > 0);
            Assert.Equal(1, site.ProductiveHarvests);
            Assert.Equal(2, site.CurrentLevel);
            web.WorkBetweenHarvests(Boundary + 100, .2, new() { site });
            Assert.True(site.ManagedHarvest > 0);
            Assert.Equal(2, site.ProductiveHarvests);
            Assert.True(site.CurrentLevel >= 3);
            Assert.Equal(0, web.Shore.Plants.Population.Stock[0]);
        }

        [Fact]
        public void LapsedCropEarnsItsSecondHarvestWithoutPublicWorks()
        {
            var (session, web, site) = Harvest(plants: 0, lapsed: true);
            Assert.Equal(0, site.Industry.PublicWorks);
            Assert.Equal(2, site.CurrentLevel);
            Assert.Equal(1, site.ProductiveHarvests);
            Assert.True(site.ManagedHarvest > 0);
            Assert.Equal(0, web.Shore!.Plants.Population.Stock[0]);
            session.AdvanceTo(Boundary + 100);
            Assert.Equal(2, site.ProductiveHarvests);
            Assert.True(site.CurrentLevel >= 3);
            Assert.True(site.ManagedHarvest > 0);
            Assert.Equal(0, web.Shore.Plants.Population.Stock[0]);
        }

        [Fact]
        public void SparseWildPlantsDoNotBlockAProvenCropFromRestarting()
        {
            var (session, web, site) = Harvest(plants: 2, lapsed: true);
            Assert.True(web.Shore!.PlantGrowth > 0);
            Assert.True(site.ManagedHarvest > 0);
            Assert.Equal(1, site.ProductiveHarvests);
            Assert.Equal(2, site.CurrentLevel);
            session.AdvanceTo(Boundary + 100);
            Assert.Equal(2, site.ProductiveHarvests);
            Assert.True(site.CurrentLevel >= 3);
        }

        [Fact]
        public void OnlyProvenCropsCanFarmWithoutWildPlants()
        {
            var (_, _, beginner) = Harvest(plants: 0, level: 2);
            var (_, _, pens) = Harvest(plants: 0, crop: false);
            Assert.Equal(0, beginner.ManagedHarvest);
            Assert.Equal(0, pens.ManagedHarvest);
            var (_, web, site) = Harvest(plants: 0);
            Assert.True(site.ManagedHarvest > 0 && web.CanCultivateSeed(site));
            site.Nursery = 0;
            Assert.False(web.CanCultivateSeed(site));
            site.Nursery = site.Stock;
            site.TrainedHelpers = 0;
            Assert.False(web.CanCultivateSeed(site));
            site.TrainedHelpers = .2 * site.Stock;
            web.Diversity!.Moisture[0] = 0;
            Assert.False(web.CanCultivateSeed(site));
            web.WorkBetweenHarvests(Boundary + 100, .2, new() { site });
            Assert.Equal(0, site.ManagedHarvest);
            Assert.Equal(0, site.FarmFeed);
        }

        [Fact]
        public void EmptyPatchesStillLimitTotalFieldProduction()
        {
            var (_, single, first) = Harvest(plants: 0);
            double budget = single.Shore!.FieldBudget[0] + first.FarmFeed;
            var (_, web, site) = Harvest(plants: 0, competitor: true);
            var birds = web.Societies!.Settlements.Single(s => s.SpeciesId == 43);
            Assert.Equal(budget, birds.FarmFeed, 15);
            Assert.Equal(0, web.Shore!.FieldBudget[0]);
            Assert.Equal(0, site.FarmFeed);
            Assert.Equal(0, site.ManagedHarvest);
        }

        [Fact]
        public void FieldRationsSupportWorkWithoutBecomingExtraBreedingStock()
        {
            static double Residents(PlanetsFoodWeb web) =>
                web.Diversity!.Animals.Single(a => a.Group == "Mammals").Population.Stock.Sum();

            var (_, sparse, site) = Harvest();
            Assert.True(site.ManagedHarvest > 0 && site.PaidLabor > 0);
            Assert.Equal(10 * Founder, Residents(sparse), 15);
            var (_, plentiful, _) = Harvest(plants: 20);
            Assert.True(Residents(plentiful) > 10 * Founder);
        }

        [Fact]
        public void OnlyTheSupplementComesFromWildPlants()
        {
            var (_, control, lapsed) = Harvest(plants: 10, level: 2);
            var (_, web, site) = Harvest(plants: 10);
            Assert.Equal(0, lapsed.FarmFeed);
            double standing = control.Shore!.Plants.Population.Stock[0];
            double gathered = .15 * (standing - Founder);
            Assert.True(gathered > 0);
            double cultivated = control.Shore.FieldBudget[0] - web.Shore!.FieldBudget[0];
            Assert.True(cultivated > 0);
            Assert.Equal(cultivated + gathered, site.FarmFeed, 15);
            Assert.Equal(standing - gathered, web.Shore.Plants.Population.Stock[0], 15);
        }

        [Theory]
        [InlineData(1.00, .55, .30, 2, false)]
        [InlineData(.99, .55, .30, 2, true)]
        [InlineData(1.00, .54, .30, 2, true)]
        [InlineData(1.00, .55, .10, 2, true)]
        [InlineData(1.00, .55, .30, 1, true)]
        public void OnlyASecureFarmSkipsTheWildSupplement(double rations, double pantry,
            double moisture, int harvests, bool gather)
        {
            var (_, web, site) = Harvest(plants: 10);
            var animal = web.Diversity!.Animals.Single(a => a.Group == "Mammals");
            double stock = animal.Population.Stock[0];
            site.Nursery = stock;
            site.Reserve = rations * (stock * (animal.Upkeep + animal.AddedDevelopmentCost));
            site.HouseholdFood = pantry;
            site.ProductiveHarvests = harvests;
            web.Diversity.Moisture[0] = moisture;
            var plants = web.Shore!.Plants.Population;
            double before = plants.Stock[0];
            Assert.True(before > Founder && plants.Established[0]);

            web.WorkBetweenHarvests(Boundary + 100, .2, new() { site });
            double capacity = .8 * stock * site.EnergyAccess;
            double cultivated = capacity * (2 * moisture);
            double supplement = gather ? Math.Min(.15 * (before - Founder), capacity - cultivated) : 0;
            Assert.True(cultivated > 0);
            Assert.Equal(cultivated + supplement, site.FarmFeed, 15);
            Assert.Equal(before - supplement, plants.Stock[0], 15);
        }

        [Fact]
        public void DryWorkshopCanCollectCropResidueWithoutWildPlants()
        {
            var (_, web, site) = Harvest(plants: 0);
            site.Industry.OpenSurvey(site, 6, Boundary);
            // A pending ceramic order requires a kiln even if native metal is abundant.
            var kiln = site.Industry.ConfigureMetalworking(0);
            kiln.requestedYear = Boundary;
            kiln.quotedInsulation = .01 * site.Stock;
            web.WorkBetweenHarvests(Boundary + 100, .2, new() { site });
            Assert.True(kiln.FuelGathered > 0 && kiln.FuelGathered <= .15 * site.ManagedHarvest);
            var plants = web.Shore!.Plants.Population;
            Assert.Equal(0, plants.Stock[0]);
            Assert.Equal(0, plants.LocalGrowth[0]);
        }

        [Fact]
        public void TwoFarmsCannotSpendTheSameRegionalAllowance()
        {
            var (_, web, site) = Harvest(competitor: true);
            var shore = web.Shore!;
            // Birds feed first, even though the mammal settlement was registered first.
            var birds = web.Societies!.Settlements.Single(s => s.SpeciesId == 43);
            Assert.Equal(shore.ForageBudget[0] - shore.PlantGrowth, birds.FarmFeed, 15);
            Assert.True(birds.ManagedHarvest > 0);
            Assert.Equal(0, shore.FieldBudget[0]);
            Assert.Equal(0, site.FarmFeed);
            Assert.Equal(0, site.ManagedHarvest);
            Assert.Equal(0, site.PaidLabor);
            Assert.True(site.CurrentLevel < 3);
        }

        private static long TrainCrew(PlanetsFoodWeb web, PlanetsSettlement site)
        {
            web.Societies!.Report(Boundary, site, 7, "Working town.");
            site.Industry.OpenSurvey(site, 7, Boundary);
            site.Apprentices = .02 * site.Stock;
            site.RenewFarming(Boundary);
            Assert.True(site.RenewalSurplus > .01);
            return site.FarmLapse!.Value;
        }

        [Fact]
        public void LocalReplacementIsPaidOnceAndPreservesOnlyUnpoweredCultivation()
        {
            (double, double, long) Trial(bool split)
            {
                var (session, web, site) = Harvest(plants: 0);
                long due = TrainCrew(web, site);
                Assert.Equal(Boundary + 89_279, due);
                double opening = site.Reserve;
                if (split)
                    foreach (long year in new[] { due - 1, due, due + 100 }) session.AdvanceTo(year);
                session.AdvanceTo(due + 200);
                Assert.True(site.CurrentLevel == 3 && site.KeepingFarms);
                Assert.Equal(6, site.RetainedFarmLevel);
                Assert.True(site.ProductiveHarvests == 2 && site.Industry.PowerConsumed == 0);
                Assert.Equal(opening - .04 * .002 * site.Stock * .02 * 36_429, site.Reserve);
                Assert.Equal(Boundary + 1_000_004, site.FarmLapse);
                return (site.Reserve, site.Nursery, web.RegionInhabitants(site));
            }
            Assert.Equal(Trial(false), Trial(true));
        }

        [Fact]
        public void TwoLocalHarvestsDoNotRescheduleAnotherTown()
        {
            (double, double, long) Trial(bool split)
            {
                var (session, web, site) = Harvest(plants: 0);
                var neighbor = web.Societies!.Add(site.Slot + 1, 1, site.SpeciesId, site.Group, founder: site);
                neighbor.Stock = neighbor.Labor = neighbor.Nursery = site.Stock;
                neighbor.ManagedHarvest = neighbor.TrainedHelpers = neighbor.Reserve = site.Stock;
                neighbor.ProductiveHarvests = 2;
                neighbor.LocalLevel = 3;
                long later = TrainCrew(web, neighbor), due = site.FarmLapse!.Value;
                Assert.True(site.CivilizationId == neighbor.CivilizationId && later > due + 200);
                if (split)
                {
                    session.AdvanceTo(due);
                    Assert.True(site.CurrentLevel == 2 && site.ProductiveHarvests == 0);
                    Assert.Equal(due + 100, session.World.NextCivilizationReviewYear);
                    session.AdvanceTo(due + 100);
                    Assert.True(site.CurrentLevel == 2 && site.ProductiveHarvests == 1);
                    Assert.Equal(due + 200, session.World.NextCivilizationReviewYear);
                }
                session.AdvanceTo(due + 200);
                Assert.True(site.CurrentLevel == 3 && site.ProductiveHarvests == 2);
                Assert.True(neighbor.CurrentLevel == 7 && neighbor.FarmLapse == later);
                Assert.Equal(neighbor.Stock, neighbor.Reserve);
                return (site.Reserve, site.Nursery, web.RegionInhabitants(site));
            }
            Assert.Equal(Trial(false), Trial(true));
        }

        [Theory]
        [InlineData("seed")]
        [InlineData("water")]
        [InlineData("workers")]
        [InlineData("reserve")]
        public void ALocalHandoffCannotRescueAnUnworkableField(string lost)
        {
            var (session, web, site) = Harvest(plants: 0);
            long due = TrainCrew(web, site);
            if (lost == "seed") site.Nursery = 0;
            else if (lost == "water") web.Diversity!.Moisture[site.Region] = 0;
            else if (lost == "workers") site.TrainedHelpers = 0;
            else site.Reserve = .04 * site.Stock;
            session.AdvanceTo(due + 200);
            Assert.True(site.CurrentLevel < 3 && site.ProductiveHarvests == 0);
            Assert.False(site.KeepingFarms);
            Assert.Equal(0, site.RetainedFarmLevel);
            Assert.Null(site.NextPlanting);
        }
    }
}
