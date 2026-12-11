# Modern Earth settlement affiliations

Modern Earth starts with six civilizations and one intelligent species, Humans. A settlement has one governing civilization. Its residents can belong to several civilizations, particularly where one simulation region contains a border or counts people from nearby islands or coasts.

| Civilization | UN M49 regions combined | Settlements governed | Regions with affiliated residents | Affiliated residents in 2026 |
|---|---|---:|---:|---:|
| Americas | Americas (019) | 642 | 643 | 1,081,413,441 |
| Europe | Europe (150) | 391 | 421 | 789,761,448 |
| Africa | Africa (002) | 477 | 483 | 1,444,132,879 |
| West & Central Asia | Western Asia (145) and Central Asia (143) | 130 | 174 | 384,704,623 |
| South Asia | Southern Asia (034) | 115 | 139 | 2,095,293,964 |
| East Asia & Pacific | Eastern Asia (030), South-eastern Asia (035), and Oceania (009) | 412 | 441 | 2,505,372,041 |
| **World** | | **2,167** | **2,167 distinct regions** | **8,300,678,396** |

The census uses the European Commission’s GHS-POP 2020 population grid, scaled to the starter’s 2026 headcount. The source associates each populated pixel with its geographic group using Natural Earth map units and the UN M49 classification. Territories with their own ISO code use that code, including Greenland. Other map units use Natural Earth’s UN region and subregion. Where the two source coastlines differ, the nearest mapped shoreline vertex supplies the group for that pixel. This affects 74,618,154 of 7,840,952,947 source residents (0.95%).

The builder keeps two counts for each affiliation. The first covers only source pixels physically within the region. The second adds residents from nearby simulation-ocean regions to the nearest represented land region if its center falls within 350 km, following the original starter census. More distant simulation-ocean regions contribute no counts. Each inhabited settlement retains its existing total. The affiliation with the most local survey evidence among groups with at least one resident governs the settlement. When the region has no such local evidence, its largest contributing affiliation governs. A tie goes to the first affiliation in the table.

The builder distributes the existing integer headcount in proportion to the pooled counts. It first takes each group’s whole-number share, then assigns the remaining people in order of largest fractional remainder. Ties follow the same table order. This preserves all 8,192 regional totals, including 6,025 uninhabited regions. Of the 2,167 inhabited regions, 130 contain residents of two civilizations and two contain residents of three.

| Region | Governing civilization | Residents by affiliation |
|---:|---|---|
| 6011 · Atlantic coast near Laayoune | Africa | 424,317 Africa and 440,220 Europe |
| 5516 · Nubian Desert | Africa | 242,906 Africa and 5,450,301 West & Central Asia |
| 6793 · Eastern Balkans and Turkish Thrace | Europe | 2,626,145 Europe and 11,193,102 West & Central Asia |

The shared starter catalog stores each governing tag in `regional_societies`. The optional `regional_society_populations` list contains 134 records for the other affiliations. Each record stores a zero-based `region`, a one-based `society` tag, and a positive integer `individuals` headcount. Records are ordered by region then tag. Subtracting their headcounts from `regional_individuals[region]` yields the governing civilization’s population there. For a region without any records, its governing civilization accounts for the entire headcount.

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
