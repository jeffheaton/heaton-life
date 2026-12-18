using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;

namespace HeatonLife
{
    /// <summary>
    /// Deterministic grid and MAP-Elites search (spec/lenia-search.md). One owner drives
    /// the search. Read collections or save a checkpoint between batches, including
    /// from the progress callback. Individual results are immutable.
    /// </summary>
    public sealed class LeniaSearch
    {
        private readonly List<LeniaResult> _results = new List<LeniaResult>();
        private readonly LeniaResult?[] _bins;
        private readonly LeniaArchiveGrid? _grid;
        private LeniaCmaEmitter? _emitter;
        private int _busy;
        private readonly long? _memoryBytes;

        public LeniaSearchRecipe Recipe { get; }
        public IReadOnlyList<LeniaResult> Results { get; }
        public IReadOnlyList<LeniaResult> Elites { get; private set; } = Array.Empty<LeniaResult>();
        public LeniaResult? Best { get; private set; }
        public bool Complete => Results.Count == Recipe.Total;
        public int NextId => Results.Count;

        public LeniaSearch(LeniaSearchRecipe recipe)
        {
            Recipe = recipe ?? throw new ArgumentNullException(nameof(recipe));
            Results = _results.AsReadOnly();
            int side = recipe.Options?.Bins ?? 8;
            _bins = new LeniaResult?[side * side];
            if (recipe.Options != null) _grid = new LeniaArchiveGrid(recipe.Options);
        }

        /// <summary>
        /// Use an explicit byte allowance for concurrent worker buffers. It is an execution
        /// option, independent of scoring, checkpoint contents and the proposal batch.
        /// </summary>
        public LeniaSearch(LeniaSearchRecipe recipe, long memoryBytes) : this(recipe)
        {
            recipe.WorkerLimit(1, memoryBytes);
            _memoryBytes = memoryBytes;
        }

        /// <summary>Committed ancestor IDs, from the root through this candidate.</summary>
        public int[] Lineage(int id)
        {
            if ((uint)id >= Results.Count) throw new ArgumentOutOfRangeException(nameof(id));
            var path = new Stack<int>();
            while (id >= 0)
            {
                path.Push(id);
                id = Results[id].Candidate.ParentId;
            }
            return path.ToArray();
        }

        /// <summary>Bin index under the current descriptor cut points. First axis varies slowly.</summary>
        public int BinFor(LeniaResult result)
        {
            if (result == null) throw new ArgumentNullException(nameof(result));
            return _grid?.BinFor(result) ?? result.Bin;
        }

        /// <summary>Look up a completed grid result by sigma row and mu column, both zero-based.</summary>
        public LeniaResult At(int row, int column)
        {
            if ((uint)row >= (uint)Recipe.Size) throw new ArgumentOutOfRangeException(nameof(row));
            if ((uint)column >= (uint)Recipe.Size) throw new ArgumentOutOfRangeException(nameof(column));
            int id = row * Recipe.Size + column;
            if (id >= Results.Count) throw new InvalidOperationException("The grid cell has not been evaluated yet.");
            return Results[id];
        }

        /// <summary>
        /// Evaluate the next batch. False means the search already finished or cancellation
        /// discarded the in-flight proposals. No worker changes the committed archive.
        /// </summary>
        public bool Advance(int workers = 1, CancellationToken cancellationToken = default) =>
            Advance(new LeniaEvaluator?[Recipe.WorkerLimit(workers, _memoryBytes)], cancellationToken);

        private bool Advance(LeniaEvaluator?[] slots, CancellationToken cancellationToken)
        {
            if (Interlocked.Exchange(ref _busy, 1) != 0)
                throw new InvalidOperationException("Another batch is running.");
            try
            {
                if (Complete || cancellationToken.IsCancellationRequested) return false;
                LeniaCandidate[] batch = Proposals();
                var results = new LeniaResult[batch.Length];
                // Parallel.For can create more tasks over time than its maximum degree.
                // Index the bounded workspaces explicitly. Only the ordered commit publishes
                // results, even when an expensive proposal finishes last.
                int workers = Math.Min(slots.Length, batch.Length);
                int next = -1;
                void Evaluate(int slot)
                {
                    int index;
                    while ((index = Interlocked.Increment(ref next)) < batch.Length)
                    {
                        cancellationToken.ThrowIfCancellationRequested();
                        if (Recipe.IsVolume)
                            results[index] = LeniaVolumeEvaluation.Evaluate(batch[index], cancellationToken);
                        else
                        {
                            var worker = slots[slot] ??= new LeniaEvaluator(batch[index]);
                            results[index] = worker.Evaluate(batch[index], cancellationToken);
                        }
                    }
                }
                if (workers == 1) Evaluate(0);
                else
                {
                    var options = new ParallelOptions
                    {
                        MaxDegreeOfParallelism = workers,
                        CancellationToken = cancellationToken
                    };
                    Parallel.For(0, workers, options, Evaluate);
                }
                if (cancellationToken.IsCancellationRequested) return false;
                Commit(results);
                return true;
            }
            catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
            {
                return false;
            }
            finally { Volatile.Write(ref _busy, 0); }
        }

