using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.CompilerServices;
using System.Threading;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsSession
    {
        /// <summary>Write an implementation-local restart image to a trusted cache (spec/planets.md).
        /// Retain the portable replay. The cache owner must verify integrity and identity before reading.</summary>
        public void WriteResumeState(BinaryWriter output, CancellationToken cancellation = default)
        {
            cancellation.ThrowIfCancellationRequested();
            output.Write(CacheSchema);
            var writer = new ResumeWriter(output, cancellation);
            writer.First(this);
            WriteState(writer);
        }

        /// <summary>Restore a verified local image written by this build. Never use on imported files.
        /// External observations and subscribers must be reattached by the owner.</summary>
        public static PlanetsSession ReadResumeState(BinaryReader input, CancellationToken cancellation = default)
        {
            cancellation.ThrowIfCancellationRequested();
            if (input.ReadString() != CacheSchema) throw new InvalidDataException("Expired planet cache.");
            var session = RestoreState(new ResumeReader(input, cancellation));
            if (session == null || session.ReplayModel != Model && session.ReplayModel != OriginalModel)
                throw new InvalidDataException("Unexpected planet model.");
            return session;
        }
    }

    public sealed partial class PlanetsEcology
    {
        // Delegates are process-local. Restore just the simulation's subscriptions.
        private void RestoreCallbacks(bool divertsWater)
        {
            if (divertsWater) FoodWeb!.RefreshWaterDiversions = RefreshWaterDiversions;
            if (waterClaims?.Count > 0)
            {
                FoodWeb!.Societies!.DroughtSurvivalObserved += CountClaimDeaths;
                FoodWeb.Societies.ResidentsMigrated += CountClaimMovement;
            }
        }
    }

    // Preserve identity, including cyclic agreements, the two ends of a network
    // and populations shared between a food web and its census.
    internal sealed class ResumeWriter
    {
        private sealed class Identity : IEqualityComparer<object>
        {
            public new bool Equals(object? x, object? y) => ReferenceEquals(x, y);
            public int GetHashCode(object value) => RuntimeHelpers.GetHashCode(value);
        }

        internal readonly BinaryWriter Output;
        private readonly CancellationToken cancel;
        private readonly Dictionary<object, int> objects = new(new Identity());
        private readonly Dictionary<string, int> strings = new(StringComparer.Ordinal);

        internal ResumeWriter(BinaryWriter output, CancellationToken token) => (Output, cancel) = (output, token);

        internal bool First(object? item)
        {
            cancel.ThrowIfCancellationRequested();
            if (item == null) { Output.Write(0); return false; }
            if (objects.TryGetValue(item, out int index)) { Output.Write(index); return false; }
            Output.Write(-1);
            objects.Add(item, objects.Count + 1);
            return true;
        }

        internal void Text(string? text)
        {
            if (text == null) { Output.Write(0); return; }
            if (strings.TryGetValue(text, out int index)) { Output.Write(index); return; }
            Output.Write(-1);
            strings.Add(text, strings.Count + 1);
            Output.Write(text);
        }

        internal void Bytes(byte[] bytes)
        {
            if (!First(bytes)) return;
            Output.Write(bytes.Length);
            Output.Write(bytes);
        }

        internal void Nullable<T>(T? value, Action<ResumeWriter, T> write) where T : struct
        {
            Output.Write(value.HasValue);
            if (value.HasValue) write(this, value.Value);
        }

        internal void Vector<T>(T[] values, Action<ResumeWriter, T> write) => Sequence(values, write);
        internal void List<T>(List<T> values, Action<ResumeWriter, T> write) => Sequence(values, write);
        internal void HashSet<T>(HashSet<T> values, Action<ResumeWriter, T> write) => Sequence(values, write);
        internal void IReadOnlyList<T>(IReadOnlyList<T> values, Action<ResumeWriter, T> write) => Sequence(values, write);
        internal void IReadOnlyCollection<T>(IReadOnlyCollection<T> values, Action<ResumeWriter, T> write) => Sequence(values, write);

        private void Sequence<T>(IReadOnlyCollection<T> values, Action<ResumeWriter, T> write)
        {
            if (!First(values)) return;
            Output.Write(values.Count);
            foreach (T item in values) write(this, item);
        }

        internal void Queue<T>(Queue<T> values, Action<ResumeWriter, T> write) => Sequence(values, write);

        internal void Dictionary<K, V>(Dictionary<K, V> map, Action<ResumeWriter, K> key, Action<ResumeWriter, V> value) where K : notnull =>
            IReadOnlyDictionary(map, key, value);

        internal void SortedDictionary<K, V>(SortedDictionary<K, V> map, Action<ResumeWriter, K> key, Action<ResumeWriter, V> value) where K : notnull =>
            IReadOnlyDictionary(map, key, value);

        internal void IReadOnlyDictionary<K, V>(IReadOnlyDictionary<K, V> map, Action<ResumeWriter, K> key, Action<ResumeWriter, V> value)
        {
            if (!First(map)) return;
            Output.Write(map.Count);
            foreach (var pair in map) { key(this, pair.Key); value(this, pair.Value); }
        }
    }

    internal sealed class ResumeReader
    {
        internal readonly BinaryReader Input;
        private readonly CancellationToken cancel;
        private readonly List<object> objects = new();
        private readonly List<string> strings = new();

        internal ResumeReader(BinaryReader input, CancellationToken token) => (Input, cancel) = (input, token);

        internal bool Known<T>(out T item) where T : class
        {
            cancel.ThrowIfCancellationRequested();
            int index = Input.ReadInt32();
            if (index < -1 || index > objects.Count) throw new InvalidDataException("Invalid planet cache reference.");
            item = index > 0 ? (T)objects[index - 1] : null!;
            return index != -1;
        }

        internal void Register(object item) => objects.Add(item);

        private int Count()
        {
            int n = Input.ReadInt32();
            if ((uint)n > 4_194_304) throw new InvalidDataException("Invalid planet cache length.");
            return n;
        }

        internal string? Text()
        {
            int index = Input.ReadInt32();
            if (index == 0) return null;
            if (index > 0 && index <= strings.Count) return strings[index - 1];
            if (index != -1) throw new InvalidDataException("Invalid planet cache text.");
            string value = Input.ReadString();
            strings.Add(value);
            return value;
        }

        internal byte[] Bytes()
        {
            if (Known<byte[]>(out var existing)) return existing;
            int size = Count();
            var bytes = Input.ReadBytes(size);
            if (bytes.Length != size) throw new EndOfStreamException();
            Register(bytes);
            return bytes;
        }

        internal T? Nullable<T>(Func<ResumeReader, T> read) where T : struct =>
            Input.ReadBoolean() ? read(this) : null;

        internal T[] Vector<T>(Func<ResumeReader, T> read)
        {
            if (Known<T[]>(out var existing)) return existing;
            var array = new T[Count()];
            Register(array);
            for (int i = 0; i < array.Length; i++) array[i] = read(this);
            return array;
        }

        internal List<T> List<T>(Func<ResumeReader, T> read)
        {
            if (Known<List<T>>(out var existing)) return existing;
            int n = Count();
            var list = new List<T>(n);
            Register(list);
            for (int i = 0; i < n; i++) list.Add(read(this));
            return list;
        }

        internal IReadOnlyList<T> IReadOnlyList<T>(Func<ResumeReader, T> read)
        {
            if (Known<IReadOnlyList<T>>(out var existing)) return existing;
            var array = new T[Count()];
            var view = Array.AsReadOnly(array);
            Register(view);
            for (int i = 0; i < array.Length; i++) array[i] = read(this);
            return view;
        }

        internal IReadOnlyCollection<T> IReadOnlyCollection<T>(Func<ResumeReader, T> read) => IReadOnlyList(read);

        internal Queue<T> Queue<T>(Func<ResumeReader, T> read)
        {
            if (Known<Queue<T>>(out var existing)) return existing;
            int n = Count();
            var queue = new Queue<T>(n);
            Register(queue);
            for (int i = 0; i < n; i++) queue.Enqueue(read(this));
            return queue;
        }

        internal HashSet<T> HashSet<T>(Func<ResumeReader, T> read)
        {
            if (Known<HashSet<T>>(out var existing)) return existing;
            int n = Count();
            var set = new HashSet<T>();
            Register(set);
            for (int i = 0; i < n; i++) set.Add(read(this));
            return set;
        }

        internal Dictionary<K, V> Dictionary<K, V>(Func<ResumeReader, K> key, Func<ResumeReader, V> value) where K : notnull
        {
            if (Known<Dictionary<K, V>>(out var existing)) return existing;
            int n = Count();
            var map = new Dictionary<K, V>(n);
            Register(map);
            for (int i = 0; i < n; i++) map.Add(key(this), value(this));
            return map;
        }

        internal IReadOnlyDictionary<K, V> IReadOnlyDictionary<K, V>(Func<ResumeReader, K> key, Func<ResumeReader, V> value) where K : notnull
        {
            if (Known<IReadOnlyDictionary<K, V>>(out var existing)) return existing;
            int n = Count();
            var map = new Dictionary<K, V>(n);
            var view = new System.Collections.ObjectModel.ReadOnlyDictionary<K, V>(map);
            Register(view);
            for (int i = 0; i < n; i++) map.Add(key(this), value(this));
            return view;
        }

        internal SortedDictionary<K, V> SortedDictionary<K, V>(Func<ResumeReader, K> key, Func<ResumeReader, V> value) where K : notnull
        {
            if (Known<SortedDictionary<K, V>>(out var existing)) return existing;
            int n = Count();
            var map = new SortedDictionary<K, V>();
            Register(map);
            for (int i = 0; i < n; i++) map.Add(key(this), value(this));
            return map;
        }
    }
}
