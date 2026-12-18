// Run in Release. See spec/lenia-performance.md for the protocol.
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using HeatonLife;
using HeatonLife.Lenia.IO;

CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
Console.Error.WriteLine($"{RuntimeInformation.FrameworkDescription}, {RuntimeInformation.ProcessArchitecture}");
Console.WriteLine("case,operation,workers,samples,median_ms,p95_ms,peak_rss_mib,allocated_bytes,sha256");
long sampledPeak = 0;
using var process = Process.GetCurrentProcess();

void Measure(string name, string operation, int count, Action run, Func<byte[]> fingerprint, int workers = 1)
{
    double[] samples = new double[count];
    long[] bytes = new long[count];
    for (int i = 0; i < count; i++)
    {
        long before = GC.GetTotalAllocatedBytes(true);
        long start = Stopwatch.GetTimestamp();
        run();
        samples[i] = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
        bytes[i] = GC.GetTotalAllocatedBytes(true) - before;
    }
    Report(name, operation, samples, bytes, fingerprint(), workers);
}

void Report(string name, string operation, double[] samples, long[] bytes, byte[] data, int workers)
{
    process.Refresh();
    Array.Sort(samples);
    Array.Sort(bytes);
    int n = samples.Length;
    string digest = data.Length > 0 ? Convert.ToHexStringLower(SHA256.HashData(data)) : "";
    // PeakWorkingSet64 can return zero on macOS. Keep a high-water
    // mark of the working sets sampled at the end of each operation.
    sampledPeak = Math.Max(sampledPeak, Math.Max(process.PeakWorkingSet64, process.WorkingSet64));
    double rss = sampledPeak / 1048576.0;
    string allocation = operation == "cancel" ? "" : bytes[n / 2].ToString(CultureInfo.InvariantCulture);
    Console.WriteLine($"{name},{operation},{workers},{n},{samples[n / 2]:R},{samples[(int)Math.Ceiling(.95 * n) - 1]:R},{rss:R},{allocation},{digest}");
}

byte[] Cells(ReadOnlySpan<double> values) => MemoryMarshal.AsBytes(values).ToArray();

IReadOnlyList<LeniaSpecimen> catalog = null!;
Measure("catalog", "cold", 1, () => catalog = LeniaCatalog.BuiltIn,
    () => Encoding.UTF8.GetBytes(string.Concat(catalog.Select(i => i.Id))));
if (catalog.Count != 530) throw new InvalidDataException("Unexpected catalog count.");
var orbium = LeniaCatalog.Get("chan-5eee3cb8e158551d");
ClassicLenia first = null!;
Measure("catalog", "first_world", 1, () => first = orbium.CreateWorld(), () => Cells(first.State));
Measure("catalog", "reopen", 11, () => first = orbium.CreateWorld(), () => Cells(first.State));

void World(string name, Func<LeniaBase> create)
{
    LeniaBase w = null!;
    Measure(name, "create", 1, () => w = create(), () => Cells(w.State));
    LeniaDiagnostics d = null!;
    Measure(name, "first_preview", 1, () =>
    {
        d = new LeniaDiagnostics(w.Width, w.Height, w is FlowLenia, w.Channels);
        w.Preview(d);
    }, () => Cells(d.Next));
    Measure(name, "preview", 7, () => w.Preview(d), () => Cells(d.Next));
    w.Step(3);
    Measure(name, "step", 21, () => w.Step(), () => LeniaExperiment.Write(w));
    if (name != "classic256") return;
    int radius = 13;
    Measure(name, "kernel_rebuild", 11, () => w.Reconfigure(LeniaRule.FromDt(++radius, .15, .017, .1)),
        () => { w.Preview(d); return Cells(d.Next); });
}

World("classic128", () => new ClassicLenia(128, 128));
World("classic256", () => new ClassicLenia(256, 256));
World("classic512", () => new ClassicLenia(512, 512));
World("classic320x192", () => new ClassicLenia(320, 192));
World("classic1024", () => new ClassicLenia(1024, 1024));
World("expanded256", () => LeniaExpanded.Example());
World("flow128", () => new FlowLenia(128, 128));
World("local64", () => FlowLenia.Example());

void Search(string name, ClassicLenia source)
{
    var recipe = new LeniaSearchRecipe(source, 3, 8, 2, 2, rounds: 2, batchSize: 4, mutateCells: true);
    byte[]? expected = null;
    foreach (int workers in new[] { 1, 4 })
    {
        byte[] data = Array.Empty<byte>();
        Measure(name, "search", 3, () =>
        {
            data = LeniaSearchFile.Write(new LeniaSearch(recipe).Run(workers));
        }, () => data, workers);
        if (expected != null && !data.SequenceEqual(expected))
            throw new InvalidDataException("Worker count changed the search archive.");
        expected = data;
    }
}

Search("classic128", new ClassicLenia(128, 128));
var expanded = LeniaExpanded.Example();
Search("expanded128", LeniaExpanded.Read(LeniaExpanded.Write(expanded, (64, 64, 128, 128)), 128, 128));
var recipe = new LeniaSearchRecipe(orbium.CreateWorld(), 3, 512, 16, 4);
var delays = new double[5];
for (int i = 0; i < delays.Length; i++)
{
    using var stop = new CancellationTokenSource();
    var search = new LeniaSearch(recipe);
    var task = Task.Run(() => search.Advance(4, stop.Token));
    Thread.Sleep(5);
    long start = Stopwatch.GetTimestamp();
    stop.Cancel();
    if (task.GetAwaiter().GetResult() || search.Results.Count != 0)
        throw new InvalidOperationException("A canceled batch committed.");
    delays[i] = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
}
Report("orbium256", "cancel", delays, new long[5], Array.Empty<byte>(), 4);
