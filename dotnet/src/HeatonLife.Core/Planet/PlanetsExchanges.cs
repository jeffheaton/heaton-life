using System;
using System.Collections.Generic;
using System.Linq;

namespace HeatonLife.Planet
{
    public sealed class PlanetsExchangePreview
    {
        public bool Valid => Reason.Length == 0;
        public string Reason { get; }
        internal PlanetsExchangePreview(string reason) => Reason = reason;
    }

    /// <summary>Evidence from a settlement expedition, shipping order, or freshwater diversion.</summary>
    public sealed partial class PlanetsExchangeRecord
    {
        public PlanetsPlayerAction Action { get; }
        public bool Active { get; internal set; }
        public bool RecipientCouldTeachBefore { get; internal set; }
        public string Status { get; internal set; } = "";
        public long LastYear { get; internal set; }
        public long PracticedYear { get; internal set; } = -1;
        public long RetaughtYear { get; internal set; } = -1;
        public int Deliveries { get; internal set; }
        internal long LastDeliveryYear = -1;
        /// <summary>Cumulative shares of the sending store shipped, or current share of local water access diverted.</summary>
        public double Amount { get; internal set; }
        /// <summary>Cumulative shares of the receiving store supplied.</summary>
        public double Received { get; internal set; }
        public double SourceWaterBefore { get; internal set; }
        public double TargetWaterBefore { get; internal set; }
        public double SourceWater { get; internal set; }
        public double TargetWater { get; internal set; }
        public double SourceStockBefore { get; internal set; }
        public double TargetStockBefore { get; internal set; }
        public double SourceGrazersBefore { get; internal set; }
        public double TargetGrazersBefore { get; internal set; }
        public double SourceStock { get; internal set; }
        public double TargetStock { get; internal set; }
        public double SourceGrazers { get; internal set; }
        public double TargetGrazers { get; internal set; }
        internal readonly PlanetsSettlement? Sender, Receiver;
        internal string WaterControl = "existing_diversion";
        internal PlanetsWaterClaim? WaterClaim;
        internal double ClassSize;
        internal bool CropOnLand;
        internal PlanetsExchangeRecord(PlanetsPlayerAction action, PlanetsSettlement? sender, PlanetsSettlement? receiver)
        {
            Action = action; LastYear = action.Year; Sender = sender; Receiver = receiver;
        }
    }

    public sealed partial class PlanetsPlayerAction
    {
        internal int? RecordedTarget, RecordedTargetSpecies;
        public int TargetRegion => RecordedTarget ?? -1;
        public int TargetSpeciesId => RecordedTargetSpecies ?? 0;
        public string? Option { get; internal set; }
        internal bool IsExchange => Kind == "send_teachers" || Kind == "open_trade_route" ||
            Kind == "close_trade_route" || Kind == "divert_freshwater";

        internal bool ExchangeFieldsValid(int regions)
        {
            if (!IsExchange) return !RecordedTarget.HasValue && !RecordedTargetSpecies.HasValue && Option == null;
            if (Region == TargetRegion || (uint)TargetRegion >= (uint)regions || RecordedDuration.HasValue || RecipientName != null)
                return false;
            if (Kind == "divert_freshwater") return Percent >= 1 && Percent <= 100 && !RecordedSpecies.HasValue &&
                !RecordedTargetSpecies.HasValue && Option == null;
            if (RecordedPercent.HasValue || SpeciesId < 1 || TargetSpeciesId < 1) return false;
            return Kind == "send_teachers" ? Option == "toolmaking" || Option == "farming" :
                Option == "food" || Option == "ore" || Option == "spare_parts";
        }

        internal bool SameRoute(PlanetsPlayerAction other) => Region == other.Region && SpeciesId == other.SpeciesId &&
            TargetRegion == other.TargetRegion && TargetSpeciesId == other.TargetSpeciesId && Option == other.Option;
    }

    public sealed partial class PlanetsSession
    {
        public string[] TeachingSkills(int speciesId, int region) => World.TeachingSkills(speciesId, region);
        public PlanetsExchangePreview PreviewExchange(string kind, int sourceRegion, int targetRegion,
            int sourceSpecies = 0, int targetSpecies = 0, string option = "", int percent = 0) =>
            World.PreviewExchange(kind, sourceRegion, targetRegion, sourceSpecies, targetSpecies, option, percent);
        public PlanetsPlayerAction ApplyExchange(string kind, int sourceRegion, int targetRegion,
            int sourceSpecies = 0, int targetSpecies = 0, string option = "", int percent = 0) =>
            World.ApplyExchange(kind, sourceRegion, targetRegion, sourceSpecies, targetSpecies, option, percent);
    }

