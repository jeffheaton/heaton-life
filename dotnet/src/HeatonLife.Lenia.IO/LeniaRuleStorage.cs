using System;
using System.Collections.Generic;
using System.IO;

namespace HeatonLife.Lenia.IO
{
    /// <summary>Native Classic metadata shared by worlds and selections. See spec/lenia-catalog.md.</summary>
    public static class LeniaRuleStorage
    {
        /// <summary>Preserve original fractions and the authoritative time parameter.</summary>
        public static Dictionary<string, object> Write(LeniaRule rule)
        {
            if (rule == null) throw new ArgumentNullException(nameof(rule));
            if (rule.IsExpanded)
            {
                var edges = new List<object>();
                foreach (var edge in rule.Interactions)
                {
                    edges.Add(new Dictionary<string, object>
                    {
                        ["source"] = edge.Source,
                        ["destination"] = edge.Destination,
                        ["radius_scale"] = edge.RadiusScale,
                        ["strength"] = edge.Strength,
                        ["mu"] = edge.Mu,
                        ["sigma"] = edge.Sigma,
                        ["weights"] = edge.WeightText,
                        ["kernel_id"] = edge.KernelId,
                        ["growth_id"] = edge.GrowthId
                    });
                }
                return new Dictionary<string, object>
                {
                    ["version"] = 2,
                    ["radius"] = rule.Radius,
                    [rule.HasExplicitDt ? "dt" : "T"] = rule.HasExplicitDt ? rule.Dt : rule.T,
                    ["channels"] = rule.Channels,
                    ["interactions"] = edges
                };
            }
            return new Dictionary<string, object>
            {
                ["version"] = 1,
                ["radius"] = rule.Radius,
                ["mu"] = rule.Mu,
                ["sigma"] = rule.Sigma,
                ["kernel_id"] = rule.KernelId,
                ["growth_id"] = rule.GrowthId,
                ["weights"] = rule.WeightText,
                [rule.HasExplicitDt ? "dt" : "T"] = rule.HasExplicitDt ? rule.Dt : rule.T,
            };
        }

        /// <summary>Read networks, version 1 or a legacy four-scalar rule. Never infer a selection's missing rule.</summary>
        public static LeniaRule Read(IReadOnlyDictionary<string, object> data)
        {
            if (data == null) throw new ArgumentNullException(nameof(data));

            double Number(string key, IReadOnlyDictionary<string, object>? record = null)
            {
                if ((record ?? data).TryGetValue(key, out var value))
                {
                    if (value is int i) return i;
                    if (value is long l) return l;
                    if (value is double d && double.IsFinite(d)) return d;
                }
                throw new InvalidDataException($"Expected a finite number for Lenia {key}.");
            }

            int Integer(string key, IReadOnlyDictionary<string, object>? record = null)
            {
                double value = Number(key, record);
                if (value != Math.Truncate(value) || value < int.MinValue || value > int.MaxValue)
                    throw new InvalidDataException($"Expected an integer for Lenia {key}.");
                return (int)value;
            }

            try
            {
                bool legacy = !data.ContainsKey("version");
                if (!legacy && Integer("version") == 2)
                {
                    if (data.Count != 5 || data.ContainsKey("T") == data.ContainsKey("dt") ||
                        !data.TryGetValue("interactions", out var list) || !(list is List<object> items) ||
                        items.Count < 1 || items.Count > 64)
                        throw new InvalidDataException("Invalid Lenia network.");
                    var edges = new List<LeniaInteraction>();
                    foreach (object item in items)
                    {
                        if (!(item is IReadOnlyDictionary<string, object> row) || row.Count != 9 ||
                            !row.TryGetValue("weights", out var bands) || !(bands is string text))
                            throw new InvalidDataException("Invalid Lenia interaction.");
                        edges.Add(new LeniaInteraction(Integer("source", row), Integer("destination", row),
                            Number("radius_scale", row), Number("mu", row), Number("sigma", row),
                            Number("strength", row), text, Integer("kernel_id", row), Integer("growth_id", row)));
                    }
                    var network = data.ContainsKey("T")
                        ? new LeniaRule(Integer("radius"), Number("T"), Integer("channels"), edges)
                        : LeniaRule.FromDt(Integer("radius"), Number("dt"), Integer("channels"), edges);
                    if (!network.IsExpanded) throw new InvalidDataException("Expected an expanded rule.");
                    return network;
                }
                if (!legacy && Integer("version") != 1)
                    throw new InvalidDataException("Unsupported Classic Lenia rule version.");
                int radius = Integer("radius");
                double mu = Number("mu"), sigma = Number("sigma");
                if (legacy && data.Count == 4)
                    return LeniaRule.FromDt(radius, mu, sigma, Number("dt"));
                if (legacy || data.Count != 8 || data.ContainsKey("T") == data.ContainsKey("dt") ||
                    !data.TryGetValue("weights", out var raw) || !(raw is string weights))
                    throw new InvalidDataException("Invalid Classic Lenia rule. Expected weights and exactly one of T and dt.");
                int kernel = Integer("kernel_id"), growth = Integer("growth_id");
                return data.ContainsKey("T")
                    ? new LeniaRule(radius, mu, sigma, Number("T"), weights, kernel, growth)
                    : LeniaRule.FromDt(radius, mu, sigma, Number("dt"), weights, kernel, growth);
            }
            catch (Exception e) when (e is FormatException || e is ArgumentException)
            {
                throw new InvalidDataException($"Invalid Classic Lenia rule. {e.Message}", e);
            }
        }
    }
}
