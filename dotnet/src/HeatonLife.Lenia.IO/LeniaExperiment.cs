using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

namespace HeatonLife.Lenia.IO
{
    /// <summary>
    /// A portable, full-precision Lenia experiment (spec/lenia-experiments.md).
    /// Both fields are self-contained. Source metadata is informational only.
    /// </summary>
    public sealed class LeniaExperiment
    {
        private const int HeaderSize = 12;
        private const int MaxManifest = 65536;
        public const int MaxInputBytes = HeaderSize + MaxManifest + LeniaSpecimen.MaxCells * 16;
        private const string Classic = "lenia-classic";
        private const string Asymptotic = "lenia-asymptotic";
        private const string Flow = "lenia-flow";
        private static readonly byte[] Magic = Encoding.ASCII.GetBytes("HLENIA1\n");
        private static readonly UTF8Encoding Utf8 = new UTF8Encoding(false, true);

        public LeniaBase World { get; }
        public uint Seed => World.Seed;
        public Dictionary<string, object>? Source { get; }

        private LeniaExperiment(LeniaBase world)
        {
            World = world;
            if (world is ClassicLenia classic && classic.Source != null) Source = SourceData(classic.Source);
        }

        public static bool HasSignature(byte[] bytes) => bytes != null && bytes.Length >= Magic.Length &&
            bytes.AsSpan(0, Magic.Length).SequenceEqual(Magic);

        /// <summary>Validate the entire file before returning a new, independent world.</summary>
        public static LeniaExperiment Read(byte[] bytes, long maxCells = LeniaSpecimen.MaxCells) =>
            Read(bytes, maxCells, long.MaxValue);

        /// <summary>Limit the estimated Expanded or Flow Lenia working set before allocating fields or spectra.</summary>
        public static LeniaExperiment Read(byte[] bytes, long maxCells, long maxWorkspaceBytes)
        {
            try
            {
                var data = ReadManifest(bytes, out int offset, false);
                return Open(data, bytes, offset, maxCells, maxWorkspaceBytes);
            }
            catch (Exception e) when (e is FormatException || e is ArgumentException || e is OverflowException)
            {
                throw new InvalidDataException($"Invalid Lenia experiment. {e.Message}", e);
            }
        }

        internal static Dictionary<string, object> ReadManifest(byte[] bytes, out int offset, bool volume)
        {
            if (bytes == null) throw new ArgumentNullException(nameof(bytes));
            if (bytes.Length < HeaderSize || bytes.Length > MaxInputBytes || !HasSignature(bytes))
                throw new InvalidDataException("Invalid Lenia experiment signature or length.");
            uint size = BinaryPrimitives.ReadUInt32LittleEndian(bytes.AsSpan(Magic.Length));
            if (size == 0 || size > MaxManifest || bytes.Length < HeaderSize + size)
                throw new InvalidDataException("Invalid Lenia manifest length.");
            offset = HeaderSize + (int)size;
            var json = new JsonInput(Utf8.GetString(bytes, HeaderSize, (int)size), "Lenia experiment");
            var data = ReadObject(json, "manifest", volume);
            json.End();
            return data;
        }