        /// <summary>Run until complete or canceled. Progress runs on the caller after each commit.</summary>
        public LeniaSearch Run(int workers = 1, CancellationToken cancellationToken = default, Action<LeniaSearch>? progress = null)
        {
            var slots = new LeniaEvaluator?[Recipe.WorkerLimit(workers, _memoryBytes)];
            while (Advance(slots, cancellationToken)) progress?.Invoke(this);
            return this;
        }

        /// <summary>
        /// Rebuild a checkpoint without running simulations. The reader must match each
        /// regenerated proposal to the saved one and supply its original measurements.
        /// </summary>
        public static LeniaSearch Restore(LeniaSearchRecipe recipe, int count, Func<LeniaCandidate, LeniaEvidence[]> read)
        {
            var search = new LeniaSearch(recipe);
            if (read == null) throw new ArgumentNullException(nameof(read));
            if (count < 0 || count > recipe.Total ||
                (count < recipe.GridCount ? count : count - recipe.GridCount) % recipe.BatchSize != 0)
                throw new ArgumentException("Expected a completed search batch.", nameof(count));
            while (search.NextId < count)
            {
                var batch = search.Proposals();
                var results = new LeniaResult[batch.Length];
                for (int i = 0; i < results.Length; i++) results[i] = new LeniaResult(batch[i], read(batch[i]));
                search.Commit(results);
            }
            return search;
        }

        private LeniaCandidate[] Proposals()
        {
            bool grid = NextId < Recipe.GridCount;
            int length = grid ? Math.Min(Recipe.BatchSize, Recipe.GridCount - NextId) : Recipe.BatchSize;
            var batch = new LeniaCandidate[length];
            var edits = !grid && Recipe.MutateCells ? new double[Recipe.Initial.Length] : null;
            for (int i = 0; i < length; ++i)
                batch[i] = grid ? LeniaCandidate.Grid(Recipe, NextId + i) :
                    LeniaCandidate.Propose(Recipe, NextId + i, Elites, Results[Recipe.GridCount / 2].Candidate, edits, _emitter);
            return batch;
        }

        private static int Rank(LeniaResult item) => (int)Math.Floor(item.Score * 1e9 + 0.5);

        private void Place(LeniaResult result)
        {
            if (result.Score <= 0) return;
            int index = BinFor(result);
            var previous = _bins[index];
            if (previous == null || Rank(result) > Rank(previous)) _bins[index] = result;
        }

        private static int Bits(int n)
        {
            int count = 0;
            for (; n > 0; n >>= 1) count++;
            return count;
        }

        private void Commit(LeniaResult[] batch)
        {
            int before = Results.Count;
            int grid = Recipe.GridCount;
            var old = _emitter == null ? null : (LeniaResult?[])_bins.Clone();
            foreach (var result in batch)
            {
                _results.Add(result);
                if (Best == null || Rank(result) > Rank(Best)) Best = result;
                Place(result);
            }

            if (old != null)
            {
                // Compare to the previous archive before changing any cut points.
                var wins = new List<LeniaResult>();
                foreach (var winner in _bins)
                    if (winner != null && winner.Id >= before) wins.Add(winner);
                (bool, int, int) Gain(LeniaResult r)
                {
                    var prior = old[BinFor(r)];
                    return (prior == null, Rank(r) - (prior == null ? 0 : Rank(prior)), -r.Id);
                }
                wins.Sort((a, b) => Gain(b).CompareTo(Gain(a)));
                if (wins.Count > 0) _emitter!.Update(wins);
                else _emitter = null;
            }

            var options = Recipe.Options;
            int n = Results.Count;
            if (options != null && options.Adaptive && n >= grid &&
                (n == grid || Complete || Bits(before / grid) != Bits(n / grid)))
            {
                _grid!.Fit(Results);
                Array.Clear(_bins, 0, _bins.Length);
                foreach (var item in _results) Place(item);
            }
            var elites = new List<LeniaResult>();
            foreach (var item in _bins) if (item != null) elites.Add(item);
            Elites = elites.AsReadOnly();
            if (options?.Method == LeniaSearchMethod.CmaMe && n >= grid && _emitter == null)
            {
                LeniaResult anchor;
                if (n == grid) anchor = Best!;
                else if (elites.Count > 0)
                {
                    var rng = new Pcg32(((ulong)Recipe.Seed << 32) | (uint)n, 8);
                    anchor = elites[(int)(rng.NextU32() % (uint)elites.Count)];
                }
                else anchor = Results[grid / 2];
                _emitter = new LeniaCmaEmitter(anchor.Candidate);
            }
        }
    }
}
