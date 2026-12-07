using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsMicrobialWebTests
    {
        [Theory]
        [InlineData(1, true)]
        [InlineData(0, false)]
        public void FounderUsesAvailableEnergyAndOffspringNeedARealMeal(double sun, bool bacterial)
        {
            var web = new PlanetsMicrobialWeb(7);
            web.Start(100, sun);
            var population = bacterial ? web.Bacteria : web.Archaea;
            var other = bacterial ? web.Archaea : web.Bacteria;
            Assert.False(population.Established);
            Assert.Equal(100L, population.FoundedYear);
            double complex = 0;
            var total = web.Feed(200, population.Stock, 2 * PlanetsMicrobialWeb.Founder,
                0, sun, false, ref complex, 0);
            Assert.Equal(2.96 * PlanetsMicrobialWeb.Founder, total, 15);
            Assert.True(population.Established);
            Assert.Equal(-1L, other.FoundedYear);
            web.RetainHabitat(0, 300);
            Assert.False(population.Established);
            Assert.Equal(200L, population.EstablishedYear);
            Assert.Equal(0, population.Stock);
        }

        [Fact]
        public void PredatorsAndDecomposersMustBeFundedByAReproducingComplexParent()
        {
            var web = new PlanetsMicrobialWeb(5);
            web.Start(10, 1);
            double complex = 1;
            double opening = web.Bacteria.Stock;
            for (int i = 0; i < 300; i++)
                opening = web.Feed(20 + i, opening, .01, 1, 1, false, ref complex, 0);
            Assert.Equal(1, complex);
            Assert.Equal(-1L, web.Protists.FoundedYear);
            Assert.Equal(-1L, web.Fungi.FoundedYear);
            for (int i = 0; i < 300; i++)
                opening = web.Feed(350 + i, opening, .01, 1, 1, true, ref complex, 0);
            Assert.True(web.Protists.Established);
            Assert.True(web.Fungi.Established);
            Assert.Equal(1 - 2 * PlanetsMicrobialWeb.Founder, complex, 12);
            Assert.True(web.Protists.Stock < opening);
            web.RetainHabitat(0, 1000);
            Assert.Equal(0, web.Fungi.Stock);
            Assert.Equal(0, web.Protists.Stock);
        }
    }
}