        // This is a fixed-depth schema. Never recurse into unrecognized input.
        private static Dictionary<string, object> ReadObject(JsonInput json, string section, bool volume = false)
        {
            var data = new Dictionary<string, object>();
            LeniaCatalog.Fields(json, key =>
            {
                data[key] = (section, key) switch
                {
                    ("manifest", "rule") => ReadObject(json, key),
                    ("manifest", "depth") when volume => LeniaCatalog.Int(json),
                    ("manifest", "source_id") when volume => LeniaCatalog.Text(json),
                    ("manifest", "source" or "transport") when !volume => ReadObject(json, key),
                    ("manifest", "events") when !volume => ReadEvents(json),
                    ("transport", "profile" or "boundary" or "mixing") => LeniaCatalog.Text(json),
                    ("transport", "diffusion" or "half_width" or "cap") => LeniaRule.ParseNumber(json.Number().ToString()),
                    ("event", "generation" or "x" or "y" or "channel") => LeniaCatalog.Int(json),
                    ("event", "kind") => LeniaCatalog.Text(json),
                    ("event", "seed") => checked((uint)json.Integer()),
                    ("event", "amount") => LeniaRule.ParseNumber(json.Number().ToString()),
                    ("manifest", "version" or "width" or "height" or "generation" or "start_generation"
                        or "state_length" or "start_length") => LeniaCatalog.Int(json),
                    ("manifest", "seed") => checked((uint)json.Integer()),
                    ("manifest", "family" or "state_sha256" or "start_sha256") => LeniaCatalog.Text(json),
                    ("manifest", "theta") when !volume => LeniaRule.ParseNumber(json.Number().ToString()),
                    ("rule", "interactions") => ReadInteractions(json),
                    ("interaction", "source" or "destination" or "kernel_id" or "growth_id") => LeniaCatalog.Int(json),
                    ("interaction", "strength" or "radius_scale" or "mu" or "sigma") => LeniaRule.ParseNumber(json.Number().ToString()),
                    ("interaction", "weights") => LeniaCatalog.Text(json),
                    ("rule", "version" or "radius" or "channels" or "kernel_id" or "growth_id") => LeniaCatalog.Int(json),
                    ("rule", "mu" or "sigma" or "T" or "dt") => LeniaRule.ParseNumber(json.Number().ToString()),
                    ("rule", "weights") => LeniaCatalog.Text(json),
                    ("source", "id" or "code" or "name" or "cname" or "revision") => LeniaCatalog.Text(json),
                    ("source", "width" or "height") => LeniaCatalog.Int(json),
                    _ => throw new InvalidDataException($"Unknown Lenia {section} key '{key}'.")
                };
            });
            return data;
        }

        private static List<FlowEvent> ReadEvents(JsonInput json)
        {
            var events = new List<FlowEvent>();
            json.Expect('[');
            if (json.Take(']')) return events;
            int last = -1;
            do
            {
                if (events.Count == 128) throw new InvalidDataException("Too many Flow disturbances.");
                var row = ReadObject(json, "event");
                int generation = Required<int>(row, "generation");
                if (generation < last) throw new InvalidDataException("Flow disturbances must be in generation order.");
                last = generation;
                events.Add(new FlowEvent(generation, Required<string>(row, "kind"), Required<int>(row, "x"),
                    Required<int>(row, "y"), Required<double>(row, "amount"), Required<uint>(row, "seed"),
                    Required<int>(row, "channel")));
            } while (json.Take(','));
            json.Expect(']');
            return events;
        }

        private static List<object> ReadInteractions(JsonInput json)
        {
            var edges = new List<object>();
            json.Expect('[');
            do
            {
                if (edges.Count == 64) throw new InvalidDataException("Too many Lenia interactions.");
                edges.Add(ReadObject(json, "interaction"));
            } while (json.Take(','));
            json.Expect(']');
            return edges;
        }

        internal static T Required<T>(Dictionary<string, object> data, string key) =>
            data.TryGetValue(key, out var value) && value is T item ? item :
                throw new InvalidDataException($"Missing or invalid Lenia {key}.");

