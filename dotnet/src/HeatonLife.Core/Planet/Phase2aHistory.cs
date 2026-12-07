using System;
using System.Collections.Generic;
using System.IO;

namespace HeatonLife.Planet
{
    /// <summary>Measured energy-equivalent intake, biological demand and signed movement during a local shortage.</summary>
    public sealed class Phase2aShortage
    {
        public int Species { get; internal set; }
        public int Cell { get; internal set; }
        public double StartMyr { get; internal set; }
        public double EndMyr { get; internal set; } = -1;
        public double Food { get; internal set; }
        public double Need { get; internal set; }
        public double NetMigration { get; internal set; }
        public double ShockLoss { get; internal set; }
        public string EndReason { get; internal set; } = "";
    }

    public sealed partial class Phase2aEngine
    {
        private readonly List<(double t, int cell, bool clear)> iceCrossings = new List<(double, int, bool)>();
        private int ocean, clearOcean;
        public double FirstIceFreeOceanMyr { get; private set; } = -1;
        public double FirstMajorityIceFreeOceanMyr { get; private set; } = -1;

        private void InitializeIce(Phase2aFlux rates)
        {
            for (int i = 0; i < count; i++)
                if (!Ecology.Land[i])
                {
                    ocean++;
                    if (rates.Climate.ice_fraction[i] == 0) clearOcean++;
                }
            MarkThaw(time, anchor.C);
        }

        private void MarkThaw(double age, double carbon)
        {
            if (clearOcean > 0 && FirstIceFreeOceanMyr < 0)
            {
                FirstIceFreeOceanMyr = age;
                RecordAt(age, "first-clear-ocean", amount: carbon - CarbonCycle.ReferencePpm);
            }
            if (2 * clearOcean > ocean && FirstMajorityIceFreeOceanMyr < 0)
            {
                FirstMajorityIceFreeOceanMyr = age;
                RecordAt(age, "majority-clear-ocean", amount: carbon - CarbonCycle.ReferencePpm);
            }
        }

        private void ObserveIceSegment(double start, double h, double ca, double cb, Phase2aFlux a, Phase2aFlux b)
        {
            if (ocean == 0) return;
            for (int i = 0; i < count; i++)
            {
                if (Ecology.Land[i]) continue;
                double ta = a.Climate.temperature_k[i], tb = b.Climate.temperature_k[i];
                bool clear = tb >= 279;
                if ((ta >= 279) != clear)
                    iceCrossings.Add(((279 - ta) / (tb - ta), i, clear));
            }
            if (iceCrossings.Count == 0) return;
            iceCrossings.Sort((x, y) => { int order = x.t.CompareTo(y.t); return order != 0 ? order : x.cell.CompareTo(y.cell); });
            for (int j = 0; j < iceCrossings.Count; j++)
            {
                var change = iceCrossings[j];
                double age = start + h * change.t;
                clearOcean += change.clear ? 1 : -1;
                RecordAt(age, change.clear ? "ocean-cleared" : "ocean-iced", change.cell);
                if (j + 1 == iceCrossings.Count || iceCrossings[j + 1].t != change.t)
                    MarkThaw(age, ca + (cb - ca) * change.t);
            }
            iceCrossings.Clear();
        }

        private readonly int[] groupCounts = new int[12];
        private readonly bool[] groupSeen = new bool[12];
        private readonly Dictionary<long, Phase2aShortage> shortages = new Dictionary<long, Phase2aShortage>();
        private readonly List<Phase2aShortage> endedShortages = new List<Phase2aShortage>();
        private readonly List<long> closedFoodKeys = new List<long>();
        public IReadOnlyCollection<Phase2aShortage> CurrentShortages => shortages.Values;
        public IReadOnlyList<Phase2aShortage> EndedShortages => endedShortages;
        public double FirstSelfSupportingLandMyr { get; private set; } = -1;

        private long PopulationId(int species, int cell) => (long)species * count + cell;

        private void UpdateGroupCounts(int[] keys)
        {
            var counts = new int[12];
            foreach (int key in keys) counts[Phase2aTrait.Decode(key).Group]++;
            for (int g = 0; g < counts.Length; g++)
            {
                if (counts[g] > 0 && groupCounts[g] == 0)
                {
                    Record(groupSeen[g] ? "group-return" : "group-first", amount: g);
                    groupSeen[g] = true;
                }
                else if (counts[g] == 0 && groupCounts[g] > 0) Record("group-loss", amount: g);
                groupCounts[g] = counts[g];
            }
        }

