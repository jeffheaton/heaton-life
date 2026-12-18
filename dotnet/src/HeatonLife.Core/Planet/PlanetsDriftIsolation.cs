using System;
using System.Collections.Generic;

namespace HeatonLife.Planet
{
    public sealed partial class PlanetsFoodWeb
    {
        private readonly PlanetsDrift? drift;
        private readonly List<PlanetsIsolation> isolations = new List<PlanetsIsolation>();
        public IReadOnlyList<PlanetsIsolation> Isolations => isolations;
        public IEnumerable<PlanetsAnimal> TerrestrialAnimals
        {
            get
            {
                if (diversity != null)
                    foreach (var animal in diversity.Animals) yield return animal;
                if (inheritance != null)
                    foreach (var animal in inheritance.Animals)
                        if (animal.ParentSlot >= 0) yield return animal;
            }
        }

        private bool[]? oldLand;
        private int[]? previousComponent, currentComponent, searchQueue, parcelDestinations;
        private readonly List<IsolationWitnesses> pendingSplits = new List<IsolationWitnesses>();
        private sealed partial class IsolationWitnesses
        {
            internal readonly PlanetsAnimal Animal;
            internal readonly int Id;
            internal readonly List<int> Regions, Flooded;
            internal IsolationWitnesses(PlanetsAnimal animal, List<int> regions, List<int> flooded) =>
                (Animal, Id, Regions, Flooded) = (animal, animal.SpeciesId, regions, flooded);
        }

        // Account for water volume before and after moving the rock. A new sea with the same
        // inventory can have a different waterline when subcell relief moves across the grid.
        private double AdvanceDrift(int myr, double inventory)
        {
            var model = drift!;
            if (!model.Mobile) return WaterlineForInventory(inventory);
            bool observe = diversity?.HasLivingStock == true || inheritance?.HasLivingStock == true;
            if (observe)
            {
                double priorSea = Math.Max(waterline, WaterlineForInventory(inventory));
                oldLand ??= new bool[RegionCount];
                for (int i = 0; i < RegionCount; i++) oldLand[i] = elevation[i] >= priorSea;
            }
            if (earthworks != null) RestoreNaturalHeights();
            RemoveCraterMeans();
            int[]? destination = model.Advance(myr, elevation);
            RestoreCratersAfterDrift(destination);
            if (earthworks != null) OverlayEarthworks();
            double newSea = WaterlineForInventory(inventory);
            if (destination != null) TransportCrust(destination);
            stoneTrial?.RefreshRelief(elevation, neighbors);
            if (observe) PrepareIsolations(newSea, destination);
            return newSea;
        }

        private void LabelComponents(int[] labels)
        {
            searchQueue ??= new int[RegionCount];
            for (int root = 0; root < RegionCount; root++)
            {
                if (labels[root] != -2) continue;
                int head = 0, tail = 0;
                searchQueue[tail++] = root; labels[root] = root;
                while (head < tail)
                {
                    int at = searchQueue[head++];
                    foreach (int next in neighbors[at])
                    {
                        if (labels[next] != -2) continue;
                        labels[next] = root;
                        searchQueue[tail++] = next;
                    }
                }
            }
        }

