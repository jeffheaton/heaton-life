using System;
using System.Buffers.Binary;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaSearchFileTests
    {
        [Theory]
        [InlineData("classic")]
        [InlineData("asymptotic")]
        [InlineData("flow")]
        public void EveryBoundaryRestoresTheSameSearch(string family)
        {
            LeniaBase world = family switch
            {
                "classic" => new ClassicLenia(32, 32, radius: 5),
                "flow" => new FlowLenia(32, 32, radius: 5),
                _ => new AsymptoticLenia(32, 32, radius: 5)
            };
            world.Step(5);
            world.SetCell(3, 2, family == "flow" ? 2.5 : 0.625);
            var recipe = new LeniaSearchRecipe(world, 3, 8, 2, 2, LeniaObjective.Oscillator,
                3, 4, uint.MaxValue, true, validationSeeds: new uint[] { 17, uint.MaxValue });
            var uninterrupted = new LeniaSearch(recipe);
            uninterrupted.Run(1);
            var resumed = LeniaSearchFile.Read(LeniaSearchFile.Write(new LeniaSearch(recipe)));
            Assert.Empty(resumed.Results);
            while (!resumed.Complete)
            {
                Assert.True(resumed.Advance(3));
                var bytes = LeniaSearchFile.Write(resumed);
                var copy = LeniaSearchFile.Read(bytes, out string version);
                Assert.Contains(HeatonLifeVersion.Version, version);
                Assert.Equal(resumed.NextId, copy.NextId);
                Assert.Equal(resumed.Best?.Id, copy.Best?.Id);
                Assert.Equal(resumed.Elites.Select(r => r.Id), copy.Elites.Select(r => r.Id));
                Assert.Equal(bytes, LeniaSearchFile.Write(copy));
                resumed = copy;
            }
            Assert.Equal(LeniaSearchFile.Write(uninterrupted), LeniaSearchFile.Write(resumed));
            Assert.True(world.State.SequenceEqual(resumed.Recipe.Initial));
            Assert.Equal(5, resumed.Recipe.Generation);
            foreach (var result in resumed.Results)
            {
                var candidate = result.CreateWorld();
                var saved = LeniaExperiment.Read(LeniaExperiment.Write(candidate)).World;
                saved.Step();
                saved.Reset();
                Assert.True(saved.Rule.Matches(result.Rule));
                Assert.True(saved.State.SequenceEqual(candidate.State));
                Assert.Equal(5, saved.Generation);
            }
        }

        [Fact]
        public void CatalogIdentityAndEditedStartSurviveResume()
        {
            var record = LeniaCatalog.Get("chan-5eee3cb8e158551d");
            var world = record.CreateWorld();
            world.Step(2);
            world.SetCell(0, 0, 0.312345);
            var search = new LeniaSearch(new LeniaSearchRecipe(world, 1, 2, 0, 1, validationSeeds: Array.Empty<uint>()));
            search.Run();
            var result = Assert.Single(LeniaSearchFile.Read(LeniaSearchFile.Write(search)).Results);
            var copy = Assert.IsType<ClassicLenia>(result.CreateWorld());
            Assert.Equal(record.Id, copy.Source?.Id);
            Assert.Equal(2, copy.StartGeneration);
            Assert.Equal(0.312345, copy.State[0]);
            Assert.True(copy.State.SequenceEqual(world.State));
            Assert.Single(result.Runs);
        }

        [Fact]
        public void CheckpointRequiresConsistentScoreEligibilityAndPeriodEvidence()
        {
            static byte[] Checkpoint(double peak)
            {
                var world = new ClassicLenia(16, 16, LeniaRule.FromDt(4, 0.15, 0.017, 0.01), new double[256]);
                world.SetCell(0, 0, peak);
                var recipe = new LeniaSearchRecipe(world, 1, 8, 0, 1, validationSeeds: Array.Empty<uint>());
                return LeniaSearchFile.Write(new LeniaSearch(recipe).Run());
            }

            static byte[] Edited(byte[] original, int offset, params double[] values)
            {
                var bytes = (byte[])original.Clone();
                int start = bytes.Length - 32 - 108 + offset;
                for (int i = 0; i < values.Length; i++)
                    BinaryPrimitives.WriteDoubleLittleEndian(bytes.AsSpan(start + i * 8), values[i]);
                SHA256.HashData(bytes.AsSpan(0, bytes.Length - 32), bytes.AsSpan(bytes.Length - 32));
                return bytes;
            }

            byte[] empty = Checkpoint(0);
            Assert.Throws<InvalidDataException>(() => LeniaSearchFile.Read(Edited(empty, 100, 9e-10)));
            Assert.Throws<InvalidDataException>(() => LeniaSearchFile.Read(Edited(empty, 56, 1, 0.02)));

            byte[] raw = Checkpoint(0.6);
            double score = LeniaSearchFile.Read(raw).Results[0].Score;
            Assert.True(score > 0);
            Assert.True(LeniaSearchFile.Read(Edited(raw, 100, score + 9e-10)).Complete);
            // Lag one, nonintegral lag, too few samples for three cycles, low confidence.
            foreach (var (confidence, period) in new[] { (1.0, 0.01), (1.0, 0.025), (1.0, 0.04), (0.8, 0.02) })
                Assert.Throws<InvalidDataException>(() => LeniaSearchFile.Read(Edited(raw, 56, confidence, period)));
        }

        [Fact]
        public void MalformedOrInconsistentArchivesNeverResume()
        {
            var world = new ClassicLenia(32, 32, radius: 5);
            var s = new LeniaSearch(new LeniaSearchRecipe(world, 3, 2, 0, 1, batchSize: 2));
            s.Advance();
            var original = LeniaSearchFile.Write(s);
            void Reject(Action<byte[]> edit, bool checksum = true)
            {
                var bytes = (byte[])original.Clone();
                edit(bytes);
                if (checksum) SHA256.HashData(bytes.AsSpan(0, bytes.Length - 32), bytes.AsSpan(bytes.Length - 32));
                Assert.Throws<InvalidDataException>(() => LeniaSearchFile.Read(bytes));
            }
            Assert.Throws<InvalidDataException>(() => LeniaSearchFile.Read(original[..^1]));
            Assert.Throws<InvalidDataException>(() => LeniaSearchFile.Read(original.Concat(new byte[1]).ToArray()));
            Reject(b => b[0]++, false);
            Reject(b => b[8]++);
            Reject(b => b[12] = 255);
            Reject(b => b[^1] ^= 1, false);
            Reject(b => b[^41] = 2); // invalid replication flag
            Reject(b => BinaryPrimitives.WriteDoubleLittleEndian(b.AsSpan(b.Length - 40), double.NaN));
            Reject(b => BinaryPrimitives.WriteDoubleLittleEndian(b.AsSpan(b.Length - 40), 0.1234567));
            int last = original.Length - 32 - (52 + 8 + 2 * 108);
            Reject(b => b[last]++); // wrong candidate
            Reject(b => b[last + 4]++); // wrong parent
            Reject(b => b[last + 24]++); // changed mu
            Reject(b => b[last + 48]++); // changed ring count
            Reject(b => b[last - 276 - 4]--); // incomplete batch
        }
    }
}
