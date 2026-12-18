using HeatonLife.Planet;

namespace PlanetsEarthComparison;

/// <summary>Uninterrupted years at Level 10, with and without handoffs between governments.</summary>
internal sealed class PlanetaryContinuity(long cutoff)
{
    private readonly Periods world = new();
    private readonly Dictionary<int, Periods> governments = new();
    private readonly HashSet<Periods> changed = new();
    private long pendingYear = -1;

    public void Observe(PlanetsSocietyChange change)
    {
        if (change.Level == change.PreviousLevel || (change.Level != 10 && change.PreviousLevel != 10))
            return;
        if (change.Year < pendingYear || change.Year < 0 || change.Year > cutoff)
            throw new InvalidDataException("Planetary observation outside the ordered history.");
        if (pendingYear != change.Year)
        {
            RecordYear();
            pendingYear = change.Year;
        }

        int id = change.Site.CivilizationId;
        if (!governments.TryGetValue(id, out var government))
        {
            government = new Periods();
            governments.Add(id, government);
        }
        changed.Add(government);
        int delta = change.Level == 10 ? 1 : -1;
        government.Sites += delta;
        world.Sites += delta;
    }

    // Count the year's final state so a same-year handoff never creates a false outage.
    private void RecordYear()
    {
        if (pendingYear < 0) return;
        world.Update(pendingYear);
        foreach (var government in changed)
            government.Update(pendingYear);
        changed.Clear();
    }

    public object Finish(PlanetsSnapshot snapshot)
    {
        RecordYear();
        var sites = snapshot.Settlements.Where(s => s.Inhabitants > 0 && s.CurrentLevel == 10)
            .CountBy(s => s.CivilizationId).ToDictionary();
        if (snapshot.AgeYears != cutoff || world.Sites != sites.Values.Sum()
            || governments.Any(g => g.Value.Sites != sites.GetValueOrDefault(g.Key)))
        {
            throw new InvalidDataException("Planetary history disagrees with the final settlement census.");
        }

        long current = world.Current(cutoff);
        return new
        {
            first = world.First,
            last = current > 0 ? cutoff : world.Last,
            years = world.Years + current,
            episodes = world.Episodes,
            longest = Math.Max(world.Longest, current),
            current,
            civ_longest = governments.Values.Select(g => Math.Max(g.Longest, g.Current(cutoff))).DefaultIfEmpty().Max(),
            civ_current = governments.Values.Select(g => g.Current(cutoff)).DefaultIfEmpty().Max()
        };
    }

    private sealed class Periods
    {
        private long? start;
        public int Sites { get; set; }
        public long? First { get; private set; }
        public long? Last { get; private set; }
        public int Episodes { get; private set; }
        public long Years { get; private set; }
        public long Longest { get; private set; }

        public long Current(long cutoff) => start is long first ? cutoff - first + 1 : 0;

        public void Update(long year)
        {
            if (Sites < 0)
                throw new InvalidDataException("Planetary history lost more settlements than it gained.");
            if (Sites > 0 && start == null)
            {
                First ??= year;
                start = year;
                Episodes++;
            }
            else if (Sites == 0 && start is long first)
            {
                Years += year - first;
                Longest = Math.Max(Longest, year - first);
                Last = year - 1;
                start = null;
            }
        }
    }
}
