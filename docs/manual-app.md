# Heaton Life User Guide — Windows & macOS

Heaton Life lets you experiment with **emergence**, the way simple rules give rise to complex behavior. Try [Planets](#planets) to watch life spread across a changing world, grow a pattern in Conway’s Game of Life, breed new MergeLife rules, or explore a fractal. Each world gets its own place in your library.

Simulations run on your device. You choose when to export a copy or open an external link. See the [privacy policy](privacy.md).

> **Keyboard shortcuts** are written as `Ctrl+O / ⌘O`: use the **Ctrl** key on Windows and the **Command (⌘)** key on a Mac. **Alt** on Windows is **Option (⌥)** on a Mac, and **Shift** is **⇧**. A shortcut written as a single key, such as `Space` or `D`, is the same on both.

There is a separate guide for [iPhone, iPad, and Android](manual-mobile.md).

---

## Families, Rules, and Worlds

Three words come up everywhere in Heaton Life:

- A **family** is a form of physics — MergeLife, Life-like, Generations, Wireworld, Classic Lenia, and so on. Each family is one tile in the New-world picker.
- A **rule** is the set of constants inside a family: a Life-like rulestring such as `B3/S23`, a Generations rule such as `B2/S/C3`, a MergeLife rule code such as `1c48-9004-8831-41be-2804-8f50-9901-db18`, a Cyclic state count. The same family with a different rule is a parallel universe with different physics — a pattern moved from one rule to another usually dies within a step. That is not a bug; hunting for the patterns that survive the move is half the fun.
- A **world** runs one rule and keeps its parameters, starting seed or cells, current state, and generation (age). A world stays the same world through running, pausing, editing, saving, and reloading.

For a grid simulation, you can often change the rule within its family. [Planets](#planets) uses a shared set of rules and measures age in years. You can change the starting conditions or intervene as the planet evolves.

## Getting Started

The **worlds library** shows a card for each saved world. Choose a card to continue, or use **+ New world** to start your first one.

<img src="manual/app-library.jpg" alt="The worlds library" width="1024">

Along the bottom:

- **+ New world** — Opens the picker (see [Creating a World](#creating-a-world)).
- **Import** — Choose a [file type](#importing-patterns), **Open any file** to let Heaton Life identify it, or **From clipboard** to make a world from a copied pattern.

The **☰** button in the top-right corner opens the **MENU**:

- **New World from Clipboard** — Makes a world from the pattern you copied last (see [Importing Patterns](#importing-patterns)).
- **Evolve MergeLife** — The rule breeder (see [Evolving MergeLife Rules](#evolving-mergelife-rules)).
- **Heaton Life Manual** — This guide.
- **About** — Find the app and library build details for a bug report, along with **Privacy Policy** and **Planet data credits**.
- **Interface size** — **90%**, **100%**, **115%**, or **130%**: makes every control larger or smaller. It applies at once and is remembered.
- **Keyboard Shortcuts** — See and change every shortcut (see [Keyboard Shortcuts](#keyboard-shortcuts)).

<img src="manual/app-menu.jpg" alt="The MENU" width="368">

Use **★** to mark a favorite. Choose **…** to rename or duplicate a world, or to export a planet checkpoint. Choose **×** and then **Delete** to remove a world permanently. To delete several worlds, check **Don't ask again for 10 minutes** before choosing **Delete**. Each **×** then deletes a world immediately until the 10 minutes are up or you quit the app. Choosing **Keep** leaves confirmations on.

Along the top of the window (Windows) or the top of the screen (Mac) is a standard menu bar: **File**, **Edit**, **Control**, **View**, and **Help** (a Mac adds its usual **Window** menu). Nearly every command in the app is in one of them, with its shortcut beside it, and a command that can't act right now is grayed out. **About Heaton Life** is in the app menu on a Mac and at the bottom of **Help** on Windows. Hover over any toolbar button for a moment to see its name and shortcut.

## Creating a World

**+ New world** opens a picker with five categories. Choose [**Planets**](#planets) for a globe, or pick a family from the other four categories below.

- **Cellular Automata** — MergeLife, Life-like, HashLife, Generations, Larger than Life, Rule Table, Elementary, Cyclic, Wireworld.
- **Continuous Fields** — [Classic](#classic-lenia-creatures) (including [Expanded Lenia](#expanded-lenia)), Asymptotic, and Flow Lenia, plus Gray-Scott.
- **Swarms** — [Boids 2D and Boids 3D](#experiment-with-a-flock).
- **Fractals** — Mandelbrot, Julia, Burning Ship, Newton (see [Fractals](#fractals)).

<img src="manual/app-picker.jpg" alt="New world: pick a category" width="1024">

MergeLife opens a gallery of live previews so you can pick a starting rule. Planets opens a selection of starting worlds and a custom planet builder.

<img src="manual/app-picker-ca.jpg" alt="The Cellular Automata families" width="1024">

| Family | What you get |
|---|---|
| **Planets** | A globe with a changing climate, ecosystems, and civilizations. See [Planets](#planets) for your first experiment. |
| **MergeLife** | Colorful cellular automata where every rule is an eight-group hex code. Thousands of rules exist; the gallery's featured ones are a starting point, and the [evolver](#evolving-mergelife-rules) breeds new ones. |
| **Life-like** | Conway's Game of Life and its relatives — rulestrings like `B3/S23` (born with 3 neighbors, survive with 2 or 3), plus isotropic, hexagonal, von Neumann, and MAP rules and the History and Super variants (see [Life-like rules](#life-like-rules)). Presets: Conway soup, HighLife, Seeds, Day & Night, Maze, Diamoeba. |
| **HashLife** | Life on a plane with no edges, where patterns of millions of cells run and one step can leap any number of generations (see [The Unbounded World](#the-unbounded-world-hashlife)). |
| **Generations** | Life-like rules whose cells take time to die, fading through dying states: `B2/S/C3` is Brian's Brain. Presets: Brian's Brain, Star Wars, Frogs, Sticks, Fireworks, Bloomerang. |
| **Larger than Life** | Life with wide neighborhoods — a box, diamond, or circle of any range up to 500 — written like `R5,C0,M1,S34..58,B34..45,NM`. Presets: Bosco's Rule, Majority, Waffle, Globe, Diamond, Circle, Five states. |
| **Rule Table** | Any rule a `.rule` file defines, with 2 to 256 states. The presets are classics re-authored from their publications: Langton's loops, Byl's loop, the Evoloop, Langton's ant, Ant LLRR, and Ant RLR. Open any other `.rule` file to make a world of its rule. |
| **Elementary** | Wolfram's one-dimensional rules 0–255 (Rule 30, Rule 90's Sierpinski triangle, Rule 110), drawn one row per generation. |
| **Cyclic** | N states that each consume the one before them, growing spirals and demons. |
| **Wireworld** | Electrons on wires: Empty, Head, Tail, and Conductor cells. Build circuits — the zoo ships a clock and a diode. |
| **Classic / Asymptotic / Flow** | Lenia — continuous-valued Life with smooth neighborhoods, where gliding solitons and other lifeforms emerge. |
| **Gray-Scott** | Reaction-diffusion chemistry: spots, stripes, and dividing blobs from two reacting substances. |
| **Boids 2D / Boids 3D** | Watch birds form groups, split apart, and rejoin as each bird responds to its neighbors. |

<img src="manual/app-rule-table.jpg" alt="Langton's loops reproducing in a Rule Table world" width="1024">

New worlds join your library automatically. Return to **Worlds** to save your progress. Most grid worlds start with a shape that fits your window.

## Experiment with a Flock

Choose **+ New world → Swarms**. The two live previews show the same flocking rules in different spaces. Older Reynolds worlds open in their original dimension.

- **Boids 2D** gives you a view from above. Click to scatter nearby birds or right-click to attract them. **Show links** draws lines to up to three nearby birds within sight.
- **Boids 3D** lets birds fly through a box. Drag to orbit, scroll to zoom, and choose **Follow bird** to ride behind the gold bird. Choose **Fit** to see the whole flock again.

If the view buttons are hidden, click **Tools**. Use the settings panel to try these experiments.

In the settings panel, click **Size** or press **⌥⌘S** on Mac (**Ctrl+Alt+S** on Windows). Set **Width** and **Height** in 2D, plus **Depth** in 3D. Try **Double all** to enlarge every side, or **Double depth** to extend only the 3D flight path. Choose **Change Size** to apply. Each side can range from 8 to 8,192 units. New 3D flocks start at 512 × 320 × 768.

Resizing pauses the flock and fits the camera to the new space. Each bird keeps its relative position, speed, and direction. The reset point resizes too. **Undo** restores the previous size. Resizing closes any recorded timeline. If the birds spread too far apart to flock, increase **Sight range** or **Count**.

**Big Bang** starts all the birds in the center, flying in different directions. **Reseed** scatters them at random. Switch **Edges** between **Wrap** to let birds reappear on the opposite side and **Bounce** to keep them inside the walls.

Try turning **Alignment** up to get the birds flying in the same direction. Raise **Cohesion** to pull groups together or **Separation** to give birds more room. These sliders work while the flock flies. **Sight range** controls how far birds look for neighbors. **Personal space** controls how close they get before steering apart.

Changing **Count** keeps the remaining birds in flight, makes the resized flock the new reset point, and clears the old timeline.

## Classic Lenia Creatures

1. Choose **+ New world → Continuous Fields → Classic → Creatures**. You can also open a featured creature directly or choose **Random world** for a fresh field of blobs.
2. Search for `3GH2s` and click **Hydrogeminium saliens** to preview it. The arrows beside **All categories** filter the list. For a direct match, paste a complete ID such as `chan-96ba9af8df7fa144` into the search box. **Cancel** leaves the library unchanged.
3. Choose **Open world**. The creature starts at its original size, centered on a 256 × 256 grid that wraps at the edges. Try **Step** ten times, then **☰ → Reset to start position** to see the starting cells again.

The 530 creatures share 439 distinct codes. Search for `O2v` to compare the two *Orbium virtualis* entries. They have different IDs, sizes, and time scales (T = 320 and T = 1280).

### Experiment with the rule

The settings panel shows the creature’s rule. Scroll down if you need more room.

- **Rings** lists weights from the center outward. Hydrogeminium uses `11/12,11/12,1`.
- Click **Kernel** or **Growth** to cycle functions.
- **T** is the number of steps per time unit and **dt** is the time per step. Edit either one and the other updates.

Changing these settings keeps the current cells, generation, and reset point. Use **Undo** to restore the previous rule.

### Expanded Lenia

In **+ New world → Continuous Fields → Classic**, choose **Multiple kernels** to combine several responses on one field, or choose **Two channels** or **Three channels** to explore interacting fields. These examples come from Bert Chan. To try a second response on a creature you already have open, choose **Add a second kernel** in Classic settings. This duplicates its kernel so you can edit the copy.

Try **Three channels** to see how one field affects another.

1. Scroll to the channel controls in the settings panel. Choose **Ch 2**. Drawing, picking, filling and behavior measurements now use channel 2. Switch **Composite** to **Solo** to see it alone. In the composite, channels 0, 1 and 2 appear in red, green and blue. **Gain** changes the selected channel’s brightness without altering the cells.
2. In the matrix, rows are sources and columns are destinations. Click the count in row 1, column 2 to select **Interaction #5**. Channel and interaction numbers start at zero. When a pair has several kernels, choose its count again to cycle through them.
3. Open **Measure and compare… → Inspect**. Select a cell and use the field button to cycle through views. **Response** shows this kernel’s growth from channel 1. **Contribution** includes the time step and its share of the strength entering channel 2. **Change** shows the actual difference in channel 2 after combining all inputs and clipping the result to [0, 1].
4. Return to settings, set **Strength** to `0` and inspect the same cell again. The response stays the same and the contribution drops to zero. **Undo** restores the original strength. A channel with no positive incoming strength keeps its cells.

**From** and **To** change the selected interaction’s source and destination. **Radius ×** multiplies the base radius. **Kernel**, **Rings**, μ, σ and **Strength** also belong to that interaction. The base radius, **Growth** function and time step apply to the whole network. **Duplicate** and **Remove** change the number of interactions. The channel count is fixed when you open the world. The limits are 8 channels and 64 interactions. Settings show estimated memory use in MiB. A device can refuse a large network even if the grid fits, because each kernel needs memory. Try a smaller grid or fewer interactions before transferring a world to a phone.

**Compare** can vary a parameter of the selected interaction while measuring the selected channel. In **Discover from here…**, choose **Score ch** and an interaction before setting the μ and σ ranges. Changing the interaction resets those ranges. The whole network runs during the search. Replay shows the scored channel and **Create as world** opens all channels.

### Explore a 3D creature

1. Open **New → Classic Lenia → 3D creatures**. Search for `chan3d-003` to start Diguttome saliens. The separate catalog has **36** specimens on 64 × 64 × 64 boards.
2. Click a slice to move the shared crosshairs. XY holds Z fixed, XZ holds Y fixed and YZ holds X fixed. On the fourth view, switch **Maximum** to **Volume** to see how nearer cells obscure deeper cells. **Axis** changes the viewing direction.
3. Pause. Choose **Mark corner**, move the probe to the opposite corner and choose **Fill** with a density from 0 to 1. **Undo** restores the box. **Set start** sets the state to which **Reset** returns.
4. Reopen the volume from **Worlds**. Use **Export** for an exact `.hlenia` copy, including the reset point. **Copy 3D** and **Export 3D JSON** round densities to 8 bits and need at least two Z layers. A 2D paste is rejected.

History holds up to 12 entries depending on memory. Try the original 64³ size if an imported volume exceeds the device budget.

### Compare a learned rule

Open **New → Flow Lenia → Learned course**. The first example uses seed 73, held out during training. **Play** advances the baseline and fitted rule together. The gold cross marks the target. **Score** reports progress toward it over 32 steps as a fraction of the board diagonal. **Crossing** shows the fraction of mass currently past the wall.

Use **Next** to reach the stress case, seed 131. The fitted rule moves closer but sends almost no mass through the distant opening. **Open fitted start as world** makes a separate editable experiment at generation zero. The initial demo uses the published fit. You can train another rule from the same layouts.

The [Mac checks](audits/lenia-research.md) cover **530/530** original Classic creatures, **36/36** 3D specimens and both rules on all seven layouts. These checks ran on macOS.

### Train a rule on your own Flow layouts

1. Start in **New → Flow Lenia → Learned course**. Use **Edit course** to try the published layouts or **New course** to start empty. In an extended Flow world, choose **Train course from here…** in the Flow search panel to capture its current state as the first layout.
2. Choose **Add .hlenia…** to add saved extended Flow experiments. Use the same baseline rule throughout. Each layout retains its current generation, walls, local strengths, sources, sinks, mass counters and scheduled events. A different target alone cannot turn a training start into a held-out example.
3. Use **Prev** and **Next** to set each target and split. Choose at least one training layout and one distinct held-out layout. Use **stress** for optional harder cases. Only training scores determine the winner.
4. Choose the interaction, number of steps, objective and lists of μ and σ values. Start with two values in each list for four candidates. **Progress** measures movement toward the target. **Robustness** compares the response to an event-free control over time. **Recovery** compares them at the final step. Include scheduled disturbances to make the last two objectives useful.
5. Choose **Train course**. The first replay shows the first held-out layout. Compare the baseline and fitted scores, then check the other layouts. Scores cover the entire trial even when replay is paused. A rule that gains distance can still miss the opening. A mass source can also improve the score without moving the original population.

**Save .hcourse…** preserves the inputs for training again. **Export results CSV…** records every selection trial and both final runs per layout. **Export fitted .hlenia…** saves the selected layout at its captured generation. **Open fitted start as world** makes an editable copy. Keep fresh test cases aside if you use the results to tune the grid again.

The [custom course checks](audits/lenia-custom-course.md) ran on the Mac only.

### Running large Lenia worlds

Large steps run in the background. **Pause** lets the current generation
finish. Resume to finish the step. A recorded step keeps its original
length. Closing or saving can wait for work already in progress.

On desktop, Discover uses up to four search workers. The app budgets
about 384 MiB for Lenia work. A larger grid or more connections can reduce
concurrency. Closing Inspect discards a pending preview.

Undo and the timeline may keep fewer frames to leave room for simulation.
If a tool cannot fit another copy of the world, the app reports that limit.
Opening the tool never reduces precision or changes the size of the world.
[Compatibility checks](audits/lenia-performance.md) cover all 530 Classic
creatures, 357 Expanded records and four Flow cases.

### Flow-Lenia experiments

Choose **New world → Continuous Fields → Flow → Two populations**. Two disks share one density field. Each carries a different pair of kernel strengths. Choose **Clumping soup** for the original Flow settings.

1. In **Field**, choose **Population A** or **Population B** and draw where the disks meet. Switch to **Probe** to sample a cell. Cycle the layer button to compare **Identity** (the first strength’s share), **Density**, **Direction** and **Budget**. In an imported multichannel world, **Ch** selects the channel for Density, Direction, population brushes, probes and events. Identity and Budget combine the channels. Identity needs a world with local strengths.
2. Choose **Wall** and draw a barrier. Matter stays on its side when a move hits the wall. Painting over an occupied cell removes that matter. **Erase wall** opens a gap. **Clear walls** leaves the removed matter out. **Source** and **Sink** add or remove matter on channel 0 each step. Check **In** and **Out** for the actual amounts.
3. Choose **Set start**. In **Events**, select a disturbance, enter its generation and amount, then choose **Schedule**. Injection and drainage use zero-based X and Y. Noise uses a seed and covers the selected channel. An event for generation 3 appears at generation 4. Return to **Field** and choose **Replay**, then **Play** to repeat the schedule. **Clear events** also clears it for future replays.
4. Try an obstacle on a copy. In **Search**, enter 16 steps and target (49, 32), choose **upper**, then **Evaluate**. The control keeps your painted walls and rates. The trial adds a barrier with an upper opening and runs the scheduled events. Clear events first to isolate the wall’s effect.
5. Choose **robustness** for average similarity to the control, **recovery** for final similarity or **progress** for movement toward the target. A negative progress score means mass ended farther away on average. **Search** tries three diffusion values on open and upper layouts. It checks the winner on lower and center openings. **Open winner** starts a separate experiment with that setting.

Use **Save experiment…** and **Import** to exchange the entire world, including local strengths, walls, rates, counters and the schedule. Extended Flow uses its own field tools and diffusion search. Partial clipboard and Zoo transfers, resizing and reseeding are unavailable for these worlds. See the [supported profiles](../spec/lenia-flow.md) and [reference results](audits/lenia-flow.md).

### Save and resume a live experiment

In **Classic**, **Asymptotic**, and **Flow → Clumping soup**, type a precise rule value or move its slider. Release the slider to apply one edit. You can edit during playback. Pause first to compare exactly the same generation before and after. The **Blobs** and **Density** controls take effect on the next reseed.

Try **Orbium virtualis** with ID `chan-5eee3cb8e158551d` (T = 320). Pause at generation 150. In the world menu choose **Set start position = current state**. Change **Sigma** from `0.004` to `0.005`, advance to 200, then pause. Each run has its own undo point. **Undo** the run, then the rule change, to return to the original generation 150. **Redo** restores them. When recording, moving through the timeline restores the rule that belonged to each frame. Editing an earlier frame discards the later frames.

- **Reset to start position** restores the chosen cells and generation under the current rule. Even if you changed the radius, the original seeded blobs keep their shape.
- **Reseed** generates fresh cells and sets a new starting point. **Reopen original** opens a separate world from the built-in Classic catalog when the source is known.
- **Save experiment…** writes a portable [`.hlenia` file](../spec/lenia-experiments.md). Use **Worlds → Import → Lenia experiments** to resume in a new world. Python, .NET and the PyQt playground read the same file. It keeps the full rule, seed, source details when available, current and reset cells at full precision, and both generation counters. The undo stack and timeline stay in the running app.
- Use **Export JSON** for a Classic creature that other Lenia tools can read. It rounds cells to eight bits and opens at generation zero.

### Measure behavior and compare runs

In the World settings of **Classic**, **Asymptotic** or **Flow → Clumping soup**, choose **Measure and compare…**. The live world pauses. Use the zoom button at the top to switch between 1× and 8×. The lab’s view and colors leave the cells alone.

**Behavior** records the current field, then samples by generation while you play or step. Choose the plot label to cycle through mass, occupied area, peak, speed and orientation. **Follow** centers the display on a measurable moving body. A dash means there is too little history or the geometry is ambiguous. The center describes the whole field. Widely separated bodies can make it misleading.

- Set the cadence, cell threshold and runaway fraction, then choose **New trace** to clear the old readings and start with those values. The initial settings measure every generation, count cells above 0.05 and flag runaway at 80% occupancy.
- Choose **Extinct** or **Runaway** to toggle automatic pausing. Extinction here means no cells above the chosen threshold. Low values can remain. A long step can stop at a sample boundary.
- **Export CSV** saves the retained samples. The plot shows up to 240. The trace retains up to 4,096 samples and may trim earlier when there are many bodies. Choose **Keep recording** to follow a live rule edit outside the lab. A new field, reset or timeline jump starts a fresh trace. Export before closing the world.

**Inspect** previews the next update without advancing. Use the field button to cycle through the current cells, normalized kernel, potential, growth, change and next cells. Select a cell to see raw numbers. Growth describes the proposed response. Change shows how much the cell actually gained or lost. Flow also shows both velocity components and incoming mass. Flow density can exceed 1. Check the displayed scale when comparing brightness.

**Compare** freezes the current field and copies it into A and B. Try **Orbium virtualis** with T = 320 at generation 150.

1. Leave A at σ = 0.004. Select **Sigma**, enter `0.005` for B and choose **Set B**.
2. **Play both** or **Step both** until generation 200. Large screens show the two runs side by side. Narrow windows use the A/B switch. At this point B has about 24.109 units of mass and 156 cells above 0.05. A has about 22.433 units and 141 cells. These are [short-run observations](audits/lenia-behavior.md).
3. **Export both to CSV** records the two runs with an arm column. **Reset both** restores the shared field and each chosen rule. **Done** returns to the paused live world. Export before leaving Compare or starting another pair.

The variable button also offers **dt**. **By generation** advances both by one. **By simulated time** takes B to the first reachable time at or beyond A’s. Compare the actual elapsed times shown. Use generation alignment if one A step would take more than 256 B steps. For single-channel, single-kernel rules, **Family** uses only the numeric field, with values in [0, 1], and starts both variants at generation zero with [shared defaults](../spec/lenia-behavior.md#controlled-comparisons). The original world and Zoo entry stay in their own family.

### Discover Lenia

Choose **Discover Lenia** on the home menu to begin with Orbium or pick a catalog creature. From a Classic, Asymptotic or Flow world, choose **Discover from here…** in World settings to capture the current rule, cells and generation. Your source stays intact.

**3D Classic** — Choose **3D catalog…** in search setup or use **Discover from here…** in the 3D tools. Try Diguttome saliens (`chan3d-003`). The gallery shows a maximum projection along Z. During paired replay switch between XY, XZ and YZ. Speed uses motion in all three directions. Area counts occupied voxels, and bodies can touch diagonally across any seam. All 36 3D catalog entries participate in the duplicate check.

**Extended Flow** — Choose **Discover from here…** in an experiment’s World settings. Choose the interaction to vary and the channel to measure. Trials advance all channels with the same walls, local strengths, resources, events and clock. Check whether a source keeps replenishing a candidate before interpreting survival. Only archives with matching environments can be compared for duplicate starts.

Both searches vary μ and σ with optional starting density edits. Transport and kernel settings stay fixed. Pause or finish the search before replaying or exporting. For these profiles **Export start…** saves the entire `.hlenia` world in place of a cropped Zoo entry. Keep the `.hsearch` file to resume the search or review its lineage.

1. Try the **3 × 3** grid with zero extra rounds. Columns vary μ and rows vary σ while the starting cells stay fixed. Check the number of simulations and generation updates before choosing **Start search**. A 9 × 9 grid gives a finer view.
2. Choose a mover, oscillator or replicator objective. Increase the horizon to watch longer. The warm-up skips the initial transient. The sampling interval must divide the warm-up and horizon. Extra rounds mutate rules and optionally starting cells. Each selection seed adds a disturbance per candidate. A single objective uses the lowest trial score.
3. Select a finished cell. **E** means extinct, **X** expanded, **S** stationary and **M** moving. Change **Moving at speed ≥** to relabel results without repeating the search. Switch trials to inspect measurements. **Previous** and **Next** include offspring. **Elites** shows the highest positive score in each occupied bin. The original map uses speed and mean area.
4. **Replay A/B** compares the original rule and the selected rule from the same candidate cells. Zoom and gain affect both previews. The app uses up to four workers on desktop and can reduce that number for large networks. Narrow windows have a switch between A and B. **Search nearby** narrows the ranges around your selection. **Create as world** opens its exact evaluated start in the ordinary editor.

**Saved searches** lists completed and paused runs. Each search saves completed batches to its own `.hsearch` file under `lenia-searches`, separate from MergeLife finds. Leaving or suspending the app keeps completed batches. Resume to repeat any unfinished batch.

For a broader search, switch **Original map** to **MAP-Elites** or **CMA-ME**. Choose two different behaviors for the axes. Adaptive bins move as batches finish. CMA-ME adapts μ and σ for the selected interaction. Leave the three weights at zero for the selected objective, or combine the weakest mover, oscillator and replicator scores with integer weights.

Pause or finish the search. **Ranked gallery** shows animated starts. Pick a card and use **Review lineage** to visit a parent or descendant. A score gap of 0.001 or less is flagged for review. For ordinary 2D starts, **Add to Zoo** keeps the selection.

Use **Run checks** to compare the selected start with its ancestor, damage, noise, an absorbing stripe (a plane in 3D) and unseen seeds. The default checks run at 8 and 16 updates for 3D, 32 and 128 for extended Flow, and 128 and 512 for earlier profiles. Inspect failures and individual measures even when the overall score is high. Shape periods and persistent daughter matches are screening results. The closest catalog start or saved search can reveal duplicates. Choose **Export CSV…** for trial details.

**Export search…** saves a portable checkpoint. On the Mac, open or drop the file onto the app, or choose **Saved searches → Import…**. Resume updates a private copy. Keep the original file with the CSV so the candidate IDs remain meaningful.

The [Mac checks](audits/lenia-spatial-search.md) covered **530/530 Classic starts**, 543 evolved fields, **36/36 3D starts**, 60 additional 3D search fields and 16 extended Flow snapshots. The 3D and Classic fields use Bert Chan’s reference. Flow uses Plantec’s transport reference. Mobile layouts were exercised in the Mac Editor. Physical device performance remains unverified.

### Stamp and save creatures

Choose **Stamp a creature…** in settings or browse the catalog from **Zoo**. Choose **Stamp** and click the grid to place a copy. An amber warning means the settings differ or are unknown. The world menu shows **Paste · Keep current rule** or **Paste · Use specimen rule**. Select that row to switch. With **Use specimen rule**, the rule changes when the stamp lands. Canceling the ghost leaves the world untouched. One **Undo** removes the stamp and restores the old rule. **New world** opens a separate copy with the specimen’s rule.

Use **Select** to mark a rectangle, then **Zoo +** to save its cells at full precision with their rule. These captures appear in **Personal Zoo**, separate from the read-only catalog. Click a capture to arm it for stamping, or choose **New world** or **Export JSON** below it. **Copy** followed by **File → New World from Clipboard** also starts a world from a selection.

Expanded Lenia captures, clipboard selections, undo and timeline frames include every channel, even in **Solo**. Stamp into a world with the same family and channel count. If the counts differ, choose **New world** on the Zoo entry to open it separately.

Classic worlds saved before the catalog was added keep their original settings with one ring, an exponential kernel, and Gaussian growth. Older Zoo captures labeled **Unknown settings** can still be stamped in a single-channel world. They have no recorded rule to export.

### Catalog compatibility

[Bert Chan’s catalog](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals.json) is included offline under the [MIT license](../python/src/heaton_life/lenia/data/LICENSE.md). All **530 Classic creatures** opened, exported to Chan JSON, and reopened with the same cells and rule. The 614 rows in the source file also include 66 headings and 18 examples the Classic reader skips (2 SmoothLife and 16 Conway).

| Kernel | Growth | Creatures | Example |
|---|---|---:|---|
| Polynomial | Polynomial | 523 | Orbium (`O2u`) |
| Exponential | Gaussian | 5 | Parorbium (`O4dp`) |
| Step | Step | 2 | Discutium (`~S2p`) |

Of these creatures, 402 use multiple rings. Python, .NET, and the Unity Editor reproduced the starting cells exactly. At generation 1 for all 530 creatures and generation 10 for 13 of them, every cell was within 0.000001 of Chan’s CPU reference. Long runs can diverge.

Standalone players on macOS, Windows 11 and a Pixel 10 passed the same checks. See the [test results and remaining limits](audits/lenia-catalog-1g.md).

The [live editing checks](audits/lenia-experiments.md) also covered all 530 creatures. Both fields and every numeric rule value survived a Python → .NET → Unity → Python exchange exactly. The edited Orbium example matched Chan’s CPU calculation at generations 150, 151, and 200.

The [Classic exchange format](../spec/lenia-catalog.md) describes one two-dimensional field and one kernel. [Expanded Lenia](#expanded-lenia) also opens individual [two-dimensional network records](../spec/lenia-expanded.md) with a shared base radius and growth function. The first kernel sets the time step. Asymptotic and Flow are separate families.

The [Expanded Lenia reference checks](audits/lenia-expanded.md) covered **357 individual records** from Chan’s `found` files, separate from the Classic catalog. All 357 opened and round-tripped through JSON. Python, .NET and Unity matched all 369 tested fields after evolution within a per-cell tolerance of 10⁻⁶.

## Planets

**Try a five-minute experiment.** Can a city get its power back after a solar storm? Start with **+ New world → Planets**. In **Earth’s History**, choose **Modern Earth · 2026**, then **Create world**. Cities are already lit, so you can watch a change right away.

1. Open **Views**, choose **Surface**, and drag the globe to find a cluster of lights on the night side. Use **Camera** for more viewing controls.
2. Click a bright region to see who lives there. Choose a civilization at the top of the region card to see its settlements, food and water needs, aid, and migration.
3. Open **Intervene**. Under **Disasters**, choose **Severe solar storm**, pick a strength, and choose **Simulate**.
4. Advance through the aftermath one year at a time. Check which cities lose power and when service returns. Open **Journal** to revisit the event. When an entry has a location, you can jump to that region.

<img src="manual/app-planets.jpg" alt="Modern Earth with six civilizations on the globe and the World overview on the right" width="1024">

### Choose a starting point

- **Earth’s History** offers five starting dates, from Snowball Earth through Modern Earth. Each continues under the same simulation rules. See the [planet data credits](planet-credits.md) for the sources and assumptions behind these worlds.
- **Earth’s Early Solar System** starts at formation. Choose **Earth** here to begin with a hot, lifeless planet. Watch for the first liquid water as it cools.
- **Interesting Starter Planets** gives you different environments to explore. Compare their starting conditions before you choose one.
- **Build a custom planet** lets you change the star, orbit, water, and grid. The life and civilization ratings are estimates. A promising start can still end in extinction.

### Read the globe and the World card

**Globe** keeps both sides lit. Colors identify civilizations. Where several share a region, the stripes show their shares of the local population. Click a region to inspect it, or choose a civilization in the legend. Choose **Surface** to return to daylight, night, and clouds. You can also compare the terrain and temperature views.

**World** opens on **Overview**. Click **Mean temperature** to chart it over time, then add **Atmospheric CO₂** to compare the two. Change the range and drag or scroll the chart to look back. Use **Climate** for surface conditions and **Biosphere** for the species living there. **World population** counts every member of a species that has learned to use tools, including those living outside settlements. The line below shows how many live in active settlements. Microbial biomass measures the carbon in microbes, in metric tons.

**Civilization** ranks societies by current technology level, then population. Select a row once to center its territory and again to open its details. Compare the three technology readings after a solar storm.

- **In use** shows the highest level any settlement in that civilization operates now.
- **Still known** shows the highest level its people remember. They can remember how to run a Digital network even while the power is out. Skills can fade over generations without practice or teaching.
- **Highest ever** records the civilization’s peak, even if the settlement that reached it is gone.

A civilization can keep its name even when every city closes. Its detail card shows how long its settlements have been active, how long at least one community has kept organized farming going, and when its cities first appeared or returned. A city needs **Level 4 · Urban** or higher. If every city falls back to farming, the city history records the gap. A power outage alone can leave cities intact.

**Living conditions** counts residents of settlements this civilization governs, including citizens of other civilizations. **Short of food or water** counts everyone living in a settlement where basic rations or drinking water still fall short after aid. A resident counts once even when both are short. **Food reserves** averages how full household supplies are, giving each resident equal weight.

**Over local capacity** adds up the number of people beyond what each settlement’s food and services can support. If one town can support 1,000 people and has 1,150 residents, it adds 150 to this figure. Space elsewhere helps only when people or supplies move. A falling number can mean that supplies improved or that people left or died. Select **Living conditions** to compare readings and find the affected regions on **Globe**.

### Follow a growing city

Click an inhabited region on **Globe**. **Births minus deaths** estimates annual growth at the current food supply. For example, 12 births and 8 deaths per 1,000 residents mean 0.4% growth per year. Migration and sudden disaster losses appear separately. A city can keep growing as birth rates fall. If power fails, its farms may support fewer residents and deaths can overtake births.

A settlement in shallow water can build a **Shore kiln** on neighboring dry land. Crews use local fuel to fire ceramic seals that keep generators dry. If the kiln has enough fuel and the boats have room, they also smelt ore for electrical wiring. Workshops can recover some metal from worn parts. They give existing equipment priority when power runs low. Choose **Visit shore kiln** on the home region’s card to see where the crew works. The link on the shore takes you back to the city.

At **Digital**, a pair of powered settlements exchanges messages. Keeping the link open takes food, spare parts and trained crews. A partner can help teach replacements only when it has technicians to spare after repairs. One civilization may stay online while another rebuilds.

Look for **Emergency grid parts**. Workshops use spare solar power and trained crews to recycle worn electrical contacts. Crews can also rebuild reserves during routine maintenance if they have enough power, food, materials and trained help after keeping the link running. At a steady population, routine work alone can fill an empty reserve in 250 paid years. At **Level 10 · Planetary**, at least three pairs of settlements in one civilization have full reserves and coordinate their repairs across a wide area. Crews on the three working ground links can share plans with neighboring crews or connect distant groups by satellite. On a 24 × 48 map the network must span at least four grid steps. If a storm breaks that network, a surviving pair can still exchange messages at **Digital**.

### Watch satellites

Zoom out on **Surface** or **Globe**. At **Atomic**, a workshop with power, electronics, trained crews and spare materials can launch a single satellite. A gold light and a blue trail mean a ground crew can hear its beacon. At **Digital**, two satellites and two powered ground stations in different regions can relay supply reports. Open **World → Civilization** and choose a civilization to see which regions are connected.

The **Journal** records the first time a civilization uses satellites for each of four jobs. Choose **Show on Globe** to visit the receiving region. The civilization card shows the total for each job and its most recent route.

- **Food deliveries** can leave as soon as a shortage is reported. Both towns need power and electronics. Food still has to travel by convoy.
- **Parts shipments** can come from workshops up to five regions away when nearby suppliers fall short. Each shipment costs materials, crew time and freight.
- **Repair dispatches** bring replacement parts during recovery or send an outside crew to help a damaged power grid after a solar storm.
- **Repair plans** can reach distant crews. Each pair of settlements still needs its own working ground link and reserves before it can contribute toward Planetary.

If ground crews lose contact, gray satellites keep moving overhead. Without replacements they disappear one by one as their orbits decay. Choose a satellite event in the **Journal** and select **Show on Globe** to find the region. The view shows a sample of the satellites in the sky. The card counts the whole fleet.

### Control time and keep an experiment

**Advance** moves forward by the amount shown. The arrow beside it lets you set a step or use **Automatic**, which adapts to the planet's stage. **Play** repeats steps at the selected **Speed**. Uncheck **Pause for reports** on a report to keep time moving. War can still stop the clock. When the first settlement or city appears, choose **Show on Globe** to visit it while paused.

Use **Rewind** to revisit an earlier point. To try again from the opening conditions, use **☰ → Reset world…**. A dated Earth returns to its original date. You can revisit earlier runs under **Journal → Saved histories**.

To continue elsewhere, return to **Worlds** and choose **… → Export current checkpoint…** on the planet's card. Save the JSON file in a folder you can access from the other computer. On the other device, choose **Worlds → Import → Planets** and select the checkpoint to create a separate world. A checkpoint recreates the current run from its starting conditions and actions. Other saved histories and local Journal snapshots stay on the original device.

A long history can take time to reopen. The loading screen shows the planet’s age as it replays. You can cancel while it runs. If **Earlier save restored** appears, check the age before continuing. The app opened the most recent checkpoint it could read. Later changes may be missing.

## The World Screen

The controls below apply to the grid and pattern simulations. For the globe and its clock, see [Planets](#planets).

A world fills the center of the screen. The **world settings** panel sits to the right (or below the canvas in a tall window), the **transport bar** runs along the bottom, the **edit bar** floats in the canvas's top-left corner, **< Worlds** in the top-left returns to the library, and the current **generation** shows in the top-right (with the **population**, the number of live cells, for Life-like worlds).

<img src="manual/app-world.jpg" alt="A Life-like world with the edit bar and settings panel" width="1024">

### The transport bar

- **Play / Pause** (`Space`) — Runs or pauses the world.
- **Step** (`Tab`) — Advances one step and pauses. A step is one generation unless you make it longer (see [Running a World](#running-a-world)).
- **Clear** — Empties the world and starts its generation count again at 0, paused (a MergeLife world fills with its background color). One undo step.
- **Speed** — Steps per second (the readout shows, for example, `30/s`). Slow families simply run slower than the slider asks rather than freezing. This setting is remembered across worlds.
- **Snapshot** — Saves a PNG of what's on screen (see [Snapshots](#snapshots)).
- **Tools** (`Ctrl+Alt+T / ⌥⌘T`) — Shows or hides the editing tools (the edit bar, the view controls, and the measuring readout) for full-bleed viewing. Also remembered.

### World settings

From the top, the panel holds:

- **Name** — Rename the world.
- **Rule** — For the families with typed rules (MergeLife, Life-like, Generations, Larger than Life), a text field holding the rule. Type a new rule and press Enter: a valid rule is tidied into its canonical spelling and the world starts again from its seed under the new rule (one undo step); an invalid one is refused, the status line says why, and the previous rule comes back. A Rule Table world shows its rule but keeps it — pick a preset or open a `.rule` file to get another. Elementary and Cyclic set their rules with sliders.
- **B/S…** — At the end of a Life-like world's Rule row: opens the [rule popup](#the-rule-popup).
- **Preset** — Click to cycle through the family's presets. A preset resets the world to that starting recipe; the world keeps its size and topology.
- **Colormap** — Click to cycle palettes, for families that use one. Worlds whose states have colors of their own (History and Super rules, Larger than Life rules with dying states, rule tables) don't show it.
- **State colors** — **Edit** opens a panel listing every state with its color. Pick a state and set its color with the **R**, **G**, and **B** sliders or a hex code (`#RRGGBB`); **Reset** puts back one state's color and **Reset All** every one. Your colors are saved with the world and stay over any colormap. The row reads **Edit (2 changed)** when you have changed some.
- **Far pixels** — For very large worlds: when you zoom out so far that one pixel covers many cells, **any cell** lights the pixel if any of its cells is alive, and **density** shades it by the share alive.
- **Topology** — What lies past the world's edges (Life-like, Generations, Larger than Life, Rule Table, and Wireworld). See [Topology and size](#topology-and-size).
- **Size** — The world's width and height; click to change it.
- **Reseed** — A fresh random starting state with the same rule and parameters. **Defaults** — The family's default rule and parameters (the world keeps its size and topology).
- **Export JSON** (Classic Lenia), **Export RLE**, or **Export PNG ×4** — Saves the world's cells as a pattern file (see [Exporting Patterns](#exporting-patterns)).
- **Parameter sliders** — The family's own knobs: soup density, Lenia's μ and σ, Gray-Scott's feed and kill rates, the flock’s size and steering, and so on.

Under the rows, the status line reports what your last action did.

**Folding the panel.** The tab on the panel's inner edge — **»** when it sits beside the canvas, **▼** when it sits below — folds the panel away to a thin strip so the canvas takes the room; click the tab again (**«** or **▲**) to open it. `Ctrl+I / ⌘I` does the same. The fold is remembered for every world and the next launch.

### The rule popup

**B/S…** at the end of a Life-like world's Rule row opens a card with the rule now running under its title. Choose a neighborhood — **Moore** (eight neighbors), **Hex** (six), or **von Neumann** (four) — and click the numbered chips in the **B** (birth) and **S** (survival) rows to switch counts of live neighbors on and off. Each click changes the rule at once, and as with a typed rule, a grid world starts again from its seed. A bright chip counts every arrangement of that many neighbors, a dimmer one only some (an isotropic rule split it). **Done**, `Esc`, or a click outside the card closes it.

<img src="manual/app-rule-popup.jpg" alt="The rule popup on a Life-like world" width="1024">

### Life-like rules

The Rule field takes every common notation for two-state rules on the 3×3 neighborhood:

- **Outer-totalistic** — `B3/S23`, `B36/S23`.
- **Isotropic** — letters after a count, such as `B2-a/S12` or `B3/S2-i34q`.
- **Hexagonal** and **von Neumann** — a trailing `H` or `V`, such as `B2/S34H`. Zoom in and the cells are drawn as hexagons or diamonds, the shapes whose touching neighbors are exactly the rule's neighbors.
- **MAP** — a `MAP` string spelling out any rule at all.
- **History** — add `History` to any rule (`B3/S23History`, or `LifeHistory`) for seven states that also record an **envelope** of every cell that has ever been alive, plus marked and boundary cells you can paint. **Track history** in the world menu (`Ctrl+Alt+Shift+H / ⌥⇧⌘H`) turns it on and off for the world as it is, keeping its cells.
- **Super** — add `Super` (`B3/S23Super`, or `LifeSuper`) for 26 states that add more marks, trails, and labels to History's.

Changing between a rule and its History or Super variant keeps the world and converts its cells. A rule can also carry a size and topology after a colon — `B3/S23:T30,20` is Life on a 30 × 20 torus.

### Topology and size

**Topology** opens a sheet (`Ctrl+Alt+W / ⌥⌘W`) with five choices: **Walls** (everything past the edges is dead), **Torus** (the edges wrap around), **Klein** (one pair of edges joins reversed), **Cross** (both pairs reversed), and **Sphere** (square worlds only). A torus or Klein bottle can also be **shifted** along the pair of edges you pick under **Edges**. The sheet says what your choice does; **Apply** changes it, keeping the cells and the generation.

In [Swarms](#experiment-with-a-flock), **Size** opens **Flight Space**. In grid worlds, **Size** opens **World Size** (`Ctrl+Alt+S / ⌥⌘S`). Type a **Width** and **Height** and click one of the nine **Anchor** squares to choose where the old world sits in the new one. The sheet says how many rows and columns it adds or crops; new cells are blank. **Change Size** applies it as one undo step (Reset returns to the start in the new shape, and a recorded timeline closes).

### The world menu

The **☰** button in the canvas's top-right corner opens the **WORLD** menu of whole-world actions and settings. Each row appears only where it applies:

- **Rule lab — decode this rule** (MergeLife), **Track history** (Life-like), **Open as unbounded world**, and **Pattern info** (what the file a world came from says about its pattern).
- **Show grid lines**, **Bold grid lines** (− and +), **Show crosshair**, **Invert colors**, **Show cell icons**, and **Full screen** (see [Display options](#display-options)).
- **Select all cells** and the **Origin** row: **Set**, **Restore**, **Center** (see [Measuring](#measuring)).
- **Paste mode**, **Paste point**, whether pastes keep the world's rule or bring their own, and the **Random fill** density (see [Paste](#paste)).
- **Step**, **Step base**, **Auto fit**, **Stop if dead**, and **Set generation…** (see [Running a World](#running-a-world)).
- The **Timeline** row (**Record**, **Go to…**, **Close**) and the **Undo memory**, **Timeline memory**, and **Timeline frames** steppers (see [Undo, redo, and the timeline](#undo-redo-and-the-timeline)).
- **Reset to start position** (`Ctrl+R / ⌘R`) returns the world to its start; **Set start position = current state** (`Ctrl+Shift+R / ⇧⌘R`) makes the current state the new start.
- **Clear all cells** (`Ctrl+Del / ⌘⌫`) blanks the world, as the transport's Clear does; **Fill all cells with current ink** (`Ctrl+Shift+Del / ⇧⌘⌫`) floods it with the current ink. Both are single undo steps.

The steppers, the paste rows, **Auto fit**, and **Stop if dead** keep the menu open while you change them; the other rows close it. The same commands are in the menu bar.

## Running a World

- **Step size** — A step is the base raised to a power: **Step** (− and +, or `[` and `]`) sets the power, and **Step base** (a click cycles 2, 3, 4, 5, 8, 10, 16, 100, 1000; **Set…** or `Shift+B` types any base) the base. The default is one generation a step. A long step runs in the background with a **stepping… 45%** chip on the canvas; Pause stops it partway and the next step finishes it.
- **Stop if dead** (`K`) — Pauses the run at the first step that ends with no cell alive.
- **Auto fit** (`A`) — While the world runs, refits the view whenever a live cell leaves it.
- **Set generation…** (`Shift+G`) — Sets the generation counter, or moves it by `+n` or `-n`. No cell changes.
- **Reset** and **Set start** — See [The world menu](#the-world-menu).

## Editing Worlds

The **edit bar** in the top-left corner of the canvas holds the tools: **Pan** (`P`), **Draw** (`D`), and **Select** (`S`), plus **Undo**, **Redo**, **Paste**, and **Zoo**. `T` steps through the three tools. Every world opens with **Pan**, so a drag moves the view until you pick another tool. You can drag the bar to move it out of the way; if it's hidden, click **Tools** on the transport bar. Editing never resets the generation — a world you've drawn into is still the same world.

### Draw

Choose **Draw** and drag with the left button to paint with the current ink and brush size. Drag with the **right button** — with **Draw** or **Pan** in hand — to erase. The ink picker depends on the family:

- **Life-like, Generations, Larger than Life, Rule Table, Wireworld, Cyclic** — One swatch per state, drawn in the canvas's own colors (a rule with many states shows the first dozen; the eyedropper picks any). `,` and `.` step to the previous or next state.
- **MergeLife** — **hue** and **lum** sliders set the ink color, with **White** and **Black** shortcuts. **Background** inks the world's own background color, which is also what erasing paints.
- **Classic / Asymptotic / Flow (Clumping soup)** — A **Value** slider; each dab is a soft bump of that intensity.
- **Gray-Scott** — **Seed** or **Substrate**.
- **Boids 2D** — With **Draw**, drag to scatter birds or right-drag to attract them. In **Boids 3D**, drag to orbit the flock. **Elementary** has no painting.

Two controls are shared: **Pick** (`I`; the next click picks up the ink under the pointer — or hold **Alt / ⌥** and click) and the **size** slider.

### Select, copy, and cut

Choose **Select** and drag out a rectangle of cells. Drag a corner or edge of the selection to resize it, or **Shift**-click to extend it. Rows of actions appear in the edit bar:

- **Copy**, **Cut**, **Fill** (with the current ink), **Clear**, **Zoo +** (save the selection to the zoo), **Shrink** (to the live cells inside it), **Fit** (zoom to it), and **Deselect**.
- **CW** and **CCW** turn the selection's cells a quarter turn; **Flip H** and **Flip V** mirror them; **Outside** clears everything outside the selection; **Random** fills it with a random soup at the world menu's **Random fill** density (Life-like, Generations, and Larger than Life); **Paste In** pastes the clipboard exactly into the selection.
- **Advance** runs the selection alone one step, as if nothing else existed, and **Advance Out** runs everything outside it; the generation stays. A long advance shows its progress with a **Cancel** button.

Copy puts the pattern on Heaton Life's clipboard and, for the families whose cells are states (Life-like, Generations, Larger than Life, Rule Table, Wireworld, Cyclic), its RLE text on the system clipboard too, ready to paste into a text editor or share. `Ctrl+A / ⌘A` selects every cell and `Ctrl+Shift+A / ⇧⌘A` deselects.

### Paste

**Paste** (`Ctrl+V / ⌘V`) arms a translucent ghost of the clipboard pattern that follows the pointer. Click to stamp it — as many times as you like; a drag pans the view instead, and moving the pointer to the canvas's edge scrolls the view that way. Right-click, **Cancel**, or `Esc` puts it away. While a pattern is armed, the paste row offers:

- **The paste mode** — **Or** (the default: live cells land and the world shows through the rest), **Copy** (every cell lands, dead ones too), **Xor** (a cell under a live pattern cell flips), and **And** (a cell stays alive only under a live pattern cell). Life-like worlds offer all four; most others **Copy** and **Or**; MergeLife and Gray-Scott **Copy** only. `M` steps through them.
- **The paste point** — Which cell of the pattern you hold: **Middle**, **Top L**, **Top R**, **Btm R**, or **Btm L** (`Shift+M`).
- **CW**, **CCW**, **Flip H**, **Flip V** — Turn or mirror the pattern before you stamp it (`R`, `Shift+R`, `H`, `V`).

You can paste from Heaton Life’s own clipboard, paste RLE text from LifeWiki, or paste a single Chan JSON creature into a Classic world.

- **Patterns never cross families.** A Life glider cannot be pasted into Wireworld; the status line explains the refusal and names the pattern's home family.
- **Patterns may cross rules within a family.** An amber ghost warns of different or unknown settings. For Life-like and MergeLife, **Use Its Rule** switches to the pattern’s rule and keeps the world’s cells. To switch automatically in those families, click **Pastes keep this world's rule** in the world menu to change it to **Pastes bring their own rule**. Lenia uses the [paste rule choice](#stamp-and-save-creatures) in the world menu. Unknown settings always keep the current rule.

### The zoo

**Zoo** (`Z`) slides open the family's pattern library: built-in patterns (for Life, spaceships, oscillators, still lifes, methuselahs, and the Gosper glider gun; HighLife's replicator; Wireworld's clock and diode) plus every selection you've saved, marked "yours". Patterns native to the world's rule come first; patterns from other rules are listed under **Other rules — may not survive here**. Each card shows a thumbnail, the name, and the rule and size the pattern was captured under. Click a card to arm it for pasting. **×** deletes your own entries (built-ins stay). **Save selection to zoo** at the top captures the current selection. The zoo only ever shows patterns that belong to the current family.

<img src="manual/app-zoo.jpg" alt="The zoo for a Life-like world" width="1024">

### Undo, redo, and the timeline

**Undo** (`Ctrl+Z / ⌘Z`) and **Redo** (`Ctrl+Y / ⇧⌘Z`) step back and forward through everything you've done to the world: brush strokes, stamps, fills, clears, cuts, turns, rule and setting changes, resets, selections — and runs, where everything from Play to Pause is one step. The status line says what each one undid. How far back you can go is set by memory, not a count: **Undo memory** in the world menu (512 MB unless you change it). A change too big for it still happens, and the status line says it can't be undone.

**The timeline** records the world as it runs. Choose **Record** in the world menu's Timeline row (`Ctrl+Shift+T / ⇧⌘T`) and every step keeps a frame. A bar docks above the transport: **Rec**, **|<** and **>|** (first and last frame), **<<** and **>>** (play backward and forward, `J` and `L`), **<** and **>** (one frame, `←` and `→`), a scrubber, a readout such as `frame 37 of 120 · gen 37`, and **Close**.

- Moving to a frame shows the world as it was, paused. **Step** then shows the next frame, and **Play** plays the recording and runs on past its end.
- Editing the world while it shows an earlier frame cuts off the frames after it, and recording goes on from there.
- **Go to…** (`Ctrl+J / ⌘J`) jumps to a frame number. **Close** (`Ctrl+Alt+Shift+T / ⌥⇧⌘T`) discards the frames and leaves the world where it is.
- A timeline keeps 1,000 frames and up to 1 GB unless you change **Timeline frames** or **Timeline memory**; past that the oldest frames go.

### Zooming and panning the grid

Navigation works the same way on every canvas in the app:

- **Scroll** (a mouse wheel, or two fingers up and down a trackpad) zooms in and out around the pointer, whatever tool is active.
- **`Ctrl`+scroll / `⌘`+scroll** pans in any direction, and so does dragging with the **middle mouse button** — handy while you're drawing. With the **Pan** tool, a left drag pans.
- `Ctrl+= / ⌘=` and `Ctrl+- / ⌘-` zoom in and out; `Ctrl+0 / ⌘0` fits the whole world.
- The **view controls** in the canvas's bottom-right corner hold **Fit** and a zoom slider with its readout.

You can zoom out until each cell is a single screen pixel (a large world then sits small in the middle of the canvas) and in to 32× — further on very large worlds. You can pan a little past the grid's edge, so cells sitting under the floating toolbar can always be pulled out from beneath it.

### Measuring

- **The readout** in the canvas's bottom-left corner names the cell under the pointer, counted from the origin, and its state (`(12, -3) · live`), and while you select, the selection's size and how many of its cells are alive (`12 × 7 · 31 live`).
- **The origin** — The cell that reads 0, 0. **Set** in the world menu's Origin row makes the next cell you click the origin (`Shift+O` takes the cell under the pointer); **Restore** (`Ctrl+Alt+O / ⌥⌘O`) puts back the world's own; **Center** (`O`) centers the view on it.
- **The crosshair** (`X`) reads the center of the canvas instead of the pointer.
- **Grid lines** appear as you zoom in (`G` turns them off and on), with **bold lines** every 10 cells from the origin; **Bold grid lines** − and + (`Ctrl+[ / ⌘[` and `Ctrl+] / ⌘]`) change the spacing or turn them off.

### Display options

- **Invert colors** (`Shift+I`) — Shows every color as its opposite: light lines on a dark world become dark on light. Snapshots and exports keep the world's own colors.
- **Cell icons** (`Shift+C`) — Draws a two-state Life-like world's live cells as round dots when you zoom in.
- **State colors** (`Ctrl+Shift+C / ⇧⌘C`) — The colors panel described under [World settings](#world-settings).
- **Full screen** (`F11 / ⇧⌘F`) — The world alone on the screen; the world keeps running, and the keyboard and menus still work. **Exit Full Screen** in the corner, the same shortcut, or `Esc` brings everything back.

## The Unbounded World (HashLife)

The **HashLife** card on the Cellular Automata page opens an unbounded world: Life on a plane with no edges. Patterns of millions of cells run here, and one step can leap any number of generations. A new one starts with the Gosper glider gun; **Preset** cycles through it, the R-pentomino, Acorn, and HighLife's replicator. Giant pattern files open here too (see [Importing Patterns](#importing-patterns)).

<img src="manual/app-hashlife.jpg" alt="An unbounded world holding a huge pattern" width="1024">

The screen works like a grid world's — the same edit bar, zoo, selection, paste, undo, and timeline — with these differences:

- **The transport bar** holds **Play / Pause**, **Step**, **Reset** (back to the world as it was born, opened from a file, or last given a preset), the speed slider, **Snapshot**, and **Tools**.
- **The status strip** under the canvas holds **Zoom In**, **Zoom Out**, **Fit**, and **Grid**, and a readout of the population, the step, the scale (`16 cells/px` zoomed out, `4 px/cell` zoomed in), the center cell, and the memory in use.
- **Navigation** is the same as on a grid, a zoom step being a doubling. Positions stay exact however far you travel.
- **Lost?** When nothing alive is in view, a card in the middle of the canvas says so, gives the scale, points an arrow toward the pattern, says how many cells away it is, and offers **Fit** to bring it back.
- **Drawing** needs you to zoom in until a cell is at least a pixel. While **Draw** is in hand, an **Ink** row shows a swatch for every state, dead first; right-click erases. Selecting works at any zoom. Edits reach a billion cells from the origin in every direction; **Copy** and **Random** fill are limited to about 16 million cells, while **Clear**, the turns and flips, and **Advance** work on any rectangle.

The settings panel (with the same fold tab) holds, from the top:

- **Name**, **Preset**, and **Rule** — The Rule field takes any Life-like rule, `B0` rules included, and on a two-state world **B/S…** opens the rule popup. A rule change keeps the cells. Under a rule with `B0`, the cells shown are the ones that differ from a living background, and the readout says `pop all but …`.
- **Step**, **Step base**, **Hyperspeed**, **Auto fit**, **Stop if dead**, **Generation** — As on a grid world, except that a step can be as long as 2^509 generations. **Hyperspeed** (`U`) lengthens the step by one power each time a full base of steps has gone by quickly, as far as the memory budget allows.
- **Memory** — How much memory the world may use, from 64 MB to 8000 MB (500 MB to start). More memory makes big patterns faster; it never changes the results. Half of what the world leaves free holds its undo steps and timeline.
- **Timeline** and **Frames** — Record, go to, or close a timeline, and how many frames it keeps.
- **Far pixels**, **Colormap**, **State colors**, **Colors** (invert), **Cell icons**, **Full screen**, **Grid lines**, **Bold grid**, **Crosshair**, **Origin**.
- **Paste mode**, **Paste point**, **Paste rule**, **Random fill**.
- **Reset** and **Snapshot**; **Export RLE** and **Export .mc**; **Pattern info**.
- **Grid world** — **Open** makes a new grid world around the live cells (`Ctrl+Alt+G / ⌥⌘G`). The other way, **Open as unbounded world** in a Life-like, Generations, Rule Table, or Wireworld world's menu (`Ctrl+Alt+B / ⌥⌘B`) puts its cells, rule, and generation on a new unbounded plane. Either way the world you started from stays in your library as it was.

**Many states.** The plane also runs History and Super rules — type one into the Rule field and the world converts, cells and all — plus Generations rules, rule tables, and Wireworld, which arrive from files or from a grid world. Each world's rule changes only within its family.

## The Rule Lab

For a MergeLife world, **☰ > Rule lab — decode this rule** (`Ctrl+L / ⌘L`) opens a table of what the rule code actually says: each of the eight groups decoded into its α, range, key color, β, and γ values beside the raw octets. It is the same decoding the research paper describes, useful for understanding why a rule behaves as it does — or for reading a rule the evolver bred.

## Importing Patterns

On **Worlds**, choose **Import**. Each tile shows what opens and which file endings to look for. If you're unsure, choose **Open any file**. For patterns to try, follow the links under **Where to find patterns** to [LifeWiki](https://conwaylife.com/wiki), [Golly patterns](https://github.com/GollyGang/supplemental-patterns), or [Bert Chan's Lenia collection](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals.json).

**Patterns create new worlds.** Importing a pattern again creates another copy. To continue a saved world, choose its card on **Worlds**. For a ZIP or Classic Lenia collection, only the pattern or creature you choose becomes a world.

**Lenia experiments** also opens saved searches (`.hsearch`) and training courses (`.hcourse`) in their own tools. Choose **Create as world** for a search result or **Open fitted start as world** for a trained course when you want an editable world.

Heaton Life recognizes patterns by their contents. A [planet checkpoint](#planets) and a Lenia creature both use JSON, so either can appear in the file picker.

| Format | File endings | Opens as |
|---|---|---|
| [Lenia experiment](#save-and-resume-a-live-experiment) | `.hlenia`, `.hlenia.gz` | A Classic, Asymptotic, or Flow world with both its current field and reset point |
| [Classic Lenia](#classic-lenia-creatures) | `.json`, `.json.gz` | One Classic or Expanded Lenia creature, or a Classic collection to browse |
| RLE | `.rle`, `.txt` | A world of its rule's family: Life-like (History and Super too), Generations, Larger than Life, Rule Table, or Wireworld |
| Macrocell | `.mc`, `.mc.gz` | An unbounded world, with its timeline if it has one |
| Plaintext | `.cells` | Life-like |
| Life 1.05 and 1.06 | `.lif`, `.life` | Life-like (or Generations, under a Generations rule) |
| MCell | `.mcl` | Life-like, Generations, or Larger than Life |
| Rule file | `.rule` | A Rule Table world of that rule |
| PNG | `.png` | A MergeLife world, for a PNG exported from one; otherwise a picture of a pattern (white is dead, any other color alive) |
| BMP | `.bmp` | A picture of a pattern |
| gzip | `.gz` | Whatever it holds |
| zip | `.zip` | A list of the pattern files inside; pick one |

The ways in:

1. **File → Import…** (`Ctrl+O / ⌘O`) goes straight to the file picker, like **Worlds → Import → Open any file**. A pattern opens centered on a grid under the rule its file names (`B3/S23` when it names none).
2. **File > Open Recent** — The last ten pattern files you opened or saved. **Clear Menu** empties the list.
3. **Drop a pattern file on the window.**
4. **File > New World from Clipboard** (`Ctrl+Shift+O / ⇧⌘O`, also in the MENU) — Makes a world from whatever you copied last: a selection you copied in Heaton Life, or pattern text from anywhere — a LifeWiki page, a forum post, a `.rule` file's text.
5. **Paste inside a world** — Copy a pattern's RLE text anywhere, then use the edit bar's **Paste** tool in a matching world to stamp it wherever you like.

**Classic Lenia.** Use **Worlds → Import → Lenia creatures** if your system doesn’t offer to open a JSON file in Heaton Life. For copied JSON, use **File → New World from Clipboard**. A single Classic or Expanded Lenia creature opens directly. A Classic collection lets you pick one. The reader accepts up to 4 MiB of uncompressed JSON and 4,096 rows, including headings. If a creature needs more room, the app asks before opening a larger world, subject to device limits.

**Very large patterns.** A pattern more than 2,048 cells across, under a rule HashLife runs, asks whether to open it in HashLife or as a grid world. One too large for any grid (more than about 64 million cells) can only open in HashLife, so the question offers **Open in HashLife** or **Don't Open**.

**Pattern info.** A file's name, author, and comments stay with its world: **Pattern info** in the world menu (`Ctrl+Shift+I / ⇧⌘I`) shows them, and exports write them back.

## Exporting Patterns

- **Classic Lenia** — In **Creatures**, **Export selected** saves the original creature and **Export matches** saves the entire filtered list. In a world, **Export JSON** saves the current cells and rule. A standard Classic export keeps the original rectangle while all activity fits inside it, then uses the full grid. Expanded Lenia exports all channels at full grid size. Both round cells to eight bits. Use [Save experiment…](#save-and-resume-a-live-experiment) for full precision. Use the save dialog to choose the destination. **Copy JSON** puts one creature or the current world on the clipboard.
- **Export RLE…** (`Ctrl+E / ⌘E`) — Life-like, Generations, Larger than Life, Rule Table, Wireworld, Cyclic, and unbounded worlds. It writes the rectangle the live cells cover, named after the world; from a world whose edges aren't walls it writes the whole grid with its topology, so it reopens as the same world. A rule table outside the starter set travels with the pattern.
- **Export Macrocell…** (`Ctrl+Shift+M / ⇧⌘M`) — Unbounded worlds of any size, with the timeline if one is recorded.
- **Export PNG ×4** (`Ctrl+Shift+P / ⇧⌘P`) — A MergeLife world's lattice as a PNG at four times its size, which can be imported again as a world.

RLE and Macrocell exports open a save dialog: on a Mac, **Compress with gzip** adds `.gz`; on Windows, choose the gzipped file type. PNG exports go to the Snapshots folder.

**Sharing a creature or resuming a world?** Chan JSON rounds cells to 8 bits and starts a new world at generation zero. Keep the world in your library to resume with full precision, its generation, and its reset point. A selection copied in the app keeps its exact values internally. The system clipboard receives 8-bit JSON when possible. If a step size can’t be represented exactly as 1/T or the JSON exceeds 4 MiB, keep the native world or Zoo capture.

## Snapshots

**Snapshot** on the transport bar (or on a fractal's status bar), or **File > Save Snapshot** (`Ctrl+Shift+S / ⇧⌘S`), saves a PNG of the current view, named `heatonlife-<family>-<date>-<time>.png`; the status line confirms with `saved …`, and the desktop app then shows you the file — selected in a Finder window on macOS, in Explorer on Windows. Snapshots go to the app's **Snapshots** folder:

- **Windows:** `%USERPROFILE%\AppData\LocalLow\Jeff Heaton\Heaton Life\Snapshots`
- **macOS (App Store version):** inside the app's container, `~/Library/Containers/com.heatonresearch.heatonlife/Data/Library/Application Support/com.heatonresearch.heatonlife/Snapshots` — the app opens a Finder window on the file for you, so you rarely need the path (to browse there by hand, hold **Option** in Finder and choose **Go > Library**).

Your worlds library and pattern zoo live beside that folder. Everything stays on your computer.

## Fractals

Fractals are the picker's fourth category. Each one you open is an **expedition** — a viewpoint into the set that is saved in your library like any world, with its own thumbnail. Four sets are available, each with presets: **Mandelbrot** (Home, Seahorse valley), **Julia** (Classic, Douady rabbit, Dendrite), **Burning Ship** (Full ship, Antenna armada), and **Newton** (z³ − 1, z⁵ − 1).

<img src="manual/app-fractal.jpg" alt="A Mandelbrot expedition in Seahorse valley" width="1024">

Navigation is map-style:

- **Click** to recenter on a point — a crosshair marks the new center until the frame arrives.
- **Drag** to pan; **`Ctrl`+scroll / `⌘`+scroll** pans too.
- **Scroll** to zoom in and out around the pointer.
- **Zoom In** and **Zoom Out** zoom at the center; **Home** returns to the set's home view.
- **Auto** starts a hands-free dive: the view drifts toward the nearest interesting boundary and zooms continuously, sharpening to full resolution the moment it stops. The button becomes **Stop**; any click, drag, or scroll also stops it, and the dive ends by itself at the maximum zoom.

The status line reads out the current zoom and center, for example `zoom 1.0e5x   center -0.745, 0.112`. Zoom goes to 10¹² — a trillion times — with the center tracked precisely enough that the image never smears at depth. Deep frames take longer: a **rendering…** chip shows the percentage done, with a **Cancel** button that abandons the frame and returns the iteration budget to its automatic setting.

In the settings panel: **Preset**, **Colormap**, **Max iter** (the iteration budget), and **Name**, which renames the expedition. Heaton Life raises the budget automatically as you go deeper; once you move the slider by hand it stays where you put it, which is the usual reason a frame takes forever — Cancel resets it. Julia worlds add the constant **c (re)** and **c (im)**; Newton adds the polynomial **Degree** and uses its iteration slider directly.

## Evolving MergeLife Rules

**MENU > Evolve MergeLife** on the library screen opens the evolver: a genetic algorithm that breeds MergeLife rules and scores each one by how interesting its world stays over time, the way the original MergeLife research trainer did. Nothing here creates a world until you ask.

<img src="manual/app-evolve.jpg" alt="The evolver mid-run" width="1024">

- **Start / Stop** — Starts a search with a fresh random population (and a fresh random seed each time). Stop ends it. The search keeps running while you switch to other windows, and only leaving the evolve screen with **< Catalog** stops it.
- **Population** (16–128, default 100), **Steps per run** (100–1000), and **Eval cycles** (1–5) — The search's size and patience; the defaults are the reference trainer's.
- **Keep above** — The score a rule must reach to be kept as a find. Scores run up to 5.0; the gallery's featured rules score between about 1.8 and 4.8, and the default of 3.5 is the historical "worth saving" bar. Raising it later never throws away what's already logged.

The big preview runs the current best rule live, and the leaderboard lists the population's top scores. A search runs in **restarts**: a population eventually stalls, so after 250 evaluations without a new best (the `run 7` `stall 120/250` line under Start) the run is discarded and a fresh one begins, automatically, until you stop. On machines with many cores several runs breed at once (`runs 12-17`). Each run's champion is what gets kept.

- **Create world from best** — Opens the current best rule as a new, saved world in your library. **Copy rule** — Puts its rule code on the clipboard, ready to paste into any MergeLife world's **Rule** field.
- **Finds** — The catalog of every kept rule, best score first, each card running a live preview. The title announces new arrivals (`+3 new`); **Refresh** brings them in without shuffling the cards you're reading, **Clear** empties the log, and **×** removes one find. Click a card to open the rule as a **preview world** — the search keeps breeding underneath — and decide with the bar at the top of the canvas: **Create as World** (`Ctrl+S / ⌘S`) keeps it in your library; **Delete World** (or **< Evolve**) discards it. Finds persist between launches, so a long search only ever improves the catalog.

<img src="manual/app-finds.jpg" alt="The Finds page" width="1024">

## Keyboard Shortcuts

**Help > Keyboard Shortcuts…** (`Ctrl+/ / ⌘/`, also in the MENU) lists every command under its menu with its shortcut. To change one, click its shortcut and press the new keys (`Esc` cancels); **Clear** leaves a command without one, **Default** puts back the one it came with, and **Restore Defaults** resets them all. A shortcut the system needs is refused, and taking one another command holds asks first. Your choices show in the menus at once.

Some of the shortcuts the app comes with:

| Command | Windows / Mac |
|---|---|
| Play / Pause, Step | `Space`, `Tab` |
| Pan, Draw, Select, next tool | `P`, `D`, `S`, `T` |
| Undo, Redo | `Ctrl+Z / ⌘Z`, `Ctrl+Y / ⇧⌘Z` |
| Cut, Copy, Paste, Paste to Selection | `Ctrl+X / ⌘X`, `Ctrl+C / ⌘C`, `Ctrl+V / ⌘V`, `Ctrl+Shift+V / ⇧⌘V` |
| Clear, Fill with Ink (the selection) | `Del / ⌫`, `Shift+Del / ⇧⌫` |
| Clear Outside, Random Fill | `Alt+Del / ⌥⌫`, `Alt+Shift+Del / ⌥⇧⌫` |
| Rotate clockwise and counter-clockwise, flip | `R`, `Shift+R`, `H`, `V` |
| Advance Selection, Advance Outside | `N`, `Alt+N / ⌥N` |
| Pattern Zoo, Add Selection to Zoo | `Z`, `Shift+Z` |
| Zoom In, Zoom Out, Fit, Fit Selection | `Ctrl+= / ⌘=`, `Ctrl+- / ⌘-`, `Ctrl+0 / ⌘0`, `Ctrl+Alt+0 / ⇧⌘0` |
| Grid Lines, Crosshair, Auto Fit | `G`, `X`, `A` |
| Smaller and Larger Step, Next Step Base | `[`, `]`, `B` |
| Reset to Start, Set Start to Current State | `Ctrl+R / ⌘R`, `Ctrl+Shift+R / ⇧⌘R` |
| Next Preset, Next Colormap, Reseed | `Ctrl+Alt+P / ⌥⌘P`, `C`, `Ctrl+Alt+R / ⌥⌘R` |
| Record Timeline, previous and next frame | `Ctrl+Shift+T / ⇧⌘T`, `←`, `→` |
| Edit Tools, World Settings | `Ctrl+Alt+T / ⌥⌘T`, `Ctrl+I / ⌘I` |
| Import, Close World | `Ctrl+O / ⌘O`, `Ctrl+W / ⌘W` |

## Tips & Troubleshooting

- **"Paste rejected"** — Patterns belong to a family. A Life pattern pastes into Life-like worlds only; check the status line for the reason and the pattern's home family.
- **A pasted pattern dies immediately** — It was captured under a different rule (the amber ⚠ ghost warned you). Same family, different physics. Click **Use Its Rule** to run the world under the pattern's rule.
- **Scrolling zooms instead of panning** — That's by design. Hold `Ctrl` or `⌘` while you scroll, drag with the middle mouse button, or use the **Pan** tool.
- **I'm lost on the unbounded plane** — Click **Fit** on the card that appears, or on the status strip.
- **A Life pattern is too large to open** — Choose HashLife if offered. The unbounded world holds patterns far too big for any grid.
- **A fractal frame never finishes** — Click **Cancel** on the rendering chip; it also resets a hand-cranked **Max iter** to automatic.
- **Worlds open with black bars** — Older worlds keep the size they were born with. Click **Fit**, or change the world's **Size**.
- **"Not undoable"** — The change was bigger than the undo memory. Raise **Undo memory** in the world menu.
- **The evolver is slow** — Each evaluation runs a world for up to **Steps per run** generations, **Eval cycles** times. Lower either for a faster (rougher) search.
- **Where is everything stored?** — In the app's data folder beside [Snapshots](#snapshots): `catalog` (worlds and expeditions), `zoo` (your patterns), and the evolver's finds. Nothing is sent over the internet.
- **Getting help** — **Help > Heaton Life Manual** opens this guide. **About Heaton Life** shows the version, build time, and library build to include in a report.

---

*Heaton Life is provided under the Apache 2.0 License. MergeLife is described in Jeff Heaton's 2017 paper, "Evolving Continuous Cellular Automata for Aesthetic Objectives" (arXiv:1809.00656).*
