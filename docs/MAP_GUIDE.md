# Map guide: building the atlas in ArcGIS Pro

Everything the map needs is in one file, `outputs/yeg_growth_atlas.gpkg` (about 60 MB, not in git). Rebuild it with:

```powershell
python scripts/build_measures.py
python scripts/vlw_baseline.py
python scripts/export_arcgis.py
python scripts/make_charts.py   # StoryMap chart images in outputs/charts/
```

In ArcGIS Pro: **Catalog → Add Folder Connection** to the `outputs` folder, expand the GeoPackage, and drag layers onto the map. Pro reads GeoPackage directly. To edit or share, first run **Feature Class to Geodatabase** into the project's .gdb.

All layers are in EPSG:4326 (WGS84). Set the map's coordinate system to **NAD83 Alberta 10-TM (Forest)** (EPSG:3400, the one used for all distances here) so hexagons and rings aren't stretched.

## Layers

| Layer | Type | What it is |
|---|---|---|
| `boundary` | polygon | City of Edmonton outline (union of the 407 current neighbourhoods) |
| `lines` | line | LRT lines: Capital, Metro, Valley Line SE (`status` = open) and Valley Line West (`status` = under_construction) |
| `stations` | point | 47 station rows (46 stations; Churchill is on two lines). `line`, `opened`, `status`, `line_label`, `loc_source` |
| `station_rings` | polygon | 400 m and 800 m buffers around each line group, dissolved. `group`, `line_label`, `within_m` |
| `hexes` | polygon | 7,795 H3 hexagons (~10 ha) with summary fields (below). One row per hexagon |
| `hex_year` | polygon | One row per hexagon × year with data (2009–2026), for the time slider |
| `permits` | point | 90,419 building permits that add or remove homes. `units` (negative = demolition) |
| `vlw_baseline` | polygon | The 16 Valley Line West stop areas (800 m, nearest stop) with the 2026 baseline fields. Field meanings in `docs/VLW_BASELINE.md` |

### `hexes` fields

| Field | Meaning |
|---|---|
| `area_ha` | Land area of the (clipped) hexagon in hectares |
| `small_edge_cell` | 1 if under 2 ha (sliver at the city edge). Per-hectare values there are unstable: filter them out (`small_edge_cell = 0`) |
| `neighbourhood`, `planning_district` | Where the hexagon's centre falls |
| `dist_capital_metro`, `dist_vlse`, `dist_vlw`, `dist_open` | Metres from the hexagon centre to the nearest station of that group (`open` = Capital, Metro or VLSE) |
| `ring_*` | Distance band: `0-400`, `400-800`, `800-1600`, `>1600` |
| `value_per_ha_2012`, `value_per_ha_2026` | Total assessed value per hectare, in that year's dollars |
| `value_real_per_ha_2012` | 2012 value per hectare in 2025 dollars (Alberta CPI) |
| `value_real_chg_pct_2012_2026` | % change in real value per hectare, 2012 → 2026. Blank where the hexagon was essentially unbuilt in 2012 (< $100k/ha) |
| `tax_full_rate_per_ha_2026` | Municipal property tax per hectare at 2026 rates, **exemptions not removed** (see caveats) |
| `likely_exempt_share_2023` | Share of the hexagon's 2023 value on Urban Services or Alternative Jurisdiction zoning (hospitals, schools, government, federal/provincial land). High values mean the tax field overstates what is actually paid |
| `accounts_2026` | Number of assessment accounts (a condo unit is one account; a rental apartment building is one account) |
| `units_gross_2009_2015`, `units_gross_2016_2026` | New homes permitted before and since Valley Line SE construction started |
| `units_net_2009_2026` | New homes minus demolished homes |
| `units_gross_per_ha_2016_2026` | New homes per hectare since 2016 |

### `hex_year` fields

`year`, `year_date` (1 January of that year, for the time slider), `value_per_ha`, `value_real_per_ha`, `tax_full_rate`, `tax_full_rate_per_ha`, `units_gross`, `units_removed`, `units_net`, `units_gross_per_ha`, `n_permits`, `n_accounts`.

Assessment years run 2012–2026 (year N values the property on July 1 of N−1). Permit years run 2009–2026. Before 2012, value fields are empty.

## Suggested maps

**1. Tax value per hectare (main map).**
- Layer `hexes`, definition query `small_edge_cell = 0`.
- Symbology: Graduated Colors on `value_per_ha_2026` (or `tax_full_rate_per_ha_2026`), method **Quantile** with 7 classes. The values are very skewed: WEM, Downtown and the U of A are 10–40× the median. A single-hue sequential ramp (light to dark). Outline: none.
- Optional: in a Local Scene, extrude by the same field to get the "value per acre" skyline look.
- Put `lines` and `stations` on top.

**2. New homes over time (time slider).**
- Layer `hex_year`, definition query `units_gross > 0`.
- Symbology: Graduated Colors on `units_gross_per_ha`, Quantile.
- Layer Properties → **Time** → Layer Time: *Each feature has a single time field*, field `year_date`, time step **1 year**. Then the Time tab on the ribbon gives the slider. Set the span to 1 year so each frame shows one year.
- Alternative: `permits` points sized by `units`, same time settings, to show individual projects.

**3. Change since 2012.** `hexes`, `value_real_chg_pct_2012_2026`, **diverging** ramp centred on 0 (Manual Interval breaks, e.g. −50, −20, −5, 5, 20, 50, 100), so colour means above or below 2012 in real dollars.

**4. Valley Line West baseline.** Layer `vlw_baseline`, Graduated Colors on `residential_accounts_per_ha` or `units_gross_2016_2026`. Hatch or outline stops where `share_within_800m_of_open_line` > 0.5 (downtown, already served). Pop-ups: `units_gross_2024_2026`, `dp_dwellings_stated_2023_2026`, `res_built_1960_1979_share`.

