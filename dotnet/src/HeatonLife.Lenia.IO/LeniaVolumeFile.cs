using System;
using System.Collections.Generic;
using System.IO;
using static HeatonLife.Lenia.IO.LeniaExperiment;

namespace HeatonLife.Lenia.IO
{
    /// <summary>Version 4 .hlenia volumes with exact current and reset fields (spec/lenia-research.md).</summary>
    public static class LeniaVolumeFile
    {
        private const string Family = "lenia-classic-3d";

        /// <summary>Read only the manifest for import routing. Read validates both fields.</summary>
        public static bool IsVolume(byte[] bytes)
        {
            if (!HasSignature(bytes)) return false;
            try
            {
                var data = ReadManifest(bytes, out _, true);
                return Required<int>(data, "version") == 4 && Required<string>(data, "family") == Family;
            }
            catch (Exception e) when (e is FormatException || e is ArgumentException || e is OverflowException || e is InvalidDataException)
            {
                return false;
            }
        }

        public static LeniaVolume Read(byte[] bytes, long maxWorkspaceBytes = long.MaxValue)
        {
            if (bytes == null) throw new ArgumentNullException(nameof(bytes));
            try
            {
                var data = ReadManifest(bytes, out int offset, true);
                var fields = Required<Dictionary<string, object>>(data, "rule");
                if (Required<int>(data, "version") != 4 || Required<string>(data, "family") != Family ||
                    Required<uint>(data, "seed") != 0 || Required<int>(fields, "version") != 1)
                    throw new InvalidDataException("Expected a version 4 Classic Lenia volume.");
                var rule = LeniaRuleStorage.Read(fields);
                int width = Required<int>(data, "width"), height = Required<int>(data, "height");
                int depth = Required<int>(data, "depth");
                if (LeniaVolume.EstimateBytes(width, height, depth) > maxWorkspaceBytes)
                    throw new InvalidDataException("This Lenia volume exceeds the device memory budget.");
                int length = width * height * depth * sizeof(double);
                int generation = Required<int>(data, "generation");
                int startGeneration = Required<int>(data, "start_generation");
                if (generation < 0 || startGeneration < 0) throw new InvalidDataException("Invalid generation.");
                string id = "";
                if (data.ContainsKey("source_id"))
                {
                    id = Required<string>(data, "source_id");
                    if (id.Length == 0) throw new InvalidDataException("Empty volume source ID.");
                }
                VerifyFields(data, bytes, offset, length);
                var state = Samples(bytes.AsSpan(offset, length));
                var start = Samples(bytes.AsSpan(offset + length, length));
                ValidateCells("lenia-classic", state);
                var world = new LeniaVolume(width, height, depth, rule, start, startGeneration, id, maxWorkspaceBytes);
                world.SetState(state, generation);
                return world;
            }
            catch (Exception e) when (e is FormatException || e is ArgumentException || e is OverflowException)
            {
                throw new InvalidDataException($"Invalid Lenia volume. {e.Message}", e);
            }
        }

        public static byte[] Write(LeniaVolume world)
        {
            if (world == null) throw new ArgumentNullException(nameof(world));
            var data = new Dictionary<string, object>
            {
                ["version"] = 4,
                ["family"] = Family,
                ["width"] = world.Width,
                ["height"] = world.Height,
                ["depth"] = world.Depth,
                ["generation"] = world.Generation,
                ["start_generation"] = world.StartGeneration,
                ["seed"] = 0u,
                ["rule"] = LeniaRuleStorage.Write(world.Rule)
            };
            if (world.SourceId.Length != 0) data["source_id"] = world.SourceId;
            return WriteFields(data, StateCodec.Save(world), StateCodec.DoubleBytes(world.CopyStart()));
        }
    }
}
