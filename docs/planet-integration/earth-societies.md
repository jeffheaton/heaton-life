# Modern Earth settlement affiliations

The six labels are starting groups for the simulator. They use geographic statistical areas as a reproducible way to initialize the 2026 scenario. Membership belongs to each settlement. All residents in this survey still belong to the existing Humans species.

| Affiliation | UN M49 regions combined | Inhabited cells | 2026 opening residents |
|---|---|---:|---:|
| Americas | Americas (019) | 642 | 1,081,413,314 |
| Europe | Europe (150) | 391 | 789,784,120 |
| Africa | Africa (002) | 475 | 1,443,343,237 |
| West & Central Asia | Western Asia (145) and Central Asia (143) | 132 | 382,807,476 |
| South Asia | Southern Asia (034) | 115 | 2,096,605,828 |
| East Asia & Pacific | Eastern Asia (030), South-eastern Asia (035), and Oceania (009) | 412 | 2,506,724,421 |
| **Total** | | **2,167** | **8,300,678,396** |

The original Modern Earth survey placed people using the European Commission's GHS-POP 2020 grid and set the overall population to the starter's 2026 headcount. This assignment retains the same cell populations and centers. The builder intersects population raster pixels with land mapped at 1:10 million, assigning the person-weighted plurality in each inhabited cell after coastal redistribution. One simulation cell can straddle two geographic regions. Such a cell has one affiliation for its whole settlement. The table therefore counts people in the resulting game settlements.

Natural Earth map units identify territories such as Greenland separately. Each unit with a recognized ISO code uses the UN geographic group. A map unit without a matching code uses Natural Earth's own UN region and subregion attributes. Resident pixels outside all mapped polygons are assigned to the closest mapped shoreline vertex in spherical distance: 74,618,154 out of 7,840,952,947 source residents (0.95%). To reproduce the starter's sub-grid island and coastal treatment, population in a simulation ocean cell moves to the nearest represented land cell within 350 km; more distant ocean cells are excluded. The builder picks the most populous affiliation only after these contributions are added. In the event of an exact tie the first affiliation in the table wins. Uninhabited cells have no affiliation.

## Rebuilding

Download the [GHS-POP 2020 30 arc-second WGS84 data](https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_POP_GLOBE_R2023A/GHS_POP_E2020_GLOBE_R2023A_4326_30ss/V1-0/GHS_POP_E2020_GLOBE_R2023A_4326_30ss_V1_0.zip), extract its TIFF, download the [Natural Earth 5.1.1 map-units archive](https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_0_map_units.zip), and save the [UN M49 page](https://unstats.un.org/unsd/methodology/m49/) to disk as HTML (including its English geographic regions table). The script uses these source files locally. The completed catalog is embedded in the native libraries and the game.

| Input | SHA-256 used for this bake |
|---|---|
| GHS-POP 2020 TIFF | `630f8b250246bdb9b49e2e1e7b72d572cba9e30d1d53998a13015161c4735e43` |
| Natural Earth map units ZIP | `45bebe2aaf8bf42b9daf4428594925bcb11eabd32fe9dc6e0acf681438053eb5` |
| UN M49 HTML, December 4, 2026 | `4d5cabcb10ad9ef184553b5e64c0a34ba8deeb20dab2e02cd0be3599b93bb01d` |

Run the following from the library root with NumPy, Rasterio, Fiona, Shapely 2, and SciPy available to a build-time Python interpreter. Use the output path shown to update the shared catalog in place.

```sh
python python/tools/build_earth_societies.py \
  --catalog python/src/heaton_life/planet/data/earths.json \
  --population GHS_POP_E2020_GLOBE_R2023A_4326_30ss_V1_0.tif \
  --map-units ne_10m_admin_0_map_units.zip \
  --m49 m49.html \
  --output python/src/heaton_life/planet/data/earths.json
```

GHS-POP R2023A is produced by the European Commission, Joint Research Centre, and credited in the original [population dataset record](https://doi.org/10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE). Natural Earth geometry is [public domain](https://www.naturalearthdata.com/about/terms-of-use/). Geographic groupings follow the [United Nations Statistics Division M49 classification](https://unstats.un.org/unsd/methodology/m49/).
