using System;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsSpawningTripTests
    {
        [Theory]
        [InlineData(20008, false)]
        [InlineData(20068, true)]
        public void OneBroodChoosesOneFeedingBankAndPaysItsRoute(int seed, bool migrated)
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            // These seeds exercise a directly adjacent bank and a bank reached through a wet channel.
            var world = PlanetsSession.Create(config, seed, PlanetsSession.OriginalModel).World;
            var web = world.FoodWeb!;
            var land = web.Diversity!;
            var animal = land.Animals[1];
            var fish = web.Hunters[1];
            var margin = new PlanetsCoastObservation[web.RegionCount];
            double founder = .00010 / web.RegionCount;
            var neighbors = Enumerable.Range(0, web.RegionCount).Select(i => Physics.Neighbors(config, i)).ToArray();
            var donorStocks = new double[web.RegionCount];
            bool checkedBroods = false, founded = false;
            int farBank = -1;
            long observedYear = -1;
            web.FishCoastObserved += e => margin[e.Region] = e;
            web.FishFoundingDecision += (year, credit, remaining) =>
            {
                if (founded || credit <= 0 || credit < remaining) return;
                observedYear = year;
                double weightedBroods = 0;
                double Value(int bank) => margin[bank].Year == year && margin[bank].FounderNetFood > 0
                    ? 1 + margin[bank].FounderNetFood / animal.Upkeep : 0;
                for (int i = 0; i < web.RegionCount; i++)
                {
                    double stock = donorStocks[i] = fish.Population.BiomassAt(i);
                    double observed = animal.Sites[i];
                    if (observed <= 0) continue;
                    // A donor with several affordable routes cannot pledge the same brood
                    // twice. Including every wet channel here gives an upper bound even
                    // where some of the corridors have no productive habitat this tick.
                    double best = neighbors[i].Max(Value);
                    foreach (int channel in neighbors[i])
                        if (web.DepthAt(channel) > 0)
                            best = Math.Max(best, fish.MovementFraction * .98 * neighbors[channel].Max(Value));
                    double brood = Math.Min(.25 * stock, land.FishReproduction[i]);
                    Assert.True(observed <= brood * best + 1e-15);
                    weightedBroods += observed;
                }
                Assert.Equal(weightedBroods / (160 * founder), credit, 11);
                checkedBroods = true;
            };
            web.SpawningTrip += (year, donor, via, bank, paid) =>
            {
                if (founded) return;
                Assert.Equal(observedYear, year);
                Assert.Contains(via, neighbors[donor]);
                Assert.Contains(bank, neighbors[via]);
                Assert.True(web.DepthAt(donor) > 0 && web.DepthAt(via) > 0);
                Assert.Equal(FoodWebHabitat.Land, web.HabitatAt(bank));
                Assert.Equal(founder, .98 * paid, 15);
                Assert.Equal(donorStocks[donor] - paid, fish.Population.BiomassAt(donor), 15);
                Assert.True(fish.Population.BiomassAt(donor) >= founder);
                farBank = bank;
            };
            web.LandSpeciesChanged += e =>
            {
                if (founded || e.Kind != "founder" || e.Inherited || e.SpeciesId != animal.SpeciesId) return;
                Assert.Equal(observedYear, e.Year);
                Assert.Equal(fish.SpeciesId, e.ParentId);
                Assert.Equal(founder, animal.Population.BiomassAt(e.Region), 15);
                Assert.True(margin[e.Region].FounderNetFood > 0);
                if (migrated) Assert.Equal(farBank, e.Region);
                else
                {
                    Assert.Equal(-1, farBank);
                    Assert.True(margin[e.Region].StockedFish && margin[e.Region].MaxBroodInFounderUnits > 0);
                }
                founded = true;
            };
            world.AdvanceTo(4_350_000_000L);
            Assert.True(checkedBroods && founded);
        }
    }
}
