using System;
using System.Buffers.Text;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;

namespace HeatonLife.Planet
{
    // Only the checkpoint and catalog grammars use this reader. Records dispatch straight to
    // typed fields: no reflection, dynamic code generation or per-number JSON object tree.
    internal sealed class PlanetJsonReader
    {
        private readonly string text;
        private int offset;

        internal PlanetJsonReader(Stream input)
        {
            using var reader = new StreamReader(input, new UTF8Encoding(false, true), true, 8192, true);
            text = reader.ReadToEnd();
        }

        private PlanetJsonReader(string json) => text = json;

        // Only portable recipes have this bound. Catalogs and full research snapshots
        // use the original stream constructor. The caller supplies decompressed bytes.
        internal static PlanetJsonReader ForReplay(Stream input)
        {
            if (input == null) throw new ArgumentNullException(nameof(input));
            const int limit = PlanetsSession.MaxReplayBytes;
            using var buffer = new MemoryStream();
            var block = new byte[8192];
            int depth = 0;
            bool quoted = false, escaped = false;
            while (true)
            {
                int remaining = limit - (int)buffer.Length;
                int count = input.Read(block, 0, Math.Min(block.Length, remaining + 1));
                if (count == 0) break;
                if (count > remaining) throw new InvalidDataException(PlanetsSession.ReplayTooLarge);
                // JSON delimiters are single bytes in UTF-8. Ignore escaped quotes and
                // delimiters in strings, even when an escape spans two reads.
                for (int i = 0; i < count; i++)
                {
                    byte c = block[i];
                    if (escaped) escaped = false;
                    else if (quoted && c == '\\') escaped = true;
                    else if (c == '"') quoted = !quoted;
                    else if (!quoted && (c == '{' || c == '['))
                    {
                        if (++depth > PlanetsSession.MaxReplayDepth)
                            throw new InvalidDataException("The planet replay exceeds 64 levels of JSON nesting.");
                    }
                    else if (!quoted && (c == '}' || c == ']') && --depth < 0)
                        throw new InvalidDataException("Unexpected closing delimiter in planet replay.");
                }
                buffer.Write(block, 0, count);
            }
            byte[] bytes = buffer.GetBuffer();
            int length = (int)buffer.Length;
            int start = length >= 3 && bytes[0] == 0xef && bytes[1] == 0xbb && bytes[2] == 0xbf ? 3 : 0;
            try
            {
                return new PlanetJsonReader(new UTF8Encoding(false, true).GetString(bytes, start, length - start));
            }
            catch (DecoderFallbackException ex)
            {
                throw new InvalidDataException("The planet replay must be UTF-8 JSON.", ex);
            }
        }

        // For catalog import, recognize a reordered top-level tag without constructing
        // a dictionary, an array or a boxed number for each surveyed region.
        internal bool HasReplayTag(bool includeRetired)
        {
            bool found = false;
            Object(key =>
            {
                if ((key == "format" || (includeRetired && key == "schema")) && Peek() == '"')
                {
                    string tag = String();
                    found |= key == "format"
                        ? tag.StartsWith("heaton-planets-", StringComparison.Ordinal) ||
                          tag.StartsWith("heaton-formation-", StringComparison.Ordinal)
                        : tag.StartsWith("heaton-planet/", StringComparison.Ordinal);
                }
                else SkipValue();
            });
            End();
            return found;
        }

        private void SkipValue()
        {
            switch (Peek())
            {
                case '{': Object(_ => SkipValue()); break;
                case '[':
                    Expect('[');
                    if (Take(']')) break;
                    do { SkipValue(); } while (Take(','));
                    Expect(']');
                    break;
                case '"': String(); break;
                case 'n': Null(); break;
                case 't':
                case 'f': Boolean(); break;
                default: Number(); break;
            }
        }

        private FormatException Invalid(string expected) =>
            new FormatException($"Planet JSON at character {offset}: expected {expected}.");

        private char Peek()
        {
            while (offset < text.Length)
            {
                char c = text[offset];
                if (c != ' ' && c != '\t' && c != '\n' && c != '\r') return c;
                offset++;
            }
            return '\0';
        }

        private bool Take(char value)
        {
            if (Peek() != value) return false;
            offset++;
            return true;
        }

        private void Expect(char value)
        {
            if (!Take(value)) throw Invalid(value.ToString());
        }

        internal void End()
        {
            Peek();
            if (offset != text.Length) throw Invalid("end of document");
        }

        private void Literal(string token)
        {
            Peek();
            if (offset + token.Length > text.Length ||
                !text.AsSpan(offset, token.Length).SequenceEqual(token.AsSpan()))
                throw Invalid(token);
            offset += token.Length;
        }

        internal bool Null()
        {
            if (Peek() != 'n') return false;
            Literal("null");
            return true;
        }

