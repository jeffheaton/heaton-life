# Planets clock, observations and replay

Model `planets-coastal/58` starts an age-zero planet from its physical conditions and an evolutionary seed. Terrain uses the seed in the configuration. Ecological origins, branching and an automatically placed impact use the evolutionary seed and their prescribed PCG32 streams. These rules also apply when the caller selects a catalog starter. The climate starts hot and the twelve biological groups start empty. A dated survey is a different starting condition.

Version 28 accounts separately for mature sheltered prey and new growth, pays workshop orders from the material and energy actually available, and exhausts the freight budget on a fully booked shipment. Earlier replay files retain their input surveys and ordered interventions. Reopening a version 27 replay reconstructs its history under version 28 and exposes the source ID through the session’s upgrade notice. Corrected feeding and workshop payments can change species, settlement counts and technological history. An older survey without a measured CO₂ value retains its original 280 ppm reference.

The observed basin depth is zero on exposed land. Before filling basins, the engine reserves a surface-water film of `min(0.005 km, 0.10 × current surface water inventory)`. The water available to freeze is this film on land and the local basin depth at sea. The regional ice fraction partitions that water. A dry world can be cold without having snow.

The shared frozen-surface case samples land at both poles and a nearby ocean basin on a drifting world. [Frozen surface reference](../vectors/planets/frozen-surface/params.json)

## Reopening a local planet

The portable recipe remains the saved world. An app can retain a disposable local
snapshot of the last completed turn to skip reconstructing earlier turns. The
snapshot must match the selected checkpoint, recipe, age, simulation model and
storage layout. Verify its integrity before restoring any state. Ignore missing,
incomplete or incompatible snapshots and open the saved recipe normally. Never
import a snapshot or include one in an export.

A restored session must preserve random stream positions, pending work, shared
references, histories and the order of subsequent observations. Reattach runtime
subscriptions once. The same actions must produce the same observations and
portable save as an uninterrupted run. Snapshot bytes are private to the host.
They add no simulation steps and have no effect on either native implementation's
portable file format.

## Formation water and plate paths

The first uniform draw on PCG32 stream 83 sets the incoming water supply. Multiply
`water_inventory` (km of global equivalent water) by
`exp(water_delivery_spread × (2 × draw − 1))`. The spread ranges from 0 to 1.55
and defaults to 1.55. A zero spread still consumes the draw. Impact loss, protection
in ice, escape, atmospheric heating and the waterline use the resulting supply.

When computing the limits of plate travel, use the terrain waterline for
`plate_reference_water_km` (0 to 10 km). If absent, use `water_inventory`.
This reference fixes the paths at formation. Each subsequent shoreline follows
the moving terrain and the actual retained water. Neither parameter changes
the order of random draws. Save nondefault settings with the initial conditions.
An older save retains its original parameters on load, rewind and restart.

New Solar Earth starts use 1.6 km of water with a spread of 0.25 and a plate
reference of 1 km. This preserves the previous paths while narrowing the range
of water delivered. The same inputs work on any planet.
[Reference water depths and plate observations](../vectors/planets/water-delivery/params.json)

## Starting an inhabited world

The starting date determines the initial state. Procedural worlds advance from year zero to their catalog age on the selected seed. A dated survey supplies the known terrain, temperature baseline, named species and regional stocks or headcounts. Surveyed capabilities provide the initial equipment, local specialists, supplies, and connections to attempt actual service. Digital service still requires a powered computer and an exchange between operating settlements. The ordinary next ecology update consumes resources and can lose these capabilities. The survey makes no claim about the date that preexisting technology or species first appeared. Copper Basin supplies archaeological observations from its two regional grids. [Modern Earth census and first update](../vectors/planets/demographics/params.json)

Calibrate the opening climate before assigning the survey to the food web. On exposed land, inferred plant and animal stocks require a positive local plant growth rate, using the same light, water, temperature and boiling point as vegetation recovery. Keep directly counted regional residents. Keep the original shares where moisture permitted growth, returning any unsuitable share to the local resource pool. If the provisional climate excluded all land habitat but calibrated conditions support growth, allow plants and animals on that land and its qualifying shores. Marine stocks use aquatic habitat, and the microbial inventory and physical climate calibration retain their original inputs. The rule applies to every surveyed planet.

For a dated survey, the carbon cycle uses the fraction of equal-area regions whose measured elevation is at or above the opening waterline. This land fraction and its complementary ocean fraction determine the areas available for weathering on later climate updates. Worlds that start from formation estimate those fractions from their changing surface water inventory. [Snowball Earth weathering and thaw over 50 million years](../vectors/planets/snowball-climate/params.json)

A dated survey can supply one annual near-surface air temperature in kelvins per equal-area region, in `regional_temperature_k`. Subtract the field's arithmetic mean and add each regional difference to the planet's calibrated mean temperature. This supplies the local temperature for freezing, thawing and other temperature-sensitive regional processes. The broad latitude bands still supply food and water access. Later warming or cooling acts on the same regions. The opening field travels with the save. Recipes without the field retain their original latitude-and-elevation estimates.

Modern Earth uses the 1991–2020 NCEP–DOE Reanalysis 2 near-surface temperature normals. The preparation tool weights the twelve monthly means by their days and averages the Gaussian grid over the area of each of the starter's 64 × 128 cells. The resulting global mean is 287.823 K before anchoring to the starter's 14.8 °C. This is a typical annual climate pattern. The ordinary freezing rule estimates snow and sea ice from local temperature and available water. It does not resolve a particular season's ice edge. [NOAA source and grid](https://psl.noaa.gov/thredds/dodsC/Datasets/ncep.reanalysis2/Monthlies/LTMs/gaussian_grid/air.2m.mon.ltm.1991-2020.nc.html) · [Source NetCDF file](https://psl.noaa.gov/thredds/fileServer/Datasets/ncep.reanalysis2/Monthlies/LTMs/gaussian_grid/air.2m.mon.ltm.1991-2020.nc) · [Catalog preparation tool](../python/tools/build_earth_temperature.py) · [Regional reference values](../vectors/planets/modern-regional-climate/params.json)

## Civilizations, settlements and food relief

A civilization receives a permanent ID, a name, a founding region and year, and a founder species. A colony inherits the affiliation of its founding settlement. An independently established settlement can join a neighboring active settlement of its species. The lowest region number breaks a tie. An isolated founder creates a civilization. After the first local harvest check, each settlement retains its affiliation through isolation, new trade connections, and loss of technology. The registry keeps its founding record even if every settlement goes quiet.

A survey can assign a different civilization to each occupied cell of the same species. Modern Earth starts with six human civilizations whose membership comes from a population-weighted geographic overlay. This assignment supplies the opening memberships. The engine subsequently uses the same food and population rules on every world. Older replay recipes carry their own surveys, including any earlier single-civilization assignment. [Modern Earth geography and population sources](../docs/planet-integration/earth-societies.md)

Inhabited settlements with food reserves below 55% of capacity request food from adjacent settlements. Donors keep 60% of their own capacity in reserve. Each delivery is limited by the recipient’s shortfall, the donor’s available surplus and 4% of the smaller settlement’s capacity. Domestic requests are served first, then donors can fill cross-border requests. Region and species IDs break ties, and each delivered quantity is deducted from the sender and credited to the recipient in common stored-food biomass units. A shipment can help the receiving population while reducing the food available to the sender. It cannot restore a lost harvest. Food distribution uses shared simulation checkpoints, including annual updates during a megadrought. The observation ledger retains the latest 256 deliveries, and the native event stream can record an entire run.

An inhabited, operating settlement is short of food when its current household reserve is below basic rations, and short of drinking water when local access after diversions is below the drinking requirement. Observations use the same tolerance as the migration assessment. Neither reading initiates a delivery.

### Long-distance food relief

A settlement whose pantry is still below the basic ration target (55% full) after nearby settlements share food can ask its own civilization for more. It normally must come up short on two successive supply checks in different years. A verified satellite request can qualify on the first check. It receives at most one long-distance shipment per check. A settlement that recovers on local supplies stops requesting shipments. During a megadrought the supply check happens annually, after any scheduled food trade and local relief and before deaths are counted.

A settlement below the ration target after local aid can send a verified
request on its first supply check if its civilization has a working satellite
relay. The requester and donor both need at least Atomic technology, power
in use and working electronics. A gap in service or lack of an eligible
donor leaves the request pending under the ordinary two-check rule.
Process previously confirmed requests first, then immediate requests,
with each group in normal region and species order. All shipments share
the same physical routes, freight budgets and minimum donor reserves.
Credit satellite assistance only for food delivered on the first check.

Civil food convoys can travel two to six grid edges between settlements of the same civilization. Every stop, including the endpoints, needs inhabitants, at least Urban technology and standing public works. A route stays on land or stays in water. For each supplier the engine considers its shortest usable routes and picks the one with the greatest remaining carrying capacity. Each stop can handle its settlement stock times the smaller of its public works value and 0.10 per check. The stop with the least spare capacity limits the whole route. Donors keep at least 60% of their food storage for their own households. The simulation chooses the supplier that can deliver the most useful food, up to the recipient’s outstanding need. For equally useful loads it chooses the shorter route, then the donor with the lowest region and species IDs. The donor pays for the same quantity of food that reaches the recipient, and another convoy must use the carrying capacity still available that year. A shipment is dispatched and received within the same supply check.

The receipt identifies the two settlements, the intervening stops, when the shortage was first observed, when the first load arrived, and both pantries before and after delivery. A save carries the original player actions. Replaying those actions reconstructs each shipment and its effect on residents. [Shared domestic freight case](../vectors/planets/distant-food/params.json)

### Food and drinking water during a megadrought

Drought dries local freshwater, damages harvests and depletes food stores. Once a year, each affected inhabited settlement counts deaths attributable to household shortages after that year’s food deliveries. The settlement can receive emergency food from neighbors or scheduled deliveries from a distant trading partner. Freshwater diversions can supply water. Overlapping droughts can worsen the shortage in a region, but the settlement counts its residents once that year.

The food measure is the fraction of household storage occupied. A pantry at the emergency ration target of 55% meets basic food needs. The drinking-water measure is local freshwater access after drought and diversions. It takes 40% on this access scale to meet basic drinking needs. Both thresholds are game assumptions. Access represents available freshwater without modeling liters, treatment plants or household plumbing.

For each resource, divide availability by its threshold and cap the result at one. The unmet fraction is the rest. The annual food hazard is 0.12 times the unmet food fraction. The water hazard is 0.20 times the unmet water fraction. Apply the combined loss fraction, one minus the exponential of the negative sum of those hazards, to the residents present at the assessment. Round to whole residents, carrying the fractional rounding difference into the next consecutive year of shortages so small populations can eventually lose their last resident. Attribute the whole-number deaths in proportion to the two hazards, assigning the rounding balance to water. A community that meets both needs has zero direct drought deaths. Births and ordinary population change still contribute to the final census. Plants and wild animal populations continue to suffer habitat losses.

### Settlement migration during shortages

After food and drinking-water aid has arrived, settlements check whether households can meet their basic needs. A shortage can trigger migration when the **same resource** remains below its threshold at two consecutive observations in different years, within one modeled generation (25 years). A single lean year followed by recovery clears the request. An isolated food shortage and a later water shortage are separate events. A drought adds annual checks only for the affected regions. Elsewhere the engine uses its regular settlement and ecology checkpoints.

People can move to an inhabited neighboring settlement of their species in the same land or water environment. A host needs spare food and drinking water after providing for its own residents. Domestic hosts get first consideration, and an eligible settlement across a civilization boundary can take people in. At each check, the share seeking to move is one tenth of the larger persistent shortfall, expressed as a fraction of the basic ration or drinking-water target. Counts round down to whole people. The group goes to one directly adjacent host, favoring settlements in the same civilization, then the one able to accept the most people, then the lowest region number. An origin can send another group at its next eligible check.

A host keeps its own food and drinking water above the basic thresholds after taking in the group. Its limit is the smaller of its local food-supported and water-supported population, less its current residents. Arrivals consume space, and their carried food mixes into the host’s stores. Existing residents, incoming groups and competing requests share this capacity. Settlement skills and living biomass move with the people in proportion to the share leaving. The land’s productive capacity stays in place.

Each move debits whole residents from the origin and credits exactly that many to the host. It precedes the annual drought death assessment. The regional census distinguishes moves, direct deaths from hunger or thirst, and ordinary changes in population. The ledger records the date, origin, destination, species, number moving and persistent shortage. Births and ordinary deaths are represented by a net population change, so the closing census cannot identify which original individuals are still alive. [Shared migration cases](../vectors/planets/settlement-migration/params.json)

### Civilizations can arrange drinking-water relief

An inhabited land settlement at Level 3 (Agrarian) or higher can ask its civilization for water. The shortage must be present at two successive scheduled checks in different years. During a megadrought there is one check each year, before shortage deaths are counted. Outside a drought the engine uses its existing settlement and ecology checkpoints. Opening a card or dividing a clock advance into smaller steps does not create extra opportunities to request water.

A player-ordered diversion uses its current water agreement before a settlement arranges domestic relief. If the settlement still falls below 40% freshwater access, it can draw from neighboring land settlements of its own civilization that also have at least Agrarian capabilities. Each route carries at most a quarter of its source’s access after player diversions. The donor keeps at least 40% access, and the receiving region takes only enough to reach 40%. Donors with more water to spare are used first. Ties and competing requests are settled in region order, then species order. Several settlements sharing a region draw on one supply. Water received for emergency drinking cannot be passed down a chain of donors.

A civil diversion delivers drinking water directly to households. Each unit credited to the receiving region is deducted from the source’s drinking supply. A player can separately divert surface water to change the moisture available to crops and wild plants. A civilization reassesses the flow as supply changes and stops it when demand is met locally or a partner can no longer supply it. The observation record identifies both settlements, their civilization, the year the shortage was first observed, the year water flowed, and access before and after each transfer. The replay rebuilds these decisions from conditions in the world. [Shared two-donor relief case](../vectors/planets/civil-water/params.json)

### Local drinking-water reserves

An inhabited land region with a settlement at Agrarian or above can keep a shared drinking-water reserve. All settlements in the region draw from that single store. The reserve opens empty. The default capacity is three years of the region’s basic drinking supply. With a basic annual supply of 0.40 access, that capacity is 1.20 access-years. The starting condition `water_reserve_years` accepts zero to ten years. A capacity of zero gives a no-storage control under the same rules. One full year of storage supplies the region’s basic household drinking needs for one year.

In years with water left over after local needs and actual shipments, the reserve captures one quarter of the remaining local surplus, up to its capacity. Imported relief cannot be banked. A settlement draws down its reserve to cover the gap between local water and basic household needs before seeking relief. A partial withdrawal can buy time even when the stock cannot cover the entire gap. Water released from a reserve supplies local households. The water available to crops and for export comes from the existing surface-water system. Re-evaluating a canal split or opening a region card cannot spend or deposit the same water twice.

During a drought, the yearly water and population checks record the opening stock, deposit, withdrawal, and remaining balance. Outside the emergency, bounded recharge follows existing simulation checkpoints and the time elapsed during wet conditions. A long clock advance and a sequence of shorter advances must agree. [Three-region storage comparison](../vectors/planets/water-reserves/params.json)

### Asking a neighboring civilization for drinking water

During a megadrought, an inhabited settlement on land with Agrarian capabilities can ask an adjacent settlement in another civilization for emergency drinking water. The opening world can have no canal. The annual check gives its own civilization the first opportunity to help. A settlement whose persistent shortage clears with domestic relief records the local outcome. If local surface water stays short across two annual observations and household drinking water remains below 0.40 access after domestic deliveries, the settlement asks a neighbor. A canal dispute can run alongside a request to a different neighboring settlement. The two canal endpoints negotiate their existing water rights directly. Each civilization can make one request per region and maintain one outside partner there at a time. Declining domestic relief leaves this diplomatic option available.

The settlement first approaches the eligible foreign neighbor with the most water available to send. Equal offers favor the lowest region number, then species ID and civilization ID. A neighbor reserves its residents’ basic drinking water. Each regional connection can carry up to a quarter of the donor’s opening local supply for that assessment, shared by all agreements using the connection. Imported emergency water provides no export capacity. If the existing partner can no longer send water and another can, the settlement may change partners. A partial delivery is useful when it reduces an unmet need. Each delivery debits the donor and credits the recipient before migration and drought deaths. The agreement supplies household drinking water. The surface water available for crops stays in its basin. A refusal creates no competing rights over a canal. The Journal identifies who asked or helped, the reason for the decision, the water actually delivered, and when the arrangement ended. Replay derives these decisions from the same water ledger and drought checks at every clock step size. [No-canal drought comparison](../vectors/planets/neighbor-water/params.json)

### Standing drinking-water agreements

When the same foreign settlement actually delivers drinking water to the same requester in two separate drought periods, the two settlements establish a standing supply agreement. Multiple deliveries during one continuous drought count once. Quiet years preserve the agreement. Settlements on any planet qualify under the same rule.

During a later drought, an established partner can supply households at the first annual shortage check. When several standing suppliers have water, the requester chooses the largest available shipment, breaking ties by the same region and settlement ordering as for an emergency request. Domestic relief and existing water rights still have priority. The donor reserves its own basic drinking supply, exports only local surplus, and uses the same connection capacity and water ledger as an emergency shipment. Water flows only when the recipient needs it. A donor shortage can suspend the promise, including when the donor alone enters drought. A suspended agreement reopens when its supplier recovers. Reopening can occur without a shipment if the recipient already has enough water. Other eligible neighbors can still offer emergency water during a suspension. Under a voluntary agreement, a missed shipment creates no territorial claim. The agreement ends if a participating civilization loses its eligible settlement in that region or a direct canal replaces the route. Outside a drought, the engine checks these conditions at existing settlement checkpoints.

