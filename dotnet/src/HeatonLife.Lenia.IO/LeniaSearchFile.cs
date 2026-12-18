using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;

namespace HeatonLife.Lenia.IO
{
    /// <summary>
    /// Full-precision discovery archive and batch checkpoint shared with Python
    /// (spec/lenia-search.md). Call Write between batches, on the search owner.
    /// </summary>
    public static class LeniaSearchFile
    {
        public const int MaxInputBytes = 256 * 1024 * 1024;
        private const int DigestSize = 32;
        private const int TrialBytes = 108;
        private static readonly byte[] Magic = Encoding.ASCII.GetBytes("HSEARCH1");

        private static readonly byte[] Network = Encoding.ASCII.GetBytes("HSEARCH2");
        private static readonly byte[] Optimized = Encoding.ASCII.GetBytes("HSEARCH3");

        private static readonly byte[] Spatial = Encoding.ASCII.GetBytes("HSEARCH4");

        /// <summary>Save the frozen control once and each committed proposal with all of its trials.</summary>
        public static byte[] Write(LeniaSearch search)
        {
            if (search == null) throw new ArgumentNullException(nameof(search));
            var recipe = search.Recipe;
            byte[] software = Encoding.ASCII.GetBytes("HeatonLife.Core " + HeatonLifeVersion.Version);
            bool spatial = recipe.IsVolume || recipe.IsExtendedFlow;
            byte[] world = recipe.IsVolume ? LeniaVolumeFile.Write(recipe.CreateVolume()) :
                LeniaExperiment.Write(recipe.CreateWorld());
            int records = search.Results.Count;
            var options = recipe.Options;
            // A mutation never changes the number of rings.
            long recordSize = 52 + 8 * recipe.Rule.Interactions[recipe.Interaction].Weights.Count + TrialBytes * (1 + recipe.ValidationSeeds.Count);
            long size = 16 + software.Length + 4 + world.Length + (spatial ? 1 : 0)
                + (options != null ? 40 : spatial || recipe.Rule.IsExpanded ? 8 : 0) + 73 + 4 * recipe.ValidationSeeds.Count
                + records * recordSize + DigestSize;
            if (size > MaxInputBytes) throw Invalid("Archive exceeds 256 MiB.");
            var bytes = new byte[(int)size];
            using var stream = new MemoryStream(bytes, true);
            using var writer = new BinaryWriter(stream);
            writer.Write(spatial ? Spatial : options != null ? Optimized : recipe.Rule.IsExpanded ? Network : Magic);
            writer.Write(LeniaSearchRecipe.ScoringVersion);
            writer.Write(software.Length);
            writer.Write(software);
            writer.Write(world.Length);
            writer.Write(world);
            if (spatial) writer.Write(options != null);
            if (spatial || options != null || recipe.Rule.IsExpanded)
            {
                writer.Write(recipe.Channel);
                writer.Write(recipe.Interaction);
            }
            if (options != null)
            {
                writer.Write((int)options.Method);
                writer.Write((int)options.X);
                writer.Write((int)options.Y);
                writer.Write(options.Bins);
                writer.Write(options.Adaptive ? 1 : 0);
                writer.Write(options.Mover);
                writer.Write(options.Oscillator);
                writer.Write(options.Replicator);
            }
            writer.Write(recipe.Size);
            writer.Write(recipe.Horizon);
            writer.Write(recipe.Warmup);
            writer.Write(recipe.Interval);
            writer.Write((int)recipe.Objective);
            writer.Write(recipe.Rounds);
            writer.Write(recipe.BatchSize);
            writer.Write(recipe.Seed);
            writer.Write(recipe.MutateCells);
            writer.Write(recipe.MuMin);
            writer.Write(recipe.MuMax);
            writer.Write(recipe.SigmaMin);
            writer.Write(recipe.SigmaMax);
            writer.Write(recipe.ValidationSeeds.Count);
            foreach (uint seed in recipe.ValidationSeeds) writer.Write(seed);
            writer.Write(records);
            for (int i = 0; i < records; i++)
            {
                var result = search.Results[i];
                var candidate = result.Candidate;
                writer.Write(i);
                writer.Write(candidate.ParentId);
                writer.Write(candidate.EditIndex);
                writer.Write(candidate.EditValue);
                writer.Write(result.Rule.Radius);
                var selected = result.Rule.Interactions[recipe.Interaction];
                writer.Write(selected.Mu);
                writer.Write(selected.Sigma);
                writer.Write(result.Rule.Dt);
                writer.Write(selected.Weights.Count);
                foreach (double weight in selected.Weights) writer.Write(weight);
                foreach (var trial in result.Runs) WriteTrial(writer, trial);
            }
            if (stream.Position != bytes.Length - DigestSize)
                throw Invalid("Unexpected checkpoint length.");
            using var sha = SHA256.Create();
            writer.Write(sha.ComputeHash(bytes, 0, bytes.Length - DigestSize));
            return bytes;
        }

