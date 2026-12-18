# Lenia throughput and compatibility

Phase 7 keeps the original double-precision CPU model and file formats.
All **530 Classic creatures** opened with exact initial cells. Both library
builds reproduced their own earlier results, including the saved search
archive for every creature. These are measurements from local development
builds on one Mac. Compare [the scheduling rules](../../spec/lenia-performance.md)
and [discovery specification](../../spec/lenia-search.md).

## What changed

Python shares immutable spectra, reuses intermediate arrays, limits the
region scanned for sparse bodies and groups Flow transfers in source order.
.NET processes FFT columns in tiles and reuses private worlds, FFT plans
and measurement arrays across search trials. Both libraries limit concurrent
workers by estimated memory and can share equivalent Flow controls.
Unity runs costly steps and inspector previews on workers, presents settled
frames on the main thread and limits the memory used by history and discovery.

## Before and after

Each cell gives Phase 6 → Phase 7 median time in milliseconds. Speed is
the old time divided by the new time. Above 1× means faster. Generation
times exclude previews, drawing and saving. Search includes the saved archive.

| Work | Python, ms | Speed | .NET, ms | Speed |
| --- | ---: | ---: | ---: | ---: |
| Open catalog | 36.32 → 35.47 | 1.02× | 33.23 → 28.53 | 1.16× |
| Create first Orbium | 2.514 → 2.386 | 1.05× | 7.844 → 7.614 | 1.03× |
| Reopen Orbium | 0.327 → 0.0832 | 3.93× | 1.859 → 1.577 | 1.18× |
| Rebuild kernel, 256² | 0.318 → 0.303 | 1.05× | 1.677 → 1.235 | 1.36× |
| Preview, first 256² | 1.146 → 0.944 | 1.21× | 3.921 → 3.899 | 1.01× |
| Preview, warm 256² | 0.877 → 0.754 | 1.16× | 3.786 → 3.051 | 1.24× |
| Classic 128² | 0.160 → 0.151 | 1.06× | 0.668 → 0.637 | 1.05× |
| Classic 256² | 0.548 → 0.523 | 1.05× | 3.405 → 2.865 | 1.19× |
| Classic 320 × 192 | 0.529 → 0.503 | 1.05× | 16.63 → 15.93 | 1.04× |
| Classic 512² | 2.415 → 2.287 | 1.06× | 15.67 → 12.18 | 1.29× |
| Classic 1,024² | 10.80 → 10.71 | 1.01× | 73.74 → 53.49 | 1.38× |
| Expanded 256² | 4.352 → 4.186 | 1.04× | 20.31 → 16.67 | 1.22× |
| Flow 128² | 1.183 → 0.589 | 2.01× | 1.243 → 1.081 | 1.15× |
| Local Flow 64² | 0.989 → 0.798 | 1.24× | 0.517 → 0.423 | 1.22× |
| Classic search, 1 worker | 160.32 → 135.94 | 1.18× | 248.55 → 215.27 | 1.15× |
| Classic search, 4 workers | 189.20 → 159.33 | 1.19× | 82.94 → 70.29 | 1.18× |
| Expanded search, 1 worker | 456.68 → 359.58 | 1.27× | 1217.64 → 1053.28 | 1.16× |
| Expanded search, 4 workers | 456.59 → 378.96 | 1.20× | 401.57 → 340.92 | 1.18× |
| Cancel Orbium, 4 workers | 0.742 → 0.735 | 1.01× | 2.652 → 2.176 | 1.22× |

### Latency and allocation

These are 95th-percentile times in milliseconds and median managed
allocations in MiB for the complete .NET operation. Search allocation
counts include all workers. They measure allocation traffic over a run.