    public sealed partial class PlanetsSettlement
    {
        internal bool CanTeachTools => TrainedHelpers > 0 && Stock > 0 && WorkingToolUses >= 2;
        internal bool CanTeachCrops => TrainedHelpers > 0 && Stock > 0 && ProductiveHarvests >= 2 && ManagedHarvest > 0;
        internal void SetExchangeStock(string good, double fill)
        {
            if (good == "food") HouseholdFood = fill;
            else Industry.SetExchangeStock(good, fill);
        }
    }

    public sealed partial class PlanetsIndustry
    {
        internal void SetExchangeStock(string good, double fill)
        {
            if (good == "ore") ore = fill;
            else (maintenance ??= new PlanetsWorkshopMaintenance()).SpareParts = fill;
        }
    }

    public sealed partial class PlanetsEcology
    {
        private List<PlanetsExchangeRecord>? exchanges;
        public IReadOnlyList<PlanetsExchangeRecord> Exchanges => exchanges == null ?
            Array.Empty<PlanetsExchangeRecord>() : exchanges.AsReadOnly();

        private PlanetsSettlement? InhabitedSite(int species, int region)
        {
            var site = FoodWeb?.Societies?.Settlements.FirstOrDefault(s => s.SpeciesId == species && s.Region == region);
            return site != null && FoodWeb!.RegionInhabitants(site) > 0 && site.Stock > 0 ? site : null;
        }

        internal string[] TeachingSkills(int species, int region)
        {
            var site = InhabitedSite(species, region);
            if (site == null) return Array.Empty<string>();
            var list = new List<string>(2);
            if (site.CanTeachTools) list.Add("toolmaking");
            if (site.CanTeachCrops) list.Add("farming");
            return list.ToArray();
        }

        private PlanetsExchangeRecord? OpenRoute(PlanetsPlayerAction action) => exchanges?.Find(x =>
            x.Active && x.Action.Kind == "open_trade_route" && action.SameRoute(x.Action));

        private PlanetsPlayerAction ExchangeOrder(string kind, int from, int to, int species, int targetSpecies,
            string option, int percent) => new PlanetsPlayerAction
            {
                Kind = kind,
                Region = from,
                RecordedTarget = to,
                RecordedSpecies = species == 0 ? null : (int?)species,
                RecordedTargetSpecies = targetSpecies == 0 ? null : (int?)targetSpecies,
                Option = string.IsNullOrEmpty(option) ? null : option,
                RecordedPercent = percent == 0 ? null : (int?)percent,
                Year = AgeYears
            };

        private string ExchangeIssue(PlanetsPlayerAction a)
        {
            var web = FoodWeb!;
            if (!a.IsExchange || (uint)a.Region >= (uint)web.RegionCount || (uint)a.TargetRegion >= (uint)web.RegionCount)
                return "Choose two regions on this planet.";
            if (a.Region == a.TargetRegion) return "Choose two different regions.";
            if (!a.ExchangeFieldsValid(web.RegionCount)) return "Choose an available skill, supply, or diversion amount.";
            if (a.Kind == "divert_freshwater")
            {
                if (web.DepthAt(a.Region) > 0 || web.DepthAt(a.TargetRegion) > 0) return "Both regions must be on land.";
                if (Array.IndexOf(web.DisasterNeighbors(a.Region), a.TargetRegion) < 0) return "Choose land regions that share an edge.";
                if (exchanges?.Exists(r => r.Action.Kind == a.Kind && r.Action.Region == a.Region &&
                    r.Action.TargetRegion == a.TargetRegion) == true) return "These regions already have a diversion in that direction.";
                return FreshwaterFlow(a, AgeYears) > 1e-12 ? "" : "The source has no transferable freshwater or the destination is already saturated.";
            }
            if (a.Kind == "close_trade_route")
                return OpenRoute(a) == null ? "Choose an open route carrying that supply in that direction." : "";
            var source = InhabitedSite(a.SpeciesId, a.Region);
            var target = InhabitedSite(a.TargetSpeciesId, a.TargetRegion);
            if (source == null || target == null) return "Choose two inhabited settlements.";
            if (a.Kind == "send_teachers")
            {
                if (!(a.Option == "toolmaking" ? source.CanTeachTools : source.CanTeachCrops))
                    return "The sending settlement needs experienced teachers who use this skill.";
                if (source.HouseholdFood < .02) return "The sending settlement needs food for the journey.";
                if (exchanges?.Exists(r => r.Active && r.Action.Kind == a.Kind && ReferenceEquals(r.Receiver, target) &&
                    r.Action.Option == a.Option) == true) return "This settlement already has a class studying that skill.";
                return "";
            }
            return OpenRoute(a) == null ? "" : "That trade route is already open.";
        }

