using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsFoodWeb
    {
        // A track belongs to one ecological population and incarnation. Start with an
        // empty center founded from one bank alone. Simultaneous movement never carries
        // newcomers over two edges in one tick, and mixed origins cannot prove a route.
        private sealed partial class PassageWitness
        {
            internal int Birth, Source = -1, Incoming = -1, Leaving = -1;
            internal bool CanFound;
            internal readonly ImpactPopulation Body;
            internal readonly PlanetsSpeciesCrossing?[] Arrivals = new PlanetsSpeciesCrossing?[2];
            internal PassageWitness(ImpactPopulation body) => (Body, Birth) = (body, body.Population.Births);

            internal void Interrupt()
            {
                Source = Incoming = Leaving = -1;
                CanFound = false;
            }
        }

        // Once migrants have reached the far bank, their local survival is independent
        // of the structure they used. Multiple donors leave the source of establishment uncertain.
        private sealed partial class FarBankPopulation
        {
            internal readonly PlanetsCrossingWatch Watch;
            internal readonly PlanetsSpeciesCrossing Entry;
            internal readonly FoodWebPopulation Population;
            internal readonly int Birth;
            internal FarBankPopulation(PlanetsCrossingWatch watch, PlanetsSpeciesCrossing entry, FoodWebPopulation pop) =>
                (Watch, Entry, Population, Birth) = (watch, entry, pop, pop.Births);
        }

        private readonly HashSet<int> watchedBanks = new();
        private readonly Dictionary<(FoodWebPopulation population, int bank), PlanetsCrossingWatch?> bankDonors = new();
        private readonly List<FarBankPopulation> farBankPopulations = new();

        private void RefreshCrossings(int[]? transported = null)
        {
            if (earthworks == null) return;
            if (transported != null)
                for (int i = farBankPopulations.Count - 1; i >= 0; i--)
                {
                    var f = farBankPopulations[i];
                    if (!f.Watch.Aquatic && transported[f.Entry.ToRegion] != f.Entry.ToRegion)
                        farBankPopulations.RemoveAt(i);
                }
            foreach (var item in earthworks.Values)
            {
                var w = item.Watch;
                w.Open = (DepthAt(w.Region) > 0) == w.Aquatic &&
                    (DepthAt(w.BankA) > 0) == w.Aquatic && (DepthAt(w.BankB) > 0) == w.Aquatic;
                bool crustMoved = transported != null && !w.Aquatic &&
                    (transported[w.Region] != w.Region || transported[w.BankA] != w.BankA || transported[w.BankB] != w.BankB);
                if (!w.Open || crustMoved)
                    foreach (var witness in item.Witnesses.Values) witness.Interrupt();
            }
        }

        private PassageWitness? FindWitness(Earthwork work, FoodWebPopulation pop)
        {
            if (!work.Watch.Open) return null;
            if (work.Witnesses.TryGetValue(pop, out var previous) && previous.Birth == pop.Births)
                return previous.Body.Aquatic == work.Watch.Aquatic ? previous : null;
            foreach (var body in ImpactPopulations())
                if (body.Population == pop)
                {
                    var witness = new PassageWitness(body);
                    work.Witnesses[pop] = witness;
                    return body.Aquatic == work.Watch.Aquatic ? witness : null;
                }
            return null;
        }

        private bool VacantForPassage(FoodWebPopulation pop, int region) =>
            !pop.Present[region] && pop.Stock[region] < viableStock;

        private void ObservePassageTransfer(FoodWebPopulation pop, int from, int to)
        {
            if (earthworks!.TryGetValue(to, out var arrived) && FindWitness(arrived, pop) is PassageWitness receiver)
            {
                var w = arrived.Watch;
                int donor = from == w.BankA || from == w.BankB ? from : -2;
                if (receiver.Incoming == -1)
                {
                    receiver.Incoming = donor;
                    receiver.CanFound = donor >= 0 && VacantForPassage(pop, to) &&
                        VacantForPassage(pop, donor == w.BankA ? w.BankB : w.BankA);
                }
                else if (receiver.Incoming != donor) receiver.Incoming = -2;
            }
            PlanetsCrossingWatch? donorRoute = null;
            if (earthworks.TryGetValue(from, out var departed) && FindWitness(departed, pop) is PassageWitness sender &&
                sender.Source >= 0 && to == (sender.Source == departed.Watch.BankA ? departed.Watch.BankB : departed.Watch.BankA))
            {
                donorRoute = departed.Watch;
                if (VacantForPassage(pop, to)) sender.Leaving = to;
            }
            if (watchedBanks.Contains(to))
            {
                var key = (pop, to);
                if (!bankDonors.TryGetValue(key, out var previous) || previous == donorRoute)
                    bankDonors[key] = donorRoute;
                else bankDonors[key] = null;
            }
        }

        private PlanetsSpeciesCrossing PassageIdentity(PassageWitness witness, int from, int to)
        {
            var body = witness.Body;
            var row = new PlanetsSpeciesCrossing { Year = year, FromRegion = from, ToRegion = to, Group = body.Group, Name = body.Group };
            if (censusSlots.TryGetValue(body.Population, out var slot) && slot.Origin == witness.Birth && slot.Species.Count > 0)
            {
                if (slot.Species.Count == 1)
                {
                    var species = slot.Species[0];
                    row.SpeciesId = species.Id; row.Name = species.Name; row.Group = species.Group;
                }
                else
                {
                    var groups = new List<string>();
                    foreach (var species in slot.Species)
                        if (!groups.Contains(species.Group)) groups.Add(species.Group);
                    row.Group = string.Join(" / ", groups);
                    row.Name = row.Group + " (shared population)";
                }
            }
            else if (!body.Producer)
            {
                row.SpeciesId = CensusId(body);
                row.Name = body.Group + " #" + row.SpeciesId;
            }
            return row;
        }

        private static int CompareArrivals(PlanetsSpeciesCrossing a, PlanetsSpeciesCrossing b)
        {
            int order = a.Year.CompareTo(b.Year);
            if (order == 0) order = a.FromRegion.CompareTo(b.FromRegion);
            if (order == 0) order = a.ToRegion.CompareTo(b.ToRegion);
            if (order == 0) order = a.SpeciesId.CompareTo(b.SpeciesId);
            return order != 0 ? order : string.CompareOrdinal(a.Name, b.Name);
        }

        private void FinishPassages()
        {
            if (earthworks == null) return;
            foreach (var work in earthworks.Values)
            {
                var w = work.Watch;
                if (!w.Open) continue;
                foreach (var witness in work.Witnesses.Values)
                {
                    var pop = witness.Body.Population;
                    if (witness.Birth != pop.Births) { witness.Interrupt(); continue; }
                    if (witness.Leaving >= 0)
                    {
                        int direction = witness.Leaving == w.BankB ? 0 : 1;
                        var row = witness.Arrivals[direction];
                        if (row == null)
                        {
                            row = PassageIdentity(witness, witness.Source, witness.Leaving);
                            w.entries.Add(row);
                            w.entries.Sort(CompareArrivals);
                            witness.Arrivals[direction] = row;
                        }
                        if (row.EstablishedYear < 0 && bankDonors.TryGetValue((pop, witness.Leaving), out var donor) && donor == w)
                            farBankPopulations.Add(new FarBankPopulation(w, row, pop));
                    }
                    if (!pop.Present[w.Region]) witness.Source = -1;
                    else if (witness.Incoming != -1)
                    {
                        if (witness.CanFound && witness.Incoming >= 0) witness.Source = witness.Incoming;
                        else if (witness.Incoming != witness.Source) witness.Source = -1;
                    }
                    witness.Leaving = witness.Incoming = -1;
                    witness.CanFound = false;
                }
            }
            for (int i = farBankPopulations.Count - 1; i >= 0; i--)
            {
                var follow = farBankPopulations[i];
                int bank = follow.Entry.ToRegion;
                var pop = follow.Population;
                if (pop.Births != follow.Birth || !pop.Present[bank] ||
                    (bankDonors.TryGetValue((pop, bank), out var donor) && donor != follow.Watch))
                    farBankPopulations.RemoveAt(i);
                else if (pop.Established[bank])
                {
                    follow.Entry.EstablishedYear = year;
                    farBankPopulations.RemoveAt(i);
                }
            }
            bankDonors.Clear();
        }
    }
}
