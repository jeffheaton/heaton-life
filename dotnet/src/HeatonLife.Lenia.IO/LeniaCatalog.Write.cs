using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Threading;

namespace HeatonLife.Lenia.IO
{
    public static partial class LeniaCatalog
    {
        /// <summary>Write a single Chan object with the original crop, band text and T (spec/lenia-catalog.md).</summary>
        public static string Write(LeniaSpecimen specimen)
        {
            if (specimen == null) throw new ArgumentNullException(nameof(specimen));
            if (specimen.Rule.IsExpanded) return LeniaExpanded.WriteCells(specimen.Rule, specimen.DecodedCells(),
                specimen.Width, specimen.Height, specimen.Name, specimen.Code, specimen.CName);
            return WriteRecord(specimen.Rule, specimen.Code, specimen.Name, specimen.CName, specimen.EncodeCells());
        }

        /// <summary>
        /// Quantize a Classic field to eight bits without changing the live simulation. An optional
        /// crop gives the top-left column and row followed by the width and height, all in cells.
        /// Use a native save to retain the full precision, generation and reset point.
        /// </summary>
        public static string WriteWorld(ClassicLenia world, string code = "", string name = "", string cname = "",
            (int X, int Y, int Width, int Height)? crop = null)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            if (world.Rule.IsExpanded) return LeniaExpanded.Write(world, crop, code, name, cname);
            return WriteRecord(world.Rule, code, name, cname, LeniaSpecimen.EncodeWorld(world, crop));
        }

        /// <summary>Export a clipboard or Zoo selection, even when it is too small to run by itself.</summary>
        public static string WriteCells(LeniaRule rule, ReadOnlySpan<double> cells, int width, int height,
            string code = "", string name = "", string cname = "")
        {
            if (rule == null) throw new ArgumentNullException(nameof(rule));
            if (rule.IsExpanded) return LeniaExpanded.WriteCells(rule, cells.ToArray(), width, height, name, code, cname);
            return WriteRecord(rule, code, name, cname, LeniaSpecimen.EncodeCells(cells, width, height));
        }

        /// <summary>Write a Chan array, retaining source order and both names of each taxonomy heading.</summary>
        public static string WriteMany(IEnumerable<LeniaSpecimen> records, CancellationToken cancellationToken = default)
        {
            if (records == null) throw new ArgumentNullException(nameof(records));
            cancellationToken.ThrowIfCancellationRequested();
            var json = new StringBuilder("[");
            int rows = 0, remaining = MaxCatalogCells;
            LeniaSpecimen? previous = null;
            void BeginRow()
            {
                if (rows >= MaxRecords) throw new FormatException($"Lenia catalog exceeds {MaxRecords} rows.");
                if (rows++ > 0) json.Append(',');
            }

            foreach (var specimen in records)
            {
                cancellationToken.ThrowIfCancellationRequested();
                if (specimen == null) throw new ArgumentException("Missing Lenia specimen.", nameof(records));
                remaining -= specimen.Cells.Length;
                if (remaining < 0) throw new FormatException("Lenia catalog exceeds the decoded cell limit.");
                var names = specimen.Taxonomy;
                var cnames = specimen.TaxonomyCNames;
                int lastDepth = previous?.Taxonomy.Count ?? 0;
                if (names.Count > MaxHeadings || (names.Count > 0 && IsExcluded(names[0])))
                    throw new FormatException("Invalid Classic Lenia taxonomy.");
                int common = 0;
                while (common < names.Count && common < lastDepth && names[common] == previous!.Taxonomy[common] &&
                    cnames[common] == previous.TaxonomyCNames[common]) ++common;
                // Returning to a parent requires restating that heading to clear deeper levels.
                if (common == names.Count && common < lastDepth)
                {
                    if (common == 0) throw new FormatException("Cannot clear all headings inside a Chan catalog.");
                    --common;
                }
                for (int level = common; level < names.Count; ++level)
                {
                    if (string.IsNullOrEmpty(names[level])) throw new FormatException("Expected a named Lenia heading.");
                    BeginRow();
                    Metadata(json, ">" + (level + 1).ToString(CultureInfo.InvariantCulture), names[level], cnames[level]);
                    json.Append('}');
                }
                BeginRow();
                json.Append(Write(specimen));
                if (json.Length > MaxInputBytes) throw new FormatException("Lenia JSON exceeds 4 MiB.");
                previous = specimen;
            }
            cancellationToken.ThrowIfCancellationRequested();
            if (rows == 0) throw new FormatException("Expected at least one Classic Lenia specimen.");
            return Finish(json.Append(']'));
        }

        internal static string WriteRecord(LeniaRule rule, string code, string name, string cname, string cells)
        {
            if (code == null) throw new ArgumentNullException(nameof(code));
            if (code.StartsWith(">", StringComparison.Ordinal))
                throw new FormatException("Codes beginning with > are reserved for headings.");
            if (1.0 / rule.T != rule.Dt)
                throw new FormatException("Chan T cannot preserve this dt exactly. Use a native save.");
            var json = new StringBuilder();
            Metadata(json, code, name, cname);
            var invariant = CultureInfo.InvariantCulture;
            json.Append(",\"params\":{\"R\":").Append(rule.Radius.ToString(invariant))
                .Append(",\"T\":").Append(LeniaRule.FormatNumber(rule.T)).Append(",\"b\":");
            Quote(json, rule.WeightText);
            json.Append(",\"m\":").Append(LeniaRule.FormatNumber(rule.Mu))
                .Append(",\"s\":").Append(LeniaRule.FormatNumber(rule.Sigma))
                .Append(",\"kn\":").Append(rule.KernelId.ToString(invariant))
                .Append(",\"gn\":").Append(rule.GrowthId.ToString(invariant))
                .Append("},\"cells\":\"").Append(cells).Append("\"}");
            return Finish(json);
        }

        internal static void Metadata(StringBuilder json, string code, string name, string cname)
        {
            json.Append("{\"code\":");
            Quote(json, code);
            json.Append(",\"name\":");
            Quote(json, name);
            json.Append(",\"cname\":");
            Quote(json, cname);
        }

        internal static void Quote(StringBuilder json, string value)
        {
            if (value == null) throw new ArgumentNullException(nameof(value));
            json.Append('"');
            foreach (char c in value)
            {
                if (json.Length > MaxInputBytes) throw new FormatException("Lenia JSON exceeds 4 MiB.");
                if (c == '"' || c == '\\') json.Append('\\').Append(c);
                else if (c < ' ') json.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
                else json.Append(c);
            }
            json.Append('"');
        }

        internal static string Finish(StringBuilder json)
        {
            string result = json.ToString();
            CheckSize(result);
            return result;
        }
    }
}
