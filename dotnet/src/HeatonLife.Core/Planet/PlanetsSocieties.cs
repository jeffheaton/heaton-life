using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>A change at one species' community. Ages are formation years.</summary>
    public readonly struct PlanetsSocietyChange
    {
        public long Year { get; }
        public int Region { get; }
        public int SpeciesId { get; }
        public string Group { get; }
        public int PreviousLevel { get; }
        public int Level { get; }
        public string Evidence { get; }
        public PlanetsSettlement Site { get; }
        internal PlanetsSocietyChange(long year, PlanetsSettlement site, int previous, int level, string evidence)
        {
            Site = site; Year = year; Region = site.Region; SpeciesId = site.SpeciesId; Group = site.Group;
            PreviousLevel = previous; Level = level; Evidence = evidence;
        }
    }

    /// <summary>One inhabited site. Physical stocks are in planetary biomass; flows sent to the industry ledger are per maintenance ration.</summary>
    public sealed partial class PlanetsSettlement
    {
        public int Region { get; internal set; }
        public int SpeciesId { get; }
        public string Group { get; }
        internal int SeasonalRoute = -1, LastPaidFront = -1;
        internal long SeasonalDemonstration = -1;
        internal double SeasonalPupils;
        public double Stock { get; internal set; }
        public double Reserve { get; internal set; }
        // Household storage has its own capacity. The first census estimates its
        // opening fill from the local farm reserve per unit of resident biomass.
        private double? householdFood;
        internal double HouseholdFood
        {
            get => householdFood ?? (Stock > 0 ? Math.Min(1, Reserve / Stock) : 0);
            set => householdFood = Math.Clamp(value, 0, 1);
        }
        public double Nursery { get; internal set; }
        public double ManagedHarvest { get; internal set; }
        public double CooperativeCatch { get; internal set; }
        public double CooperativeCost { get; internal set; }
        public int SuccessfulTeams { get; internal set; }
        public int ProductiveHarvests { get; internal set; }
        public double Labor { get; internal set; }
        public double FoodForTrade { get; internal set; }
        public double MineralAccess { get; internal set; }
        public double EnergyAccess { get; internal set; }
        public int LocalLevel { get; internal set; }
        private int currentLevel;
        public int CurrentLevel
        {
            get => currentLevel;
            internal set
            {
                int previous = currentLevel;
                currentLevel = value;
                Industry.Services?.ChangeLevel(this, previous);
            }
        }
        public int PeakLevel { get; internal set; }
        public PlanetsIndustry Industry { get; } = new PlanetsIndustry();
        public PlanetsFoodPress? FoodPress { get; internal set; }
        public PlanetsLearnedForaging? LearnedForaging { get; internal set; }
        internal int Slot { get; set; }
        public double TrainedHelpers { get; internal set; }
        public double TeachingEffort { get; internal set; }
        public double Apprentices { get; internal set; }
        // Experienced helpers can rotate into paid instruction when new recruits are scarce.
        internal double WorkshopPupils => Math.Max(Apprentices, .1 * TrainedHelpers) / Stock;
        public double FarmFeed { get; internal set; }
        public double BroodstockAdded { get; internal set; }
        public double ReserveWithdrawal { get; internal set; }
        internal double PaidLabor, PaidCargo;
        internal bool NewWorkshopPeak;
        internal bool RepeatToolDue;
        public int WorkingToolUses { get; internal set; }
        public double ToolEffort { get; internal set; }
        public double ToolHarvest { get; internal set; }
        public bool ManagedCrop { get; internal set; }
        public double FieldTending { get; internal set; }
        internal PlanetsSettlement(int slot, int region, int speciesId, string group)
        { Slot = slot; Region = region; SpeciesId = speciesId; Group = group; }
    }

    /// <summary>Sparse living communities with a fixed grid lookup. A dying community leaves only its reported history and the world peak.</summary>
    public sealed partial class PlanetsSocieties
    {
        private readonly List<PlanetsSettlement> sites = new List<PlanetsSettlement>();
        private int[] index;
        private Pcg32? landTrials;
        internal PlanetsSocieties(int slots, int[][]? neighbors = null, int sectors = 0)
        {
            index = new int[slots];
            adjacentRegions = neighbors;
            gridSectors = sectors;
        }
        public IReadOnlyList<PlanetsSettlement> Settlements => sites;
        internal List<PlanetsSettlement> WorkshopRoster => sites;
        internal PlanetsSettlement SiteByIndex(int index) => sites[index];
        // Most workshop appointments involve one government. Index new arrivals
        // in site order and rebuild only after a swap-delete or independence.
        private readonly Dictionary<int, List<PlanetsSettlement>> workshopSites = new();
        private int indexedSites;

        private readonly List<PlanetsSettlement> emptyWorkshop = new();
        internal List<PlanetsSettlement> WorkshopSites(int civilizationId)
        {
            while (indexedSites < sites.Count)
            {
                var site = sites[indexedSites++];
                if (!workshopSites.TryGetValue(site.CivilizationId, out var group))
                    workshopSites.Add(site.CivilizationId, group = new List<PlanetsSettlement>());
                group.Add(site);
            }
            return workshopSites.TryGetValue(civilizationId, out var members)
                ? members : emptyWorkshop;
        }

        private void InvalidateWorkshopSites()
        {
            if (indexedSites == 0) return;
            foreach (var group in workshopSites.Values) group.Clear();
            indexedSites = 0;
        }

        internal HashSet<int>? WorkingCivilizations;
        public int CurrentLevel { get; internal set; }
        public int PeakLevel { get; private set; }
        public event Action<PlanetsSocietyChange>? Changed;
        public event Action<PlanetsSettlement>? SettlementLost;
        public event Action<PlanetsHusbandryShipment>? HusbandryShipped;
        public event Action<PlanetsSettlement, PlanetsSettlement, double, double>? MentorTravelPaid;
        internal void ReportMentorPayment(PlanetsSettlement payer, PlanetsSettlement home,
            double fare, double delivered) => MentorTravelPaid?.Invoke(payer, home, fare, delivered);
        internal void ReportHusbandry(PlanetsHusbandryShipment shipment) => HusbandryShipped?.Invoke(shipment);
        public event Action<long, PlanetsSettlement>? TradePracticeObserved;
        internal void ObserveMarket(long year, PlanetsSettlement site) =>
            TradePracticeObserved?.Invoke(year, site);

        internal bool TriesTool(int seed, double probability)
        {
            landTrials ??= new Pcg32(unchecked((ulong)seed), 511);
            return landTrials.Uniform() < probability;
        }
        internal PlanetsSettlement? At(int key) =>
            (uint)key >= (uint)index.Length || index[key] == 0 ? null : sites[index[key] - 1];
        public PlanetsSettlement? SiteInRegion(PlanetsSettlement site, int region)
        {
            if (region < 0) return null;
            var peer = At(site.Slot - site.Region + region);
            return peer != null && peer.SpeciesId == site.SpeciesId && peer.Region == region &&
                (WorkingCivilizations == null || WorkingCivilizations.Contains(peer.CivilizationId)) ? peer : null;
        }
        internal PlanetsSettlement Add(int key, int region, int speciesId, string group, long year = 0,
            PlanetsSettlement? founder = null, string? surveyName = null)
        {
            if (key >= index.Length) Array.Resize(ref index, Math.Max(2 * index.Length, key + 1));
            var site = new PlanetsSettlement(key, region, speciesId, group);
            site.Civilization = Affiliation(site, year, founder, surveyName);
            site.DistantColony = founder != null && adjacentRegions != null &&
                Array.IndexOf(adjacentRegions[region], founder.Region) < 0;
            Service.Register(site, sites.Count);
            sites.Add(site);
            index[key] = sites.Count;
            return site;
        }
        internal void MoveWithCrust(int[] destination, int[][]? neighbors)
        {
            Array.Clear(index, 0, index.Length);
            for (int i = 0; i < sites.Count; i++)
            {
                var site = sites[i];
                int next = destination[site.Region];
                var adjacent = neighbors?[next];
                if (adjacent != null)
                {
                    site.SeasonalRoute = PlanetsDrift.LocalDestination(site.SeasonalRoute, next, destination, adjacent);
                    site.LastPaidFront = PlanetsDrift.LocalDestination(site.LastPaidFront, next, destination, adjacent);
                    if (site.LastPaidFront < 0)
                    {
                        site.SeasonalDemonstration = -1;
                        site.SeasonalPupils = 0;
                    }
                }
                else if (next != site.Region ||
                    (site.SeasonalRoute >= 0 && destination[site.SeasonalRoute] != site.SeasonalRoute) ||
                    (site.LastPaidFront >= 0 && destination[site.LastPaidFront] != site.LastPaidFront))
                {
                    site.SeasonalRoute = site.LastPaidFront = -1;
                    site.SeasonalDemonstration = -1;
                    site.SeasonalPupils = 0;
                }
                site.Industry.MoveWithCrust(site.Region, next, destination, adjacent);
                site.Slot += next - site.Region;
                site.Region = next;
                if (site.Slot >= index.Length) Array.Resize(ref index, Math.Max(2 * index.Length, site.Slot + 1));
                index[site.Slot] = i + 1;
            }
        }

        internal void Remove(int i)
        {
            SettlementLost?.Invoke(sites[i]);
            var last = sites[sites.Count - 1];
            index[sites[i].Slot] = 0;
            Service.Remove(sites[i]);
            if (i != sites.Count - 1)
            {
                Service.Remove(last);
                Service.Register(last, i);
                sites[i] = last;
                index[last.Slot] = i + 1;
            }
            sites.RemoveAt(sites.Count - 1);
            InvalidateWorkshopSites();
        }
        internal void Report(long year, PlanetsSettlement site, int level, string evidence)
        {
            int previous = site.CurrentLevel;
            if (level == previous) return;
            int prior = previous;
            if (level >= 3 && site.PeakLevel < 3 && IsolatedColony(site))
            {
                int parent = site.CivilizationId;
                histories[parent - 1].Change(year, previous, 0);
                site.Civilization = RecordCivilization(site, year, null, parent);
                InvalidateWorkshopSites();
                if (site.CivicCensus != null)
                {
                    var census = site.CivicCensus;
                    for (int i = 0; i < census.Length; i++)
                        if (census[i].CivilizationId == parent)
                            census[i] = new PlanetsCivilizationResidents(site.CivilizationId,
                                site.CivilizationName, census[i].Inhabitants);
                    site.SetCivicCensus(census);
                }
                prior = 0;
                evidence += " The colony grew its own food and formed a new government" +
                    " beyond the reach of its sponsor's towns and trade.";
            }
            if (site.KnowledgeLevel > previous) site.AgeKnowledge(year);
            if (level < 9 && previous >= 9)
            {
                site.Industry.GridParts = 0;
                if (site.PlanetaryPartner != null)
                {
                    site.PlanetaryPartner.PlanetaryPartner = null;
                    site.PlanetaryPartner = null;
                    gridLosses.Add(site.CivilizationId);
                }
            }
            site.CurrentLevel = level;
            histories[site.CivilizationId - 1].Change(year, prior, level);
            site.LearnOperation(year, level);
            if (level > site.PeakLevel)
            {
                site.PeakLevel = level;
                PeakLevel = Math.Max(PeakLevel, level);
            }
            Changed?.Invoke(new PlanetsSocietyChange(year, site, previous, level, evidence));
        }
    }

    public sealed partial class PlanetsFoodWeb
    {
        private PlanetsSocieties? societies;
        public PlanetsSocieties? Societies => societies;

        private FoodWebPopulation SettlementPopulation(PlanetsSettlement site) =>
            SettlementPopulation(site, out _, out _);

        private FoodWebPopulation SettlementPopulation(PlanetsSettlement site,
            out AquaticHunter? hunter, out PlanetsAnimal? animal)
        {
            // Settlement slots follow the ecology's order: aquatic hunters, land animals, inherited animals.
            int plan = site.Slot / RegionCount;
            hunter = plan < hunters.Length ? hunters[plan] : null;
            if (hunter != null)
            {
                animal = null;
                return hunter.Population;
            }

            int animalIndex = plan - hunters.Length;
            int landPlans = diversity?.Animals.Count ?? 0;
            animal = animalIndex < landPlans ? diversity!.Animals[animalIndex]
                : inheritance!.Animals[animalIndex - landPlans];
            return animal.Population;
        }

        public PlanetsSocieties EnableSocieties()
        {
            if (stoneTrial == null) throw new InvalidOperationException("Local tool use must be enabled to found a society.");
            if (societies != null) return societies;
            societies = new PlanetsSocieties(hunters.Length * RegionCount, neighbors, Sectors);
            // A development checkpoint can predate the society ledger. Recognize only techniques its inhabitants already use.
            for (int h = 0; h < hunters.Length; h++)
                for (int i = 0; i < RegionCount; i++)
                    if (hunters[h].Population.Established[i] && stoneTrial.Practices[h][i].FunctionalUseIntervals >= 2)
                    {
                        var site = societies.Add(h * RegionCount + i, i, hunters[h].SpeciesId, hunters[h].Group, year);
                        site.Stock = hunters[h].Population.Stock[i];
                        site.LocalLevel = 1;
                        societies.Report(year, site, 1, "A living community has a recorded local tool tradition.");
                        societies.CurrentLevel = 1;
                    }
            return societies;
        }

        // Population, captive animals and stored food have separate ledgers. Debits below enter the ordinary
        // predator/prey population update, so food retained for farming or industry cannot also fuel reproduction.
        private double FeedSettlement(PlanetsSocieties culture, AquaticHunter hunter, int region, double stock,
            double wildCatch, double ordinaryWork, double baselineGain)
        {
            int slot = hunter.Shelf ? 0 : 1;
            return FeedAquaticSettlement(culture, slot, hunter.SpeciesId, hunter.Group,
                hunter.Population, hunter.Upkeep, region, stock, wildCatch, ordinaryWork, baselineGain,
                stoneTrial!.Practices[slot][region], stoneTrial.Harvests[slot][region]);
        }

        private static void IdleToolSite(PlanetsSettlement site)
        {
            // A visitor may have left a nursery or funded an earlier field shift.
            // Supplies persist, but receipts for work do not carry over.
            site.LocalLevel = 0;
            site.Nursery *= 1 - (site.ManagedCrop ? AlgalUpkeep : GrazerUpkeep);
            site.FarmFeed = site.ManagedHarvest = site.FieldTending = site.BroodstockAdded = 0;
            site.CooperativeCatch = site.CooperativeCost = site.TeachingEffort = site.Apprentices = 0;
            site.PaidLabor = site.PaidCargo = site.Labor = site.FoodForTrade = 0;
        }

        private double FeedAquaticSettlement(PlanetsSocieties culture, int slot, int speciesId, string group,
            FoodWebPopulation population, double maintenance, int region, double stock, double wildCatch,
            double ordinaryWork, double baselineGain, StoneWedgeTrial.Practice wedge, StoneWedgeTrial.Harvest tool)
        {
            int key = slot * RegionCount + region;
            var site = culture.At(key);
            if (!population.Established[region]) return baselineGain;
            if (wedge.FunctionalUseIntervals < 2)
            {
                if (site != null) IdleToolSite(site);
                if (wedge.FunctionalUseIntervals == 1 && wedge.PreviousWedgePaid)
                {
                    site ??= culture.Add(key, region, speciesId, group, year);
                    site.Stock = stock;
                    site.WorkingToolUses = 1;
                    site.ToolEffort = tool.Shaped;
                    site.ToolHarvest = tool.ShelteredCatch;
                    site.RepeatToolDue = true;
                }
                return baselineGain;
            }
            if (site == null)
            {
                site = culture.Add(key, region, speciesId, group, year);
                site.Stock = stock;
                site.LocalLevel = 1;
                culture.Report(year, site, 1, "Residents made a stone wedge and caught sheltered prey in two distinct intervals.");
            }
            site.LocalLevel = 1;
            site.Stock = stock;
            double upkeep = maintenance * stock;
            site.RepeatToolDue = false;
            site.WorkingToolUses = wedge.FunctionalUseIntervals;
            site.ToolEffort = tool.Shaped;
            site.ToolHarvest = tool.ShelteredCatch;
            double relief = stoneTrial!.Relief[region];
            site.MineralAccess = relief / (.25 + relief);
            // Benthic collectors receive attenuated surface light, with a 50-meter optical depth.
            // Increasing water depth, ice, dimmer sunlight and local shade all limit usable power.
            double sunlight = light[region] * initialFlux * (1 + brightening * (year / 1_000_000L));
            site.EnergyAccess = Math.Min(1, sunlight * exposed[regionBand[region]] * DetMath.Exp(-DepthAt(region) / .05));
            bool previousTeam = site.CooperativeCatch * GrazingYield > site.CooperativeCost;
            bool previousFarmWork = site.ManagedHarvest > 0;
            site.CooperativeCatch = site.CooperativeCost = site.ManagedHarvest = site.Labor = site.FoodForTrade = 0;
            site.TeachingEffort = site.Apprentices = site.FarmFeed =
                site.BroodstockAdded = site.ReserveWithdrawal = 0;
            if (algalRate[region] <= 0)
            {
                site.Nursery = site.Reserve = site.TrainedHelpers = 0;
                site.PaidLabor = site.PaidCargo = site.Labor = site.FoodForTrade = 0;
                return baselineGain;
            }
            // Apprentices learn to position a catcher when experienced members demonstrate a working wedge.
            // On later meals the flusher teaches that role to new participants. Both jobs cost feeding energy.
            double instructors = Math.Min(.22 * stock, .92 * site.TrainedHelpers);
            if (tool.ShelteredCatch > 0 || previousTeam || previousFarmWork)
            {
                // In a tool demonstration each experienced handler can instruct one apprentice.
                // On a later hunt or farm task, the trained helpers can teach their own replacements.
                double demonstrators = (tool.ShelteredCatch > 0 ? tool.Shaped : 0) + instructors;
                site.Apprentices = Math.Min(demonstrators, Math.Max(0, .22 * stock - instructors));
                site.TeachingEffort = .035 * site.Apprentices;
            }
            site.TrainedHelpers = instructors + site.Apprentices;
            if (instructors < .002 * stock && site.Apprentices == 0) site.SuccessfulTeams = 0;
            var (captured, teamCost) = PairedCatch(region, stock, instructors, 0);
            if (captured > 0)
            {
                crevices![region].MatureSheltered -= captured;
                DebitHunterPrey(region, captured);
                if (GrazingYield * captured > teamCost && site.SuccessfulTeams < 2) site.SuccessfulTeams++;
            }
            site.CooperativeCatch = captured;
            site.CooperativeCost = teamCost;
            bool coordinated = site.SuccessfulTeams >= 2 && instructors >= .002 * stock;
            if (coordinated && captured * GrazingYield > teamCost) site.LocalLevel = 2;

            // A share of a live catch becomes broodstock. The enclosed grazers must eat real algae here;
            // the rest of the food web loses that feed. Their young provide a managed harvest.
            double seed = 0, care = 0;
            if (coordinated && Algae.Stock[region] > viableStock)
            {
                seed = Math.Min(.3 * captured, Math.Max(0, 3 * stock - site.Nursery));
                site.BroodstockAdded = seed;
                site.Nursery += seed;
                if (site.Nursery > 0)
                {
                    double algae = Algae.Stock[region];
                    double feed = Math.Min(.15 * algae, site.Nursery * .72 * algae / (algae + .003 / RegionCount));
                    site.FarmFeed = feed;
                    Algae.Stock[region] -= feed;
                    Algae.LocalGrowth[region] = Math.Max(0, Algae.LocalGrowth[region] - feed);
                    if (Shore != null) Shore.AlgalSurplus[region] = Math.Max(0, Shore.AlgalSurplus[region] - feed);
                    double growth = GrazingYield * feed - GrazerUpkeep * site.Nursery;
                    site.Nursery = Math.Max(0, site.Nursery + growth);
                    // The enclosure size and animal care are limited by the labor of local residents.
                    site.ManagedHarvest = Math.Min(site.Nursery, Math.Max(.45 * Math.Max(0, growth), site.Nursery - 5 * stock));
                    site.Nursery -= site.ManagedHarvest;
                    care = .008 * Math.Min(stock, site.Nursery);
                    if (feed > 0 && site.ManagedHarvest * GrazingYield > care) site.LocalLevel = 2;
                }
            }
            else site.Nursery *= 1 - GrazerUpkeep;

            double meal = GrazingYield * (wildCatch + captured - seed + site.ManagedHarvest);
            double gain = meal - upkeep - ordinaryWork - teamCost - site.TeachingEffort - care;
            SettlementPopulation(site, out var hunter, out var animal);
            double learning = hunter?.Learning ?? animal!.Learning;
            double manipulation = hunter?.Manipulation ?? animal!.Manipulation;
            if (crevices != null && site.TrainedHelpers > 0)
            {
                ref var protectedPool = ref crevices[region];
                double remaining = AvailableGrazerPrey(region);
                double sheltered = Math.Min(remaining, protectedPool.MatureSheltered);
                // An observer can also predict where mobile prey will pass on its next
                // route. Keep it separate from the prey extracted from fixed crevices.
                double moving = Math.Max(0, Math.Min(MobileGrazers(region), remaining - sheltered));
                double depth = DepthAt(region);
                double openFraction = depth / (depth + ShelfDepthKm);
                double mobilePatch = openFraction * moving;
                double hard = sheltered + mobilePatch;
                double access = hard > 0 ? (sheltered * protectedPool.Access + mobilePatch * openFraction) / hard : 0;
                site.LearnedForaging ??= new PlanetsLearnedForaging();
                site.LearnedForaging.Forage(site, year, stock, upkeep, baselineGain, access,
                    learning, manipulation, sheltered, mobilePatch, GrazingYield,
                    out double fromShelter, out double fromMobile, out double tuition);
                double extra = fromShelter + fromMobile;
                protectedPool.MatureSheltered -= fromShelter;
                protectedPool.TakenByTools += fromShelter;
                DebitHunterPrey(region, extra);
                gain += GrazingYield * extra - tuition; meal += GrazingYield * extra;
            }
            if (site.FoodPress != null && crevices != null)
            {
                ref var pool = ref crevices[region];
                double protectedPrey = Math.Min(Grazers.Stock[region], pool.MatureSheltered);
                site.FoodPress.Harvest(year, upkeep, gain, site.Reserve, 0, 0, protectedPrey * pool.Access,
                    GrazingYield, out _, out double shelled);
                pool.MatureSheltered -= shelled;
                pool.TakenByTools += shelled;
                DebitHunterPrey(region, shelled);
                gain += GrazingYield * shelled;
                meal += GrazingYield * shelled;
            }
            double seasonal = FollowSeason(site, stock, upkeep, baselineGain, manipulation,
                learning, 0, hunter?.MovementFraction ?? animal!.MovementRate);
            meal += seasonal;
            gain = ProvisionSettlement(site, upkeep, gain + seasonal);
            return meal + site.ReserveWithdrawal > 0 ? gain : -stock;
        }

        // Crop gardens, shore pens, and underwater enclosures use the same reserve,
        // spoilage, surplus and labor accounting before entering the common trade model.
        internal static double ProvisionSettlement(PlanetsSettlement site, double upkeep, double gain)
        {
            // Last season's actual paid jobs set demand for working rations. Residents
            // still eat first, and this season's deposit is unavailable for payroll.
            double previousJobs = site.CurrentLevel >= 3 ? site.PaidLabor + site.PaidCargo : 0;
            site.PaidCargo = site.PaidLabor = site.Labor = site.FoodForTrade = 0;
            site.Reserve *= .80;  // spoilage of food held over into the next ecological interval
            double withdrawal = Math.Min(site.Reserve, Math.Max(0, -gain));
            site.ReserveWithdrawal = withdrawal;
            site.Reserve -= withdrawal;
            gain += withdrawal;
            double savedForWork = Math.Max(0, site.Reserve - .12 * upkeep);
            if (site.ManagedHarvest * GrazingYield > .05 * upkeep && site.ProductiveHarvests < 2) site.ProductiveHarvests++;
            if (site.LocalLevel >= 2 && gain > 0 && site.ManagedHarvest > 0)
            {
                double stored = Math.Min(.24 * gain, Math.Max(0, 3 * upkeep - site.Reserve));
                site.Reserve += stored;
                gain -= stored;
            }
            if (site.LocalLevel >= 2 && site.ProductiveHarvests >= 2 && site.Reserve > .12 * upkeep && site.ManagedHarvest > 0)
            {
                site.LocalLevel = 3;
                double available = Math.Max(0, gain);
                double labor = Math.Min(upkeep, .38 * available);
                double cargo = Math.Min(upkeep, .23 * available);
                double reserveBudget = Math.Min(savedForWork, Math.Max(0, previousJobs - labor - cargo));
                double laborFromStore = Math.Min(upkeep - labor, reserveBudget * (38.0 / 61.0));
                double cargoFromStore = Math.Min(upkeep - cargo, reserveBudget - laborFromStore);
                site.PaidLabor = labor + laborFromStore;
                site.PaidCargo = cargo + cargoFromStore;
                site.Reserve -= laborFromStore + cargoFromStore;
                gain -= labor + cargo;
            }
            return gain;
        }

        private double[]? nativeMetalRemaining;
        private bool DryKilnGround(int region) =>
            elevation[region] > Math.Max(lastWaterline, waterline) && exposed[regionBand[region]] > 0;

        private (int Region, int Origin, double Growth) KilnShore(PlanetsSettlement site, double oxidant,
            FoodWebPopulation? plants)
        {
            var shop = site.Industry.Metalworking;
            double order = Math.Max(site.Industry.UnfilledInsulatorOrder, site.Industry.UnfilledConductorOrder);
            if (shop == null || shop.WaterDepthKm <= 0 || shop.WaterDepthKm > ShelfDepthKm ||
                oxidant <= .15 || (order <= 0 && shop.ShoreRegion < 0)) return (-1, -1, 0);

            int best = -1, origin = -1;
            double available = 0;
            foreach (int region in neighbors[site.Region])
            {
                if (!DryKilnGround(region)) continue;
                int source = crustOrigin?[region] ?? region;
                double growth = plants != null && plants.Established[region]
                    ? Math.Min(Math.Max(0, plants.Stock[region] - founderStock), plants.LocalGrowth[region]) : 0;
                // Keep a surviving kiln even when another patch now has more fuel.
                if (region == shop.ShoreRegion && source == shop.shoreOrigin) return (region, source, growth);
                if (order > 0 && (growth > available || (growth == available && region < best)))
                    (best, origin, available) = (region, source, growth);
            }
            return (best, origin, available);
        }

        private void WorkLocalMinerals(PlanetsSettlement site, double oxidant)
        {
            if (nativeMetalRemaining == null)
            {
                nativeMetalRemaining = new double[RegionCount];
                for (int r = 0; r < RegionCount; r++)
                    nativeMetalRemaining[r] = 8 * founderStock * terrain.NativeMetalExposure(crustOrigin?[r] ?? r);
            }
            int i = site.Region;
            bool dry = DryKilnGround(i);
            var plants = Shore?.Plants.Population;
            var (shore, origin, growth) = KilnShore(site, oxidant, plants);
            int fuelRegion = shore >= 0 ? shore : i;
            if (dry && plants != null && plants.Established[i])
                growth = Math.Min(Math.Max(0, plants.Stock[i] - viableStock), plants.LocalGrowth[i]);
            double residue = dry && site.ManagedCrop && site.FarmFeed > 0 && site.Nursery > 0
                ? .15 * site.ManagedHarvest : 0;
            double harvested = site.Industry.WorkMinerals(year, oxidant, dry || shore >= 0,
                Math.Max(0, growth) + residue, ref nativeMetalRemaining[i], shore, origin);
            double surplus = growth > 0 ? Math.Min(growth, Math.Max(0, plants!.Stock[fuelRegion] - founderStock)) : 0;
            if (harvested > surplus) harvested = Math.Max(surplus, harvested - residue);
            if (plants != null && harvested > 0)
            {
                InvalidateFoodRegion(fuelRegion);
                plants.Harvest(fuelRegion, harvested);
                plants.LocalGrowth[fuelRegion] -= harvested;
            }
        }

        private void FinishSettlementSeason(PlanetsSocieties culture, double atmosphericOxidant)
        {
            WorkAndTrade(culture, atmosphericOxidant, culture.WorkshopRoster, year, false);
            ShareHusbandry(culture);
            HireForagingMentors(culture);
        }

        // These scratch lists never escape the shift. Reuse their backing
        // arrays across dates and release references before reporting changes.
        private readonly List<(PlanetsSettlement, PlanetsSettlement)> priorRoutes = new();
        private readonly List<PlanetsSettlement> poweredSites = new();

        // Keep one production order for the harvest and the shorter rounds it can fund.
        private void WorkAndTrade(PlanetsSocieties culture, double atmosphericOxidant,
            List<PlanetsSettlement> sites, long harvestYear, bool betweenHarvests)
        {
            try
            {
                culture.AgeSatellites(year);
                var standingRoutes = PreviousOperatingRoutes(culture, sites);
                var poweredPorts = RunSettlementWorkshops(culture, atmosphericOxidant, sites, harvestYear, betweenHarvests);
                RenewOperatingRoutes(culture, standingRoutes);
                TradeSettlementGoods(culture, poweredPorts, sites);
            }
            finally
            {
                priorRoutes.Clear();
                poweredSites.Clear();
            }
            SupplyAndOperateDistrictPorts(culture, sites);
            SupplyRemoteContacts(culture, sites);
            TradeLocalWorkshopMaterials(sites);
            // Trade may supply a tested sample. A field party must assay its own find.
            foreach (var site in sites)
            {
                var school = site.Industry.School;
                if (school == null || !school.NeedsSample(year)) continue;
                bool wet = DepthAt(site.Region) > 0;
                foreach (int peer in neighbors[site.Region])
                {
                    if ((DepthAt(peer) > 0) != wet) continue;
                    double relief = stoneTrial!.Relief[peer];
                    school.ReceiveSample(site.Industry, site.Industry, peer, year, relief / (.25 + relief), 4, 0);
                    if (!school.NeedsSample(year)) break;
                }
            }
            RecordSettlementLevels(culture, sites, betweenHarvests);
        }

        private List<(PlanetsSettlement, PlanetsSettlement)>? PreviousOperatingRoutes(
            PlanetsSocieties culture, List<PlanetsSettlement> sites)
        {
            // Keep the previous shift's operating routes. A regional terminal can
            // renew an actual maintenance delivery as soon as this shift's crews,
            // pay, parts and power are available. A route that cannot depart
            // can try again after the regular round of trade and repairs.
            List<(PlanetsSettlement, PlanetsSettlement)>? standingRoutes = null;
            foreach (var site in sites)
            {
                int next = site.Industry.DistrictServicePeer(year);
                if (next <= site.Region) continue;
                var peer = culture.SiteInRegion(site, next);
                if (peer?.Industry.DistrictServicePeer(year) == site.Region)
                    (standingRoutes ??= priorRoutes).Add((site, peer));
            }
            return standingRoutes;
        }

        private List<PlanetsSettlement>? RunSettlementWorkshops(PlanetsSocieties culture,
            double atmosphericOxidant, List<PlanetsSettlement> sites, long harvestYear, bool betweenHarvests)
        {
            List<PlanetsSettlement>? poweredPorts = null;
            for (int k = sites.Count - 1; k >= 0; k--)
            {
                var site = sites[k];
                int i = site.Region;
                var population = SettlementPopulation(site, out var hunter, out var animal);
                double upkeep = hunter?.Upkeep ?? animal!.Upkeep;
                if (site.FeedRounds > 0) FeedNewNursery(site, betweenHarvests);
                if (betweenHarvests && !population.Established[i])
                    GrowOutpost(site, population, hunter, animal);
                if (!population.Established[i] || site.SpeciesId != (hunter?.SpeciesId ?? animal!.SpeciesId))
                {
                    // Only the ecology census removes a site from the global list.
                    if (betweenHarvests) continue;
                    culture.Report(year, site, 0, hunter?.Loss[i] ?? "The local breeding population was lost.");
                    culture.Remove(k);
                    continue;
                }
                site.Stock = population.Stock[i];
                if (betweenHarvests && site.FoodPress?.LocalBatch == true)
                    LocalPress(site, hunter, animal, order: false);
                if (betweenHarvests) TendNursery(site, hunter, animal, site.Stock * upkeep);
                if (site.KnowledgeLevel > site.CurrentLevel) site.AgeKnowledge(year);
                if (site.LocalLevel >= 3)
                {
                    double ration = site.Stock * upkeep;
                    double issued = 0;
                    double paid = betweenHarvests ? PayWorkshop(site, ration, out issued) : 1;
                    site.Labor = Math.Min(1, paid * site.PaidLabor / ration);
                    site.FoodForTrade = Math.Min(1, paid * site.PaidCargo / ration);
                    // Restart cultivation before paying to reopen an abandoned workshop.
                    if (site.CurrentLevel < 3 && site.PeakLevel >= 4 && site.KnowledgeLevel < 4)
                    {
                        site.Industry.Idle();
                        continue;
                    }
                    bool hasTools = hunter == null ? site.WorkingToolUses >= 2
                        : stoneTrial!.Practices[site.Slot / RegionCount][i].FunctionalUseIntervals >= 2;
                    var crew = new PlanetsWorkshopCrew(hunter?.BodySize ?? animal!.BodySize,
                        hunter?.Manipulation ?? animal!.Manipulation, hunter?.Learning ?? animal!.Learning,
                        site.TrainedHelpers / site.Stock, site.WorkshopPupils, hasTools, animal?.SequenceCapacity ??
                            PlanetsWorkshopCrew.AncestralCapacity(hunter!.BodySize, hunter.Learning));
                    site.Industry.LearnedInquiryShare =
                        site.LearnedForaging?.WorkYear == harvestYear ? site.LearnedForaging.SkilledShare : 0;
                    site.Industry.CohortBiomass = founderStock;
                    site.Industry.ConfigureMetalworking(DepthAt(i));
                    site.Industry.Produce(site.Labor, site.FoodForTrade, site.MineralAccess, site.EnergyAccess,
                        i, site.Stock, year, historySeed, site.SpeciesId, crew,
                        light[i] * exposed[regionBand[i]] * initialFlux * (1 + brightening * (year / 1_000_000L)), DepthAt(i));
                    if (site.ManagedHarvest > 0 && site.ProductiveHarvests >= 2)
                        site.Industry.StockGranary(crew, ration, site.FoodForTrade, issued);
                    WorkLocalMinerals(site, atmosphericOxidant);
                    if (site.Industry.ComputerOperations > 0)
                        (poweredPorts ??= poweredSites).Add(site);
                }
                else site.Industry.Idle();
                site.Industry.OpenDistrict(site.Stock, Math.Min(1, site.EnergyAccess + site.Industry.SolarInputGain), site.TrainedHelpers / site.Stock,
                    site.WorkshopPupils, animal?.Learning ?? hunter!.Learning);

            }
            return poweredPorts;
        }

        private void BuyServiceContacts(PlanetsSocieties culture, PlanetsSettlement town,
            PlanetsSettlement peer, double due)
        {
            var buyer = town.Industry;
            var port = buyer.RegionalPort!;
            if (PlanetsIndustry.CoversOrder(port.Contacts, due)) return;
            PlanetsIndustry.SendReplacementOrder(buyer, buyer, due);
            if (!PlanetsIndustry.CoversOrder(port.Contacts, due))
                PlanetsIndustry.SendReplacementOrder(peer.Industry, buyer, due);
            foreach (int other in neighbors[town.Region])
            {
                if (PlanetsIndustry.CoversOrder(port.Contacts, due)) return;
                if (other == peer.Region) continue;
                var seller = culture.SiteInRegion(town, other);
                if (seller != null && seller.LocalLevel >= 3)
                    PlanetsIndustry.SendReplacementOrder(seller.Industry, buyer, due);
            }
        }

        private void RestockDistrictPair(PlanetsSocieties culture, PlanetsSettlement site, PlanetsSettlement peer)
        {
            var a = site.Industry; var b = peer.Industry;
            if (site.Stock <= 0 || peer.Stock <= 0) return;
            double sendA = .0002 * peer.Stock / site.Stock, sendB = .0002 * site.Stock / peer.Stock;
            if (PlanetsIndustry.CoversOrder(a.RegionalPort!.Contacts, sendA) &&
                PlanetsIndustry.CoversOrder(b.RegionalPort!.Contacts, sendB)) return;
            // Only uncommitted resources may go into making or carrying replacements.
            using var holdA = a.ReserveRenewal(sendA);
            if (!holdA.HasValue) return;
            using var holdB = b.ReserveRenewal(sendB);
            if (!holdB.HasValue) return;
            BuyServiceContacts(culture, site, peer, sendA);
            BuyServiceContacts(culture, peer, site, sendB);
        }

        private void RenewOperatingRoutes(PlanetsSocieties culture,
            List<(PlanetsSettlement, PlanetsSettlement)>? standingRoutes)
        {
            if (standingRoutes != null)
            {
                foreach (var (site, peer) in standingRoutes)
                {
                    // A settlement can have disappeared during this shift. Only
                    // the surviving sites that prepaid their work may dispatch.
                    if (site.LocalLevel >= 3 && peer.LocalLevel >= 3 &&
                        ReferenceEquals(culture.SiteInRegion(site, site.Region), site) &&
                        ReferenceEquals(culture.SiteInRegion(site, peer.Region), peer))
                    {
                        RestockDistrictPair(culture, site, peer);
                        PlanetsIndustry.OperateDistrictLink(site.Industry, peer.Industry);
                    }
                }
            }
        }

        private void TradeSettlementGoods(PlanetsSocieties culture, List<PlanetsSettlement>? poweredPorts,
            List<PlanetsSettlement> sites)
        {
            Dictionary<PlanetsIndustry, double>? contactFreight = null;
            if (poweredPorts?.Count >= 2)
            {
                foreach (var site in poweredPorts)
                    foreach (int neighbor in neighbors[site.Region])
                    {
                        if (neighbor <= site.Region) continue;
                        var partner = culture.SiteInRegion(site, neighbor);
                        if (partner == null || !PlanetsIndustry.QuoteContactFreight(site.Industry, partner.Industry,
                            out double here, out double there)) continue;
                        contactFreight ??= new Dictionary<PlanetsIndustry, double>();
                        // One port can serve just one link. Allow its largest funded
                        // order, without adding all possible orders together.
                        contactFreight[site.Industry] = Math.Max(here, contactFreight.GetValueOrDefault(site.Industry));
                        contactFreight[partner.Industry] = Math.Max(there, contactFreight.GetValueOrDefault(partner.Industry));
                    }
            }
            foreach (var site in sites)
            {
                if (site.LocalLevel < 3) continue;
                foreach (int neighbor in neighbors[site.Region])
                {
                    if (neighbor <= site.Region) continue;
                    var partner = culture.SiteInRegion(site, neighbor);
                    if (partner != null && partner.LocalLevel >= 3)
                        PlanetsIndustry.Exchange(site.Industry, partner.Industry,
                            contactFreight?.GetValueOrDefault(site.Industry) ?? 0,
                            contactFreight?.GetValueOrDefault(partner.Industry) ?? 0);
                }
            }
            // Isolated markets can send their carriers farther after direct neighbors
            // have had first call on the transport budget. Both endpoints must have goods.
            foreach (var site in sites)
            {
                if (site.LocalLevel < 3 || site.Labor <= 0 || site.Industry.PhysicalTrades > 0) continue;
                var population = SettlementPopulation(site);
                TryOccupiedMarket(culture, site, population, contactFreight);
            }
        }

        private void SupplyAndOperateDistrictPorts(PlanetsSocieties culture, List<PlanetsSettlement> sites)
        {
            // A district order pays its own freight and ore, independently of food barter.
            foreach (var site in sites)
            {
                var hub = site.Industry;
                if (site.LocalLevel < 3 || !hub.HasPortStock) continue;
                PlanetsIndustry.SendReplacementOrder(hub, hub);
                PlanetsIndustry.SupplyDistrict(hub, hub, site.WorkshopPupils);
                foreach (int next in neighbors[site.Region])
                {
                    var town = culture.SiteInRegion(site, next);
                    if (town == null || town.LocalLevel < 3 || town.Stock <= 0) continue;
                    if (town.Industry.RegionalPort?.Supplier == site.Region)
                        PlanetsIndustry.SendReplacementOrder(hub, town.Industry);
                    PlanetsIndustry.SupplyDistrict(hub, town.Industry, town.WorkshopPupils);
                }
            }
            foreach (var site in sites)
            {
                if (site.LocalLevel < 3 || site.Industry.RegionalPort == null) continue;
                foreach (int next in neighbors[site.Region])
                {
                    if (next <= site.Region) continue;
                    var town = culture.SiteInRegion(site, next);
                    if (town != null && town.LocalLevel >= 3)
                        PlanetsIndustry.OperateDistrictLink(site.Industry, town.Industry);
                }
            }
        }

        private void RecordSettlementLevels(PlanetsSocieties culture,
            List<PlanetsSettlement> sites, bool betweenHarvests)
        {
            culture.PrepareGridReserves(year, sites);
            culture.CurrentLevel = 0;
            foreach (var site in sites)
            {
                if (betweenHarvests && site.Industry.MachineOutput > 0 && site.Labor > 0)
                {
                    SettlementPopulation(site, out var hunter, out var animal);
                    LocalPress(site, hunter, animal, order: true);
                }
                else if (!betweenHarvests && site.Industry.MachineOutput > 0)
                {
                    site.FoodPress ??= new PlanetsFoodPress();
                    site.FoodPress.Order(site, year, founderStock);
                }
                int higher = site.LocalLevel < 3 ? 0 : site.Industry.Finish();
                int level = Math.Max(site.LocalLevel, higher);
                if (level == 9 && culture.HasCoordination(site))
                    level = 10;
                if (site.LocalLevel >= 3) site.Industry.RecordTerminalProgress(year);
                site.NewWorkshopPeak = level > site.PeakLevel;
                if (level != site.CurrentLevel)
                    culture.Report(year, site, level, DescribeChange(site, level));
                site.MaintainKnowledge(year);
                site.RenewFarming(year, peer: culture.SiteInRegion(site, site.Industry.LastPacketPeer));
                culture.CurrentLevel = Math.Max(culture.CurrentLevel, level);
                if (site.Industry.Records != null) culture.ObserveMarket(year, site);
            }
            if (betweenHarvests)
                culture.CurrentLevel = Math.Max(culture.CurrentLevel, culture.Service.HighestLevel());
            culture.RefreshSatellites(year, sites);
        }

        private void HireForagingMentors(PlanetsSocieties culture)
        {
            foreach (var lab in culture.Settlements)
            {
                if (lab.Industry.ConfirmedPredictions < 2 || lab.Industry.Experiments <= 0 || lab.Reserve <= 0 ||
                    (lab.LearnedForaging?.SkilledShare ?? 0) > .03) continue;
                var animals = SettlementPopulation(lab);
                foreach (int adjacent in neighbors[lab.Region])
                {
                    var from = culture.SiteInRegion(lab, adjacent);
                    if (from?.LearnedForaging == null || !animals.Established[adjacent]) continue;
                    double workers = from.LearnedForaging.OfferMentor(Math.Min(.02 * lab.Stock,
                        Math.Min(lab.Reserve, Math.Max(0, animals.Stock[adjacent] - founderStock))));
                    if (workers <= viableStock) continue;
                    lab.LearnedForaging ??= new PlanetsLearnedForaging();
                    from.LearnedForaging.SendMentor(lab.LearnedForaging, workers, year);
                    animals.Stock[adjacent] -= workers; animals.Stock[lab.Region] += workers;
                    from.Stock = animals.Stock[adjacent]; lab.Stock = animals.Stock[lab.Region];
                    double delivered = .8 * workers;
                    lab.Reserve -= workers;
                    from.Reserve += delivered;
                    culture.ReportMentorPayment(lab, from, workers, delivered);
                    break;
                }
            }
        }

        // Four edges are the carrying range of this small expedition. The 4-neighbor
        // grid has at most 41 distinct cells within that range, including its origin.
        // A carrier can cross only living conspecific habitat. The first successful
        // shipment ends the expedition, so a farmer cannot spend its freight repeatedly.
        // Staffed neighboring markets can buy materials from another species on
        // land or at a shoreline. A delivery never counts as operating a network.
        private void TradeLocalWorkshopMaterials(List<PlanetsSettlement> sites)
        {
            Dictionary<int, List<PlanetsSettlement>>? sellers = null;
            foreach (var buyer in sites)
            {
                var order = buyer.Industry;
                if (buyer.LocalLevel < 3 || order.PhysicalTrades == 0 ||
                    order.UnfilledConductorOrder <= 0 && order.UnfilledInsulatorOrder <= 0) continue;
                if (sellers == null)
                {
                    sellers = new Dictionary<int, List<PlanetsSettlement>>();
                    foreach (var site in sites)
                    {
                        var stock = site.Industry.Metalworking;
                        if (stock == null || site.LocalLevel < 3 || site.Industry.PhysicalTrades == 0) continue;
                        if (!sellers.TryGetValue(site.Region, out var list))
                            sellers[site.Region] = list = new List<PlanetsSettlement>();
                        list.Add(site);
                    }
                }
                foreach (int neighbor in neighbors[buyer.Region])
                {
                    if (!sellers.TryGetValue(neighbor, out var markets)) continue;
                    foreach (var seller in markets)
                    {
                        if (seller.SpeciesId != buyer.SpeciesId)
                            PlanetsIndustry.FillElectricalOrders(seller.Industry, order, 1);
                        PlanetsIndustry.QuoteShoreMaterials(seller.Industry, order, year);
                    }
                }
            }
        }

        private void TryOccupiedMarket(PlanetsSocieties culture, PlanetsSettlement home,
            FoodWebPopulation population, Dictionary<PlanetsIndustry, double>? contactFreight)
        {
            const int carryingRange = 4;
            Span<int> visited = stackalloc int[1 + 2 * carryingRange * (carryingRange + 1)];
            int start = 0, count = 1;
            visited[0] = home.Region;
            for (int distance = 1; distance <= carryingRange; distance++)
            {
                int end = count;
                for (int i = start; i < end; i++)
                    foreach (int next in neighbors[visited[i]])
                    {
                        if (!population.Established[next] || visited.Slice(0, count).IndexOf(next) >= 0) continue;
                        visited[count++] = next;
                        if (distance == 1) continue;
                        var partner = culture.SiteInRegion(home, next);
                        if (partner == null || partner.LocalLevel < 3 || partner.Labor <= 0) continue;
                        PlanetsIndustry.ExchangeCargo(home.Industry, partner.Industry, distance,
                            contactFreight?.GetValueOrDefault(home.Industry) ?? 0,
                            contactFreight?.GetValueOrDefault(partner.Industry) ?? 0);
                        if (home.Industry.PhysicalTrades > 0) return;
                    }
                if (count == end) return;
                start = end;
            }
        }

        internal static string DescribeChange(PlanetsSettlement site, int level)
        {
            if (site.WorkingToolUses >= 2 && level > site.CurrentLevel)
            {
                if (level == 1) return "Residents repeatedly shaped tools and used them to pry open food.";
                if (level == 2) return "Experienced gatherers taught helpers to work the same patch together; the food paid for their work.";
                if (level == 3) return site.ManagedCrop
                    ? "Tended food plants yielded repeated harvests and residents stored surplus rations."
                    : "Enclosed grazers fed on local plants and supplied repeated harvests and stored rations.";
            }
            if (level < site.CurrentLevel)
            {
                if (level == 0 && site.WorkingToolUses >= 2)
                    return "The residents could no longer obtain enough food from their tools, team work, or managed food supply.";
                if (level == 1)
                    return site.TrainedHelpers < .002 * site.Stock
                        ? "Too few trained helpers remained to work as a team."
                        : "The team no longer earned its working costs through a coordinated hunt or the managed nursery.";
                if (level == 2) return site.ManagedHarvest <= 0 ? "The managed nursery supplied no harvest this interval."
                    : "The harvest and stored rations could no longer support a permanent settlement.";
                if (level == 3)
                {
                    if (site.Labor <= 0) return "Food consumption left no available labor to ship cargo.";
                    return site.Industry.PhysicalTrades > 0
                        ? "Neighbors bartered, but the communities could not maintain a shared written account of the exchange."
                        : "Neither the local granary nor an exchange with a neighbor kept a ledger in use.";
                }
                if (level == 4) return "Accounting continued, but the shared works fell below operating capacity.";
                if (level == 5) return "The settlement maintained public works but could no longer reproduce its instrument measurements.";
                if (level == 6 && site.Industry.Design?.HasBuilders != true)
                    return "The workshop could no longer reproduce and fit its mill design with local workers and tools.";
                if (level == 6 && site.Industry.Maintenance is { MillPartsRequired: > 0, PartsInstalled: <= 0 } service
                    && site.Industry.PowerGenerated > 0)
                    return service.Specialists <= 0 ? "The mill had no qualified specialists to service its worn bearings."
                        : "The workshop could not fit enough replacement bearings to run the mill.";
                if (level == 6 && site.Industry.PowerGenerated <= 0)
                {
                    if (site.Industry.UnfilledInsulatorOrder > 0)
                        return "The submerged workshop could not get enough watertight insulation for its generator.";
                    if (site.Industry.UnfilledConductorOrder > 0)
                        return "The workshop lacked conductive metal to build or replace its generator.";
                }
                if (level == 6) return site.Industry.PowerGenerated <= 0 ? "The settlement generated no power for its industry."
                    : "The machine output fell below operating capacity.";
                if (level == 7 && site.Industry.Precision is { } bench)
                {
                    if (bench.Status == "contact outside fit tolerance")
                        return "The mill kept running, but the workshop's new contacts did not fit the control socket.";
                    if (bench.Status == "no trained successor")
                        return "The mill kept running, but no trained successor could fit the electronic controls.";
                }
                if (level == 7) return "The machines kept working but precision electronics supplied no usable readings.";
                if (level == 8 && site.Industry.Maintenance is { AttemptedNetworkSupply: true } port)
                    return port.NetworkShortage == null ? "The other port could not supply its end of the link."
                        : "The link could not be serviced because this port ran short of " + port.NetworkShortage + ".";
                if (level == 8) return site.Industry.ComputerOperations <= 0
                    ? "Electronics were active, but the local computer processed no data."
                    : "The local computer operated, but no packet was exchanged with a powered peer.";
            }
            return level switch
            {
                1 => "Local residents practiced tool use.",
                2 => site.ManagedHarvest > 0 && site.CooperativeCatch * GrazingYield <= site.CooperativeCost
                    ? "Trained workers cooperated in a productive nursery, retaining the coordination learned by flushers and catchers."
                    : "Trained flushers and catchers repeated a coordinated hunt that paid both workers' costs.",
                3 => "Managed grazers produced repeated harvests and the settlement stored surplus food.",
                4 when site.Industry.Records?.OperatingGranary == true =>
                    "Trained clerks used the granary ledger to pay workers and store food for the next crew.",
                4 => "Clerks in both settlements read their predecessors’ records and signed for a new shipment.",
                5 => "The settlement supplied and maintained shared public works.",
                6 => "Local crews invested food, materials and labor in experiments and correctly predicted two measurements.",
                7 => "A later crew reproduced the taught hoist design, fitted a mill coupling, and a powered mill processed ore.",
                8 => "A successor learned the master gauge, fitted contacts to a different socket, and powered a working sensor.",
                10 => "Crews across the region coordinated emergency repairs on at least three working links. Each settlement used spare solar power to recycle worn contacts and stock replacement parts.",
                9 when site.CurrentLevel == 10 => PlanetsSocieties.LostReserve,
                9 => "Two settlements delivered replacement contacts, powered both ends of their link, and exchanged computer messages.",
                _ => "A working capability changed."
            };
        }
    }
}
