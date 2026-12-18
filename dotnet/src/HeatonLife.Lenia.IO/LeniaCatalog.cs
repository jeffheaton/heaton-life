using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

namespace HeatonLife.Lenia.IO
{
    /// <summary>
    /// Offline Classic Lenia inventory and Chan JSON interchange (spec/lenia-catalog.md).
    /// World creation checks the grid and samples the record's full Classic rule.
    /// </summary>
    public static partial class LeniaCatalog
    {
        public const int MaxInputBytes = 4 * 1024 * 1024;
        private const int MaxRecords = 4096;
        private const int MaxHeadings = 16;
        private const int MaxCatalogCells = 16 * 1024 * 1024;
        private static readonly UTF8Encoding Utf8 = new UTF8Encoding(false, true);
        private static readonly Lazy<Inventory> Catalog = new Lazy<Inventory>(Load);

        public static LeniaCollection BuiltInCollection => Catalog.Value.Collection;
        public static IReadOnlyList<LeniaSpecimen> BuiltIn => BuiltInCollection.Entries;
        public static string Revision => Catalog.Value.Revision;
        public static string Sha256 => Catalog.Value.Digest;
        public static string LicenseText => Utf8.GetString(Asset("LICENSE.md"));

        /// <summary>Look up a stable built-in ID. Codes and names can refer to multiple records.</summary>
        public static LeniaSpecimen Get(string id) => BuiltInCollection.Get(id);

        /// <summary>Search the pinned catalog by ID, code, name or taxonomy.</summary>
        public static IReadOnlyList<LeniaSpecimen> Search(string query) => BuiltInCollection.Search(query);

        /// <summary>Read one Chan JSON object or a one-element array, recovering a matching built-in ID.</summary>
        public static LeniaSpecimen Read(string json) => Parse(json, true, default).Entries[0];

        /// <summary>
        /// Import one record or a complete catalog atomically. Malformed input throws FormatException
        /// with the zero-based source index. The fixed schema bounds nesting without recursive descent.
        /// </summary>
        public static LeniaCollection ReadMany(string json, CancellationToken cancellationToken = default) =>
            Parse(json, false, cancellationToken);

        private static LeniaCollection Parse(string json, bool single, CancellationToken cancellationToken,
            Dictionary<int, Entry>? manifest = null, string? revision = null)
        {
            if (json == null) throw new ArgumentNullException(nameof(json));
            cancellationToken.ThrowIfCancellationRequested();
            CheckSize(json);
            var reader = new JsonInput(json, "Lenia");
            reader.Take('\uFEFF');
            bool array = reader.Take('[');
            var records = new List<LeniaSpecimen>();
            var occurrences = new Dictionary<string, int>(StringComparer.Ordinal);
            var names = new List<string>();
            var cnames = new List<string>();
            int remaining = MaxCatalogCells, skipped = 0, index = 0;
            do
            {
                cancellationToken.ThrowIfCancellationRequested();
                if (index >= MaxRecords) throw new FormatException($"Lenia catalog exceeds {MaxRecords} rows.");
                try
                {
                    bool excluded = names.Count > 0 && IsExcluded(names[0]);
                    var record = ReadRow(reader, names, cnames, remaining, excluded);
                    if (record != null)
                    {
                        remaining -= record.Width * record.Height;
                        if (excluded) ++skipped;
                        else
                        {
                            string id = Identify(record, index, names, manifest, single);
                            occurrences.TryGetValue(id, out int count);
                            if (count > 0 && manifest != null)
                                throw new InvalidDataException($"Duplicate Lenia manifest ID {id}.");
                            occurrences[id] = count + 1;
                            if (count > 0) id += "-" + (count + 1).ToString(CultureInfo.InvariantCulture);
                            records.Add(new LeniaSpecimen(record, id, single ? -1 : index,
                                names.ToArray(), cnames.ToArray(), revision ??
                                    (id.StartsWith("chan-", StringComparison.Ordinal) ? Revision : null)));
                        }
                    }
                }
                catch (Exception e) when (e is FormatException || e is ArgumentException)
                {
                    throw new FormatException($"Lenia row {index}: {e.Message}", e);
                }
                ++index;
            } while (array && !single && reader.Take(','));
            if (array) reader.Expect(']');
            reader.End();
            cancellationToken.ThrowIfCancellationRequested();
            if (records.Count == 0) throw new FormatException("Expected at least one Classic Lenia specimen.");
            return new LeniaCollection(records, skipped);
        }

        internal static void CheckSize(string json)
        {
            try
            {
                if (json.Length > MaxInputBytes || Utf8.GetByteCount(json) > MaxInputBytes)
                    throw new FormatException("Lenia JSON exceeds 4 MiB.");
            }
            catch (EncoderFallbackException e) { throw new FormatException("Invalid Unicode in Lenia JSON.", e); }
        }

        private static bool IsExcluded(string heading) => heading == "SmoothLife" || heading == "Conway's Game of Life";

