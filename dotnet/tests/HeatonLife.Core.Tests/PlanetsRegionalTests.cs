using System.Linq;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>See spec/planets-regional.md and Python's test_planets_regional.py.</summary>
    public sealed class PlanetsRegionalTests
    {
        private static (PlanetsSocieties, PlanetsSettlement, PlanetsSettlement) Colony()
        {
            int[][] grid = { new[] { 1 }, new[] { 0, 2 }, new[] { 1, 3 }, new[] { 2 } };
            var culture = new PlanetsSocieties(4, grid);
            var capital = culture.Add(0, 0, 19, "Mammals", 10);
            capital.Stock = 1;
            culture.Report(10, capital, 9, "Network");
            var port = culture.Add(3, 3, 19, "Mammals", 10, founder: capital);
            port.Stock = 1;
            port.FoundedByMigrants = true;
            culture.Report(50, port, 2, "Learning");
            Assert.Same(capital.Civilization, port.Civilization);
            Assert.Equal(2, port.KnowledgeLevel);
            port.LocalLevel = 3;
            port.ManagedHarvest = .1;
            return (culture, capital, port);
        }

        [Fact]
        public void IndependentColonyKeepsPeopleAndLocalSkillsAndEarnsItsOwnHistory()
        {
            var (culture, capital, port) = Colony();
            var visitor = culture.Add(2, 2, 19, "Mammals", 51, surveyName: "Visitors");
            visitor.Stock = 1;
            culture.Report(51, visitor, 4, "Foreign neighbor");
            port.SetCivicCensus(new[] {
                new PlanetsCivilizationResidents(capital.CivilizationId, capital.CivilizationName, 80),
                new PlanetsCivilizationResidents(visitor.CivilizationId, visitor.CivilizationName, 20)
            });
            PlanetsSocietyChange change = default;
            culture.Changed += e => change = e;
            culture.Report(80, port, 3, "Local farms");
            var independent = port.Civilization;
            Assert.Equal(capital.CivilizationId, independent.ParentCivilizationId);
            Assert.Equal(3, independent.FoundingRegion);
            Assert.Equal(80, independent.FoundedYear);
            Assert.Equal(capital.SpeciesId, independent.FounderSpeciesId);
            Assert.Equal(new[] { (visitor.CivilizationId, 20L), (independent.Id, 80L) },
                port.CivicPopulationAt(100).Select(r => (r.CivilizationId, r.Inhabitants)));
            Assert.Equal(2, change.PreviousLevel);
            Assert.Contains("new government", change.Evidence);
            Assert.Equal(9, capital.KnowledgeLevel);
            Assert.Equal(3, port.KnowledgeLevel);
            Assert.Equal(0, port.Industry.PublicWorks);

            culture.Report(90, capital, 0, "Capital abandoned");
            culture.Report(92, port, 2, "Harvest lost");
            culture.Report(96, port, 3, "Replanted");
            Assert.Same(independent, port.Civilization);
            var history = culture.ObserveLevels(new[] { new PlanetsSettlementSnapshot(port, 100, 96) });
            Assert.Equal(9, history[0].PeakLevel);
            Assert.Equal(90, history[0].PreviousEndYear);
            Assert.Equal(3, history[2].PeakLevel);
            Assert.Equal(80, history[2].ActiveSinceYear);
            Assert.Equal(2, history[2].AdministrationNumber);
            Assert.Equal(90, history[0].PreviousUrbanEndYear);
            Assert.Equal(9, history[0].PreviousUrbanPeak);
            Assert.Equal(0, history[2].UrbanPeriodNumber);
            Assert.Null(history[2].PreviousUrbanEndYear);
            culture.Report(100, port, 4, "Independent city");
            var local = culture.ObserveLevels(new[] { new PlanetsSettlementSnapshot(port, 100, 100) })[2];
            Assert.Equal(1, local.UrbanPeriodNumber);
            Assert.Equal(100, local.UrbanSinceYear);
            Assert.Equal(4, local.UrbanPeak);
            Assert.Null(local.PreviousUrbanEndYear);
        }

        [Theory]
        [InlineData("town")]
        [InlineData("trade")]
        [InlineData("no harvest")]
        public void ContactOrNoHarvestKeepsOriginalGovernment(string contact)
        {
            var (culture, capital, port) = Colony();
            if (contact == "town")
            {
                var town = culture.Add(2, 2, 19, "Mammals", 52, founder: capital);
                town.Stock = 1;
                culture.Report(52, town, 1, "Town");
            }
            else if (contact == "trade")
            {
                // Let a shortage lead to a real shipment rather than counting a potential route.
                for (int t = 0; t < 100; t++)
                {
                    bool lean = t % 16 >= 6 && t % 16 < 13;
                    port.Industry.Produce(.10, .30, lean ? .025 : .35, .80, 3, 1);
                    capital.Industry.Produce(.10, lean ? .025 : .35, .30, .65, 0, 1.5);
                    PlanetsIndustry.Exchange(port.Industry, capital.Industry);
                    port.Industry.Finish();
                    capital.Industry.Finish();
                    if (port.Industry.RecordedTrades > 0) break;
                }
                Assert.True(port.Industry.RecordedTrades > 0);
            }
            else port.ManagedHarvest = 0;
            culture.Report(80, port, 3, "Local farms");
            Assert.Same(capital.Civilization, port.Civilization);
            Assert.Single(culture.Civilizations);
        }
    }
}