        internal bool Boolean()
        {
            if (Peek() == 't') { Literal("true"); return true; }
            Literal("false");
            return false;
        }

        internal string String()
        {
            Expect('"');
            int start = offset;
            StringBuilder? escaped = null;
            while (offset < text.Length)
            {
                char c = text[offset++];
                if (c == '"')
                {
                    if (escaped == null) return text.Substring(start, offset - start - 1);
                    return escaped.Append(text, start, offset - start - 1).ToString();
                }
                if (c < ' ') throw Invalid("escaped control character");
                if (c != '\\') continue;
                escaped ??= new StringBuilder();
                escaped.Append(text, start, offset - start - 1);
                if (offset == text.Length) throw Invalid("string escape");
                switch (text[offset++])
                {
                    case '"': escaped.Append('"'); break;
                    case '/': escaped.Append('/'); break;
                    case '\\': escaped.Append('\\'); break;
                    case 'b': escaped.Append('\b'); break;
                    case 'f': escaped.Append('\f'); break;
                    case 'n': escaped.Append('\n'); break;
                    case 'r': escaped.Append('\r'); break;
                    case 't': escaped.Append('\t'); break;
                    case 'u':
                        if (offset + 4 > text.Length ||
                            !ushort.TryParse(text.AsSpan(offset, 4), NumberStyles.AllowHexSpecifier,
                                             CultureInfo.InvariantCulture, out ushort hex)) throw Invalid("Unicode escape");
                        escaped.Append((char)hex);
                        offset += 4;
                        break;
                    default: throw Invalid("string escape");
                }
                start = offset;
            }
            throw Invalid("closing quote");
        }

        private bool Digit() => offset < text.Length && text[offset] >= '0' && text[offset] <= '9';

        private ReadOnlySpan<char> Number()
        {
            Peek();
            int start = offset;
            if (offset < text.Length && text[offset] == '-') offset++;
            if (!Digit()) throw Invalid("number");
            if (text[offset++] != '0') while (Digit()) offset++;
            if (offset < text.Length && text[offset] == '.')
            {
                offset++;
                if (!Digit()) throw Invalid("decimal digits");
                while (Digit()) offset++;
            }
            if (offset < text.Length && (text[offset] == 'e' || text[offset] == 'E'))
            {
                offset++;
                if (offset < text.Length && (text[offset] == '+' || text[offset] == '-')) offset++;
                if (!Digit()) throw Invalid("exponent");
                while (Digit()) offset++;
            }
            return text.AsSpan(start, offset - start);
        }

        internal long Integer()
        {
            if (!long.TryParse(Number(), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long value))
                throw Invalid("64-bit integer");
            return value;
        }

        internal double Real()
        {
            if (!double.TryParse(Number(), NumberStyles.Float, CultureInfo.InvariantCulture, out double value)
                || double.IsNaN(value) || double.IsInfinity(value)) throw Invalid("finite number");
            return value;
        }

        internal void Object(Action<string> field)
        {
            Expect('{');
            if (Take('}')) return;
            do
            {
                string key = String();
                Expect(':');
                field(key);
            } while (Take(','));
            Expect('}');
        }

        internal List<T> List<T>(Func<PlanetJsonReader, T> read)
        {
            var values = new List<T>();
            Expect('[');
            if (Take(']')) return values;
            do { values.Add(read(this)); } while (Take(','));
            Expect(']');
            return values;
        }
    }

    internal sealed class PlanetJsonWriter : IDisposable
    {
        private readonly Stream output;
        private readonly byte[] buffer = new byte[16 * 1024];
        private int used;
        private int? remaining;

        // Some older runtimes use 15 significant digits for unqualified general format.
        // Fall back to explicit 17-digit binary64 precision on those targets.
        private static readonly bool ShortestRoundTrips = SupportsShortestRoundTrip();

        private static bool SupportsShortestRoundTrip()
        {
            const double nextAfterOne = 1.0000000000000002;
            Span<byte> buffer = stackalloc byte[32];
            return Utf8Formatter.TryFormat(nextAfterOne, buffer, out int count)
                && Utf8Parser.TryParse(buffer.Slice(0, count), out double actual, out int read)
                && read == count && actual == nextAfterOne;
        }

        internal PlanetJsonWriter(Stream output, int? maxBytes = null)
        {
            this.output = output ?? throw new ArgumentNullException(nameof(output));
            remaining = maxBytes;
        }

        public void Dispose() => Flush();

        private void Flush()
        {
            if (used == 0) return;
            if (remaining.HasValue)
            {
                if (used > remaining.Value) throw new InvalidDataException(PlanetsSession.ReplayTooLarge);
                remaining -= used;
            }
            output.Write(buffer, 0, used);
            used = 0;
        }

        // All non-ASCII text goes through String; syntax and field-name tokens are ASCII.
        internal void Token(string token)
        {
            foreach (char c in token) Character(c);
        }

