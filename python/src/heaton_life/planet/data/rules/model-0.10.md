# Model 0.10.0 · Volcanic carbon and rock weathering

The atmosphere starts at a shared reference of 280 parts per million of carbon dioxide (ppm). Each dated opening keeps its surveyed temperature at that reference. These concentrations are a scenario scale. The initial value and its later trajectory do not come from historical measurements.

Volcanoes add CO₂ at 420 ppm per million years times the planet's geological activity setting. Chemical weathering on exposed land removes it. Removal increases with temperature, the fraction of water that is liquid, and atmospheric CO₂. In a frozen climate the sink weakens while volcanism can continue. As ice melts, more land can weather and the sink strengthens. A world with no water or no above-water land has no continental weathering. Seafloor weathering, shifting continents and industrial emissions are outside this rule.

For each land region, multiply its liquid-water fraction by its water supply and by an exponential temperature factor. Water supply is the global water inventory divided by 0.1 km, capped at one. The temperature factor is exp((T − 288 K) / 20 K), with the exponent limited to −3 through 0. Ocean regions contribute zero. Average these values over all equal-area regions and divide by 0.2247650908452794. Weathering removes 420 times this factor times (CO₂ / 280)^0.35 ppm per million years.

Over an integration interval of t million years, the next concentration is (C + t × volcanic supply) / (1 + t × weathering removal / C). Concentration is limited to 1 through 1,000,000 ppm. Each doubling adds 4 K to surface temperature relative to the opening. Ice still follows the existing temperature rule.

New worlds use this cycle from their starting age. Turning it on for an older save records the age on that branch and starts there at 280 ppm. Replaying earlier ages preserves their original climate.