        private static LeniaExperiment Open(Dictionary<string, object> data, byte[] bytes, int offset,
            long maxCells, long maxWorkspaceBytes)
        {
            int version = Required<int>(data, "version");
            string family = Required<string>(data, "family");
            int width = Required<int>(data, "width"), height = Required<int>(data, "height");
            int generation = Required<int>(data, "generation"), startGeneration = Required<int>(data, "start_generation");
            uint seed = Required<uint>(data, "seed");
            var fields = Required<Dictionary<string, object>>(data, "rule");
            if (!fields.ContainsKey("version")) throw new InvalidDataException("Missing Lenia rule version.");
            var rule = LeniaRuleStorage.Read(fields);
            bool extended = version == 3 && family == Flow;
            if ((!extended && (version != (rule.IsExpanded ? 2 : 1) || rule.IsExpanded && family != Classic)) ||
                extended != data.ContainsKey("transport") || extended != data.ContainsKey("events"))
                throw new InvalidDataException("Unsupported Lenia experiment version or family.");
            int cells = CheckShape(width, height, maxCells, rule.Channels);
            int densities = cells * rule.Channels;
            int length = densities * sizeof(double);
            FlowTransport? options = null;
            if (extended)
            {
                var config = Required<Dictionary<string, object>>(data, "transport");
                options = new FlowTransport(Required<string>(config, "profile"), Required<string>(config, "boundary"),
                    Required<double>(config, "diffusion"), Required<double>(config, "half_width"),
                    Required<double>(config, "cap"), Required<string>(config, "mixing"));
                length = FlowLength(cells, rule, options);
            }
            if ((options != null && options.EstimateBytes(width, height, rule) > maxWorkspaceBytes) ||
                (options == null && rule.IsExpanded && rule.EstimateBytes(width, height) > maxWorkspaceBytes))
                throw new InvalidDataException("This Lenia world exceeds the device memory budget.");
            if (generation < 0 || startGeneration < 0 || Math.Min(width, height) < 2L * rule.Radius + 1 ||
                (family != Classic && !extended && !rule.HasDefaultProfile) ||
                (family != Classic && family != Asymptotic && family != Flow) ||
                (family == Flow) != data.ContainsKey("theta"))
                throw new InvalidDataException("Invalid Lenia family, rule, generation or dimensions.");
            double theta = family == Flow ? Required<double>(data, "theta") : 1;
            if (theta <= 0) throw new InvalidDataException("Expected positive Flow theta.");
            var source = data.TryGetValue("source", out var raw) ? CheckSource(family, (Dictionary<string, object>)raw) : null;
            VerifyFields(data, bytes, offset, length);
            var state = Samples(bytes.AsSpan(offset, length));
            var start = Samples(bytes.AsSpan(offset + length, length));
            ValidateCells(family, state.Slice(0, densities));
            ValidateCells(family, start.Slice(0, densities));
            if (options != null)
            {
                var flow = new FlowLenia(width, height, rule, theta, start.Slice(0, densities), options,
                    startGeneration: startGeneration, seed: seed);
                flow.RestoreEnvironment(start.Slice(densities), start: true);
                flow.SetState(state.Slice(0, densities), generation, keepStart: true);
                flow.RestoreEnvironment(state.Slice(densities));
                foreach (var item in Required<List<FlowEvent>>(data, "events"))
                    flow.Schedule(item);
                return new LeniaExperiment(flow);
            }
            LeniaBase world = family switch
            {
                Classic => new ClassicLenia(width, height, rule, start, startGeneration, seed, source),
                Asymptotic => new AsymptoticLenia(width, height, rule, start, startGeneration, seed),
                _ => new FlowLenia(width, height, rule, theta, start, startGeneration, seed)
            };
            world.SetState(state, generation, keepStart: true);
            return new LeniaExperiment(world);
        }

        internal static void VerifyFields(Dictionary<string, object> data, byte[] bytes, int offset, int length)
        {
            if (Required<int>(data, "state_length") != length || Required<int>(data, "start_length") != length ||
                bytes.Length != offset + 2 * length)
                throw new InvalidDataException("Invalid Lenia experiment field lengths.");
            if (Required<string>(data, "state_sha256") != LeniaCatalog.Digest(bytes, offset, length) ||
                Required<string>(data, "start_sha256") != LeniaCatalog.Digest(bytes, offset + length, length))
                throw new InvalidDataException("Invalid Lenia experiment field digest.");
        }

        private static int FlowLength(int cells, LeniaRule rule, FlowTransport options)
        {
            long count = (long)cells * (rule.Channels + 2 + (options.Embedded ? rule.Interactions.Count : 0)) + 2;
            if (count > LeniaSpecimen.MaxCells) throw new InvalidDataException("Oversized Flow environment.");
            return (int)count * sizeof(double);
        }