The Journal connects each decision to both settlements. A delivery reports the amount households received. A suspension records why the supplier retained its water. The annual drought checks determine diplomatic decisions and the replay reconstructs their history from the original interventions. [Three matched drought histories](../vectors/planets/standing-water/params.json)

### Freshwater disputes between civilizations

A cross-border diversion can become disputed during a megadrought. Each annual drought check delivers ordinary food, domestic drinking water and any accepted outside drinking-water shipment before the parties assess the canal. If water is still flowing out of an affected land region whose residents have less than the basic drinking supply (0.40 access), its settlement can ask for water back. Both ends must have active settlements belonging to different civilizations. Where several settlements share an endpoint, the largest represents it. Ties go to the lowest civilization ID, then species ID. The request is the lesser of the current flow and the upstream shortfall. The presence of a neighbor, by itself, creates no claim.

At the next annual decision the parties keep the original diversion if the shortfall has cleared. The parties try proposed sharing against the actual water supply, including outside shipments already arranged that year. If downstream can maintain its basic supply under the proposal and upstream retains at least its current access, upstream reserves up to 0.40 of its local surface water and shares the surplus up to the original diversion's capacity. If downstream also needs the disputed water, conflict disrupts the canal and it carries half its usual flow. Both sides continue drawing on their actual remaining supplies. The engine models the resulting food and drinking-water losses, and households can move to settlements with capacity.

During conflict the parties try the original diversion and the upstream-priority agreement against the same year's supplies. They resume the original terms if both can meet their drinking needs. They can accept upstream priority if both can meet those needs, or if it improves the amount of basic water available to at least one side without reducing it for the other. Otherwise the disruption continues. A new emergency can reopen a claim under the original terms. The end of the drought closes the episode and restores any still-contested route to its original terms. A negotiated surplus-sharing agreement can continue. Loss of a participating settlement closes its claim.

For each canal decision, the Journal identifies any outside settlement approached by either side and the drinking water it actually supplied under the terms in force at the assessment. A refusal contributes zero. When the parties test a different split, they recalculate existing deliveries for the new household deficits and donor surplus. A proposal creates no new shipment or diplomatic request. The decision records the two regions and civilizations, predecision access, the supplies under proposed sharing when evaluated, the amount requested, who can draw water under the resulting agreement, actual delivery, and both sides' access after reallocation. Annual migration and drought mortality take effect before the Journal receipt is published. Deaths count observed food and drinking-water deaths at the two affected settlements. Departures and arrivals are separate gross counts from claim opening, including both ends of a move between participants. The rule does not assign combat casualties. The two native ports take political decisions on scheduled annual drought checks even when the clock advances many years at once.

A regional `set_water_relief` action records permission to receive emergency drinking water from the region's own civilization, enabled by default. Its replay field `percent` accepts 100 (accept) or 0 (decline). It leaves the physical cross-border diversion, food relief, the region's ability to donate, and migration in operation. The paired Modern Earth benchmark in `vectors/planets/freshwater-disputes/params.json` applies this policy to both border settlements.

### Conflict between civilizations

Conflict belongs to two civilizations with settled communities at level 3 or higher. A refusal of aid alone leaves the parties at peace. A dispute can open over a contested freshwater diversion or a harvest on which both communities depend. A harvest claim needs both settlements in the same region, using the same local crop, with inadequate household supplies. One side must have materially better harvest access per unit of community stock and more food in reserve. A transfer from the better-supplied side can settle the claim. These rules apply to surveyed and evolved civilizations.

After three consecutive annual observations of an unresolved claim, the parties can clash. At the sixth observation they reassess. Conditions can recover, a party can lack the provisions needed for a war, or the sides can negotiate. A seeded decision between a truce and war is taken only when both sides can afford a wider conflict. Each party commits food above its emergency ration plus surplus it can actually obtain from a neighboring settlement in its own civilization. The smaller community limits the scale of exposure. Fighting spends household supplies, can draw food from a donor, and reduces actual resident counts. The history attributes deaths from fighting separately from deaths due to food or water shortages.

A resource agreement, the loss of a participating settlement or its capacity to organize, or exhausted provisions can end a war. A withdrawal in a canal war changes the actual diversion. When downstream withdraws, upstream protects its drinking water and sends the available surplus. When upstream withdraws, the original diversion resumes. A continuing drought honors those terms. Recovery and later droughts use the ordinary water rules. A stable ceasefire becomes peace after three years. Receipts identify both parties and locations, the cause, cumulative costs, and any withdrawing or sharing party.

On the fourth year of an ongoing war, if both participating settlements still have at least level 8 capability and the nuclear disaster is available, the conflict gets one seeded 1% escalation draw. A success starts the existing planetwide nuclear disaster, records the automatic cause, and ends the hostilities. The action log records the player's interventions. The regional and planetary consequences of an automatic escalation use the same disaster model as the intervention.

The ordinary library advance reaches the caller's requested age. Interruptible advance stops at the exact year of the next declaration or nuclear escalation. The player uses it for both manual and automatic advances. An outbreak selects a fixed one-year step and pauses playback, including when Keep playing is enabled. Closing the report leaves the clock paused until the player presses Play. Viewing an old declaration, loading a save, or rewinding does not issue a new outbreak alert. Quiet geological time uses the existing clocks. Active, unresolved wars are assessed annually. The shared [conflict fixtures](../vectors/planets/civilization-conflict/params.json) check peace, a local clash, conventional war, and rare escalation against population counts and the clock stops.

### Territorial competition and civic agreements

Civilizations can claim the use of a productive place. A community must show that it actually uses the site through a local harvest, a paid seasonal trip, or a neighboring trade route that delivered goods. When several communities work the same crop, an existing agreement takes precedence while both parties remain active. Otherwise, the two with the strongest joint use are considered. Settlements retain their civic identities and residents throughout a transfer of rights. The population stripes on the globe and the political terms on the region card answer different questions.

The civic council sees public evidence, including current unequal access, a recent shift in harvests, lost services or a disaster. A temporary shift requires fresh observations within 75 years, an actual drop in the first community’s harvest and a gain by the other. Trust, remembered grievances, food reserves and existing obligations influence what each side does. Civilizations vary in outlook. A stable seeded difference among councils is combined with current conditions, and their reading of a neighbor’s position can be mistaken. A council can pursue a claim only if the local economy can support it. Successful political strategies retain supplies and rights. A species receives no inherent political advantages from its biological category.

A charter permits a community with a surplus to send actual food from its pantry. After repeated deliveries and adequate local institutions, the partners can administer the district jointly. They then pool more food during shortages while protecting their own emergency supply. A third civilization can spend food to guarantee local access for a generation. It can help settle an ongoing war. Diplomatic success changes the settlements’ available food and the terms that appear in the Journal.

An exclusive right lets its holder draw from local surplus after paying for administration. The cost rises with the number of districts the holder already administers. If it cannot pay, it loses control. Residents who have paid two substantial levies can petition once per tenure for shared authority, even when both parties have ample food. The incumbent can grant the petition voluntarily, accept an independent guarantee, or defend its claim. A costly recent conflict can also affect how another community reads that civilization’s condition. Changes of authority and the disappearance of one of the communities end or revise access to the district. A pair that returns to a formerly worked site can sign another agreement. Historical totals count these episodes separately. Routine agreements are available in the Journal. Both native implementations reconstruct the same rights, receipts and population counts from the opening world and its actions. [Shared political agreement and census checks](../vectors/planets/territorial-politics/params.json)

After a takeover that can pay its first administrative cost, review the
exclusive right 10, 20 and 30 years later. Use the usual household food
projection, surviving parties, real transfers, costs and petition rules.
Only the original title gets these extra reviews. Stop after a hearing or a
loss of control. A review coinciding with an ordinary decision can collect
only once. Run reviews in region order after ongoing conflicts. A challenge
can start a new conflict on the ordinary yearly clock. Fast advance must
stop on the declaration itself. The agenda creates no extra food or aid.

Do not carry an agreement or exclusive title through a break in either
party's administration. On the next review, end the old right first.
Communities that still qualify may establish a new agreement through the
ordinary process.

## Volcanic carbon and wet rock

Geological activity sets volcanic CO₂ supply. Each million-year update, 80% of that supply enters the atmosphere and 20% accumulates underground until the next scheduled eruption releases it. The reserve starts empty at formation or survey. An eruption adds warming only through its released atmospheric CO₂. The heat and insulating blanket inherited at formation continue to fade with age. A separate vent nutrient pulse can feed microbes. Liquid surface water allows rock to remove atmospheric CO₂. Warmer wet rock reacts faster. Rain on exposed rock depends on how much ocean can evaporate, and the ocean floor removes carbon more slowly. A frozen or dry surface limits removal, so active volcanoes can build up CO₂ during a cold interval. The same constants apply across planet types. The formation climate estimates areas from latitude bands and surface-water inventory. Surveyed worlds use their regional water and temperature measurements.

