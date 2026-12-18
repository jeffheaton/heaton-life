using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace HeatonLife.Lenia.IO
{
    /// <summary>Chan's 2D network records. Use LeniaExperiment for lossless checkpoints.</summary>
    public static class LeniaExpanded
    {
        /// <summary>One pinned, original Chan specimen for each common arrangement.</summary>
        public static ClassicLenia Example(int channels = 3)
        {
            string file = channels switch
            {
                1 => "sample212.json",
                2 => "sample221.json",
                3 => "sample231.json",
                _ => throw new ArgumentOutOfRangeException(nameof(channels))
            };
            return Read(Encoding.UTF8.GetString(LeniaCatalog.Asset(file)));
        }

        /// <summary>Recognize a single supported network without creating a simulation.</summary>
        public static bool IsExpanded(string json)
        {
            if (string.IsNullOrWhiteSpace(json)) return false;
            try { return ReadSpecimen(json).Rule.IsExpanded; }
            catch (Exception ex) when (ex is FormatException || ex is ArgumentException || ex is OverflowException)
            {
                return false;
            }
        }

        public static ClassicLenia Read(string json, int width = 256, int height = 256) =>
            ReadSpecimen(json).CreateWorld(width, height);

        public static (LeniaRule Rule, double[] Cells, int Width, int Height, string Name) ReadCrop(string json)
        {
            var item = ReadSpecimen(json);
            return (item.Rule, item.DecodedCells(), item.Width, item.Height, item.Name);
        }

        /// <summary>Parse an ordered list of kernels and equally sized channel RLEs.</summary>
        public static LeniaSpecimen ReadSpecimen(string json)
        {
            if (json == null) throw new ArgumentNullException(nameof(json));
            LeniaCatalog.CheckSize(json);
            var input = new JsonInput(json.TrimStart('\uFEFF'), "Expanded Lenia");
            string code = "", name = "", cname = "";
            var planes = new List<string>();
            var edges = new List<LeniaInteraction>();
            int radius = 0;
            double time = 0;
            bool missingRoute = false;

            double Real() => LeniaRule.ParseNumber(input.Number().ToString());
            void ReadKernel()
            {
                if (edges.Count >= LeniaRule.MaxInteractions) throw new FormatException("Too many kernels.");
                int? r = null, kn = null, gn = null;
                double? t = null, mu = null, sigma = null;
                double scale = 1, strength = 1;
                int source = 0, destination = 0;
                string? weights = null;
                bool routed = false;
                LeniaCatalog.Fields(input, key =>
                {
                    switch (key)
                    {
                        case "R": r = LeniaCatalog.Int(input); break;
                        case "T": t = Real(); break;
                        case "m": mu = Real(); break;
                        case "s": sigma = Real(); break;
                        case "b": weights = LeniaCatalog.Text(input); break;
                        case "r": scale = Real(); break;
                        case "h": strength = Real(); break;
                        case "kn": kn = LeniaCatalog.Int(input); break;
                        case "gn": gn = LeniaCatalog.Int(input); break;
                        case "c":
                            input.Expect('[');
                            source = LeniaCatalog.Int(input);
                            input.Expect(',');
                            destination = LeniaCatalog.Int(input);
                            input.Expect(']');
                            routed = true;
                            break;
                        default: throw new FormatException($"Unsupported parameter '{key}'.");
                    }
                });
                if (!r.HasValue || !(t > 0) || weights == null || !kn.HasValue || !gn.HasValue ||
                    !mu.HasValue || !sigma.HasValue) throw new FormatException("Incomplete Lenia interaction.");
                // Chan uses the first T, including records whose later T values differ.
                if (edges.Count == 0) { radius = r.Value; time = t.Value; }
                if (radius != r.Value) throw new FormatException("Expected a common R.");
                missingRoute |= !routed;
                edges.Add(new LeniaInteraction(source, destination, scale, mu.Value, sigma.Value,
                    strength, weights, kn.Value, gn.Value));
            }

            LeniaCatalog.Fields(input, key =>
            {
                switch (key)
                {
                    case "code": code = LeniaCatalog.Text(input); break;
                    case "name": name = LeniaCatalog.Text(input); break;
                    case "cname": cname = LeniaCatalog.Text(input); break;
                    case "params":
                        input.Expect('[');
                        do { ReadKernel(); } while (input.Take(','));
                        input.Expect(']');
                        break;
                    case "cells":
                        if (input.Take('['))
                        {
                            do
                            {
                                if (planes.Count >= LeniaRule.MaxChannels) throw new FormatException("Too many channels.");
                                planes.Add(LeniaCatalog.Text(input));
                            } while (input.Take(','));
                            input.Expect(']');
                        }
                        else planes.Add(LeniaCatalog.Text(input));
                        break;
                    default: throw new FormatException($"Unsupported record field '{key}'.");
                }
            });
            input.End();
            if (code.StartsWith(">", StringComparison.Ordinal) || edges.Count == 0 || planes.Count == 0 ||
                (planes.Count > 1 && missingRoute))
                throw new FormatException("Expected a creature with explicit channel pairs.");
            var rule = new LeniaRule(radius, time, planes.Count, edges);
            return new LeniaSpecimen(rule, planes, code, name, cname);
        }

        /// <summary>Export the same rectangle of every plane, rounded to Chan's eight-bit precision.</summary>
        public static string Write(ClassicLenia world, (int X, int Y, int Width, int Height)? crop = null,
            string code = "", string name = "", string cname = "")
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            return Encode(world.Rule, c => LeniaSpecimen.EncodePlane(world, c, crop),
                code.Length == 0 ? world.Source?.Code ?? "" : code,
                name.Length == 0 ? world.Source?.Name ?? "" : name,
                cname.Length == 0 ? world.Source?.CName ?? "" : cname);
        }

        public static string WriteCells(LeniaRule rule, double[] planes, int width, int height,
            string name = "", string code = "", string cname = "")
        {
            if (rule == null) throw new ArgumentNullException(nameof(rule));
            if (planes == null || width < 1 || height < 1 || width > LeniaSpecimen.MaxSide ||
                height > LeniaSpecimen.MaxSide || (long)width * height * rule.Channels != planes.Length ||
                planes.Length > LeniaSpecimen.MaxCells)
                throw new ArgumentException("Expected one complete plane per channel.");
            int n = width * height;
            return Encode(rule, c => LeniaSpecimen.EncodeCells(planes.AsSpan(c * n, n), width, height), code, name, cname);
        }

        private static string Encode(LeniaRule rule, Func<int, string> plane, string code, string name, string cname)
        {
            if (code.StartsWith(">", StringComparison.Ordinal) || 1.0 / rule.T != rule.Dt)
                throw new FormatException("Cannot represent this code or time step in Chan JSON. Use a native save.");
            var json = new StringBuilder();
            LeniaCatalog.Metadata(json, code, name, cname);
            json.Append(",\"params\":[");
            var culture = CultureInfo.InvariantCulture;
            for (int i = 0; i < rule.Interactions.Count; i++)
            {
                if (i > 0) json.Append(',');
                var p = rule.Interactions[i];
                json.Append("{\"R\":").Append(rule.Radius.ToString(culture))
                    .Append(",\"T\":").Append(LeniaRule.FormatNumber(rule.T)).Append(",\"b\":");
                LeniaCatalog.Quote(json, p.WeightText);
                json.Append(",\"m\":").Append(LeniaRule.FormatNumber(p.Mu))
                    .Append(",\"s\":").Append(LeniaRule.FormatNumber(p.Sigma))
                    .Append(",\"kn\":").Append(p.KernelId.ToString(culture))
                    .Append(",\"gn\":").Append(p.GrowthId.ToString(culture))
                    .Append(",\"r\":").Append(LeniaRule.FormatNumber(p.RadiusScale))
                    .Append(",\"h\":").Append(LeniaRule.FormatNumber(p.Strength))
                    .Append(",\"c\":[").Append(p.Source.ToString(culture)).Append(',')
                    .Append(p.Destination.ToString(culture)).Append("]}");
            }
            json.Append("],\"cells\":[");
            for (int i = 0; i < rule.Channels; i++)
            {
                if (i > 0) json.Append(',');
                LeniaCatalog.Quote(json, plane(i));
            }
            return LeniaCatalog.Finish(json.Append("]}"));
        }
    }
}