        private static int CheckShape(int width, int height, long maxCells = LeniaSpecimen.MaxCells, int channels = 1)
        {
            if (width <= 0 || height <= 0 || width > LeniaSpecimen.MaxSide || height > LeniaSpecimen.MaxSide ||
                (long)width * height * channels > Math.Min(maxCells, LeniaSpecimen.MaxCells))
                throw new InvalidDataException("Invalid or oversized Lenia dimensions.");
            return width * height;
        }

        internal static ReadOnlySpan<double> Samples(ReadOnlySpan<byte> bytes) => BitConverter.IsLittleEndian
            ? MemoryMarshal.Cast<byte, double>(bytes) : StateCodec.BytesToDoubles(bytes.ToArray());

        internal static void ValidateCells(string family, ReadOnlySpan<double> cells)
        {
            foreach (double value in cells)
                if (!double.IsFinite(value) || (family == Classic && (value < 0 || value > 1)) || (family == Flow && value < 0))
                    throw new InvalidDataException($"Invalid cell for {family}.");
        }

        // Unity's AppJson reads all numbers as doubles. Normalize integral metadata
        // to actual JSON integers before writing. A file itself must use integers.
        private static LeniaSource CheckSource(string family, Dictionary<string, object> source)
        {
            if (family != Classic || source.Count < 6 || source.Count > 7)
                throw new InvalidDataException("Expected Classic Lenia source metadata.");
            var result = new Dictionary<string, object>(source, StringComparer.Ordinal);
            int Dimension(string key)
            {
                if (result.TryGetValue(key, out var value) && value is double d &&
                    d == Math.Truncate(d) && d > 0 && d <= LeniaSpecimen.MaxSide)
                    result[key] = (int)d;
                return Required<int>(result, key);
            }
            return new LeniaSource(Required<string>(result, "id"), Required<string>(result, "code"),
                Required<string>(result, "name"), Required<string>(result, "cname"),
                Dimension("width"), Dimension("height"), result.Count == 7 ? Required<string>(result, "revision") : null);
        }

        private static Dictionary<string, object> SourceData(LeniaSource source)
        {
            var data = new Dictionary<string, object>
            {
                ["id"] = source.Id,
                ["code"] = source.Code,
                ["name"] = source.Name,
                ["cname"] = source.CName,
                ["width"] = source.Width,
                ["height"] = source.Height
            };
            if (source.Revision != null) data["revision"] = source.Revision;
            return data;
        }

        /// <summary>Save the current experiment with its original source metadata.</summary>
        public byte[] Write() => Write(World, Seed, Source);

        /// <summary>Save an experiment using the world's own reset point and seed.</summary>
        public static byte[] Write(LeniaBase world) => Write(world, world?.Seed ?? throw new ArgumentNullException(nameof(world)));

        /// <summary>Save using the world's own reset point and supplied provenance.</summary>
        public static byte[] Write(LeniaBase world, uint seed, Dictionary<string, object>? source = null)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            CheckShape(world.Width, world.Height, channels: world.Rule.Channels);
            return Write(world, seed, StateCodec.DoubleBytes(world.CopyStart()), world.StartGeneration, source);
        }

