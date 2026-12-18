using System.Collections.Generic;
using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsInheritanceTests
    {
        [Fact]
        public void RealOffspringDebitTheirParentAndFoundIndependentCommunities()
        {
            var config = PlanetStarters.All.Single(s => s.Id == "solar-earth").Config;
            // Under model 43 the second-generation population on 20049 establishes
            // in multiple regions at 3.356 billion years, after paying development costs.
            var world = PlanetsEcology.WithCoastalCommunities(config, 20049);
            var web = world.FoodWeb!;
            var births = new Dictionary<int, long>();
            bool spread = false, paidForDevelopment = false, extractedFood = false;
            bool grandchildBorn = false, grandchildSpread = false;
            var settlements = web.Societies!;
            web.LandSpeciesChanged += ev =>
            {
                if (!ev.Inherited) return;
                var child = web.InheritedAnimals.Single(a => a.SpeciesId == ev.SpeciesId);
                if (ev.Kind == "founder")
                {
                    births.Add(ev.SpeciesId, ev.Year);
                    Assert.NotEqual(ev.ParentId, ev.SpeciesId);
                    Assert.InRange(ev.SequenceCapacity - ev.ParentCapacity, 1, 2);
                    Assert.True(ev.AddedDevelopmentCost > 0);
                    var descendantParent = web.InheritedAnimals.SingleOrDefault(a => a.SpeciesId == ev.ParentId);
                    var donor = descendantParent?.Population ??
                        web.Hunters.SingleOrDefault(h => h.SpeciesId == ev.ParentId)?.Population ??
                        web.Diversity!.Animals.Single(a => a.SpeciesId == ev.ParentId).Population;
                    if (descendantParent != null)
                    {
                        grandchildBorn = true;
                        Assert.True(descendantParent.FoundingYear < ev.Year && donor.IsEstablished(ev.Region));
                        Assert.Equal(descendantParent.SequenceCapacity, child.ParentCapacity);
                        Assert.True(descendantParent.AddedDevelopmentCost < child.AddedDevelopmentCost);
                    }
                    int basal = PlanetsWorkshopCrew.AncestralCapacity(child.BodySize, child.Learning);
                    Assert.Equal(PlanetsFoodWeb.DevelopmentCost(child.BodySize, child.SequenceCapacity - basal),
                        child.AddedDevelopmentCost);
                    Assert.Equal(ev.ParentStockBefore - ev.FounderBiomass, donor.BiomassAt(ev.Region));
                    Assert.Equal(ev.FounderBiomass, child.Population.BiomassAt(ev.Region));
                    Assert.True(donor.BiomassAt(ev.Region) >= ev.FounderBiomass);
                    Assert.DoesNotContain(settlements.Settlements, s => s.SpeciesId == ev.SpeciesId);
                    Assert.False(web.HasStonePractice(ev.SpeciesId, ev.Region));
                }
                else if (ev.Kind == "established")
                {
                    Assert.True(ev.Year > births[ev.SpeciesId]);
                    spread |= child.Population.Count > 1;
                    grandchildSpread |= child.ParentCapacity > PlanetsWorkshopCrew.AncestralCapacity(child.BodySize, child.Learning)
                        && child.Population.Count > 1 && child.DevelopmentFoodPaid > 0;
                    paidForDevelopment |= child.DevelopmentFoodPaid > 0;
                    extractedFood |= child.FoodUnlocked > 0;
                }
            };
            settlements.Changed += ev =>
            {
                if (!births.TryGetValue(ev.SpeciesId, out long birth) || ev.Level < 1) return;
                Assert.True(ev.Year > birth);
                Assert.True(ev.Site.WorkingToolUses == 2 || web.HasStonePractice(ev.SpeciesId, ev.Region));
                if (ev.Level >= 4)
                    foreach (var transfer in ev.Site.Industry.Shipments())
                        Assert.Equal(ev.SpeciesId, settlements.SiteInRegion(ev.Site, transfer.Peer)!.SpeciesId);
            };
            world.AdvanceTo(5_000_000_000);
            Assert.NotEmpty(births);
            Assert.True(spread && paidForDevelopment && extractedFood);
            Assert.True(grandchildBorn && grandchildSpread);
        }

        [Fact]
        public void LongerDevelopmentTakesMoreFoodWithTheSameBody()
        {
            Assert.True(PlanetsFoodWeb.DevelopmentCost(.8, 2) > PlanetsFoodWeb.DevelopmentCost(.8, 1));
            Assert.True(PlanetsFoodWeb.DevelopmentCost(.08, 1) > PlanetsFoodWeb.DevelopmentCost(.8, 1));
            Assert.Equal(0, PlanetsFoodWeb.DevelopmentCost(.8, 0));
        }
    }
}
