using System.Globalization;
using System.Text.Json;
using PlanetsEarthComparison;

const string usage = """
    Usage: PlanetsEarthComparison SEED fixed|drift OUTPUT.json [--continuity] [--terrain-seed N] [--drift-profile plate-drift-v1|plate-drift-v2]

    Run one Solar Earth from formation to 4.54 billion years, without intervention.
    Choose fixed for the original terrain or drift for gradual plate motion.
    SEED is a nonnegative 32-bit evolutionary seed. The original cohort is 20001–20100.
    The terrain seed defaults to the original starting map (77003). Choose the same terrain seed for both arms.
    New drift histories use plate-drift-v2. Select plate-drift-v1 to reproduce the original pilot.
    Add --continuity to measure Digital service and uninterrupted Planetary years worldwide and by civilization.
    The result replaces OUTPUT.json only after the full history completes.
    """;

if (args.Length == 1 && args[0] is "--help" or "-h")
{
    Console.WriteLine(usage);
    return 0;
}
int terrainSeed = 77003;
bool continuity = false;
string driftProfile = "plate-drift-v2";
if (args.Length < 3
    || !int.TryParse(args[0], NumberStyles.None, CultureInfo.InvariantCulture, out int seed)
    || args[1] is not ("fixed" or "drift") || string.IsNullOrWhiteSpace(args[2]))
{
    Console.Error.WriteLine(usage);
    return 2;
}
for (int i = 3; i < args.Length; i++)
{
    if (args[i] == "--continuity" && !continuity)
    {
        continuity = true;
        continue;
    }
    if (i + 1 < args.Length && args[i] == "--terrain-seed" && int.TryParse(args[i + 1], NumberStyles.None, CultureInfo.InvariantCulture, out terrainSeed))
    {
        i++;
        continue;
    }
    if (i + 1 < args.Length && args[i] == "--drift-profile" && args[i + 1] is "plate-drift-v1" or "plate-drift-v2")
    {
        driftProfile = args[++i];
        continue;
    }
    Console.Error.WriteLine(usage);
    return 2;
}

try
{
    string file = Path.GetFullPath(args[2]);
    string directory = Path.GetDirectoryName(file) ?? throw new ArgumentException("Choose an output file.");
    Directory.CreateDirectory(directory);
    object result = EarthHistory.Run(seed, args[1], terrainSeed, driftProfile, continuity);
    string temporary = Path.Combine(directory, $".{Path.GetFileName(file)}.{Guid.NewGuid():N}.partial");
    try
    {
        var options = new JsonSerializerOptions { PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower };
        using (FileStream stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write))
        {
            JsonSerializer.Serialize(stream, result, options);
        }
        File.Move(temporary, file, overwrite: true);
    }
    finally
    {
        File.Delete(temporary);
    }
    return 0;
}
catch (Exception e) when (e is IOException or InvalidDataException or UnauthorizedAccessException or ArgumentException or InvalidOperationException)
{
    Console.Error.WriteLine($"Earth {seed} ({args[1]}): {e.Message}");
    return 1;
}
