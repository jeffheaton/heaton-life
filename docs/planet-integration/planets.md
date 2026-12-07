# Using the Planets engine

Use `PlanetsSession` to run a planet from a hot, lifeless beginning or from an observed historical state. Both starting conditions advance through the same ecology, demography, and technology rules. Python runs its own implementation using the regular Heaton Life dependencies. C# runs the implementation in the dependency-free .NET Standard 2.1 assembly used by Unity. Both take the same planet configuration and evolutionary seed.

If your C# code used the previous API, rename `FormationSession` to `PlanetsSession`. Both native libraries can open saves written under the earlier name.

## Start the clock and inspect a place

In Python

```python
from heaton_life.planet import PlanetsSession

world = PlanetsSession.create("solar-earth", 20005)
world.advance_to(44_000_000)
view = world.snapshot()
place = world.inspect_region(555)
print(view.age_years, [(g.group, g.living_species) for g in view.groups])
print(place.habitat, place.depth_km)
```

In C#

```csharp
using HeatonLife.Planet;

var world = PlanetsSession.Create("solar-earth", 20005);
world.AdvanceTo(44_000_000);
var view = world.Snapshot();
var place = world.InspectRegion(555);
System.Console.WriteLine($"{view.AgeYears} years, {place.Habitat}, {place.DepthKm} km");
```

A custom planet can supply a `PlanetConfig` in place of the starter ID. The configuration determines the terrain and climate. The second argument sets the evolutionary random streams. The clock takes whole years since formation, up to ten billion. The regional food web normally advances once per million years. An active impact winter also has annual effects. Dated surveys open at their recorded ages. A surveyed Modern Earth starts with regional human counts and functioning infrastructure. The first ordinary regional ecology update follows the same million-year cadence as a generated world.

Use a world snapshot for the clock, the twelve groups' living-species counts and biomass, settlements, and the number of working Digital links. Current technology tells the player what residents can operate today. Peak technology records the highest level the society system has observed. Biomass is the model's amount of living material. It uses units normalized to planetary area. A region snapshot contains habitat, water depth, locally resolved groups and settlements. The earliest microbial populations are tracked at the planetary scale. Copy a snapshot when the clock advances or a selection changes.

## Inspect civic agreements and wars

Use `world.world.territories` in Python or `world.World.Territories` in C# for a snapshot of current local agreements. The region identifies the shared site. The civic IDs identify the participants, the current holder of exclusive rights and any outside guarantor. A settlement’s residents retain their own civilization IDs. The ordinary settlement census reports where they live.

Use `world.world.conflict_history` or `world.World.ConflictHistory` to reconstruct what changed. Each receipt gives the planet age, participants, phase and reason. Territorial receipts also expose the council’s public reading of conditions, the terms reached and recorded food costs. A player advancing a large interval can use `world.advance_to_next_war(age)` or `world.AdvanceToNextWar(age)` to stop on the actual year of the next declaration or nuclear escalation. The ordinary advance continues to the specified age. [Political rules and example cases](../../spec/planets.md#territorial-competition-and-civic-agreements)

## Save, reopen and intervene

In Python

```python
world.trigger_asteroid_impact(555)
world.save("my-earth.planets.json")
resumed = PlanetsSession.load("my-earth.planets.json")
```

In C#

```csharp
world.TriggerAsteroidImpact(555);
using (var stream = System.IO.File.Create("my-earth.planets.json"))
    world.Save(stream);
using var input = System.IO.File.OpenRead("my-earth.planets.json");
var resumed = PlanetsSession.Load(input);
```

The UTF-8 JSON replay records the model ID, original configuration, evolutionary seed, age and ordered player actions. Either library can open it. Loading runs the history again to reconstruct state. An older recipe keeps its stored terrain, age and impacts and runs under the current rules, so its political history and other outcomes can change. The session exposes the source ID in `UpgradedFromModel` (.NET) or `upgraded_from_model` (Python). A new Solar Earth starts with moving plates. Run long advances and loads on the simulation worker, then send a detached snapshot to the UI. Give each session one owner while it advances.

Unity’s Worlds screen uses PlanetsSession for every starter and for custom worlds. A procedural suggested age advances the selected evolution seed to that point in its formation history. The five historical Earths and the two Copper Basin surveys start from supplied observations. World and region counts come from the same native snapshots. A retired full-state prototype save is identified when players try to open it. Its file stays intact.

## Opening at the catalog age

In C#, `PlanetStarters.Open(id, evolutionSeed: seed)` opens at the suggested or surveyed age. In Python use `load_starter(id, seed=seed)`. For a procedural world, starting at formation with the same seed and advancing to that age produces the same state. Starting at formation on a dated survey opens its earliest recorded observation.

The snapshot provides total animal and intelligent populations, and a species breakdown. The numbers are integer counts in both native libraries. Regional counts and world counts refer to the same animals. Copper Basin stores the standing ruins and buried traces recorded in each region in its opening. [Demography and replay rules](../../spec/planets.md)

## Keeping the two implementations in step

When a rule changes, update its Python and C# implementations together. Preserve the order of updates, random draws, and operations on floating-point values. A tiny difference in a terrain height can eventually change which settlement receives a scarce resource.

Use a generated Solar Earth together with the dated Modern Earth survey to compare replay across languages. Check the ordered events, civilizations, settlement populations, rights and working capabilities at the same age and model version. Earlier reference histories describe the model version that produced them. An impacted world exercises another part of the contract. Save it while the impact winter is active, reopen it in the other runtime, and compare the next update. The portable save format and the shared reference cases allow each library to run its own tests independently. [Planets clock and replay specification](../../spec/planets.md)
