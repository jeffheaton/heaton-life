using System;
using System.Collections.Generic;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsSocietyTests
    {
        [Fact]
        public void EquallySuccessfulBroodsHaveNeutralFitnessEvenForSubnormalCohorts()
        {
            var site = new PlanetsSettlement(0, 0, 1, "Fish") { TrainedHelpers = 3 * double.Epsilon };
            var school = new PlanetsLearnedForaging();
            void Forage(long year, double food) =>
                school.Forage(site, year, stock: 1, upkeep: .1, ordinaryGain: -.05, access: 1,
                    learning: 1, manipulation: 1, firstPatch: food, secondPatch: 0, yield: 1,
                    out _, out _, out _);

            // The first survey admits two subnormal biomass units. The next interval
            // has no food to gather and both the realized return and tuition round to zero.
            Forage(1_000_000, 1);
            Assert.Equal(1, school.Probes);
            double oldShare = school.LongDevelopmentShare;
            Forage(2_000_000, 0);
            Assert.Equal(0, school.NetLearningReturn);
            Assert.Equal(.004 + .992 * oldShare, school.LongDevelopmentShare);
        }

        [Fact]
        public void RealSettlementsFeedTheirHatcheriesAndCanLoseAndRegainCooperation()
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            // Hold the coast fixed to compare consecutive operating seasons of the same hatchery.
            config.terrain_profile = Physics.ContinentalTerrain;
            var world = PlanetsEcology.WithCoastalCommunities(config, 20075);
            var societies = world.FoodWeb!.Societies!;
            var lost = new HashSet<(int, int)>();
            var seedChange = new Dictionary<PlanetsSettlement, double>();
            var staffChange = new Dictionary<PlanetsSettlement, double>();
            var foodChange = new Dictionary<PlanetsSettlement, double>();
            void RecordFood(PlanetsSettlement payer, PlanetsSettlement receiver, double sent, double received)
            {
                foodChange[payer] = foodChange.GetValueOrDefault(payer) - sent;
                foodChange[receiver] = foodChange.GetValueOrDefault(receiver) + received;
            }
            societies.MentorTravelPaid += RecordFood;
            bool sawShipment = false;
            societies.HusbandryShipped += cargo =>
            {
                sawShipment = true;
                Assert.NotEqual(cargo.Sender.Region, cargo.Receiver.Region);
                Assert.Equal(cargo.Sender.SpeciesId, cargo.Receiver.SpeciesId);
                Assert.True(cargo.Workers > 0 && cargo.SeedSent > 0 && cargo.FoodSent > 0);
                Assert.Equal(.85 * cargo.SeedSent, cargo.SeedReceived);
                Assert.Equal(.80 * cargo.FoodSent, cargo.FoodReceived);
                seedChange[cargo.Sender] = seedChange.GetValueOrDefault(cargo.Sender) - cargo.SeedSent;
                seedChange[cargo.Receiver] = seedChange.GetValueOrDefault(cargo.Receiver) + cargo.SeedReceived;
                RecordFood(cargo.Sender, cargo.Receiver, cargo.FoodSent, cargo.FoodReceived);
                staffChange[cargo.Sender] = staffChange.GetValueOrDefault(cargo.Sender) - cargo.Workers;
                staffChange[cargo.Receiver] = staffChange.GetValueOrDefault(cargo.Receiver) + cargo.Workers;
            };
            bool recovered = false, sawTeaching = false, sawFarm = false;
            societies.Changed += change =>
            {
                var key = (change.SpeciesId, change.Region);
                if (change.Level == 0) lost.Remove(key);
                if (change.PreviousLevel >= 2 && change.Level == 1) lost.Add(key);
                if (change.Level >= 2 && lost.Remove(key)) recovered = true;
            };
            for (long year = world.AgeYears + 1_000_000; year <= 5_000_000_000; year += 1_000_000)
            {
                // Capture the opening after all shorter field shifts. Only the final
                // ecology harvest belongs in this crop balance.
                world.AdvanceTo(year - 1);
                seedChange.Clear();
                staffChange.Clear();
                foodChange.Clear();
                var before = societies.Settlements.ToDictionary(s => s, s => (s.Nursery, s.Apprentices));
                world.AdvanceTo(year);
                foreach (var site in societies.Settlements)
                {
                    if (site.Apprentices > 0)
                    {
                        if (site.TeachingEffort > 0) sawTeaching = true;
                        else
                        {
                            // An outpost can arrive with trained pupils before it establishes.
                            // No instruction means its cohort must be unchanged from the opening.
                            Assert.True(site.FoundedByMigrants);
                            Assert.Equal(0, site.LocalLevel);
                            Assert.Equal(before[site].Apprentices, site.Apprentices);
                        }
                        // Undoing regional crew transfers can round down the last bit.
                        double rounding = 1e-14 * Math.Max(site.TrainedHelpers, Math.Abs(staffChange.GetValueOrDefault(site)));
                        Assert.True(site.TrainedHelpers - staffChange.GetValueOrDefault(site) + rounding >= site.Apprentices, $"Region {site.Region}: teaching {site.TeachingEffort}, apprentices {site.Apprentices}, staff {site.TrainedHelpers}, worker net {staffChange.GetValueOrDefault(site)}");
                    }
                    if (site.FarmFeed <= 0) continue;
                    sawFarm = true;
                    double opening = before.GetValueOrDefault(site).Nursery;
                    double stocked = opening + site.BroodstockAdded;
                    Assert.InRange(site.BroodstockAdded, 0, site.CooperativeCatch);
                    // In a pen, feed becomes grazer biomass. A field receives new plant growth
                    // diverted from wild vegetation. Both pay their own maintenance before harvest.
                    double actual = site.Nursery + site.ManagedHarvest - seedChange.GetValueOrDefault(site);
                    double expected = site.ManagedCrop ? .94 * stocked + site.FarmFeed : .92 * stocked + .40 * site.FarmFeed;
                    Assert.InRange(Math.Abs(actual - expected), 0, 1e-14);
                    if (site.LocalLevel == 3) Assert.True(site.Reserve - foodChange.GetValueOrDefault(site) > 0 && site.ManagedHarvest > 0, $"Region {site.Region}: settled without harvest or reserves");
                }
            }
            Assert.True(sawTeaching, "No locally taught cohort was observed.");
            Assert.True(sawFarm, "No farm fed its nursery.");
            Assert.True(recovered, "No settlement regained cooperation.");
            Assert.True(sawShipment, "No planting-stock shipment was observed.");
        }
    }
}
