# Lenia performance and reproducibility

[Classic](lenia.md), [Expanded](lenia-expanded.md), [Flow](lenia-flow.md)
and [discovery](lenia-search.md) use the same CPU rules as before.
Scheduling controls affect latency and memory use only. They never select
a different numerical method. Unity calls the .NET implementation.

## Preserve the experiment

1. Use float64 throughout the scientific fields. Preserve kernel normalization,
   FFT butterfly order, growth curves, contribution order, scatter addition
   order, boundaries, clipping and the time step. A display image may be
   quantized. No later update may use pixels from that image as state.
2. Reuse a transform only when the grid, kernel and source agree. Growth and
   output weights can differ. Evaluate each connection in rule order. Rebuild
   after an edit that changes a dependency. Scratch belongs to one world or
   one worker. Public diagnostics, reset fields and replay worlds must remain
   independent after a subsequent step, edit or cache hit.
3. Capture the search start once. Keep the same logical batches, RNG draw
   order, proposals, seed order, validation, sampling and tie breaks. Evaluate
   independent trials concurrently and publish complete batches in ID order.
   Reset measurements and state between candidates. Check for cancellation
   between generations. Discard an incomplete batch on cancellation. Resume
   from the last committed boundary with any supported worker count.
4. Cache validated content only. An ID or an unverified checksum from a file
   cannot authorize reuse of another record's decoded data.

### What the implementations reuse

Python caches up to 128 RLE measurements and 128 immutable decoded payloads.
Inputs over 65,536 characters bypass these caches. Decoded footprints above
65,536 cells bypass the payload cache. Callers receive fresh arrays. The
ring and Plantec spectrum caches each retain up to eight entries for sides
up to 512. Worlds can reuse matching spectra on larger boards locally.
Intermediate fields and scratch buffers are reused where ownership permits.
The Flow scatter preserves source and neighbor order across array layouts.

The .NET catalog validates entries before use and defers decoded grids until
requested. The FFT processes adjacent columns in tiles, keeping the arithmetic
of each transform intact. Search workers own their mutable simulation, FFT
plan and tracker. A run can reuse that storage across candidates and seeds.
Both ports reuse a control trajectory for two Flow treatments with the same
start and diffusion when the workspace permits. Each treatment keeps its
own state, wall layout and ledger.

## Search workspace

Let W and H be the dimensions, C the number of channels and K the number of
interactions. The estimated bytes for one ordinary discovery worker are

    planes = 24 + 8*C + 2*K + (16 for Flow, otherwise 0)
    worker_bytes = 8*W*H*planes
    budget = explicit_bytes if supplied, else max(512*1024*1024, worker_bytes)
    slots = min(requested_workers, batch_size, floor(budget / worker_bytes))

Request 1 through 256 workers. An explicit budget below one worker is an
error, including zero. Use at most one slot per available proposal. For
256² Classic, a worker costs 17 MiB by this estimate. Requesting four with
48 MiB available and a batch size of four admits two at a time.

| Operation | Python | .NET |
| --- | --- | --- |
| Estimate one worker | `recipe.worker_bytes` | `recipe.WorkerBytes` |
| Size a run | `recipe.worker_limit(4, budget)` | `recipe.WorkerLimit(4, budget)` |
| Apply a budget | `LeniaSearch(recipe, memory_bytes=budget)` | `new LeniaSearch(recipe, memoryBytes: budget)` |

These runtime settings stay out of recipes, experiment files and search
archives. Reapply the worker limit on resume. Reserve space separately for
the host, shared caches, results, replay and checkpoint buffers. The estimate
cannot enforce a process memory ceiling.

## Interactive use

Unity first estimates the FFT work as W × H × (C + K + 2 for Flow, C + K
otherwise) × (1 + number of non-power-of-two axes). At 32,768 or more it
uses a worker immediately. Smaller worlds can move to a worker once observed
cost reaches 2 ms per generation. After the first measurement, update the
estimate with 75% previous and 25% new cost. During playback target 16 ms
on the worker or 2 ms inline, with at most 12 generations per Lenia batch.
A single generation can exceed this target. Step size, samples, stop
conditions and history boundaries still refer to the requested generations.

The main thread presents the completed field before queuing more updates.
The inspector computes a private preview in the background and ignores
dismissed requests. Resizing or rotating the view never resamples the
experiment. A pause can finish a generation already in progress. Closing
a world or saving can still wait for a generation or checkpoint.

Unity estimates 96 MiB on mobile and 384 MiB on desktop. Account for
simulation, FFT, display, reset and capture buffers. Limit each history to
at most half the remaining allowance and the user's preference. Check the
remaining space before inspection or comparison. Discovery separately
reserves space for the start, replay, results and checkpoint staging before
sizing workers. Use one worker on mobile and up to four on desktop. A tool
can decline to open if its minimum estimated workspace will not fit.
In PyQt, a 32 MiB preview estimate limits automatic catalog work. The
Flow panel can cancel a running experiment.

## Reproduce the measurements

Use the same versions, host, power settings and input archives on both
builds. From the Python project and the .NET project respectively run

```sh
.venv/bin/python tools/bench_lenia.py > python.csv
dotnet build tools/LeniaBench -c Release
DOTNET_TieredCompilation=0 dotnet tools/LeniaBench/bin/Release/net10.0/LeniaBench.dll > dotnet.csv
```

Alternate fresh processes. Compare every nonempty SHA-256 within a runtime
before comparing speed. Use the normal field tolerances across runtimes.
Cold open measures the first catalog call after imports. World creation,
first preview and repeat previews are separate. The seven repeat previews
request diagnostics. The 21 generation samples follow three warmups and
exclude diagnostics, rendering and hashing. The generation-24 digest covers
the serialized experiment. Reconfigure Classic through radii 14–24. Search
times include serializing the completed archive. Cancellation times run
from signaling after a 5 ms delay until return. A canceled batch must leave
no committed results.

RSS is the process high-water mark through each case, sampled at operation
boundaries where the platform lacks a peak reading. .NET allocations count
managed bytes across all threads. Compare them separately from RSS. Report
p95 using nearest rank, sample count, worker count, build and hardware.
See the [measurements and reference checks](../docs/audits/lenia-performance.md).

## Acceleration decision

A single 256² double plane takes 512 KiB. One upload and one readback at
60 Hz would move 60 MiB/s per channel, or 180 MiB/s for three, before
diagnostics and FFT scratch. A device-resident design would also have to
coordinate edits, measurement, ranking, replay, readbacks, synchronization
and kernel setup. Float64 availability, reduction order and performance
vary by device. Keep display composition separate from scientific fields.
Phase 7 retains one CPU implementation per language. Any proposed new
backend needs separate review, provenance and the same reference checks.