        private static string Identify(LeniaSpecimen record, int index, List<string> names,
            Dictionary<int, Entry>? manifest, bool single)
        {
            if (manifest != null)
            {
                if (!manifest.TryGetValue(index, out Entry entry) || record.Width != entry.Width ||
                    record.Height != entry.Height || !entry.Taxonomy.AsSpan().SequenceEqual(names.ToArray()))
                    throw new InvalidDataException($"Incorrect Lenia manifest at row {index}.");
                return entry.Id;
            }

            // Built-in IDs come from the reviewed manifest. Shape, metadata and the complete
            // numeric rule distinguish an actual match from a modified or renamed specimen.
            string digest = Digest(record.Cells.ToArray());
            if (Catalog.Value.ByCrop.TryGetValue(digest, out var original) &&
                record.Width == original.Width && record.Height == original.Height &&
                record.Code == original.Code && record.Name == original.Name && record.CName == original.CName &&
                record.Rule.T == original.Rule.T && record.Rule.Matches(original.Rule) &&
                record.Cells.SequenceEqual(original.Cells))
                return original.Id;
            return single ? "" : "local-" + digest.Substring(0, 16);
        }

        internal static void Fields(JsonInput reader, Action<string> visit)
        {
            var seen = new HashSet<string>(StringComparer.Ordinal);
            reader.Object(key =>
            {
                if (!seen.Add(key)) throw new FormatException($"Duplicate Lenia field '{key}'.");
                try { visit(key); }
                catch (Exception e) when (e is FormatException || e is ArgumentException)
                {
                    throw new FormatException($"{key}: {e.Message}", e);
                }
            });
        }

        internal static int Int(JsonInput reader)
        {
            long n = reader.Integer();
            if (n < int.MinValue || n > int.MaxValue) throw new FormatException("Expected a 32-bit integer.");
            return (int)n;
        }

        internal static string Text(JsonInput reader)
        {
            string value = reader.String();
            Utf8.GetByteCount(value); // reject unpaired surrogates even in escaped strings
            return value;
        }

        private static LeniaRule ReadRule(JsonInput reader, bool excluded)
        {
            int? radius = null, kernel = null, growth = null;
            double? mu = null, sigma = null, t = null;
            string? weights = null;
            bool array = reader.Take('[');
            Fields(reader, field =>
            {
                switch (field)
                {
                    case "R": radius = Int(reader); break;
                    case "m": mu = LeniaRule.ParseNumber(reader.Number().ToString()); break;
                    case "s": sigma = LeniaRule.ParseNumber(reader.Number().ToString()); break;
                    case "T": t = LeniaRule.ParseNumber(reader.Number().ToString()); break;
                    case "b": weights = Text(reader); break;
                    case "kn": kernel = Int(reader); break;
                    case "gn": growth = Int(reader); break;
                    case "h":
                    case "r":
                        if (LeniaRule.ParseNumber(reader.Number().ToString()) != 1) throw new FormatException("Expected 1.");
                        break;
                    case "c":
                        reader.Expect('[');
                        if (Int(reader) != 0 || !reader.Take(',') || Int(reader) != 0)
                            throw new FormatException("Expected [0, 0].");
                        reader.Expect(']');
                        break;
                    default: throw new FormatException("Unknown Lenia parameter.");
                }
            });
            if (array) reader.Expect(']');
            if (radius == null || mu == null || sigma == null || t == null || weights == null ||
                kernel == null || growth == null)
                throw new FormatException("Expected R, m, s, T, b, kn and gn.");
            // Chan uses kernel 4 in the discarded Conway section. Validate the remaining
            // parameters against the same bounds without enabling that kernel in Classic.
            if (excluded && kernel == 4) kernel = 1;
            return new LeniaRule(radius.Value, mu.Value, sigma.Value, t.Value, weights, kernel.Value, growth.Value);
        }

        internal static (string Code, string Name, string CName, LeniaRule? Rule, string? Cells)
            ReadRecord(JsonInput reader, bool excluded)
        {
            string code = "", name = "", cname = "";
            LeniaRule? rule = null;
            string? cells = null;
            Fields(reader, field =>
            {
                switch (field)
                {
                    case "code": code = Text(reader); break;
                    case "name": name = Text(reader); break;
                    case "cname": cname = Text(reader); break;
                    case "params": rule = ReadRule(reader, excluded); break;
                    case "cells":
                        bool array = reader.Take('[');
                        cells = Text(reader);
                        if (array) reader.Expect(']');
                        break;
                    default: throw new FormatException("Unknown Lenia field.");
                }
            });
            return (code, name, cname, rule, cells);
        }

