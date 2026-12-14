using System;
using System.Collections.Generic;
using System.Reflection;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsIndustryTests
    {
        // A comparatively mineral-rich port and a food-rich port trade across one edge.
        private static void Produce(PlanetsIndustry food, PlanetsIndustry ore, double orePower = .60)
        {
            food.Produce(.10, .065, .30, .5, 12, 1);
            ore.Produce(.10, .055, .55, orePower, 13, 1.5);
        }

        // These markets experience occasional loss of a local input. A good year at the
        // other port still provides something useful to ship during a shortage.
        internal static void ProduceChangingGoods(PlanetsIndustry a, PlanetsIndustry b, int tick,
            double orePower = .60, PlanetsWorkshopCrew? crew = null, double investigators = .025, double foodSurplus = .16)
        {
            // These tests start with provisioned ports and trained investigators.
            if (a.Metalworking == null) a.ConfigureMetalworking(0).ConductorMass = 10;
            if (b.Metalworking == null) b.ConfigureMetalworking(0).ConductorMass = 10;
            a.LearnedInquiryShare = b.LearnedInquiryShare = investigators;
            a.CohortBiomass = b.CohortBiomass = .0001;
            int season = tick % 16;
            bool lean = season >= 6 && season < 13;
            var builders = crew ?? new PlanetsWorkshopCrew(1.5, .80, .79, .22, .02, true);
            long year = (1L + tick) * 1_000_000;
            a.Produce(.20, foodSurplus, lean ? .06 : .55, .80, 12, 1, year, 0, 0, builders, materialGrade: .55);
            // The ore exporter also provisions a precision bench and a computer assembly crew.
            b.Produce(.36, lean ? .06 : .55, .75, orePower, 13, 1.5, year, 0, 0, builders, materialGrade: .30);
        }

        private static void Trade(PlanetsIndustry food, PlanetsIndustry ore)
        {
            PlanetsIndustry.Exchange(food, ore);
            food.Finish();
            ore.Finish();
        }

        [Theory]
        [InlineData(.22, 0, true)]
        [InlineData(.02, .02, true)]
        [InlineData(.22, .02, false)]
        public void ProvisionedPortsWithoutInvestigatorsNeedASeparateTeacherAndEquippedPupils(
            double helpers, double apprentices, bool tools)
        {
            var food = new PlanetsIndustry();
            var ore = new PlanetsIndustry();
            bool neededAnAssay = false;
            for (int tick = 0; tick < 300; tick++)
            {
                var crew = new PlanetsWorkshopCrew(1.5, .80, .79, helpers, apprentices, tools);
                ProduceChangingGoods(food, ore, tick, crew: crew, investigators: 0);
                Trade(food, ore);
                neededAnAssay |= food.ConfirmedPredictions >= 2 && food.School != null;
                Assert.Equal(0, food.School?.LocalExperiments ?? 0);
                Assert.Equal(0, ore.School?.LocalExperiments ?? 0);
                Assert.Equal(0, food.MachineOutput + ore.MachineOutput);
                Assert.Equal(0, food.PacketsReceived + ore.PacketsReceived);
            }
            Assert.Equal(tools, neededAnAssay);
            Assert.Equal(0, food.School?.ClassesFunded ?? 0);
        }

        [Fact]
        public void LocalResearchersMustBePaidAndReproduceThePreviousObservation()
        {
            var school = new PlanetsWorkshopSchool();
            var crew = new PlanetsWorkshopCrew(1.5, .80, .79, .22, .02, true);
            var shop = new PlanetsIndustry();
            // A production call gives the workshop a real payroll and usable stock.
            void Fund(long year, double population = 1, double work = .2)
            {
                shop.Produce(work, .15, .55, .80, 12, population, year, crew: crew);
                typeof(PlanetsIndustry).GetProperty(nameof(shop.TestLoad))!.SetValue(shop, year % 2 == 0 ? .35 : .70);
            }

            Fund(1);
            double food = shop.FoodInventory, ore = shop.OreInventory;
            Assert.Equal(0, school.TrainResearchers(shop, crew, 1, .003));
            Assert.Equal(.003 / .79 * .25, food - shop.FoodInventory, 12);
            Assert.Equal(.0003, ore - shop.OreInventory, 12);
            Assert.Equal(0, school.TrainResearchers(shop, crew, 1, .003));
            Assert.Equal(1, school.ClassesFunded);
            Fund(2, 1, 0);
            Assert.Equal(0, school.TrainResearchers(shop, crew, 2, .003));
            Fund(3);
            Assert.Equal(0, school.TrainResearchers(shop, crew, 3, .003));
            Fund(4, 2);
            Assert.Equal(.0015, school.TrainResearchers(shop, crew, 4, .003), 12);
            Assert.Equal(4L, school.FirstGraduationYear);
            school.Close();
            Fund(5, 2);
            Assert.Equal(0, school.TrainResearchers(shop, crew, 5, .003));
            Assert.Equal(1, school.ClassesGraduated);
        }

        [Fact]
        public void FirstBarterMovesCargoAndBalancesAcrossUnequalPopulations()
        {
            var food = new PlanetsIndustry();
            var ore = new PlanetsIndustry();
            Produce(food, ore);
            double mealsBefore = food.FoodInventory + 1.5 * ore.FoodInventory;
            double oreBefore = food.OreInventory + 1.5 * ore.OreInventory;
            Trade(food, ore);
            Assert.Equal(3, food.Level);
            Assert.Equal(3, ore.Level);
            Assert.Equal(0, food.RecordedTrades);
            Assert.Equal(0, ore.RecordedTrades);
            Assert.Empty(food.Shipments().ToArray());
            Assert.Empty(ore.Shipments().ToArray());
            Assert.True(food.TradeSent > 0 && ore.TradeSent > 0);
            Assert.Equal(food.TradeSent, 1.5 * ore.TradeReceived, 12);
            Assert.Equal(food.TradeReceived, 1.5 * ore.TradeSent, 12);
            Assert.Equal(mealsBefore, food.FoodInventory + 1.5 * ore.FoodInventory, 12);
            Assert.Equal(oreBefore, food.OreInventory + 1.5 * ore.OreInventory, 12);
        }

        [Fact]
        public void CouriersNeedUnreservedFreightAndRawSamplesRequireTheirOwnTest()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            for (int tick = 0; tick < 44; tick++)
            {
                ProduceChangingGoods(a, b, tick);
                Trade(a, b);
            }
            ProduceChangingGoods(a, b, 44);
            var school = a.School!;
            Assert.Equal(1, school.Lessons);
            var quarry = new PlanetsIndustry();
            const long year = 45_000_000;
            quarry.Produce(.0006, .11, .67, .1, 9, 1, year);
            double food = quarry.FoodInventory, ore = quarry.OreInventory;

            // The buyer's freight is fully booked, so no ordinary barter can mask the costs.
            // The quarry can pay for one edge, but not two or an already booked delivery.
            PlanetsIndustry.ExchangeCargo(quarry, a, 2, 0, 1);
            PlanetsIndustry.ExchangeCargo(quarry, a, 1, 1, 1);
            Assert.Equal(0, school.SamplesReceived);
            Assert.Equal(food, quarry.FoodInventory);
            Assert.Equal(ore, quarry.OreInventory);
            PlanetsIndustry.ExchangeCargo(quarry, a, 1, 0, 1);
            Assert.Equal(.00003, food - quarry.FoodInventory, 12);
            Assert.Equal(.00006, ore - quarry.OreInventory, 12);
            Assert.Equal(0, quarry.PhysicalTrades);
            Assert.Equal(0, a.RecordedTrades);
            Assert.Equal(year, school.FirstSampleYear);
            Assert.Equal(0, school.RecordsReceived);

            Trade(a, b);
            Assert.Equal(1, school.SamplesReceived);
            Assert.Equal(1, b.School!.RecordsReceived);
            ProduceChangingGoods(a, b, 45);
            Trade(a, b);
            Assert.Equal(2, school.Lessons);
            Assert.Equal(1, school.ImportedAssays);
            Assert.Equal(0, school.RemoteTests);
            Assert.Equal(0, b.School.ImportedAssays);
            Assert.Equal(1, b.School.RemoteTests);
            ProduceChangingGoods(a, b, 46);
            Trade(a, b);
            Assert.Equal(1, school.RemoteTests);
            Assert.Equal(0, school.AcceptedJoints);
        }

        [Fact]
        public void LeanerPortCannotPayForANetworkWithInsufficientSpares()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            for (int tick = 0; tick < 70; tick++)
            {
                ProduceChangingGoods(a, b, tick, foodSurplus: .15);
                Trade(a, b);
                Assert.True(a.Level < 9 && b.Level < 9);
            }
            Assert.True(a.ComputerOperations > 0 && b.ComputerOperations > 0);
            Assert.Equal("spare parts", a.Maintenance!.NetworkShortage);
            Assert.Equal(0, a.PacketsReceived + b.PacketsReceived);
        }

        [Fact]
        public void NetworkRequiresTwoOperatingComputersAndLosesCapabilityOnBlackoutOrPartition()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            var stages = new HashSet<int>();
            int tick = 0;
            for (; tick < 300; tick++)
            {
                ProduceChangingGoods(a, b, tick);
                Trade(a, b);
                stages.Add(a.Level);
                Assert.InRange(a.PowerConsumed, 0, a.PowerGenerated + 1e-12);
                Assert.InRange(b.PowerConsumed, 0, b.PowerGenerated + 1e-12);
                if (a.Level == 9 && b.Level == 9) break;
            }
            Assert.Equal(65, tick);
            for (int i = 4; i <= 9; i++) Assert.Contains(i, stages);
            Assert.Equal(9, a.Level);
            Assert.Equal(9, b.Level);
            Assert.Equal(13, a.LastPacketPeer);
            Assert.Equal(12, b.LastPacketPeer);
            Assert.Equal(a.SentPacketValue, b.LastPacketValue);
            Assert.Equal(b.SentPacketValue, a.LastPacketValue);
            Assert.True(b.PacketsReceived == 1 && a.PacketsReceived == 1 && a.ComputerOperations > 0);

            ProduceChangingGoods(a, b, ++tick, 0);
            Trade(a, b);
            Assert.Equal(0, b.PowerGenerated);
            Assert.Equal(0, b.ComputerOperations);
            Assert.Equal(0, a.PacketsReceived);
            Assert.True(a.Level < 9 && b.Level < 9);

            ProduceChangingGoods(a, b, ++tick);
            a.Finish();
            b.Finish();
            Assert.Equal(0, a.PacketsReceived);
            Assert.True(a.Level < 9 && b.Level < 9);
            b.Idle();
            Assert.Equal(0, b.Level);
            Assert.Equal(0, b.ComputerOperations);

            var crewWithoutPupils = new PlanetsWorkshopCrew(1.5, .80, .79, .22, 0, true);
            for (int i = 0; i < 60; i++)
            {
                ProduceChangingGoods(a, b, ++tick, crew: crewWithoutPupils);
                Trade(a, b);
            }
            Assert.True(a.Level < 7 && b.Level < 7);
            Assert.False(a.Design?.HasBuilders ?? false);
            Assert.False(b.Design?.HasBuilders ?? false);
            Assert.Equal(0, a.MachineOutput);
            Assert.Equal(0, b.PacketsSent);
        }

        [Fact]
        public void AReplacementCanReadAnEarlierRecordToChangeRealCargoDuringAShortage()
        {
            var foodPort = new PlanetsIndustry();
            var orePort = new PlanetsIndustry();
            bool sawNotation = false, sawLesson = false, sawUse = false, sawBarter = false;
            for (int tick = 0; tick < 300 && !sawUse; tick++)
            {
                ProduceChangingGoods(foodPort, orePort, tick);
                double aFood = foodPort.FoodInventory, aOre = foodPort.OreInventory;
                double bFood = orePort.FoodInventory, bOre = orePort.OreInventory;
                int earlierAUses = foodPort.Records?.ShortageUses ?? 0;
                int earlierBUses = orePort.Records?.ShortageUses ?? 0;
                Trade(foodPort, orePort);
                if (foodPort.PhysicalTrades > 0 && foodPort.RecordedTrades == 0) sawBarter = true;
                Assert.Equal(aFood + 1.5 * bFood, foodPort.FoodInventory + 1.5 * orePort.FoodInventory, 12);
                Assert.Equal(aOre + 1.5 * bOre, foodPort.OreInventory + 1.5 * orePort.OreInventory, 12);

                void CheckDecision(PlanetsIndustry site, int earlierUses, int peer)
                {
                    var practice = site.Records;
                    if (practice == null) return;
                    sawNotation |= practice.Inventions > 0;
                    sawLesson |= practice.Lessons > 0;
                    if (practice.ShortageUses == earlierUses) return;
                    sawUse = true;
                    Assert.True(practice.HasReaders);
                    Assert.True(practice.LastUseRecordYear < practice.LastUseYear);
                    Assert.True(practice.LastUseTaughtYear < practice.LastUseYear);
                    Assert.Equal(peer, practice.LastUsePeer);
                    Assert.True(practice.LastUseShortfall > 0 && practice.LastUseRecordedQuantity > 0);
                    Assert.True(practice.LastUseFood
                        ? practice.LastUseShippedFood > practice.LastUseBaselineFood
                        : practice.LastUseShippedOre > practice.LastUseBaselineOre);
                    Assert.Equal(practice.LastUseShippedFood, Math.Abs(foodPort.FoodInventory - aFood), 12);
                    Assert.Equal(practice.LastUseShippedOre, Math.Abs(foodPort.OreInventory - aOre), 12);
                }

                CheckDecision(foodPort, earlierAUses, 13);
                CheckDecision(orePort, earlierBUses, 12);
            }
            Assert.True(sawBarter && sawNotation && sawLesson && sawUse);
            for (int interval = 0; interval < 60; interval++)
            {
                foodPort.Idle();
                orePort.Idle();
            }
            Assert.False(foodPort.Records?.HasReaders ?? false);
            Assert.False(orePort.Records?.HasReaders ?? false);
            Assert.False(foodPort.Records?.HasTradition ?? false);
            Assert.False(orePort.Records?.HasTradition ?? false);
        }

        [Fact]
        public void AnEducatedSupplierCanAcceptAnOrderWithoutClaimingASecondShortage()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            for (int t = 0; t < 300; t++)
            {
                int season = t % 16;
                bool lean = season >= 6 && season < 13;
                a.Produce(.10, .30, lean ? .025 : .35, .80, 12, 1);
                b.Produce(.10, lean ? .025 : .35, .30, .65, 13, 1.5);
                Trade(a, b);
                if (a.RecordedTrades == 0) continue;
                Assert.True(a.Records!.HasReaders && b.Records!.HasReaders);
                Assert.Equal(0, a.Records.ShortageUses);
                Assert.True(b.Records.ShortageUses > 0);
                Assert.Equal(1, a.RecordedTrades);
                Assert.Equal(1, b.RecordedTrades);
                Assert.Equal(4, a.Level);
                Assert.Equal(4, b.Level);
                return;
            }
            Assert.Fail("No bilateral record supported by a successor's order was observed.");
        }

        [Fact]
        public void IdenticalProductivePortsCannotAdvanceJustByWaiting()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            for (int t = 0; t < 100; t++)
            {
                a.Produce(.1, .06, .5, .5, 12);
                b.Produce(.1, .06, .5, .5, 13);
                Trade(a, b);
                Assert.Equal(0, a.TradeReceived);
                Assert.Equal(0, b.TradeReceived);
                Assert.Equal(0, a.RecordedTrades);
                Assert.Equal(0, b.RecordedTrades);
                Assert.Equal(3, a.Level);
                Assert.Equal(3, b.Level);
            }
        }

        [Fact]
        public void EvenAFailedLiftingTrialUsesRealMaterialsAndMeals()
        {
            var port = new PlanetsIndustry();
            var design = new PlanetsMachineDesign();
            var crew = new PlanetsWorkshopCrew(.08, .77, .49, .22, .02, true);
            port.Produce(.10, .30, .55, .80);
            double ore = port.OreInventory;
            double food = port.FoodInventory;
            design.Begin(1_000_000);
            Assert.False(design.Practice(port, crew, 1.0));
            Assert.Equal(1, design.TimesTrialed);
            Assert.Equal(0, design.TimesLearned);
            Assert.Equal(1, design.HandlingFailures);
            Assert.True(design.LastBlockedIsPrototype && design.LastBlockedForce < design.LastBlockedLoad);
            Assert.True(port.OreInventory < ore && port.FoodInventory < food);
            Assert.Equal(0, design.Assemble(port, crew, 1.0, .10));

            var emptyPort = new PlanetsIndustry();
            var emptyWorkshop = new PlanetsMachineDesign();
            emptyPort.Produce(0, 0, 0, 0);
            emptyWorkshop.Begin(1_000_000);
            Assert.False(emptyWorkshop.Practice(emptyPort, crew, 1.0));
            Assert.Equal(0, emptyWorkshop.TimesTrialed);
            Assert.Equal(0, emptyPort.OreInventory);
            Assert.Equal(0, emptyPort.FoodInventory);
        }

        [Fact]
        public void AMillFromAnOlderSaveCannotRefineOreUntilANewDesignWasBuiltEarlier()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            int tick = 0;
            do
            {
                ProduceChangingGoods(a, b, tick++);
                Trade(a, b);
            } while (a.Level != 9 && tick < 300);
            Assert.Equal(9, a.Level);
            Assert.True(a.MachineOutput > 0 && a.RefinedMaterial > 0);

            // A pre-design save retains *all* of the operating market and its plant. The
            // design field alone was absent from its serialized PlanetsIndustry schema.
            typeof(PlanetsIndustry).GetField("design", BindingFlags.NonPublic | BindingFlags.Instance)!
                .SetValue(a, null);
            bool sawNewAssembly = false;
            for (int i = 0; i < 1200; i++)
            {
                bool hadNewMill = (a.Design?.Assemblies ?? 0) > 0;
                double previousRefined = a.RefinedMaterial;
                ProduceChangingGoods(a, b, tick++);
                Trade(a, b);
                if (!hadNewMill)
                {
                    Assert.Equal(0, a.MachineOutput);
                    Assert.Equal(0, a.ComputerOperations);
                    Assert.True(a.Level < 7);
                    Assert.Equal(previousRefined * .86, a.RefinedMaterial, 12);
                    sawNewAssembly |= (a.Design?.Assemblies ?? 0) > 0;
                }
                else if (a.MachineOutput > 0)
                {
                    Assert.True(sawNewAssembly);
                    Assert.True(a.Design!.OutputAssemblyYear < tick * 1_000_000L);
                    return;
                }
            }
            Assert.Fail("The provisioned port did not recommission and operate a replacement mill.");
        }

        [Fact]
        public void OnlyTheTaughtWorkingPatternCanLeaveAnInstallationForALaterInterval()
        {
            var port = new PlanetsIndustry();
            var design = new PlanetsMachineDesign();
            var crew = new PlanetsWorkshopCrew(1.5, .80, .79, .22, .02, true);
            const double coupling = .8;
            for (int year = 1; year <= 3; year++)
            {
                port.Produce(.20, .35, .6, .80);
                design.Begin(year);
                bool canBuild = design.Practice(port, crew, coupling);
                Assert.Equal(year == 3, canBuild);
                if (year == 1)
                {
                    Assert.Equal(1, design.TimesLearned);
                    Assert.Equal(0, design.TimesTaught);
                }
                if (year == 2)
                {
                    Assert.Equal(design.PlanRatio, design.TaughtRatio);
                    Assert.Equal(0, design.TimesReproduced);
                }
            }
            double openingOre = port.OreInventory;
            double openingFood = port.FoodInventory;
            Assert.Equal(0, design.Assemble(port, crew, 100, .01));
            Assert.Equal(0, design.Assemblies);
            Assert.True(design.Assemble(port, crew, coupling, .01) > 0);
            Assert.Equal(design.TaughtRatio, design.BuiltRatio);
            Assert.Equal(design.LastAssemblyMaterial, openingOre - port.OreInventory, 12);
            Assert.Equal(.25 * design.LastAssemblyLabor, openingFood - port.FoodInventory, 12);
            design.Begin(3);
            Assert.False(design.HasOpeningInstallation);
            design.RecordOutput();
            Assert.Equal(0, design.OutputRatio);
            design.Begin(4);
            Assert.True(design.HasOpeningInstallation);
            design.RecordOutput();
            Assert.Equal(design.BuiltRatio, design.OutputRatio);
            Assert.Equal(1, design.OutputLearnedYear);
            Assert.Equal(2, design.OutputTaughtYear);
            Assert.Equal(3, design.OutputAssemblyYear);
        }

        [Fact]
        public void SmallGroundForagersCanBuildWhenTheirTaughtToolsCarryTheLoad()
        {
            var animal = new PlanetsDiversity(1, 100).Animals[0];
            Assert.Equal("Invertebrates", animal.Group);
            var crew = new PlanetsWorkshopCrew(animal.BodySize, animal.Manipulation,
                animal.Learning, .22, .02, true);
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            for (int tick = 0; tick < 1000; tick++)
            {
                ProduceChangingGoods(a, b, tick, crew: crew);
                Trade(a, b);
                foreach (var port in new[] { a, b })
                {
                    if (port.Level < 7) continue;
                    var design = port.Design!;
                    Assert.True(design.HasBuilders && design.Assemblies > 0);
                    Assert.True(design.TimesTrialed > 0 && design.TimesLearned > 0 &&
                        design.TimesTaught > 0 && design.TimesReproduced > 0);
                    Assert.True(design.OutputLearnedYear >= 0 && design.OutputLearnedYear < design.OutputTaughtYear);
                    Assert.True(design.OutputTaughtYear < design.OutputReproducedYear);
                    Assert.InRange(design.OutputReproducedYear, 0, design.OutputAssemblyYear);
                    Assert.True(design.OutputAssemblyYear < (tick + 1L) * 1_000_000);
                    Assert.True(design.OutputRatio > 1 && design.OutputLoad > 0);
                    Assert.True(design.OutputUnaidedForce < design.OutputLoad);
                    Assert.True(design.OutputForce >= design.OutputLoad);
                    Assert.True(design.OutputLabor > 0 && design.OutputMaterial > 0);
                    Assert.True(port.MachineOutput > 0 && port.PowerConsumed > 0);
                    return;
                }
            }
            Assert.Fail("A small-bodied crew never ran its taught machine in the provisioned ports.");
        }

        [Theory]
        [InlineData(1.5, .79, .02, false)] // Capable pupils and no working tools
        [InlineData(.08, .49, .02, false)] // The same small ground forager without its tools
        [InlineData(1.5, .79, 0, true)]    // Tools and no apprentices
        [InlineData(1.5, 0, .02, true)]    // Materials and no ability to learn a design
        [InlineData(.000001, .79, .02, true)] // A crew too small to move the part with these tools
        public void ResourcesAndTimeCannotSubstituteForMissingWorkshopCapabilities(
            double size, double learning, double apprentices, bool tools)
        {
            var crew = new PlanetsWorkshopCrew(size, .80, learning, .22, apprentices, tools);
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            int peak = 0;
            for (int tick = 0; tick < 500; tick++)
            {
                ProduceChangingGoods(a, b, tick, crew: crew);
                Trade(a, b);
                peak = Math.Max(peak, Math.Max(a.Level, b.Level));
                Assert.Equal(0, a.MachineOutput);
                Assert.Equal(0, b.ComputerOperations);
            }
            Assert.Equal(tools && learning > 0 ? 6 : 5, peak);
            if (size < .001)
            {
                var design = a.Design!;
                Assert.True(design.HandlingFailures > 0);
                Assert.True(design.LastBlockedLoad > design.LastBlockedForce);
            }
        }

        [Fact]
        public void TrainingAndMaintenanceConsumeFiniteResourcesBeforeEitherNetworkEndCanOperate()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            bool trained = false, replaced = false;
            for (int tick = 0; tick < 300; tick++)
            {
                double stored = a.Maintenance?.SpareParts ?? 0, students = a.Maintenance?.Trainees ?? 0;
                ProduceChangingGoods(a, b, tick);
                double usedA = a.PowerConsumed, usedB = b.PowerConsumed;
                Trade(a, b);
                var shop = a.Maintenance;
                if (shop == null) continue;
                Assert.InRange(shop.Graduates, 0, students);
                Assert.Equal(shop.Trainees > 0, shop.TrainingLabor > 0);
                Assert.Equal(shop.PartsMade * .55, shop.MachiningPower, 12);
                Assert.Equal(shop.MillPartsRequired - shop.PartsInstalled, shop.WornParts, 12);
                Assert.Equal(.96 * stored + shop.PartsMade - shop.PartsInstalled - shop.PartsDispatched,
                    shop.SpareParts, 12);
                trained |= shop.Graduates > 0;
                replaced |= shop.PartsInstalled > 0;
                if (a.MachineOutput > 0)
                    Assert.True(shop.PartsInstalled > 0 && shop.Specialists > 0);
                if (a.Level < 9) continue;
                var other = b.Maintenance!;
                Assert.True(trained && replaced && shop.AttemptedNetworkSupply && other.AttemptedNetworkSupply);
                Assert.True(shop.PartsDispatched > 0 && shop.PartsReceived > 0);
                Assert.Equal(shop.PartsDispatched, other.PartsReceived);
                Assert.Equal(shop.PartsReceived, other.PartsDispatched);
                Assert.Equal(shop.NetworkPartsRequired, shop.PartsReceived, 12);
                Assert.Equal(other.NetworkPartsRequired * 1.5, other.PartsReceived, 12);
                Assert.Equal(shop.NetworkPowerRequired, a.PowerConsumed - usedA, 12);
                Assert.Equal(other.NetworkPowerRequired, b.PowerConsumed - usedB, 12);
                Assert.True(shop.NetworkPower > 0 && other.NetworkPower > 0);
                double staff = shop.Specialists, spares = shop.SpareParts;
                for (int t = 0; t < 4; t++) a.Idle();
                Assert.True(shop.Specialists < staff && shop.SpareParts < spares && shop.WornParts > 0);
                Assert.True(shop.Trainees == 0 && shop.Graduates == 0 && shop.PartsInstalled == 0 && a.MachineOutput == 0);
                return;
            }
            Assert.Fail("The two test markets never operated a serviced link.");
        }

        [Fact]
        public void PreviouslyCommissionedButOfflineMillCanRebuildItsSpecialistSchoolAndBearings()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            int tick = 0;
            do
            {
                ProduceChangingGoods(a, b, tick++);
                Trade(a, b);
            } while (a.Level < 9 && tick < 300);
            Assert.Equal(9, a.Level);
            double originalStaff = a.Maintenance!.Specialists;
            for (int step = 0; step < 30; step++, tick++)
            {
                a.Idle();
                b.Idle();
            }
            Assert.True(a.Maintenance.Specialists < .001 * originalStaff);
            Assert.Equal(0, a.Maintenance.Trainees);
            Assert.True(a.Maintenance.WornParts > 0);
            bool reopenedSchool = false, graduated = false, suppliedNewParts = false;
            for (int step = 0; step < 1200; step++)
            {
                ProduceChangingGoods(a, b, tick++);
                Trade(a, b);
                reopenedSchool |= a.Maintenance.TrainingLabor > 0;
                graduated |= a.Maintenance.Graduates > 0;
                suppliedNewParts |= a.Maintenance.PartsMade > 0;
                if (a.Level < 7 || !graduated) continue;
                Assert.True(reopenedSchool && suppliedNewParts);
                Assert.True(a.Maintenance.PartsInstalled > 0 && a.MachineOutput > 0);
                return;
            }
            Assert.Fail("The provisioned ports could not recover their workshop after downtime.");
        }

        [Fact]
        public void BookedCarriersDeliverRealContactsWhenOtherCargoWouldExhaustFreight()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            var unbookedA = new PlanetsIndustry();
            var unbookedB = new PlanetsIndustry();
            var freight = typeof(PlanetsIndustry).GetField("freight", BindingFlags.NonPublic | BindingFlags.Instance)!;
            for (int tick = 0; tick < 300; tick++)
            {
                ProduceChangingGoods(a, b, tick);
                ProduceChangingGoods(unbookedA, unbookedB, tick);
                if (!PlanetsIndustry.QuoteContactFreight(a, b, out double roomA, out double roomB))
                {
                    Trade(a, b);
                    Trade(unbookedA, unbookedB);
                    continue;
                }
                // An almost-full cargo boat can cover a contact order and a small
                // signed shipment. Without a booking the ordinary cargo fills it first.
                double shippingBudget = roomA * 1.015;
                freight.SetValue(a, shippingBudget);
                freight.SetValue(unbookedA, shippingBudget);
                double spares = a.Maintenance!.SpareParts, power = a.PowerConsumed;
                Trade(unbookedA, unbookedB);
                PlanetsIndustry.Exchange(a, b, roomA, roomB);
                Assert.Equal(9, a.Finish());
                Assert.Equal(9, b.Finish());
                Assert.Equal(0, unbookedA.PacketsSent);
                Assert.Equal("freight", unbookedA.Maintenance!.NetworkShortage);
                Assert.True(a.TradeSent > 0 && a.TradeReceived > 0);
                Assert.Equal(a.TradeSent + a.TradeReceived + a.Maintenance.PartsDispatched +
                    a.Maintenance.PartsReceived + (double)freight.GetValue(a)!, shippingBudget, 12);
                Assert.Equal(a.Maintenance.PartsDispatched, b.Maintenance!.PartsReceived);
                Assert.Equal(spares - a.Maintenance.PartsDispatched, a.Maintenance.SpareParts, 12);
                Assert.Equal(a.Maintenance.NetworkPowerRequired, a.PowerConsumed - power, 12);
                Assert.Equal(b.SentPacketValue, a.LastPacketValue);
                return;
            }
            Assert.Fail("No functioning pair with a funded contact order was observed.");
        }

        [Fact]
        public void FailedBilateralSupplyLeavesBothPortsUnchargedForTheLink()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            var controlA = new PlanetsIndustry();
            var controlB = new PlanetsIndustry();
            for (int tick = 0; tick < 300; tick++)
            {
                ProduceChangingGoods(a, b, tick);
                ProduceChangingGoods(controlA, controlB, tick);
                Trade(controlA, controlB);
                if (controlA.Level < 9)
                {
                    Trade(a, b);
                    continue;
                }
                // The port can ordinarily exchange signed cargo and has an operating
                // computer, but its store of matched contacts has just been lost.
                var ma = a.Maintenance!;
                var mb = b.Maintenance!;
                typeof(PlanetsWorkshopMaintenance).GetProperty(nameof(ma.SpareParts))!.SetValue(ma, 0d);
                double bStock = mb.SpareParts, aPower = a.PowerConsumed, bPower = b.PowerConsumed;
                Trade(a, b);
                Assert.True(a.RecordedTrades > 0 && b.RecordedTrades > 0);
                Assert.Equal("spare parts", ma.NetworkShortage);
                Assert.Equal(0, ma.PartsDispatched);
                Assert.Equal(0, mb.PartsDispatched);
                Assert.Equal(bStock, mb.SpareParts);
                Assert.Equal(aPower, a.PowerConsumed);
                Assert.Equal(bPower, b.PowerConsumed);
                Assert.True(a.Level < 9 && b.Level < 9);
                return;
            }
            Assert.Fail("No working control link was available for a one-sided failure.");
        }

        [Fact]
        public void NoWorkOrUsingTheSameRegionCannotCreateTradeAndInformation()
        {
            var a = new PlanetsIndustry();
            var b = new PlanetsIndustry();
            for (int t = 0; t < 100; t++)
            {
                a.Produce(0, 1, 1, 1, 1);
                b.Produce(1, 1, 1, 1, 2);
                Trade(a, b);
                Assert.Equal(3, a.Level);
                Assert.Equal(0, a.PowerConsumed);
                Assert.Equal(0, b.PacketsReceived);
            }
            a.Produce(.1, .9, .2, 1, 2);
            b.Produce(.8, .02, 1, 1, 2);
            Trade(a, b);
            Assert.Equal(0, a.RecordedTrades);
        }
    }
}
