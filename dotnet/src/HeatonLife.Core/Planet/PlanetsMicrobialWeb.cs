using System;

namespace HeatonLife.Planet
{
    /// <summary>One ecological guild in the area-weighted ancestral biosphere. Current established
    /// status follows the living population. First occurrence and establishment survive extinction.</summary>
    public sealed partial class PlanetsMicrobialPopulation
    {
        public double Stock { get; internal set; }
        public long FoundedYear { get; private set; } = -1;
        public long EstablishedYear { get; private set; } = -1;
        public bool Established { get; private set; }

        internal void Found(long year)
        {
            Stock = PlanetsMicrobialWeb.Founder;
            Established = false;
            if (FoundedYear < 0) FoundedYear = year;
        }

        internal void Check(long year)
        {
            if (Stock < PlanetsMicrobialWeb.Founder * .01) { Stock = 0; Established = false; }
            else if (Stock >= 2 * PlanetsMicrobialWeb.Founder)
            {
                Established = true;
                if (EstablishedYear < 0) EstablishedYear = year;
            }
        }
    }

    /// <summary>Two competing primary metabolisms, microscopic predators, and absorptive decomposers.
    /// These stocks share the global biosphere's 12-band habitat and energy budget.</summary>
    public sealed partial class PlanetsMicrobialWeb
    {
        internal const double Founder = 1e-7;
        public PlanetsMicrobialPopulation Bacteria { get; } = new PlanetsMicrobialPopulation();
        public PlanetsMicrobialPopulation Archaea { get; } = new PlanetsMicrobialPopulation();
        public PlanetsMicrobialPopulation Protists { get; } = new PlanetsMicrobialPopulation();
        public PlanetsMicrobialPopulation Fungi { get; } = new PlanetsMicrobialPopulation();

        private readonly Pcg32 random;
        private double alternateWait, grazerWait, decomposerWait, litter;

        internal PlanetsMicrobialWeb(int seed)
        {
            random = new Pcg32(unchecked((ulong)seed), 495);
            alternateWait = Draw();
            grazerWait = Draw();
            decomposerWait = Draw();
        }

        private double Draw() => -DetMath.Log(random.Uniform());

        internal void Start(long year, double surfaceShare)
        {
            // A founder's available energy source biases which metabolism it can support.
            (random.Uniform() < surfaceShare ? Bacteria : Archaea).Found(year);
        }

        internal void RetainHabitat(double fraction, long year)
        {
            Bacteria.Stock *= fraction;
            Archaea.Stock *= fraction;
            Protists.Stock *= fraction;
            Fungi.Stock *= fraction;
            litter *= fraction;
            Check(year);
        }

        internal void PartitionPrimary(double total)
        {
            // The core pays new complex-cell founders out of this same primary biomass.
            double sum = Bacteria.Stock + Archaea.Stock;
            if (sum <= 0 || sum == total) return;
            double bacteria = total * (Bacteria.Stock / sum);
            Bacteria.Stock = bacteria;
            Archaea.Stock = Math.Max(0, total - bacteria);
        }

        private static double Share(double first, double second) => first + second > 0 ? first / (first + second) : 0;

        private bool Bud(ref double wait, double production, ref double parent, PlanetsMicrobialPopulation daughter, long year)
        {
            if (daughter.Stock > 0 || parent < 4 * Founder || production <= 0) return false;
            wait -= production;
            if (wait > 0) return false;
            parent -= Founder;
            daughter.Found(year);
            wait = Draw();
            return true;
        }

        internal double Feed(long year, double opening, double basicMeal, double complexMeal, double sun,
            bool reproducingComplex, ref double complex, double tissue)
        {
            // Older snapshots can carry unnamed primary life. Keep it unnamed until a new origin.
            if (Bacteria.Stock + Archaea.Stock <= 0 && opening > 0) return PlanetsEcology.LivePrimary(opening, basicMeal);
            PartitionPrimary(opening);
            double bacteria = Bacteria.Stock, archaea = Archaea.Stock;
            // Specialists compete for the same fixed meal. Light harvesters capture light more
            // effectively, mineral specialists capture chemical production more effectively.
            double bacterialMeal = basicMeal * (sun * Share(bacteria, .18 * archaea)
                + (1 - sun) * Share(.18 * bacteria, archaea));
            double archaealMeal = basicMeal - bacterialMeal;
            Bacteria.Stock = .96 * bacteria + bacterialMeal;
            Archaea.Stock = .96 * archaea + archaealMeal;
            // A new metabolism can spread only through paid divisions in usable habitat.
            if (archaea == 0 && bacteria > 0)
            {
                double parent = Bacteria.Stock;
                Bud(ref alternateWait, bacterialMeal * (1 - sun), ref parent, Archaea, year);
                Bacteria.Stock = parent;
            }
            else if (bacteria == 0 && archaea > 0)
            {
                double parent = Archaea.Stock;
                Bud(ref alternateWait, archaealMeal * sun, ref parent, Bacteria, year);
                Archaea.Stock = parent;
            }

            // Part of organic turnover becomes accessible litter; weathering and export remove
            // the remainder. The living core has already charged these stocks for maintenance.
            litter = .72 * litter + .25 * (.04 * opening + .09 * tissue);
            double totalPrey = Bacteria.Stock + Archaea.Stock;
            if (reproducingComplex)
            {
                Bud(ref grazerWait, complexMeal * totalPrey / (.001 + totalPrey), ref complex, Protists, year);
                Bud(ref decomposerWait, complexMeal * litter / (.0005 + litter), ref complex, Fungi, year);
            }
            litter += .25 * .075 * complex;
            double eaten = Math.Min(.012 * totalPrey, Protists.Stock * .62 * totalPrey / (.0003 + totalPrey));
            double eatenBacteria = eaten * Share(Bacteria.Stock, Archaea.Stock);
            Bacteria.Stock -= eatenBacteria;
            Archaea.Stock -= eaten - eatenBacteria;
            double decomposed = Math.Min(litter, Fungi.Stock * .52 * litter / (.00004 + litter));
            litter -= decomposed;
            Protists.Stock = .91 * Protists.Stock + .40 * eaten;
            Fungi.Stock = .925 * Fungi.Stock + .42 * decomposed;
            Check(year);
            return Bacteria.Stock + Archaea.Stock;
        }

        private void Check(long year)
        {
            Bacteria.Check(year); Archaea.Check(year); Protists.Check(year); Fungi.Check(year);
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        internal int EvolutionSeed => historySeed;
    }
}
