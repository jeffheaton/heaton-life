using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Real stock of the represented populations, in the engine's biomass units.</summary>
    public sealed partial class PlanetsImpactGroup
    {
        public double BiomassBefore { get; internal set; }
        public double BiomassAfter { get; internal set; }
        public int LivingSpeciesBefore { get; internal set; }
        public int LivingSpeciesAfter { get; internal set; }
    }

    public sealed partial class PlanetsImpactReport
    {
        public long Year { get; internal set; }
        public int Region { get; internal set; }
        public double SunlightFraction { get; internal set; }
        public double AtmosphericPressureBar { get; internal set; }
        public double InitialOpticalDepth { get; internal set; }
        public double BiomassBefore { get; internal set; }
        public double BiomassAfter { get; internal set; }
        public int LivingSpeciesBefore { get; internal set; }
        public int LivingSpeciesAfter { get; internal set; }
        public int SettlementsBefore { get; internal set; }
        public int SettlementsAfter { get; internal set; }
        public int WorkingLinksBefore { get; internal set; }
        public int WorkingLinksAfter { get; internal set; }
        public double ManagedFoodBefore { get; internal set; }
        public double ManagedFoodAfter { get; internal set; }
        public Dictionary<string, PlanetsImpactGroup> Groups { get; } = new Dictionary<string, PlanetsImpactGroup>(StringComparer.Ordinal);

        internal void Observe(string group, double stock, bool after, bool namedSpecies = true)
        {
            if (!Groups.TryGetValue(group, out var row)) Groups.Add(group, row = new PlanetsImpactGroup());
            if (after)
            {
                row.BiomassAfter += stock;
                BiomassAfter += stock;
                if (stock > 0 && namedSpecies) { row.LivingSpeciesAfter++; LivingSpeciesAfter++; }
            }
            else
            {
                row.BiomassBefore += stock;
                BiomassBefore += stock;
                if (stock > 0 && namedSpecies) { row.LivingSpeciesBefore++; LivingSpeciesBefore++; }
            }
        }
    }

    internal sealed partial class PlanetsImpactState
    {
        internal readonly List<PlanetsImpactReport> History = new List<PlanetsImpactReport>();
        internal long Start, LastWinterYear;
        internal double UncountedShadeYears;

        internal double Transmission(long year) => TransmissionAt(year);
        internal double TransmissionAt(double year)
        {
            double opticalDepth = 0;
            for (int i = History.Count - 1; i >= 0; i--)
            {
                double age = year - History[i].Year;
                if (age >= ChicxulubForcing.ClearingYears) break;
                opticalDepth += ChicxulubForcing.OpticalDepth(age, History[i].InitialOpticalDepth);
            }
            return DetMath.Exp(-opticalDepth);
        }

        internal double Cooling(double year)
        {
            double response = 0;
            for (int i = History.Count - 1; i >= 0; i--)
            {
                double age = year - History[i].Year;
                if (age >= ChicxulubForcing.ClearingYears) break;
                response += History[i].InitialOpticalDepth / 6 * ChicxulubForcing.ThermalResponse(age);
            }
            return 25 * (1 - DetMath.Exp(-1.25 * response));
        }
    }

    public sealed partial class PlanetsEcology
    {
        private PlanetsImpactState? impacts;
        public int ImpactCount => impacts?.History.Count ?? 0;
        public IReadOnlyList<PlanetsImpactReport> ImpactHistory => impacts == null
            ? Array.Empty<PlanetsImpactReport>() : impacts.History;
        public PlanetsImpactReport? LastImpact => impacts == null ? null : impacts.History[impacts.History.Count - 1];
        public double ImpactSunlightFraction => impacts?.Transmission(AgeYears) ?? 1;
        public double ImpactCoolingKelvin => impacts?.Cooling(AgeYears) ?? 0;

        /// <summary>Strike the chosen region now. An omitted location uses an independent reproducible site draw.</summary>
        public PlanetsImpactReport TriggerAsteroidImpact(int region = -1)
        {
            if (region < -1 || region >= (FoodWeb?.RegionCount ?? 0))
                throw new ArgumentOutOfRangeException(nameof(region));
            if (region < 0 && FoodWeb != null)
            {
                var draw = new Pcg32(unchecked((ulong)FoodWeb.EvolutionSeed + (ulong)AgeYears),
                    unchecked(29009UL + (ulong)ImpactCount * 2));
                region = (int)(draw.Uniform() * FoodWeb.RegionCount);
            }
            var receipt = new PlanetsImpactReport { Year = AgeYears, Region = region };
            CensusImpact(receipt, false);
            receipt.AtmosphericPressureBar = habitat.PressureAt(AgeYears / (double)MillionYears);
            double pressure = receipt.AtmosphericPressureBar;
            // Without a substantial atmosphere ejecta still damages the impact region,
            // but sustained global opacity cannot equal that of a one-bar atmosphere.
            receipt.InitialOpticalDepth = 6 * Math.Min(1, 1.1 * pressure / (.1 + pressure));
            impacts ??= new PlanetsImpactState();
            impacts.Start = impacts.LastWinterYear = AgeYears;
            impacts.History.Add(receipt);
            receipt.SunlightFraction = ImpactSunlightFraction;
            // The unresolved global stock experiences the area-averaged disturbance;
            // the regional web below resolves local devastation and physical refuges.
            DisturbBasalLife(.025, true, AgeYears);
            FoodWeb?.HoldPlantRecovery(AgeYears + ChicxulubForcing.ClearingYears);
            FoodWeb?.DisturbByImpact(AgeYears, region, 1, true, AgeYears + ChicxulubForcing.ClearingYears);
            FoodWeb?.ExcavateCrater(region, SurfaceWaterInventory, PlanetsCraterKind.Impact);
            ResetSettlementFood(AgeYears);
            CensusImpact(receipt, true);
            RecordBiosphere(AgeYears);
            BeginSettlementObservations(AgeYears);
            RecordPlayerAction(PlanetsPlayerAction.Asteroid, region);
            return receipt;
        }

        private void AdvanceImpactWinter(long through)
        {
            if (impacts == null) return;
            long end = Math.Min(through, impacts.Start + ChicxulubForcing.ClearingYears);
            while (impacts.LastWinterYear < end)
            {
                long from = impacts.LastWinterYear++;
                FoodWeb?.ProjectSettlementFood(from + 1);
                // Simpson integration, on canonical one-year steps, preserves replay
                // across arbitrary advance requests and handles overlapping dust clouds.
                double shadeYears = 1 - (impacts.TransmissionAt(from) + 4 * impacts.TransmissionAt(from + .5)
                    + impacts.TransmissionAt(from + 1)) / 6;
                impacts.UncountedShadeYears += shadeYears;
                DisturbBasalLife(shadeYears, false, from + 1);
                FoodWeb?.DisturbByImpact(from + 1, -1, shadeYears, false, impacts.Start + ChicxulubForcing.ClearingYears, impacts.Cooling(from + .5));
                ResetSettlementFood(from + 1);
                MaintainNetworks(from + 1);
                RecordBiosphere(from + 1);
            }
        }

        private double CloseImpactLightBudget()
        {
            double shadeYears = disasterShadeYears + (impacts?.UncountedShadeYears ?? 0);
            if (shadeYears == 0) return 1;
            double light = 1 - Math.Min(1, shadeYears / MillionYears);
            disasterShadeYears = 0;
            if (impacts != null) impacts.UncountedShadeYears = 0;
            return light;
        }

        private void DisturbBasalLife(double exposure, bool blast, long year)
        {
            // Primary microbial biomass also has a named partition. Update the two
            // accounts together so the following growth update cannot restore losses.
            double wet = DetMath.Exp(-exposure * (blast ? .6 : .16));
            if (microbes != null)
            {
                double named = microbes.Bacteria.Stock + microbes.Archaea.Stock;
                microbes.Bacteria.Stock *= wet;
                microbes.Archaea.Stock *= DetMath.Exp(-exposure * (blast ? .4 : .035));
                microbes.Protists.Stock *= DetMath.Exp(-exposure * (blast ? .7 : .22));
                microbes.Fungi.Stock *= DetMath.Exp(-exposure * (blast ? .6 : .07));
                microbes.Bacteria.Check(year); microbes.Archaea.Check(year);
                microbes.Protists.Check(year); microbes.Fungi.Check(year);
                microbe = named > 0 ? microbes.Bacteria.Stock + microbes.Archaea.Stock : microbe * wet;
            }
            else microbe *= wet;
            compartment *= wet;
            double tissue = DetMath.Exp(-exposure * (blast ? .65 : .23));
            feeders *= tissue; supports *= tissue;
        }

        private void CensusImpact(PlanetsImpactReport receipt, bool after)
        {
            CensusBasalLife(AgeYears, receipt, after);
            FoodWeb?.CensusImpact(receipt, after);
        }
    }
}
