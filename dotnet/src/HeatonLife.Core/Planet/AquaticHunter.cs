namespace HeatonLife.Planet
{
    /// <summary>A local food-web event with the identity and ancestry of the species at the time.</summary>
    public readonly struct AquaticSpeciesEvent
    {
        public FoodWebEvent Change { get; }
        public int SpeciesId { get; }
        public int ParentId { get; }
        public string Name { get; }
        public string Group { get; }
        public string Trait { get; }

        internal AquaticSpeciesEvent(FoodWebEvent change, AquaticHunter hunter)
        {
            Change = change;
            SpeciesId = hunter.SpeciesId;
            ParentId = hunter.ParentId;
            Name = hunter.Name;
            Group = hunter.Group;
            Trait = hunter.Trait;
        }
    }

    /// <summary>An aquatic hunter with a feeding habitat, a movement cost tradeoff and regional populations.</summary>
    public sealed partial class AquaticHunter
    {
        public string Name { get; }
        public string Group { get; }
        public string Trait { get; }
        public string Diet { get; }
        public FoodWebPopulation Population { get; }
        public int SpeciesId { get; internal set; }
        public int ParentId { get; internal set; }
        public double TotalPreyEaten { get; internal set; }

        internal bool Shelf { get; }
        // These are traits of the two existing hunting body plans. Both must still
        // demonstrate a working stone tool before they can supply a workshop.
        internal double BodySize => Shelf ? .35 : .85;
        internal double Manipulation => Shelf ? .78 : .50;
        internal double Learning => Shelf ? .57 : .60;
        public double MaintenancePerBiomass => Upkeep;
        internal double Upkeep { get; }
        internal double MovementFraction { get; }
        internal double[] Sites { get; }
        internal string[] Loss { get; }
        internal double[] CatchRate { get; }

        internal AquaticHunter(int regionCount, int seed, bool shelf)
        {
            Shelf = shelf;
            Name = shelf ? "Shelf forager" : "Open-water hunter";
            Group = shelf ? "Invertebrates" : "Fish";
            Trait = shelf ? "Grasping limbs for collecting grazers near the shallow seafloor"
                : "An internal skeleton and sustained swimming in open water";
            Diet = "Algae-eating invertebrate grazers";
            Upkeep = shelf ? .05 : .065;
            MovementFraction = shelf ? .035 : .10;
            Population = new FoodWebPopulation(regionCount, Name, seed, shelf ? 453UL : 454UL);
            Sites = new double[regionCount];
            Loss = new string[regionCount];
            CatchRate = new double[regionCount];
        }

        // Maximum grazer biomass eaten per unit of hunter biomass in one deep-time interval.
        internal double AttackRate(double depthKm, double preyBiomass, int regionCount)
        {
            if (depthKm <= 0 || preyBiomass <= 0) return 0;
            double shelfAccess = 1 / (1 + depthKm / .2);
            // Surface grazers move beyond the bottom forager's reach as the seafloor deepens.
            double huntingRate = Shelf ? .70 * shelfAccess
                : .62 * (.40 + .60 * (1 - shelfAccess));
            return huntingRate * preyBiomass / (preyBiomass + .0006 / regionCount);
        }
    }
}