        internal PlanetsExchangePreview PreviewExchange(string kind, int from, int to, int species, int targetSpecies, string option, int percent) =>
            new PlanetsExchangePreview(ExchangeIssue(ExchangeOrder(kind, from, to, species, targetSpecies, option, percent)));

        internal PlanetsPlayerAction ApplyExchange(string kind, int from, int to, int species, int targetSpecies, string option, int percent)
        {
            var action = ExchangeOrder(kind, from, to, species, targetSpecies, option, percent);
            string issue = ExchangeIssue(action);
            if (issue.Length != 0) throw PlanetsPlayerAction.Unavailable(issue);
            var closing = kind == "close_trade_route" ? OpenRoute(action) : null;
            var source = kind == "divert_freshwater" ? null : InhabitedSite(species, from);
            var target = kind == "divert_freshwater" ? null : InhabitedSite(targetSpecies, to);
            var record = new PlanetsExchangeRecord(action, source, target) { Active = true };
            (exchanges ??= new List<PlanetsExchangeRecord>()).Add(record);
            switch (kind)
            {
                case "send_teachers":
                    source!.HouseholdFood -= .02;
                    record.RecipientCouldTeachBefore = option == "toolmaking" ? target!.CanTeachTools : target!.CanTeachCrops;
                    record.ClassSize = .10 * source.TrainedHelpers;
                    record.CropOnLand = source.ManagedCrop;
                    record.Status = "Teachers are traveling to the receiving settlement.";
                    break;
                case "divert_freshwater":
                    record.SourceWaterBefore = AvailableFreshwater(from, AgeYears);
                    record.TargetWaterBefore = AvailableFreshwater(to, AgeYears);
                    FoodWeb!.RefreshWaterDiversions = RefreshWaterDiversions;
                    RefreshWaterDiversions(AgeYears);
                    record.SourceStockBefore = record.SourceStock; record.TargetStockBefore = record.TargetStock;
                    record.SourceGrazersBefore = record.SourceGrazers; record.TargetGrazersBefore = record.TargetGrazers;
                    break;
                case "close_trade_route":
                    closing!.Active = record.Active = false;
                    closing.LastYear = AgeYears;
                    closing.Status = record.Status = "Route closed. Shipments have stopped.";
                    record.Amount = closing.Amount;
                    record.Received = closing.Received;
                    record.Deliveries = closing.Deliveries;
                    break;
                default:
                    record.Status = "Route open. First shipment check in one year.";
                    break;
            }
            PlayerActions.Add(action);
            if (kind == "send_teachers" || kind == "divert_freshwater") ResetSettlementFood(AgeYears);
            BeginSettlementObservations(AgeYears);
            return action;
        }

        private long NextExchangeYear(long through)
        {
            if (exchanges == null) return long.MaxValue;
            long earliest = long.MaxValue;
            foreach (var r in exchanges)
            {
                if (!r.Active) continue;
                long due;
                if (r.Action.Kind == "send_teachers") due = r.Action.Year + (r.PracticedYear < 0 ? 1 : 25);
                else if (r.Action.Kind == "open_trade_route" && AgeYears - r.Action.Year < 1000) due = AgeYears + 1;
                else continue;
                if (due > AgeYears && due <= through) earliest = Math.Min(earliest, due);
            }
            return earliest;
        }

        private void AdvanceShortExchanges(long when)
        {
            bool foodChanged = false;
            foreach (var r in exchanges!)
            {
                if (!r.Active) continue;
                var a = r.Action;
                if (a.Kind == "send_teachers" && (when == a.Year + 1 || when == a.Year + 25))
                    foodChanged |= Teach(r, when);
                else if (a.Kind == "open_trade_route" && when > a.Year && when <= a.Year + 1000)
                    foodChanged |= ShipCargo(r, when);
            }
            if (foodChanged) ResetSettlementFood(when);
        }

