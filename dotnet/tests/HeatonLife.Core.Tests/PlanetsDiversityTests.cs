using System.Collections.Generic;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsDiversityTests
    {
        [Fact]
        public void ADerivedAnimalPaysForTheFounderOfANewBodyPlan()
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            // This history produces a new body plan from a previously derived animal.
            var world = PlanetsSession.Create(config, 20001, PlanetsSession.OriginalModel).World;
            var web = world.FoodWeb!;
            bool foundDerivedParent = false;
            web.LandSpeciesChanged += birth =>
            {
                if (birth.Kind != "founder" || birth.Inherited) return;
                var parent = web.InheritedAnimals.SingleOrDefault(a => a.SpeciesId == birth.ParentId);
                if (parent == null) return;
                var child = web.Diversity!.Animals.Single(a => a.SpeciesId == birth.SpeciesId);
                Assert.True(parent.IsInherited);
                Assert.NotEqual(parent.Group, child.Group);
                Assert.Equal(parent.SpeciesId, child.ParentId);
                Assert.Equal(birth.ParentStockBefore - birth.DonorDebit, parent.Population.BiomassAt(birth.DonorRegion));
                Assert.Equal(birth.FounderBiomass, child.Population.BiomassAt(birth.Region));
                Assert.True(birth.DonorDebit >= birth.FounderBiomass && birth.FounderBiomass > 0);
                foundDerivedParent = true;
            };
            world.AdvanceTo(3_000_000_000);
            Assert.True(foundDerivedParent);
        }

        [Fact]
        public void MoistureInsulationAndUpkeepReverseTheGroundForagersFoodAdvantage()
        {
            var animals = new PlanetsDiversity(1, 42).Animals;
            var amphibian = animals.Single(a => a.Group == "Amphibians");
            var mammal = animals.Single(a => a.Group == "Mammals");

            // Same encounters and food quality in both comparisons; only warmth and wetness change.
            double Net(PlanetsAnimal animal, double water, double warmth)
            {
                double habitat = PlanetsFoodWeb.LandHabitat(animal, water, warmth);
                PlanetsFoodWeb.FeedingRates(animal, habitat, .50, .90, out double plants, out double prey);
                return .40 * (plants + prey) - animal.Upkeep;
            }

            Assert.True(Net(amphibian, 1, 1) > Net(mammal, 1, 1));
            Assert.True(Net(amphibian, .2, .3) < Net(mammal, .2, .3));
            Assert.True(Net(mammal, .2, .3) > 0);
            Assert.True(Net(mammal, 0, 1) < 0);
            Assert.True(mammal.Upkeep > amphibian.Upkeep);
            Assert.Equal(0, PlanetsFoodWeb.ReproductiveOutput(-.001, .10));
        }

        [Fact]
        public void FounderNeedsEnoughExposedFoodToFeedTheWholeCohort()
        {
            var animal = new PlanetsDiversity(1, 1).Animals.Single(a => a.Group == "Amphibians");
            const double habitat = .9;
            // An infinitesimal forager's encounter rate can be positive while the batch
            // competes for too little exposed prey to meet its actual upkeep.
            const double prey = .75;
            PlanetsFoodWeb.FeedingRates(animal, habitat, 0, prey / (2 + prey), out _, out double rate);
            Assert.True(.4 * rate > animal.Upkeep);
            Assert.True(PlanetsFoodWeb.FounderFoodBalance(animal, habitat, 0, prey, 1) < 0);
            double fed = PlanetsFoodWeb.FounderFoodBalance(animal, habitat, 4, 12, 1);
            Assert.True(fed > 0);
            Assert.Equal(fed, PlanetsFoodWeb.FounderFoodBalance(animal, habitat, .004, .012, .001), 12);
            Assert.Equal(-animal.Upkeep, PlanetsFoodWeb.FounderFoodBalance(animal, 0, 4, 12, 1));
        }

        [Fact]
        public void FirstAmphibiousFounderLandsWhereItsBodyCanFeedAndItsParentReproduced()
        {
            var cfg = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            var world = PlanetsEcology.WithCoastalCommunities(cfg, 20068);
            var web = world.FoodWeb!;
            var margin = new PlanetsCoastObservation[web.RegionCount];
            long birth = -1;
            bool established = false;
            web.FishCoastObserved += e => margin[e.Region] = e;
            web.LandSpeciesChanged += e =>
            {
                if (e.Group != "Amphibians" || e.Inherited) return;
                if (e.Kind == "founder" && birth < 0)
                {
                    var obs = margin[e.Region];
                    Assert.Equal(e.Year, obs.Year);
                    Assert.True(obs.CanFound && obs.AdjacentFish && obs.StockedFish);
                    Assert.True(obs.FounderNetFood > 0 && obs.MaxBroodInFounderUnits > 0);
                    Assert.Equal(FoodWebHabitat.Land, web.HabitatAt(e.Region));
                    birth = e.Year;
                }
                if (e.Kind == "established") established = true;
            };
            world.AdvanceTo(3_510_000_000);
            Assert.True(birth > 0 && established);
        }

        [Fact]
        public void NewGroundSpeciesGrowWhileTheirLivingAncestorStillOccupiesThePlanet()
        {
            var cfg = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            var world = PlanetsEcology.WithCoastalCommunities(cfg, 20001);
            var web = world.FoodWeb!;
            var animals = web.Diversity!.Animals;
            var lineage = new Dictionary<int, int>();
            bool coexisting = false;
            double founder = .0001 / web.RegionCount;
            web.LandSpeciesChanged += e =>
            {
                if (e.Inherited) return;
                var animal = animals.Single(a => a.SpeciesId == e.SpeciesId);
                if (e.Kind == "founder")
                {
                    Assert.True(e.ParentId > 0);
                    Assert.NotEqual(e.ParentId, e.SpeciesId);
                    lineage.Add(e.SpeciesId, e.ParentId);
                    Assert.Equal(founder, animal.Population.BiomassAt(e.Region), 15);
                    return;
                }
                if (e.Kind != "established") return;
                Assert.Equal(lineage[e.SpeciesId], e.ParentId);
                Assert.True(animal.Population.BiomassAt(e.Region) >= 2 * founder);
                if (animals.Any(a => a.SpeciesId == e.ParentId && a.Population.Count > 0))
                    coexisting = true;
            };
            world.AdvanceTo(5_000_000_000);
            Assert.True(coexisting);
        }
    }
}