| Work | Python p95 | .NET p95 | .NET allocated |
| --- | ---: | ---: | ---: |
| Reopen Orbium | 0.441 → 0.165 | 2.031 → 1.697 | 5.51 → 5.04 |
| Rebuild kernel, 256² | 0.417 → 0.408 | 2.543 → 2.125 | 1.50 → 1.00 |
| Preview, warm 256² | 1.215 → 1.012 | 4.011 → 3.319 | 0.00 → 0.00 |
| Classic 128² | 0.182 → 0.173 | 0.724 → 0.707 | 0.00 → 0.00 |
| Classic 256² | 0.658 → 0.585 | 3.622 → 3.057 | 0.00 → 0.00 |
| Classic 320 × 192 | 0.650 → 0.593 | 17.68 → 16.92 | 0.00 → 0.00 |
| Classic 512² | 2.767 → 2.472 | 16.33 → 12.69 | 0.00 → 0.00 |
| Classic 1,024² | 11.52 → 11.25 | 76.89 → 54.47 | 0.00 → 0.00 |
| Expanded 256² | 4.731 → 4.435 | 21.27 → 17.50 | 0.00 → 0.00 |
| Flow 128² | 1.330 → 0.641 | 1.368 → 1.171 | 0.00 → 0.00 |
| Local Flow 64² | 1.189 → 0.872 | 0.659 → 0.580 | 0.00 → 0.00 |
| Classic search, 1 worker | 164.28 → 136.94 | 269.42 → 232.50 | 55.65 → 4.85 |
| Classic search, 4 workers | 189.86 → 168.52 | 86.61 → 76.86 | 55.69 → 9.75 |
| Expanded search, 1 worker | 464.94 → 364.58 | 1225.92 → 1063.22 | 201.30 → 12.35 |
| Expanded search, 4 workers | 458.04 → 382.59 | 409.52 → 345.71 | 201.29 → 26.50 |
| Cancel Orbium, 4 workers | 0.976 → 0.865 | 5.227 → 5.479 | — |

Median process high-water readings went from 370 to 349 MiB in Python
and from 301 to 310 MiB in .NET over this workload.
Python uses OS peak RSS. .NET also samples working set after operations
when a peak is unavailable, so it can miss short spikes. The estimates
used to schedule workers exclude host and archive overhead. Four workers
can cost more than one on a short job. For a small grid, try one first.

## Unity on macOS

The QA player ran one generation per request, yielded a frame between
requests and collected 21 samples after three warmups. Tick measures the
synchronous call that can block input. Completion includes a forced wait
and publishing the result. Regular playback polls the worker on later
frames. Neither measurement includes drawing or OS input delivery.

| Work | Tick median, ms | Tick p95, ms | Completion median, ms | Completion p95, ms |
| --- | ---: | ---: | ---: | ---: |
| Classic 128² | 1.752 → 0.0111 | 1.800 → 0.0159 | 1.752 → 2.452 | 1.800 → 2.960 |
| Classic 256² | 8.280 → 0.0102 | 9.015 → 0.0141 | 8.280 → 10.21 | 9.016 → 10.42 |
| Classic 512² | 36.80 → 0.0113 | 38.73 → 0.0149 | 36.80 → 45.55 | 38.73 → 46.72 |
| Classic 320 × 192 | 44.17 → 0.0115 | 46.25 → 0.0144 | 44.17 → 57.83 | 46.25 → 60.82 |
| Classic 1,024² | 0.0115 → 0.0129 | 0.0153 → 0.0151 | 196.82 → 189.90 | 217.15 → 192.65 |
| Expanded 256² | 54.30 → 0.0118 | 61.31 → 0.0148 | 54.30 → 59.08 | 61.31 → 60.48 |
| Flow 128² | 3.607 → 0.0103 | 3.784 → 0.0129 | 3.607 → 3.720 | 3.784 → 3.968 |
| Local Flow 64² | 1.642 → 1.330 | 1.755 → 1.859 | 1.643 → 1.330 | 1.756 → 1.859 |

For 256² Classic the main thread returned in about 0.01 ms. Waiting for
a full generation in this harness took longer on six of the eight boards.
A single generation can still exceed the 16 ms playback target. At most
12 generations are dispatched per batch, which can limit throughput on
very small boards. Pausing, saving or closing may wait on work in progress.
Switching to a worker improves responsiveness without guaranteeing a higher
generation rate.

