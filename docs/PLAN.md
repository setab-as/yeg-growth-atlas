# Plan: Edmonton growth and tax-per-hectare atlas, with the LRT on top

Status: **approved direction 2026-12-08** (descriptive atlas; the causal study is an optional appendix, §9).

## 1. What this project measures

Three measured (not causal) questions, all from free City of Edmonton open data:

1. **Tax value per hectare, 2012–2026.** How much assessed value, and property tax, each part of the city produces per hectare, and how that changed. Assessment is the actual tax base, so here it is the true quantity, not a stand-in for sale prices.
2. **Where new housing went, 2009–2026.** Each year, the share of the city's new dwelling units within 400 / 800 m of an LRT station, compared with those areas' share of land and of existing homes. By line, and before/after each opening.
3. **Valley Line West baseline, 2026.** A dated snapshot of the VLW corridor before it opens: dwellings, new units per year, value and tax per hectare, permits in the pipeline. Anyone can compare against it after opening.

Context: the City Plan targets 50% of new units from infill (interim 32% at a 1.25M population). The City's own 2025 net-new-dwellings report puts infill at 43% of growth that year and says nodes and corridors need a bigger share. This project adds what that report doesn't: **LRT station areas specifically, parcel-level, as a yearly series, on a public map.**

What it never claims: that the LRT *caused* any of it, or that high tax per hectare means an area is "profitable" (servicing costs aren't measured).

## 2. Data (checked live on data.edmonton.ca, 2026-12-08)

| Dataset | Socrata id | Years | Grain | Use |
|---|---|---|---|---|
| Property Assessment (Historical) | `qi6a-xuwt` | 2012–2025 (337k → 432k rows/yr) | account, lat/lon, lot size, zoning, tax class | value per ha; address points for geocoding |
| Property Assessment (Current Year) | `q7d6-ambg` | 2026 | account, lat/lon | latest year, VLW baseline |
| General Building Permits | `24uj-dj8v` | 2009–2026 | permit; address + neighbourhood, **no lat/lon** | `units_added` → new housing |
| Development Permits | `2ccn-pwtu` | 2015-01 → now (122k) | permit, lat/lon, address | pipeline; **also the labelled set for testing the geocoder** |
| Land Parcels (Point) | `dm3i-bp8w` | current | parcel | extra address points |
| LRT Stations and Stops | `fhxi-cnhe` | current, 54 stops | point | station rings |
| LRT Routes / Tracks | `rpjw-4jft` / `8r95-rjy4` | current | line | map |
| City boundary, neighbourhoods | `65fr-66s6` (boundary = union of 407 neighbourhoods) | current | polygon | hex clipping, labels |
| Historical tax rates | edmonton.ca PDFs (`COE_Historical_Tax_Rates.pdf`, yearly rate bylaws) | 2012–2026 | rate per tax class | assessed value → tax dollars |

Station opening dates and VLW stop locations aren't in the open data: `docs/STATIONS.md`, one row per stop, a source link per date. VLW stops and track come from the City's VLW project map (KML); NAIT/Blatchford Market and Blatchford Gate from OpenStreetMap.

## 3. Method

**Geography**
- Work in EPSG:3400 (NAD83 / Alberta 10-TM Forest) for distances and areas; EPSG:4326 only for export.
- H3 hexagons, resolution 9 (~0.1 km², ~170 m edge), clipped to the city boundary. Each hex gets: distance to nearest station, ring (0–400, 400–800, 800–1600, > 1600 m), nearest line, neighbourhood.
- **Per hectare** = per hectare of hex land area (gross). Gross is simple and comparable across years; note that it includes roads and parks.

**Value and tax per hectare**
- Sum assessed value by hex and year (all accounts, so condo units add up correctly).
- Tax = assessed value × that year's municipal rate for the account's tax class (handle mixed-class accounts with `assessment_class_pct_*`). Rates in `data/reference/tax_rates.csv`, complete for 2012–2026 (City PDFs, archived copies, and the 2020/2021 bylaw schedules). Municipal tax only.
- Exempt / non-taxable accounts: **changed in M4.** The open data has no exemption flag, so exempt property can't be removed. Tax is reported as "municipal tax at full rates (exemptions not removed)". Check against the City's own bylaw totals: computed $1.915B vs $1.706B levied in 2020 (+12.2%), $1.954B vs $1.725B in 2021 (+13.2%). The gap is mostly non-residential value on Urban Services (US) and Alternative Jurisdiction (AJ) zoning. Each hex carries `likely_exempt_share_2023` (share of 2023 value on US/AJ zoning); 88 hexes are over 50%.
- Real terms: values also in 2025 dollars (Alberta CPI, StatCan 18-10-0005-01), deflating assessment year N with CPI of N−1 (the valuation date).

**New housing**
- Building permits carry coordinates for most rows, but not all. Share of **units** on permits with coordinates (pull of 2026-12-08): 80–95% for 2009–2024, only **50% in 2025 and 48% in 2026**. Without filling them, recent growth would be undercounted by about half. (Earlier draft said the missing ones lean towards big projects; checked in M3, that's wrong for 2025–2026: missing permits average 2.3 units vs 5.2 for located ones, mostly single houses in new subdivisions. Across all years they average 3.6 vs 2.0.)
- Fill missing coordinates by matching to assessment address points (2012–2026 assessments, all years pooled). Methods, in order; each result records which one was used:
  1. exact address (house number + street);
  2. legal description (Plan / Block / Lot or Plan / Unit), normalised across the two spellings;
  3. same street, nearest house number (≤ 20 apart), with a letter suffix like `11204G` stripped;
  4. centroid of other assessment points on the same plan;
  5. neighbourhood centroid (flagged as approximate; not used for ring counts near stations without saying so).
- **Test without hand labels (rules fixed 2026-12-08, before the first run):**
  - Take permits that *do* have coordinates, hide them, geocode the address, measure the distance to the City's point.
  - **Tuning set:** building permits 2009–2018. Any rule changes (aliases, thresholds, method order) are made looking at this set only.
  - **Test set:** building permits 2019–2024, run **once** after tuning. Pass = **≥ 90% within 50 m** (all methods counted; a permit with no match counts as a miss). The result is reported whatever it is. If it fails, fixes are allowed but the first result stays in this file.
  - Known bias: permits that have coordinates were geocodable by the City, so they are easier than the ones without. So also report, for the permits *missing* coordinates, the share of units placed by each method; methods 4–5 are the weak ones.
- Report the building-permit match rate by year and by ring, and check that misses aren't concentrated near stations.
- **Geocoder result (M3, 2026-12-08):**
  - Tuning set 2009–2018: 96.3% within 50 m (n = 125,293). No rules were changed after this run.
  - **Test set 2019–2024, first and only run: 96.9% within 50 m (n = 85,110). Passed** (pass mark 90%). Exact-address matches: 98.3% within 50 m, median error 0.5 m. Legal description: 93.3%, median 2.5 m. Nearest house on same street: median 69 m. Same plan: median 60 m. Neighbourhood centroid: median 676 m. Raw result: `docs/geocoder_test.json`.
  - Permits missing coordinates (17,865 permits, 34,267 units): 88.3% of units placed by exact address, 7.1% by legal description, 4.0% by nearest house, 0.5% by plan, 0.1% by neighbourhood centroid; 10 permits (0 units) unplaced. So only 0.6% of those units sit on a weak placement (methods 4–5). In 2026, weak placements are 3% of all units.
  - Output: `data/processed/building_permits_located.parquet`, with `loc_method` = city / address / legal / near_house / plan / neighbourhood / none.
- **Demolitions:** permits record removed units as negative `units_added` (4,527 permits, −6,473 units, mostly "(99) Demolition"). Report gross and net units. Removals drop from about −400 to −670 a year (2009–2018) to −35 to −200 (2019–2024), the same year development permits halve, so the City's permit recording likely changed in 2019. Net units across 2018/2019 need that caveat.
- Units per hex per year; share of citywide new units within each ring, by year and line; compare with ring's share of land and of 2012 dwellings.

**M4 results (2026-12-08, descriptive)**
- City assessed value $143B (2012) → $239B (2026) nominal; in 2025 dollars $196B → $239B, flat-to-falling 2015–2024. Median built hex: −4.3% real value per hectare 2012→2026.
- Baselines: within 800 m of Capital/Metro stations lies 3.6% of the city's land and 10.0% of 2012 residential accounts; VLSE 2.2% / 5.5%; VLW 2.6% / 10.3%.
- Share of the city's new homes (gross) within 800 m, excluding the Downtown neighbourhood: Capital/Metro 1–7% a year before 2018, 9–16% in 2020, 2022, 2024–2026; VLSE 1–4% most years (4.8% in 2026); VLW 1–11%, mostly under its 10% share of homes. Year-to-year swings are large because a few big projects dominate.
- Outputs: `data/processed/hex_year.parquet`, `outputs/ring_shares.csv`, `outputs/citywide_by_year.csv`, `outputs/yeg_growth_atlas.gpkg` (ArcGIS-ready; see `docs/MAP_GUIDE.md`).
- M6 changes: Avnil builds the map in ArcGIS Pro from the GeoPackage, following `docs/MAP_GUIDE.md`.

**VLW baseline**
- Corridor = 800 m around VLW stops. 2026 snapshot: accounts, residential units (from assessment), value and tax per ha, units added 2009–2026 by year, development permits approved but not built. Saved as a dated CSV + GeoJSON and a section of the write-up.
- **Done in M5 (2026-12-08), with changes:**
  - Stop areas are nearest-stop cells cut to 800 m, so they don't overlap.
  - A "stops beyond existing lines" row covers the 13 stops west of 116 Street; the downtown stops already sit in existing-line catchments.
  - "Approved but not built" can't be told from open data, so the pipeline is *approved development permits for new residential buildings, 2023–2026*. Homes are read from the permit description.
  - Adds age of homes (`year_built`).
  - Results and caveats are in `docs/VLW_BASELINE.md`.

## 4. Outputs

- **ArcGIS Online web map**
  - Hex layer: tax per hectare (2026, and change 2012→2026), sequential ramp; optional 3D extrusion.
  - Hex layer: new units per hectare, time slider by year 2009–2026.
  - LRT: Capital and Metro (solid), VLSE (solid, "opened Nov 2023"), VLW (dashed, "under construction"); stations with 400 / 800 m rings.
  - VLW corridor baseline layer with pop-ups.
  - Every pop-up and caption: "measured, not caused".
- **Dashboard or StoryMap**: map + the yearly "share of new units near LRT" chart + City Plan target line + VLW baseline numbers.
- `docs/WRITEUP.md`: what was measured, method, geocoder accuracy, limits.
- Repo: tested package, reproducible pull → build → export.

## 5. Risks and handling

| Risk | Handling |
|---|---|
| Building permits have no coordinates | Address geocoder, tested on development permits; match rate reported by year/ring |
| Lot size missing or odd for condos | Aggregate to hexes, divide by hex area, not lot size |
| Tax class changes / mixed-use accounts | Use per-class percentages; unit test the split |
| Tax rates only in PDFs | Small hand-typed CSV from the City's published rate table, with source and page; checked against one real tax bill example from the City's tax breakdown page |
| Permit ≠ completed unit | Report as "units permitted"; cross-check with new accounts appearing in later assessment years |
| Data revisions (datasets update daily) | Save each pull with its date; the write-up cites the pull date |
| Hex edge effects / small numbers | Mask hexes with < 3 permits in the units layer; show counts in pop-ups |
| Gross vs net land area | Stated in captions; net (parcels only) as a robustness number if parcel polygons are available |

## 6. Milestones

| # | Step | Done when |
|---|---|---|
| M0 (done) | Plan approved; repo set up | This plan approved; GitHub repo created; first commit |
| M1 (done) | Data pull | `scripts/pull.py` caches every dataset with pull date; row counts per year in `docs/DATA.md`; `STATIONS.md` and tax-rate CSV with sources |
| M2 (done) | Geography | H3 grid clipped to city, rings, station/line attributes; tests |
| M3 (done) | Geocoder | Address normaliser + matcher; accuracy on development permits meets the pre-set threshold; building-permit match rate by year/ring |
| M4 (done) | Measures | Value/tax per ha by hex-year; units by hex-year; ring shares by year/line; tests with small synthetic tables |
| M5 (done) | VLW baseline | Dated CSV + GeoJSON + write-up section (`docs/VLW_BASELINE.md`) |
| M6 | Map | ArcGIS Online map + Dashboard/StoryMap, captions with caveats |
| M7 | Write-up | `WRITEUP.md`, README status, links |

## 7. Repo layout

```
yeg-growth-atlas/
  pyproject.toml          # package yeg_growth_atlas, Python ≥3.11
  README.md
  docs/  PLAN.md  DATA.md  STATIONS.md  PRIOR_WORK.md  WRITEUP.md
  data/reference/         # small hand-typed CSVs that ARE committed: tax_rates.csv, stations.csv
  src/yeg_growth_atlas/
    opendata.py           # SODA pulls with paging + caching (network)
    addresses.py          # address normalisation (pure)
    geocode.py            # matching permits to address points (pure, given tables)
    hexes.py              # H3 grid, rings, distances (pure)
    measures.py           # value/tax per ha, unit counts, ring shares (pure)
    baseline.py           # VLW corridor snapshot
    export.py             # GeoJSON/CSV for ArcGIS Online
  scripts/                # pull.py, build.py, export.py: thin CLIs
  tests/                  # offline, synthetic tables
  data/raw  data/processed  outputs/   # gitignored
```

Stack: pandas, geopandas, shapely, pyproj, h3, rapidfuzz, requests, pytest. ArcGIS Online by upload (GeoJSON / CSV); `arcgis` Python API only if publishing is repeated often.

## 8. Prior work to check (fill `PRIOR_WORK.md` in M1)

- City of Edmonton: annual net-new-dwellings / growth monitoring reports; property assessment heat map (total values, not per hectare); historical tax rates.
- Tax-per-acre "value per acre" studies elsewhere (Urban3 and similar). No Edmonton per-hectare study found in a first search; check again.

## 9. Not included, maybe later: cost of servicing land

Tax per hectare is revenue only. The City publishes no servicing cost per property, so the atlas doesn't net costs off and never calls tax per hectare a return.

If added later (decided 2026-12-08 to leave it out for now):
- **Sources found in City open data:**
  - Road Network (`9j8t-zm52`, current)
  - Curb and Sidewalk (`4feb-tv8p`, last updated 2021)
  - LED Streetlights (map view `9xmi-y7kn`)
  - Drainage pipe segments (`bh8y-pn5j`)
- **What's tax-funded:** water mains are EPCOR's and not in City open data. Water, sewer and drainage are paid from utility rates, not property tax. So compare tax only with roads, sidewalks, streetlights, alleys and parks.
- **Step 1:** physical amounts per hectare and per $1,000 of tax (lane-km, sidewalk km, streetlights).
- **Step 2 (optional):** rough yearly renewal cost from City asset replacement values and lifespans, if published, labelled as an estimate.
- **Never covered:** police, fire, transit and other services can't be tied to land.

## 10. Optional appendix: causal study

Kept from the earlier draft, only if the atlas is done and there's time: event study of units near Valley Line SE stops vs future VLW stops, pre-registered in `docs/PREREG.md` before looking at post-2015 data near VLSE, with randomization inference over placebo station sets. Until then, the atlas reports VLSE-area numbers descriptively and says so.
