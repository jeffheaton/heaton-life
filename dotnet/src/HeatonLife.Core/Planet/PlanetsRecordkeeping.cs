using System;

namespace HeatonLife.Planet
{
    /// <summary>Clerks record payroll stores in absolute biomass and supplier deliveries per resident.
    /// A new cohort can read a tally only if its predecessors trained a successor.</summary>
    public sealed partial class PlanetsRecordkeeping
    {
        private partial struct Tally
        {
            public int Peer;
            public bool Food;
            public double Quantity;
            public long Year;
        }

        private readonly Pcg32 random;
        private Tally[]? tallies;
        private int tallyCount;
        private bool trainedSuccessors, validated;
        private long year, trainedYear;
        private double customaryFood, customaryOre, previousIncoming;
        private int previousPeer = -1;
        private bool previousFood;
        private double previousIssue;

        /// <summary>Food set aside for the next paid workshop in absolute biomass.</summary>
        public double StoredRations { get; private set; }
        public double IssuedRations { get; private set; }
        public int GranaryLessons { get; private set; }
        public bool OperatingGranary => IssuedRations > 0 && previousIssue > 0;

        internal double AvailableRations => .8 * StoredRations;

        internal double IssueRations(double payroll)
        {
            // Draw one surviving lot. The unused balance spoils before the next cohort.
            double issued = Math.Min(payroll, AvailableRations);
            StoredRations = 0;
            return issued;
        }

        internal void RecordGranary(double deposited, double issued)
        {
            StoredRations = deposited;
            IssuedRations = issued;
            GranaryLessons++;
        }

        public bool HasNotation { get; private set; }
        public bool HasReaders { get; private set; }
        public bool HasTradition => HasReaders && validated;
        public int Inventions { get; private set; }
        public int Lessons { get; private set; }
        public int ShortageUses { get; private set; }
        public int PhysicalTrades { get; private set; }
        public int RecordMarks { get; private set; }
        public int LastUsePeer { get; private set; } = -1;
        public bool LastUseFood { get; private set; }
        public double LastUseRecordedQuantity { get; private set; }
        public double LastUseShortfall { get; private set; }
        public double LastUseUsualInventory { get; private set; }
        public double LastUseAvailableInventory { get; private set; }
        public double LastUsePopulation { get; private set; }
        public double LastUseBaselineOre { get; private set; }
        public double LastUseBaselineFood { get; private set; }
        public double LastUseShippedOre { get; private set; }
        public double LastUseShippedFood { get; private set; }
        public long LastUseYear { get; private set; } = -1;
        public long LastUseRecordYear { get; private set; } = -1;
        public long LastUseTaughtYear { get; private set; } = -1;

        internal PlanetsRecordkeeping(int seed, int speciesId, int region)
        {
            ulong site = (uint)speciesId * 4294967296UL + (uint)region;
            random = new Pcg32((uint)seed, unchecked(site + 1307));
        }

        internal void MovePartners(int[] destination)
        {
            if (previousPeer >= 0) previousPeer = destination[previousPeer];
            for (int i = 0; i < tallyCount; i++)
                tallies![i].Peer = destination[tallies[i].Peer];
        }

        private double foodTarget, oreTarget;
        internal void Begin(long age, double food, double ore)
        {
            previousIssue = IssuedRations;
            StoredRations = IssuedRations = 0;
            trainedYear = year;
            year = age >= 0 ? age : year + 1_000_000;
            HasReaders = HasNotation = trainedSuccessors;
            if (!HasReaders) { validated = false; tallyCount = 0; }
            trainedSuccessors = false;
            PhysicalTrades = RecordMarks = 0;
            // A trading shortage is a material loss of working inventory against the recent
            // provisioned level. A high price or a different local mineral grade alone cannot earn one.
            foodTarget = customaryFood;
            oreTarget = customaryOre;
            customaryFood += .25 * (food - customaryFood);
            customaryOre += .25 * (ore - customaryOre);
        }

        internal void Idle()
        {
            Begin(-1, 0, 0);
            HasReaders = HasNotation = validated = false;
            tallyCount = 0;
            previousPeer = -1;
        }

