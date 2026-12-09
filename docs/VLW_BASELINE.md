# Valley Line West baseline (snapshot of 2026-12-08)

Valley Line West is under construction. Construction began in 2021 and the City expects it to be complete in 2028, followed by testing before the line opens (see `STATIONS.md`). This page records what the corridor looks like **before** it opens, so anyone can compare against it later. It describes. It doesn't predict or claim cause.

Rebuild with `python scripts/vlw_baseline.py` (after `build_measures.py`). Files, all dated with the data pull:

| File | What it has |
|---|---|
| `outputs/vlw_baseline_2026-12-08.csv` | One row per stop, the whole corridor, the corridor beyond existing lines, the other line corridors and the city |
| `outputs/vlw_baseline_2026-12-08.geojson` | Stop areas as polygons with the same fields (also layer `vlw_baseline` in the GeoPackage) |
| `outputs/vlw_by_year_2026-12-08.csv` | Homes permitted (gross, removed, net) and development-permit homes per stop per year |
| `outputs/vlw_pipeline_2026-12-08.csv` | Approved development permits for 20+ homes in the corridor since 2020 |

## How the areas are drawn

- **Corridor:** land within 800 m of any of the 16 VLW stops, inside city limits.
- **Stop area:** the part of the corridor closer to that stop than to any other VLW stop, so stop areas don't overlap and add up to the corridor.
- **Overlap with existing lines:** Alex Decoteau and NorQuest are entirely within 800 m of existing Capital, Metro or VLSE stations, and MacEwan Arts/112 Street about half. The row **"stops beyond existing lines"** (the 13 stops from Wihkwentowin/116 Street to Lewis Farms) is the area the line serves for the first time. That is the fairest baseline for "what changes when VLW opens".

## What's measured

| Measure | Source | Note |
|---|---|---|
| Accounts, residential accounts, value, tax at full rates | 2026 assessment (values as of 2025-07-01) | A condo unit is one account; a rental apartment building is also one account, so residential accounts undercount homes in rental buildings |
| Likely-exempt share of value | Each account's hexagon's 2023 Urban Services / Alternative Jurisdiction share | Approximate; see `PRIOR_WORK.md` on exemptions |
| Age of homes | Property Information `year_built` | Share of residential accounts by build period |
| New homes permitted | Building permits (with M3 geocoding) | Gross, demolished and net units, 2009–2026 |
| Pipeline | Approved development permits to construct new residential buildings, 2023–2026 | Homes are read from the permit description ("72 Dwellings", "8 units", single detached = 1, semi-detached = 2); secondary suites aren't counted; a project with revised permits may be counted twice; approval doesn't mean it gets built |

## Results

| Area | Share of city land | Share of residential accounts | Share of assessed value | Share of new homes 2016–2026 | Share of development-permit homes 2023–2026 |
|---|---|---|---|---|---|
| VLW corridor (all 16 stops) | 2.7% | 8.7% | 8.5% | 9.0% | 9.9% |
| VLW stops beyond existing lines (13) | 2.4% | 6.5% | 5.9% | 6.0% | 5.9% |
| VLSE corridor (opened 2023) | 2.1% | 4.8% | 5.6% | 4.7% | 6.2% |
| Capital & Metro corridor | 3.6% | 8.7% | 10.7% | 11.5% | 15.8% |

The corridors overlap downtown, so these rows don't add up.

**In plain words:**
- The VLW corridor beyond the existing lines already gets new homes in proportion to the homes it has: about 6% of each.
- It is denser than the city average (14 residential accounts per hectare against 5) and older. 42% of its homes were built in 1960–79, against 22% city-wide. Only 7% were built since 2015, against 20% city-wide.
- Across the whole corridor, new homes permitted per year ranged from about 150 (2009) to 1,850 (2025).
- Development permits approved since 2020 include **34 projects of 20+ homes (about 5,600 homes stated)**. Most are downtown (Alex Decoteau, NorQuest, MacEwan Arts). Seven are around Jasper Place, plus one each near Meadowlark, Lewis Farms and West Edmonton Mall.
- The Misericordia stop area is 39% likely-exempt value (the hospital), so its tax per hectare at full rates overstates what is paid.
- Tax figures are revenue only. The cost of servicing the land isn't included (see `PLAN.md` section 9).

## Comparing after opening

Rerun the same script on a later data pull. Compare per-stop rows and the "beyond existing lines" row against this file, and against the city and other corridors over the same years. Construction started in 2021–2022, so some change may already be in these numbers. This is a **pre-opening** baseline, not a pre-announcement one. The 2009–2015 permit years are the closest thing to a before-announcement period.
