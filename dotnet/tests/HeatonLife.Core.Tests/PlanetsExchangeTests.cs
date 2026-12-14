using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json.Nodes;
using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public sealed class PlanetsExchangeTests
    {
        private const int Home = 743, Away = 870, Bank = 871, Species = 3000021;
        private static JsonNode Fixture => JsonNode.Parse(File.ReadAllText(Path.Combine(TestPaths.VectorRoot(),
            "planets", "settlement-exchanges", "params.json")))!;
        private static PlanetsSession Modern() => PlanetsSession.Create("earth-modern", 20005);

        private static PlanetsSession Reload(PlanetsSession session)
        {
            using var stream = new MemoryStream(); session.Save(stream); stream.Position = 0;
            return PlanetsSession.Load(stream);
        }

        [Theory]
        [InlineData("toolmaking")]
        [InlineData("farming")]
        public void LocalStudentsMustWorkAndTeachAfterTheExpeditionLeaves(string skill)
        {
            var w = Modern();
            long start = w.AgeYears;
            Assert.Contains(skill, w.TeachingSkills(Species, Home));
            Assert.True(w.PreviewExchange("send_teachers", Home, Away, Species, Species, skill).Valid);
            Assert.Empty(w.Actions);
            w.ApplyExchange("send_teachers", Home, Away, Species, Species, skill);
            Assert.False(w.PreviewExchange("send_teachers", Home, Away, Species, Species, skill).Valid);
            var watch = Assert.Single(w.World.Exchanges);
            Assert.Equal((bool)Fixture["teach"]!["already_teachable"]!, watch.RecipientCouldTeachBefore);
            Assert.Equal(-1L, watch.PracticedYear);
            w.AdvanceTo(start + 1);
            Assert.Equal(start + 1, watch.PracticedYear);
            Assert.Equal(-1L, watch.RetaughtYear);
            w.AdvanceTo(start + 24); Assert.True(watch.Active);
            w.AdvanceTo(start + 25); Assert.Equal(start + 25, watch.RetaughtYear); Assert.False(watch.Active);
            var copy = Reload(w);
            Assert.Equal(watch.Status, Assert.Single(copy.World.Exchanges).Status);
            Assert.Equal(watch.RetaughtYear, copy.World.Exchanges[0].RetaughtYear);
            Assert.Empty(w.ReplayTo(start, includeActionsAtYear: false).World.Exchanges);
        }

        [Fact]
        public void ActualOreConservedAcrossDifferentSizedStoresAndCloseStopsShipments()
        {
            var w = Modern(); long y = w.AgeYears;
            var action = w.ApplyExchange("open_trade_route", Home, Away, Species, Species, "ore");
            Assert.False(w.PreviewExchange("open_trade_route", Home, Away, Species, Species, "ore").Valid);
            var record = w.World.Exchanges[0]; Assert.Same(action, record.Action);
            Assert.Equal(0, record.Deliveries);
            var sender = w.World.FoodWeb!.Societies!.Settlements.Single(s => s.Region == Home && s.SpeciesId == Species);
            var target = w.World.FoodWeb.Societies.Settlements.Single(s => s.Region == Away && s.SpeciesId == Species);
            // The same terminals pay for power on both worlds. Isolate the cargo debit.
            var control = Modern();
            control.AdvanceTo(y + 1);
            double Original(PlanetsSettlement site) => site.Stock * control.World.FoodWeb!.Societies!.Settlements
                .Single(t => t.Region == site.Region && t.SpeciesId == site.SpeciesId).Industry.OreInventory;
            var original = Original(sender) + Original(target);
            w.AdvanceTo(y + 1); Assert.Equal(1, record.Deliveries);
            Assert.Equal(original, sender.Stock * sender.Industry.OreInventory + target.Stock * target.Industry.OreInventory, 14);
            var expected = Fixture["trade"]!;
            w.AdvanceTo(y + (int)expected["years"]!);
            Assert.Equal((int)expected["deliveries"]!, record.Deliveries);
            Assert.Equal((double)expected["sent"]!, record.Amount, 12);
            Assert.Equal((double)expected["received"]!, record.Received, 12);
            var replay = Reload(w);
            Assert.Equal(record.Deliveries, replay.World.Exchanges[0].Deliveries);
            Assert.Equal(record.Received, replay.World.Exchanges[0].Received);
            w.ApplyExchange("close_trade_route", Home, Away, Species, Species, "ore");
            Assert.False(record.Active); Assert.Equal(5, w.World.Exchanges[1].Deliveries);
            w.GiveSettlementSupplies(Species, Home, "ore", 50);
            w.AdvanceTo(y + 30); Assert.Equal(5, record.Deliveries);
            Assert.False(w.PreviewExchange("close_trade_route", Home, Away, Species, Species, "ore").Valid);
        }

        [Fact]
        public void DivertingRealWaterChangesBothShoresAndLocalFoodButPreservesThePlanetInventory()
        {
            var w = Modern(); var control = Modern(); long y = w.AgeYears;
            var before = w.ObserveSurface();
            Assert.True(w.PreviewExchange("divert_freshwater", Home, Bank, percent: 25).Valid);
            Assert.False(w.PreviewExchange("divert_freshwater", Home, Away, percent: 25).Valid);
            Assert.Empty(w.Actions);
            w.ApplyExchange("divert_freshwater", Home, Bank, percent: 25);
            var rec = w.World.Exchanges[0]; var after = w.ObserveSurface();
            var expected = Fixture["water"]!;
            Assert.Equal((double)expected["diverted"]!, rec.Amount, 12);
            Assert.Equal(before.wet[Home] - rec.Amount, rec.SourceWater, 12);
            Assert.Equal(before.wet[Bank] + rec.Amount, rec.TargetWater, 12);
            Assert.Equal(before.wet[Home] + before.wet[Bank], after.wet[Home] + after.wet[Bank], 12);
            Assert.Equal(before.water_depth_km, after.water_depth_km);
            Assert.False(w.PreviewExchange("divert_freshwater", Home, Bank, percent: 25).Valid);
            w.AdvanceTo(y + 10); control.AdvanceTo(y + 10);
            double Food(PlanetsSession p, int region) => p.InspectRegion(region).Settlements.First(s => s.SpeciesId == Species).FoodInventory;
            Assert.Equal((double)expected["source_food"]!, Food(w, Home), 12);
            Assert.Equal((double)expected["target_food"]!, Food(w, Bank), 12);
            Assert.Equal((double)expected["control_source_food"]!, Food(control, Home), 12);
            Assert.Equal((double)expected["control_target_food"]!, Food(control, Bank), 12);
            w.AdvanceTo(y + 1_000_000); control.AdvanceTo(y + 1_000_000);
            var sunlightOnly = control.World.FoodWeb!.Shore!.Plants.Population;
            Assert.True(rec.SourceStock < sunlightOnly.BiomassAt(Home));
            Assert.True(rec.TargetStock > sunlightOnly.BiomassAt(Bank));
            var copy = Reload(w); Assert.Equal(rec.Amount, copy.World.Exchanges[0].Amount, 12);
            Assert.Equal(rec.TargetStock, copy.World.Exchanges[0].TargetStock, 12);
        }

        [Theory]
        [InlineData("new_skill")]
        [InlineData("new_farm")]
        public void ACommunityWithoutTheSkillCanLearnAndQualifyToSendItsOwnTeachers(string example)
        {
            var row = Fixture[example]!;
            var w = SolarFixture.Create((int)row["seed"]!, starter: (string)row["starter"]!);
            long y = (long)row["start_year"]!;
            w.AdvanceTo(y);
            int from = (int)row["source"]!, to = (int)row["target"]!;
            int sender = (int)row["source_species"]!, receiver = (int)row["target_species"]!;
            string skill = (string)row["skill"]!;
            Assert.DoesNotContain(skill, w.TeachingSkills(receiver, to));
            w.ApplyExchange("send_teachers", from, to, sender, receiver, skill);
            var school = w.World.Exchanges[0];
            Assert.False(school.RecipientCouldTeachBefore);
            var web = w.World.FoodWeb!;
            var crop = web.HabitatAt(to) == FoodWebHabitat.Land ? web.Shore!.Plants.Population : web.Algae;
            var site = web.Societies!.Settlements.Single(s => s.Region == to && s.SpeciesId == receiver);
            double cropBefore = crop.BiomassAt(to), reserveBefore = site.Reserve, nurseryBefore = site.Nursery;
            w.AdvanceTo(y + 25);
            Assert.Equal(y + (int)row["practiced_years"]!, school.PracticedYear);
            Assert.Equal(y + (int)row["retaught_years"]!, school.RetaughtYear);
            Assert.Contains(skill, w.TeachingSkills(receiver, to));
            Assert.True(w.PreviewExchange("send_teachers", to, from, receiver, sender, skill).Valid);
            if (skill == "farming")
            {
                Assert.True(crop.BiomassAt(to) < cropBefore);
                Assert.Equal(cropBefore - crop.BiomassAt(to),
                    (site.Reserve - reserveBefore) / .40 + site.Nursery - nurseryBefore, 14);
            }
        }

        [Fact]
        public void InvalidEndpointsAndMalformedPortableActionsCannotChangeAWorld()
        {
            var w = Modern();
            Assert.Throws<InvalidOperationException>(() => w.ApplyExchange("open_trade_route", Home, Home, Species, Species, "ore"));
            Assert.Throws<InvalidOperationException>(() => w.ApplyExchange("divert_freshwater", Home, Bank, percent: 101));
            Assert.Throws<InvalidOperationException>(() => w.ApplyExchange("send_teachers", Home, Away, 99, Species, "toolmaking"));
            Assert.Empty(w.Actions);
            w.ApplyExchange("open_trade_route", Home, Away, Species, Species, "ore");
            using var stream = new MemoryStream(); w.Save(stream);
            var recipe = JsonNode.Parse(stream.ToArray())!;
            recipe["actions"]![0]!["target_region"] = Home;
            using var bad = new MemoryStream(Encoding.UTF8.GetBytes(recipe.ToJsonString()));
            Assert.Throws<InvalidDataException>(() => PlanetsSession.ReadReplayAge(bad));
        }
    }
}