        private static void WriteTrial(BinaryWriter writer, LeniaEvidence e)
        {
            writer.Write(e.MeanArea);
            writer.Write(e.Speed);
            writer.Write(e.Path);
            writer.Write(e.Directionality);
            writer.Write(e.FinalMass);
            writer.Write(e.FinalPeak);
            writer.Write(e.FinalArea);
            writer.Write(e.FinalBodies);
            writer.Write(e.Confidence);
            writer.Write(e.Period);
            writer.Write(e.MinMass);
            writer.Write(e.MaxMass);
            writer.Write(e.Localization);
            writer.Write(e.EverExtinct);
            writer.Write(e.EverRunaway);
            writer.Write(e.Uniform);
            writer.Write(e.Replicated);
            writer.Write(e.Score);
        }

        /// <summary>Verify the checksum, geometry, recipe and lineage before publishing a search.</summary>
        public static LeniaSearch Read(byte[] data) => Read(data, out _);

        /// <summary>Also return the application version that last saved this archive.</summary>
        public static LeniaSearch Read(byte[] data, out string software) => Read(data, out software, long.MaxValue);

        /// <summary>Apply a device memory budget when opening the embedded Expanded Lenia control.</summary>
        public static LeniaSearch Read(byte[] data, long maxWorkspaceBytes) => Read(data, out _, maxWorkspaceBytes);