        private void AccumulateShortages(Phase2aFlux a, Phase2aFlux b, double h)
        {
            foreach (var entry in shortages.Values)
            {
                int s = Array.BinarySearch(anchor.Keys, entry.Species, Phase2aTrait.SpeciesOrder);
                if (s < 0) continue;
                int k = s * count + entry.Cell;
                double food = .5 * h * (a.Intake[k] + b.Intake[k]);
                double z = .5 * h * (a.Z[k] + b.Z[k]);
                entry.Food += food;
                entry.Need += food - z;
                entry.NetMigration += .5 * h * (a.B[k] + b.B[k]) - z;
            }
        }

        private void ObserveFood(Phase2aFlux rates)
        {
            foreach (var pair in shortages)
            {
                var entry = pair.Value;
                int s = Array.BinarySearch(anchor.Keys, entry.Species, Phase2aTrait.SpeciesOrder);
                int k = s * count + entry.Cell;
                bool viable = s >= 0 && anchor.B[k] >= laws.Viable;
                if (viable && rates.Z[k] < 0) continue;
                entry.EndMyr = time;
                entry.EndReason = viable ? "food-recovered" : "local-loss";
                closedFoodKeys.Add(pair.Key);
            }
            closedFoodKeys.Sort();
            foreach (long key in closedFoodKeys)
            {
                var entry = shortages[key];
                if (retainEvents) endedShortages.Add(entry);
                Record("shortage-end", entry.Cell, entry.Species, -1, entry.Need - entry.Food);
                shortages.Remove(key);
            }
            closedFoodKeys.Clear();
            for (int s = 0; s < anchor.Keys.Length; s++)
                for (int i = 0; i < count; i++)
                {
                    int k = s * count + i;
                    if (anchor.B[k] < laws.Viable) continue;
                    if (rates.Z[k] >= 0)
                    {
                        if (FirstSelfSupportingLandMyr < 0 && Ecology.Land[i] && rates.Intake[k] > 0)
                        {
                            FirstSelfSupportingLandMyr = time;
                            Record("first-self-supporting-land", i, anchor.Keys[s], -1, rates.Intake[k]);
                        }
                        continue;
                    }
                    long key = PopulationId(anchor.Keys[s], i);
                    if (shortages.ContainsKey(key)) continue;
                    shortages.Add(key, new Phase2aShortage { Species = anchor.Keys[s], Cell = i, StartMyr = time });
                    Record("shortage-start", i, anchor.Keys[s], -1, rates.Z[k]);
                }
        }

        private static void WriteFood(BinaryWriter w, Phase2aShortage p)
        {
            w.Write(p.Species); w.Write(p.Cell); w.Write(p.StartMyr); w.Write(p.EndMyr);
            w.Write(p.Food); w.Write(p.Need); w.Write(p.NetMigration); w.Write(p.ShockLoss); w.Write(p.EndReason);
        }
        private static Phase2aShortage ReadFood(BinaryReader r) => new Phase2aShortage
        {
            Species = r.ReadInt32(),
            Cell = r.ReadInt32(),
            StartMyr = r.ReadDouble(),
            EndMyr = r.ReadDouble(),
            Food = r.ReadDouble(),
            Need = r.ReadDouble(),
            NetMigration = r.ReadDouble(),
            ShockLoss = r.ReadDouble(),
            EndReason = r.ReadString()
        };

        private void WriteHistory(BinaryWriter w)
        {
            w.Write(clearOcean); w.Write(FirstIceFreeOceanMyr); w.Write(FirstMajorityIceFreeOceanMyr);
            w.Write(FirstSelfSupportingLandMyr);
            foreach (bool seen in groupSeen) w.Write(seen);
            w.Write(shortages.Count);
            // Sorted checkpoints give one byte representation after either restoration or uninterrupted play.
            var sorted = new List<long>(shortages.Keys);
            sorted.Sort();
            foreach (long key in sorted) WriteFood(w, shortages[key]);
            w.Write(endedShortages.Count);
            foreach (var p in endedShortages) WriteFood(w, p);
        }

        private void ReadHistory(BinaryReader r)
        {
            clearOcean = r.ReadInt32(); FirstIceFreeOceanMyr = r.ReadDouble(); FirstMajorityIceFreeOceanMyr = r.ReadDouble();
            FirstSelfSupportingLandMyr = r.ReadDouble();
            for (int i = 0; i < groupSeen.Length; i++) groupSeen[i] = r.ReadBoolean();
            foreach (int key in anchor.Keys) groupCounts[Phase2aTrait.Decode(key).Group]++;
            int n = r.ReadInt32();
            if (n < 0 || n > anchor.B.Length) throw new InvalidDataException("Invalid active shortage count.");
            for (int i = 0; i < n; i++)
            {
                var p = ReadFood(r);
                shortages.Add(PopulationId(p.Species, p.Cell), p);
            }
            int ended = r.ReadInt32();
            if (ended < 0) throw new InvalidDataException("Invalid completed shortage count.");
            for (int i = 0; i < ended; i++) endedShortages.Add(ReadFood(r));
        }
    }
}
