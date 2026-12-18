using System;
using System.IO;
using System.Security.Cryptography;
using System.Threading;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaNoveltyTests
    {
        private const string Id = "chan-d6475252fc81b1c0";

        private static LeniaSearch Run(int size = 1, bool edit = false)
        {
            var world = LeniaCatalog.Get(Id).CreateWorld(64, 64);
            var start = world.State.ToArray();
            Array.Copy(start, 0, start, 1, start.Length - 1);
            if (edit) start[Array.FindIndex(start, v => v > .5)] -= .01;
            world.SetState(start, 0);
            return new LeniaSearch(new LeniaSearchRecipe(world, new LeniaSearchOptions(),
                size: size, horizon: 8, warmup: 0)).Run();
        }

        [Fact]
        public void NearestStartsAndScoresAreIndependent()
        {
            var s = Run();
            var first = s.Results[0];
            var match = Assert.Single(LeniaNovelty.Find(first, s));
            Assert.Equal(Id, match.Id);
            Assert.True(match.Exact && match.Near);
            Assert.Null(LeniaNovelty.NearTie(first, s));
            var edited = Run(edit: true).Results[0];
            var pair = LeniaNovelty.Find(edited, s);
            Assert.Equal(2, pair.Count);
            Assert.Equal(Id, pair[0].Id);
            Assert.Equal("candidate-0", pair[1].Id);
            Assert.All(pair, m => Assert.True(!m.Exact && m.Near && m.Distance > 0));
            Assert.Throws<ArgumentException>(() => LeniaNovelty.NearTie(edited, s));
            Assert.Throws<OperationCanceledException>(() => LeniaNovelty.Find(first, s, new CancellationToken(true)));
            var grid = Run(3);
            Assert.Same(grid.Results[5], LeniaNovelty.NearTie(grid.Results[3], grid));
        }

        [Theory]
        [InlineData(0, 2)]
        [InlineData(1, -1)]
        [InlineData(2, 0)]
        [InlineData(3, 33)]
        [InlineData(4, 2)]
        [InlineData(7, 1001)]
        public void RejectRehashedBadOptions(int field, int value)
        {
            var bytes = LeniaSearchFile.Write(Run());
            int offset = 16 + BitConverter.ToInt32(bytes, 12);
            offset += 4 + BitConverter.ToInt32(bytes, offset) + 8;
            BitConverter.GetBytes(value).CopyTo(bytes, offset + 4 * field);
            SHA256.HashData(bytes.AsSpan(0, bytes.Length - 32), bytes.AsSpan(bytes.Length - 32));
            Assert.Throws<InvalidDataException>(() => LeniaSearchFile.Read(bytes));
        }
    }
}
