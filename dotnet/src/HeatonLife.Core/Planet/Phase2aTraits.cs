using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

namespace HeatonLife.Planet
{
    /// <summary>Universal ecological settings in CT2. Geological time is in Myr.</summary>
    public sealed class Phase2aLaws
    {
        public double Gamma = 1, Chi = 1, Beta = 1, Lv = 80;
        public double K = .1, G = 6, M = .25, Eta = .65, Dm = .1, WT = .30;
        public double F = .001, Lo = .08, Lx = .005, Ax = .015, TauO = 5;
        // The rule identity retains the cultural settings even while the phase mask disables those channels.
        public double Lu = 2, Lc = .02, TauV = 500, TauD = 500, TauF = 500, TauA = 500, FW = .001, Rho = .25;
        public const string Prefix = "HLP/1.0|P012|CT2|L2";
        public double Viable => K * F;

        private static readonly (string name, double min, double max, Func<Phase2aLaws, double> get,
            Action<Phase2aLaws, double> set)[] Fields =
        {
            ("lo", 0, 1, l => l.Lo, (l, v) => l.Lo = v),
            ("lv", 0, 800, l => l.Lv, (l, v) => l.Lv = v),
            ("lu", 0, 20, l => l.Lu, (l, v) => l.Lu = v),
            ("lc", 0, 0.2, l => l.Lc, (l, v) => l.Lc = v),
            ("lx", 0, 0.1, l => l.Lx, (l, v) => l.Lx = v),
            ("tauV", 10, 5000, l => l.TauV, (l, v) => l.TauV = v),
            ("tauD", 10, 50000, l => l.TauD, (l, v) => l.TauD = v),
            ("tauF", 10, 10000, l => l.TauF, (l, v) => l.TauF = v),
            ("tauA", 10, 10000, l => l.TauA, (l, v) => l.TauA = v),
            ("K", 0.01, 1, l => l.K, (l, v) => l.K = v),
            ("g", 1, 30, l => l.G, (l, v) => l.G = v),
            ("m", 0.05, 2, l => l.M, (l, v) => l.M = v),
            ("eta", 0.2, 0.9, l => l.Eta, (l, v) => l.Eta = v),
            ("Dm", 0.001, 1, l => l.Dm, (l, v) => l.Dm = v),
            ("wT", 0.1, 0.6, l => l.WT, (l, v) => l.WT = v),
            ("f", 0.0001, 0.02, l => l.F, (l, v) => l.F = v),
            ("fW", 0.0001, 0.02, l => l.FW, (l, v) => l.FW = v),
            ("Ax", 0.001, 1, l => l.Ax, (l, v) => l.Ax = v),
            ("tauO", 0.1, 100, l => l.TauO, (l, v) => l.TauO = v),
            ("rho", 0, 0.9, l => l.Rho, (l, v) => l.Rho = v),
            ("gamma", 0.5, 2, l => l.Gamma, (l, v) => l.Gamma = v),
            ("chi", 0.25, 3, l => l.Chi, (l, v) => l.Chi = v),
            ("beta", 0.25, 3, l => l.Beta, (l, v) => l.Beta = v),
        };
        private static readonly Regex Decimal = new Regex(@"\A[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\z",
            RegexOptions.CultureInvariant);

        public void Validate()
        {
            foreach (var field in Fields)
            {
                double value = field.get(this);
                if (!(value >= field.min && value <= field.max)) throw new ArgumentOutOfRangeException(field.name);
            }
        }

        internal Phase2aLaws Snapshot()
        {
            Validate();
            return (Phase2aLaws)MemberwiseClone();
        }

