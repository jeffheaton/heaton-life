using System;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    /// <summary>Extended searches and archived replay (spec/lenia-flow-search.md).</summary>
    public class LeniaFlowSearchTests
    {
        [Theory]
        [InlineData("single")]
        [InlineData("coupled")]
        [InlineData("embedded")]
        [InlineData("boundary")]
        public void CenterTrialReplaysPlantecFields(string name)
        {
            using var archive = ZipFile.OpenRead(Path.Combine(TestPaths.VectorRoot(),
                "lenia-flow-environments", "plantec-fields.zip"));
            byte[] Read(string file)
            {
                var entry = archive.GetEntry(file) ?? throw new InvalidDataException(file);
                using var reader = new BinaryReader(entry.Open());
                return reader.ReadBytes(checked((int)entry.Length));
            }

            double Error(string file, ReadOnlySpan<double> values)
            {
                var expected = StateCodec.BytesToDoubles(Read(file));
                Assert.True(expected.Length == values.Length);
                double error = 0;
                for (int i = 0; i < values.Length; i++)
                    error = Math.Max(error, Math.Abs(values[i] - expected[i]));
                return error;
            }

            var source = (FlowLenia)LeniaExperiment.Read(Read(name + ".hlenia")).World;
            var recipe = new LeniaSearchRecipe(source, size: 1, horizon: 10, warmup: 0, interval: 1,
                channel: source.Channels - 1, interaction: source.Rule.Interactions.Count - 1);
            var search = LeniaSearchFile.Read(LeniaSearchFile.Write(new LeniaSearch(recipe).Run()));
            var candidate = search.Results[0];
            var world = (FlowLenia)candidate.CreateWorld();
            Assert.True(search.Recipe.IsExtendedFlow && world.MatchesStart && source.SameEnvironment(world));
            Assert.True(world.Rule.Matches(source.Rule));
            foreach (int g in new[] { 0, 1, 5, 10 })
            {
                world.Step(g - world.Generation);
                double density = Error($"{name}-{g}.f64", world.State);
                double parameters = name == "embedded" ? Error($"{name}-{g}-p.f64", world.Parameters) : 0;
                Assert.True(Math.Max(density, parameters) <= (g == 0 ? 0 : 1e-6));
                Console.WriteLine(FormattableString.Invariant($"FLOWSEARCH {name} {g} {density:R} {parameters:R}"));
            }
            var plane = world.Plane(recipe.Channel).ToArray();
            Assert.True(Math.Abs(candidate.Primary.FinalMass - plane.Sum()) <= 1e-6);
            Assert.True(candidate.Primary.FinalArea == plane.Count(x => x > 0.05));
            world.Reset();
            Assert.True(world.MatchesStart && world.SameEnvironment(source));
        }

        [Theory]
        [InlineData("map_elites", LeniaSearchMethod.MapElites)]
        [InlineData("cma_me", LeniaSearchMethod.CmaMe)]
        public void ExtendedCheckpointResumesAllTrials(string name, LeniaSearchMethod method)
        {
            var source = FlowLenia.Example(32, 32);
            source.SetWall(10, 16);
            source.SetResource(19, 14, -0.007);
            source.SetResource(10, 15, 0.013);
            source.Schedule(new FlowEvent(2, "inject", 16, 11, 0.25));
            source.Schedule(new FlowEvent(2, "drain", 16, 11, 0.15));
            source.Schedule(new FlowEvent(3, "noise", 0, 0, 0.00001, 731));
            var options = new LeniaSearchOptions(method, LeniaDescriptor.Mass, LeniaDescriptor.Area, 4, true, 3, 2, 1);
            var recipe = new LeniaSearchRecipe(source, options, interaction: 1, size: 3, horizon: 8, warmup: 0,
                interval: 2, batchSize: 3, rounds: 3, mutateCells: true);
            var saved = LeniaExperiment.Write(source.Fork());
            source.ClearWalls();
            source.ClearEvents();
            var search = new LeniaSearch(recipe);
            while (search.NextId < 12) search.Advance(2);
            var data = LeniaSearchFile.Write(search);
            Assert.True(System.Text.Encoding.ASCII.GetString(data, 0, 8) == "HSEARCH4");
            var other = LeniaSearchFile.Read(data).Run(3);
            var control = (FlowLenia)other.Recipe.CreateWorld();
            Assert.True(LeniaExperiment.Write(control).SequenceEqual(saved));
            Assert.True(LeniaSearchFile.Write(search.Run()).SequenceEqual(LeniaSearchFile.Write(other)));
            var path = Path.Combine(TestPaths.VectorRoot(), "lenia-flow-search", "search.csv");
            var rows = File.ReadAllLines(path).Where(s => s.StartsWith(name + ",", StringComparison.Ordinal)).ToArray();
            Assert.True(rows.Length == 18 && rows.Length == other.NextId);
            var elite = other.Elites.Select(x => x.Id).ToArray();
            foreach (var result in other.Results)
            {
                var row = rows[result.Id].Split(',');
                var c = result.Candidate;
                double Number(int i) => double.Parse(row[i], CultureInfo.InvariantCulture);
                Assert.True(Number(1) == result.Id && Number(2) == c.ParentId && Number(3) == c.EditIndex);
                Assert.True(Math.Abs(Number(4) - c.EditValue) < 1e-12 && Math.Abs(Number(5) - c.Target.Mu) < 1e-12);
                Assert.True(Math.Abs(Number(6) - c.Target.Sigma) < 1e-12 && Math.Abs(Number(7) - result.MeanArea) < 1e-6);
                Assert.True(Math.Abs(Number(8) - result.Speed) < 1e-6 && Math.Abs(Number(9) - result.Primary.FinalMass) < 1e-6);
                Assert.True(Number(10) == result.Primary.FinalArea && Number(11) == result.Primary.FinalBodies);
                Assert.True(Math.Abs(Number(12) - result.Score) < 1e-6 && Number(13) == other.BinFor(result));
                Assert.True((Number(14) == 1) == elite.Contains(result.Id) && (Number(15) == 1) == (result == other.Best));
                for (int i = 0; i < 2; i++)
                {
                    var world = (FlowLenia)(i == 0 ? result.CreateWorld() : c.CreateValidationWorld(17));
                    Assert.True(world.MatchesStart && control.SameEnvironment(world));
                    double initial = world.Mass - world.Injected + world.Removed;
                    world.Step(8);
                    Assert.True(Math.Abs(world.Mass - world.Injected + world.Removed - initial) < 1e-9);
                    Assert.True(Math.Abs(world.Mass - result.Runs[i].FinalMass) < 1e-6);
                }
            }
            var last = other.Results[17];
            var pair = last.Compare();
            var original = LeniaExperiment.Write(pair.B);
            pair.Step(4);
            ((FlowLenia)pair.B).ClearEvents();
            pair.Reset();
            Assert.True(LeniaExperiment.Write(pair.B).SequenceEqual(original));
            Assert.True(LeniaExperiment.Write(last.Nearby().CreateWorld()).SequenceEqual(original));
            var evidence = LeniaValidation.Validate(last, new[] { 4, 8 });
            Assert.True(evidence.Trials.Count == 14 && evidence.Trials[10].Seed == 732);
            Assert.Throws<ArgumentException>(() => LeniaValidation.Validate(last, new[] { 4 }, new uint[] { 731 }));
            Console.WriteLine($"FLOWOPT {name} {other.NextId} {other.Elites.Count} {other.Best!.Id}");
        }

        [Fact]
        public void SparseEditsAvoidWallsAndUseTheCapturedClock()
        {
            var rule = LeniaRule.FromDt(3, 0.2, 0.04, 0.1);
            var world = new FlowLenia(12, 12, rule, 2, new double[144],
                new FlowTransport(boundary: "wall", mixing: "average"), startGeneration: 3);
            world.Schedule(new FlowEvent(3, "inject", 0, 0, 1));
            world.Step();
            for (int i = 0; i < 144; i++) world.SetWall(i % 12, i / 12);
            world.SetWall(3, 8, false);
            world.Schedule(new FlowEvent(4, "inject", 3, 8, 1));
            var recipe = new LeniaSearchRecipe(world, size: 1, horizon: 2, warmup: 0, interval: 1,
                rounds: 1, batchSize: 4, mutateCells: true);
            var search = LeniaSearchFile.Read(LeniaSearchFile.Write(new LeniaSearch(recipe).Run()));
            foreach (var r in search.Results.Skip(1))
            {
                var copy = (FlowLenia)r.CreateWorld();
                Assert.True(copy.MatchesStart && copy.Generation == 4 && copy.Injected == 1 && copy.Removed == 1);
                Assert.True(r.Candidate.EditIndex == 99 && copy.Parameters[99] == (copy.Mass > 0 ? 1 : 0));
                copy.Step(2);
                Assert.True(copy.Injected == 2 && Math.Abs(copy.Mass - r.Primary.FinalMass) < 1e-6);
            }
            world.SetWall(3, 8);
            Assert.True(new LeniaSearch(new LeniaSearchRecipe(world, size: 1, horizon: 1, warmup: 0, interval: 1,
                rounds: 1, mutateCells: true)).Run().Results.All(x => x.Primary.FinalMass == 0));
        }
    }
}
