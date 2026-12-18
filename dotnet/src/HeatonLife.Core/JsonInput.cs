using System;
using System.Globalization;
using System.Text;

namespace HeatonLife
{
    // Shared token reader. Callers own the input limits, binding and schema-specific checks.
    // SkipValue may recurse, so use it only on trusted assets or depth-checked input.
    internal class JsonInput
    {
        private readonly string text;
        private readonly string context;
        private int offset;

        internal JsonInput(string text, string context)
        {
            this.text = text;
            this.context = context;
        }

        internal void SkipValue()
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
            new FormatException($"{context} JSON at character {offset}: expected {expected}.");

        internal char Peek()
        {
            while (offset < text.Length)
            {
                char c = text[offset];
                if (c != ' ' && c != '\t' && c != '\n' && c != '\r') return c;
                offset++;
            }
            return '\0';
        }

        internal bool Take(char value)
        {
            if (Peek() != value) return false;
            offset++;
            return true;
        }

        internal void Expect(char value)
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

        internal ReadOnlySpan<char> Number()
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
    }
}
