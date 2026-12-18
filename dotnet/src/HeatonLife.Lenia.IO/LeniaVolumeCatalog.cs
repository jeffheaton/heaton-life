using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;

namespace HeatonLife.Lenia.IO
{
    /// <summary>Single-channel 3D catalog and Chan JSON interchange (spec/lenia-research.md).</summary>
    public static class LeniaVolumeCatalog
    {
        public const string Revision = "adfc542939266de7f4bb7ebb552e8499701ee107";
        public const string Sha256 = "e678520127af498c28f06398f7ff922cb39fb5f3688fe01e35c97588322cfe72";
        private static readonly Lazy<IReadOnlyList<LeniaVolumeSpecimen>> Catalog =
            new Lazy<IReadOnlyList<LeniaVolumeSpecimen>>(Load);
        public static IReadOnlyList<LeniaVolumeSpecimen> BuiltIn => Catalog.Value;

        public static LeniaVolumeSpecimen Get(string id)
        {
            foreach (var record in BuiltIn)
                if (record.Id == id) return record;
            throw new KeyNotFoundException("Unknown 3D Lenia specimen ID.");
        }

        private static IReadOnlyList<LeniaVolumeSpecimen> Load()
        {
            var raw = LeniaCatalog.Asset("animals3D.json");
            if (LeniaCatalog.Digest(raw) != Sha256) throw new InvalidDataException("Unexpected 3D catalog checksum.");
            var reader = new JsonInput(Encoding.UTF8.GetString(raw), "Lenia 3D");
            reader.Expect('[');
            var records = new List<LeniaVolumeSpecimen>();
            int index = 0;
            do
            {
                var (code, name, cname, rule, cells) = LeniaCatalog.ReadRecord(reader, false);
                if (rule != null && cells != null)
                    records.Add(new LeniaVolumeSpecimen(rule, cells, code, name, cname,
                        "chan3d-" + index.ToString("D3", CultureInfo.InvariantCulture), index));
                else if (!code.StartsWith(">", StringComparison.Ordinal))
                    throw new InvalidDataException("Missing 3D specimen.");
                ++index;
            } while (reader.Take(','));
            reader.Expect(']');
            reader.End();
            if (records.Count != 36) throw new InvalidDataException("Unexpected 3D inventory.");
            return records.AsReadOnly();
        }

        private static (string Code, string Name, string CName, LeniaRule Rule, string Cells) Parse(string json)
        {
            if (json == null) throw new ArgumentNullException(nameof(json));
            LeniaCatalog.CheckSize(json);
            var reader = new JsonInput(json, "Lenia 3D");
            reader.Take('\uFEFF');
            bool array = reader.Take('[');
            var (code, name, cname, rule, cells) = LeniaCatalog.ReadRecord(reader, false);
            if (array) reader.Expect(']');
            reader.End();
            if (rule == null || cells == null || code.StartsWith(">", StringComparison.Ordinal))
                throw new FormatException("Expected one Classic Lenia volume with params and cells.");
            return (code, name, cname, rule, cells);
        }

        /// <summary>Probe only the cells field. Always call Read to validate and decode the crop.</summary>
        public static bool IsVolume(string json)
        {
            try { return Parse(json).Cells.IndexOf('%') >= 0; }
            catch (Exception e) when (e is ArgumentException || e is FormatException || e is OverflowException)
            {
                return false;
            }
        }

        public static LeniaVolumeSpecimen Read(string json)
        {
            var (code, name, cname, rule, cells) = Parse(json);
            var specimen = new LeniaVolumeSpecimen(rule, cells, code, name, cname);
            foreach (var record in BuiltIn)
                if (record.Code == code && record.Name == name && record.CName == cname &&
                    record.Width == specimen.Width && record.Height == specimen.Height && record.Depth == specimen.Depth &&
                    record.Rule.Matches(rule) && record.Rule.T == rule.T && record.Cells.SequenceEqual(specimen.Cells))
                    return record;
            return specimen;
        }

        public static string Write(LeniaVolumeSpecimen specimen)
        {
            if (specimen == null) throw new ArgumentNullException(nameof(specimen));
            return LeniaCatalog.WriteRecord(specimen.Rule, specimen.Code, specimen.Name,
                specimen.CName, specimen.EncodeCells());
        }

        public static string Write(LeniaVolume world, int x, int y, int z, int width, int height, int depth)
        {
            string cells = LeniaVolumeSpecimen.EncodeSelection(world, x, y, z, width, height, depth);
            return LeniaCatalog.WriteRecord(world.Rule, "", "", "", cells);
        }
    }
}
