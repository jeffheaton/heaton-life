# Heaton Life planet data credits

These credits cover the five worlds in **Earth’s History**. The source dates vary by dataset. The starting conditions combine observations, reconstructions, and simulation assumptions. Credits identify the sources. They do not imply endorsement of Heaton Life.

## Five Earths from orbit

Each world opens on a dated surface with a living ecosystem. The planet clock shows time since Earth formed. The catalog label gives the geological date relative to today. You can continue each world independently under the normal simulation rules.

| World | Geological date | Planet clock | Mean surface temperature at opening | Exposed land on the simulation grid |
| --- | --- | --- | --- | --- |
| Snowball Earth | Marinoan glaciation, 640 million years ago | 3.90 billion years | −13.1 °C | 17.9% |
| Earth 1 · Pangaea | Early Triassic, 250 million years ago | 4.29 billion years | 28.5 °C | 29.8% |
| Earth 2 · Age of Dinosaurs | Late Jurassic, 150 million years ago | 4.39 billion years | 24.5 °C | 32.4% |
| Earth 3 · Early Modern Geography | Early Miocene, 20 million years ago | 4.52 billion years | 24.1 °C | 31.8% |
| Modern Earth · 2026 | 2026 | 4.54 billion years | 14.8 °C | 29.4% |

