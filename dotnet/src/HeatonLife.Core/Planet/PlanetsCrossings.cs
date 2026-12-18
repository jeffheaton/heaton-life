using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Proposed regional earthwork and water-volume-preserving coastline. See spec/planets.md.</summary>
    public sealed class PlanetsCrossingPreview
    {
        public string Kind { get; internal set; } = "";
        public int Region { get; internal set; }
        public bool Valid => Reason.Length == 0;
        public string Reason { get; internal set; } = "";
        public int BankA { get; internal set; } = -1;
        public int BankB { get; internal set; } = -1;
        public double ElevationBeforeKm { get; internal set; }
        public double ElevationAfterKm { get; internal set; }
        public double WaterlineBeforeKm { get; internal set; }
        public double WaterlineAfterKm { get; internal set; }
    }

    /// <summary>The first measured passage to an unoccupied bank and the first locally established population afterward.</summary>
    public sealed partial class PlanetsSpeciesCrossing
    {
        public long Year { get; internal set; }
        public long EstablishedYear { get; internal set; } = -1;
        public int FromRegion { get; internal set; }
        public int ToRegion { get; internal set; }
        public int SpeciesId { get; internal set; }
        public string Name { get; internal set; } = "";
        public string Group { get; internal set; } = "";
    }

    /// <summary>A historical player-built route. Entries come from actual transfers through its center.</summary>
    public sealed partial class PlanetsCrossingWatch
    {
        internal readonly List<PlanetsSpeciesCrossing> entries = new();
        public IReadOnlyList<PlanetsSpeciesCrossing> Entries => entries.AsReadOnly();
        public long Year { get; }
        public string Kind { get; }
        public int Region { get; }
        public int BankA { get; }
        public int BankB { get; }
        public bool Open { get; internal set; }
        internal bool Aquatic => Kind == "sea_channel";
        internal PlanetsCrossingWatch(PlanetsCrossingPreview preview, long year) =>
            (Kind, Region, BankA, BankB, Year, Open) = (preview.Kind, preview.Region, preview.BankA, preview.BankB, year, true);
    }

    public sealed partial class PlanetsSession
    {
        public PlanetsCrossingPreview PreviewCrossing(string kind, int region) =>
            World.FoodWeb!.PreviewCrossing(kind, region, SurfaceWaterInventory);
        /// <summary>Current terrain at a cell before any player earthwork, including the movement of its underlying plate.</summary>
        public double NaturalElevationKm(int region) => World.FoodWeb!.NaturalElevationKm(region);
        public int FindCrossing(string kind, int nearRegion) => World.FoodWeb!.FindCrossing(kind, nearRegion, SurfaceWaterInventory);
        public PlanetsPlayerAction ApplyCrossing(string kind, int region) => World.ApplyCrossing(kind, region);
        public IReadOnlyList<PlanetsCrossingWatch> Crossings => World.FoodWeb!.Crossings;
    }

    public sealed partial class PlanetsEcology
    {
        internal PlanetsPlayerAction ApplyCrossing(string kind, int region)
        {
            var preview = FoodWeb!.PreviewCrossing(kind, region, SurfaceWaterInventory);
            if (!preview.Valid) throw PlanetsPlayerAction.Unavailable(preview.Reason);
            FoodWeb.BuildCrossing(preview, AgeYears);
            ResetSettlementFood(AgeYears);
            BeginSettlementObservations(AgeYears);
            var entry = new PlanetsPlayerAction
            {
                Kind = kind,
                Year = AgeYears,
                Region = region,
                Before = preview.ElevationBeforeKm,
                After = preview.ElevationAfterKm
            };
            PlayerActions.Add(entry);
            return entry;
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private sealed partial class Earthwork
        {
            internal double NaturalHeight, BuiltHeight;
            internal PlanetsCrossingWatch Watch = null!;
            internal readonly Dictionary<FoodWebPopulation, PassageWitness> Witnesses = new();
        }

        private Dictionary<int, Earthwork>? earthworks;
        private double[]? editedHeightsSorted;
        private List<PlanetsCrossingWatch>? crossingHistory;
        public IReadOnlyList<PlanetsCrossingWatch> Crossings =>
            crossingHistory == null ? Array.Empty<PlanetsCrossingWatch>() : crossingHistory.AsReadOnly();

        private static bool Channel(string kind) => kind switch
        {
            "sea_channel" => true,
            "land_bridge" => false,
            _ => throw new ArgumentOutOfRangeException(nameof(kind))
        };

        private bool CrossingBanks(int region, bool wet, double level, out int a, out int b)
        {
            bool Match(int i) => (elevation[i] < level) == wet && (elevation[i] < waterline) == wet;
            int row = region / Sectors, col = region % Sectors;
            a = row * Sectors + (col + Sectors - 1) % Sectors;
            b = row * Sectors + (col + 1) % Sectors;
            if (a != b && Match(a) && Match(b)) return true;
            a = region - Sectors; b = region + Sectors;
            if (a >= 0 && b < RegionCount && Match(a) && Match(b)) return true;
            a = b = -1;
            return false;
        }

        internal PlanetsCrossingPreview PreviewCrossing(string kind, int region, double inventory)
        {
            bool wet = Channel(kind);
            if ((uint)region >= (uint)RegionCount) throw new ArgumentOutOfRangeException(nameof(region));
            var result = new PlanetsCrossingPreview
            {
                Kind = kind,
                Region = region,
                ElevationBeforeKm = elevation[region],
                ElevationAfterKm = waterline + (wet ? -.10 : .10),
                WaterlineBeforeKm = waterline,
                WaterlineAfterKm = waterline
            };
            if ((elevation[region] < waterline) == wet)
                result.Reason = wet ? "Choose a strip of land between two bodies of water." : "Choose water between two stretches of land.";
            else if (!CrossingBanks(region, wet, waterline, out _, out _))
                result.Reason = wet ? "The channel needs water on opposite sides." : "The bridge needs land on opposite sides.";
            else
            {
                var heights = (double[])elevation.Clone();
                heights[region] = result.ElevationAfterKm;
                Array.Sort(heights);
                double sea = SurfaceTerrain.Waterline(heights, inventory);
                result.WaterlineAfterKm = sea;
                if ((result.ElevationAfterKm < sea) != wet || !CrossingBanks(region, wet, sea, out int a, out int b))
                    result.Reason = "The new waterline would leave this crossing disconnected.";
                else { result.BankA = a; result.BankB = b; }
            }
            return result;
        }

        internal int FindCrossing(string kind, int nearRegion, double inventory)
        {
            bool wet = Channel(kind);
            if ((uint)nearRegion >= (uint)RegionCount) throw new ArgumentOutOfRangeException(nameof(nearRegion));
            var choices = new List<int>();
            for (int r = 0; r < RegionCount; r++)
                if ((elevation[r] < waterline) != wet && CrossingBanks(r, wet, waterline, out _, out _)) choices.Add(r);
            choices.Sort((a, b) =>
            {
                int compare = CellDistance(a, nearRegion).CompareTo(CellDistance(b, nearRegion));
                return compare != 0 ? compare : a.CompareTo(b);
            });
            foreach (int r in choices)
                if (PreviewCrossing(kind, r, inventory).Valid) return r;
            return -1;
        }

        internal double NaturalElevationKm(int region)
        {
            if ((uint)region >= (uint)RegionCount) throw new ArgumentOutOfRangeException(nameof(region));
            return earthworks != null && earthworks.TryGetValue(region, out var edit) ? edit.NaturalHeight : elevation[region];
        }

        internal void BuildCrossing(PlanetsCrossingPreview preview, long builtYear)
        {
            earthworks ??= new Dictionary<int, Earthwork>();
            crossingHistory ??= new List<PlanetsCrossingWatch>();
            int center = preview.Region;
            if (!earthworks.TryGetValue(center, out var work))
                earthworks.Add(center, work = new Earthwork { NaturalHeight = elevation[center] });
            else { work.Watch.Open = false; work.Witnesses.Clear(); }
            work.Watch = new PlanetsCrossingWatch(preview, builtYear);
            crossingHistory.Add(work.Watch);
            watchedBanks.Add(preview.BankA);
            watchedBanks.Add(preview.BankB);
            work.BuiltHeight = elevation[center] = preview.ElevationAfterKm;
            SortEditedHeights();
            waterline = preview.WaterlineAfterKm;
            stoneTrial?.RefreshRelief(elevation, neighbors);
            RefreshCrossings();
        }

        private void SortEditedHeights()
        {
            editedHeightsSorted ??= new double[RegionCount];
            Array.Copy(elevation, editedHeightsSorted, RegionCount);
            Array.Sort(editedHeightsSorted);
        }

        private void RestoreNaturalHeights()
        {
            foreach (var pair in earthworks!) elevation[pair.Key] = pair.Value.NaturalHeight;
        }

        private void OverlayEarthworks()
        {
            foreach (var pair in earthworks!)
            {
                pair.Value.NaturalHeight = elevation[pair.Key];
                elevation[pair.Key] = pair.Value.BuiltHeight;
            }
            SortEditedHeights();
        }
    }
}
