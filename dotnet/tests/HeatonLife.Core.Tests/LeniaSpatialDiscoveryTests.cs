using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using HeatonLife.Lenia.IO;
using Xunit;

namespace HeatonLife.Tests
{
    public class LeniaSpatialDiscoveryTests
    {
        [Fact]
        public void FlowIdentityIncludesPositionAgainstTheMap()
        {
            var w = LeniaCourse.Create(LeniaCourse.Published, 3);
            var cells = new double[w.State.Length];
            cells[8 * w.Width + 8] = 1;
            w.SetState(cells, 0);
            LeniaSearch Search() => new LeniaSearch(new LeniaSearchRecipe(w, size: 1,
                horizon: 1, warmup: 0, interval: 1, validationSeeds: Array.Empty<uint>())).Run();
            var first = Search();
            var copy = LeniaSearchFile.Read(LeniaSearchFile.Write(first));
            Assert.True(Assert.Single(LeniaNovelty.Find(first.Results[0], copy)).Exact);
            Array.Copy(cells, 0, cells, 1, cells.Length - 1);
            w.SetState(cells, 0);
            var moved = Search();
            Assert.False(Assert.Single(LeniaNovelty.Find(moved.Results[0], first)).Near);
        }

        [Fact]
        public void VolumeCaptureResetsToCurrentClockAndGuardsFlagsAndMemory()
        {
            var w = LeniaVolumeCatalog.Get("chan3d-003").CreateWorld(32, 32, 32);
            var recipe = new LeniaSearchRecipe(w, size: 1, horizon: 2, warmup: 0, interval: 1);
            w.Step(2);
            var search = new LeniaSearch(recipe).Run();
            var result = search.Results[0];
            var nearest = Assert.Single(LeniaNovelty.Find(result, search));
            Assert.True(nearest.Exact);
            Assert.Equal(w.SourceId, nearest.Id);
            Assert.True(result.CreateControlVolume().State.SequenceEqual(result.CreateVolume().State));
            Assert.Throws<InvalidOperationException>(() => result.CreateWorld());
            var live = new LeniaSearchRecipe(w, size: 1, horizon: 2, warmup: 0, interval: 1);
            Assert.Equal(2, live.CreateVolume().StartGeneration);
            Assert.True(live.CreateVolume().CopyStart().AsSpan().SequenceEqual(w.State));
            Assert.Equal(1, live.WorkerLimit(4, live.WorkerBytes));
            var raw = LeniaSearchFile.Write(search);
            Assert.Equal("HSEARCH4", System.Text.Encoding.ASCII.GetString(raw, 0, 8));
            Assert.Throws<InvalidDataException>(() => LeniaSearchFile.Read(raw, recipe.WorkerBytes - 1));
            Assert.True(LeniaSearchFile.Read(raw, recipe.WorkerBytes).Complete);
            int position = 16 + BitConverter.ToInt32(raw, 12);
            position += 4 + BitConverter.ToInt32(raw, position);
            foreach (int offset in new[] { 7, position, position + 1 })
            {
                var edited = (byte[])raw.Clone();
                edited[offset] = offset == 7 ? (byte)'3' : (byte)2;
                SHA256.HashData(edited.AsSpan(0, edited.Length - 32), edited.AsSpan(edited.Length - 32));
                Assert.Throws<InvalidDataException>(() => LeniaSearchFile.Read(edited));
            }
        }
    }
}