        /// <summary>Save a host-managed reset point alongside the live world.</summary>
        public static byte[] Write(LeniaBase world, uint seed, byte[] start, int startGeneration,
            Dictionary<string, object>? source = null)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            if (start == null) throw new ArgumentNullException(nameof(start));
            int cells = CheckShape(world.Width, world.Height, channels: world.Rule.Channels);
            int length = cells * world.Rule.Channels * sizeof(double);
            if (start.Length != length || startGeneration < 0 || world.Generation < 0)
                throw new InvalidDataException("Invalid Lenia generation or reset length.");
            string family = world is ClassicLenia ? Classic : world is FlowLenia ? Flow : Asymptotic;
            ValidateCells(family, world.State);
            ValidateCells(family, Samples(start));
            byte[] state = StateCodec.Save(world);
            var data = new Dictionary<string, object>
            {
                ["version"] = world.Rule.IsExpanded ? 2 : 1,
                ["family"] = family,
                ["width"] = world.Width,
                ["height"] = world.Height,
                ["generation"] = world.Generation,
                ["start_generation"] = startGeneration,
                ["seed"] = seed,
                ["rule"] = LeniaRuleStorage.Write(world.Rule)
            };
            if (world is FlowLenia flow)
            {
                data["theta"] = flow.Theta;
                if (flow.IsExtended)
                {
                    var t = flow.Transport;
                    length = FlowLength(cells, world.Rule, t);
                    if (startGeneration != world.StartGeneration || !Samples(start).SequenceEqual(world.CopyStart()))
                        throw new InvalidDataException("Flow reset density must match its saved environment.");
                    state = WithEnvironment(state, flow.CopyEnvironment(), length);
                    start = WithEnvironment(start, flow.CopyEnvironment(true), length);
                    data["version"] = 3;
                    data["transport"] = new Dictionary<string, object>
                    {
                        ["profile"] = t.Profile,
                        ["boundary"] = t.Boundary,
                        ["diffusion"] = t.Diffusion,
                        ["half_width"] = t.HalfWidth,
                        ["cap"] = t.Cap,
                        ["mixing"] = t.Mixing
                    };
                    var events = new List<object>();
                    foreach (var item in flow.Events)
                        events.Add(new Dictionary<string, object>
                        {
                            ["generation"] = item.Generation,
                            ["kind"] = item.Kind,
                            ["x"] = item.X,
                            ["y"] = item.Y,
                            ["channel"] = item.Channel,
                            ["amount"] = item.Amount,
                            ["seed"] = item.Seed
                        });
                    data["events"] = events;
                }
            }
            var origin = source != null ? CheckSource(family, source) : (world as ClassicLenia)?.Source;
            if (origin != null) data["source"] = SourceData(origin);
            return WriteFields(data, state, start);
        }

        internal static byte[] WriteFields(Dictionary<string, object> data, byte[] state, byte[] start)
        {
            int length = state.Length;
            data["state_length"] = length;
            data["start_length"] = length;
            data["state_sha256"] = LeniaCatalog.Digest(state);
            data["start_sha256"] = LeniaCatalog.Digest(start);
            var json = new StringBuilder();
            WriteObject(json, data);
            var manifest = Utf8.GetBytes(json.ToString());
            if (manifest.Length > MaxManifest) throw new InvalidDataException("Lenia manifest exceeds 64 KiB.");

            var result = new byte[HeaderSize + manifest.Length + 2 * length];
            Magic.CopyTo(result, 0);
            BinaryPrimitives.WriteUInt32LittleEndian(result.AsSpan(Magic.Length), (uint)manifest.Length);
            manifest.CopyTo(result, HeaderSize);
            state.CopyTo(result, HeaderSize + manifest.Length);
            start.CopyTo(result, HeaderSize + manifest.Length + length);
            return result;
        }

        private static byte[] WithEnvironment(byte[] density, double[] environment, int length)
        {
            var result = new byte[length];
            density.CopyTo(result, 0);
            StateCodec.DoubleBytes(environment).CopyTo(result, density.Length);
            return result;
        }

        private static void WriteObject(StringBuilder json, Dictionary<string, object> data)
        {
            json.Append('{');
            foreach (var item in data)
            {
                if (json[json.Length - 1] != '{') json.Append(',');
                LeniaCatalog.Quote(json, item.Key);
                json.Append(':');
                switch (item.Value)
                {
                    case string text: LeniaCatalog.Quote(json, text); break;
                    case int i: json.Append(i.ToString(CultureInfo.InvariantCulture)); break;
                    case uint u: json.Append(u.ToString(CultureInfo.InvariantCulture)); break;
                    case double d: json.Append(LeniaRule.FormatNumber(d)); break;
                    case List<object> edges:
                        json.Append('[');
                        for (int index = 0; index < edges.Count; ++index)
                        {
                            if (index != 0) json.Append(',');
                            WriteObject(json, (Dictionary<string, object>)edges[index]);
                        }
                        json.Append(']');
                        break;
                    case Dictionary<string, object> obj: WriteObject(json, obj); break;
                    default: throw new InvalidDataException("Unsupported Lenia metadata.");
                }
            }
            json.Append('}');
        }
    }
}
