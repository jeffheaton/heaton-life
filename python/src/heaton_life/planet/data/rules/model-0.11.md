# Model 0.11.0 · Habitat and diversification

The same regional rules govern catalog surveys, procedural starters and custom planets. The random proposal schedule, starting climates, continents, and twelve biological groups carry forward from model 0.10. Existing checkpoints replay under their recorded model.

## Feeding and habitat

Grazers encounter common prey more readily. In each region, total the edible biomass of each prey group before withdrawing any food. For a group with edible mass P, the available fraction is 0.15 + 0.85 × P / (0.08 + P). Each species in the group contributes to the accessible pool at that fraction. Grazers and city diets use the same measured withdrawals. This gives locally scarce prey a refuge without guaranteeing its survival.

Plants and reptiles use the square root of their habitat's liquid-water suitability when feeding and calculating environmental stress. Completely unsuitable cells still supply zero. Birds and mammals have a 1.5-times-wider thermal feeding range and an additional turnover rate of 0.045 per million years. Birds can migrate across one unsuitable cell to an inhabited or colonizable destination with spare capacity.

For a habitat specialist, the outgoing biomass exchange from each cell into a neighbor is weighted by 0.06 + 0.94 × destination suitability. The reverse flux uses the opposite cell's suitability. Birds and generalists retain ordinary spherical biomass exchange. Material that leaves one cell enters another.

## Species and communities

The total regional biomass still determines whether a mutation opportunity occurs. Among parents large enough to supply a viable founding population, the selection weight for local biomass B is B / (0.10 + B). A new invertebrate species arising from another group specializes in the land, shore, or marine habitat where it originated. An animal descendant entering a different group uses its new group's usual body-size scale for future demographic capacity.

An animal arising from a nonanimal ancestor starts with a learning trait of at most 0.20. Subsequent inherited variation can increase it. Learning from local encounters depends on both population and living biomass. The population encounter factor is capped by B / (0.02 + B). Throughout the existing 100,000-year qualification interval, a species needs a qualifying inhabited region where its own measured food supply covers replacement demand. Previously intelligent ancestors can pass their traditions to descendants as before.

Intelligence, the founding of a settlement, and advancement of a settlement remain separate events. Coastal food webs can support land settlements. Wholly marine habitats continue to support life and learning under the existing construction rules.
