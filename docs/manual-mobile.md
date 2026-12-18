# Heaton Life User Guide — iPhone, iPad & Android

Heaton Life lets you experiment with **emergence**, the way simple rules give rise to complex behavior. Try [Planets](#planets) to watch life spread across a changing world, grow a pattern in Conway’s Game of Life, breed new MergeLife rules, or explore a fractal. Each world gets its own place in your library.

Simulations run on your device. You choose when to export a copy or open an external link. See the [privacy policy](privacy.md).

There is a separate guide for [Windows and macOS](manual-app.md).

---

## Families, Rules, and Worlds

- A **family** is a form of physics — MergeLife, Life-like, Generations, Wireworld, Classic Lenia, and so on. Each family is one tile in the New-world picker.
- A **rule** is the set of constants inside a family: a Life-like rulestring such as `B3/S23`, a Generations rule such as `B2/S/C3`, a MergeLife rule code, a Cyclic state count. The same family with a different rule is a parallel universe — a pattern moved between rules usually dies within a step, and finding the ones that survive is half the fun.
- A **world** runs one rule and keeps its parameters, starting seed or cells, current state, and generation. It stays the same world through running, pausing, editing, and reloading.

For a grid simulation, you can often change the rule within its family. [Planets](#planets) uses a shared set of rules and measures age in years. You can change the starting conditions or intervene as the planet evolves.

## Getting Started

The **worlds library** shows a card for each saved world. Choose a card to continue, or use **+ New world** to start your first one.

<img src="manual/mobile-library.jpg" alt="The worlds library on an iPhone" width="360">

- **+ New world** — Opens the picker (next section).
- **Import** — Choose a [file type](#importing-patterns), **Open any file** to let Heaton Life identify it, or **From clipboard** to make a world from a copied pattern.
- **☰** — Open **New World from Clipboard**, **Evolve MergeLife**, this **Heaton Life Manual**, or **About**. About includes the app and library build details, **Privacy Policy**, and **Planet data credits**.

Use **★** to mark a favorite. Choose **…** to rename or duplicate a world, or to export a planet checkpoint. Choose **×** and then **Delete** to remove a world permanently. To delete several worlds, check **Don't ask again for 10 minutes** before choosing **Delete**. Each **×** then deletes a world immediately until the 10 minutes are up or you quit the app. Choosing **Keep** leaves confirmations on.

## Creating a World

**+ New world** opens a picker with five categories. Scroll down to [**Planets**](#planets) for a globe, or pick a family from the other four categories below.

- **Cellular Automata** — MergeLife, Life-like, HashLife, Generations, Larger than Life, Rule Table, Elementary, Cyclic, and Wireworld.
- **Continuous Fields** — [Classic](#classic-lenia-creatures) (including [Expanded Lenia](#expanded-lenia)), Asymptotic, and Flow Lenia, plus Gray-Scott.
- **Swarms** — [Boids 2D and Boids 3D](#experiment-with-a-flock).
- **Fractals** — Mandelbrot, Julia, Burning Ship, and Newton.

Tap a category, then a family. MergeLife opens a gallery of live previews so you can pick a starting rule.

<img src="manual/mobile-picker.jpg" alt="New world: pick a category" width="360"> <img src="manual/mobile-gallery.jpg" alt="MergeLife: pick a rule" width="360">

| Family | What you get |
|---|---|
| **Planets** | A globe with a changing climate, ecosystems, and civilizations. See [Planets](#planets) for your first experiment. |
| **MergeLife** | Colorful cellular automata where every rule is a hex code; the gallery's featured rules are a starting point, and the [evolver](#evolving-mergelife-rules) breeds new ones. |
| **Life-like** | Conway's Game of Life and its relatives — `B3/S23` and every common notation: isotropic, hexagonal, von Neumann, MAP, and the History and Super variants. |
| **HashLife** | Life on a plane with no edges, for huge patterns and giant leaps in time (see [The Unbounded World](#the-unbounded-world-hashlife)). |
| **Generations** | Life-like rules whose cells fade through dying states — `B2/S/C3` is Brian's Brain. |
| **Larger than Life** | Life with wide neighborhoods, written like `R5,C0,M1,S34..58,B34..45,NM` — Bosco's Rule and more. |
| **Rule Table** | Any rule a `.rule` file defines — Langton's loops, Byl's loop, the Evoloop, Langton's ant and more come built in. |
| **Elementary** | Wolfram's one-dimensional rules 0–255, drawn one row per generation. |
| **Cyclic** | N states that each consume the one before them — spirals and demons. |
| **Wireworld** | Electrons on wires: Empty, Head, Tail, and Conductor cells. |
| **Classic / Asymptotic / Flow** | Lenia — continuous Life with gliding lifeforms. |
| **Gray-Scott** | Reaction-diffusion chemistry: spots, stripes, dividing blobs. |
| **Boids 2D / Boids 3D** | Watch birds form groups, split apart, and rejoin as each bird responds to its neighbors. |

New worlds join your library automatically. Return to **Worlds** to save your progress. Most grid worlds start with a shape that fits your screen.

## Experiment with a Flock

Choose **+ New world → Swarms**. Older Reynolds worlds open in their original dimension.

- **Boids 2D** gives you a view from above. Tap to scatter nearby birds. **Show links** draws lines to up to three nearby birds within sight.
- **Boids 3D** lets birds fly through a box. Drag to orbit, pinch to zoom, and tap **Follow bird** to ride behind the gold bird. Tap **Fit** to see the whole flock again.

On a phone, tap **Edit** to see the view buttons and **World** to open settings. On a tablet, use **Tools** and the settings panel.

Tap **World → Size** on a phone or **Size** in the settings panel on a tablet. Set **Width** and **Height** in 2D, plus **Depth** in 3D. Try **Double all** to enlarge every side, or **Double depth** to extend only the 3D flight path. Choose **Change Size** to apply. Each side can range from 8 to 8,192 units. New 3D flocks start at 512 × 320 × 768.

Resizing pauses the flock and fits the camera to the new space. Each bird keeps its relative position, speed, and direction. The reset point resizes too. **Undo** restores the previous size. Resizing closes any recorded timeline. If the birds spread too far apart to flock, increase **Sight range** or **Count**.

**Big Bang** starts all the birds in the center, flying in different directions. **Reseed** scatters them at random. Switch **Edges** between **Wrap** to let birds reappear on the opposite side and **Bounce** to keep them inside the walls.

Try turning **Alignment** up to get the birds flying in the same direction. Raise **Cohesion** to pull groups together or **Separation** to give birds more room. These sliders work while the flock flies. **Sight range** controls how far birds look for neighbors. **Personal space** controls how close they get before steering apart.

Changing **Count** keeps the remaining birds in flight, makes the resized flock the new reset point, and clears the old timeline.

## Classic Lenia Creatures

1. Choose **+ New world → Continuous Fields → Classic → Creatures**. You can also open a featured creature directly or choose **Random world** for a fresh field of blobs.
2. Search for `3GH2s` and tap **Hydrogeminium saliens** to preview it. The arrows beside **All categories** filter the list. On a narrow screen, tap **Back** to return to your filtered list. On a wide screen you can see the list and details side by side. **Cancel** leaves the library unchanged.
3. Choose **Open world**. The creature starts at its original size, centered on a 256 × 256 grid that wraps at the edges. Try **Step** ten times, then **☰ → Reset to start position** to see the starting cells again.

The 530 creatures share 439 distinct codes. Search for `O2v` to compare the two *Orbium virtualis* entries. They have different IDs, sizes, and time scales (T = 320 and T = 1280).

### Experiment with the rule

On a phone, tap **World** for settings and **Edit** for selection tools. On a tablet, use the settings panel and the floating edit bar. Scroll the settings to reach the rule controls.

- **Rings** lists weights from the center outward. Hydrogeminium uses `11/12,11/12,1`.
- Tap **Kernel** or **Growth** to cycle functions.
- **T** is the number of steps per time unit and **dt** is the time per step. Edit either one and the other updates.

Changing these settings keeps the current cells, generation, and reset point. Use **Undo** to restore the previous rule.

### Expanded Lenia

In **+ New world → Continuous Fields → Classic**, choose **Multiple kernels** to combine several responses on one field, or choose **Two channels** or **Three channels** to explore interacting fields. These examples come from Bert Chan. To try a second response on a creature you already have open, choose **Add a second kernel** in Classic settings. This duplicates its kernel so you can edit the copy.

Try **Three channels** to see how one field affects another.

1. On a phone, tap **World** and scroll to the channel controls. On a tablet, use the settings panel. Choose **Ch 2**. Drawing, picking, filling and behavior measurements now use channel 2. Switch **Composite** to **Solo** to see it alone. In the composite, channels 0, 1 and 2 appear in red, green and blue. **Gain** changes the selected channel’s brightness without altering the cells.
2. In the matrix, rows are sources and columns are destinations. Tap the count in row 1, column 2 to select **Interaction #5**. Channel and interaction numbers start at zero. When a pair has several kernels, choose its count again to cycle through them.
3. Open **Measure and compare… → Inspect**. Select a cell and use the field button to cycle through views. **Response** shows this kernel’s growth from channel 1. **Contribution** includes the time step and its share of the strength entering channel 2. **Change** shows the actual difference in channel 2 after combining all inputs and clipping the result to [0, 1].
4. Return to settings, set **Strength** to `0` and inspect the same cell again. The response stays the same and the contribution drops to zero. **Undo** restores the original strength. A channel with no positive incoming strength keeps its cells.

**From** and **To** change the selected interaction’s source and destination. **Radius ×** multiplies the base radius. **Kernel**, **Rings**, μ, σ and **Strength** also belong to that interaction. The base radius, **Growth** function and time step apply to the whole network. **Duplicate** and **Remove** change the number of interactions. The channel count is fixed when you open the world. The limits are 8 channels and 64 interactions. Settings show estimated memory use in MiB. A device can refuse a large network even if the grid fits, because each kernel needs memory. Try a smaller grid or fewer interactions before transferring a world to a phone.

**Compare** can vary a parameter of the selected interaction while measuring the selected channel. In **Discover from here…**, choose **Score ch** and an interaction before setting the μ and σ ranges. Changing the interaction resets those ranges. The whole network runs during the search. Replay shows the scored channel and **Create as world** opens all channels.

### Explore a 3D creature

1. Open **New → Classic Lenia → 3D creatures**. Search for `chan3d-003` to start Diguttome saliens. The separate catalog has **36** specimens on 64 × 64 × 64 boards.
2. Tap a slice to move the shared crosshairs. XY holds Z fixed, XZ holds Y fixed and YZ holds X fixed. On the fourth view, switch **Maximum** to **Volume** to see how nearer cells obscure deeper cells. **Axis** changes the viewing direction.
3. Pause. Choose **Mark corner**, move the probe to the opposite corner and choose **Fill** with a density from 0 to 1. **Undo** restores the box. **Set start** sets the state to which **Reset** returns.
4. Reopen the volume from **Worlds**. Use **Export** for an exact `.hlenia` copy, including the reset point. **Copy 3D** and **Export 3D JSON** round densities to 8 bits and need at least two Z layers. A 2D paste is rejected.

History holds up to 12 entries depending on memory. Try the original 64³ size if an imported volume exceeds the device budget.

### Compare a learned rule

Open **New → Flow Lenia → Learned course**. The first example uses seed 73, held out during training. **Play** advances the baseline and fitted rule together. The gold cross marks the target. **Score** reports progress toward it over 32 steps as a fraction of the board diagonal. **Crossing** shows the fraction of mass currently past the wall.

Use **Next** to reach the stress case, seed 131. The fitted rule moves closer but sends almost no mass through the distant opening. **Open fitted start as world** makes a separate editable experiment at generation zero. The initial demo uses the published fit. You can train another rule from the same layouts.

The [Mac checks](audits/lenia-research.md) cover **530/530** original Classic creatures, **36/36** 3D specimens and both rules on all seven layouts. Phone and tablet layouts were exercised in the Mac Editor. Physical device performance remains unverified.

### Train a rule on your own Flow layouts

1. Start in **New → Flow Lenia → Learned course**. Use **Edit course** to try the published layouts or **New course** to start empty. In an extended Flow world, choose **Train course from here…** in the Flow search panel to capture its current state as the first layout.
2. Choose **Add .hlenia…** to add saved extended Flow experiments. Use the same baseline rule throughout. Each layout retains its current generation, walls, local strengths, sources, sinks, mass counters and scheduled events. A different target alone cannot turn a training start into a held-out example.
3. Use **Prev** and **Next** to set each target and split. Choose at least one training layout and one distinct held-out layout. Use **stress** for optional harder cases. Only training scores determine the winner.
4. Choose the interaction, number of steps, objective and lists of μ and σ values. Start with two values in each list for four candidates. **Progress** measures movement toward the target. **Robustness** compares the response to an event-free control over time. **Recovery** compares them at the final step. Include scheduled disturbances to make the last two objectives useful.
5. Choose **Train course**. The first replay shows the first held-out layout. Compare the baseline and fitted scores, then check the other layouts. Scores cover the entire trial even when replay is paused. A rule that gains distance can still miss the opening. A mass source can also improve the score without moving the original population.

**Save .hcourse…** preserves the inputs for training again. **Export results CSV…** records every selection trial and both final runs per layout. **Export fitted .hlenia…** saves the selected layout at its captured generation. **Open fitted start as world** makes an editable copy. Keep fresh test cases aside if you use the results to tune the grid again.

The [custom course checks](audits/lenia-custom-course.md) ran on the Mac only.

On smaller screens scroll to the grid and training controls. Shorter runs use fewer updates. Start with small boards and check the trial count before training. Physical device performance is unverified.

### Running large Lenia worlds

Large steps run in the background. **Pause** lets the current generation
finish. Resume to finish the step. A recorded step keeps its original
length. Closing or saving can wait for work already in progress.

On phones and tablets, Discover uses one search worker. The app budgets
about 96 MiB for Lenia work. A 256 × 256 three-channel world with nine
connections can fit in Inspect and still need more memory for comparison
or discovery. For a smaller experiment, start a separate world and record
the new dimensions. Changing the board size can change the outcome.

Rotate the device while Inspect is open to reflow the controls. Leaving
Inspect discards a pending preview.

Undo and the timeline may keep fewer frames to leave room for simulation.
If a tool cannot fit another copy of the world, the app reports that limit.
Opening the tool never reduces precision or changes the size of the world.
[Compatibility checks](audits/lenia-performance.md) cover all 530 Classic
creatures, 357 Expanded records and four Flow cases.

### Flow-Lenia experiments

Choose **New world → Continuous Fields → Flow → Two populations**. Two disks share one density field. Each carries a different pair of kernel strengths. Choose **Clumping soup** for the original Flow settings.

1. Tap **World** to open **Settings** on a phone, or use the dock on a tablet. In **Field**, choose **Population A** or **Population B** and draw where the disks meet. Switch to **Probe** to sample a cell. Cycle the layer button to compare **Identity** (the first strength’s share), **Density**, **Direction** and **Budget**. In an imported multichannel world, **Ch** selects the channel for Density, Direction, population brushes, probes and events. Identity and Budget combine the channels. Identity needs a world with local strengths.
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
2. **Play both** or **Step both** until generation 200. On a phone, tap **Showing A** or **Showing B** to switch views. Both runs keep advancing together. Larger tablets show both at once. At this point B has about 24.109 units of mass and 156 cells above 0.05. A has about 22.433 units and 141 cells. These are [short-run observations](audits/lenia-behavior.md).
3. **Export both to CSV** records the two runs with an arm column. **Reset both** restores the shared field and each chosen rule. **Done** returns to the paused live world. Export before leaving Compare or starting another pair.

The variable button also offers **dt**. **By generation** advances both by one. **By simulated time** takes B to the first reachable time at or beyond A’s. Compare the actual elapsed times shown. Use generation alignment if one A step would take more than 256 B steps. For single-channel, single-kernel rules, **Family** uses only the numeric field, with values in [0, 1], and starts both variants at generation zero with [shared defaults](../spec/lenia-behavior.md#controlled-comparisons). The original world and Zoo entry stay in their own family.

### Discover Lenia

Choose **Discover Lenia** on the home menu to begin with Orbium or pick a catalog creature. From a Classic, Asymptotic or Flow world, choose **Discover from here…** in World settings to capture the current rule, cells and generation. Your source stays intact.

**3D Classic** — Choose **3D catalog…** in search setup or use **Discover from here…** in the 3D tools. Try Diguttome saliens (`chan3d-003`). The gallery shows a maximum projection along Z. During paired replay switch between XY, XZ and YZ. Speed uses motion in all three directions. Area counts occupied voxels, and bodies can touch diagonally across any seam. All 36 3D catalog entries participate in the duplicate check.

**Extended Flow** — Choose **Discover from here…** in an experiment’s World settings. Choose the interaction to vary and the channel to measure. Trials advance all channels with the same walls, local strengths, resources, events and clock. Check whether a source keeps replenishing a candidate before interpreting survival. Only archives with matching environments can be compared for duplicate starts.

Both searches vary μ and σ with optional starting density edits. Transport and kernel settings stay fixed. Pause or finish the search before replaying or exporting. For these profiles **Export start…** saves the entire `.hlenia` world in place of a cropped Zoo entry. Keep the `.hsearch` file to resume the search or review its lineage.

On a small screen, begin with the 3 × 3 sweep and short horizons. A 64³ volume has 64 times as many density values as a 64 × 64 board. Check the estimated updates and worker count before starting. These layouts have been tested in the Mac Editor only.

1. Try the **3 × 3** grid with zero extra rounds. Columns vary μ and rows vary σ while the starting cells stay fixed. Check the number of simulations and generation updates before choosing **Start search**. A 9 × 9 grid gives a finer view.
2. Choose a mover, oscillator or replicator objective. Increase the horizon to watch longer. The warm-up skips the initial transient. The sampling interval must divide the warm-up and horizon. Extra rounds mutate rules and optionally starting cells. Each selection seed adds a disturbance per candidate. A single objective uses the lowest trial score.
3. Select a finished cell. **E** means extinct, **X** expanded, **S** stationary and **M** moving. Change **Moving at speed ≥** to relabel results without repeating the search. Switch trials to inspect measurements. **Previous** and **Next** include offspring. **Elites** shows the highest positive score in each occupied bin. The original map uses speed and mean area.
4. **Replay A/B** compares the original rule and the selected rule from the same candidate cells. Zoom and gain affect both previews. On phones the app evaluates one candidate at a time. Scroll to reach the controls below the grid. Tap the A/B label to switch previews on narrow screens. **Search nearby** narrows the ranges around your selection. **Create as world** opens its exact evaluated start in the ordinary editor.

**Saved searches** lists completed and paused runs. Each search saves completed batches to its own `.hsearch` file under `lenia-searches`, separate from MergeLife finds. Leaving or suspending the app keeps completed batches. Resume to repeat any unfinished batch.

For a broader search, switch **Original map** to **MAP-Elites** or **CMA-ME**. Choose two different behaviors for the axes. Adaptive bins move as batches finish. CMA-ME adapts μ and σ for the selected interaction. Leave the three weights at zero for the selected objective, or combine the weakest mover, oscillator and replicator scores with integer weights.

Pause or finish the search. **Ranked gallery** shows animated starts. Pick a card and use **Review lineage** to visit a parent or descendant. A score gap of 0.001 or less is flagged for review. For ordinary 2D starts, **Add to Zoo** keeps the selection.

Use **Run checks** to compare the selected start with its ancestor, damage, noise, an absorbing stripe (a plane in 3D) and unseen seeds. The default checks run at 8 and 16 updates for 3D, 32 and 128 for extended Flow, and 128 and 512 for earlier profiles. Inspect failures and individual measures even when the overall score is high. Shape periods and persistent daughter matches are screening results. The closest catalog start or saved search can reveal duplicates. Choose **Export CSV…** for trial details.

**Export search…** saves a portable checkpoint. Use **Saved searches → Import…** to open a file. Use the system share sheet when exporting. Scroll to see trial rows and tap the A/B selector on narrow screens. Resume updates a private copy. Keep the original file with the CSV so the candidate IDs remain meaningful.

The [Mac checks](audits/lenia-spatial-search.md) covered **530/530 Classic starts**, 543 evolved fields, **36/36 3D starts**, 60 additional 3D search fields and 16 extended Flow snapshots. The 3D and Classic fields use Bert Chan’s reference. Flow uses Plantec’s transport reference. Mobile layouts were exercised in the Mac Editor. Physical device performance remains unverified.

### Stamp and save creatures

Choose **Stamp a creature…** in settings or browse the catalog from **Zoo**. Choose **Stamp** and tap the grid to place a copy. An amber warning means the settings differ or are unknown. The world menu shows **Paste · Keep current rule** or **Paste · Use specimen rule**. Select that row to switch. With **Use specimen rule**, the rule changes when the stamp lands. Canceling the ghost leaves the world untouched. One **Undo** removes the stamp and restores the old rule. **New world** opens a separate copy with the specimen’s rule.

Use **Select** to mark a rectangle, then **Zoo +** to save its cells at full precision with their rule. These captures appear in **Personal Zoo**, separate from the read-only catalog. Tap a capture to arm it for stamping, or choose **New world** or **Export JSON** below it. **Copy** followed by **Worlds → ☰ → New World from Clipboard** also starts a world from a selection.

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

The Pixel 10 and the iPhone and iPad simulators passed the same checks. Physical iPhone and iPad testing remains open. See the [test results and remaining limits](audits/lenia-catalog-1g.md).

The [live editing checks](audits/lenia-experiments.md) also covered all 530 creatures. Both fields and every numeric rule value survived a Python → .NET → Unity → Python exchange exactly. The edited Orbium example matched Chan’s CPU calculation at generations 150, 151, and 200.

The [Classic exchange format](../spec/lenia-catalog.md) describes one two-dimensional field and one kernel. [Expanded Lenia](#expanded-lenia) also opens individual [two-dimensional network records](../spec/lenia-expanded.md) with a shared base radius and growth function. The first kernel sets the time step. Asymptotic and Flow are separate families.

The [Expanded Lenia reference checks](audits/lenia-expanded.md) covered **357 individual records** from Chan’s `found` files, separate from the Classic catalog. All 357 opened and round-tripped through JSON. Python, .NET and Unity matched all 369 tested fields after evolution within a per-cell tolerance of 10⁻⁶.

## Planets

**Try a five-minute experiment.** Can a city get its power back after a solar storm? Start with **+ New world → Planets**. In **Earth’s History**, choose **Modern Earth · 2026**, then **Create world**. Cities are already lit, so you can watch a change right away.

1. Open **Views**, choose **Surface**, and drag the globe to find a cluster of lights on the night side. Use **Camera** for more viewing controls.
2. Tap a bright region to see who lives there. Choose a civilization at the top of the region card to see its settlements, food and water needs, aid, and migration.
3. Open **Intervene**. Under **Disasters**, choose **Severe solar storm**, pick a strength, and choose **Simulate**.
4. Advance through the aftermath one year at a time. Check which cities lose power and when service returns. Open **Journal** to revisit the event. When an entry has a location, you can jump to that region.

<img src="manual/mobile-planets.jpg" alt="Modern Earth with the night side visible and the World overview below" width="360">

### Choose a starting point

- **Earth’s History** offers five starting dates, from Snowball Earth through Modern Earth. Each continues under the same simulation rules. See the [planet data credits](planet-credits.md) for the sources and assumptions behind these worlds.
- **Earth’s Early Solar System** starts at formation. Choose **Earth** here to begin with a hot, lifeless planet. Watch for the first liquid water as it cools.
- **Interesting Starter Planets** gives you different environments to explore. Compare their starting conditions before you choose one.
- **Build a custom planet** lets you change the star, orbit, water, and grid. The life and civilization ratings are estimates. A promising start can still end in extinction.

### Read the globe and the World card

**Globe** keeps both sides lit. Colors identify civilizations. Where several share a region, the stripes show their shares of the local population. Tap a region to inspect it, or choose a civilization in the legend. Choose **Surface** to return to daylight, night, and clouds. You can also compare the terrain and temperature views.

**World** opens on **Overview**. Tap **Mean temperature** to chart it over time, then add **Atmospheric CO₂** to compare the two. Change the range and drag the chart to look back. Use **Climate** for surface conditions and **Biosphere** for the species living there. **World population** counts every member of a species that has learned to use tools, including those living outside settlements. The line below shows how many live in active settlements. Microbial biomass measures the carbon in microbes, in metric tons.

**Civilization** ranks societies by current technology level, then population. Select a row once to center its territory and again to open its details. Compare the three technology readings after a solar storm.

- **In use** shows the highest level any settlement in that civilization operates now.
- **Still known** shows the highest level its people remember. They can remember how to run a Digital network even while the power is out. Skills can fade over generations without practice or teaching.
- **Highest ever** records the civilization’s peak, even if the settlement that reached it is gone.

A civilization can keep its name even when every city closes. Its detail card shows how long its settlements have been active, how long at least one community has kept organized farming going, and when its cities first appeared or returned. A city needs **Level 4 · Urban** or higher. If every city falls back to farming, the city history records the gap. A power outage alone can leave cities intact.

**Living conditions** counts residents of settlements this civilization governs, including citizens of other civilizations. **Short of food or water** counts everyone living in a settlement where basic rations or drinking water still fall short after aid. A resident counts once even when both are short. **Food reserves** averages how full household supplies are, giving each resident equal weight.

**Over local capacity** adds up the number of people beyond what each settlement’s food and services can support. If one town can support 1,000 people and has 1,150 residents, it adds 150 to this figure. Space elsewhere helps only when people or supplies move. A falling number can mean that supplies improved or that people left or died. Select **Living conditions** to compare readings and find the affected regions on **Globe**.

### Follow a growing city

Tap an inhabited region on **Globe**. **Births minus deaths** estimates annual growth at the current food supply. For example, 12 births and 8 deaths per 1,000 residents mean 0.4% growth per year. Migration and sudden disaster losses appear separately. A city can keep growing as birth rates fall. If power fails, its farms may support fewer residents and deaths can overtake births.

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

To continue elsewhere, return to **Worlds** and choose **… → Export current checkpoint…** on the planet's card. Save the JSON file with your device’s file picker. On the other device, choose **Worlds → Import → Planets** and select the checkpoint to create a separate world. A checkpoint recreates the current run from its starting conditions and actions. Other saved histories and local Journal snapshots stay on the original device.

A long history can take time to reopen. The loading screen shows the planet’s age as it replays. You can cancel while it runs. If **Earlier save restored** appears, check the age before continuing. The app opened the most recent checkpoint it could read. Later changes may be missing.

## The World Screen

The controls below apply to the grid and pattern simulations. For the globe and its clock, see [Planets](#planets).

### On a phone

The world fills the screen from the top bar to the transport bar. **< Worlds** in the top-left returns to the library; the generation shows in the top-right (with the population, the number of live cells, for Life-like worlds).

<img src="manual/mobile-world.jpg" alt="A Life-like world on an iPhone" width="360"> <img src="manual/mobile-rule-popup.jpg" alt="The rule popup on an iPhone" width="360">

The transport bar holds **Play / Pause**, **Step**, the **speed** slider (steps per second), **Edit**, and **World**:

- **Edit** shows and hides the editing tools: the edit strip across the top of the canvas, the view controls (**Fit** and a zoom slider) above the transport, and the measuring readout. Phones open every world in viewing mode, so the canvas is clear until you ask for the tools.
- **World** opens the world's **Settings** page; **Done** at its top-right returns to the canvas.

The Settings page holds, from the top:

- **Name** — Rename the world.
- **Rule** — For MergeLife, Life-like, Generations, and Larger than Life. Type a rule and tap Done on the keyboard: a valid rule is tidied into its canonical spelling and the world starts again from its seed under it; an invalid one is refused, a message says why, and the old rule comes back. A Rule Table world shows its rule but keeps it — pick a preset or open a `.rule` file to get another.
- **B/S…** — At the end of a Life-like world's Rule row. It opens the **rule popup**: choose a neighborhood (**Moore**, **Hex**, or **von Neumann**) and tap the numbered chips in the **B** (birth) and **S** (survival) rows to change the rule at once (the world starts again from its seed, as with a typed rule). A bright chip counts every arrangement of that many neighbors, a dimmer one only some. **Done** closes it.
- **Preset** and **Colormap** — Tap to cycle. A preset restarts the world from that recipe, keeping its size and topology.
- **State colors** — **Edit** opens a panel where you can give any state a color of your own (R, G, B sliders or a hex code; **Reset** and **Reset All** put the originals back).
- **Topology** — What lies past the edges, for Life-like, Generations, Larger than Life, Rule Table, and Wireworld: **Walls**, **Torus** (wrap around), **Klein** bottle, **Cross**-surface, or **Sphere** (square worlds), and for a torus or Klein bottle a shift along one pair of edges. **Apply** keeps the cells.
- **Size** — Set **Width** and **Height**, plus **Depth** in [Boids 3D](#experiment-with-a-flock). In grid worlds, choose an **Anchor** square to place the old world in the new one. **Change Size** applies it.
- **Reseed** (a fresh random start with the same rule) and **Defaults** (the family's defaults, keeping the size and topology).
- **Export JSON** (Classic Lenia), **Export RLE**, or **Export PNG ×4** (see [Exporting Patterns](#exporting-patterns)), and the family's parameter sliders.

The **☰** menu on the canvas holds whole-world actions and settings, each where it applies: **Rule lab — decode this rule** (MergeLife), **Track history** (Life-like), **Open as unbounded world**, **Pattern info**, **Show grid lines**, **Bold grid lines**, **Show crosshair**, **Invert colors**, **Show cell icons**, **Full screen**, **Select all cells**, the **Origin** row (**Set**, **Restore**, **Center**), **Paste mode**, **Paste point**, the paste rule, **Random fill**, **Step**, **Step base**, **Auto fit**, **Stop if dead**, **Set generation…**, the **Timeline** row, the **Undo memory**, **Timeline memory**, and **Timeline frames** steppers, **Reset to start position**, **Set start position = current state**, **Clear all cells**, **Fill all cells with current ink**, and **Save snapshot (PNG)**. These are explained in the sections below.

### On an iPad or Android tablet

<img src="manual/ipad-world.jpg" alt="A Life-like world on an iPad: settings below the canvas, tools floating" width="600">

A tablet uses the larger layout: the settings panel (the same rows as a phone's Settings page) sits beside the canvas in landscape and below it in portrait, the transport bar carries **Play / Pause**, **Step**, **Clear**, **Speed**, **Snapshot**, and **Tools** (show or hide the editing tools), and the edit bar floats over the canvas, where you can drag it out of the way. **Clear** empties the world and starts its generation count again at 0 (a MergeLife world fills with its background color).

The tab on the settings panel's inner edge — **»** beside the canvas, **▼** below it — folds the panel away to a thin strip so the canvas takes the room; tap it again to open the panel. The fold is remembered for every world.

### Life-like rules

Besides `B3/S23`, the Rule field takes isotropic rules (`B2-a/S12`), hexagonal and von Neumann rules (a trailing `H` or `V`, drawn as hexagons or diamonds when you zoom in), and `MAP` strings. Add `History` to a rule (`B3/S23History`, or `LifeHistory`) for seven states that record an envelope of every cell that has ever been alive — **Track history** in the ☰ menu turns it on and off for the world as it is — or `Super` (`LifeSuper`) for 26. Changing between a rule and its History or Super variant keeps the world's cells.

### Running a world

- **Step** in the ☰ menu (− and +) makes each step longer: the **Step base** (2 unless you tap it to cycle, or **Set…** to type one) raised to a power. A long step shows a **stepping…** chip with its progress.
- **Stop if dead** pauses the run when no cell is left alive; **Auto fit** keeps the pattern in view as it grows; **Set generation…** sets the counter.
- **Reset to start position** returns to the start; **Set start position = current state** makes a new one.

## Editing Worlds

The edit bar offers **Pan**, **Draw**, and **Select**, plus **Undo**, **Redo**, **Paste**, and **Zoo**. Every world opens with **Pan**. Editing never resets the generation.

### Touch gestures

- **One finger** does what the tool in hand does: **Pan** drags the view, **Draw** paints, **Select** drags out a selection. With a pattern armed for pasting, a tap stamps it and a drag pans.
- **Two fingers** always navigate: pinch to zoom around your fingers and drag with both to pan. Two fingers never paint — a stroke the first finger started is rolled back the moment the second lands.
- You can zoom out until each cell is a single pixel and in to 32× (further on very large worlds). **Fit** in the view controls brings back the whole world.
- A finger on the canvas shows the cell under it in the **readout**, counted from the origin, with its state (`(12, -3) · live`), and a selection's size and live cells. **Show crosshair** reads the center of the canvas instead, so your finger doesn't hide the cell.

### Draw

Drag to paint with the current ink and brush size. The ink picker depends on the family: **Life-like**, **Generations**, **Larger than Life**, **Rule Table**, **Wireworld**, and **Cyclic** have a swatch per state (a rule with many states shows the first dozen); **MergeLife** has **hue** and **lum** sliders plus **White** and **Black**; the Lenia families have a **Value** slider (each dab is a soft bump); **Gray-Scott** offers **Seed** or **Substrate**. **Boids 2D** lets you scatter the flock with a tap. In **Boids 3D**, drag to orbit. **Elementary** has no painting. Families with ink share **Pick** (the next tap picks up the ink under your finger) and the **size** slider.

To erase, paint with the family's blank: the dead swatch, the lowest value, or **Substrate**. In MergeLife, **Background** picks the world's own background color as the ink.

<img src="manual/mobile-mergelife.jpg" alt="A MergeLife world on an iPhone" width="360">

### Select, Paste, Zoo, Undo

- **Select** — Drag out a rectangle; drag its corners and edges (the handles) to resize it. Then **Copy**, **Cut**, **Fill**, **Clear**, **Zoo +** (save it to the zoo), **Shrink** (to the live cells inside), **Fit** (zoom to it), or **Deselect**. A second row turns (**CW**, **CCW**) and mirrors (**Flip H**, **Flip V**) the selection's cells, clears everything **Outside** it, fills it with a **Random** soup (Life-like, Generations, Larger than Life), or pastes the clipboard exactly into it (**Paste In**). **Advance** runs the selection alone one step, and **Advance Out** everything outside it. Copy also puts the pattern's RLE text on the clipboard for the families whose cells are states.
- **Paste** — Arms a translucent ghost of the pattern. Tap to stamp it as often as you like. Drag to move the view. Use the paste row to set the mode (**Or**, **Copy**, **Xor**, or **And**, where available), hold the pattern by its **Middle** or a corner, turn it, flip it, or **Cancel**. You can paste RLE text copied from LifeWiki or a single Chan JSON creature in a Classic world. Patterns stay within their family. An amber ghost warns of different or unknown settings. Life-like and MergeLife offer **Use Its Rule**. Lenia uses the [paste rule choice](#stamp-and-save-creatures) in the world menu. Unknown settings always keep the current rule.
- **Zoo** — The family's pattern library: built-ins (Life's spaceships, oscillators, still lifes, methuselahs, and Gosper gun; HighLife's replicator; Wireworld's clock and diode) plus your saved selections, marked "yours". Patterns from other rules are listed under **Other rules — may not survive here**. Tap a card to arm it for pasting; **×** deletes your own.
- **Undo** and **Redo** — Step back and forward through everything you've done: strokes, stamps, clears, rule and setting changes, resets, selections, and runs (Play to Pause is one step). How far back you can go is set by **Undo memory** in the ☰ menu (128 MB unless you change it).

<img src="manual/mobile-zoo.jpg" alt="The zoo for a Life-like world on an iPhone" width="360">

### The timeline

Tap **Record** in the ☰ menu's Timeline row and every step keeps a frame. A bar appears above the transport: **Rec**, **<<** (play backward), **<** (one frame back), the frame readout (`37/120`), a scrubber, **>**, and **>>** (play forward); a tablet's bar adds **Close**, and on a larger tablet **|<** and **>|** for the first and last frames. Moving to a frame shows the world as it was, paused; **Step** then shows the next frame and **Play** plays on past the recording's end. Editing the world at an earlier frame cuts off the frames after it. **Go to…** jumps to a frame and **Close** discards the frames, leaving the world where it is. A timeline keeps 1,000 frames unless you change **Timeline frames**.

## The Unbounded World (HashLife)

The **HashLife** card on the Cellular Automata page opens an unbounded world: Life on a plane with no edges. Patterns of millions of cells run here, and one step can leap any number of generations. A new one starts with the Gosper glider gun; **Preset** cycles through it, the R-pentomino, Acorn, and HighLife's replicator. Giant pattern files open here too.

<img src="manual/mobile-hashlife.jpg" alt="An unbounded world on an iPhone" width="360">

- **The transport bar** holds **Play / Pause**, **Step**, **Reset**, the speed slider, and on a phone **World**, which opens the settings over the canvas (tap it again to close them). A tablet shows the settings panel and **Snapshot** instead, and **Tools** where there's room.
- **The edit bar** is the grid world's: **Pan**, **Draw**, **Select**, **Undo**, **Redo**, **Paste**, **Zoo**. To draw, zoom in until a cell is at least a pixel; an **Ink** row shows a swatch for every state, dead first (paint with the dead one to erase).
- **The status strip** holds **Zoom In**, **Zoom Out**, **Fit**, and **Grid**, and a readout of the population, the step, the scale (`16 cells/px` zoomed out, `4 px/cell` zoomed in), the center cell, and the memory in use.
- **Lost?** When nothing alive is in view, a card says so, points an arrow toward the pattern with its distance in cells, and offers **Fit** to bring it back.

The settings hold **Name**, **Preset**, **Rule** (any Life-like rule, `B0` rules included; on a two-state world **B/S…** opens the rule popup; a rule change keeps the cells), **Step** and **Step base** (a step can be as long as 2^509 generations), **Hyperspeed** (while playing, the step grows each time a full base of steps passes quickly, as far as memory allows), **Auto fit**, **Stop if dead**, **Generation**, **Memory** (how much the world may use: more makes big patterns faster and never changes the results; 256 MB to start), **Timeline** and **Frames**, the display rows, the paste rows, **Reset** and **Snapshot**, **Export RLE** and **Export .mc**, **Pattern info**, and **Grid world**: **Open** makes a new grid world around the live cells. The other way, **Open as unbounded world** in a grid world's ☰ menu puts its cells on a new unbounded plane.

The plane also runs History and Super rules (type one into the Rule field and the world converts), Generations rules, rule tables, and Wireworld, which arrive from files or from a grid world.

## Importing Patterns

On **Worlds**, choose **Import**. Each tile shows what opens and which file endings to look for. If you're unsure, choose **Open any file**. For patterns to try, follow the links under **Where to find patterns** to [LifeWiki](https://conwaylife.com/wiki), [Golly patterns](https://github.com/GollyGang/supplemental-patterns), or [Bert Chan's Lenia collection](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/animals.json).

**Patterns create new worlds.** Importing a pattern again creates another copy. To continue a saved world, choose its card on **Worlds**. For a ZIP or Classic Lenia collection, only the pattern or creature you choose becomes a world.

**Lenia experiments** also opens saved searches (`.hsearch`) and training courses (`.hcourse`) in their own tools. Choose **Create as world** for a search result or **Open fitted start as world** for a trained course when you want an editable world.

Heaton Life recognizes patterns by their contents. A [planet checkpoint](#planets) and a Lenia creature both use JSON, so either can appear in the file picker.

| Format | File endings | Opens as |
|---|---|---|
| [Lenia experiment](#save-and-resume-a-live-experiment) | `.hlenia`, `.hlenia.gz` | A Classic, Asymptotic, or Flow world with both its current field and reset point |
| [Classic Lenia](#classic-lenia-creatures) | `.json`, `.json.gz` | One Classic or Expanded Lenia creature, or a Classic collection to browse |
| RLE | `.rle`, `.txt` | A world of its rule's family: Life-like, Generations, Larger than Life, Rule Table, or Wireworld |
| Macrocell | `.mc`, `.mc.gz` | An unbounded world |
| Plaintext | `.cells` | Life-like |
| Life 1.05 and 1.06 | `.lif`, `.life` | Life-like |
| MCell | `.mcl` | Life-like, Generations, or Larger than Life |
| Rule file | `.rule` | A Rule Table world of that rule |
| PNG | `.png` | A MergeLife world, for a PNG exported from one; otherwise a picture of a pattern (white is dead, any other color alive) |
| BMP | `.bmp` | A picture of a pattern |
| gzip and zip | `.gz`, `.zip` | What they hold (from a zip, pick one file) |

The ways in:

1. **Worlds → Import** — Tap a file tile to open Files on iPhone or iPad, or the system picker on Android. Android may show extra files because many pattern formats have no registered file type.
2. **Share to Heaton Life** (iPhone and iPad): from the Files app, Safari, or Mail, share an `.rle`, `.txt`, `.mc`, `.cells`, `.lif`, `.life`, `.mcl`, `.rule`, or `.png` file and choose **Heaton Life** — it opens as a new world.
3. **MENU > New World from Clipboard**: copy a pattern's text — a LifeWiki code block, a forum post — or a selection in Heaton Life, and it becomes a world of its own.
4. **Paste inside a world**: copy a pattern's RLE text, then use the edit bar's **Paste** tool in a matching world to stamp it wherever you like.

**Classic Lenia.** Use **Worlds → Import → Lenia creatures** if your system doesn’t offer to open a JSON file in Heaton Life. For copied JSON, use **Worlds → ☰ → New World from Clipboard**. A single Classic or Expanded Lenia creature opens directly. A Classic collection lets you pick one. The reader accepts up to 4 MiB of uncompressed JSON and 4,096 rows, including headings. If a creature needs more room, the app asks before opening a larger world, subject to device limits.

A very large Life pattern may offer a choice of HashLife or a grid world. Only HashLife can open patterns too large for a grid. Check **Pattern info** in the ☰ menu for any details saved with a pattern, such as its name, author, and comments.

## Exporting Patterns

- **Classic Lenia** — In **Creatures**, **Export selected** saves the original creature and **Export matches** saves the entire filtered list. In a world, **Export JSON** saves the current cells and rule. A standard Classic export keeps the original rectangle while all activity fits inside it, then uses the full grid. Expanded Lenia exports all channels at full grid size. Both round cells to eight bits. Use [Save experiment…](#save-and-resume-a-live-experiment) for full precision. On the save screen, choose where to keep the file. **Copy JSON** puts one creature or the current world on the clipboard.
- **Export RLE** (in the world's settings) writes a Life-like, Generations, Larger than Life, Rule Table, Wireworld, or Cyclic world's live cells as a pattern file; **Export RLE** and **Export .mc** (Macrocell, with its timeline) do the same in an unbounded world. After saving, your device's file picker offers to save a copy wherever you like — on Android, that is the way to get a file out of the app.
- **Export PNG ×4** (MergeLife) saves the world's lattice as a PNG at four times its size, which can be imported again as a world. It goes to the Snapshots folder.

**Sharing a creature or resuming a world?** Chan JSON rounds cells to 8 bits and starts a new world at generation zero. Keep the world in your library to resume with full precision, its generation, and its reset point. A selection copied in the app keeps its exact values internally. The system clipboard receives 8-bit JSON when possible. If a step size can’t be represented exactly as 1/T or the JSON exceeds 4 MiB, keep the native world or Zoo capture.

## Snapshots

**Save snapshot (PNG)** in a world's **☰** menu (or **Snapshot** on a tablet, in an unbounded world's settings, or in a fractal) saves a picture of the current view, named `heatonlife-<family>-<date>-<time>.png`.

- **iPhone and iPad:** Open the **Files** app → **On My iPhone** (or **On My iPad**) → **Heaton Life** → **Snapshots**. From there you can share, save to Photos, or AirDrop them. Your worlds library lives in the same place.
- **Android:** Snapshots are written to the app's private folder, `Android/data/com.heatonresearch.heatonlife/files/Snapshots`, which you can browse from a computer over USB.

## Fractals

Fractals are the picker's fourth category. Each one you open is an **expedition** — a viewpoint saved in your library like any world. Four sets with presets: **Mandelbrot**, **Julia**, **Burning Ship**, and **Newton**.

- **Tap** to recenter on a point (a crosshair marks the new center until the frame arrives), **drag** to pan, **pinch** to zoom — the image stays glued to your fingers.
- The status bar's **Zoom In**, **Zoom Out**, **Home**, **Auto**, and **Snapshot** buttons (**In**, **Out**, and **Snap** on a phone) zoom at the center, return to the home view, start a hands-free dive toward the nearest interesting boundary (tap **Stop**, or any gesture, to end it), and save a snapshot.
- Deep frames take longer on a phone: a **rendering…** chip shows the percentage, with **Cancel** to abandon a frame and reset the iteration budget. The settings hold **Preset**, **Colormap**, **Max iter** (raised automatically as you dive), and **Name**; Julia adds its constant **c**, Newton its **Degree**.

Zoom goes to 10¹² — a trillion times.

<img src="manual/mobile-fractal-dive.jpg" alt="A Mandelbrot expedition on an iPhone" width="360">

## Evolving MergeLife Rules

**MENU > Evolve MergeLife** opens the evolver: a genetic algorithm that breeds MergeLife rules and scores each one by how interesting its world stays over time.

- **Start / Stop** — Begins a search from a fresh random population. The search runs only while Heaton Life is in the foreground; it pauses when you switch away and resumes when you return. Leaving the screen with **< Catalog** stops it.
- **Population**, **Steps per run**, **Eval cycles** — The search's size and patience. A phone has fewer cores than a desktop, so expect a slower search; lowering **Steps per run** speeds it up at the cost of rougher scores.
- **Keep above** — The score a rule must reach to be kept (scores run up to 5.0; the default 3.5 is the historical "worth saving" bar).

The preview runs the current best rule live above a leaderboard. A stalled population is automatically replaced by a fresh run (the `run 3` `stall 39/250` line counts down to it), and each run's champion is kept if it clears the bar.

- **Create world from best** — Opens the current best rule as a new saved world. **Copy rule** — Copies its rule code.
- **Finds** — Every kept rule, best first, each card running live; **Refresh** brings in new arrivals (`+3 new`), **Clear** empties the log, **×** removes one. Tap a card to open it as a **preview world** while the search keeps going, then **Create as World** to keep it or **Delete World** (or **< Evolve**) to discard. Finds persist between launches.

<img src="manual/mobile-evolve.jpg" alt="The evolver running on an iPhone" width="360">

## Tips

- **A pasted pattern dies immediately** — It was captured under a different rule; same family, different physics. Tap **Use Its Rule**, or try a world with the rule named on its zoo card.
- **"Paste rejected"** — Patterns belong to a family; a Life pattern pastes into Life-like worlds only.
- **I'm lost on the unbounded plane** — Tap **Fit**, on the card that appears or on the status strip.
- **A fractal frame never finishes** — Tap **Cancel**; it also resets a hand-cranked **Max iter**.
- **I can't find the editing tools** — Tap **Edit** on the transport bar (phone) or **Tools** (tablet).
- **The settings panel is gone** — It's folded: tap the tab at the edge of the canvas (tablet).
- **"Not undoable"** — The change was bigger than the undo memory; raise **Undo memory** in the ☰ menu.
- **Getting help** — **MENU > Heaton Life Manual** opens this guide; **About** shows the version and builds to include in a report.

---

*Heaton Life is provided under the Apache 2.0 License. MergeLife is described in Jeff Heaton's 2017 paper, "Evolving Continuous Cellular Automata for Aesthetic Objectives" (arXiv:1809.00656).*