For a second check with the regression suites finished, the same Phase 7
player completed Classic 256² in 7.44 ms and Expanded 256² in 36.69 ms.
Scheduling moved the local Flow example to a worker during this second
run. The table preserves the first pair of runs. The difference between
runs shows why the completion measurements are sensitive to load.

## Independent reference checks

| Reference | Data and checks | Result |
| --- | --- | --- |
| [Chan’s Classic catalog](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python) | 256², 530 first updates and 13 tenth updates, 402 multiring entries | 530/530 starts, 543/543 evolved fields |
| [Chan’s Expanded examples](https://github.com/Chakazul/Lenia/tree/adfc542939266de7f4bb7ebb552e8499701ee107/Python/found) | 128², 12 source files, first update for all and tenth update for 12 | 357/357 records, 369/369 evolved fields |
| [Plantec’s Flow-Lenia](https://github.com/erwanplantec/FlowLenia/tree/dce428c6b0c5079a06e5606fb7b5ac1fe1323bc5) | 64², single, coupled, embedded and boundary at 0, 1, 5 and 10 | 16/16 density fields and 4/4 embedded parameter fields |

Use absolute error ≤ 10⁻⁶ and relative closed-channel mass drift ≤ 10⁻⁹.
The largest Classic **evolved density** errors were 4.50 × 10⁻¹⁵ in
Python and 1.44 × 10⁻¹³ in .NET and the macOS player, rounded up.
The maximum Expanded error across the libraries and Editor was below
1.10 × 10⁻¹³. The four Flow cases use an independent transport reference.
The Heaton Life environmental events and objectives have separate checks
across 48 irregular boards, six closed runs, 12 layouts and three objectives.

In each library the before and after SHA-256 tables were identical for
all 928 density checkpoints, embedded parameters and all 530 one-candidate
Classic search archives. The full benchmark search archives matched between
one and four workers. The cross-language checks also resumed an interrupted
Expanded search in each direction and exchanged 12 native worlds. For the
macOS player all eight generation-24 experiments matched the earlier player
and .NET byte for byte. The saved Orbium experiment, 102 comparison samples
and 12-candidate search archive also matched across player builds. Both
launches passed, including cold reopen, reset, Zoo and Flow replay.

These checks constrain short trajectories and the listed files. They cannot
guarantee identical long searches or rankings across hardware. See the
[Classic](lenia-catalog-1g.md), [Expanded](lenia-expanded.md) and
[Flow](lenia-flow.md) audits for the provenance and scope of the fixtures.

## Measurement conditions

Apple M5 Max, 18 CPU cores, 128 GiB, macOS 26.7.3 arm64. Local wheels
used Python 3.12.13 and NumPy 2.5.1. Release packages used .NET 10.0.9 with
tiered compilation disabled. Unity 6000.5.0f1 ran the Mono macOS player.
Both local builds carried version 1.3.0 and included unpublished changes.

The library tables take the median of 8 fresh process results per build,
alternating in balanced order. Two preliminary pairs run during compilation
were excluded. Background tests and OS scheduling can affect these timings.
Small changes may reverse on repeat. Each process measures catalog startup
and first preview once, 11 reopens, 11 distinct radius edits, seven warm
previews, 21 ordinary steps after three warmups, three complete searches per
worker count and five cancellations. For small samples nearest-rank p95
is the maximum. Each 128² search uses a 3 × 3 grid and two rounds of four
mutations, with eight generations per trial, warmup two, interval two and
one additional validation seed (17). Cancellation starts 5 ms after
submitting a longer Orbium batch. No incomplete batch was published.

The Android ARM64 IL2CPP QA players compiled successfully before and after
the change. The local emulator stalled during boot. The Editor rotation
test covers layout and a pending preview. Sustained Android and iOS
timings, touch, memory pressure and thermal behavior on physical devices
remain unverified. The mobile workspace and worker limits are provisional.