A survey may also provide its opening atmospheric CO₂ in ppm (1 to 1,000,000). The carbon reservoir starts at the measured concentration. Its opening temperature already includes the greenhouse effect of that atmosphere, so only subsequent changes in concentration add or remove heat. A survey without a measurement uses the reference of 280 ppm. Modern Earth starts at 424.68 ppm, the preliminary August 2026 global marine surface mean published November 19, 2026. [NOAA atmospheric CO₂ observations](https://gml.noaa.gov/ccgg/trends/global.html)

## Long-distance plant dispersal

After local movement and feeding by all land animals and settlements, before committing
plant populations, allow occasional transport of viable seeds or spores by air.
This supplements neighbor dispersal. It never creates a new species or changes the
requirements to evolve the first plant from algae.

* Visit established, suitable land sources in region order. Offer 4% of remaining
  positive plant production for this update, capped at one founder and at the
  amount of stock above a one-founder reserve. Skip offers below the viable minimum.
* Use a separate PCG32 stream (evolution seed, sequence 483). For each such offer,
  draw once. Below 1/16, draw a single destination as `floor(uniform × region count)`.
  It must be a suitable, empty land region beyond the source and its direct neighbors.
  Failed proposals get no second choice and transfer no stock.
* Let `y` be the sine of latitude at the center of a row on the equal-area grid,
  `(2 × row + 1) / rows − 1`, and `r = sqrt(1 − y²)`. Compute the squared
  unit-sphere chord as `max(0, 2 − 2 × (y₁ × y₂ + r₁ × r₂ × cos(2π × |column₁ − column₂| / sectors)))`.
  Use deterministic cosine. The arriving mass is the offer divided by
  `1 + 4 × squared chord`. Reject arrivals below the ordinary viable minimum.
* Debit the whole accepted offer from the source stock, production and local growth
  (floor growth at zero). Only the surviving mass reaches the destination.
  Arrival gives no local growth credit. Ordinary establishment still requires
  reproduction, and a new patch cannot be a source in this update.
  Airborne arrivals count as outside donors when observing a land bridge.
  The rates are game parameters shared across all habitats and grid sizes.

## Sheltered prey

## Regional food and freight budgets

Newly sheltered grazers enter the edible cohort at the next ecology update. Maintain separate stocks for them and for mature prey, so earlier hunters can empty the edible cohort exactly. When multiple tool users draw from the same patch, debit the lesser of total requested food and the donor stock once, before apportioning that catch. A later team can hunt only if edible stock remains.

A food press sizes a batch against available energy, material and labor, then debits at most the measured inventory for each. A trade uses both outgoing and returning cargo capacity. If converting mass to each endpoint's local units rounds a fully booked shipment a few binary64 steps short, the unreserved freight is exhausted and the prior reservation remains available. A rounding remnant cannot fund another delivery. [Shared food and freight case](../vectors/planets/mature-sheltered-prey/params.json)

On the shorter workshop clock a working mill with fewer than one ration in reserve can also order a press. After regular work and trade, cap its order at the food missing from that ration and the accessible share of the local stocks. Apply the usual material, labor and energy costs. A paid batch is usable just once, at the next local harvest before the next ecological update. Recheck the actual shortfall and available food then. On land the press draws on standing plants and reachable shoreline grazers. On water it can reach only mature sheltered prey. Leave a founder patch, debit the source and credit the food yield to reserves. A lapse in farming cancels outstanding local batches.

## Counting animal populations

Every region keeps a whole-number headcount for each of its animal species (invertebrates, fish, amphibians, reptiles, birds, and mammals). Microbial groups, algae, fungi, and plants are measured by biomass and species richness. One census tracks residents whether or not they live in settlements. Once a species demonstrates tools in a settlement (technology level 1 or above), its living members across the planet count as intelligent. The species retains that status through a loss of technology. A separately evolved replacement receives a new identity. An opening survey may record a species as intelligent.

The ecological food web supplies carrying capacity. Its local stocks already reflect feeding, reproduction, predation, habitat loss, and dispersal. For a generated animal of relative body size `s`, local capacity in individuals is `stock × 10¹² / s³`. At equal stock, doubling body length therefore supports one-eighth as many animals. The coefficient is an explicit game-scale assumption. In particular, very small intelligent animals can have much larger modeled headcounts than mammals. A survey with regional counts initializes those exact counts and sets its local conversion scale from the stock supporting them. A survey supplying only a global count distributes that integer by local stock using largest remainders, breaking ties by region index.

For animals outside an established settlement, after the ecological update let `N` be the previous regional count, `K` the new regional capacity, and `r = exp(−elapsed_years / (4 × generation_years))`. The next count is the nearest integer to `N / (r + (N/K) × (1−r))`, with half-integers rounded up. Regions with no living stock have zero residents. A founding stock brings initial inhabitants to a newly occupied region. In the six animal groups listed above, generation lengths are respectively 1, 4, 3, 9, 4, and 12 years; an intelligent population uses 25 years. The million-year ecological interval spans many generations. During a sudden impact, the surviving fraction of local living stock immediately scales the local count; an impact cannot create residents. Terrestrial populations travel with their ground during plate motion.

World totals sum the same integer residents shown in individual regions. A settlement's inhabitants are the residents of its species in that region. The town and the world never both contribute the same residents to a total. Census updates consume no random draws and apply no additional ecological or industrial costs. [Generated Earth census and impact case](../vectors/planets/population-census/params.json)

A surveyed settlement has one governing civilization and may count residents of several civilizations. Regional civic counts add up to the settlement headcount. World civilization totals sum residents by affiliation, while equipment, production, and relief responsibilities belong to the governing settlement. When the headcount changes, apportion the changed total in proportion to the existing counts using largest remainders, with ties broken by civilization ID. People who migrate carry their affiliation to their destination. A survey without affiliation counts starts with all residents belonging to the local government. [Modern Earth settlement affiliations](../docs/planet-integration/earth-societies.md)

### Food and residents between ecology updates

Each inhabited settlement keeps a household food reserve, expressed as a fraction of a full pantry. Starting fill is the settlement's subsistence reserve divided by its supporting stock, capped at one (zero if stock is absent). Industrial inventories represent supplies available for buying, selling, and production. A food gift replenishes household reserves. The world, region, and settlement views all use the same residents.

For an occupied settlement, take the ecological carrying capacity `K` of its resident species in that cell. Define `h` as its managed harvest plus cooperative catch divided by 30% of local stock (zero when stock is zero). Define `s` as local light times incident stellar flux, the latitude band’s exposed fraction, and atmospheric transmission under active impacts or haze. Clamp both factors to the range 0–1. Let `w` be the fraction of cardinal neighbors with positive water depth. Let `b` be 1 when the species’ habitat matches the site (wet or dry), and 0.25 otherwise. Its pantry tends toward `T = b × (0.20 + 0.40h + 0.25s + 0.15w)`. Lower coastal water access and flooding can therefore affect neighboring communities differently.

#### Settlement demography and farm area (models 47–49)

This is a game-scale calibration. Counts include the same resident species once, regardless of its civic affiliations. A survey still opens with its observed counts. There are no world, species-group or seed exceptions. A settlement may exceed its foraging base by sustaining a productive farm. Use the larger of the ecological estimate and the managed estimate so a surveyed population is never added to its own food supply.

For a settlement with two productive harvests, farming or better, trained workers and a matching habitat, take the positive harvest beyond subsistence, `q = max(0, managed harvest − 0.15 × stock)`. Let `Q` be the sum of these surpluses for all qualifying settlements in the cell. Aquatic farms retain the share `q / max(0.10 × founder stock, Q)`.

On land, estimate the productive fraction of the cell as `moisture × warmth × exposed fraction × plant cover`. Use the land food web's moisture (including rain, elevation, coastal water and diversions), warmth (available sunlight) and the current exposed fraction of the latitude band. Plant cover is `min(1, (local plant stock + this farm's live crop nursery) / founder stock)`. A livestock nursery contributes no plant stock. Missing land ecology contributes no additional capacity. The settlement's share of the cell is `productive fraction × q / (Q + 0.10 × founder stock)`. Combined surplus equal to a tenth of a founder stock works half the suitable land. Nine times that surplus works 90%. Settlements share this area in proportion to their surplus, with no change to the density supported by a cultivated square kilometer. The estimate consumes no additional biomass. A dated survey initializes the same land moisture and sunlight inputs at its opening date without running a growth or feeding step. A shore needs a productive marine neighbor for the coastal moisture supplement. Until those marine rates are measured, rainfall still contributes.

Compute cell area in square kilometers with the same radius as craters, `4π(6371 × mass_in_Earth_units^(1/3))² / region_count`. Multiply area by share, the service factor `2.5 / (1 + body_size²/1.5)`, and the density below. This assumes civic space, tools and housing impose costs even on very small residents. Farm density rises with local public works, from one quarter at zero to full at 0.1. Powered densities require a local power draw, otherwise use at most the Scientific density. Emergency migration uses this same productive capacity to assess vacant places. The underlying biomass, inherited body size and physical resources do not multiply when density rises.

| Operating level | Births | Deaths | Residents per farmed km² |
|---|---:|---:|---:|
| 0–1 | 38 | 37 | 0 |
| 2 | 40 | 38 | 0 |
| 3 | 43 | 37 | 12 |
| 4 | 39 | 34 | 28 |
| 5 | 38 | 32 | 60 |
| 6 | 34 | 21 | 140 |
| 7 | 32 | 10 | 320 |
| 8 | 21 | 8 | 420 |
| 9–10 | 13 | 7 | 450 |

Rates are annual per thousand before local crowding. Pantry fill after t years is `T + (F₀−T) exp(−t/5)`. Use its mean over the interval, `F = T + (F₀−T) (1−exp(−t/5)) × 5/t`, to project the population toward `K = capacity × (0.50 + 0.85 F)`. This approximates the changing food constraint without annual iteration. At census time show the rates and support estimate with the current pantry. For residents N and baseline annual net rate r, subtract 60% of `r × min(1, N/K)` from births and add 40% to deaths. Below capacity this integrates to `N₀ / (m + (N₀/K)(1−m))` with `m = exp(−r t)`. Above capacity add mortality of `0.02 × (1−K/N)` and use `K + (N₀−K) exp(−0.02 t)`. Deaths from acute disasters and counts moved between settlements are booked separately. Keep fractional growth between updates for small towns, round half up, and discard the residual after an external headcount change. Split at dated terminations of farming or service. A display refresh does not change the interval.

Evaluate from the most recent ecology update, workshop payment, food delivery, climate adjustment, or immediate or annual disaster effect. Reads and clock increments never restart the interval. Continuing settlements carry their existing residents into the next ecology update, where new stock determines future capacity. Colonization and extinction still use the ecological census. During a disaster a local loss of food stores reduces household reserves by the same fraction as subsistence reserves. When an atmospheric winter still leaves an unpaid ration after reserve and nursery withdrawals, the settlement can consume its household food to cover that gap. A populated opening, a successful player action, or a scheduled sunlight restoration records the world census and schedules observations 1, 10, 100, and 1,000 years later. A new action replaces outstanding scheduled observations. The latest census between these dates is visible while the player advances. This requires work per settlement and ecological or hazard boundary, independent of how many uneventful years are skipped. [Shared Modern Earth food and population measurements](../vectors/planets/settlement-livelihood/params.json)

## Clock and interventions

### Civilizations between ecology updates

Model 32 schedules workshop and market activity at whole planet years between ordinary
ecology updates. The clock advances to the earliest due year even when the caller skips
over it. Viewing, saving, or changing playback speed does not grant an extra turn.
An opening survey is an observation. The first regular harvest supplies the first
opportunity for additional work.

Each civilization keeps its own workshop date, independent of the ecological
harvest and of other civilizations of the same species. A new local peak
from practiced tool use onward, school achievement or terminal milestone opens work.
An active town from Urban onward that has yet to operate a scientific workshop
can also reopen work from fresh income without breaking a previous record.
Use the shortest preparation time among eligible sites in that civilization.
Civilizations due together work in one pass in settlement order. Only
participating workshops can exchange goods or operate links on that date.
Other settlements retain their installations and levels.
A practiced terrestrial tool user with trained helpers can organize a foraging
party after 1,000 years, or after 100 once organized. Repeat the normal
team harvest on standing plants above a founder patch. Deduct the catch,
pay the workers and store any net return after setting aside seed. Two profitable
cooperative meals are still necessary. A planted field can earn its own
harvest on the next shift. Field growth never pays for the founding meal.
Starting at Agrarian the base years are 1,000, 500, 250, 50, 25, 5 and 1 at Digital
or beyond. Below Digital multiply by `2 − min(1, labor)` and round to the nearest
year with halves up. Labor is the fraction of a full workforce paid last round.
The delay gives a chance to do work. All existing tests for technologies still apply.

Each participating farm needs residents, stock, a managed harvest and paid labor.
It can spend food set aside for payroll, then household food above 60% of
stock, then stored food above 12% of upkeep. Ignore a combined surplus at or below 10⁻¹² times upkeep to prevent
rounding differences from scheduling work. The payment covers the preceding labor and freight budget proportionally.
Deduct it once and restart the food projection at that year. The ordinary workshop,
trade, teaching, maintenance and power rules run in the same order, using the last
production round for outstanding orders and lessons. The general ecology, press order, seasonal husbandry and foraging mentor
passes still run only at harvest. Local work below can change plant and
outpost stocks in between. Before payroll, trained residents can tend an existing nursery on
a working shift. Land and water use their local plants and algae respectively.
An established crop intercepts fresh sunlight on its own planted area. Use
at most 0.8 times the lesser of nursery and resident stock times local
sunlight. The planted share is limited by water (land moisture amplified
by cultivation, or shallow algal productivity), with any shortfall drawing
on at most 15% of wild stock above a founder patch. Seasonal field output
never increases the wild stock. Charge upkeep, field labor and teaching. Crop inputs feed directly, grazer pens convert 40%.
Replant a fraction before storing the harvest. Existing workshops can pay only
out of the remaining stores. Second farms still require two real harvests, a locally used tool, trained helpers
and enough food. A new village must also prove its own teamwork. Count a
joint field shift only if the trained share is at least 0.2%, the workers
use local tools, and the meal pays for labor and tuition. After two such
shifts record cooperation. Farming requires another productive shift. A
failed growing season removes the previous harvest from projected income.

### Established fields at an ecology update (models 46 and 50)

A proven land crop can grow from its own seed, even after wild vegetation
disappears. Require a previous Agrarian harvest, a viable nursery, two
successful tool uses and team trials, the trained quorum, dry ground,
moisture, relief, light and exposure. First domestication still relies on
wild forage. A working livestock farm needs established plants. Aquatic
enclosures retain their existing food web. An absent wild population
contributes no supplement. An empty patch still has its sunlight budget.

Use the same field capacity, moisture response and wild supplement as
a workshop shift. At an ecology update share one finite regional allowance
across the wild plants and all established farms. Deduct gross wild growth
first. Each working field draws at most its water-limited cultivated output
from what remains, in the existing feeding order. Any supplement removes
at most 15% of standing wild plants above one founder patch, limited by
the gap between capacity and cultivated feed. Only the supplement comes
out of the wild stock. Feed supplies plant nurseries directly and land
grazer pens at 40% yield. Charge nursery upkeep once. Harvest 48% of
positive growth or the excess above one resident stock, whichever is
greater. Charge tending, food, training and payroll through the ordinary
ecology accounts. Do not repeat the workshop payment. Cultivated food can
pay unmet needs, support stores and finance labor. Surplus from a working
field beyond these needs expires as in a short shift. Only the remaining
surplus backed by other local food can fund additional breeding stock.
Recalculate farm status and terminal service from the resulting balances.

### Farm missions between harvests

Inherited swimmers retain their aquatic habitat for household provisioning. Between field seasons each productive farm can equip one party per shift to
aid an adjacent population of its species. Skip neighbors that already have seed or a farm. Only occupied, climatically suitable
land with real forage and positive founder returns can host a trial. Deliver
seed and rations from the home farm. Its instructors return home. Recruits
come from existing local residents. Small patches must grow on food gathered
in the new region and pass normal establishment before hosting a town.
Cap new biomass by local suitability times resident stock, and by 5% of
plant stock converted to food. Debit upkeep and development costs too.
Record biomass after these meals as the baseline for subsequent losses.
Record genuine growth and preserve headcounts through settlement formation.

#### Geographic expansion between harvests (model 44)

After each ordinary ecology update with established plants and either a
productive seed source (at least 25 viable units of growth) or established
terrestrial animals, check at 500-year intervals through 3,000 years, then
at offsets 5,000, 10,000, 25,000 and 50,000 years. Dates are relative to production, independent of
the observer. Run workshops first on ties. Project local food and disturbances,
skipping active emergencies. End the sequence when a review moves nothing.
A single check suffices for a stable range, with no year-by-year loop.

Each ecology harvest clears the prior list of tended patches and records
regional plant production limits and net growth rates (gross growth less
upkeep). Before seed movement on each range date, let a previously tended
patch recover toward its pre-meal stock. Require living, established,
suitable plants on dry land outside disaster recovery. Limit regrowth to
the missing stock, the region’s production budget and the surviving plants
times the positive net growth rate, whichever is smallest. Grow once per
patch even if several groups share it. This contributes no new seed crop
or establishment credit. An isolated arrival still pays for its own food.

Then established land plants can send a single seed cohort to the moistest
empty suitable neighbor. Use existing neighbor order for ties and ascending
source regions. Spend up to 4% of unspent new production, capped at one
founder unit while protecting one unit. Retain 98% in transit and require a
viable arrival. Newly arrived seeds have to grow before they disperse again.

Visit each terrestrial animal in body slot order. Require a single identifiable
resident population so a shared survey stock cannot donate another species’
individuals. First let groups of at least two residents on suitable dry land
outside settlements raise young if they have yet to establish. Use the existing
plant intake rate for this body and habitat. Deduct upkeep and development costs.
Approximate generations of positive net growth over a 500-year interval with
96 feeding rounds, capped at two founder units of new biomass. Pay for growth
and one maintenance ration from at most 10% of established plant stock at
40% yield. Protect a founder unit. Count whole offspring at the local biomass
scale. Apply the ordinary two-unit stock and one-unit local growth test.

When a neighboring settlement of the same species is actively growing
crops, new foragers can learn to tend local plants. Require Agrarian or
higher with trained helpers, a living crop nursery and a positive managed
harvest. Use the normal exposed plant share of 22% in place of 10%.
The intake, upkeep and seed protection rules still apply. Only after
producing offspring, remember the largest pre-meal plant stock on this
patch as its recovery limit. The lesson conveys no food, town or tech level.

Then consider established sources in ascending region order. Residents
of active farms use their organized expeditions below. Other residents can
migrate whether or not they use tools. Favor the adjacent vacant dry region
with the highest positive founder food balance divided by one plus the uphill
climb in km. Require positive suitability, established plants above one
founder unit, and no existing settlement for that body at the destination.
If none qualify, mobile bodies (movement rate at least 0.20) can fly across
a gap. Tool users can cross one intervening dry region or a shelf no deeper
than 200 m. Continue straight along a row or column, wrapping longitude.

Send the whole part of the source headcount times its movement rate, halved
for ordinary animals, capped at 16%, divided by distance. Require at least
two travelers and viable biomass while leaving a founder unit. Pay upkeep
per edge from exposed forage at the destination with the standard 40% yield,
protecting a founder unit. Transfer real individuals, biomass and density.
Keep the source's trained staff and apprentices proportional to its remaining
population. The group earns no government, farming, or industrial capability
on arrival. Only subsequent local feeding and reproduction can establish it.

Finally allow existing farms to launch provisioned expeditions even while
their workshops are between appointments. The same costs, reserves, cooldown
and local establishment tests apply throughout. The shared route rule below
also applies to ordinary workshop rounds. No random draws are added.
The [civilization clock case](../vectors/planets/civilization-clock/params.json)
also records occupied land regions and each active settlement’s region,
government and operating level, including dates without active workshops.

#### Migration to new territory (models 43–44)

After local production and trade, visit only the settlements due when this round
began, in settlement order. Give the existing neighbor farm mission priority.
Otherwise an established, working farm with a harvest, instructors, nursery,
at least 55% household food and over two founder stocks can send one party.
Require 100 years between successful departures from a given settlement.
A party takes up to 8% of the residents, rounded down, leaving at least
two founder stocks behind. It needs at least two residents, 5% of a founder
stock in living biomass and more than the minimum viable stock in seed.

Consider patches without a settlement for this population in neighbor order.
On land, existing populations use the neighbor teaching mission. From model
53 a swimming party may also join residents of the same species. Require living
residents and biomass that belongs entirely to that species, or a vacant
patch. Never displace a settlement or absorb a different species sharing
the food-web population. Record the local headcount separately from the
travelers. Keep prior local growth and combine carrying capacities by
biomass. Founding itself cannot make an unestablished group established.
Existing wild residents bring no household stores. Require light,
relief and the same medium as the sponsor. A land destination needs established
plants above one founder stock and positive returns for a founder. Rank by
plant stock times local suitability. A swimmer normally needs established algae above
one founder stock, established grazers and more than two founder stocks of
exposed prey. Rank by exposed prey times net local hunting return. Use only
positive scores, keeping the first tie. If no adjacent target qualifies, a land farming community
with trade food may search straight across intervening land or sea. Search
up to two edges at levels 3–4, three at 5–6, four at 7–8 and six at 9–10.
Below Classical, a crossing can span only one shallow water region (at most
0.20 km deep). In each direction stop at the first qualifying target and
rank its food score divided by travel distance. Longer trips cost more.
From model 53, swimming farmers with trade food can use the same distance
limits, including turns around headlands. Search connected water by shortest
path in neighbor order, never across land. Before Classical, stay on the
shelf. Afterward deep water can be crossed, but new swimming settlements
require accessible bottom (depth below 0.20 km) to demonstrate stone tools.
Search the nearest affordable ring first, taking its best eligible site by
the same local food score. Ignore longer routes once a ring succeeds.

A marginal shelf can use a one-time shipment of feed for its enclosed
grazers. It must have established algae growing faster than upkeep and
pass the normal prey and hunting tests. If local algae are at or below
one founder stock, pack the deficit plus one minimum viable stock, allowing
20% loss in transit. Carry at most a quarter of the party's mass divided
by route length. Leave one founder stock at home. Deduct the load from
standing algae, local growth and any corresponding shore surplus.

Use this feed only in the first two workshop rounds after arrival. At each
round feed at most 0.72 times the nursery mass, at the ordinary grazer yield
and upkeep. Discard unspent cargo after two rounds or at the next ecology
update. Imported feed can maintain breeding stock but earns no managed
harvest, local births, food reserve, training or technology. The farm
still needs two locally productive harvests.

Pay half a maintenance ration for the party per edge. Protect the home reserve
of 12% of upkeep. Send the lesser of 10% of the nursery and half the party's
biomass. Deliver 85% of seed and 80% of a single leg's provisions.

Transfer actual heads and their biomass, household provisions, instructors,
apprentices and civic membership. Keep the source density and carry it to
the empty destination. Mark a voluntary move with both shortage flags clear.
The sponsoring civilization initially retains the outpost. See [regional independence](planets-regional.md) for the first local harvest. Neither its industry nor
its technology level transfers. Arrival counts as presence, with no added local growth. A party can work starting on a later scheduled round. Require the
same growth and establishment tests as other populations. For swimming
colonists use exposed grazers in place of plants, including the local
hunting limit and upkeep. An experienced instructor must demonstrate a
profitable local wedge catch and the new community must pay for its own
cooperative meals before it can run a nursery. Failed parties remain subject
to the ordinary food web and losses. No extra random draws or calendar
appointments are made for expeditions.

A town with paid farm labor and a managed harvest can plan a follow-up
even after spending its last surplus on the current shift. This applies
from Agrarian until the site first operates Digital, when service scheduling
takes over. Use the same preparation time. Recheck the actual surplus after
projecting household needs to that date. Tend fields before payroll. Only fund workshop activity if food is available. Every site still pays from its own stores. Planning supplies no food.

A civilization stops scheduling short rounds when unable to pay at the appointment, after 40 consecutive
rounds without a new local peak, first school achievement or first terminal milestone,
or after 96 rounds in the interval. For active or recently interrupted annual
network service, allow up to sixteen rounds without a milestone.
A district can commission a rack directly from an adjacent working mill,
even without an earlier exchange of food for ore. This is a separate physical
order, with the same limits on ore, crew, freight, power and training. Do not
credit it as a trade in the accounting records.
Extending a repair opportunity never resets either counter. Active disasters,
impact darkness, grid recovery and conflict have priority over workshop rounds.
Regular ecology production resumes at its usual boundary. No new random stream is used.
The food web reports each working two-way connection once, lower region first, in
settlement order. This is the same exchange required for the world link count.
[Shared workshop and network history](../vectors/planets/civilization-clock/params.json)

After trade, an instructor still needing a second specimen can instead
organize a round trip to a neighboring exposure in the same medium.
Use that patch's relief divided by relief plus 0.25 for grade. The first
contrast passing the ordinary compliance threshold costs four freight
legs including search and return, paid by the school. No remote assay
comes with this sample. The school performs its own test and teaches
the same joint. After two confirmed instrument predictions a workshop
can prospect for its own conductor feedstock without trading first.
Transport, work, finite native ore and furnace constraints still apply.

### Granary accounts and early towns

An Agrarian settlement can organize a local storehouse before another
settlement is close enough to trade. Only productive farms with tools, a
trained helper and an apprentice can operate it. A full farm team may have
stopped recruiting. Let experienced farm helpers take turns learning a
workshop specialty. Assign the greater of current apprentices and one tenth
of trained helpers as potential pupils from the same workforce. Training
still uses paid work, materials and instructors. This assignment changes
neither the number of helpers nor the farm’s roster. Use the same pool of
potential pupils for commissioning district equipment and for paid operator
instruction. The existing technician, instructor and material limits apply.

Give freight and workers priority for existing routes, mills and terminals.
Skip a new deposit if the last shift delivered trade goods and successors
can read supplier tallies, mill capacity exceeds 0.0001 or the site has a
district terminal. Otherwise, at the end of production, before trade, set
aside the smaller of a quarter of the available freight and half the current
food cargo. The lot must be at least 0.0005 maintenance
rations per resident. With functioning tools, manipulation and learning,
the carriers and clerks spend `0.5 × lot + 0.003 / learning` in labor,
a quarter of this labor in meals and 0.1 times the lot in material. Both
the apprentice share and the trained helper share excluding apprentices
must reach 0.001 of the population. All costs and the lot come from
uncommitted inventory. Deduct the lot and its freight immediately. Record
the absolute amount of food stored. Charge the full cost of teaching a
successor for each new lot. A clerk learns to read the local payroll. Learning
to read another settlement’s marks still requires a lesson in trade.

At the next short workshop 80% of this food survives. A successor draws it
first for payroll, before household and farm stores. Unused food expires.
While an Agrarian market is still training staff, budget at most the larger
of 0.04 maintenance rations and a quarter of the available surplus per shift,
subject to the existing payroll ceiling. The first delivery trains clerks.
Two consecutive cohorts must each use a predecessor’s account to pay real
workers and stock the next lot. A missed class, idle shop or new harvest
breaks the sequence. No shipment to a neighbor is credited for local work.

Either an operating granary or a recorded trade demonstrates the accounting
needed for Urban. Both support the same public works. A town can maintain
existing Classical public works and finance experiments locally even after
its accounting practice lapses. Barter can occur without writing. Crediting a recorded trade
requires both partners to read inherited records and sign for physical cargo.
Using an earlier supplier tally to fill a shortage with a larger shipment
still demonstrates a working accounting system. A local ledger cannot
supply the imported sample or exchange messages with itself.

### Comparing delivery records

A clerk who paid workers from an operating granary can try adapting the
payroll marks to an external shipment, even for a first or steady supplier.
Without that experience, require a previous trade and a change above 10% as
before. When notation is missing, reserve at least 0.003 labor, spend 0.002
on the attempt and take one draw from the existing local recordkeeping stream.
For incoming quantity q per resident the chance is `q / (0.01 + q)` with
granary experience. Otherwise use `variation × q / (0.02 + q)`. Failure
leaves the shipment unrecorded. A mark costs 0.001 and a lesson for the next
cohort costs 0.003 once per shift.

When neither partner has proved its accounting through a previous check or
a shortage order, the two crews can compare receipts. Before overwriting the
old marks, look up the same partners and the same direction of exchange.
Both old receipts must be from the same earlier year, no later than the
respective training dates. Each incoming load, old and current, must reach
0.003 per resident at its destination, the scale of one lesson. After both
sign the new shipment and teach successors, charge each another 0.001 labor
to reconcile the books. If either cannot pay, charge neither for this check.
Success establishes the practice on both sides without recording a shortage.
As before, a lapse in teaching loses the practice. No shipment is counted
twice.

[Shared training and trade checks](../vectors/planets/trade-ledgers/params.json)

### Scientific education and cumulative knowledge

From model 38, towns that already have 0.012 public works at the start of
a shift can invest in research without a foreign supplier or active accounts.
They must still maintain those works after wear. Construct the same instruments
with local resources. With working tools, positive learning and manipulation,
a powered instrument of at least 0.004 capacity and enough resources, spend
4% of remaining workshop labor on a test, plus a quarter of that work in
meals and 0.0001 material. Reserve export cargo as usual. Record actual
research labor each round. An unpaid test gives no reading or credit.
A first reading calibrates the instrument. Two subsequent predictions under
alternating loads must each be accurate to 10% to earn Scientific. Paid
experiments with working public works sustain this level even in isolation.
Trade and instruction are still useful for subsequent industrial work.

A workshop with two accurate instrument predictions can train researchers locally. A researcher shift requires the existing share
`0.0015 × (1 + fixed rig share) / learning`. First use the community's field-trained
investigators. For any shortfall, an experienced instrument operator demonstrates
a verified load test to an apprentice. Helpers include apprentices, so at most
`min(apprentices, helpers − apprentices)` pairs can meet. Both tools and a positive
ability to learn and manipulate them are necessary. Instruction uses the workshop
ledger. For a class of size s (a fraction of local stock), charge `s / learning`
labor, the usual quarter of that labor in meals, and `0.1 × s` material. Never spend
exports. A fully staffed laboratory needs no supplemental class.

A class must make a second accurate prediction under a different load on the next
paid production round at a later date. Limit graduation to the smaller of the
earlier and current classes in absolute stock. Today's learners can teach the
next cohort through this same demonstration. A skipped or unpaid lesson breaks
the chain. Closing the shop clears live instruction. Field-trained investigators
and graduates can staff an inquiry together, but the inquiry still costs its
usual labor and material. Records and measured corrections can outlast their
authors. Using them still requires working instruments, instruction, traded
samples and a successful fit. Industry still requires an operating machine.

The first local graduating class and the first accepted joint made from local
and imported measurements each count as evidence of progress on their actual
date. They can restart a short sequence or reset its quiet count, once per
achievement at a site. They share the civilization's 96-round limit.
There is no technology award for school attendance or elapsed time.

### Active settlement history

The first recorded date belongs to the affiliation. Track a separate interval
from the first settlement operating at Level 1 or higher since the last loss of
all such settlements. Compare the final level each year. When the last
operating settlement closes and another starts in the same year, the
interval continues regardless of which settlement reports first.
An outage alone does not end that interval. A return to
practice after complete loss begins a new interval without erasing history.
Only count inhabited settlements in the displayed current world level. An
opening survey establishes a lower bound on duration. Neither elapsed time
nor a shared name proves uninterrupted Digital service.

Track **urban periods** separately. A civilization starts an urban period the
first year at least one of its inhabited settlements operates at Urban (Level 4)
or above. It ends the first year every settlement is below Urban. Farms may
survive that loss, so a single administration can span several urban periods.
An urban period can include a change of capital, technology or power supply.
Use the same year-end maximum and opening survey rules as for administrations.

Record the number of urban periods started, the current start and peak, and
the end and peak of the last completed period. An inactive period has no
start and a zero peak. Before the first loss, the previous end is absent and
its peak is zero. A colony that becomes independent starts its own record.
This history only describes the cities. It changes no appointments, technology,
affiliations or diplomatic agreements.
[Shared urban period checks](../vectors/planets/administrations/params.json)

### Civil administration and succession

After farming lapses, surviving equipment needs a new operating crew.
An incoming crew with tools, learning and manipulation must pay for a
commissioning shift (0.003 labor per unit of population divided by learning,
the usual meals, and 0.0003 material) before using established public works
again. Former terminal students and technicians disperse. Reusing a regional
terminal requires operators trained by a working supplier again.


Keep the founding affiliation and the history of tool use separate from
its **administrations**. One administration lasts as long as at least one
of its settlements operates at Agrarian (Level 3) or above. The first
such year starts administration 1. A change of capital, lost network or
technology setback leaves it in place if any settlement still qualifies.
The first year below Agrarian ends it. A later return starts the next
number under the same affiliation. Residents, species, civic minorities
and long-term technology records keep their identities through succession.

Evaluate the highest operating level of the affiliation after all changes
in a planet year. A town losing the last farm as another opens that year
keeps the same administration, regardless of processing order. A capability
that appears and disappears in that year can raise the historical peak but
does not establish a lasting administration. An opening survey establishes
a preexisting administration at the surveyed level before any player action.
Between changes the most recent level persists. Reading a partial year
projects the result so far without committing that year.

For each affiliation, keep the count of administrations started, the current
start year and highest year-end level, and the most recent completed
administration's end year and peak. Inactive administrations have no current
start year and a zero current peak. Before the first loss the previous end
year is absent and the previous peak is zero. Retain the count and last
completed administration even if every settlement disappears.
[Shared succession checks](../vectors/planets/administrations/params.json)

### Renewal of organized farming (model 41)

A paid or surveyed harvest demonstrates how many organizers can pass on
their skills. Between demonstrations the practicing share of the workforce
shrinks as some older workers retire without a replacement. Each generation
of 25 years retains 95% of its organizers plus up to three percentage points
for instruction supported by stored food and a managed harvest. Use
`support = min(1, reserve / (0.10 × stock), harvest / (0.05 × stock))`.
Use a current productive farm's trained share, limited to 23%, and the same
0.2% quorum needed to work as a team. From a demonstrated share H the first
year below quorum is the work year plus
`1 + floor(25 × log(max(1, H / 0.002)) / -log(0.95 + 0.03 × support))`.
Use deterministic logarithms. A short shift that produces no crop or pays
no labor cannot extend this date. A functioning staffed terminal proves
active replacement training through the last paid packet. Do not disband
an operating network based on an older farm report.

Settle missed staffing and service dates in chronological order, terminal
loss first on ties. If a community loses its farm managers, its public
workshops close, active accounts and training lapse, and production falls
back to team subsistence (tools alone if there is no team). Keep its people,
private seed, food, historical peak and physical remains. Future workshops
must earn their own pay and demonstrate their capabilities again. Existing
loss of unsupported knowledge applies. Opening surveys use the same
evidence. Replay version 40 saves under these rules with the upgrade notice.

### Locally funded succession

After a town has rebuilt, recurring production can fund **local farmers**
through a transition in public leadership. Require an actual payroll, a
positive crop after tending, an operating town and a reserve covering the
farm floor. Each generation can replace at most one retiring organizer per
paid apprentice. At each productive payroll, calculate tuition as the lesser
of the teaching allocation and 0.04 food per apprentice. Require 40% of
the harvest to exceed field tending plus tuition. Use up to 20% of reserve
as a ceiling on the tuition already spent. Each generation needs
`0.002 × stock × (0.05 − 0.03 × support)` replacements, at 0.04 food each.
Only complete generations of 25 years count. A new productive payroll
replaces this projection.

When the public workshops close, check the planting requirements again.
If at least one generation is already funded, a town may also invest the
food above two planting reserves (10% of stock), up to another 0.04 per
apprentice. At this surplus use the full-support retirement rate of 2%.
Deduct the cost of whole extra cohorts once. The local farms can stay at
Agrarian while their funding lasts. This cannot maintain a workshop or
higher technology on its own. The same calculation applies during one
long advance and when watching every transition separately.

### Replacement crews (model 42)

Use the same paid harvest or survey, support and trained share H described
above. A settlement at Urban or higher needs two productive harvests, public
works of at least 0.012, planting stock, the organizer quorum and at least
7% of stock in reserve. For each 25-year generation project retiring workers
as R = H × (0.05 − 0.03 × support). At a rebuilt farm, experienced helpers
can rotate into training as in workshop instruction. Use the greater of new
apprentices and 10% of the helpers there. Otherwise use new apprentices.
Require trainees per unit stock to cover R.

Recurring surplus S = (0.4 × harvest − field tending) / stock − 0.04 × R
− 0.007. This pays for tending, teaching and field operations. Require
S above 0.01 for the recurring program. With no qualifying program use
the finite support rules above. For a qualifying program, use S for
annual network work and provide training seats equal to a share
H × (0.06 + 0.015 × min(1, S / 0.10)). Use the smaller of seats and
trainees per unit stock, divided by R, as the classes per retiring cohort C.
With redundant training fewer skills are missed. Divide the retirement
fraction by (1 + C²) before computing the quorum date with the same
logarithm as above. This projects service under unchanged inputs without
simulating every generation. A new payroll replaces the projection.

In model 55 a second lesson requires two operating district terminals,
a reciprocal exchange, students at the receiving terminal and at least
two local classes per retiring cohort. Reserve the partner’s fitting
time first, including any backup work. Each remaining technician can
mentor one apprentice in the same cohort. Convert the partner’s free
technician share to absolute instructor stock with the partner’s workshop
population. Divide by the receiving farm’s retiring stock (R × stock)
and limit to C local classes. Call the result D. If D is positive and
more than 0.01 surplus will remain, pay another 0.04 × R for the lesson.
The missed fraction becomes (1 / (1 + C²)) / (1 + D²). Otherwise use
local instruction only. Recalculate at each paid harvest or opening
survey, using the actual exchange and the same settled fitting costs
for both endpoints, independent of which town reports its level first.
The lesson is a projection from demonstrated work. It creates no
new service date, messages, or automatic renewal.

A paid network can demonstrate that the original unassisted crew is still
being trained. When service itself depends on recurring farm production,
stop at the earlier end of the two funded crews. Record the last exchange
before closing the workshop. Recovery shifts cannot use retired crews.
At quorum loss, the same people can attempt to restart the farm.

A surveyed farm uses local relief for mineral access, just as at a new
harvest. Estimate the class available to learn farm management from the
surveyed settlement density D. At opening, 0.6% of the stock can apprentice
locally and connections with nearby households contribute another 0.4% × D.
Run the usual scheduling pass after the opening census.

### Shoreline industrial outposts (model 54)

A submerged workshop on a shelf (positive depth up to 0.2 km) can
fill an outstanding order for seals or conductive metal on an adjacent dry shore.
Require atmospheric oxidant above 0.15. Use the same exposed dry ground
test as a land workshop, including both waterlines. A new site requires
established plants. Choose the neighbor with the most positive usable growth,
breaking ties by lowest region index. Usable growth is the lesser of
remaining local growth and biomass above one founding patch. Keep a valid
neighbor on the same crust parcel between orders. Loss or relocation of a
site discards its hearth and fuel. A shore crew establishes no settlement
or territory and uses no other community's crop residue.

Recover accessible native metal at home first. At a valid shoreline
outpost, reduce the open conductor order by this recovery. Fire only the
remaining local orders. Apply the land kiln's labor, food, capacity, drying,
fuel and conversion costs. Charge for lining from home freight. Gather fuel
from the shore, debiting both plant stock and remaining growth. Work only
with capacity and dried fuel available at opening. Prioritize insulating
seals, then smelt ore with the remaining charge and freight. Every unit of
clay ships out and returns 0.40 units of seals. Each unit of ore ships out
and returns 0.16 units of conductor. Charge for both legs after payment.
Credit finished goods to the home workshop and reduce open orders before
trade. Installation waits for a later shift. No extra clock tick or random
draw is required.

### Recovery of electrical metal (model 54)

Each workshop collects worn windings and circuit traces during normal
wear. Use the current resident biomass times 0.15 times the sum of
12% of installed generator capacity and 16% of the combined circuit
and computer inventory, before wear. An assembled computer carries its
original board. Only count the board once. Also retire the previous
shift's fitted regulator faces, capped at the actual local replacement
demand. Exported and rejected contacts are excluded. Keep scrap and
recovered metal as absolute masses through changes in population.

After production, a staffed minerals workshop can devote up to one
quarter of its remaining fitting labor to sorting scrap. Pay 0.8 labor
per unit with ordinary meals. Recover half of the processed mass as
usable conductor, discard the rest and carry unprocessed scrap forward.
Reduce outstanding metal demand before prospecting, smelting and trade.
Idle workshops collect scrap without producing conductor. Recovery
creates no additional service or production date.

Before making bearings, hold back the power needed to run the installed
mill at its existing draw limit (0.32 per unit divided by the 55% limit),
capped at half the supply. The mill still needs fittings, labor and ore.
Once the mill and regulator work, run the installed meter and computer
in that order before expanding the workshop. For a running computer with
enough electricity left, set aside one terminal's operating power while
assembling export racks, circuits and computers. Charge it only for a
successful exchange. New electronics cannot operate in their assembly round.

The [shore industry replay](../vectors/planets/shore-industry/params.json)
checks kiln deliveries, metal recovery and powered messages between two
settlements, including the first year their connection goes offline.

### Foraging around productive fields (model 51)

At each harvest on dry ground, a productive field can provide residue
for workshops. One quarter of the inedible portion (15% of gross harvested
crop) is usable. Use it to replace live fuel when new wild growth above
a founding patch falls short. Pay the usual labor, drying and conversion
costs. Unused residue decays.

On each range review, established wild plants around cultivated fields
can replace biomass removed by grazing, gathering or fuel collection up
to their pre-feeding level.
Use the existing local growth and production limits and exclude disaster
recovery. Replacement leaves earn no additional seed production or
establishment credit.

When a trained crew tends crops, the region can protect sparse stands
from foragers. A local farm must be capable of replanting from its own
seed. Below one founding patch, the fraction of an established stand
accessible to terrestrial animals is the stock divided by one patch.
Include learned and organized foraging.

A land population with a proven crop, a trained crew, adequate household
food and a net harvest covering upkeep (including inherited costs) can
leave standing wild vegetation alone. Check both the last harvest and
the food that can actually be grown from the seed, moisture, sunlight
and remaining regional allowance. Ordinary feeding, inherited skills,
tools, teams and learned gathering all share one wild allowance. A
provisioned community gathers from new wild production only. Poor
harvests and shortages allow ordinary foraging. Animal prey remains
separate. A productive crop needs no wild supplement when its own
growth already covers basic needs and tending and the granary has at
least one maintenance ration put away. Check this at both ecology and
workshop harvests. A field shrinking because maintenance exceeds
its new growth cannot count liquidated seed as a sustainable harvest.

### Independent farm crews (model 50)

At the end of a paid training term, close the public workshops as before.
A land crop farm with recurring training income above 1% of stock, two productive
harvests and a surplus above subsistence can instead retain a local crew.
Require the trained quorum, live residents, viable planting stock and a
matching productive habitat. Cover each 25-year cohort through the next
ordinary ecology boundary from provisions above the 5% planting reserve.
Charge 0.04 per replacement for 2% turnover at the 0.2% quorum. Pay once
for the complete term or fall back to the existing endowment and lapse
rules. The crew can retain the last working cultivation methods up to the
unpowered Scientific density. Public works still wear, operating technology
falls to Agrarian, and neither power nor service is preserved. A new paid
harvest replaces the term. No change to food yield, suitable area or the
sharing of one field between settlements.

A lapsed surplus crop farm with its own seed, workers and provisions may try its first
and second local harvests 100 years apart. A first productive crop at an
ecology update also qualifies for the second attempt. Settle local work
after service and crew losses on ties. A regular workshop on the same
date takes precedence for its own workers. Use the normal nursery,
upkeep, training and reserve accounting. Two actual paying crops and a
funded local crew restore Agrarian status. Stop on failure or a new
production shift. A local harvest cannot operate other workshops,
move people or restart trade. Local caretakers do not block an otherwise
eligible public rebuilding appointment.

### Rebuilding after a loss

When a short workshop sequence runs out of projects, a productive town
can still leave a reserve for a successor. Select the last projected
farming lapse of this affiliation. A town needs trained workers, planting
stock, demonstrated Urban work, and at least 5% of stock as food in
reserve. Schedule a return one team trial (100 years) after that lapse,
before the next ecology update. A community with recurring training
can also schedule this attempt after an ordinary production update or
rebuild, without having to beat a historical technology record. Allow
one pending appointment per affiliation. Do not interrupt working service
or another ongoing administration. Recheck
these resources, population and local production in the ordinary workshop.
The returning farmers need two fresh profitable harvests and must pay
for every operation. Use up to eight ordinary appointments for rebuilding.
If the best settlement with a recurring surplus has a working scientific
laboratory but no network, allow further paid experiments, up to 24 total
appointments. Stop extending the series at working Digital service, loss
of support or the next ecological update.

A settlement returning to farming after losing both its town and its
working knowledge must use its first crop to reestablish a farm crew.
It cannot run a mill, conduct experiments or employ a terminal that shift.
A surviving reserve and paid labor can fund a later workshop appointment.
A closed school must demonstrate a new experimental result. Past
predictions no longer count toward active science.

### Watching the gap between administrations

`NextCivilizationReviewYear` in .NET and `next_civilization_review_year` in
Python are optional observations for the automatic clock. Return no year
while a Digital pair operates or any scheduled workshop is doing ordinary
work, including a rebuild already underway. When the only appointments
left are the starts of rebuilds (round zero), or none remain, report the
earliest future farming lapse or appointment. A paid exchange keeps its
crew operating through the year of that exchange. Return no year if
neither date exists. This lets a viewer skip an idle interval while
stopping for a loss or a new attempt. Reading the date makes no changes
to the schedule, the simulation or saved histories.

### Retained knowledge and operating capability

A civilization's **peak** is the highest level any settlement it governed ever
operated, including settlements since lost. **Knowledge** is the highest level
still known at one of its inhabited settlements. **Current** is the highest
level actually operating there now. Use governing affiliations, even in a mixed
population. The last two readings are zero without inhabitants. Keep the peak
and founding identity after extinction. The world knowledge reading is the
maximum across these civilizations.

Operating a level demonstrates that skill locally. When operations fall below
that level, record the first unsupported year. Each completed 75 years without
support costs one level of knowledge down to the operating level. Settle the
elapsed loss before the settlement's next ordinary or short work opportunity.
Carry the remaining partial interval forward. Between shifts, world and regional
snapshots show the loss through the displayed year without mutating the
settlement, changing the next activity date or running yearly updates.

Operating the remembered level or renewing instruction clears the lapse. Evidence
must come from the current production shift. A signed trade with readers and a
new mark, a millwright teaching an apprentice, or trained operators with students
at an installed terminal can carry the practice forward. If that support later
stops, start a new interval at the first unsupported observation. Losing the
settlement ends local transmission. A new site inherits its affiliation only.
Observing, saving and playing back a history do not add lessons or lapses.
Replay reconstructs knowledge from the opening and the ordered history of work,
interruptions and losses.

An Industrial workshop that actually mills material above the production
threshold can keep its proven pulley ratio while it retains Industrial
knowledge. When work resumes after closure, try that pattern before weaker
ones. The new crew still pays for and lifts a proof load, teaches the pattern
to pupils, reproduces it on a later shift, and meets the normal assembly,
power, labor and material requirements. A network terminal alone supplies
no milling pattern. Neither the historical peak nor a remembered level grants
production, operating status or another workshop round.
[Shared interruption, elapsed loss and rebuilding checks](../vectors/planets/retained-knowledge/params.json)

### Scientific exchange between settlements

In model 34 each existing market visit also offers a courier service. This runs
on ordinary and short workshop dates, before pricing the food and ore shipment.
Use the same settlement order, same-species neighbors, and existing occupied
market paths of up to four edges. Offer from the first endpoint to the second,
then reverse. The sites must be different, producing on this date, with
population and a positive transport budget at the sender. A school that
taught its local test this shift can request one contrasting specimen. It
needs no further deliveries while it has a sample. The two materials must
differ in compliance by at least 0.0005. No barter, powered link or second
operating laboratory is required.

The sender supplies its own material (compliance = 0.018 + 0.12 × local grade)
and a label. Use the existing sample mass of 0.00006 times the smaller
population. Per unit of sender population charge that mass in uncommitted
ore, one freight unit per unit of mass per edge, twice that freight in work
and the usual meals. Respect freight reserved for terminal service. Pay in
full or skip the shipment. A specimen earns no market receipt or technology.

If the supplier has taught a measurement of this material, enclose the two
recorded readings. A record survives an interruption in teaching. Otherwise
the recipient must staff and pay for a separate two-load experiment on the
import, using one inquiry shift and the same writing and material costs as
its local test. The school can teach during the assay if it also pays for
the lesson. Wait at least one more shift to try joining the materials.
Both paths require instruction, trials under
different loads, a successful joint and physical reproduction of the design.
When the local material changes, discard the obsolete fit and its trials.
A specimen that no longer contrasts with the local stock must be replaced.

The first delivery at a site counts once as progress on the workshop clock.
Sending a sample never schedules an extra harvest or bypasses the round cap.
No draw, species preference or fixed invention date is added.

### Building a network

Network work uses the same per-civilization schedule as the workshop. At the close
of ordinary or short production a settlement can record two firsts. The first is
a regional terminal with a recorded instructor and at least 0.00035 installed
equipment per unit of resident stock. The second is a terminal meeting those
conditions with enough trained technicians to cover the fixed handling cost
before cargo (0.00020 × 0.75 + 0.00025). Students count only after graduation.

Each first can start work after an ordinary harvest or reset the quiet count
during short rounds. Both on one date count as one productive round. Record
existing terminals and crews at the opening survey. Repairs, retraining, moving
with a plate and repeated observations cannot earn those firsts again. Only a
paid, powered exchange with a second settlement earns Digital. The actual
delivery still requires its full crew, contacts, freight and power.

### Maintaining a working district link

Annual service has recurring costs. For a settlement in Digital operation
or eligible for a district retry, cap a single short shift's payroll at the
larger of 0.15 upkeep rations and one quarter of uncommitted surplus. Neither
this allowance nor the original payroll may exceed what is on hand. Preserve
the rest for subsequent work. No food, power or repair stock is added.

Before ordinary trade, a pair that exchanged messages through district
terminals can cover a shortfall for the next exchange. Both ends first reserve
the crew, meals and freight needed to operate, including work on seals.
If either end cannot run, neither books priority parts. For each shortage,
try the local precision workshop, the partner, then other eligible neighboring
workshops in grid order. Buy only the missing contacts for this delivery.
Use the existing repair contract costs and supplier stock floor. A one-time
purchase does not transfer the equipment contract. Release only the holds,
then test and pay for a real exchange as usual.

After missing the next year's exchange, a district pair may retry annually
for three more years, within the existing work, food and quiet limits. Both
settlements must still name each other. A different exchange replaces the
old route. A repair request never counts as a message, a new milestone or
an operating link.

### Service between workshop dates

A two-way exchange establishes a route. Between detailed shifts keep its
terminals running only while both ends have installed equipment, generating
capacity, trained operators, pupils, freight crews, food, spare contacts and
material for power and seals. A production shift or an emergency service
check replaces ordinary maintenance that year. Maintenance cannot open routes or invent new
technology. A working network can qualify for Planetary when its
crews finish stocking reserves (see Recurring recovery).

Pay the normal 0.00030 load and one quarter of that in generator metal.
A service team overhauls one delivery of contacts over 25 years, shipping
0.00020 / 25 per unit of the receiving stock annually. Use the existing
handling, haul and immersion costs. Once complete contact shipments run out,
a staffed mill with instruments and generation headroom can cut replacements
from spare circuit boards above 0.00035. Reuse the civilian contact recipe,
including the mill throughput limit, power, crew, meals, ore and conductive
faces. Charge only the shortfall after existing contacts are used. Train one twenty-fifth of the crew per
year. Staff two workers per unit of freight or load, paid from available
workshop meals at one quarter ration per unit of work. Instructors and
freight workers must come from local trained helpers and managed production.
Export commitments cannot be spent twice. Charge both sides only through
the last fully funded year. Exchange the same inventory readings as a normal
district shift in both directions. Keep the date on the message record.
The low ten bits of the order always carry ore inventory for procurement. If one side fails, remove the operating claim at the first
missed year while retaining the last delivery and knowledge history.

Evaluate whole years of unchanged service together from opening balances.
Repeated observation cannot buy extra years of operation or incur extra
wear. A successful interval records its final year's actual costs and
payload. A change to stores (including a gift or shipment) starts a new budget
from the remaining balances. A pair losing service does not erase working
public infrastructure or halt independent industrial production. A staffed settlement
with functioning public works retains at least its existing civil engineering
(up to Classical) even when communications go offline. The Journal observes
the first missed exchange of the final working pair even across a long step. The next detailed appointment uses the remaining inventory.

### Network renewal

Annual local production can cover a share of the service bill at each end.
Require a working mill with enough power, technicians, instruments and machine
capacity for the whole contact delivery. Include an extra 0.00035 / 25
units of fabrication per year to replace the mill's working board reserve.
Pay generator metal and fabrication ore from mining at 0.24 times mineral
access per unit of work. Add mining and fabrication work to normal service
work. Require trained helpers and managed harvest for this workforce at a
quarter ration each. A missing operator or student still stops service.

A disaster or conflict that reduces the managed harvest also reduces
recurring income by 0.4 times the lost harvest divided by the site's stock
at the loss. Accumulate these deductions until the next farm payroll.
Spend at most the remaining surplus, floored at zero. An income loss does
not erase a trained crew or change its retirement date.

Allocate at most 23% of the remaining post-farm, post-training surplus to meals
and 38% to the work. The smaller funded fraction, capped at one, pays the
same fraction of the year's meals, metal and delivery directly. There is no
stockpiling. Debit only the remaining fraction against opening stores and
spare boards using the ordinary service rule. Immersion sleeves still cost
real insulation every year. Recalculate from remaining stores when renewal
capacity or the ability to cut spare boards changes. A fully funded route
with adequate insulation has no time limit while
conditions hold, but each end must still pay and exchange every year.

An emergency check cannot extend a paid renewal term. Starting on the
first unfunded year, do not assign power, grid repair, or terminal crews
from the expired program. The same limit applies after the public workshop
closes, including when local farmers can keep planting independently.
A storm's record of earlier capability cannot promote a closed town. New
farm production can restart service with the normal staff and equipment
requirements. A temporary drop in technology alone does not close a farm.

### Planet time and impacts

The clock records whole years since formation. Advancing to a target processes pending million-year ecology updates in chronological order. A Chicxulub-scale strike occurs at the current year. A selected region is a zero-based grid index. Region `-1` requests a site drawn from a separate stream. Multiple strikes at one age take effect in the order submitted.

A strike excavates the ground and leaves an uneven rim. The reference radius is 90 km on an Earth-sized planet. Its angular value is `R = min(π / 4, 90 / (6371 × mass_earth^(1/3)))`. Each strike site has its own repeatable pattern of ridges and low saddles. Use the original impact region and terrain seed to initialize a dedicated PCG32 stream (stream 783, seed `(uint64(terrain_seed) << 32) | uint32(original_region)`). Read four successive 32-bit words and convert each to a phase in radians using `word × 2π / 2³²`. The phases travel with the crust parcel.

For a bearing `a` measured in radians from east toward north, the following functions give the local crest radius `r` and the change in crest height `H`, in kilometers relative to the pre-impact ground.

```text
r/R = 1 + 0.10 cos(2a+p0) + 0.08 sin(3a+p1) + 0.045 cos(5a+p2) + 0.025 sin(8a+p3)
H   = 0.18 + 0.31 cos(2a+p2) + 0.18 sin(3a+p3) + 0.12 cos(5a+p1) + 0.06 sin(9a+p0)
```

Along each bearing, smoothstep interpolation (`3t² − 2t³` within each interval) joins the following changes to the old rock surface.

| Distance from center in local radii (`r`) | Change in ground elevation (km) |
|---:|---:|
| 0 | −2.0 |
| 0.72 | −1.2 |
| 1.0 | H |
| 1.3 and beyond | 0 |

The detailed coastline follows the resulting ground and water level. A shallow-water strike can leave islands separated by submerged portions of the rim. A deep-ocean strike can remain submerged throughout. Keep the same water inventory and solve for the new waterline. Integrate the same profile over regional habitat cells using 96 evenly spaced bearings offset by half a spoke. Along each bearing, place 24 midpoint samples between the center and `1.3r`. For a radial interval from `u` to `v` radians the contribution to the region's mean is the sampled relief multiplied by `(cos(u) − cos(v)) × region_count / (2 × 96)`. Detailed maps replace the regional contribution with the local relief at each point. Multiple strikes add their relief. The crater persists after the dust clears, through drift, and through save and replay. [Shared impact terrain case](../vectors/planets/impact-crater/params.json)

During the following twenty years, the engine applies annual winter effects. Overlapping dust plumes contribute to the same optical depth. An ecology boundary that falls inside the winter waits until the sky clears. The current planet age still reaches the exact requested year. A world snapshot reports the current technology level, living biomass and the living species in each group. First-microbe age records the first establishment and equals `-1` until that event.

When a food-press workshop sizes a batch to fit its available labor, power and refined material, it debits at most the stocks that limited the batch. The receipt uses the amounts actually paid. This prevents a round-off error when converting from power to units and back from canceling an otherwise payable batch.

## Replay and numerical agreement

For a surface observation, use the food web’s stellar brightening rate, evaluated as
`(0.000095 × stellar mass) × stellar mass` in solar units. Multiply the formation flux by
`1 + rate × sampled climate tick`, then apply the sunlight adjustment, impact transmission
and disaster transmission in order. Multiply each region’s light by that result.
[Shared custom-star observations](../vectors/planets/surface-light/params.json)

Playable replays use UTF-8 JSON. Each recipe can contain up to 16 MiB (16,777,216 bytes) including whitespace and an optional UTF-8 byte order mark, measured after decompression. At most 64 arrays and objects may be open at once, counting the root object. Delimiters inside strings do not count. Reject larger or deeper inputs before creating a session or running a command, including during file recognition. Recognize replay tags only at the top level. Enforce the same byte limit on export before replacing a save. These bounds apply to all playable wire versions. Archived research snapshots are a separate format. [Shared replay limits](../vectors/planets/replay-limits/params.json)

Save format `heaton-planets-replay/1` carries the model ID, initial configuration, evolutionary seed, current age and ordered impacts with their resolved regions. Version 58 credits paid maintenance crews for recycling terminal parts and coordinates reserves on the actual completion date. Both version 57 weathering variants replay under the new rules and report the upgrade. Version 57 lets operating satellite relays coordinate relief, electrical supplies, repairs and reserve plans. Both version 56 weathering variants replay under the new rules and report the upgrade. Version 56 adds orbital programs on the settlement clock. Both version 55 weathering variants replay under the current rules and report the upgrade. Version 55 limits remote teaching to the working partner’s spare instructors. Both version 54 weathering variants replay under the current rules and report the upgrade. Version 54 adds smelting at shore outposts, recovers conductive metal from worn generators and electronics, and prioritizes operating existing equipment before expansion. Both version 53 weathering variants replay under the current rules. Version 53 adds longer voyages through connected water, settlement among existing populations of the same species and temporary colony support. Both version 52 weathering variants replay under the current rules. Version 52 adds shared shore kilns for ceramic seals. Both version 51 weathering variants replay under these rules. Version 51 adjusts wild food withdrawals around productive farms. Both version 50 weathering variants replay under these rules. Version 50 allows locally funded farm succession and independent replanting from viable stock. Both version 49 weathering variants replay under these rules. Version 49 lowers the food surplus required to work suitable land. Both version 48 weathering variants replay under these rules. Version 48 limits farm area by local growing conditions and requires a connected regional network for Planetary service. Both version 47 weathering variants replay with the current rules. Version 47 introduces settlement birth and death rates, productive farm capacity and reserve-backed Planetary service. Both version 46 weathering variants replay under these rules. Version 46 accounts for cultivation under a shared regional growth limit at full ecology updates. Both model 45 weathering variants replay under the current rules. Version 45 adds local forage tending near crop farms and paid farm instruction over operating networks. Both model 44 variants replay with the current rules. Version 44 adds geographic expansion between production years and independent outposts. Both version 43 weathering variants replay under the updated rules. Version 43 moves colonization onto the civilization clock. Both version 42 weathering variants upgrade under these rules. Version 42 adds continuing farm and network budgets and repeated rebuilding, including at survey openings. Version 41 separates loss of organized farming from the end of a people. Version 40 adds paid repeated tool practice, inherited learning differences and upkeep between workshop dates. Version 39 schedules paid team foraging, cultivation, teaching, field surveys, local metal production and terminal orders between harvests. Version 38 gives each civilization its own workshop schedule and funds science from local labor, food and materials. Older histories replay their original conditions and actions with these rules and can change. Version 37 adds reciprocal trade records, follow-up appointments and a common workshop training roster. Model version 36 distinguishes retained knowledge from working capability, changes the funding of early urban development and allows paid network upkeep and recovery. Version 35 extended the workshop clock and recognized terminal installation and staffing. Version 34 added scientific exchange to the education rules in version 33. Both libraries replay earlier recipes, including versions 32 through 37, under the current rules from their saved starting conditions, seed and ordered actions. The schedule is reconstructed during replay. A change in when settlements develop can change later populations, technological milestones and which settlements can receive an intervention. The session reports the source model on upgrade. Saving again writes `planets-coastal/58` or `planets-coastal/58-original-weathering` according to the saved weathering calibration. The replay wire formats stay the same.

Model version 31 adds long-distance plant dispersal. Older recipes keep their original inputs and actions and replay under the current rules, with the source version reported on upgrade. Colonization and subsequent histories can change. Model version 30 uses calibrated land habitats for starting ecosystems. Earlier saves replay their original inputs and actions under this rule, so surveyed populations and their descendants can change. Model version 29 computes every exponential, logarithm, power and trigonometric function with [detmath.md](detmath.md) instead of the platform's math library, so a seed has one history on every operating system; version 28 recipes keep their starting conditions and interventions and replay under it, which can change their later history. Model version 27 lets surviving land plants recover biomass between geological ecology updates after disaster damage. Earlier saved worlds retain their starting conditions and interventions and replay under this rule. Model version 26 gives solar storms a geographic damage footprint and follows power and digital repairs beyond the storm. Older recipes use their saved starting state, actions, and storm setting under these recovery rules. Model version 25 lets recovering settlements check local suppliers again after distant contact trades. Model version 24 reserves the crew time, operator meals, and freight needed for a reciprocal terminal exchange before workshops produce or ship contacts. Model version 23 adds longer fallback deliveries and accounts for rounding in electrical contact inventories. Earlier saves replay their original starting conditions and actions with these rules. Model version 22 allows recovering workshops to make and ship replacement electrical contacts. Reopening earlier saves applies the new supply rules to the same world and actions. Model version 21 continues civilian electrical service and communication checks after wartime smoke clears. Older saves retain their starting conditions, actions, and weathering settings and replay with the current recovery rules. Model version 20 records tsunami run-up and scales coastal damage by estimated inundation. Replaying an older tsunami action uses its recorded site and setting and can change subsequent population or food totals. Model version 19 introduced permanent calderas. Older recipes that record an explosive eruption recreate the collapse at their original date and location under the updated model. Model version 18 gave each strike site a repeatable uneven rim. Earlier recipes retain their strike locations and dates. Replaying them under version 18 recomputes each shoreline and the subsequent history. Model version 17 added permanent terrain to strikes. Replaying a pre-17 recipe with a recorded impact excavates the crater at that event and can change the subsequent local environment. Model version 16 adds shared, contested and exclusive rights to working territory, household transfers under civic agreements and the political history those actions produce. Earlier recipes retain their initial world and recorded interventions. Replaying them rebuilds their diplomacy with the current rules, so a generated history, census or technology outcome can change. Model version 15 introduced civilization conflict and war. Version 14 adds bounded settlement drinking-water stores. Version 13 remembers repeated voluntary deliveries and replays standing drinking-water agreements. Version 12 lets canal participants seek outside drinking water and evaluates proposed agreements against the water actually available. Version 11 introduced autonomous requests between neighbors. Earlier recipes replay their original actions through the current diplomacy rules. Earlier recipes retain their original interventions and replay shortages using the current rules for survival, drinking-water relief, distant food relief and migration. Their later populations, food stocks and water supplies can change. The replay wire formats retain their existing numbers. Both ports upgrade earlier recipes to the short-clock census while preserving their weathering calibration. Both native libraries replay earlier recipes using gas-driven eruptions, with the terrain profile, seed, age and interventions stored in the recipe. Consequently an older history can have different past temperatures and life events when reopened. Version 2 uses the current weathering calibration. Version 1 and the older `formation-coastal/1` spelling retain their original weathering calibration, identified by the `-original-weathering` suffix on a new save. The loaded session exposes the old model ID when it upgrades a recipe. If a structurally valid older action no longer has an eligible target or can no longer be applied, its original parameters and an `unavailable` reason remain in the ordered ledger. Its new save uses wire format 4. Reopening and rewinding honor that recorded outcome. Malformed commands still fail validation. Loading does not write to the input file. Exporting an unopened recipe preserves its source model for the next reader. To restore it, start from formation, advance to each recorded age and apply its impact, then advance to the saved age. This includes the progress of a winter already underway.

When a history contains a disaster other than Chicxulub and every action uses its default setting, both ports write `heaton-planets-replay/2` under the same model ID. Its `actions` array replaces `impacts`. Each entry has an integer `year`, a `kind`, and a resolved `region`. Array order is authoritative even at identical ages. Asteroid-only and untouched histories retain the version 1 representation. Rewinding to an age includes actions taken at that age unless the caller explicitly requests the state before them. Starting over omits all actions.

Both ports evaluate floating-point arithmetic in the same order. Every `exp`, `expm1`, `log`, power, `sin`, `cos`, `asin`, `acos`, `atan2` and `tanh` comes from [detmath.md](detmath.md), never the platform library, whose last bit differs between macOS, Linux and Windows; only square root, which IEEE 754 rounds exactly, comes from the platform. A sum of real values starts from zero and adds one value at a time, in index order, without compensated summation. A square is the value multiplied by itself, never a power function. Regional temperature adds its terms in this order: radiative temperature, greenhouse offset, carbon dioxide warming, residual formation heat, then the elevation lapse. A floor division or remainder of a negative integer rounds toward negative infinity. A last-bit difference in any of these can later change a founder opportunity, an extinction or a census count.

The first nondefault disaster setting switches the recipe to `heaton-planets-replay/3`. It uses the version 2 fields and additionally writes the integer `setting` on each nondefault disaster. Omitting the field means setting 0. Versions 1 and 2 reject the field. Version 3 requires at least one nondefault setting, accepts 0–2 on the five disasters below and rejects the field on Chicxulub. The owning simulation resolves the event duration, geographic extent or civilian reserve protection. All settings apply to any planet meeting the ordinary eligibility rules.

### Planet adjustments and settlement supplies

An adjustment takes effect at the current age. All planets use the same rules. Changing sunlight uses a signed integer percentage of the *current* incoming light (−90 to +100, excluding zero). The multiplier is bounded to 0.01–8 times the unmodified star. A zero duration makes the change permanent. A timed adjustment ends at the exact chosen age and restores the last permanent multiplier. A later sunlight action supersedes any pending restoration. If one advance crosses the end, the engine first advances to that age under the previous light, restores it and then continues. The observed restoration is a Journal event. Replaying the original action reproduces it.

Water is the global surface inventory expressed as an equivalent depth in kilometers. A signed integer percentage (−100 to +100, excluding zero) changes the current inventory. On a dry world an addition of 100% supplies 0.1 km. Positive additions stop at 10 km. A world that already exceeds this can still remove water. The terrain and elevation are held fixed during the adjustment while the existing waterline calculation updates which regions are submerged. A preview uses that same terrain and candidate inventory and leaves the world untouched. Both adjustments resample the climate at its present age without spending stored carbon, changing populations, or drawing randomness. Subsequent evaporation and escape start from the new inventory and sunlight.

A settlement gift identifies the living recipient by species ID and region. An optional recipient label records the name shown when the shipment was made. Choose food, ore, or workshop spare parts and 1–100 percentage points of the settlement's storage capacity. The delivery adds to its existing stock up to capacity. A full store, an uninhabited recipient, or a change already at the requested limit rejects the action. A shipment can supply spare parts before the recipient learns to make them. It supplies no workshops, skills or technology. The receipt records the resource, request, region, species, and actual inventory before and after delivery. At the first subsequent ecological update the engine observes that same settlement's location, whether it remains inhabited, how much of the resource is on hand and its power consumption. The later reading measures household reserves for food or working stores for ore and spare parts. The engine does not attribute any particular withdrawal or technological development to the gift.

### Teaching, trade routes, and freshwater diversions

A **teaching visit** connects two inhabited settlements. The sender must have trained helpers who already make tools or bring in harvests. It spends two percentage points of its household food reserve to send them. After one year, pupils try the skill with local supplies and pay the same ration from the receiving store. Making tools requires ore in stock or exposed rock relief. Farming requires a local land crop or aquatic algae appropriate to the visiting farmers. Pupils collect a real sample, retain seed where the nursery has room and put part of the edible harvest into their reserve. Residents attempt to teach a second generation 25 years after the visit was ordered. They need surviving apprentices, food and suitable material again. Both dates and any missing requirement appear in the visit record. Graduates become trained helpers who can teach another settlement. A capable recipient can take a refresher. A visit does not award a technology level.

A **trade route** names two settlements, the direction of travel and one cargo of food, ore or spare parts. The first dispatch is due a year after opening. The engine checks annually for the first 1,000 years and after each regional production update thereafter. One dispatch carries at most one tenth of the sender’s storage capacity and leaves the sender a quarter of its food capacity. Available stock and the recipient’s available space can reduce a shipment further. Both sites account for the same quantity, using their own storage capacities. Closing an order stops further dispatches. Other routes and ordinary trade continue. Records show the number of deliveries, cumulative fractions of the two stores supplied and the reason an attempted shipment failed.

A **freshwater diversion** connects two land regions sharing an edge. Liquid-water access is a fraction of a region’s accessible surface water. In construction order, each route diverts the chosen fraction of the source’s remaining access, limited by the receiving region’s remaining capacity. The two equal-area regions gain and lose the same amount. The global water inventory and sea level stay fixed. If the coastline changes or the source dries out, flow can shrink or pause. Each endpoint’s change enters its land moisture budget and contributes one quarter of that change to its household food target. Food reserves respond between ecological updates. Plants and grazers respond at ordinary regional production updates. Store and biological readings remain observations of live populations.

All four command kinds use format 4. The source is `region`, and `target_region` identifies the other end. Settlement orders store both species IDs and an `option` for the skill or cargo. A freshwater diversion uses a whole-number `percent` from 1 through 100. Save/load and rewind reconstruct all observations from the original commands in order. [Shared exchange examples](../vectors/planets/settlement-exchanges/params.json)

### Land bridges and sea channels

A player can raise one sea region to build a land bridge or excavate one land region for a sea channel. The region must have a pair of distinct opposite neighbors of the desired type. Try west/east first, wrapping longitude, then south/north within the grid. The proposed bed is 0.10 km above or below the current sea level. Sort the proposed elevations and solve the ordinary basin-filling equation at the current global water inventory. The new bed and both neighbors must have the requested type at the proposed sea level. Both neighbors must also have that type before the change. A preview is read-only. The nearest-site query uses cardinal grid distance with longitude wrap and breaks ties by lower region number. The player confirms the actual region.

The built elevation remains fixed in its geographic region while natural crust can move beneath it. The engine reapplies the edit after plate motion, recalculates terrain relief and sea level, and checks whether all three regions still offer the same medium. An edit at the same center replaces its prior construction. Each successful command adds its own Watch effects history. Portable format 4 stores only its year, kind (`land_bridge` or `sea_channel`), and center region. Terrain and observations are reconstructed in command order on replay.

The crossing watch follows accepted movements of aquatic food-web populations through channels and terrestrial populations through land bridges, in both directions. To establish where the travelers came from, the center must start vacant for that population and receive viable biomass from a single bank while the opposite bank is vacant. On a later ecology update or range review, biomass must actually move from that center to the still-vacant opposite bank. Vacancy requires an absent population and stock below the ecological viability threshold. A mixed donor at the center, local loss, a new species in the same ecological slot, an impassable route, or movement of supporting crust under a land route interrupts this evidence. A nearby arrival through another path alone earns no crossing. The arrival date records the first witnessed transfer for that origin and direction. A qualifying return can renew an observation if the first arrival dies out.

Establishment records the first year the receiving population meets the existing local feeding and reproduction thresholds after a witnessed arrival. The watch can still confirm a colony after its bridge or channel closes or is replaced. Moving that colony’s supporting crust away from the receiving region, losing the population there, or replacing its species ends that follow-up. A competing source of immigrants at the receiving bank, including arrivals from two sources on the first arrival update, prevents attribution of establishment to that crossing. An established record remains in the history after later losses. Both observations use the year of the ecological update or intervening range review. Some surveyed species share a single moving biomass stock. These movements have a shared-population label and species ID zero. Wild producers without an individual species ID are identified by their group. Basal microbes tracked only at planetary scale have no regional movement evidence. No migration, feeding, reproduction, or random draw is added to make an intervention succeed. [Shared crossing histories](../vectors/planets/coastal-crossings/params.json)


Histories with an adjustment or gift use `heaton-planets-replay/4` and keep the same model ID. All actions retain their order in the `actions` array. The three new action kinds for supplies are `gift_food`, `gift_ore` and `gift_spare_parts`. These require integer `percent`, `species_id` and a settlement `region`. An optional nonblank `recipient_name` stores up to 256 characters. The global kinds `adjust_sunlight` and `adjust_water` require integer `percent` and `region: -1`. Only sunlight accepts a positive optional integer `duration_years` within the remaining timeline. Earlier recipe formats keep their existing representations. Derived receipts, restorations and follow-ups are reconstructed at replay time. [Shared adjustment observations](../vectors/planets/player-adjustments/params.json)

### Player-controlled disasters

| Action | Where it applies | What the player can observe |
|---|---|---|
| Tsunami (`tsunami`) | Coastal land beside liquid ocean | At the event time, a surge reaches low ground connected to the sea. When the water recedes the normal shoreline returns. A temporary deposit marks the flooded land, and local losses remain in the event record. |
| Megadrought (`megadrought`) | Land with surface water, extending to neighboring eligible land | Falling moisture stresses leaves, lowers enclosed lake levels and depletes plant stocks and food stores. Rains recover over the selected duration. Lakes take time to refill. |
| Explosive eruption (`explosive_eruption`) | A region on a geologically active planet | The ground collapses into a permanent caldera at the resolved eruption site. Local burial damages living stocks and stores. Ash reduces incoming light for up to five years. Released volcanic carbon enters the existing carbon cycle. |
| Severe solar storm (`solar_storm`) | Worldwide | Watch the aurora expand toward the equator, see powered settlements go dark, and follow the return of electricity and digital connections. |
| Nuclear war (`nuclear_war`) | Worldwide, when an active civilization has reached Atomic technology | Civilian food reserves and public services are disrupted. Atmospheric smoke temporarily reduces light and production for up to eight years. The ordinary population and technology rules govern longer-term outcomes. |

A player-triggered explosive eruption leaves a broad, sunken floor bounded by steep, uneven walls. The volcanic basin persists after atmospheric ash clears. It follows the same relief, waterline, crust movement and replay rules as other permanent terrain. On a shallow shelf the sea can fill the collapse and cover low sections of the rim. The ash-lifetime control sets how long the sky remains affected. In geology, a caldera forms when the ground subsides over a magma reservoir. [USGS explanation](https://volcanoes.usgs.gov/vsc/glossary/caldera.html)

The nominal caldera radius is 18 km. Convert to angular radius by the same mass scaling and cap as the impact basin. Compute the four site phases from the same original terrain seed and region key used for an impact, on independent PCG32 stream 784. For each bearing `a`, measured east toward north, the local wall radius is `r = R × (1 + 0.18 cos(2a+p0) + 0.07 sin(3a+p1) + 0.03 cos(5a+p2))`. The change in lip height relative to the original ground is `H = 0.06 + 0.09 cos(2a+p2) + 0.05 sin(3a+p3)` km. Smoothstep interpolation at distances `0`, `0.68r`, `r`, and `1.22r` joins elevations of −0.90 km, −0.82 km, H, and zero relative to the original ground. The center is a broad depression with a short, steep climb to the lip. Each of the shared terrain sampler’s 96 spokes integrates the profile with 24 radial intervals to its own outer edge at `1.22r`. Apply the depression once per accepted explosive eruption. Previewing, observing the aftermath, and volcanic carbon release during ordinary climate updates do not excavate terrain. [Shared caldera reference](../vectors/planets/volcanic-caldera/params.json)

| Disaster control | Setting 0 (default) | Setting 1 | Setting 2 |
|---|---|---|---|
| Tsunami flooding extent | Origin and adjacent eligible coasts | Origin alone | Extends one more region along connected eligible coasts |
| Megadrought duration | 40 years | 20 years | 60 years |
| Volcanic ash duration | 5 years | 3 years | 8 years |
| Solar storm strength | Strong | Severe | Extreme |
| Wartime emergency food storage | Settlements retain half of stored food | Retain three quarters | Retain all stored food |

The Journal records new technology when a living settlement advances beyond the opening survey and sets a planetary high. A settlement dropping to a lower level is not a discovery. For Digital, the evidence is a reciprocal exchange between two operating terminals. After observing a network, record the year and an observed pair of regions when the last digital link goes offline and when a pair reconnects. Check complete production and repair observations so a change of partners within one shift does not create a false worldwide outage. The same dated transitions are visible when a long turn is replayed from its opening.

#### Solar storm and city power

Storm strength controls the geographic extent of grid damage. Where the atmosphere permits, the aurora is visible at onset and clears by the next annual observation. Its strength at onset is atmospheric retention multiplied by 0.50, 0.75 or 1.00 for the three settings. The clock cannot resolve individual hours inside the onset year.

Record each settlement drawing power before the storm and its original communication partner. An intact grid can restart its existing load within the onset year. Digital links lose their current exchanges and require new reciprocal messages on a later operating shift. Let `v` be the absolute sine of the latitude at the center of the equal-area settlement cell and `s` the setting (0–2). Add `0.05 × max(0, v − (0.80 − 0.15 × s))` units of grid work to a damaged site. Each annual repair shift can complete up to the least of the work remaining, 0.005, one quarter of trained helpers divided by local stock, four times the available food above the household reserve, and four times the available ore. Spend one quarter of the completed work in food and the same quantity in ore. A second storm can add work to a grid still under repair. At a geological production update, a surviving workshop can use the labor, food, and ore available in that longer shift to complete outstanding repairs.

A damaged grid must finish its work and operate with surviving people, equipment, and supplies to regain service. The same civilian service checks, contact production, freight and reciprocal terminal exchanges used after wartime outages govern subsequent recovery. Overlapping disruptions share service shifts. The atmospheric clearing observation and the first working shift for each site are separate records. [Shared solar-storm observations](../vectors/planets/solar-storm-grid/params.json)

#### Wartime smoke and civilian electricity

A global nuclear war interrupts electrical service at onset. The simulation records the original settlements that were using electricity immediately beforehand. The smoke reduces available sunlight for eight years. With full atmospheric retention, the sunlight loss starts at 45% and falls linearly to zero at year eight. Surface and Globe illustrate the remaining smoke mixing into a wider haze. Mixing starts at one quarter of its maximum, reaches full spread in two years, and ends when the smoke clears. The streaks depict the atmosphere at an annual observation. This global intervention has no strike locations.

During each of the eight annual observations, an original settlement can operate a small electrical load with surviving equipment and trained residents. The load is limited by available light, installed capacity, and the settlement’s previous electrical use. Operators require food in excess of the ordinary household ration reserve and a small amount of metal. The settlement pays those costs each year it operates. Losing equipment, residents, or supplies can take a settlement offline again. An overlapping solar blackout can interrupt service. Computers and digital links have their own operating requirements.

Once the smoke clears, the surviving settlements that had electricity before the blackout keep trying to power a local load. Each check uses the current population, equipment, trained workers, light, food above the household reserve, and metal. If a drought is also active, household food and water relief and survival are resolved before the post-smoke service shift. The first 100 checks occur on anniversaries of clearing. Later checks occur 200, 400, 800, and successively twice as many years after clearing until regular industrial production takes over. A new nuclear disruption starts a new service history.

During recovery, two trading partners first check whether both can operate their terminals if replacement contacts are available. If so, each settlement sets aside the freight, operator time, and meals for its share of one exchange, including any work needed to seal underwater equipment. Workshops can use the remaining capacity to make and trade contacts. At service time, the terminals draw on the reserved capacity and still need actual contacts to send messages. Setting capacity aside does not itself spend resources or establish a link.

After clearing, a powered workshop with a machine, measuring instrument, and trained terminal worker can make replacement electrical contacts. Each batch requires material for the housing and a conductive face. The mill can use ore for the housing. Conductive material comes from the workshop’s refined stock or from dismantling spare circuits. Output is limited by available material, power, crew time, and food left after household rations.

A settlement short of contacts for its next exchange can buy surplus from a workshop in a neighboring region. District trade uses the existing routes between settlements of the same species, including those in different civilizations. The supplier reserves enough for its own next exchange before shipping. The buyer pays in ore, and both workshops pay the cost of moving the goods. Nearby buyers draw from the same finite stocks and freight capacity. Shipments can reach a disconnected settlement before its terminals reconnect.

After every buyer has tried its immediate neighbors, a buyer still short of one exchange can seek up to two exchanges’ worth of contacts from sellers exactly two regions away. A route requires a powered settlement of the same species at the intervening region. The buyer considers each eligible seller once, in region ID order. A distant sale costs twice the usual freight at both ends. Suppliers still reserve their own next exchange, and the same stocks, ore payments, food, crew time, and remaining hauling capacity apply throughout the shift.

Once all distant orders finish, buyers still short of one exchange check their immediate neighbors once more, in the original local order. A neighbor may now have spare contacts from a distant purchase. The ordinary local price, freight cost, and two-exchange purchase target apply. Buyers and sellers use only the crew, freight, and supplies left from the same shift, with terminal reservations still in place. Terminal service follows this final local pass.

A positive contact stock covers a reservation when the stock meets the requirement or falls short by at most eight times binary64 machine epsilon times the required quantity (about 1.78 × 10⁻¹⁵ of the requirement). A positive requirement still needs positive stock. Terminals spend and deliver the quantity physically present.

At each check, an original pair of trading partners can resume exchanging messages when both settlements have power and surviving terminals. The ordinary district exchange charges both ends for crew, transport, terminal power, and replacement electrical contacts. A working link counts a reciprocal exchange of the settlements’ current readings. Either end can lose service again. The aftermath and globe show present electricity use, and the aftermath also shows the number of working links.

A snapshot lists the original reciprocal digital links during a solar or wartime outage and the service checks that follow it. When they overlap, the wartime roster stays visible. A link belongs to its two original settlements of the same species, identified by their original regions. Each endpoint shows whether the original settlement is still inhabited at that location and whether it draws power. Receipts expire on a fresh shift or interruption. Every successful delivery is attributed to its sending region, with deliveries from the same region added together. A delivery is expressed as a share of the receiving terminal’s requirement for one exchange and can exceed 100%. Repair coverage measures the buyer’s remaining contact inventory after trading and before terminal service, capped at 100%. An unmeasured repair requirement has no percentage. The last exchange year advances only when the original partners send and receive matching messages in a dated shift. The observation carries its planet age so that a later sparse service review can be distinguished from the intervening years. The snapshot carries these observations in `recovery_links` in Python and `RecoveryLinks` in .NET.

The Journal records the first year that power returned and the powered or dark status at each annual observation, including clearing. A newly established settlement in the same region does not inherit the original settlement’s recovery. Reopening and rewinding reconstruct the observations from the same commands. [Shared civilian recovery reference](../vectors/planets/nuclear-war-services/params.json)

#### Megadrought on land and lakes

An accepted megadrought records its starting year, duration, affected land regions and their living plant biomass at onset. The saved reference lets an observer compare subsequent losses and recovery at the same site. The origin has exposure 1 and eligible neighbors have exposure 0.5. The surface responds to the same linear rainfall shortfall used by the drought. An annual observation uses the midpoint shortfall for each completed year. For year `j` of a drought of length `D`, this is `s = 0.8 × exposure × (1 − (j − 0.5)/D)` for `1 ≤ j ≤ D`. Afterward, `s = 0`. At the instant the drought begins, the lake and foliage still have their pre-drought condition.

Keep two measures of the lasting effect of dry years. Starting from zero, leaf stress becomes `0.75 × previous stress + 0.25 × s` and the inland water deficit in kilometers becomes `0.92 × previous deficit + 0.001 × s`. Thus leaves can green up before a lake finishes refilling. Values below 0.0001 stress and 0.01 m drawdown count as recovered. These are observations of the dated event, so observing more often does not alter a replay. For overlapping events, combine stresses as `a + b − ab`. Combine deficits in kilometers as `a + b − ab/0.0125`.

Classify bodies of ordinary surface water from the terrain before adjusting a lake level. Wet samples that share an edge belong to the same body, including across the longitude seam. On an equal-area world grid the largest connected body counts as the main ocean if it covers at least 1% of the planet. Ties go to the body with the lowest row-major index. Smaller disconnected bodies are treated as inland water. On a mostly dry planet with no body of that size, even its largest pool can shrink. For an affected lake use one drawdown across its entire surface, taking the strongest applicable exposure to that lake for each event. Subtract the deficit from the ordinary depth and expose the bed wherever the remaining depth is zero. The open ocean keeps its waterline. An exposed bed can be covered again as the deficit shrinks.

Leaf stress describes the condition of surviving vegetation. Living plant biomass and species survival come from the ecological populations. Rain can restore leaf color before living plants recover their former mass or a lake returns to its original shoreline. Regional plant measurements use the living stock that feeds the food web. The same observation rules apply to any starter or generated world. [Shared megadrought reference](../vectors/planets/megadrought-landscape/params.json)

#### Regrowth of surviving land plants

When a disaster injures living land plants, retain the local stock observed immediately before damage as the ceiling for regrowth. Repeated damage updates the amount still alive and preserves the earlier ceiling while recovery is in progress. A cell with no surviving plant stock cannot regrow through this rule. The usual ecology update handles founding and dispersal.

Between ecology updates, growth begins after the last damaging interval. With surviving stock `B`, ceiling `K`, and habitat-dependent annual rate `r`, new growth follows `dB/dt = r × min(B, K/4)` until stock reaches `K`. Sparse plants initially grow in proportion to their surviving mass. Established cover adds at most a quarter of the former stock times the annual rate each year. On exposed land, `r = 0.30 × light × water × warmth` per year. Light is the current incident flux times the cell’s light share, clamped to [0, 1]. Water is the surface inventory in kilometers divided by 0.15, also clamped to [0, 1]. For local temperature `T` in kelvins, warmth is the product of three factors, each clamped to [0, 1]: `(T − 271)/13`, `(360 − T)/35`, and `(local boiling point − T)/5`. The rate is zero underwater. Evaluate from the injury or most recent habitat change so a single large clock advance and many small advances reach the same result. The next ordinary ecology update takes over the living stock.

#### Tsunami on a low coast

A tsunami keeps the ordinary sea level and rock elevations intact. Record the event-time sea level, its resolved coast and coastal exposures. The peak view is an observation of the event itself. The next annual observation shows the water receded. A sediment or vegetation-discoloration trace follows the flooded footprint at full strength in year +1, half strength in year +2, and is gone at +3. Damage occurs once at onset. Losses and the Journal entry persist as the temporary trace fades.

At the selected coast the modeled maximum run-up above sea level is 12 m. It is 6 m at eligible adjacent coasts and 3 m at the optional second ring. Use the strongest exposure reaching each region. For a fine terrain grid, start water at ocean-facing edges of initially exposed, affected land. The available head at the first land sample is event sea level plus the local run-up less 1 m per kilometer over the half-edge from the shore. Propagate through four-connected land samples while the head at the receiving sample strictly exceeds its ground height. Along each edge subtract 1 m per kilometer traveled and cap the arriving head at the receiving region's maximum. Keep the highest connected head at each sample. The resulting peak water depth above ordinarily dry ground controls the flood and its later trace. Low ground behind a ridge requires a lower path from the ocean to flood.

At ecological resolution, estimate the proportion of each affected coastal cell flooded using its mean elevation, dimensions and ocean-facing edges. Let `h` be its mean ground height above event sea level (clamped to at least zero), `c` its run-up, and `L` its width perpendicular to the facing shore, all in kilometers. Assume a linear inland rise to twice the mean height. Each liquid-sea edge contributes a fraction `c / (2h + 0.001L)`. Add opposite edges, cap each axis's flooded fraction at one, and combine axes by `fx + fy − fx × fy`. Compute east-west width from cell area divided by north-south width so the estimate works near the poles. Local stocks, settlement food and other affected stores use their existing loss coefficients multiplied by regional intensity and the estimated flooded fraction. [Shared tsunami coast reference](../vectors/planets/tsunami-coast/params.json)

Food protection covers only existing civilian reserves. Nursery stocks, current harvest and independent service disruption follow the usual rules. [Shared settings cases](../vectors/planets/player-disaster-settings/params.json)

Durations and severity are gameplay assumptions. An event's end marks the end of the forcing. Population, food stores, and settlement services can still be depleted. Regional actions resolve to an eligible site if the caller passes `-1`. A worldwide action always records `-1`. Previewing or rejecting a command makes no change to the simulation. New disasters occur only on player request. [Shared replay case](../vectors/planets/player-disasters/params.json)


The optional string `starter_id` records the catalog entry used to create a world. A world created from custom conditions stores an empty string. An older recipe without the field has unknown origin. A restart, export or replay preserves that distinction. The engine always uses the saved initial conditions for the simulation. A player can use the origin for presentation, such as displaying a calendar on an Earth starter.

The shared case starts Solar Earth at seed 20001, applies two impacts just before a million-year boundary, reopens the world during winter and observes it when the dust clears. Each step advances first, applies its strikes in array order, optionally saves and reopens, and then records its observation. Years, region indices, group counts and technology levels must match exactly. For positive or negative continuous measurements, the accepted absolute difference is the larger of `absolute` and `relative × abs(expected)` from the vector. [Shared reference](../vectors/planets/clock-and-impact/params.json) · [PCG32](rng.md)

The reference can be reproduced from the repository root using the native Python public API. The following command writes only this case.

```sh
PYTHONPATH=python/src python python/tools/gen_planets_vector.py
```

## Climate history and major changes

Planets records the global mean surface temperature in kelvin and atmospheric carbon dioxide in ppm at the opening and after each completed million-year climate update. Each record carries the actual planet age in years, gross volcanic CO₂ released from storage in atmospheric ppm, and the temperature contribution of that release after weathering, measured against the same update without the eruption. A dated survey starts at its measured opening. Between regular updates the last climate reading remains available. The current surface also reflects any short-lived cooling from an asteroid winter. If the clock defers an ordinary climate update until a winter clears, its sample uses the year the update actually ran. Replaying a save reproduces these observations. Separate clock advances collect the same sequence as a single advance across the interval.

The mean weights the equal-area surface grid. The difference between the climate reference temperature and the grid mean is constant for a given set of latitude and survey offsets. Summing the regional temperatures and dividing by the number of cells gives the same result within floating-point tolerance. Climate observations consume no random draws.

A change of at least 20 K within one climate update earns a journal entry. The first qualifying update in a run of warming or cooling sets its date. A smaller change or a change of direction starts a new run. Each event carries both dated observations. An eruption earns attribution when the temperature contribution of the gases released on that update accounts for at least half the measured warming. During cooling, loss of residual formation heat earns attribution when its decrease accounts for at least half the temperature drop. Other events carry an empty cause.

For a warming entry, the ocean consequence requires a basin with some surface liquid before the update, at least one remaining basin afterward, and temperatures at or above the local boiling point in every remaining basin. Surface liquid uses the simulator's existing ice and vapor fractions. A separate flag records a drop from positive worldwide living biomass to zero over the same update. These flags describe measured changes. [Shared Earth climate history case](../vectors/planets/climate-history/params.json)

## Biosphere history

Each biosphere observation records its year, total living biomass in simulation units, and the number of living species. Biomass includes the earliest microbes and the unnamed ancestral stocks. Only identified species contribute to the count. When a survey places several species in one shared stock, each with a surviving share counts once. These measures equal the total biomass and sum of the twelve group species counts in the World snapshot.

Record the true opening, each funded workshop date and the end of every completed ecology update. A strike and each annual winter mortality update also take fresh readings. Several updates in the same year leave a single reading of the latest state for that year. Replay reconstructs the same observations regardless of clock step. The biosphere history tracks life between regular updates even when the next climate reading must wait until the winter clears. [Shared Earth history case](../vectors/planets/climate-history/params.json)

Every biosphere observation also records the worldwide number of living individuals of all intelligent species, using the same census as the World snapshot. The first observation with a positive headcount records the group and year. If several intelligent species first appear in the same observation, the species with the lowest stable ID supplies the single displayed group. Later losses, including extinction in a second observation in the same year, preserve this historical group and year. Before the first observation these fields are an empty string and `-1`. For a dated opening survey the earliest observable year is the survey date. [Modern Earth census and opening observation](../vectors/planets/demographics/params.json)

A point-in-time copy of the history retains every reading, including the
current partial year. Replacing the latest reading or advancing the live
clock must leave earlier copies unchanged. Implementations can share
unchanged observations across snapshots.

### Estimated carbon in bacteria and archaea

Each biosphere sample also reports an estimate of the carbon in living bacteria and archaea, in metric tons. Add the biomass of those two groups and any remaining unclassified ancestral microbes from the same census. The cells that develop compartments, the protists and the fungi enter separate stocks. The model also tracks algae without consistently distinguishing microscopic and macroscopic forms. Those stocks are outside this measurement.

The estimate translates the engine’s normalized planetary biomass into physical units. Modern Earth opens with `0.026245996719751606` combined bacterial and archaeal biomass. A global census of Earth estimated roughly 70 billion metric tons of carbon in bacteria and 7 billion in archaea. This gives one scale of `77e9 / 0.026245996719751606` metric tons of carbon per unit. Every world and every year uses this same conversion. It estimates an order of magnitude. Environmental carbon pools, respiration and cell counts are separate quantities. The conversion has no effect on simulated feeding or survival. [Bar-On, Phillips and Milo, *The biomass distribution on Earth*](https://doi.org/10.1073/pnas.1711842115)

## Opening seaway experiment

The optional `rift-seaway-v1` terrain profile uses the same opening elevations as `continental-v1`. It schedules two displacements at the beginning of the regional food-web updates for ages 3,020 and 3,040 million years. The fixed ages and rift location define a controlled experiment. The model consumes no random draws for plate motion. Existing configurations keep their original terrain histories.

The equal-area grid stays fixed. With an even number of longitude sectors `S ≥ 8`, the boundary lies between sectors `floor(S/4) − 1` and `floor(S/4)`, counting from zero. On each latitude row, search west from the west bank and east from the east bank. Inspect offsets from `max(2, floor(S/8))` through `S/2 − 1`, wrapping longitude. Choose the lowest current cell, taking the nearest in a tie. When its elevation is strictly more than 0.2 km below the previous waterline, shift the strip between the bank and that cell outward by one sector. Bring an equivalent area of deep ocean floor to the rift at the same elevation as the outgoing cell. Shallower flanks remain in place. Repeat with the current terrain at the second update. Each step preserves the row’s distribution of elevations and its area, so the same water inventory gives the same global waterline. [Shared two-step geometry case](../vectors/planets/opening-seaway/params.json)

Shore plants, shore grazers, terrestrial animals, their local reproduction, settlements, and mineral deposits move with their ground. Aquatic populations keep their geographic positions, and the food web updates against the new depths. Displaced settlements reassess seasonal routes and working connections. A terrestrial dispersal observation records a real movement accepted by the feeding and movement rules, with the age, species, origin region, destination region, and arriving biomass. A continuous dry path measures a separate quantity, possible overland contact. Life in two connected cells need not move between them in any given update.

The portable replay records the terrain profile in the initial configuration. Replaying to either side of a displacement reconstructs the crust, populations, and settlements under the same update order. Past events keep the geographic coordinates at which they occurred.

## Continental drift

New Solar Earth worlds use `plate-drift-v2` from formation. Saved worlds retain their original terrain profile. The `plate-drift-v2` profile starts with `continental-v1` elevations. On each million-year geology update it moves part of the crust within latitude rows, across the existing geographic grid. The terrain seed determines continental boundaries, direction, speed, and adjacent ocean floor available for spreading. Geological activity scales the distance traveled. Earth age, species, and settlement technology do not enter these rules. The profile and initial conditions in a portable save determine the positions on rewind. The scripted opening-seaway experiment and fixed-terrain profiles keep their own rule sets.

### Boundaries and movement

For `B` bands and `S ≥ 8` sectors, form `P = min(4, max(2, floor(S/6)))` plates. A separate PCG32 stream numbered 781 uses the terrain seed. Draw a longitude offset `floor(U·S)` and a common bend phase `floor(U·B)`. For each plate in index order, draw its direction (west for `U < 0.5`, otherwise east), speed units `12 + floor(21·U)`, and bend phase `floor(U·B)`.

In row `r`, let `q = (r + commonPhase + platePhase) mod B`. The plate starts at `offset + floor(p·S/P) + floor(floor(floor(S/P)/4)·(B − |2q − B|)/B)` and ends just before the next plate starts, wrapping longitude. Number the segment’s cells in the direction of motion. In the distal half, starting at index `max(2, floor(length/2))`, choose the deepest cell. The nearest wins a tie. The moving strip runs from index zero through this cell `k`. Its maximum excursion `M` is the number of consecutive cells more than 0.2 km below the opening waterline, counted backward from `k`, limited to `min(k−1, max(1, floor(S/8)))`. The opening waterline uses the starting config’s water inventory. A strip with no eligible seabed stays in place.

At age `t` in million years, let `d = t · floor(1024·activity + 0.5) · speedUnits · S / (1024 · 48000)`. The strip displacement is `min(x, 2M−x)`, where `x = d mod (2M)`. This bounded motion reverses when the available strip of ocean floor is exhausted. Sample the original strip heights at `j − displacement` using cyclic linear interpolation. Preserving the initial heights prevents accumulated numerical erosion. Recompute the current waterline from the sorted current elevations and available water inventory. A parcel changes region on passing a cell midpoint, using `floor(displacement + 0.5)`. Terrestrial populations, supporting resources and settlements follow those parcel identities. Waterborne stocks remain attached to their water regions. The planet’s surface and its food web use the same elevations and depths. A remembered network partner and a learned seasonal destination follow their respective parcels only while they remain reachable at the settlement or an immediately neighboring region. A lasting physical connection can therefore renew on the next production update, subject to the usual payroll, maintenance and power checks. A separated network cannot exchange packets, even if both terminals still hold spare parts. The earlier `plate-drift-v1` profile uses the same terrain and preserves its original behavior of dropping these memories when an endpoint moves. Saved recipes retain their original profile. [Shared gradual-drift reference](../vectors/planets/plate-drift/params.json) · [Moving route examples](../vectors/planets/plate-routes/params.json)

### Last land route

To attribute a split to moving terrain, compare the old surface with the new one at the current water inventory. The old land mask must also have been dry at the actual previous waterline. Label connected dry cells using the same four-neighbor grid as the ecology, including the longitude seam. A report requires a newly flooded cell, two disconnected surviving geographic remnants of one old landmass, and two established populations of the same terrestrial animal species whose original parcels belonged to that landmass. Both populations must remain established after the feeding and dispersal update. A shortage that removes one of them cannot produce a two-shore report.

Report at most one pair per species and split landmass per update, in the engine’s terrestrial animal order and lowest old component index. Choose witnesses by smallest wrapped grid distance, then lowest region IDs. Among newly flooded cells on a former shortest dry path between their old positions, choose the one most central on that path, then the lowest region ID. Skip a report with no such cell. The event records the age, species ID and group, both region IDs, both stable opening-terrain parcel IDs, and the flooded bridge region. A later reconnection and subsequent split can generate a new event.


### First tool workshops (model 40)

For terrestrial independent invention, the existing PCG32 stream still draws
once for an eligible first trial. The chance that a group can assemble an
independent tradition includes copying a four-part demonstration (select,
shape, place and pry). Per step use learning × min(1, sequence capacity / 4)
× sqrt(body size / (body size + 0.5)). Multiply the former attempt probability
by this factor four times. Longer learned sequences are inherited and still
cost development food. The same rule applies across groups and planets.

A first profitable tool trial with no planted stock opens one more opportunity
on the local clock 1,000 years later. Check for survivors, suitable terrain and
food again. A land party uses the same cutting effort and yield on standing
vegetation and nearby exposed shoreline grazers above a founder patch,
without creating new production. Shore teams can also work that bank.
Grazers can pay for tools and training even where no plants are established.
Only established plants count toward the local forage, and a managed pen
still requires feed before its first harvest.
A swimmer repeats the stone-wedge calculation on the living sheltered prey
remaining at the site. Both kinds of party debit all their catches.
The retry must pay for its own work. Only the surplus pays for training
at 0.04 per apprentice. Store the balance subject to the local reserve limit.
Only a second functional use qualifies as a demonstrated tradition. A failed
trial closes the attempt and leaves the next ecological opportunity intact.

After a successful demonstration skilled teams can try to work together.
For level 1 allow 1,000 years between trials, then 100 at level 2. As with
all local work these are maximum delays when a neighboring workshop of the
same civilization has an earlier appointment. On a shelf use the same
paired hunt as the ordinary harvest. Leave a founder patch in the water and
skip a local expedition that would cost more than its catch. Two profitable
hunts with trained staff demonstrate cooperation. With algae present keep
up to 30% of the catch alive for a pen, limited to what remains after paying
for the team. Debit the catch and credit only the remaining food to reserves.
A pen must grow and produce repeated harvests before it qualifies as farming.
A site with borrowed planting stock but fewer than two tool demonstrations
cannot claim an earlier harvest again. During an idle production season its
nursery pays the usual maintenance, with no new food, training or payroll.

### Spaceflight and orbital communication (model 56)

A civilization can fly a single experimental satellite at Atomic and operate
up to eight at Digital or above. At the end of a production shift, after
settlements have accounted for their grid reserves and capability, consider
the participating settlements in their ordinary order. A site must have
residents, trained helpers, a local level of at least 8, at least 0.001
machine output, and a working electronic instrument. The production and
electronic reading must be from this shift. A town with an imported terminal
alone cannot manufacture a spacecraft.

Only the last, otherwise idle part of this shift is available. Each
launch uses 0.002 crew time and 0.0001 electricity per unit of workshop
population. Recover 0.001 feedstock from the 14% of refined material
which would be lost to wear, and 0.0005 meals from the 35% of food
which would spoil. Exclude food offered for sale. All four costs must be
covered together. Debit the unused crew time and electricity, recording
this one-time load separately from recurring demand so it does not size
the next generator. Recovery leaves the ordinary carryover unchanged.

Each government may launch at most once on a given date. Use the lowest
vacant slot the site can support, slot 0 at Atomic or slots 0 through 7
at Digital. A craft remains in slot `i` for `24 + 2 × i` years, leaving
at the start of the expiration year. A launch may fill that slot on the
same date. An idle or disconnected craft still occupies its slot.
The different lifetimes represent gradual orbital decay. Orbital paths
and the speed of the on-screen animation are for display only.

An opening survey inventories existing hardware. In settlement order,
record one spacecraft for each Digital site with an installed, operating
terminal, up to eight per civilization. These are existing assets, so
the opening survey records their presence without billing a new launch
or assigning them a fictitious launch history.

A live radio beacon needs a populated site of that civilization operating
powered electronics. Each distinct region with a populated site operating
a powered computer and receiving packets can be a ground station. In site
order, connect the first station to the last, then the next to last and
so forth, up to `min(floor(satellites/2), stations − 1)` links with a floor
of zero. Each relay carries both stations’ live inventory messages.
The relay uses two spacecraft and the stations’ existing messages. A relay
can carry an order. It cannot replace a working district terminal,
create power, count as a ground link or award a technology level.

When the previous service period had two or more stations, each launch
region still operating a station can replace retiring satellites from its
ongoing production. Require at least 0.0004 port generation, 0.002 trained
technicians, 0.001 machinery, positive mineral access and 0.005 available
network surplus at that station. Renew that slot for another full lifetime,
without drawing on opening stores. For unchanged conditions, skip complete
replacement cycles arithmetically. Otherwise remove each expiring vehicle
in date and slot order. An unsupported civilization can lose contact while
its spacecraft remain overhead.

Settle through each change in ground service before assessing new support.
Update after each dated batch of service losses, completed workshops,
survey, and network observations including disaster damage and recovery.
Record the first launch (or a survey), first relay service, loss and
restoration of the last channel, and the first complete retirement per
civilization. When a relay operates again, the next complete retirement
is recorded too. Repeated single-craft experiments alone never produce
further retirement notices. Keep the first 256 and most recent 256 events in order by
year, then government ID, retaining order within each government and year.
A launch, renewal or retirement never consumes randomness.
[Shared orbital history](../vectors/planets/orbits/params.json)

### Satellite coordination (model 57)

Use the last completed review of domestic service. Retire overdue craft
before taking orders, including at outages between workshop shifts.
Ground work can temporarily clear terminal readings. Do not base a
decision on which terminals have already been updated in this shift.
The stations relay messages within their civilization. Applications
still check the actual resources at the locations doing the work.

Maintain one cumulative record per civilization and service, sorted
by ID and service name. Retain the first and latest year, source and
destination and a count of completed actions. Record first-check food
deliveries as `food`, contact shipments as `parts`, emergency assistance
as `repair` and repair-plan broadcasts as `grid`. A later review can
send another plan between the same two groups. Counts measure actions,
not unique cities, links restored or lives saved. The Journal can show
the first use after a long jump without logging every transmission.
[Shared coordination cases](../vectors/planets/satellite-coordination/params.json)

### Satellite orders for electrical contacts

Use the latest operating relay service when an inhabited district runs
short of electrical contacts. A new relay starts helping on later shifts.
Communications locate stock but cannot power a terminal, remove a trade
cost or create a shipment.

* In ordinary workshops, after ordinary links operate, reconsider pairs
  of adjacent domestic terminals that can pay to run but lack contacts.
  Hold the usual terminal budgets, seek enough to run one exchange, then
  retry the actual exchange. A working seller keeps the contacts for
  its next message. Look two to five edges away.
* During a disaster recovery shift, give normal local and two-edge
  purchases and the final local recheck priority. Limit additional orders
  to powered districts with their original partner also powered and both
  terminals funded. Look three to five edges away. Sellers retain their
  normal next-exchange reserve.

Both cases search shortest paths first, with ascending seller region
breaking ties. Every stop must be an inhabited, powered site of the same
species and civilization. Both endpoints need installed terminals.
Buyers pay in ore, and both ends pay crew time and freight for the
shipment and return payment, proportional to the distance traveled.
Receipts record actual deliveries, including partial orders, never offers.

### Satellite dispatch for damaged electrical grids

During storm recovery, spend the ordinary household and emergency
workshop budgets first, including local service and actual transmissions.
For each still-damaged original settlement with residents and an
available local crew, an active relay can dispatch one outside repair
crew per recovery shift. Search the same domestic paths up to five
edges away, allowing crews to travel through occupied districts even
when the grid is out. The sending station must have received a message
this shift and still have power, workers, food, ore and freight.

Cap the extra shift at the smaller of remaining grid damage and 0.005.
Multiply by recipient workshop population divided by sender workshop
population, then cap at the sender's remaining fitting labor, four times
its available ore, and remaining freight divided by distance. Charge
that work, one quarter as much ore, and freight proportional to distance.
The existing crew shift charges one quarter of both work and freight in
meals above household reserves. Convert the delivered work back into
the recipient's units to reduce damage. Power and messages must still
pass the usual checks at the next scheduled restart.

Count paid workshop contact shipments under `parts` and emergency
shipments or crew dispatches under `repair`. A receipt can represent a
partial delivery. Neither count is a count of unique sites or links.

### Planetary coordination (Level 10)

A Digital district can recover material from its spent contacts and build a
reserve of replacement grid parts. After all ordinary workshop and exchange
orders, on each detailed shift require an operating district terminal with
a dated exchange, installed equipment, students and solar generation at
least twice the normal terminal load. Recover half the contact mass fitted
in that shift. Never reuse a receipt during an observation or between-shift
service. The crew must cover the original fitting shift plus two units of
sorting and fitting per recovered unit. Charge the extra work, its usual
meals and half a unit of unused district generation per unit recovered.
A failed order contributes nothing. Cap the regional reserve at 0.001 times
the current workshop population. Keep its absolute mass through changes in
population. A functioning reserve requires current, paid work. A failed
order at a detailed shift or a lapse below Digital ends this service and
clears its reserve. Ordinary paid terminal maintenance keeps existing
reserves available between detailed shifts while the link operates.

**Recurring recovery (model 58).** A self-financing maintenance shift
can also reclaim half of the contacts actually fitted at its endpoint.
A paid year uses 0.00020 / 25 per resident, so the recovery flow R is
0.5 × (0.00020 / 25). This never duplicates a detailed shift. Keep the
ordinary Digital order first. Require zero service deficit and an installed
working terminal, students, two terminal loads of generation, fitting
capacity for normal handling plus 55% of the cut order plus 2R, and headroom for the cutting load
and 0.5R of recovery power. Add 2R to the total recurring crew demand,
including extraction and cutting. Trained helpers and 38% of available
surplus must cover that crew, and harvest and 23% of surplus must cover
its meals at one quarter per worker. Book the additional work and power
against ongoing production, including rotation of filled reserves.
Unfunded years add nothing. They do not spend the emergency stock to
maintain ordinary service.

Project mass as the lesser of the target and the opening mass plus
(number of paid recurring years × R) × opening population. Use the same
opening balances across partial advances. Track the first funded date
when both ends of a domestic link cover the target using the usual
contact tolerance. Count only years actually served, including the last
successful one before a loss. On that date, review the affected government
after all losses on the same date. Combine the new pairs and all still
ready pairs using the same reach, satellite, and roster rules as detailed
work. A new ready pair allows any qualifying Digital site in that network
to rise to Planetary. A reserve review alone does not start production,
reset household accounting, replace a satellite or create a message.
A terminal failure still clears the stock and removes the pair. A
disconnected pair, or a single full store, confers no level by itself.

Readiness is the fraction of the reserve filled. A ready link has two
ready sites of the same government exchanging messages with each other.
At each paid shift, maintenance crews coordinate their emergency plans
with crews on their link and at neighboring ready sites of their own
government. This is local coordination within paid maintenance work.
It consumes no second order and creates no extra digital link.
A connected network follows these contacts through ready sites only.

A working domestic satellite relay from the preceding service interval can
broadcast repair plans among otherwise disconnected groups of ready crews.
At a reserve review, follow all ordinary ground connections first. If the
government still has a live relay, contact its first remaining unvisited
ready site in settlement order, follow that site's ground connections
and repeat until no ready sites remain. Record each bridge from the first
site of the connected network to the newly contacted site. The satellite
carries the plan only. Every participating site still needs a reciprocal
powered ground link and a full reserve. Only these ground pairs count
against the three-pair minimum and the actual sites determine geographic
reach. Crews retain plans until the next shift or outage review. A relay
launched after a review can first help at a subsequent review.

A ground-pair loss schedules an outage review only for its own government.
Collect affected governments for the entire outage date before rebuilding
their networks. An unaffected government keeps its last agreed plan and
logs no additional broadcasts, even if its relay has since retired.
Recompute the world level across all settlements. A detailed workshop
shift still reviews all sites in each participating government.

Count each reciprocal link once. Its reach is the greatest separation
between two of its sites in grid steps (row difference plus the shorter
wrapped longitude difference), capped at the required reach.
A network requires at least three such links (six different settlements)
and a reach of at least max(3, ceil(sectors / 12)) steps for Level 10.
Only the sites in that network qualify. Disconnected sites cannot borrow
its status, even if they belong to the same civilization.
Recheck after every production shift for participating governments,
and at the first missed service
or loss of an endpoint. A surviving Digital pair can keep its own reserve
when a different pair fails. Both detailed work and qualifying maintenance can build
reserves. There is no age gate, random draw or exception for any world.
These are distributed backups operated by one government, not a claim
that every district on the planet is connected.

Before a solar storm trips each grid, use its saved replacement parts to
offset up to four units of damage per unit held per resident, at the same
metal cost as ordinary repairs. The protection is spent. Even an undamaged
grid must reestablish communications. This supply cannot protect against
unrelated causes of collapse. A survey records no prior recovery work.

When several districts lose service in the same maintenance year, settle
all missed exchanges before counting remaining ready pairs. Record a
fallback to Digital only for districts still online. Settle elapsed
knowledge loss against the level actually operated up to the outage.
A site which kept Digital systems working while it forgot its Planetary
practice cannot already have forgotten Digital on the day its link fails.
