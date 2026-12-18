using System;
using System.Collections.Generic;

namespace HeatonLife.Lenia.IO
{
    /// <summary>An immutable, source-ordered Classic collection (spec/lenia-catalog.md).</summary>
    public sealed class LeniaCollection
    {
        private readonly Dictionary<string, LeniaSpecimen> byId = new Dictionary<string, LeniaSpecimen>(StringComparer.Ordinal);

        public IReadOnlyList<LeniaSpecimen> Entries { get; }

        /// <summary>Records in the SmoothLife and Conway sections. Headings are never counted.</summary>
        public int SkippedCount { get; }

        internal LeniaCollection(List<LeniaSpecimen> entries, int skippedCount)
        {
            Entries = entries.AsReadOnly();
            SkippedCount = skippedCount;
            foreach (var entry in entries) byId.Add(entry.Id, entry);
        }

        /// <summary>Look up an exact ID. Unknown IDs throw KeyNotFoundException.</summary>
        public LeniaSpecimen Get(string id) => byId[id];

        /// <summary>Case-insensitive substring search in source order, retaining duplicate codes.</summary>
        public IReadOnlyList<LeniaSpecimen> Search(string query)
        {
            if (query == null) throw new ArgumentNullException(nameof(query));
            var matches = new List<LeniaSpecimen>();
            string term = query.Trim();
            bool Match(string value) => value.IndexOf(term, StringComparison.OrdinalIgnoreCase) >= 0;
            foreach (var specimen in Entries)
            {
                bool found = Match(specimen.Id) || Match(specimen.Code) || Match(specimen.Name) || Match(specimen.CName);
                for (int i = 0; !found && i < specimen.Taxonomy.Count; ++i)
                    found = Match(specimen.Taxonomy[i]) || Match(specimen.TaxonomyCNames[i]);
                if (found) matches.Add(specimen);
            }
            return matches.AsReadOnly();
        }
    }
}
