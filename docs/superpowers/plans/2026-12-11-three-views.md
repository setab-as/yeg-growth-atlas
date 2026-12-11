# Three views, tax per metre of road, clearer Valley Line West: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut the web map to three views (Value, New homes, Valley Line West), add a neighbourhood-only *Tax per metre of road* measure to Value, and redraw Valley Line West as sized stop points with labels and a ranked list.

**Architecture:** A new pure module `roads.py` filters the City's Road Network to City-maintained roads and alleys and measures their length per polygon; `build_neighbourhoods.py` adds road metres and tax per metre to `neighbourhoods.gpkg`; `export_web.py` ships them plus a new `vlw_stops.geojson` (stop points joined to the baseline); `web/app.js` drops the Change view and draws the new measure and the VLW points/list.

**Tech Stack:** Python 3.11 (pandas, geopandas, shapely), pytest, MapLibre GL JS 4.7.1, plain HTML/CSS.

**Spec:** `docs/superpowers/specs/2026-12-11-three-views-design.md`

## Global Constraints

- Run Python as `C:/venvs/yga/Scripts/python.exe` (bash: `/c/venvs/yga/Scripts/python.exe`), `PYTHONIOENCODING=utf-8`.
- Distances and lengths in EPSG:3400 (`hexes.CRS_METRIC`); EPSG:4326 only for input lat/lon and GeoJSON.
- Roads counted: `centerline_type` in {"Road", "Alley"} AND `responsible_party_description == "City of Edmonton"`. Everything else excluded.
- Tax per metre = `tax_full_rate_2026` ÷ (road m + alley m), neighbourhoods only. No costs, net values, profit or subsidy wording anywhere.
- Every page text says figures describe, not explain; tax is at full rates. Avoid "X, not Y" phrasing in page copy (Avnil's rule).
- Pure, tested functions in `src/yeg_growth_atlas/`; I/O in `scripts/`. Google-style docstrings; tests get one-line docstrings.
- Never commit `data/`, `outputs/`. Never commit `CLAUDE.md` or `.claude/`.
- Commits: author `setab-as`, imperative, prefix `M6:`; **no Co-Authored-By or other AI attribution lines**.

## Review Focus

1. A road crossing a neighbourhood boundary is split between the two, never counted twice or dropped (sum of per-polygon lengths = clipped total). Test in Task 1.
2. A neighbourhood with no City road gets no ratio (NaN), never `inf` or a huge number. Test in Task 1.
3. A VLW stop whose name spells differently in the stations layer and the baseline silently loses its point. Task 3 joins through `station_key` and fails loudly unless all 16 match.
4. Leaving *Tax per metre of road* (to New homes, or back to Value per hectare) must restore the Hexagons/Neighbourhoods choice the user had. Browser check in Task 4.
5. On a phone the ranked list must not push the legend off the 45% bottom panel. Browser check in Task 5.

---

### Task 1: Road length by polygon (pure module)

**Files:**
- Create: `src/yeg_growth_atlas/roads.py`
- Test: `tests/test_roads.py`

**Interfaces:**
- Produces:
  - `CITY = "City of Edmonton"`, `KINDS = ("Road", "Alley")`
  - `city_roads(df: pd.DataFrame) -> gpd.GeoDataFrame`: input = Road Network rows read through `opendata.read_raw` (snake_case columns incl. `centerline_type`, `responsible_party_description`, `geometry` as WKT text). Keeps the City's roads and alleys, parses WKT, drops empty geometries, returns EPSG:4326 with columns `kind` (= centerline_type) and `geometry`.
  - `length_by_polygon(lines: gpd.GeoDataFrame, polygons: gpd.GeoDataFrame, key: str) -> pd.DataFrame`: both reprojected to `CRS_METRIC`, lines overlaid (intersection) with polygons; returns index = every `key` in `polygons`, columns `road_m`, `alley_m` (floats, 0 where none).
  - `per_metre(amount: pd.Series, metres: pd.Series, min_metres: float) -> pd.Series`: amount / metres, NaN where metres < min_metres or amount is NaN.

- [ ] **Step 1: Write the failing tests** in `tests/test_roads.py` (synthetic data in EPSG:3400, built with shapely; convert to 4326 where the function expects WKT/4326):
  - `test_city_roads_keeps_only_city_roads_and_alleys`: rows (Road, City) (Alley, City) (Road, Province of Alberta) (Railway, Canadian National Railway) (Road, Private Organization) and one (Road, City) with empty geometry → 2 rows, `set(kind) == {"Road", "Alley"}`, CRS 4326.
  - `test_length_by_polygon_splits_lines_at_boundaries`: two adjacent 100 m squares A, B; one 150 m road from x=25 to x=175 across them, one 40 m alley inside B → A road_m ≈ 75, B road_m ≈ 75, B alley_m ≈ 40, A alley_m == 0 (`pytest.approx(abs=0.01)`).
  - `test_length_by_polygon_lists_polygons_with_no_roads`: third square C with nothing in it → row C present with 0, 0.
  - `test_per_metre_is_nan_below_minimum`: amounts [1000, 1000, NaN], metres [100, 5, 100], min 10 → [10.0, NaN, NaN].

- [ ] **Step 2: Run** `C:/venvs/yga/Scripts/python.exe -m pytest tests/test_roads.py -v`. Expected: FAIL (module missing).

- [ ] **Step 3: Implement the three functions** in `roads.py`. Parse WKT with `gpd.GeoSeries.from_wkt`; overlay with `gpd.overlay(lines, polygons[[key, "geometry"]], how="intersection", keep_geom_type=True)`; sum `.length` by `key` and `kind`, then `reindex(polygons[key])` and `fillna(0)`.

- [ ] **Step 4: Run** the tests again, then the full suite `-m pytest -q`. Expected: all pass (65 existing + 4 new).

- [ ] **Step 5: Commit** `git add src/yeg_growth_atlas/roads.py tests/test_roads.py` → `M6: measure City road and alley length by polygon`.

### Task 2: Pull roads and add road metres to the neighbourhoods

**Files:**
- Modify: `src/yeg_growth_atlas/opendata.py` (DATASETS)
- Modify: `scripts/build_neighbourhoods.py`
- Modify: `docs/DATA.md`
- Test: `tests/test_opendata.py`

**Interfaces:**
- Consumes: `city_roads`, `length_by_polygon`, `per_metre` (Task 1).
- Produces: `outputs/neighbourhoods.gpkg` layer `neighbourhoods` gains `road_m`, `alley_m`, `tax_per_road_m_2026` (float, NaN below the cut-off); constant `MIN_ROAD_M` in `build_neighbourhoods.py`.

- [ ] **Step 1: Failing test** `test_road_network_is_registered` in `tests/test_opendata.py`: `DATASETS["road_network"].socrata_id == "9j8t-zm52"`.
- [ ] **Step 2: Run it**, expect FAIL; add `Dataset("road_network", "9j8t-zm52", "Road Network")` to DATASETS; run, expect PASS.
- [ ] **Step 3: Pull** `C:/venvs/yga/Scripts/python.exe scripts/pull.py road_network`. Expected: `data/raw/road_network_<today>.csv`, ~53,954 rows, manifest updated. Check the WKT column name after `read_raw` (expect `geometry`; if the export names it otherwise, map it in `build_neighbourhoods.py`, not in `roads.py`).
- [ ] **Step 4: Wire it into `build_neighbourhoods.main()`** after the summary `s` is built: read `latest_raw(RAW, "road_network")`, `city_roads`, `length_by_polygon(..., hoods, KEY)`, merge onto `s`, compute `tax_per_road_m_2026 = per_metre(s.tax_full_rate_per_ha_2026 * s.area_ha, s.road_m + s.alley_m, MIN_ROAD_M)`. Start with `MIN_ROAD_M = 1_000`. Print: total City road km and alley km, count of neighbourhoods below the cut-off with their names, and quantiles (10/25/50/75/90/max) of the ratio.
- [ ] **Step 5: Run** `scripts/build_neighbourhoods.py`. Expected: earlier checks unchanged (value 2026 within 0.01% of hexagons; units match), plus the new prints. Set `MIN_ROAD_M` from what the print shows (river valley / park neighbourhoods fall below it, no residential neighbourhood does); rerun if changed. Record the chosen value and the quantiles in the commit message body.
- [ ] **Step 6: DATA.md**: add the Road Network row (id, title, pulled date, rows, which rows are kept and why).
- [ ] **Step 7: Run** the full test suite; commit `opendata.py tests/test_opendata.py scripts/build_neighbourhoods.py docs/DATA.md` → `M6: add tax per metre of City road to the neighbourhoods`.

### Task 3: Export the road measure and VLW stop points

**Files:**
- Modify: `src/yeg_growth_atlas/web.py`
- Modify: `scripts/export_web.py`
- Test: `tests/test_web.py`

**Interfaces:**
- Consumes: the Task 2 gpkg columns; `hexes.station_key`.
- Produces:
  - `web.stops_with_baseline(stations: gpd.GeoDataFrame, baseline: pd.DataFrame, name_col: str = "station_name") -> gpd.GeoDataFrame`: point geometry from `stations` (filtered by the caller), all baseline columns, joined on `station_key(name)`; raises `ValueError` naming the unmatched baseline stops if any baseline row finds no point.
  - `HOOD_PROPS` gains `"r": ("road_m", 0)`, `"l": ("alley_m", 0)`, `"q": ("tax_per_road_m_2026", 0)`.
  - `VLW_PROPS` gains `"k": ("residential_accounts_2026", 0)`.
  - New file `outputs/site/data/vlw_stops.geojson` (16 points, VLW_PROPS keys). `vlw.geojson` (polygons) is no longer written.

- [ ] **Step 1: Failing tests** in `tests/test_web.py`:
  - `test_stops_with_baseline_joins_on_station_key`: stations "Alex Decoteau", "Wîhkwêntôwin"; baseline "alex decoteau", "Wihkwentowin" → 2 points carrying baseline values.
  - `test_stops_with_baseline_raises_on_unmatched_stop`: baseline has "Nowhere" → `ValueError` whose message contains "Nowhere".
- [ ] **Step 2: Run**, expect FAIL; implement `stops_with_baseline`; run, expect PASS.
- [ ] **Step 3: export_web.main()**: build VLW stops from `stations[stations.line == "Valley Line West"]` and the `vlw_baseline` layer (attributes only) → `write("vlw_stops", features(stops, VLW_PROPS))`; drop the `write("vlw", …)` line; add the three HOOD_PROPS keys. Keep `snapshot` for meta.json from the baseline layer.
- [ ] **Step 4: Run** `scripts/export_web.py`. Expected: `vlw_stops.geojson: 16 features`; `hoods.geojson` grows by under 30 KB; no `vlw.geojson`.
- [ ] **Step 5: Full suite; commit** `src/yeg_growth_atlas/web.py tests/test_web.py scripts/export_web.py` → `M6: export road measure and Valley Line West stop points`.

### Task 4: Three views and the road measure on the page

**Files:**
- Modify: `web/index.html`, `web/app.js`, `web/style.css`

**Interfaces:**
- Consumes: hood properties `r`, `l`, `q` (Task 3).
- Produces (page state in `app.js`): `measure = "value" | "road"`; `chosenUnit` remembers the user's Hexagons/Neighbourhoods pick while `road` forces `hood`.

- [ ] **Step 1: index.html**: remove the "Change since 2012" button; add, under `#units`, `<fieldset id="measure">` with legend "Measure" and radios `value` ("Value per hectare", checked) and `road` ("Tax per metre of road"). Shown only in the Value view.
- [ ] **Step 2: app.js views**: delete `VIEWS.change`. Add the road colouring and legend as a second variant of the Value view: `["case", ["has", "q"], ["step", ["get", "q"], …6 PURPLES6 breaks…], EMPTY]`, breaks chosen from the Task 2 quantiles (round numbers in $/m), first legend row `[EMPTY, "Little or no City road (river valley, parks)"]`. Title "Municipal tax per metre of City road, 2026". Note: "Tax at full municipal rates divided by the length of City-maintained roads and alleys in each neighbourhood. Length ignores road width, age and condition. This compares areas; it doesn't measure what their streets cost."
- [ ] **Step 3: app.js state**: choosing `road` sets `unit = "hood"` and hides `#units`; choosing `value`, or switching to another view, restores `unit = chosenUnit` and shows `#units` (except VLW). The radio change handler for units sets `chosenUnit`.
- [ ] **Step 4: Neighbourhood pop-up**: add rows "City road and alley" (`(r + l) / 1000` km, one decimal, in the Total column) and "Tax per metre of road (2026)" (`$` whole dollars, spanning both columns; "–" when `q` missing).
- [ ] **Step 5: Caveat box**: replace "Servicing costs aren't counted." with "Servicing costs aren't counted, so no map here shows whether an area pays its way." (keeps the scope line visible to readers).
- [ ] **Step 6: Browser check**: `C:/venvs/yga/Scripts/python.exe scripts/export_web.py`, start the `web-map` preview (`.claude/launch.json`, port 8765). Check: three tabs; Value → Tax per metre of road colours neighbourhoods and hides the unit switch; back to Value per hectare restores Hexagons if that was chosen (Review Focus 4); New homes slider still works; Downtown pop-up shows road km and $/m; no console errors.
- [ ] **Step 7: Commit** `web/` → `M6: three map views and tax per metre of road`.

### Task 5: Valley Line West as stop points

**Files:**
- Modify: `web/app.js`, `web/index.html`, `web/style.css`

**Interfaces:**
- Consumes: `vlw_stops.geojson` with `n`, `k` and the other VLW_PROPS keys (Task 3).

- [ ] **Step 1: Layers**: replace source `vlw` and layers `vlw-fill`, `vlw-line` with source `vlw_stops` and layers `vlw-dots` (circle, area ∝ homes: `circle-radius` = `["*", s, ["sqrt", ["get", "k"]]]` interpolated over zoom 9→14, `s` picked so the largest stop is ~22 px at zoom 11; fill `PURPLES6[4]` at 0.85, stroke white 1 px, thicker on hover) and `vlw-labels` (symbol, `text-field` `["get", "n"]`, `text-font` copied from the basemap's first symbol layer's `text-font`, size 11, white with dark halo, `text-variable-anchor` ["left","right","top","bottom"], `text-radial-offset` 1.2). Both hidden outside the VLW view. In VLW view keep the dashed line and 800 m rings visible.
- [ ] **Step 2: Legend for VLW**: three reference circles (computed from the same scale) labelled with round home counts, under the heading "Homes in each stop's area (2026)". Update the view note: "Each circle is one future stop, sized by the homes in its area: the land closer to that stop than to any other, within 800 m. Construction is due to finish in 2028, then testing."
- [ ] **Step 3: Ranked list**: `<ol id="vlw-list">` in the panel, shown only in VLW view, built from the fetched `vlw_stops.geojson` sorted by `k` descending: stop name, a bar whose width = k / max k, and the number. Clicking a row flies to the stop (zoom 13) and opens `vlwPopup`. The pop-up gains a first row "Homes (2026)" = `k`.
- [ ] **Step 4: Click/hover wiring**: `vlw-dots` replaces `vlw-fill` in the click query, cursor and hover lists.
- [ ] **Step 5: Browser check** at desktop and mobile preset (Review Focus 5: list scrolls inside the panel, legend reachable). No console errors. Reset viewport to desktop.
- [ ] **Step 6: Commit** `web/` → `M6: draw Valley Line West stops as sized points with a ranked list`.

### Task 6: Docs, scope line, publish

**Files:**
- Modify: `docs/WEB_MAP.md`, `README.md` (the "Try it" / map description lines only, Avnil's first-person voice), local `CLAUDE.md` (not committed)

- [ ] **Step 1: Docs**: WEB_MAP.md lists the three views, the road measure (source, filter, cut-off, caveat), `vlw_stops.geojson`; README mentions the road measure in one first-person line; CLAUDE.md Scope "Out" line becomes: `"profitable area" claims, servicing costs and net fiscal values (not measured); tax per metre of City road by neighbourhood is in, as a ratio only`.
- [ ] **Step 2: Final run**: full pytest suite (expect 65 + 7 new, all pass); `scripts/export_web.py`; quick browser pass of all three views.
- [ ] **Step 3: Commit** `docs/WEB_MAP.md README.md` → `M6: document the three-view map and road measure`; `git push origin main`.
- [ ] **Step 4: Republish**: `cp -r outputs/site/. ../yga-pages/`; in `../yga-pages` commit `Publish web map` and push `gh-pages`; confirm the live site serves `vlw_stops.geojson` and has three tabs.
