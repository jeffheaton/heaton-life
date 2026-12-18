![Heaton Life](https://raw.githubusercontent.com/jeffheaton/heaton-life/main/docs/heaton_life_icon_160.png)

# HeatonLife.Core

[![NuGet](https://img.shields.io/nuget/v/HeatonLife.Core?style=flat-square)](https://www.nuget.org/packages/HeatonLife.Core/)
[![.NET tests](https://img.shields.io/github/actions/workflow/status/jeffheaton/heaton-life/test-lib-dotnet.yml?branch=main&label=.NET%20tests&style=flat-square)](https://github.com/jeffheaton/heaton-life/actions/workflows/test-lib-dotnet.yml)
[![.NET coverage](https://img.shields.io/codecov/c/github/jeffheaton/heaton-life/main?flag=dotnet&label=.NET%20coverage&style=flat-square)](https://app.codecov.io/gh/jeffheaton/heaton-life)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue?style=flat-square)](https://github.com/jeffheaton/heaton-life/blob/main/LICENSE)

HeatonLife.Core is a .NET library for exploring emergence: simple rules that give rise
to complex, organic-looking behavior. It brings together cellular automata (MergeLife,
Life-like with its History and Super variants, Generations, Larger than Life, rule
tables from any `.rule` file, HashLife on an unbounded plane for two-state and
multi-state rules, Elementary, Cyclic, and Wireworld), three
flavors of Lenia, fractals
(Newton's basins, and Mandelbrot, Julia, and Burning Ship with deep zoom, to 10⁹⁰⁰⁰ for
Mandelbrot and Julia), Reynolds boids, and Gray-Scott reaction-diffusion under one
consistent API. Every system steps and
renders the same way, so a few lines of C# give you a frame as a plain array,
colormapped RGB, or a PNG, and a genetic evolver can search for new MergeLife rules.

It is pure C# with no dependencies: a single `netstandard2.1` assembly, so it runs on
.NET Core 3.0 and later, .NET 5 through .NET 10, Mono 6.4 and later, and Unity 2021.2
and later (IL2CPP, WebGL, and mobile); .NET Framework 4.x does not implement .NET
Standard 2.1. The step and frame APIs write into buffers you own and allocate nothing,
so the library is comfortable inside a game loop. The fractal renderers and the evolver
take an optional `workers` count (default 1, fully serial); results are identical for
any worker count, but keep it at 1 on Unity WebGL, which has no threads.

Results are reproducible by design. Each system follows a written specification and a
set of conformance vectors, so the same parameters and seed always give the same run,
and the library's Python implementation is held to the same vectors: the discrete
automata produce identical states in both languages, and the continuous systems agree
within a recorded tolerance. The specifications, the vectors, and the Python package
live in the [heaton-life repository](https://github.com/jeffheaton/heaton-life).

Here is every system in the library. The tiles were rendered by the repository's
Python implementation, which this package matches vector for vector; the bottom-right
one is the Mandelbrot set at a zoom of 10¹⁴, far beyond what plain floating point can
resolve:

![heaton-life gallery: one tile per system](https://raw.githubusercontent.com/jeffheaton/heaton-life/main/docs/gallery.png)

# Install

Install from [NuGet](https://www.nuget.org/packages/HeatonLife.Core/).

```
dotnet add package HeatonLife.Core
```

For Unity (2021.2 or newer, which supports .NET Standard 2.1), copy
`HeatonLife.Core.dll` and the `HeatonLife.Core.xml` beside it (for IntelliSense) into
your project's `Assets/Plugins` folder. There is no native code and nothing else to
install. Download the published DLL, XML docs, and PDB together in
[`heaton-life-dotnet-1.2.0.zip`](https://data.heatonresearch.com/library/heaton-life-dotnet-1.2.0.zip).
For newer features on the main branch, [build the DLL from source](https://github.com/jeffheaton/heaton-life/blob/main/dotnet/DEVELOPMENT.md).
The NuGet package also carries a symbols package (`.snupkg`, a portable PDB with
SourceLink to this repository), so a debugger configured for the NuGet.org symbol
server can step into the library's source.

# Sample Code

```csharp
using System;
using System.IO;
using System.Numerics;
using HeatonLife;

// A Life-like automaton from a random soup, stepped 500 generations and saved as a PNG.
var life = new LifeLike("B3/S23", 256, 256);
life.SeedSoup(density: 0.35, seed: 42);
life.Step(500);
var frame = new byte[life.Width * life.Height];
life.WriteFrame(frame);                                     // palette indices
var rgb = Colormaps.ApplyIndexed(frame, Colormaps.Get("phosphor"));
File.WriteAllBytes("life.png", PngGrid.EncodeRgb(rgb, life.Width, life.Height, scale: 2));

// MergeLife frames are already RGB, so no colormap is involved.
var merge = new MergeLife(MergeLife.DefaultRule, 128, 128);
merge.SeedSoup(7);
merge.Step(300);
File.WriteAllBytes("mergelife.png", merge.ToPng(scale: 3));

// Deep zoom: float64 pixelates near 1e13; this renders via perturbation + rebasing.
var mandelbrot = new Mandelbrot(maxIter: 5000, workers: Environment.ProcessorCount);
double[] field = mandelbrot.Render(1920, 1080, new Viewport(
    centerRe: "-0.743643887037158704752191506114774",
    centerIm: "0.131825904205311970493132056385139",
    zoomLog10: 14.0));
File.WriteAllBytes("deep.png",
    PngGrid.EncodeRgb(Colormaps.ApplyFloat(field, Colormaps.Get("fire")), 1920, 1080));

// HashLife: the Gosper glider gun on an unbounded plane. One step can jump any number of
// generations, and populations and coordinates are exact BigIntegers. Any pattern file
// loads the same way (HashLife.Load reads RLE, Macrocell, plaintext, Life 1.05/1.06, PNG,
// and BMP bytes, gzip-compressed or not).
var gun = HashLife.FromRle(
    "x = 36, y = 9, rule = B3/S23\n24bo$22bobo$12b2o6b2o12b2o$11bo3bo4b2o12b2o$" +
    "2o8bo5bo3b2o$2o8bo3bob2o4bobo$10bo5bo7bo$11bo3bo$12b2o!");
gun.Step(BigInteger.Pow(10, 12));
Console.WriteLine($"{gun.Generation} {gun.Population}");   // 1000000000000 166666666713

// Evolve MergeLife rules with the paper's objective, reproducible from a seed:
var best = new Evolver(width: 64, height: 64, populationSize: 20, seed: 42).Run(maxEvals: 200);
Console.WriteLine($"{best.Genome} {best.Score}");
```

# Start Orbium from Bert Chan's Lenia catalog

Reference the optional `HeatonLife.Lenia.IO` package or its project in
`dotnet/src`. It depends on the matching Core version and embeds the
catalog and MIT notice. For Unity, stage both DLLs with the app's
`tools/build_core_dll.py`.

```csharp
using HeatonLife.Lenia.IO;

var orbium = LeniaCatalog.Get("chan-d6475252fc81b1c0"); // O2u
var world = orbium.CreateWorld();
world.Step(10);
world.Reset(); // Restore the exact 256 × 256 start.
```

`LeniaCatalog.Search("Orbium")` returns all matches. Codes and names can
repeat. Use `LeniaCatalog.Read(json)` for a single record. All 530 specimens
in `LeniaCatalog.BuiltIn` run in Classic. Try `LeniaCatalog.Search("3GH2s")`
for Hydrogeminium's three weighted rings or `LeniaCatalog.Search("~S2p")`
for Discutium's step functions. Inspect `specimen.Rule` for the effective
rule and `specimen.Cells` for the original byte crop.

The [pinned collection](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-catalog.md)
uses two dimensions, one channel and one kernel. Against Chan's CPU reference
on a 256 × 256 torus, all 530 initial fields matched exactly. All 530 first
steps and all 13 available generation-ten fields matched within 1e-6 per
cell. Long runs can diverge. The same Classic update also supports 2D
Expanded Lenia with multiple kernels and interacting fields.

# Train a custom Flow course

Fit μ and σ for a single growth interaction. This example drains a
cell during each trial. Only the first two layouts select the rule.
Compare it against the original rule on the held-out and stress layouts.
Use any extended Flow experiment in place of the example worlds.
All layouts must have the same rule.

```csharp
using HeatonLife;
using HeatonLife.Lenia.IO;
using System.Collections.Generic;

var layouts = new List<FlowCourseCase>();
foreach (var (index, split) in new[] {
    (0, "train"), (1, "train"), (3, "held out"), (6, "stress") })
{
    var world = LeniaCourse.Create(LeniaCourse.Rule(), index);
    world.Schedule(new FlowEvent(3, "drain", 22, 32, 0.2));
    layouts.Add(new FlowCourseCase(world, split, 50, 32));
}
var course = new FlowCourse(layouts, steps: 16,
    means: new[] { 0.1, 0.3 }, widths: new[] { 0.04, 0.08 });
var recipe = course.Write();
var fit = FlowCourse.Read(recipe).Train();
int held = course.FirstHeldOut;
System.Console.WriteLine($"{fit.WinnerIndex} {fit.Baseline[held].Progress} {fit.Fitted[held].Progress}");
byte[] fittedStart = fit.Export(held);
string trials = fit.ToCsv();
```

Use `.hcourse` for the input recipe, `.hlenia` for the fitted start
and `.csv` for the per-trial table. The trainer accepts up to 32 layouts
and 256 ordered pairs. Choose progress, robustness or recovery.
A cancellation during selection or evaluation returns no partial result.
See the [shared course specification](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-custom-course.md).

Use `FlowCourse.Standard().Train()` or `LeniaCourse.Train()` to repeat
the published fit. Pass a cancellation token and an optional
`Action<int, int>` progress callback to `Train` for long runs.

# Replay a learned Flow rule

`HeatonLife.Lenia.IO` includes the rule fitted in Python. Score a held-out
case with identical starting conditions, or load the fitted network from
a Python export with `LeniaCourse.ReadRule(File.ReadAllBytes("course.hlenia"))`.

```csharp
using HeatonLife.Lenia.IO;

var rule = LeniaCourse.Published;
double baseline = LeniaCourse.Score(LeniaCourse.Rule(), 3);
double fitted = LeniaCourse.Score(rule, 3);
var trial = LeniaCourse.Create(rule, 3);
trial.Step(32);
System.Console.WriteLine($"{baseline:F5} → {fitted:F5}");
```

Indices 0–2 were used for training. Indices 3–5 are held out. Index 6
has a distant opening, where the fitted rule gains ground but barely
crosses. See the [course definition](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-research.md).

# Explore a three-dimensional Lenia specimen

The separate 3D catalog contains 36 single-channel Classic volumes. Select
one by ID because names and codes repeat. This example uses the optional
`HeatonLife.Lenia.IO` package.

```csharp
using HeatonLife;
using HeatonLife.Lenia.IO;

var specimen = LeniaVolumeCatalog.Get("chan3d-003"); // Diguttome saliens
var volume = specimen.CreateWorld(maxWorkspaceBytes: 96L << 20);
volume.Step();
double[] middle = volume.Slice(VolumePlane.XZ, volume.Height / 2);
double[] maximum = volume.Slice(VolumePlane.XY, 0, projection: true);
double[] opacityView = volume.RenderVolume(VolumePlane.YZ);
byte[] experiment = LeniaVolumeFile.Write(volume);
var copy = LeniaVolumeFile.Read(experiment, maxWorkspaceBytes: 96L << 20);
copy.Reset(); // return to the specimen's exact initial field
```

World coordinates use (x, y, z). X varies fastest. Each of the 36 specimens
fits a 64 × 64 × 64 torus at its original scale. Check
`LeniaVolume.EstimateBytes(width, height, depth)` before opening a larger
world. Reserve additional memory for history and presentation.

Use `Select` and `Paste` for exact cuboids. `LeniaVolumeCatalog.Write` and
`Read` exchange Chan JSON with eight-bit samples and % between layers.
Select at least two layers when exporting. A 2D record cannot be pasted
directly into a 3D world. Version 4 `.hlenia` experiments retain both
double-precision fields and generation counters. See the
[3D specification](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-research.md).

# Inspect and edit Expanded Lenia

Load Chan’s three-channel “Found #16” example and inspect the second
interaction, from channel 0 to channel 1. Compare one change in its
growth center on the same starting cells. Channel and interaction
indices start at zero.

```csharp
using System;
using HeatonLife;
using HeatonLife.Lenia.IO;

var world = LeniaExpanded.Example(channels: 3);
var rule = world.Rule;
const int index = 1;
var edge = rule.Interactions[index];
Console.WriteLine($"Channel {edge.Source} to {edge.Destination}");
Console.WriteLine(rule.EstimateBytes(world.Width, world.Height, diagnostics: true));

var fields = new LeniaDiagnostics(world.Width, world.Height,
    channels: world.Channels, interaction: index);
world.Preview(fields);
var pixel = (world.Height / 2) * world.Width + world.Width / 2;
Console.WriteLine($"{fields.Potential[pixel]} {fields.Response[pixel]} {fields.Contribution[pixel]}");

var edited = rule.WithInteraction(index, edge.WithGrowth(edge.Mu + 0.001, edge.Sigma));
var pair = new LeniaComparison(world, edited, channel: edge.Destination);
pair.Step();
Console.WriteLine($"{pair.SampleA.Mass} {pair.SampleB.Mass}");

world.Reconfigure(edited);
world.StepObserved(fields);
var rgb = new byte[3 * world.Width * world.Height];
world.WriteComposite(rgb);
var saved = LeniaExperiment.Write(world);
var copy = LeniaExperiment.Read(saved).World;
Console.WriteLine(world.State.SequenceEqual(copy.State));
```

After one step the unedited channel 1 mass is about 418.446 and the
edited mass is about 418.425. Reopening the saved experiment reproduces
every cell exactly.

`LeniaExpanded.Example(1)` demonstrates two kernels on one field.
Use `LeniaExpanded.Read(json, width, height)` and `LeniaExpanded.Write(world)`
for Chan’s 2D network records. That exchange quantizes cells to eight bits.
Use `.hlenia` to retain the exact cells, the network, both clocks and the
reset point. Three-dimensional records are outside this model.

To construct your own network, pass an ordered list of `LeniaInteraction`
objects to `LeniaRule.FromDt(radius, dt, channels, interactions)`. All
interactions use the old fields. Each destination divides its summed
increments by the total incoming strength before clipping. A destination
with no positive incoming strength stays unchanged. Up to 8 channels and
64 interactions share one growth selector. Each interaction can use a
different polynomial, exponential, step or staircase kernel. Expanded
worlds reject an estimated working set above 1 GiB. Estimates apply per
world, so allow extra memory for comparison arms and search workers.

`State`, `CopyStart()`, snapshot bytes and diagnostics `Current`, `Growth`,
`Change` and `Next` include all channels in planar order. Within each
plane the index is `y * Width + x`. The selected kernel, potential,
response and contribution occupy one plane each. Contribution includes
the time step, strength and incoming normalization, before clipping.
Read one plane with `world.Plane(channel)`, paint with
`world.SetCell(x, y, value, channel)` and render with `world.Frame(channel)`.
`WriteComposite` accepts optional positive scales in channel order and
writes interleaved RGB bytes. Stamping requires matching channel counts.

# Run a Flow-Lenia experiment

Start with two populations on a 64 × 64 grid. Both share the same two
interactions, but the left disk favors the first and the right disk favors
the second. Each cell carries these local strengths with the moving mass.
The example uses the Plantec profile and mass-weighted mixing.

Add a steady source, a burst of seeded noise and a local drain. Compare
the result with a control, then search for the diffusion setting that best
recovers from disturbance. Both calls leave the source world untouched.

```csharp
using System;
using HeatonLife;
using HeatonLife.Lenia.IO;

var flow = FlowLenia.Example();
flow.SetResource(25, 32, 0.02);
flow.Schedule(new FlowEvent(3, "noise", 0, 0, 0.0001, seed: 42));
flow.Schedule(new FlowEvent(7, "drain", 27, 32, 0.5));
flow.SetStart();

var score = FlowScenario.Run(flow, 12, 56, 32, layout: "upper");
Console.WriteLine($"Recovery {score.Recovery}, mass residual {score.Residual}");
var best = FlowScenario.Search(flow, 12, 56, 32, objective: "recovery");
Console.WriteLine($"Diffusion {best.Diffusion}, held out {best.HeldOut}");

flow.Step(6);
var copy = (FlowLenia)LeniaExperiment.Read(LeniaExperiment.Write(flow)).World;
flow.Step(2);
copy.Step(2);
Console.WriteLine(flow.State.SequenceEqual(copy.State) &&
                  flow.Parameters.SequenceEqual(copy.Parameters));
```

The control retains the original walls and resources. The test adds a
wall with an upper gap and runs the scheduled events. Robustness measures
mean similarity to the control, recovery measures final similarity, and
progress measures the reduction in normalized mean distance to (56, 32).
Search scores diffusion values 0.5, 1 and 1.5 on the open and upper layouts,
then reports the winner's performance on the lower and center layouts.
Use `best.World` to replay it. Both methods accept a `CancellationToken`.

To create your own world, pass a `FlowTransport` after the initial field
in the `FlowLenia` constructor. Omitting it preserves the original Flow
behavior. Choose `mixing: "average"` or `"softmax"` to carry local strengths.
Add mass with `PlacePopulation`, supplying one strength per interaction.
`SetWall` blocks transport and counts any displaced mass as removed. During
the step from generation g to g + 1, transport runs first, followed by events
scheduled for g, then signed resource rates on channel zero. The residual
is the change in mass minus actual injections plus actual removals.

Use `.hlenia` version 3 for extended worlds. It saves the transport settings,
event schedule, and both live and reset fields including local strengths,
walls, resources and mass counters. See the
[Flow-Lenia specification](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-flow.md)
for limits and reference cases.

# Edit a living Orbium and save the experiment

Choose the `O2v` with T = 320. Make generation 150 the reset point,
increase the growth width from 0.004 to 0.005, then run 50 more steps.
The edit preserves the cells and generation exactly.

```csharp
using System;
using System.IO;
using HeatonLife;
using HeatonLife.Lenia.IO;

var world = LeniaCatalog.Get("chan-5eee3cb8e158551d").CreateWorld();
world.Step(150);
world.SetStart();
var before = world.State.ToArray();
var r = world.Rule;
world.Reconfigure(new LeniaRule(r.Radius, r.Mu, 0.005, r.T,
    r.WeightText, r.KernelId, r.GrowthId));
Console.WriteLine(world.Generation == 150 && world.State.SequenceEqual(before));
world.Step(50);

File.WriteAllBytes("orbium.hlenia", LeniaExperiment.Write(world));
var resumed = LeniaExperiment.Read(File.ReadAllBytes("orbium.hlenia")).World;
Console.WriteLine(resumed.Generation == 200 && resumed.State.SequenceEqual(world.State));
resumed.Reset();
Console.WriteLine(resumed.Generation == 150 && resumed.Sigma == 0.005);
```

Call `Reconfigure` between steps. For a rule specified by dt, use
`LeniaRule.FromDt` to preserve the exact interval. Flow also accepts
`theta:` for its transport threshold. A rejected edit leaves the world
intact. A blob-seeded world keeps the original radius for `Reset()`.
An explicit reseed such as `Reset(7)` uses the new radius.

The [portable experiment format](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-experiments.md)
works across Python, .NET and the Unity app for Classic, Asymptotic and
Flow. It stores both fields as exact doubles, their generation counters,
the complete rule, the seed and any Classic source labels. Reset in a
reopened file uses the stored field, even when the original catalog is
unavailable.

# Measure behavior and compare two runs

Does increasing σ change Orbium’s mass? Sample the live world every 50
generations, then preview the update from 150 to 151. Growth is the proposed
response. Change is the actual signed difference after the update.

Start A and B with the exact same cells at generation 150. A keeps σ = 0.004
and B uses σ = 0.005. Record both arms through generation 200.

```csharp
using System;
using System.Collections.Generic;
using System.IO;
using HeatonLife;
using HeatonLife.Lenia.IO;

var world = LeniaCatalog.Get("chan-5eee3cb8e158551d").CreateWorld();
var tracker = new LeniaTracker(world.Width, world.Height, cadence: 50, threshold: 0.05);
for (int generation = 0; generation <= 150; ++generation)
{
    if (generation > 0) world.Step();
    if (tracker.Observe(world) is LeniaSample sample)
        Console.WriteLine($"{sample.Generation} {sample.Time} {sample.Mass} {sample.Area}");
}

var before = world.State.ToArray();
var fields = new LeniaDiagnostics(world.Width, world.Height);
world.Preview(fields);
if (fields.InputGeneration != 150 || world.Generation != 150 || !world.State.SequenceEqual(before))
    throw new InvalidOperationException("Preview changed the world.");
int i = 128 * world.Width + 128;
Console.WriteLine($"{fields.Potential[i]} {fields.Growth[i]} {fields.Change[i]}");

var r = world.Rule;
var alternative = new LeniaRule(r.Radius, r.Mu, 0.005, r.T,
    r.WeightText, r.KernelId, r.GrowthId);
var pair = new LeniaComparison(world, alternative);
var a = new List<LeniaSample> { pair.SampleA };
var b = new List<LeniaSample> { pair.SampleB };
for (int n = 0; n < 50; ++n)
{
    pair.Step();
    a.Add(pair.SampleA);
    b.Add(pair.SampleB);
}
foreach (var (arm, trace) in new[] { ("A", a), ("B", b) })
{
    var last = trace[^1];
    Console.WriteLine($"{arm} {last.Generation} {last.Mass} {last.Speed}");
    File.WriteAllText($"orbium-{arm}.csv", LeniaTracker.ToCsv(trace, arm));
}
pair.Reset();
if (!pair.A.State.SequenceEqual(before) || !pair.B.State.SequenceEqual(before))
    throw new InvalidOperationException("Reset did not restore the starting cells.");
```

Use `world.StepObserved(fields)` to advance and update the same buffers.
For Flow, allocate `new LeniaDiagnostics(width, height, flow: true)` to
include `VelocityX`, `VelocityY` and `Transported`. Density in `State`
may exceed one. Only `WriteFrame` scales it for display.

For a direction view, call `world.PreviewVelocity(x, y, channel)` on a
`FlowLenia` with two separate reusable arrays of `Width * Height` doubles.
This computes the same velocity as a full inspection, stopping before
redistribution and events. It shares the world’s scratch with `Step` and
`Preview`, so use one owner at a time.

When comparing different dt values, use `pair.Step(byTime: true)`. B takes
whole steps until its elapsed time reaches A’s. Read both `sample.Time`
values. For an explicit numeric test across families use
`LeniaComparison.FromField(width, height, field, "lenia-classic", "lenia-flow")`.

At generation 200, mass is about 22.43 in A and 24.11 in B. This short
run measures the response to one edit. It cannot establish long-term survival.
Speed uses cells per unit of simulated time. A blank CSV value means the
measurement is unknown. See the [behavior definitions](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-behavior.md)
for circular positions, orientation, periods, and split and merge events.

# Search for Lenia creatures

Use **HeatonLife.Core** to search from a live Classic, Asymptotic, Flow
or 3D Classic world. For diffusion comparisons across predefined layouts
use `FlowScenario.Search`. Add **HeatonLife.Lenia.IO** for the
built-in catalog and saved searches.
Start with Orbium virtualis, O2v with T = 320. This short example evaluates
a 3 × 3 grid and three offspring, each on the exact candidate cells and a
held-out perturbation. The horizon is deliberately short for a smoke test.

```csharp
using System;
using System.IO;
using HeatonLife;
using HeatonLife.Lenia.IO;

var source = LeniaCatalog.Get("chan-5eee3cb8e158551d").CreateWorld();
var recipe = new LeniaSearchRecipe(source, size: 3, horizon: 12, warmup: 4, interval: 2,
    objective: LeniaObjective.Mover, rounds: 1, batchSize: 3, seed: 42,
    mutateCells: true, validationSeeds: new uint[] { 17 });
Console.WriteLine($"{recipe.Simulations} simulations, {recipe.Work} updates");

var search = new LeniaSearch(recipe);
search.Advance(workers: 2);
File.WriteAllBytes("orbium.hsearch", LeniaSearchFile.Write(search));
search = LeniaSearchFile.Read(File.ReadAllBytes("orbium.hsearch"));
search.Run(workers: 2, progress: s => Console.WriteLine($"{s.NextId}/{s.Recipe.Total}"));
var center = search.At(row: 1, column: 1);
Console.WriteLine($"{center.Outcome(speedThreshold: 0.1)} at {center.Speed} cells per time unit");

foreach (var winner in search.Elites)
{
    var world = winner.CreateWorld();
    File.WriteAllBytes($"bin-{winner.Bin}.hlenia", LeniaExperiment.Write(world));
    Console.WriteLine($"Bin {winner.Bin}, candidate {winner.Id}, score {winner.Score}");
}
```

### Search 3D Classic and extended Flow

Start with Diguttome saliens and a two-channel Flow course. Each search
pauses after nine candidates, then resumes for four offspring. The
scoring channel and growth interaction both default to zero. Both
profiles vary μ and σ and can edit starting cells. Transport and
kernel settings stay fixed. These short trials demonstrate exchange.

```csharp
using HeatonLife;
using HeatonLife.Lenia.IO;

var volume = LeniaVolumeCatalog.Get("chan3d-003").CreateWorld(32, 32, 32);
var flow = LeniaCourse.Create(LeniaCourse.Published, 3);
var options = new LeniaSearchOptions(LeniaSearchMethod.CmaMe,
    LeniaDescriptor.Speed, LeniaDescriptor.Mass, 5, true, 3, 2, 1);
var recipes = new[] {
    new LeniaSearchRecipe(volume, options, size: 3, horizon: 8, warmup: 2,
        interval: 2, rounds: 1, batchSize: 4, mutateCells: true),
    new LeniaSearchRecipe(flow, options, size: 3, horizon: 8, warmup: 2,
        interval: 2, rounds: 1, batchSize: 4, mutateCells: true)
};
foreach (var recipe in recipes)
{
    var run = new LeniaSearch(recipe);
    while (run.NextId < 9) run.Advance();
    var winner = LeniaSearchFile.Read(LeniaSearchFile.Write(run)).Run().Best!;
    int count = recipe.IsVolume ? winner.CreateVolume().State.Length
                                : winner.CreateWorld().State.Length;
    System.Console.WriteLine($"Winner {winner.Id}, {count} density values");
}
```

For extended Flow set `channel` and `interaction` independently. To replay
the original rule on the candidate's cells, use `Compare()`
or `CreateControlVolume()` on the result.

### Review a discovery

Use HeatonLife.Core for search, tracking and validation. HeatonLife.Lenia.IO
provides the catalog, .hsearch exchange and nearest-start comparison.
This is the same recipe as the Python example. Candidate 4 is Orbium.

```csharp
using HeatonLife;
using HeatonLife.Lenia.IO;
using System.IO;

var world = LeniaCatalog.Get("chan-d6475252fc81b1c0").CreateWorld(64, 64);
var options = new LeniaSearchOptions(LeniaSearchMethod.CmaMe,
    LeniaDescriptor.Speed, LeniaDescriptor.Mass, 5, true, 3, 2, 1);
var recipe = new LeniaSearchRecipe(world, options, size: 3, horizon: 12,
    warmup: 4, interval: 2, rounds: 6, batchSize: 4, mutateCells: true);
var discovery = new LeniaSearch(recipe);
while (discovery.NextId < 17) discovery.Advance();
File.WriteAllBytes("paused.hsearch", LeniaSearchFile.Write(discovery));
var continued = LeniaSearchFile.Read(File.ReadAllBytes("paused.hsearch")).Run();
var candidate = continued.Results[4];
var matches = LeniaNovelty.Find(candidate, continued);
var close = LeniaNovelty.NearTie(candidate, continued);
var report = LeniaValidation.Validate(candidate, new[] { 32, 128 });
File.WriteAllText("review.csv", report.ToCsv());
```

Use `continued.Lineage(candidate.Id)` to follow the parent chain. Supply
a different archive to `Find` for a cross-search match. `NearTie` compares
scores in one search. Use `LeniaValidation.Crossing(world)` on bounded Flow.
The [challenge and measurement rules](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-validation.md)
are shared with Python and the Unity app.

### Limit search memory

`recipe.WorkerBytes` estimates one worker’s private simulation, FFT buffers,
perturbation scratch and tracking state. Allow space separately for the
source, recipe, growing archive, GUI and any concurrent work. The default
worker budget is 512 MiB or enough for one worker, whichever is greater.
An explicit allowance must fit at least one worker. For example, use a
128 MiB allowance for Orbium and request up to eight workers.

```csharp
long budget = 128L << 20;
int workers = recipe.WorkerLimit(8, budget);
var bounded = new LeniaSearch(recipe, memoryBytes: budget);
bounded.Run(workers);
```

Use `search.Recipe.WorkerLimit(8, budget)` again after reopening an archive.
Execution limits stay local to the host. The search keeps the same batch
boundaries, random streams, rankings and archive bytes. `Run` reuses each
worker’s private world and tracker across batches. `Advance` releases its
worker references at each batch boundary.

### Search options

For a wider exploration, use `new LeniaSearchRecipe(source)`. The default
9 × 9 grid varies μ along columns and σ along rows. The exact current field
and generation are frozen at capture. Use `muMin`, `muMax`, `sigmaMin` and
`sigmaMax` for explicit ranges. Each additional round produces `batchSize`
proposals. For a simple rule these can change radius, time increment and
ordered ring weights as well. Set `mutateCells: true` to allow a one-cell
edit per offspring. Kernel and growth functions stay fixed.

For expanded rules pass `channel:` and `interaction:` to `LeniaSearchRecipe`.
The search varies only the selected interaction’s μ and σ. Scoring, cell
edits and validation perturbations use the selected channel. `result.Target`
exposes the selected parameters and `result.CreateWorld()` restores every
channel. Expanded checkpoints preserve both selections and the other edges.

Each result keeps its measurements in `Runs`, with the primary run first.
Changing the display speed threshold never changes the score. The lowest
trial score determines fitness. `Elites` retains the highest positive score
per speed and mean area bin. Try `LeniaObjective.Oscillator` for recurring
mass or `LeniaObjective.Replicator` for sustained, separated descendants.
Check `Primary.Period`, `Primary.Replicated` and the validation trials before
drawing conclusions. Longer runs can reveal delayed collapse or expansion.

Call `result.Compare()` to replay the original and selected rules on the same
candidate cells. Use `new LeniaSearch(result.Nearby())` for a finer sweep.
Pass a `CancellationToken` to `Run` or `Advance` to stop without losing completed
batches. Save a checkpoint from the progress callback or after the call
returns. A checkpoint includes the recipe, candidate lineage and measurements
needed for resumption. A single `.hlenia` file opens the exact editable start.

See the [search specification](https://github.com/jeffheaton/heaton-life/blob/main/spec/lenia-search.md)
for mutation bounds, scoring and reproducibility. Long chaotic runs can
rank candidates differently across platforms. Save the archive with your
selected worlds.

# Exchange Classic Lenia creatures

```csharp
using System;
using HeatonLife.Lenia.IO;

string json = LeniaCatalog.WriteMany(LeniaCatalog.BuiltIn);
var imported = LeniaCatalog.ReadMany(json); // Also accepts the full animals.json text.
foreach (var creature in imported.Search("O2v"))
    Console.WriteLine($"{creature.Id} {creature.Rule.T}"); // Separate IDs for T = 320 and T = 1280.
var orbium = imported.Get("chan-d6475252fc81b1c0");
string record = LeniaCatalog.Write(orbium); // Original crop and rule.
var world = orbium.CreateWorld();
world.Step(10);
string fieldJson = LeniaCatalog.WriteWorld(world, orbium.Code, orbium.Name, orbium.CName);
```

Use `LeniaCatalog.WriteMany(imported.Search("O2v"))` to exchange just the
matches. Reading Chan's complete file yields 530 entries and a
`SkippedCount` of 18 for the other families. Pass a `CancellationToken` to
`ReadMany` or `WriteMany` to cancel the entire operation. World export
rounds cells to 8 bits. Use `crop: (x, y, width, height)` for a rectangle.
Opening that JSON starts a new world at generation zero. Keep a `.hlenia`
file for full precision, the generation and the original reset point.

# Resume an exact Classic world

```csharp
using System;
using HeatonLife;
using HeatonLife.Lenia.IO;

var creature = LeniaCatalog.Get("chan-96ba9af8df7fa144"); // 3GH2s
var world = creature.CreateWorld();
world.Step(10);
var saved = world.Snapshot();
var metadata = LeniaRuleStorage.Write(saved.Rule);
var rule = LeniaRuleStorage.Read(metadata);
var checkpoint = new LeniaSnapshot(saved.Width, saved.Height, saved.Generation,
    rule, saved.State, saved.Start, saved.StartGeneration, saved.Seed, saved.Source);
var resumed = checkpoint.Restore();
Console.WriteLine(resumed.Generation == 10 && saved.State.SequenceEqual(StateCodec.Save(resumed)));
resumed.Reset(); // Original cells at generation zero.
Console.WriteLine(resumed.Generation == 0 && saved.Start.SequenceEqual(StateCodec.Save(resumed)));
```

A Classic snapshot carries both generations, the seed, the rule, any source
metadata and two planes of row-major little-endian doubles. The versioned rule keeps
fractional ring weights and the chosen time parameter. The reader also accepts
legacy radius, mu, sigma and dt settings. A catalog lookup is unnecessary.

`world.WithRule(rule)` preserves the live cells, generation and reset point.
`creature.Stamp(world, x, y)` wraps at the edges. Pass `allowMismatch: true`
to keep the destination rule or `adoptRule: true` to switch rules and stamp
the specimen together. To exchange a captured
rectangle as Chan JSON, pass its rule and row-major cells to
`LeniaCatalog.WriteCells`.

# Driving it from a host

Every time-stepped system (the cellular automata, the three Lenias, boids, and
Gray-Scott) implements `ISimulation` (`Width`, `Height`, `Generation`, `Step`, and
`Reset`) plus one of three frame-source interfaces, depending on what its frame holds:
`IIndexedFrameSource` (palette indices), `IFloatFrameSource` (floats in `[0, 1]`), or
`IRgbFrameSource` (RGB bytes). A host such as a Unity adapter can therefore drive any
of them through one code path, and the `WriteFrame` and `Colormaps.Apply*` overloads
that take an output buffer never allocate:

```csharp
using HeatonLife;

var sim = new GrayScott(256, 256, feed: 0.0545, kill: 0.062);   // the "Coral" preset
var frame = new double[sim.Width * sim.Height];
var rgba = new byte[frame.Length * 4];
var lut = Colormaps.Get("ice");

// Each tick of the game loop:
sim.Step();
sim.WriteFrame(frame);
Colormaps.ApplyFloatRgba(frame, lut, rgba);   // RGBA32, ready for Texture2D.SetPixelData
```

The fractals are renderers rather than simulations: `Render(width, height, viewport)`
returns a new field of doubles in `[0, 1]`, which you colormap exactly like an
`IFloatFrameSource` frame, as the deep-zoom sample above does.

The built-in colormaps are `gray`, `phosphor`, `fire`, `ice`, `violet`, `wireworld`, and
`rainbow` (`Colormaps.Names` lists them). For fractals there are also four cyclic
palettes, `deep`, `classic`, `embers` and `glacier` (`Colormaps.CyclicNames`), which
`Colormaps.ApplyPhase` wraps around: with `FractalColor.DepthPhase` a point keeps its
color at every zoom, so a dive does not flicker the way a per-frame stretch does.

# Checking the runtime

The identical results rest on IEEE-754 double arithmetic with no fused multiply-add
contraction, no flush-to-zero, and no extended precision. A host that runs the library
somewhere unusual (Unity's IL2CPP on a phone, Mono, WebGL) can confirm that its runtime
keeps that contract with the platform self-check: 22 checks against answers embedded in
the assembly, needing no files and taking well under a second on a phone. Run it once,
and off the main thread wherever the host has threads (WebGL has none, so there it runs
on the main thread):

```csharp
using HeatonLife;

bool ok = SelfCheck.Run(out string report);   // report: one PASS/FAIL line per check

// Or gate a feature on exactly what a failure would invalidate:
SelfCheck.Result[] results = SelfCheck.RunAll();
bool deepZoomSafe = SelfCheck.Passed(results, SelfCheckScope.T1 | SelfCheckScope.T2);
```

# Planets

Use `PlanetsSession.Create("solar-earth", 20005)` to start a planet at age zero. Advance the clock to follow species, settlements, and technology. Python and .NET can reopen each other’s saved worlds. [Planets API guide](../docs/planet-integration/planets.md)

# Helpful Links

- [Repository](https://github.com/jeffheaton/heaton-life) — specifications, conformance vectors, and the Python implementation
- [Algorithm specifications](https://github.com/jeffheaton/heaton-life/tree/main/spec)
- [Python package](https://pypi.org/project/heaton-life/) and its [intro notebook](https://github.com/jeffheaton/heaton-life/blob/main/python/examples/heaton_life_intro.ipynb), which runs in Colab and shows the same systems
- [Release notes](https://github.com/jeffheaton/heaton-life/blob/main/CHANGELOG.md) — what changed in each version
- [Bug tracker](https://github.com/jeffheaton/heaton-life/issues)

# Development

To work on the library itself, see the
[development guide](https://github.com/jeffheaton/heaton-life/blob/main/dotnet/DEVELOPMENT.md).
It covers building, running the checks, keeping the port in step with the Python
implementation, and making a release.
