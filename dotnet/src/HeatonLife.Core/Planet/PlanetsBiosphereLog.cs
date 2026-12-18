using System;
using System.Collections;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    /// <summary>Exact chart bounds for a contiguous run of biosphere readings (spec/planets.md).
    /// Indices are absolute positions in the supplied history. Equal values retain the first date.</summary>
    public readonly partial struct PlanetsBiosphereRange
    {
        public long FirstYear { get; }
        public long LastYear { get; }
        public int LastIndex { get; }
        public int FewestSpecies { get; }
        public int MostSpecies { get; }
        public int LeastMicrobialCarbon { get; }
        public int MostMicrobialCarbon { get; }
        public int SmallestPopulation { get; }
        public int LargestPopulation { get; }

        internal PlanetsBiosphereRange(PlanetsBiosphereSample[] samples, int start)
        {
            FirstYear = samples[0].Year;
            LastYear = samples[samples.Length - 1].Year;
            LastIndex = start + samples.Length - 1;
            int fewest = 0, most = 0, leastCarbon = 0, mostCarbon = 0, smallest = 0, largest = 0;
            for (int i = 1; i < samples.Length; i++)
            {
                ref readonly var point = ref samples[i];
                if (point.LivingSpecies < samples[fewest].LivingSpecies) fewest = i;
                if (point.LivingSpecies > samples[most].LivingSpecies) most = i;
                if (point.MicrobialCarbonMetricTons < samples[leastCarbon].MicrobialCarbonMetricTons) leastCarbon = i;
                if (point.MicrobialCarbonMetricTons > samples[mostCarbon].MicrobialCarbonMetricTons) mostCarbon = i;
                // The chart projects population onto a double axis. Preserve ties above 2^53.
                if ((double)point.IntelligentPopulation < samples[smallest].IntelligentPopulation) smallest = i;
                if ((double)point.IntelligentPopulation > samples[largest].IntelligentPopulation) largest = i;
            }
            FewestSpecies = start + fewest;
            MostSpecies = start + most;
            LeastMicrobialCarbon = start + leastCarbon;
            MostMicrobialCarbon = start + mostCarbon;
            SmallestPopulation = start + smallest;
            LargestPopulation = start + largest;
        }

        /// <summary>Returns bounds only when a complete, indexed range starts at this observation.
        /// For any other index, read the individual sample as usual.</summary>
        public static bool TryGet(IReadOnlyList<PlanetsBiosphereSample> history, int index,
            out PlanetsBiosphereRange range)
        {
            if (history is PlanetsBiosphereLog log) return log.TryGetRange(index, out range);
            range = default;
            return false;
        }
    }

    /// <summary>Lossless, paged biosphere observations for spec/planets.md.
    /// Only the newest page is mutable. Captured frames share the completed pages.</summary>
    internal sealed partial class PlanetsBiosphereLog : IReadOnlyList<PlanetsBiosphereSample>
    {
        private const int PageSize = 1024;
        private const int BlockSize = 32;

        // Most workshop dates share their species and microbial census. Each run
        // preserves the exact carbon bits, including the sign of zero.
        private readonly partial struct Census
        {
            internal readonly int Start;
            internal readonly int Species;
            internal readonly double Carbon;
            internal readonly string Group;
            internal readonly long FirstYear;

            internal Census(int start, PlanetsBiosphereSample sample)
            {
                Start = start;
                Species = sample.LivingSpecies;
                Carbon = sample.MicrobialCarbonMetricTons;
                Group = sample.FirstIntelligentGroup;
                FirstYear = sample.FirstIntelligentYear;
            }

            internal bool Matches(PlanetsBiosphereSample sample) =>
                Species == sample.LivingSpecies && FirstYear == sample.FirstIntelligentYear &&
                Group == sample.FirstIntelligentGroup && BitConverter.DoubleToInt64Bits(Carbon) ==
                BitConverter.DoubleToInt64Bits(sample.MicrobialCarbonMetricTons);
        }

        // Keep one absolute anchor per block. Subtract the page minima so these
        // anchors need only enough bits to distinguish dates on the same page.
        // Each eight-reading group then uses its own widths for changes. Biomass
        // is often constant, so that column costs no bits in most groups.
        private const int GroupReadings = 8;

        private readonly partial struct Widths
        {
            internal readonly int Date, Mass, People;
            internal int Stride => Date + Mass + People;

            internal Widths(ulong date, ulong mass, ulong people)
            {
                Date = Width(date);
                Mass = Width(mass);
                People = Width(people);
            }

            private static int Width(ulong value)
            {
                int size = 0;
                for (; value != 0; value >>= 1) size++;
                return size;
            }

            // Changes can be positive or negative. Fold the sign into the low bit.
            private static ulong Encode(long change) => unchecked((ulong)((change << 1) ^ (change >> 63)));
            private static long Decode(long value) => (long)((ulong)value >> 1) ^ -(value & 1);

            internal static Widths Changes(ReadOnlySpan<PlanetsBiosphereSample> group)
            {
                ulong date = 0, mass = 0, people = 0;
                for (int i = 1; i < group.Length; i++)
                {
                    ref readonly var from = ref group[i - 1];
                    ref readonly var to = ref group[i];
                    unchecked
                    {
                        date |= (ulong)(to.Year - from.Year);
                        mass |= Encode(BitConverter.DoubleToInt64Bits(to.Biomass) - BitConverter.DoubleToInt64Bits(from.Biomass));
                        people |= Encode(to.IntelligentPopulation - from.IntelligentPopulation);
                    }
                }
                return new Widths(date, mass, people);
            }

            internal const int Header = 21; // Three 7-bit widths, each from 0 through 64.
            internal void WriteHeader(byte[] data, ref int at)
            {
                Store(data, at, Header, (ulong)(Date | (Mass << 7) | (People << 14)));
                at += Header;
            }

            private Widths(int header)
            {
                Date = header & 127;
                Mass = (header >> 7) & 127;
                People = (header >> 14) & 127;
            }

            internal static Widths ReadHeader(byte[] data, ref int at)
            {
                int header = (int)Load(data, at, Header);
                at += Header;
                return new Widths(header);
            }

            internal void Write(byte[] data, ref int at, PlanetsBiosphereSample point,
                long date, long mass, long people, bool delta)
            {
                unchecked
                {
                    Store(data, at, Date, (ulong)(point.Year - date));
                    long bits = BitConverter.DoubleToInt64Bits(point.Biomass) - mass;
                    long change = point.IntelligentPopulation - people;
                    Store(data, at + Date, Mass, delta ? Encode(bits) : (ulong)bits);
                    Store(data, at + Date + Mass, People, delta ? Encode(change) : (ulong)change);
                }
                at += Stride;
            }

            internal void Read(byte[] data, ref int at, ref long date, ref long mass, ref long people, bool delta)
            {
                unchecked
                {
                    date += Load(data, at, Date);
                    long bits = Load(data, at + Date, Mass);
                    long change = Load(data, at + Date + Mass, People);
                    mass += delta ? Decode(bits) : bits;
                    people += delta ? Decode(change) : change;
                }
                at += Stride;
            }

            // Every cell is written once to a zeroed buffer. Neighboring cells
            // can share a byte, including at the boundary of a 64-bit field.
            private static void Store(byte[] data, int at, int width, ulong value)
            {
                if (width == 0) return;
                int shift = at & 7;
                int pos = at >> 3;
                data[pos++] |= unchecked((byte)(value << shift));
                for (int i = 8 - shift; i < width; i += 8)
                    data[pos++] = unchecked((byte)(value >> i));
            }

            private static long Load(byte[] data, int at, int width)
            {
                if (width == 0) return 0;
                int shift = at & 7;
                int pos = at >> 3;
                ulong value = (ulong)data[pos++] >> shift;
                for (int i = 8 - shift; i < width; i += 8)
                    value |= (ulong)data[pos++] << i;
                return unchecked((long)(value & (ulong.MaxValue >> (64 - width))));
            }
        }

        // A typical page barely exceeds 4 KiB. On a noncompacting heap that can
        // cost a second allocation block per page. Pack pages end to end in a
        // shared array. Leave room for the array header and keep offsets 16-bit.
        private sealed partial class PackedBuffer
        {
            internal readonly byte[] Bytes;
            internal int Used;

            internal PackedBuffer(int capacity)
            {
                Bytes = new byte[capacity];
            }
        }

        private sealed partial class Page
        {
            private readonly List<Census> runs;
            private readonly PackedBuffer storage;
            private readonly long startYear, startBiomass, startPopulation;
            private readonly Widths anchors;
            private readonly ushort[] offsets;

            internal readonly PlanetsBiosphereRange Range;

            internal Page(PlanetsBiosphereSample[] points, int start, Page? previousPage)
            {
                runs = new List<Census>(1);
                offsets = new ushort[PageSize / BlockSize];
                Range = new PlanetsBiosphereRange(points, start);
                long first = long.MaxValue, last = long.MinValue;
                long least = long.MaxValue, most = long.MinValue;
                long low = long.MaxValue, high = long.MinValue;
                for (int i = 0; i < PageSize; i += BlockSize)
                {
                    ref readonly var point = ref points[i];
                    long bits = BitConverter.DoubleToInt64Bits(point.Biomass);
                    first = Math.Min(first, point.Year);
                    last = Math.Max(last, point.Year);
                    least = Math.Min(least, bits);
                    most = Math.Max(most, bits);
                    low = Math.Min(low, point.IntelligentPopulation);
                    high = Math.Max(high, point.IntelligentPopulation);
                }
                startYear = first;
                startBiomass = least;
                startPopulation = low;
                anchors = new Widths(unchecked((ulong)(last - first)), unchecked((ulong)(most - least)),
                    unchecked((ulong)(high - low)));

                Span<Widths> widths = stackalloc Widths[PageSize / GroupReadings];
                int length = 0;
                for (int i = 0; i < PageSize; i += GroupReadings)
                {
                    // The first reading of each block is an anchor, not a change.
                    int skip = i % BlockSize == 0 ? 1 : 0;
                    if (skip != 0)
                    {
                        // Byte align blocks. Even full-width fields fit in 25 KiB per page.
                        length = (length + 7) & ~7;
                        offsets[i / BlockSize] = checked((ushort)(length / 8));
                        length += anchors.Stride;
                    }
                    var size = Widths.Changes(points.AsSpan(i + skip - 1, GroupReadings + 1 - skip));
                    widths[i / GroupReadings] = size;
                    length += Widths.Header + (GroupReadings - skip) * size.Stride;
                }

                // Append only, even after a rollback. A captured frame can still
                // read a removed page. The checkpoint writer stores shared arrays once.
                int bytes = (length + 7) / 8;
                storage = previousPage != null && bytes <= previousPage.storage.Bytes.Length - previousPage.storage.Used
                    ? previousPage.storage : new PackedBuffer(start == 0 ? bytes : 65536 - 64);
                byte[] data = storage.Bytes;
                int begin = storage.Used;
                storage.Used += bytes;
                for (int block = 0; block < offsets.Length; block++)
                    offsets[block] = checked((ushort)(begin + offsets[block]));

                var current = new Census(0, points[0]);
                runs.Add(current);
                int at = 0;
                for (int i = 0; i < PageSize; i++)
                {
                    ref readonly var point = ref points[i];
                    if (!current.Matches(point))
                    {
                        current = new Census(i, point);
                        runs.Add(current);
                    }
                    bool anchor = i % BlockSize == 0;
                    if (anchor)
                    {
                        at = offsets[i / BlockSize] * 8;
                        anchors.Write(data, ref at, point, startYear, startBiomass, startPopulation, false);
                    }
                    ref readonly var size = ref widths[i / GroupReadings];
                    if (i % GroupReadings == 0) size.WriteHeader(data, ref at);
                    if (anchor) continue;
                    ref readonly var previous = ref points[i - 1];
                    size.Write(data, ref at, point, previous.Year, BitConverter.DoubleToInt64Bits(previous.Biomass),
                        previous.IntelligentPopulation, true);
                }
            }

            // Scrolling and replay checks usually read consecutive dates. One
            // cursor per reader thread avoids repeatedly decoding the prefix.
            // The cursor holds at most one immutable page, never a world or log.
            [ThreadStatic] private static Cursor cursor;

            private struct Cursor
            {
                internal Page? Page;
                internal int Index, At;
                internal long Date, Mass, People;
                internal Widths Changes;
            }

            internal PlanetsBiosphereSample Read(int index)
            {
                byte[] data = storage.Bytes;
                int low = 0, high = runs.Count;
                while (low + 1 < high)
                {
                    int mid = (low + high) / 2;
                    if (runs[mid].Start <= index) low = mid;
                    else high = mid;
                }
                var census = runs[low];
                ref Cursor c = ref cursor;
                int first = index - index % BlockSize;
                if (c.Page != this || c.Index < first || c.Index > index)
                {
                    c.Page = this;
                    c.Index = first;
                    c.At = offsets[index / BlockSize] * 8;
                    c.Date = startYear;
                    c.Mass = startBiomass;
                    c.People = startPopulation;
                    anchors.Read(data, ref c.At, ref c.Date, ref c.Mass, ref c.People, false);
                }
                while (c.Index < index)
                {
                    c.Index++;
                    if (c.Index == first + 1 || c.Index % GroupReadings == 0)
                        c.Changes = Widths.ReadHeader(data, ref c.At);
                    c.Changes.Read(data, ref c.At, ref c.Date, ref c.Mass, ref c.People, true);
                }
                return new PlanetsBiosphereSample(c.Date, BitConverter.Int64BitsToDouble(c.Mass), census.Species,
                    census.Carbon, c.People, census.Group, census.FirstYear);
            }
        }

        // A long-lived world may have tens of thousands of pages. A frame copies
        // the directory only. Once published, the last group is copied on write.
        private const int GroupSize = 256;
        private readonly List<Page[]> groups = new();
        private int pageCount;
        private bool sharedGroup;

        private Page PageAt(int page) => groups[page / GroupSize][page % GroupSize];

        private Page[] WritableGroup()
        {
            int last = groups.Count - 1;
            if (sharedGroup)
            {
                groups[last] = (Page[])groups[last].Clone();
                sharedGroup = false;
            }
            return groups[last];
        }

        private void SealPage()
        {
            if (pageCount % GroupSize == 0)
            {
                groups.Add(new Page[GroupSize]);
                sharedGroup = false;
            }
            var previous = pageCount == 0 ? null : PageAt(pageCount - 1);
            WritableGroup()[pageCount % GroupSize] = new Page(tail, Count - PageSize, previous);
            pageCount++;
        }

        internal bool TryGetRange(int index, out PlanetsBiosphereRange range)
        {
            if (index >= 0 && index % PageSize == 0 && index / PageSize < pageCount)
            {
                range = PageAt(index / PageSize).Range;
                return true;
            }
            range = default;
            return false;
        }

        private PlanetsBiosphereSample[] tail = Array.Empty<PlanetsBiosphereSample>();
        private bool shared;

        public int Count { get; private set; }
        public PlanetsBiosphereSample this[int index]
        {
            get
            {
                if ((uint)index >= (uint)Count) throw new ArgumentOutOfRangeException(nameof(index));
                int page = index / PageSize;
                return page == pageCount ? tail[index % PageSize] : PageAt(page).Read(index % PageSize);
            }
        }

        internal IReadOnlyList<PlanetsBiosphereSample> Capture()
        {
            var frame = new PlanetsBiosphereLog { Count = Count, tail = tail, shared = true };
            frame.pageCount = pageCount;
            frame.groups.AddRange(groups);
            frame.sharedGroup = sharedGroup = true;
            shared = true;
            return frame;
        }

        internal void Add(PlanetsBiosphereSample sample)
        {
            // Leave the last reading editable until the next date is appended.
            if (Count != 0 && Count % PageSize == 0) SealPage();
            Count++;
            ReplaceLast(sample);
        }

        internal void ReplaceLast(PlanetsBiosphereSample sample)
        {
            int index = (Count - 1) % PageSize;
            if (shared || tail.Length == 0)
            {
                var previous = tail;
                tail = new PlanetsBiosphereSample[PageSize];
                Array.Copy(previous, tail, index);
                shared = false;
            }
            tail[index] = sample;
        }

        internal void RemoveLast()
        {
            Count--;
            if (Count == 0 || Count % PageSize != 0) return;
            // Removing a transient reading can expose the previous page's final
            // date to a same-year edit. Restore only that page to the live buffer.
            var page = PageAt(--pageCount);
            if (pageCount % GroupSize == 0)
            {
                groups.RemoveAt(groups.Count - 1);
                // The newly exposed group can still belong to a published frame.
                sharedGroup = true;
            }
            else WritableGroup()[pageCount % GroupSize] = null!;
            if (shared) tail = new PlanetsBiosphereSample[PageSize];
            shared = false;
            for (int i = 0; i < PageSize; i++) tail[i] = page.Read(i);
        }

        internal void Clear()
        {
            Count = 0;
            groups.Clear();
            pageCount = 0;
            sharedGroup = false;
            tail = Array.Empty<PlanetsBiosphereSample>();
            shared = false;
        }

        public IEnumerator<PlanetsBiosphereSample> GetEnumerator()
        {
            for (int i = 0; i < Count; i++) yield return this[i];
        }

        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
    }
}
