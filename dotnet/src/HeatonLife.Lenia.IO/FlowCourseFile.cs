using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;

namespace HeatonLife.Lenia.IO
{
    public sealed partial class FlowCourse
    {
        public const int MaxInputBytes = 64 * 1024 * 1024;
        private const int DigestSize = 32;
        private static readonly byte[] Magic = Encoding.ASCII.GetBytes("HCOURSE1");

        private long ArchiveSize
        {
            get
            {
                long size = Magic.Length + 6 * sizeof(int) + (Means.Count + Widths.Count) * sizeof(double) + DigestSize;
                foreach (var item in Cases) size += 4 * sizeof(int) + item.ByteCount;
                return size;
            }
        }

        /// <summary>Write the immutable specification and its complete Flow starts to an HCOURSE1 file.</summary>
        public byte[] Write()
        {
            var data = new byte[(int)ArchiveSize];
            using var stream = new MemoryStream(data, true);
            using var writer = new BinaryWriter(stream);
            writer.Write(Magic);
            writer.Write(Steps);
            writer.Write(Interaction);
            writer.Write(Objective == "progress" ? 0 : Objective == "robustness" ? 1 : 2);
            writer.Write(Means.Count);
            writer.Write(Widths.Count);
            writer.Write(Cases.Count);
            foreach (double value in Means) writer.Write(value);
            foreach (double value in Widths) writer.Write(value);
            foreach (var item in Cases)
            {
                writer.Write(item.Split == "train" ? 0 : item.Split == "held out" ? 1 : 2);
                writer.Write(item.TargetX);
                writer.Write(item.TargetY);
                writer.Write(item.ByteCount);
                item.Write(writer);
            }
            if (stream.Position != data.Length - DigestSize)
                throw new InvalidDataException("Unexpected Flow course length.");
            using var sha = SHA256.Create();
            writer.Write(sha.ComputeHash(data, 0, data.Length - DigestSize));
            return data;
        }

        /// <summary>Check the digest, split, geometry, reset fields and bounds before accepting a course.</summary>
        public static FlowCourse Read(byte[] data)
        {
            if (data == null) throw new ArgumentNullException(nameof(data));
            if (data.Length < Magic.Length + DigestSize || data.Length > MaxInputBytes ||
                !data.AsSpan(0, Magic.Length).SequenceEqual(Magic))
                throw new InvalidDataException("Invalid Flow course signature or length.");
            int payload = data.Length - DigestSize;
            using var sha = SHA256.Create();
            if (!data.AsSpan(payload).SequenceEqual(sha.ComputeHash(data, 0, payload)))
                throw new InvalidDataException("Incorrect Flow course checksum.");
            using var stream = new MemoryStream(data, 0, payload, false);
            using var reader = new BinaryReader(stream);
            try
            {
                stream.Position = Magic.Length;
                int steps = reader.ReadInt32(), interaction = reader.ReadInt32();
                string objective = reader.ReadInt32() switch
                {
                    0 => "progress",
                    1 => "robustness",
                    2 => "recovery",
                    _ => throw new InvalidDataException("Invalid Flow course objective.")
                };
                int nx = reader.ReadInt32(), ny = reader.ReadInt32(), count = reader.ReadInt32();
                if (nx < 1 || ny < 1 || (long)nx * ny > MaxCandidates || count < 2 || count > MaxCases)
                    throw new InvalidDataException("Invalid Flow course grid or case count.");
                var means = new double[nx];
                var widths = new double[ny];
                var cases = new FlowCourseCase[count];
                for (int i = 0; i < nx; i++) means[i] = reader.ReadDouble();
                for (int i = 0; i < ny; i++) widths[i] = reader.ReadDouble();
                for (int i = 0; i < count; i++)
                {
                    string split = reader.ReadInt32() switch
                    {
                        0 => "train",
                        1 => "held out",
                        2 => "stress",
                        _ => throw new InvalidDataException("Invalid Flow course split.")
                    };
                    int x = reader.ReadInt32(), y = reader.ReadInt32(), length = reader.ReadInt32();
                    if (length < 1 || length > LeniaExperiment.MaxInputBytes || length > payload - stream.Position)
                        throw new InvalidDataException("Invalid Flow course experiment length.");
                    cases[i] = FlowCourseCase.Read(reader.ReadBytes(length), split, x, y);
                }
                if (stream.Position != payload) throw new InvalidDataException("Trailing Flow course data.");
                return new FlowCourse(cases, steps, interaction, objective, means, widths);
            }
            catch (Exception e) when (e is ArgumentException || e is OverflowException ||
                e is EndOfStreamException || e is FormatException || e is InvalidOperationException)
            {
                throw new InvalidDataException("Invalid Flow course. " + e.Message, e);
            }
        }
    }
}
