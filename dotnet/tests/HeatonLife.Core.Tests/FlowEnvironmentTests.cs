using System;
using System.IO;
using System.Linq;
using System.Threading;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class FlowEnvironmentTests
    {
        [Fact]
        public void FlowDefaultOptionsRecoverEveryLegacyCell()
        {
            var old = new FlowLenia(32, 33, radius: 6);
            var world = new FlowLenia(old.Width, old.Height, old.Rule, old.Theta, old.State, new FlowTransport());
            double before = world.Mass;
            world.Step(20);
            old.Step(20);
            Assert.True(old.State.SequenceEqual(world.State));
            Assert.InRange(Math.Abs(world.Mass / before - 1), 0, 1e-9);
            Assert.Equal(0, Allocations.Least(() => world.Step()));
        }

        [Theory]
        [InlineData(0.25)]
        [InlineData(0.5)]
        [InlineData(0.65)]
        [InlineData(1.0)]
        public void FlowSeamAndFootprintAreConservative(double half)
        {
            const int side = 32;
            var rule = LeniaRule.FromDt(5, 0.2, 0.03, 0.5);
            var start = new double[side * side];
            start[0] = 1;
            var world = new FlowLenia(side, side, rule, 2, start, new FlowTransport(halfWidth: half));
            world.Step();
            double center = Math.Min(1, 1 / (2 * half));
            Assert.Equal(center * center, world.State[0], 12);
            Assert.Equal(center * (1 - center) / 2, world.State[side - 1], 12);
            world.Step(19);
            Assert.True(world.State.ToArray().All(x => x >= 0));
            Assert.InRange(Math.Abs(world.Mass - 1), 0, 1e-9);
            Array.Fill(start, 0.5);
            world.SetState(start);
            world.Step();
            Assert.All(world.State.ToArray(), value => Assert.Equal(0.5, value, 12));
        }

        [Fact]
        public void FlowWallReturnsEvenAFastParcelToItsSource()
        {
            const int side = 32;
            var rule = LeniaRule.FromDt(5, 0.2, 0.03, 2);
            var start = new double[side * side];
            start[0] = start[side - 1] = 3;
            var world = new FlowLenia(side, side, rule, 1, start, new FlowTransport(cap: 4));
            world.SetWall(1, 0);
            world.Step();
            Assert.Equal(3, world.State[0]);
            Assert.Equal(0, world.State[3]);
            Assert.Equal(6, world.Mass);
            world.Reset();
            world.Step();
            Assert.Equal(3, world.State[3]);
        }

        [Fact]
        public void FlowMixingVacuumAndEventOrderIncludeEveryPlane()
        {
            var world = FlowLenia.Example();
            world.PlacePopulation(0, 0, 1, new double[] { 1, 0 });
            world.PlacePopulation(0, 0, 3, new double[] { 0, 1 });
            Assert.Equal(0.25, world.Parameters[0]);
            world.SetWall(0, 0);
            Assert.Equal(4, world.Removed);
            Assert.Equal(0, world.Parameters[0]);
            Assert.Throws<ArgumentException>(() => world.SetResource(0, 0, 1));
            Assert.Throws<ArgumentException>(() => world.PlacePopulation(4, 5, 1, new[] { 1.0 }));
            world.Schedule(new FlowEvent(1, "noise", 0, 0, 0.001, 17));
            world.Schedule(new FlowEvent(0, "inject", 2, 2, 1));
            world.Schedule(new FlowEvent(0, "drain", 2, 2, 3));
            world.SetResource(4, 5, 0.25);
            double before = world.Mass;
            world.SetStart();
            var bytes = LeniaExperiment.Write(world);
            var output = new LeniaDiagnostics(64, 64, flow: true, interaction: 1);
            world.Preview(output);
            Assert.Equal(bytes, LeniaExperiment.Write(world));
            Assert.Equal(before, output.Transported.Sum(), 10);
            Assert.Equal(before + 0.25, output.Next.Sum(), 10);
            world.StepObserved(output);
            Assert.Equal(5, world.Removed);
            Assert.Equal(0, world.State[130]);
            Assert.Equal(0, world.Parameters[130]);
            Assert.Equal(1, world.Parameters[324]);
            world.Step(2);
            Assert.Equal(before + world.Injected - world.Removed, world.Mass, 9);
            var expected = LeniaExperiment.Write(world);
            world.Reset();
            Assert.Equal(bytes, LeniaExperiment.Write(world));
            world.Step(3);
            Assert.Equal(expected, LeniaExperiment.Write(world));
            world.Preview(output);
            Assert.Equal(0, Allocations.Least(() => world.Preview(output)));
        }

        [Fact]
        public void FlowRestoreResetsEveryMapAndRejectsDamagedOrOversizedFields()
        {
            var world = FlowLenia.Example();
            world.SetWall(31, 31);
            world.SetResource(5, 4, -0.3);
            world.Schedule(new FlowEvent(1, "noise", 0, 0, 0.001, uint.MaxValue));
            world.SetStart();
            world.Step();
            world.ClearWalls();
            world.SetResource(5, 4, 1.2);
            var bytes = LeniaExperiment.Write(world);
            var restored = FlowLenia.Example();
            restored.RestoreFrom((FlowLenia)LeniaExperiment.Read(bytes).World);
            Assert.Equal(bytes, LeniaExperiment.Write(restored));
            world.Step(4);
            restored.Step(4);
            Assert.Equal(LeniaExperiment.Write(world), LeniaExperiment.Write(restored));
            restored.Reset();
            Assert.Equal(1, restored.Walls[31 * 64 + 31]);
            Assert.Equal(-0.3, restored.Resources[4 * 64 + 5]);
            Assert.Throws<InvalidDataException>(() => LeniaExperiment.Read(bytes, 4096, 1));
            bytes[^3] ^= 1;
            Assert.Throws<InvalidDataException>(() => LeniaExperiment.Read(bytes));
            var invalid = restored.CopyEnvironment();
            invalid[0] = 1;
            Assert.Throws<ArgumentException>(() => restored.RestoreEnvironment(invalid));
            Assert.Equal(0, restored.Parameters[0]);
        }

        [Fact]
        public void RawDensityMaintainsLocalFieldsAndValidatesBeforeMutation()
        {
            var world = FlowLenia.Example(32, 32);
            world.SetWall(1, 0);
            world.SetStart();
            var original = LeniaExperiment.Write(world);
            var raw = new double[32 * 32];
            raw[1] = 1;
            Assert.Throws<ArgumentException>(() => world.SetStart(raw, 5));
            Assert.Throws<ArgumentException>(() => world.SetState(raw, 6, keepStart: true));
            raw[1] = double.NaN;
            Assert.Throws<ArgumentOutOfRangeException>(() => world.SetState(raw));
            Assert.Equal(original, LeniaExperiment.Write(world));

            raw[1] = 0;
            raw[0] = 1;
            int disk = 16 * 32 + 10;
            world.SetStart(raw, 8);
            Assert.Equal(0.1, world.Parameters[1024 + disk]);
            world.Reset();
            Assert.Equal(8, world.Generation);
            Assert.Equal(1, world.Parameters[0]);
            Assert.Equal(0, world.Parameters[disk]);
            raw[0] = 0;
            raw[disk] = 1;
            world.SetState(raw, 10, keepStart: true);
            Assert.Equal(0, world.Parameters[0]);
            Assert.Equal(1, world.Parameters[disk]);
            world.Reset();
            Assert.Equal(1, world.Parameters[0]);
            world.SetState(raw);
            Assert.Equal(0, world.Parameters[0]);
            Assert.Equal(1, world.Parameters[disk]);
        }

        [Fact]
        public void TimelineCanReplaceAnOldObstacleWithLiveMass()
        {
            var source = FlowLenia.Example(32, 32);
            source.SetWall(0, 0);
            source.SetStart();
            source.ClearWalls();
            source.PlacePopulation(0, 0, 2, new[] { 0.1, 0.9 });
            var destination = FlowLenia.Example(32, 32);
            destination.SetWall(0, 0);
            var bytes = LeniaExperiment.Write(source);
            destination.RestoreFrom((FlowLenia)LeniaExperiment.Read(bytes).World);
            Assert.Equal(bytes, LeniaExperiment.Write(destination));
            Assert.Equal(2, destination.State[0]);
            destination.Reset();
            Assert.Equal(1, destination.Walls[0]);
            Assert.Equal(0, destination.State[0]);
        }

        [Fact]
        public void SeededResetMatchesNewOccupancyAndKeepsResetWalls()
        {
            const int n = 64 * 64;
            var rule = LeniaRule.FromDt(2, 0.3, 0.08, 2);
            var world = new FlowLenia(64, 64, rule, 2, new double[n], new FlowTransport(mixing: "average"));
            world.SeedBlobs(1, 0);
            var aux = world.CopyEnvironment(start: true);
            int empty = Array.IndexOf(world.CopyStart(), 0d);
            Assert.True(empty >= 0);
            aux[n + empty] = 1;
            world.RestoreEnvironment(aux, start: true);
            world.Step();
            world.Reset(42);
            for (int i = 0; i < n; i++)
                Assert.Equal(world.State[i] > 0 ? 1 : 0, world.Parameters[i]);
            Assert.Equal(1, world.Walls[empty]);
            Assert.Equal(0, world.State[empty]);
            var saved = LeniaExperiment.Write(world);
            world.Reset();
            Assert.Equal(saved, LeniaExperiment.Write(world));
            Assert.Equal(saved, LeniaExperiment.Write(LeniaExperiment.Read(saved).World));
            Assert.Throws<ArgumentOutOfRangeException>(() => world.SeedSoup(double.NaN, 1));
        }

        [Fact]
        public void DensityPaintKeepsSmallPositiveValuesAndRejectsOccupiedWalls()
        {
            var world = FlowLenia.Example(32, 32);
            world.SetWall(0, 0);
            Assert.Throws<ArgumentException>(() => world.SetCell(0, 0, 1));
            world.SetCell(0, 0, 0);
            world.SetCell(10, 16, 1e-18);
            Assert.Equal(1e-18, world.State[16 * 32 + 10]);
            Assert.Equal(1, world.Parameters[16 * 32 + 10]);
            Assert.Equal(0.6, world.Removed);
            world.SetCell(10, 16, 0);
            Assert.Equal(0, world.Parameters[16 * 32 + 10]);
        }

        [Fact]
        public void TimelineRestoresLiveFieldsWithoutChangingTheResetPoint()
        {
            var source = FlowLenia.Example(32, 32);
            source.Schedule(new FlowEvent(4, "noise", 0, 0, 0.001, 42));
            source.PlacePopulation(0, 0, 2, new[] { 0.1, 0.9 });
            source.Step();
            var destination = FlowLenia.Example(32, 32);
            destination.Reset(7);
            destination.Step(2);
            destination.SetResource(4, 6, -0.25);
            destination.SetWall(0, 0);
            destination.SetStart();
            var density = destination.CopyStart();
            var maps = destination.CopyEnvironment();
            destination.RestoreFrom(source, keepStart: true);
            Assert.True(source.State.SequenceEqual(destination.State));
            Assert.Equal(source.CopyEnvironment(), destination.CopyEnvironment());
            Assert.Equal(source.Events[0], destination.Events[0]);
            Assert.Equal(1, destination.Generation);
            destination.Reset();
            Assert.Equal(7u, destination.Seed);
            Assert.Equal(2, destination.Generation);
            Assert.True(destination.State.SequenceEqual(density));
            Assert.Equal(maps, destination.CopyEnvironment());
        }

        [Fact]
        public void FlowComparisonRetainsLocalParametersAndEvents()
        {
            var source = FlowLenia.Example();
            source.Schedule(new FlowEvent(0, "noise", 0, 0, 0.001, 17));
            var comparison = new LeniaComparison(source, source.Rule, theta: 1.0);
            var saved = LeniaExperiment.Write(comparison.A);
            comparison.Step(4);
            var result = LeniaExperiment.Write(comparison.B);
            comparison.Reset();
            Assert.Equal(saved, LeniaExperiment.Write(comparison.A));
            comparison.Step(4);
            Assert.Equal(result, LeniaExperiment.Write(comparison.B));
        }

        [Theory]
        [InlineData("progress")]
        [InlineData("robustness")]
        [InlineData("recovery")]
        public void FlowSearchReservesTwoLayoutsForTheWinner(string objective)
        {
            var source = FlowLenia.Example(32, 32);
            source.Schedule(new FlowEvent(2, "noise", 0, 0, 0.001, 23));
            var saved = LeniaExperiment.Write(source);
            var result = FlowScenario.Search(source, 4, 31, 16, objective);
            double Value(string layout)
            {
                var score = FlowScenario.Run(result.World, 4, 31, 16, layout);
                Assert.InRange(Math.Abs(score.Residual), 0, 1e-9);
                return objective == "progress" ? score.Progress :
                    objective == "recovery" ? score.Recovery : score.Robustness;
            }
            Assert.Equal((Value("open") + Value("upper")) / 2, result.Training);
            Assert.Equal((Value("lower") + Value("center")) / 2, result.HeldOut);
            Assert.Equal(saved, LeniaExperiment.Write(source));
            Assert.Throws<OperationCanceledException>(() =>
                FlowScenario.Search(source, 4, 31, 16, objective, new CancellationToken(true)));
            var captured = Assert.IsType<FlowLenia>(new LeniaSearchRecipe(source).CreateWorld());
            Assert.True(captured.MatchesStart && captured.SameEnvironment(source));
            Assert.Equal(saved, LeniaExperiment.Write(captured));
        }
    }
}