        internal void Character(char c)
        {
            if (used == buffer.Length) Flush();
            buffer[used++] = (byte)c;
        }

        internal void String(string value)
        {
            const string hex = "0123456789abcdef";
            Character('"');
            foreach (char c in value)
            {
                if (c == '"' || c == '\\')
                {
                    Character('\\');
                    Character(c);
                }
                else if (c < ' ' || c > '~')
                {
                    Token("\\u");
                    Character(hex[c >> 12]);
                    Character(hex[(c >> 8) & 15]);
                    Character(hex[(c >> 4) & 15]);
                    Character(hex[c & 15]);
                }
                else Character(c);
            }
            Character('"');
        }

        internal void Integer(long value)
        {
            if (buffer.Length - used < 21) Flush();
            if (!Utf8Formatter.TryFormat(value, buffer.AsSpan(used), out int size))
                throw new InvalidOperationException("Unable to format checkpoint integer.");
            used += size;
        }

        internal void Real(double value)
        {
            if (double.IsNaN(value) || double.IsInfinity(value)) throw new ArgumentException("Nonfinite checkpoint value.");
            // G without a precision emits a binary64 round-trip representation. Write it straight
            // into the stream buffer to avoid a UTF-16 rendering and a separate encoding pass.
            if (value == 0)
            {
                if (BitConverter.DoubleToInt64Bits(value) < 0) Character('-');
                Character('0');
                return;
            }
            if (buffer.Length - used < 32) Flush();
            if (ShortestRoundTrips)
            {
                if (!Utf8Formatter.TryFormat(value, buffer.AsSpan(used), out int size))
                    throw new InvalidOperationException("Unable to format checkpoint number.");
                used += size;
                return;
            }
            Span<char> digits = stackalloc char[32];
            if (!value.TryFormat(digits, out int length, "G17", CultureInfo.InvariantCulture))
                throw new InvalidOperationException("Unable to format checkpoint number.");
            for (int i = 0; i < length; i++) buffer[used++] = (byte)digits[i];
        }
    }

    // A meaningfully absent legacy field is different from a present null event measurement.
    // The same field table handles both input and output, including that wire distinction.
    internal sealed class PlanetJsonType<T>
    {
        internal readonly Func<PlanetJsonReader, T> Read;
        internal readonly Action<PlanetJsonWriter, T> Write;

        internal PlanetJsonType(Func<PlanetJsonReader, T> read, Action<PlanetJsonWriter, T> write) =>
            (Read, Write) = (read, write);
    }

    internal sealed class PlanetJsonRecord<T> where T : class, new()
    {
        private readonly Dictionary<string, int> indexes = new Dictionary<string, int>(StringComparer.Ordinal);
        private readonly List<Action<PlanetJsonReader, T>> readers = new List<Action<PlanetJsonReader, T>>();
        private readonly List<Func<PlanetJsonWriter, T, bool, bool>> writers = new List<Func<PlanetJsonWriter, T, bool, bool>>();
        private ulong required;

        internal void Field<V>(string name, PlanetJsonType<V> type, Func<T, V> get, Action<T, V> set,
                               bool requiredField = true, bool omitNull = false)
        {
            int index = readers.Count;
            if (index >= 64) throw new InvalidOperationException("Too many fields in planet schema record.");
            indexes.Add(name, index);
            if (requiredField) required |= 1UL << index;
            readers.Add((r, record) => set(record, type.Read(r)));
            string prefix = "\"" + name + "\":";
            writers.Add((w, record, first) =>
            {
                V value = get(record);
                if (omitNull && value is null) return first;
                if (!first) w.Character(',');
                w.Token(prefix);
                type.Write(w, value);
                return false;
            });
        }

        internal T Read(PlanetJsonReader reader)
        {
            var record = new T();
            ulong seen = 0;
            reader.Object(name =>
            {
                if (!indexes.TryGetValue(name, out int index))
                    throw new FormatException($"Unknown {typeof(T).Name} field '{name}'.");
                ulong bit = 1UL << index;
                if ((seen & bit) != 0) throw new FormatException($"Duplicate {typeof(T).Name} field '{name}'.");
                seen |= bit;
                readers[index](reader, record);
            });
            if ((seen & required) != required)
                foreach (var field in indexes)
                    if (((required & ~seen) & (1UL << field.Value)) != 0)
                        throw new FormatException($"Missing {typeof(T).Name} field '{field.Key}'.");
            return record;
        }

        internal void Write(PlanetJsonWriter writer, T record)
        {
            writer.Character('{');
            bool first = true;
            foreach (var field in writers) first = field(writer, record, first);
            writer.Character('}');
        }

        internal PlanetJsonType<T> Type => new PlanetJsonType<T>(Read, Write);
    }
}