        private static LeniaSpecimen? ReadRow(JsonInput reader, List<string> names, List<string> cnames,
            int budget, bool excluded)
        {
            var (code, name, cname, rule, cells) = ReadRecord(reader, excluded);
            if (code.StartsWith(">", StringComparison.Ordinal))
            {
                if (rule != null || cells != null || name.Length == 0 ||
                    !int.TryParse(code.AsSpan(1), NumberStyles.None, CultureInfo.InvariantCulture, out int level) ||
                    code != ">" + level.ToString(CultureInfo.InvariantCulture) ||
                    level < 1 || level > MaxHeadings || level > names.Count + 1)
                    throw new FormatException("Expected a named, consecutive >1 to >16 heading without params or cells.");
                names.RemoveRange(level - 1, names.Count - level + 1);
                cnames.RemoveRange(level - 1, cnames.Count - level + 1);
                names.Add(name);
                cnames.Add(cname);
                return null;
            }
            if (rule == null || cells == null) throw new FormatException("Expected Lenia params and cells.");
            try { return new LeniaSpecimen(rule, cells, code, name, cname, maxCells: budget); }
            catch (FormatException e) { throw new FormatException("cells: " + e.Message, e); }
        }

        internal static byte[] Asset(string file)
        {
            using var stream = typeof(LeniaCatalog).Assembly.GetManifestResourceStream("HeatonLife.Lenia.Data." + file)
                ?? throw new InvalidDataException($"Missing Lenia asset {file}.");
            if (stream.Length > MaxInputBytes) throw new InvalidDataException($"Oversized Lenia asset {file}.");
            using var data = new MemoryStream();
            stream.CopyTo(data);
            return data.ToArray();
        }

        private sealed class Entry
        {
            internal string Id = "", CropDigest = "";
            internal int Index = -1;
            internal int Width, Height;
            internal string[] Taxonomy = Array.Empty<string>();
        }

        private sealed class Inventory
        {
            internal string Revision = "", Digest = "";
            internal LeniaCollection Collection = null!;
            internal readonly Dictionary<string, LeniaSpecimen> ByCrop = new Dictionary<string, LeniaSpecimen>();
        }

        // Only the embedded, revision-pinned files can reach these readers. The manifest maps
        // persistent IDs to source rows, excluding headings, SmoothLife and Conway examples.
        private static Dictionary<int, Entry> ReadManifest(Inventory inventory)
        {
            var reader = new JsonInput(Utf8.GetString(Asset("manifest.json")), "Lenia manifest");
            var rows = new Dictionary<int, Entry>();
            int schema = 0;
            reader.Object(key =>
            {
                switch (key)
                {
                    case "schema": schema = Int(reader); break;
                    case "revision": inventory.Revision = reader.String(); break;
                    case "sha256": inventory.Digest = reader.String(); break;
                    case "entries":
                        reader.Expect('[');
                        do
                        {
                            var entry = new Entry();
                            reader.Object(field =>
                            {
                                switch (field)
                                {
                                    case "id": entry.Id = reader.String(); break;
                                    case "cells_sha256": entry.CropDigest = reader.String(); break;
                                    case "source_index": entry.Index = Int(reader); break;
                                    case "width": entry.Width = Int(reader); break;
                                    case "height": entry.Height = Int(reader); break;
                                    case "taxonomy":
                                        var taxonomy = new List<string>();
                                        reader.Expect('[');
                                        do { taxonomy.Add(reader.String()); } while (reader.Take(','));
                                        reader.Expect(']');
                                        entry.Taxonomy = taxonomy.ToArray();
                                        break;
                                    default: reader.SkipValue(); break;
                                }
                            });
                            if (rows.Count >= MaxRecords || entry.Id.Length == 0 || entry.Index < 0 || entry.CropDigest.Length != 64)
                                throw new InvalidDataException("Invalid Lenia manifest entry.");
                            rows.Add(entry.Index, entry);
                        } while (reader.Take(','));
                        reader.Expect(']');
                        break;
                    default: reader.SkipValue(); break;
                }
            });
            reader.End();
            if (schema != 1 || rows.Count == 0 || inventory.Revision.Length == 0)
                throw new InvalidDataException("Invalid Lenia manifest.");
            return rows;
        }

        internal static string Digest(byte[] bytes, int offset = 0, int? count = null)
        {
            using var sha = SHA256.Create();
            return BitConverter.ToString(sha.ComputeHash(bytes, offset, count ?? bytes.Length - offset))
                .Replace("-", "").ToLowerInvariant();
        }

        private static Inventory Load()
        {
            var inventory = new Inventory();
            var rows = ReadManifest(inventory);
            byte[] bytes = Asset("animals.json");
            if (Digest(bytes) != inventory.Digest) throw new InvalidDataException("Incorrect Lenia catalog digest.");

            inventory.Collection = Parse(Utf8.GetString(bytes), false, default, rows, inventory.Revision);
            if (inventory.Collection.Entries.Count != rows.Count)
                throw new InvalidDataException("Incomplete Lenia catalog.");
            // The pinned manifest already identifies each decoded crop. Index those hashes
            // without forcing all 530 Lazy crops or allocating another copy of each plane.
            foreach (var record in inventory.Collection.Entries)
                inventory.ByCrop.Add(rows[record.SourceIndex].CropDigest, record);
            return inventory;
        }
    }
}