        // Return an extra order in absolute cargo mass beyond the ordinary two-sided barter.
        internal double Request(int peer, bool needFood, double available, double baseline, double population,
            out int note, out double shortfall)
        {
            note = -1;
            shortfall = 0;
            if (!HasReaders || tallies == null) return 0;
            double usual = needFood ? foodTarget : oreTarget;
            double afterBarter = available + baseline / population;
            if (afterBarter >= .85 * usual) return 0;
            for (int i = 0; i < tallyCount; i++)
            {
                var old = tallies[i];
                if (old.Peer != peer || old.Food != needFood || old.Year > trainedYear) continue;
                note = i;
                shortfall = usual - afterBarter;
                return population * Math.Min(shortfall, old.Quantity);
            }
            return 0;
        }

        internal void Use(int note, double shortfall, double population, double available, double baselineOre,
            double baselineFood, double shippedOre, double shippedFood)
        {
            var old = tallies![note];
            validated = true;
            ShortageUses++;
            LastUsePeer = old.Peer; LastUseFood = old.Food; LastUseRecordedQuantity = old.Quantity;
            LastUseUsualInventory = old.Food ? foodTarget : oreTarget;
            LastUseAvailableInventory = available;
            LastUseShortfall = shortfall; LastUsePopulation = population;
            LastUseBaselineOre = baselineOre; LastUseBaselineFood = baselineFood;
            LastUseShippedOre = shippedOre; LastUseShippedFood = shippedFood;
            LastUseRecordYear = old.Year; LastUseTaughtYear = trainedYear; LastUseYear = year;
        }

        // Check both lots before the new delivery overwrites the old receipt.
        internal long EarlierDelivery(int peer, bool food, double incoming)
        {
            const double minimumLot = .003;
            if (!HasReaders || tallies == null || incoming < minimumLot) return -1;
            for (int i = 0; i < tallyCount; i++)
            {
                var old = tallies[i];
                if (old.Peer == peer && old.Food == food && old.Quantity >= minimumLot &&
                    old.Year <= trainedYear && old.Year < year) return old.Year;
            }
            return -1;
        }

        // Both clerks verify a shipment together or neither spends the extra labor.
        internal bool Reconcile(PlanetsRecordkeeping other, ref double labor, ref double otherLabor)
        {
            const double cost = .001;
            if (!trainedSuccessors || !other.trainedSuccessors || labor < cost || otherLabor < cost) return false;
            labor -= cost;
            otherLabor -= cost;
            validated = other.validated = true;
            return true;
        }

        internal bool ObserveTrade(int peer, bool receivedFood, double incoming, ref double labor)
        {
            PhysicalTrades++;
            // Remembering the most recent oral exchange is enough to notice a change of supplier,
            // commodity or consignment. Only a written tally can guide a later cohort's shipment.
            double variation = previousPeer != peer || previousFood != receivedFood ? 1 :
                Math.Abs(incoming - previousIncoming) / Math.Max(incoming, previousIncoming);
            bool workload = previousPeer >= 0 && variation > .10;
            previousPeer = peer;
            previousFood = receivedFood;
            previousIncoming = incoming;
            const double markingWork = .001, teachingWork = .003, experimentWork = .002;
            if (!HasNotation)
            {
                // A working payroll gives clerks practice even on a steady route.
                bool clerk = OperatingGranary;
                if (!(clerk || workload) || labor < experimentWork + markingWork) return false;
                labor -= experimentWork;
                double chance = clerk ? incoming / (.01 + incoming) : variation * incoming / (.02 + incoming);
                if (random.Uniform() >= chance) return false;
                Inventions++;
                HasNotation = true;
            }
            if (labor < markingWork) return false;
            labor -= markingWork;
            if (tallies == null) tallies = new Tally[8]; // Both commodities for each of four neighbors.
            int at = 0;
            while (at < tallyCount && (tallies[at].Peer != peer || tallies[at].Food != receivedFood)) at++;
            if (at == tallyCount)
            {
                if (at == tallies.Length) Array.Resize(ref tallies, 2 * tallies.Length);
                tallyCount++;
            }
            tallies[at] = new Tally { Peer = peer, Food = receivedFood, Quantity = incoming, Year = year };
            RecordMarks++;
            if (!trainedSuccessors && labor >= teachingWork)
            {
                labor -= teachingWork;
                trainedSuccessors = true;
                Lessons++;
            }
            return true;
        }
    }
}