        private bool Teach(PlanetsExchangeRecord r, long when)
        {
            var a = r.Action;
            r.LastYear = when;
            var target = InhabitedSite(a.TargetSpeciesId, a.TargetRegion);
            bool first = r.PracticedYear < 0;
            r.Active = false;
            if (target == null || !ReferenceEquals(target, r.Receiver))
            { r.Status = "The receiving community no longer lives here."; return false; }
            if (target.HouseholdFood < .02)
            { r.Status = "The receiving community lacked food for the lesson."; return false; }
            if (!FoodWeb!.CanPracticeExchange(target, a.Option!, r.CropOnLand))
            { r.Status = a.Option == "toolmaking" ? "The pupils could not find workable material." : "The pupils could not find a suitable local crop."; return false; }
            double pupils = first ? Math.Min(r.ClassSize, .02 * target.Stock) : Math.Min(r.ClassSize, target.Apprentices);
            if (pupils <= 0) { r.Status = "No trained pupils remained to teach."; return false; }
            if (a.Option == "farming" && !FoodWeb.PracticeHarvest(target, r.CropOnLand, pupils))
            { r.Status = "The local crop could not supply a practice harvest."; return false; }
            target.HouseholdFood -= .02;
            if (a.Option == "toolmaking")
                target.WorkingToolUses = first ? Math.Max(1, target.WorkingToolUses) : Math.Max(2, target.WorkingToolUses);
            if (first)
            {
                target.Apprentices += pupils; r.ClassSize = pupils;
                r.PracticedYear = when; r.Active = true;
                r.Status = "Local pupils practiced the skill. The visiting teachers have left.";
            }
            else
            {
                // Provision a replacement class from local households and retain its graduates as trained helpers.
                target.TrainedHelpers += pupils;
                r.RetaughtYear = when;
                r.Status = "Local pupils taught a second generation after the visitors left.";
            }
            return true;
        }

        private bool AdvanceScheduledFoodRoutes(long when)
        {
            if (exchanges == null) return false;
            bool delivered = false;
            long production = NextProductionBoundary();
            foreach (var record in exchanges)
            {
                var a = record.Action;
                if (record.Active && a.Kind == "open_trade_route" && a.Option == "food" && when > a.Year &&
                    (when <= a.Year + 1000 || when == production)) delivered |= ShipCargo(record, when);
            }
            return delivered;
        }

        private bool ShipCargo(PlanetsExchangeRecord r, long when)
        {
            var a = r.Action;
            if (r.LastYear == when) return false; // A scheduled relief check may already have delivered this year's cargo.
            r.LastYear = when;
            var source = InhabitedSite(a.SpeciesId, a.Region);
            var target = InhabitedSite(a.TargetSpeciesId, a.TargetRegion);
            if (source == null || target == null || !ReferenceEquals(source, r.Sender) || !ReferenceEquals(target, r.Receiver))
            { r.Status = "Shipments stopped because an endpoint lost its settlement."; return false; }
            string good = a.Option!;
            double from = source.SupplyInventory(good), to = target.SupplyInventory(good);
            double floor = good == "food" ? .25 : 0;
            double mass = Math.Min(.1 * source.Stock, Math.Min((from - floor) * source.Stock, (1 - to) * target.Stock));
            double shipped = mass / source.Stock, received = mass / target.Stock;
            if (Math.Min(shipped, received) <= 1e-12)
            {
                r.Status = from <= floor + 1e-12 ? "No shipment: the sender has no exportable surplus." : "No shipment: the receiving store is full.";
                return false;
            }
            source.SetExchangeStock(good, from - shipped); target.SetExchangeStock(good, to + received);
            r.Amount += shipped; r.Received += received; r.Deliveries++; r.LastDeliveryYear = when;
            r.Status = "Cargo delivered from the sending store to the receiving store.";
            return good == "food";
        }

        private void ProcessProductionExchanges(long year)
        {
            if (exchanges == null) return;
            foreach (var r in exchanges)
                if (r.Active && r.Action.Kind == "open_trade_route" && year > r.Action.Year + 1000)
                    ShipCargo(r, year);
            ObserveDiversionStocks();
        }
    }
}