**Snowball Earth.** Ice stretches into the tropics during the late Cryogenian. Look for bacteria, archaea, algae and grazing protists sheltering in the ocean. The opening represents one possible distribution of glacial refuges. Fossils from the late Marinoan include algae in marine deposits in what is now South China. The model starts about five million years before the end of the glaciation and evolves freely from there. [Marine refuges during the Marinoan](https://doi.org/10.1038/s41467-023-37172-x)

**Pangaea.** Look for one large landmass wrapped around the Tethys embayment and a wide expanse of Panthalassa Ocean opposite it. Two million years after the end-Permian extinction, plants and animals were still recovering. Their starting abundances are lower here than in the other worlds. [Early Triassic ecology](https://doi.org/10.1126/science.1224126)

**Jurassic Earth.** The Atlantic is opening between North America and Africa. South America and Africa still belong to the southern continental group. The producer and consumer communities stand in for vegetation, other photosynthetic life and their food webs, including the era's dinosaur-dominated ecosystems.

**Early modern geography.** By 20 million years ago, India was joined to Asia, Australia was separate from Antarctica and the Atlantic had much of its familiar outline. A seaway still separated the Americas, and water exchange between the Mediterranean and Indian Ocean was declining. We compared 25 reconstruction slices spaced five million years apart from 120 million years ago to today. Our reference for a familiar outline is 70% of the combined ancient and modern land footprint occupying the same regions. The overlap rose from 63.3% at 30 million years ago to 67.9% at 25 million, 70.7% at 20 million and 75.7% at 15 million. Twenty million years is the earliest sampled date to meet that design choice. The exact answer depends on the map resolution and what an observer considers recognizable. [Early Miocene geography](https://www.sciencedirect.com/science/article/pii/S0031018222005533) · [Evidence from the ancient Tethys passage](https://pmc.ncbi.nlm.nih.gov/articles/PMC6586870/)

**Modern Earth · 2026.** The opening represents 21 species across 12 biological groups. Humans are the intelligent species. Six civilizations share a world with Level 9 Digital technology. The app calculates future populations, technology, and conflicts with the same rules as on other planets.

## Modern Earth sources and adaptations

### People and settlements

The 2026 population is a **projection**. We distribute the [United Nations midyear total](https://population.un.org/dataportal/data/indicators/49/locations/900/start/2025/end/2026/table) of 8,300,678,396 people over the 2,167 inhabited regions using the spatial pattern from 2020. Each settlement represents the population of a whole region. Its marker can stand for many towns, cities, and rural communities.

We combined the 30 arc-second WGS84 population grid into equal-area regions. Some inhabited coasts and islands fall in regions classed as ocean. We assigned their residents to the closest represented land within 350 km where possible. This retained about 99.46% of the source population before scaling to the 2026 total.

- Marcello Schiavina, Sergio Freire, Alessandra Carioli, and Kytt MacManus (2023), [GHS-POP R2023A](https://doi.org/10.2905/2ff68a52-5b5b-4a22-8f40-c41da8332cfe). European Commission, Joint Research Centre. © European Union. We distribute the adapted settlement data under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). [Source and reuse terms](https://human-settlement.emergency.copernicus.eu/faq.php)
- M. Pesaresi and colleagues (2024), [Advances on the Global Human Settlement Layer by joint assessment of Earth Observation and population survey data](https://doi.org/10.1080/17538947.2024.2390454), *International Journal of Digital Earth*, 17(1). This paper describes the methods and limitations of the population dataset.

We used [Natural Earth map units](https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_0_map_units.zip) and the [UN M49 geographic classification](https://unstats.un.org/unsd/methodology/m49/) to group the starting population into six civilizations. These are fictional groupings for the simulation. A settlement has one governing civilization, though its residents may belong to several. [How the population was allocated](https://github.com/jeffheaton/heaton-life/blob/main/docs/planet-integration/earth-societies.md)

### Night lights and climate

**Lights.** The geographic pattern within each region comes from NASA Earth Observatory's [2016 grayscale Black Marble composite](https://science.nasa.gov/earth/earth-observatory/earth-at-night/maps/) using Suomi NPP VIIRS observations. The renderer combines the adapted image with local settlement activity and power availability. As the world advances, the simulation has more influence on where the lights appear. The map cannot tell you whether an individual building had power in 2026.

**Temperature and ice.** NCEP–DOE Reanalysis 2 data provided by the [NOAA Physical Sciences Laboratory, Boulder, Colorado, USA](https://psl.noaa.gov/data/gridded/data.ncep.reanalysis2.html) supply the 1991–2020 near-surface temperature pattern. We weighted monthly means by days, averaged them over each region, and adjusted the global mean to 14.8 °C, an approximate [Copernicus ERA5 reference for 2020](https://climate.copernicus.eu/esotc/2020/temperature). The simulation derives snow and sea ice from local temperature and water. The ice represents a typical annual climate.

**Carbon dioxide.** The starting concentration of 424.68 ppm uses the preliminary August 2026 global marine surface mean published November 19, 2026. X. Lan, P. Tans, and K. W. Thoning, [Trends in globally averaged CO₂](https://doi.org/10.15138/9N0H-ZH07), NOAA Global Monitoring Laboratory. [Observation series](https://gml.noaa.gov/ccgg/trends/global.html)

## Terrain, ecosystems, and ancient climates

- **Marinoan geography and climate.** The outlines come from the 640-million-year slice of the Merdith et al. plate reconstruction, retrieved from GPlates. Absolute longitude, ancient shorelines, surface temperatures and the extent of open water are uncertain. We assign illustrative heights and depths to the reconstructed outlines and use the same relief to build both the simulation grid and the detailed globe. Some tropical ocean regions retain access to liquid water beneath the ice. The climate offset and low biomass are scenario inputs. [Plate reconstruction](https://doi.org/10.1016/j.earscirev.2020.103477) · [Source dataset](https://doi.org/10.5281/zenodo.10346400) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

- **Land and water.** Christopher R. Scotese and Nicky M. Wright, *PALEOMAP Paleodigital Elevation Models for the Phanerozoic*, version 2. We resampled the original 1° global elevations and bathymetry for 250, 150, 20 and 0 million years ago into 64 latitude bands and 128 longitude sectors. The resulting 8,192 equal-area regions each represent about 62,300 km². At coasts, the conversion averages only the elevations on the predominant side of the shoreline. It retains narrow islands when at least one fifth of a region contains source land and other represented land lies more than 300 km away. Small islands, narrow waterways and mountain peaks can still disappear or widen. The 64 × 128 regional grid supplies the simulation, including the land fractions listed above. Derived relief is distributed under Creative Commons Attribution 4.0 International. [Source archive](https://doi.org/10.5281/zenodo.5460860) · [Authors' methods](https://www.earthbyte.org/paleodem-resource-scotese-and-wright-2018/) · [License](https://creativecommons.org/licenses/by/4.0/)

- **Ancient globe terrain.** The three prehistoric globes draw their relief from the six-arc-minute edition of the same PALEOMAP dataset. Scotese and Wright label the reconstructions 250, 150 and 20 Ma in the filenames. The internal ages are 252 Ma (Permian–Triassic boundary), 148.6 Ma (Late Jurassic), and 19.5 Ma (Early Miocene). These are reconstructions of land elevation and seafloor depth relative to sea level in each era. Their 0.1° spacing corresponds to roughly 11 km at the equator. The original elevations use discrete contour levels, and ancient shores have greater uncertainty than the pixel spacing suggests. We center the source grid on 3,600 × 1,800 pixels, interpolate inconsistent duplicate dateline values from adjacent longitudes, and give each end of the polar axis a single elevation. The small portraits use median elevations from the same terrain. [Scotese & Wright, PALEOMAP PaleoDEMs v2](https://doi.org/10.5281/zenodo.5460860) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

- **Modern globe terrain.** NOAA National Centers for Environmental Information (2022), *ETOPO 2022 15 Arc-Second Global Relief Model*, accessed November 26, 2026. The modern globe uses the 60 arc-second ice-surface GeoTIFF, including seafloor depths. Elevations are measured in meters relative to the EGM2008 geoid. For each pixel of the 4,096 × 2,048 display map we take the median of the source samples inside it. The same operation produces a small catalog map. The simulator continues to calculate conditions on its 8,192 regions. [NOAA dataset](https://doi.org/10.25921/fd45-gt74) · [60 arc-second GeoTIFF](https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2022/data/60s/60s_surface_elev_gtif/ETOPO_2022_v1_60s_N90W180_surface.tif)

- **Modern below-sea-level basins.** The ocean can flood a dry depression when it reaches the lowest pass connecting that depression to open water. We compute this threshold from the global survey. We use the present-day ocean and lake outlines from Natural Earth to preserve mapped waters inside below-sea-level basins. These outlines identify inland water in the modern opening. [Ocean v5.1.1](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-ocean/) · [Lakes v5.0.0](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-lakes/) · [Public domain terms](https://www.naturalearthdata.com/about/terms-of-use/)

- **Vegetation and food webs.** Elaine Matthews (1983), NASA Goddard Institute for Space Studies, [Global Distribution of Vegetation at 1° × 1° Resolution](https://data.giss.nasa.gov/landuse/vegeem.html). We converted broad vegetation classes into relative standing plant biomass and averaged them by area. Ancient ecosystems use illustrative estimates based on shelves, latitude, distance inland, and elevation. The opening species represent a sample of the different roles organisms play in each ecosystem.

- **Ancient climate and sunlight.** The Triassic, Jurassic, and Miocene starting temperatures use rounded geological-stage medians from [Emily J. Judd and colleagues’ PhanDA reconstruction](https://doi.org/10.1126/science.adk3705). The earlier Sun is dimmer under [Gough’s solar luminosity approximation](https://doi.org/10.1007/BF00151270). The starting temperature includes an estimated greenhouse effect. Volcanoes and weathering influence subsequent CO₂ levels on all planets.

## Source file checksums

| Input | SHA-256 |
| --- | --- |
| PaleoDEM ZIP | `db43e6261411ff468c9030ca240778a73f224bf34bf8186c735477e41454c873` |
| GHS-POP TIFF | `630f8b250246bdb9b49e2e1e7b72d572cba9e30d1d53998a13015161c4735e43` |
| GISS vegetation gzip | `366c8129eb3821b2901699542bd7ab9c7cd556fea72b935a9d1f14b03fcb10b0` |

The ETOPO 60 arc-second GeoTIFF has SHA-256 `9d27d4b8ea8e76977e2988bca667d7c8fa68b927355feffcddd6b4875a7fd08e`. The [Natural Earth ocean ZIP](https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_ocean.zip) has SHA-256 `db626fcd5d50b096b156c78a2cc95011b39f32a61b4e47d147e3f7a77b8b2719` and the [lakes ZIP](https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_lakes.zip) has SHA-256 `0803a06f9c3cb4671d89b68c48b142aad9366ba40f665245e12a913fbc61722a`.