        private void PrepareIsolations(double newSea, int[]? dest)
        {
            parcelDestinations = dest;
            var dry = oldLand!;
            bool flooded = false;
            for (int i = 0; i < RegionCount; i++)
                if (dry[i] && elevation[i] < newSea) { flooded = true; break; }
            if (!flooded) return;
            previousComponent ??= new int[RegionCount];
            currentComponent ??= new int[RegionCount];
            var old = previousComponent; var now = currentComponent;
            for (int i = 0; i < RegionCount; i++)
            {
                old[i] = dry[i] ? -2 : -1;
                now[i] = elevation[i] >= newSea ? -2 : -1;
            }
            LabelComponents(old);
            LabelComponents(now);
            // A real split retains dry geographic remnants in at least two disconnected pieces.
            var floodByOld = new SortedDictionary<int, List<int>>();
            for (int i = 0; i < RegionCount; i++)
                if (old[i] >= 0 && now[i] < 0)
                {
                    if (!floodByOld.TryGetValue(old[i], out var cells)) floodByOld.Add(old[i], cells = new List<int>());
                    cells.Add(i);
                }
            foreach (var animal in TerrestrialAnimals)
            {
                if (animal.SpeciesId <= 0 || animal.Population.Count < 2) continue;
                foreach (var island in floodByOld)
                {
                    var remnants = new HashSet<int>();
                    for (int i = 0; i < RegionCount; i++)
                        if (old[i] == island.Key && now[i] >= 0) remnants.Add(now[i]);
                    if (remnants.Count < 2) continue;
                    var occupied = new List<int>();
                    int first = -1; bool split = false;
                    // The stock has already traveled with the parcel, prior to this update's food web.
                    for (int i = 0; i < RegionCount; i++)
                    {
                        int r = dest == null ? i : dest[i];
                        if (old[i] != island.Key || now[r] < 0 || !remnants.Contains(now[r]) ||
                            !animal.Population.IsEstablished(r)) continue;
                        occupied.Add(r);
                        if (first < 0) first = now[r];
                        else if (first != now[r]) split = true;
                    }
                    if (split)
                    {
                        occupied.Sort();
                        pendingSplits.Add(new IsolationWitnesses(animal, occupied, island.Value));
                    }
                }
            }
        }

        private int CellDistance(int a, int b)
        {
            int dx = Math.Abs(a % Sectors - b % Sectors);
            return Math.Min(dx, Sectors - dx) + Math.Abs(a / Sectors - b / Sectors);
        }

        private int[] WalkingDistances(int start)
        {
            var result = new int[RegionCount];
            Array.Fill(result, -1);
            var queue = searchQueue!;
            int head = 0, tail = 0;
            queue[tail++] = start; result[start] = 0;
            while (head < tail)
            {
                int cell = queue[head++];
                foreach (int next in neighbors[cell])
                {
                    if (result[next] >= 0 || !oldLand![next]) continue;
                    result[next] = result[cell] + 1;
                    queue[tail++] = next;
                }
            }
            return result;
        }

        // Verify both populations also survived food, predation and dispersal for this interval.
        private void FinishIsolations()
        {
            foreach (var witnesses in pendingSplits)
            {
                var animal = witnesses.Animal;
                if (animal.SpeciesId != witnesses.Id) continue;
                var cells = witnesses.Regions; var components = currentComponent!;
                int first = -1, second = -1, best = int.MaxValue;
                for (int i = 0; i < cells.Count; i++)
                {
                    int a = cells[i];
                    if (!animal.Population.IsEstablished(a)) continue;
                    for (int j = i + 1; j < cells.Count; j++)
                    {
                        int b = cells[j];
                        if (components[a] == components[b] || !animal.Population.IsEstablished(b)) continue;
                        int distance = CellDistance(a, b);
                        if (distance >= best) continue;
                        best = distance; first = a; second = b;
                    }
                }
                if (first < 0) continue;
                int priorFirst = parcelDestinations == null ? first : Array.IndexOf(parcelDestinations, first);
                int priorSecond = parcelDestinations == null ? second : Array.IndexOf(parcelDestinations, second);
                var fromFirst = WalkingDistances(priorFirst);
                var fromSecond = WalkingDistances(priorSecond);
                int bridge = -1, score = int.MaxValue;
                foreach (int r in witnesses.Flooded)
                {
                    int a = fromFirst[r], b = fromSecond[r];
                    if (a < 0 || b < 0 || a + b != fromFirst[priorSecond]) continue;
                    int distance = Math.Max(a, b);
                    if (distance >= score) continue;
                    bridge = r; score = distance;
                }
                if (bridge < 0) continue;
                isolations.Add(new PlanetsIsolation(year, animal, first, second,
                    crustOrigin?[first] ?? first, crustOrigin?[second] ?? second, bridge));
            }
            pendingSplits.Clear();
        }
    }
}