        private static LeniaSearch Read(byte[] data, out string software, long maxWorkspaceBytes)
        {
            if (data == null) throw new ArgumentNullException(nameof(data));
            if (data.Length < Magic.Length + DigestSize || data.Length > MaxInputBytes ||
                (!data.AsSpan(0, Magic.Length).SequenceEqual(Magic) && !data.AsSpan(0, Magic.Length).SequenceEqual(Network) &&
                !data.AsSpan(0, Magic.Length).SequenceEqual(Optimized) && !data.AsSpan(0, Magic.Length).SequenceEqual(Spatial)))
                throw Invalid("Invalid signature or length.");
            int payload = data.Length - DigestSize;
            using var sha = SHA256.Create();
            if (!data.AsSpan(payload).SequenceEqual(sha.ComputeHash(data, 0, payload)))
                throw Invalid("Invalid checksum.");
            using var stream = new MemoryStream(data, 0, payload, false);
            using var reader = new BinaryReader(stream);
            try
            {
                stream.Position = Magic.Length;
                int Number() => reader.ReadInt32();
                if (Number() != LeniaSearchRecipe.ScoringVersion) throw Invalid("Unsupported scoring version.");
                int length = Number();
                if (length < 1 || length > 128) throw Invalid("Invalid producer length.");
                byte[] ascii = reader.ReadBytes(length);
                foreach (byte c in ascii)
                    if (c < 32 || c > 126) throw Invalid("Invalid producer.");
                software = Encoding.ASCII.GetString(ascii);
                length = Number();
                if (length < 1 || length > LeniaExperiment.MaxInputBytes || length > payload - stream.Position)
                    throw Invalid("Invalid control length.");
                bool spatial = data.AsSpan(0, Magic.Length).SequenceEqual(Spatial);
                bool network = data.AsSpan(0, Magic.Length).SequenceEqual(Network);
                bool optimized = data.AsSpan(0, Magic.Length).SequenceEqual(Optimized);
                byte[] raw = reader.ReadBytes(length);
                LeniaVolume? volume = null;
                LeniaBase? control = null;
                if (spatial && LeniaVolumeFile.IsVolume(raw))
                {
                    volume = LeniaVolumeFile.Read(raw, maxWorkspaceBytes);
                    if (volume.StartGeneration != volume.Generation || !volume.State.SequenceEqual(volume.CopyStart()))
                        throw Invalid("The volume must reset to the captured field.");
                }
                else
                {
                    control = LeniaExperiment.Read(raw, LeniaSpecimen.MaxCells, maxWorkspaceBytes).World;
                    if (spatial != (control is FlowLenia { IsExtended: true }) ||
                        (!spatial && !optimized && network != control.Rule.IsExpanded))
                        throw Invalid("Control version mismatch.");
                    if (control.StartGeneration != control.Generation || !control.State.SequenceEqual(control.CopyStart()) ||
                        (control is FlowLenia flow && flow.IsExtended && !flow.MatchesStart))
                        throw Invalid("The control must reset to the captured state.");
                }
                if (spatial) optimized = Flag(reader);
                bool selected = spatial || network || optimized;
                int channel = selected ? Number() : 0, interaction = selected ? Number() : 0;
                LeniaSearchOptions? options = null;
                if (optimized)
                {
                    var method = (LeniaSearchMethod)Number();
                    var x = (LeniaDescriptor)Number();
                    var y = (LeniaDescriptor)Number();
                    int bins = Number(), adaptive = Number();
                    if (adaptive != 0 && adaptive != 1) throw Invalid("Invalid adaptive flag.");
                    options = new LeniaSearchOptions(method, x, y, bins, adaptive == 1, Number(), Number(), Number());
                }
                int size = Number(), horizon = Number(), warmup = Number(), interval = Number();
                var objective = (LeniaObjective)Number();
                int rounds = Number(), batch = Number();
                uint seed = reader.ReadUInt32();
                bool mutate = Flag(reader);
                double muMin = Real(reader), muMax = Real(reader);
                double sigmaMin = Real(reader), sigmaMax = Real(reader);
                int seeds = Number();
                if (seeds < 0 || seeds > 32) throw Invalid("Invalid validation count.");
                var validation = new uint[seeds];
                for (int i = 0; i < seeds; i++) validation[i] = reader.ReadUInt32();
                var recipe = volume != null
                    ? new LeniaSearchRecipe(volume, options, size, horizon, warmup, interval, objective, rounds,
                        batch, seed, mutate, muMin, muMax, sigmaMin, sigmaMax, validation, channel, interaction)
                    : new LeniaSearchRecipe(control!, options, size, horizon, warmup, interval, objective, rounds,
                        batch, seed, mutate, muMin, muMax, sigmaMin, sigmaMax, validation, channel, interaction);
                if (spatial) recipe.WorkerLimit(1, maxWorkspaceBytes);
                int count = Number();
                long recordSize = 52 + 8 * recipe.Rule.Interactions[recipe.Interaction].Weights.Count + TrialBytes * (1 + seeds);
                if (count < 0 || count > recipe.Total || recordSize * count != payload - stream.Position)
                    throw Invalid("Invalid candidate count or file length.");

                // Parent selection depends on the population at the last completed batch.
                // Regenerate proposals from that boundary, never re-evaluate fitness on import.
                var search = LeniaSearch.Restore(recipe, count, candidate =>
                {
                    if (Number() != candidate.Id || Number() != candidate.ParentId || Number() != candidate.EditIndex)
                        throw Invalid("Invalid candidate lineage.");
                    Match(reader, candidate.EditValue);
                    var rule = candidate.Rule;
                    if (Number() != rule.Radius) throw Invalid("Unexpected radius.");
                    var selected = rule.Interactions[recipe.Interaction];
                    Match(reader, selected.Mu);
                    Match(reader, selected.Sigma);
                    Match(reader, rule.Dt);
                    if (Number() != selected.Weights.Count) throw Invalid("Unexpected ring count.");
                    foreach (double weight in selected.Weights) Match(reader, weight);
                    var runs = new LeniaEvidence[seeds + 1];
                    for (int i = 0; i < runs.Length; i++) runs[i] = ReadTrial(reader);
                    return runs;
                });
                if (stream.Position != payload) throw Invalid("Trailing data.");
                return search;
            }
            catch (Exception e) when (e is ArgumentException || e is OverflowException ||
                e is EndOfStreamException || e is InvalidOperationException || e is FormatException)
            {
                throw new InvalidDataException("Invalid Lenia search. " + e.Message, e);
            }
        }

        private static InvalidDataException Invalid(string reason) =>
            new InvalidDataException("Invalid Lenia search. " + reason);

        private static bool Flag(BinaryReader reader) => reader.ReadByte() switch
        {
            0 => false,
            1 => true,
            _ => throw Invalid("Invalid flag.")
        };

        private static double Real(BinaryReader reader)
        {
            double value = reader.ReadDouble();
            return double.IsFinite(value) ? value : throw Invalid("Nonfinite value.");
        }

        private static void Match(BinaryReader reader, double value)
        {
            if (Real(reader) != value) throw Invalid("Proposal does not match the recipe.");
        }

        private static LeniaEvidence ReadTrial(BinaryReader reader) => new LeniaEvidence(
            Real(reader), Real(reader), Real(reader), Real(reader), Real(reader), Real(reader),
            reader.ReadInt32(), reader.ReadInt32(), Real(reader), Real(reader), Real(reader),
            Real(reader), Real(reader), Flag(reader), Flag(reader), Flag(reader), Flag(reader), Real(reader));
    }
}