        public static Phase2aLaws Parse(string text)
        {
            if (text == null || !text.StartsWith(Prefix + "{", StringComparison.Ordinal) ||
                !text.EndsWith("}", StringComparison.Ordinal)) throw new FormatException("Invalid CT2 rule identity.");
            var laws = new Phase2aLaws();
            string body = text.Substring(Prefix.Length + 1, text.Length - Prefix.Length - 2);
            if (body.Length == 0) return laws;
            var seen = new HashSet<string>(StringComparer.Ordinal);
            foreach (string entry in body.Split(','))
            {
                int eq = entry.IndexOf('=');
                if (eq < 1) throw new FormatException("Expected key=value.");
                string name = entry.Substring(0, eq), raw = entry.Substring(eq + 1);
                int index = Array.FindIndex(Fields, f => f.name == name);
                if (index < 0 || !seen.Add(name)) throw new FormatException("Unknown or repeated CT2 key: " + name);
                if (!Decimal.IsMatch(raw) || !double.TryParse(raw, NumberStyles.Float, CultureInfo.InvariantCulture, out double value))
                    throw new FormatException("Invalid CT2 decimal: " + raw);
                Fields[index].set(laws, value);
            }
            laws.Validate();
            return laws;
        }

        public override string ToString()
        {
            Validate();
            var text = new StringBuilder(Prefix).Append('{');
            for (int i = 0; i < Fields.Length; i++)
            {
                if (i > 0) text.Append(',');
                var field = Fields[i];
                text.Append(field.name).Append('=').Append(field.get(this).ToString("R", CultureInfo.InvariantCulture));
            }
            return text.Append('}').ToString();
        }
    }

    /// <summary>Stocks on a common equal-area grid. B is species-major with ascending species keys.</summary>
    public sealed class Phase2aState
    {
        public double[] D, Y, Jbuf, B;
        public int[] Keys;
        public double O, C = CarbonCycle.ReferencePpm;

        public Phase2aState(int cells, int[] keys)
        {
            Keys = keys;
            D = new double[cells];
            Y = new double[cells];
            Jbuf = new double[cells];
            B = new double[checked(cells * keys.Length)];
        }

        /// <summary>Living biomass summed across all regions for one species row.</summary>
        public double TotalBiomass(int speciesIndex)
        {
            int cells = D.Length;
            int start = checked(speciesIndex * cells);
            double total = 0;
            for (int i = 0; i < cells; i++) total += B[start + i];
            return total;
        }
    }

    /// <summary>Instantaneous cell and population fluxes per Myr, evaluated before event transfers.</summary>
    public sealed class Phase2aFlux
    {
        public readonly double[] D, Y, Jbuf, B, Z, Intake, Habitat, Bud, Origin;
        public readonly double[] NutrientOut, DebrisOut, BodyOut;
        // Positive gross magnitudes of the signed local food ledger. The inherited energy source
        // distinguishes primary production, live prey, partner deliveries and debris intake.
        public readonly double[] GrossFood, Upkeep, PredationLoss, PartnerDonation;
        public double O, OriginRate, BudRate, CarbonSource, CarbonSink;
        // Independent sums for the material-bound energy, surface redox and geochemical energy ledgers.
        public double BoundEnergyNet, RedoxNet, ChemicalIncident, ChemicalAllocated, ChemicalStored, ChemicalSpilled, ChemicalLeaked;
        public Environment Climate;
        public Phase2aFlux(int cells, int speciesCount)
        {
            int n = checked(cells * speciesCount);
            D = new double[cells]; Y = new double[cells]; Jbuf = new double[cells]; Origin = new double[cells];
            NutrientOut = new double[cells]; DebrisOut = new double[cells];
            B = new double[n]; Z = new double[n]; Intake = new double[n]; Habitat = new double[n];
            Bud = new double[n]; BodyOut = new double[n];
            GrossFood = new double[n]; Upkeep = new double[n]; PredationLoss = new double[n]; PartnerDonation = new double[n];
            Climate = new Environment(cells);
        }
    }

    internal enum Phase2aMembranePolicy { Neutral, Compartmented, Inherited }
    internal enum Phase2aCellFormPolicy { EqualForms, Balanced, TissueWithoutVeto }