**LRT styling.**
- `lines`: solid for `status = open`, dashed for `under_construction` (Symbology → Unique Values on `status`).
- `station_rings`: hollow fill, thin outline, filter `within_m = 800` (and optionally 400).
- `stations`: label with `station_name`.

**Tables for charts** (in `outputs/`):
- `ring_shares.csv`: share of the city's new homes within 400/800 m of each line group, by year (`measure` = `new_units_gross` or `new_units_gross_excl_downtown`), plus baselines: share of land (`land_area_ha`) and of 2012 homes (`residential_accounts_2012`).
- `citywide_by_year.csv`: city totals per year, including the City's own published tax totals for 2020 and 2021 as a check.

## Publish online and build the StoryMap

Pro → ArcGIS Online → StoryMap. The data never needs to go through GitHub.

**Before you start**
- Sign in to ArcGIS Pro with the ArcGIS Online account you'll publish from (top right of Pro). A U of A or class account works if it has publisher rights. Making items **public** may be turned off by the organization's admin. If so, share to the organization and ask the admin or instructor.
- Hosted layers use a small amount of storage credits. About 60 MB of data should be fine, but check your account's credits.

**1. Prepare in Pro**
- Copy the layers you'll publish into the project geodatabase (**Feature Class to Geodatabase**), so the GeoPackage stays a clean rebuildable output.
- Give fields readable aliases (Fields view), e.g. `value_per_ha_2026` → "Assessed value per ha (2026)".
- Set pop-ups (right-click layer → Configure Pop-ups) and put the caveats below in each map's description.
- One map per story section works best:
  - **Value**: map 1
  - **Growth over time**: map 2, time-enabled
  - **Change**: map 3
  - **VLW baseline**: map 4
  - The LRT layers go in every map.

**2. Share from Pro**
- For each map: **Share** tab → **Web Map**. This publishes the map and its layers as hosted feature layers.
- Fill in summary, tags and the sources line. Set sharing to Everyone, or to your organization.
- Click **Analyze** first and fix any errors. Warnings like "layer is not time-aware in web" are worth reading.
- Time settings on `hex_year` and `permits` carry over, so the web map gets a time slider.
- To reuse one layer in several maps, publish it once with **Share As Web Layer** (Feature layer). Then add it to the other web maps in ArcGIS Online's Map Viewer instead of publishing it again.

**3. Check in ArcGIS Online**
- Open each web map in Map Viewer.
- Check symbology, pop-ups, time slider and legend.
- Set the starting extent to Edmonton.

**4. Build the StoryMap**
- In ArcGIS Online: app launcher → **ArcGIS StoryMaps** → New story.
- Add each web map as a **Map** block.
- Use a **Sidecar** (map fixed, text scrolling past it) for the main sections.
- Use a **Swipe** for 2012 vs 2026.

**Suggested outline**

| Section | Content | Uses |
|---|---|---|
| 1. Intro | What the atlas measures and what it doesn't (descriptive, not causal) | Text, city overview map |
| 2. Where the value is | Value per hectare; downtown, WEM and the U of A stand out | Map 1 (2D or the 3D scene) |
| 3. Has it grown? | Real value per hectare 2012 → 2026 is flat-to-falling for the median hexagon | Map 3, or a swipe 2012 vs 2026 |
| 4. Where new homes go | Time slider of new homes 2009–2026 | Map 2 |
| 5. Near the LRT? | Share of new homes within 800 m of each line vs its share of land and homes | Chart from `ring_shares.csv` (image) + map with rings |
| 6. Valley Line West before it opens | Stop-by-stop baseline, pipeline projects | Map 4 + table from `docs/VLW_BASELINE.md` |
| 7. Limits and sources | Caveats below, data sources, link to the GitHub repo | Text |

For charts, insert the images from `outputs/charts/` (made by `scripts/make_charts.py`):
- `1_new_homes_near_lines.png`: section 5
- `2_city_value_over_time.png`: section 3
- `3_vlw_stops.png`: section 6
- `4_city_units_by_year.png`: section 4

You can also build a chart in Pro (right-click layer → Create Chart) and screenshot it.

## Caveats to put on the map

Copy these into the map description or pop-ups:

- **About these numbers.** They describe where value and new homes are and how they have changed. They don't show that the LRT caused any of it.
- **Tax per hectare uses full rates.** The open data includes tax-exempt property: under Alberta's Municipal Government Act s.362(1), Crown land, university land used for education (other than student residences) and public hospitals pay no municipal property tax. City-wide, the computed tax is 12–13% above what the City actually levied in 2020 and 2021. Areas like the University of Alberta look higher than they really pay. Federal and provincial land pays the City a grant in lieu of taxes instead, which isn't counted here. See `likely_exempt_share_2023`, and `docs/PRIOR_WORK.md` for sources.
- **Servicing costs are not included.** Tax per hectare is revenue only. It doesn't subtract what the City spends on the roads, sidewalks, streetlights and services that the land needs, so it isn't net return or profit.
- **"Units" are homes approved on building permits.** Some may not be built yet. Demolitions are negative.
- **Permit records change in 2019.** Recorded demolitions and development-permit counts drop sharply from 2019, so be careful comparing across 2018/2019.
- **Overlaps.** Downtown is within 800 m of all three line groups, so the line shares overlap there. `ring_shares.csv` also has a version without the Downtown neighbourhood.
- **Hexagon edges.** Gross land area includes roads and parks. Small edge hexagons are flagged.

Sources: City of Edmonton Open Data (Open Government Licence – Edmonton); City tax-rate bylaws; Statistics Canada Table 18-10-0005-01; OpenStreetMap contributors (ODbL).