    /// <summary>CT2's ten independent inherited coordinates. The catalog projection never controls a flux.</summary>
    public readonly struct Phase2aTrait
    {
        // Higher banks distinguish otherwise identical organisms with known membrane ancestry.
        internal const int TraitCombinations = 3_600_000;
        internal const int KeyLimit = 3 * TraitCombinations;
        private static readonly int[] Radices = { 4, 4, 6, 4, 3, 5, 5, 5, 5, 5 };
        private static readonly int[] Places = { 900000, 225000, 37500, 9375, 3125, 625, 125, 25, 5, 1 };
        public readonly int Key, Energy, Cell, Support, Appendage, Young, DefenseBin, Group;
        public readonly double Size, LandAffinity, Thermal, Cooperation, Learning, Z, FeatureCost, WorkSupport;
        /// <summary>Throughput phenotype: 0 permeable, 1 tight, 2 neutral.</summary>
        public readonly int Membrane;
        public bool Host => Cell == 3 && (Brace || Struts || (Support == 0 && Appendage != 0));
        public bool Brace => Support == 4;
        public bool Struts => Support == 5;
        public bool Protected => Young == 1;
        public bool Provisioned => Young == 2;
        public bool WaterDependent => Cell == 3 && Young == 0;
        public bool SinglePrimary => Cell < 3 && Energy < 2;
        public double Mobility(bool land) => land ? (Appendage >= 2 ? 1 : 0) : Appendage == 1 ? 1 : Struts ? Size : 0;

        private Phase2aTrait(int key)
        {
            Key = key;
            Energy = Digit(key, 0); Cell = Digit(key, 1); Support = Digit(key, 2);
            int membraneBank = key / TraitCombinations;
            Membrane = Cell < 2 ? Cell : membraneBank == 0 ? 2 : membraneBank - 1;
            Appendage = Digit(key, 3); Young = Digit(key, 4);
            Size = Digit(key, 5) * .25; LandAffinity = Digit(key, 6) * .25;
            Thermal = Digit(key, 7) * .25; Cooperation = Digit(key, 8) * .25; Learning = Digit(key, 9) * .25;
            Z = Cell <= 1 ? 0 : Cell == 2 ? .5 : 1;
            FeatureCost = (Support == 0 ? 0 : 1) + (Appendage == 0 ? 0 : 1) + (Young == 0 ? 0 : 1);
            DefenseBin = Digit(key, 5) + (int)(4 * Z);
            WorkSupport = Math.Max(Support == 5 ? Size : 0,
                Math.Max(Support == 4 ? (1 - Size) * Cooperation : 0, Young == 2 ? Cooperation : 0));
            Group = Cell == 0 ? 0 : Cell == 1 ? 1 :
                Support == 5 ? (Young == 2 ? 11 : Appendage == 3 ? 10 : Young == 1 ? 9 : Appendage == 2 ? 8 : 7) :
                Support == 1 ? 3 : Support == 2 ? 4 : Support == 3 ? 5 :
                Support == 4 || (Cell == 3 && Support == 0 && Appendage != 0) ? 6 : 2;
        }

        internal static int Digit(int key, int axis) => key / Places[axis] % Radices[axis];
        internal static bool ValidKey(int key, Phase2aMembranePolicy policy = Phase2aMembranePolicy.Inherited)
        {
            if ((uint)key >= KeyLimit) return false;
            if (key < TraitCombinations) return true;
            int cell = Digit(key, 1);
            return policy != Phase2aMembranePolicy.Neutral &&
                (cell == 2 || cell == 3 && policy == Phase2aMembranePolicy.Inherited);
        }

        // A tissue keeps the same position in the species scan as its untagged body plan.
        // The membrane bank breaks ties when several versions of that body plan coexist.
        private static int ScanOrder(int key) => key >= TraitCombinations && Digit(key, 1) == 3
            ? 3 * (key % TraitCombinations) + key / TraitCombinations : 3 * key;

        internal static readonly IComparer<int> SpeciesOrder =
            Comparer<int>.Create((left, right) => ScanOrder(left).CompareTo(ScanOrder(right)));

        public static Phase2aTrait Decode(int key)
        {
            if (!ValidKey(key))
                throw new ArgumentOutOfRangeException(nameof(key));
            return new Phase2aTrait(key);
        }

        /// <summary>Encode a tuple in its documented mixed radix order.</summary>
        public static int Encode(params int[] coordinates)
        {
            if (coordinates.Length != Radices.Length) throw new ArgumentException("Ten trait coordinates are required.");
            int key = 0;
            for (int i = 0; i < coordinates.Length; i++)
            {
                if ((uint)coordinates[i] >= Radices[i]) throw new ArgumentOutOfRangeException(nameof(coordinates));
                key += coordinates[i] * Places[i];
            }
            if (!Decode(key).Compatible) throw new ArgumentException("Incompatible structural coordinates.");
            return key;
        }

        internal bool Compatible => Cell == 3 || Appendage == 0 && Young == 0 &&
            (Support == 0 || Cell == 2 && Support <= 2);

        internal static int Origin(double theta, double mark)
        {
            // Nearest quarter, exact halfway rounded toward the colder lattice point.
            int preference = Math.Max(0, Math.Min(4, (int)Math.Ceiling(4 * theta - .5)));
            return (mark < .5 ? 0 : Places[1]) + preference * Places[7];
        }

        // Compartmented parents can simplify to either membrane or form integrated tissue.
        private static readonly int[] LegacyCellForms = { 0, 1, 3 };
        private static readonly int[] BalancedCellForms = { 0, 1, 3, 3 };

        internal int Mutation(Func<double> draw, double ox, double surplus, bool incidentLight,
                              bool debris, bool wetOcean, bool moistLand, bool exposedLand,
                              Phase2aMembranePolicy membranePolicy = Phase2aMembranePolicy.Inherited,
                              Phase2aCellFormPolicy cellForm = Phase2aCellFormPolicy.TissueWithoutVeto)
        {
            int axis = (int)(draw() * 10);
            double mark = draw();
            int prior = Digit(Key, axis), next;
            if (axis == 1)
            {
                var candidates = cellForm == Phase2aCellFormPolicy.EqualForms ? LegacyCellForms : BalancedCellForms;
                next = prior == 2 ? candidates[(int)(mark * candidates.Length)] : 2;
                if (next > prior)
                {
                    // All rule versions consume the oxygen mark on an upward cell-form change.
                    double oxygenMark = draw();
                    if ((prior < 2 || cellForm != Phase2aCellFormPolicy.TissueWithoutVeto) && oxygenMark >= ox)
                        return -1;
                }
            }
            else if (axis < 5)
            {
                int index = (int)(mark * (Radices[axis] - 1));
                next = index < prior ? index : index + 1;
            }
            else
            {
                next = prior + (mark < .5 ? -1 : 1);
                if ((uint)next >= 5) return -1;
            }
            int key = Key + (next - prior) * Places[axis];
            if (axis == 1)
            {
                key %= TraitCombinations;
                bool canInherit = next == 2 && membranePolicy != Phase2aMembranePolicy.Neutral ||
                                  next == 3 && membranePolicy == Phase2aMembranePolicy.Inherited;
                if (canInherit && Membrane < 2) key += (Membrane + 1) * TraitCombinations;
            }
            if (!new Phase2aTrait(key).Compatible) return -1;
            if (axis < 2 || axis > 4 || next == 0) return key;
            if (surplus <= 0) return -1;
            if (axis == 2 && (next == 1 && (Energy != 1 || !incidentLight) ||
                               next == 2 && (Energy != 3 || !debris) || next == 3 && !moistLand)) return -1;
            if (axis == 3 && (next == 1 ? !wetOcean : !exposedLand)) return -1;
            if (axis == 4 && next == 2 && Cooperation == 0) return -1;
            return key;
        }
    }
}
