# Web map: three views, tax per metre of road, clearer Valley Line West

Short design, 2026-12-11. Agreed with Avnil in conversation.

## Why

The web map has grown to four views, each drawn by hexagons or neighbourhoods (eight maps). Adding a
roads measure would make ten. Avnil wants fewer, clearer maps; a measured fiscal angle (tax per metre of
City road) without any cost or "profit" estimate; and a Valley Line West view that reads at a glance.

## Goals

- Three views: **Value**, **New homes**, **Valley Line West**.
- Value gets a toggle: *Value per hectare* (as now) or *Tax per metre of road* (new).
- Valley Line West drawn as stop points sized by homes, with names and a ranked list of the 16 stops.

## Non-goals and anti-goals

- No servicing costs, net fiscal value, profit or subsidy claims. Tax per metre of road is a ratio of two
  measured things; the map never says an area gains or loses money.
- No allocation of budgets, no road widths or lane counts guessed (the data has none).
- No heat map / kernel density surface.

## Approaches considered

1. **Three views, roads as a Value toggle, neighbourhoods only for roads** (picked). Fewest maps; roads sit
   next to the value they divide.
2. Five views (add a Streets view, keep Change since 2012). Rejected: the "too many maps" problem.
3. Roads as a street-level line map (each segment coloured by the tax of the lots facing it). Rejected:
   assigning lots to a "nearest" street is a guess that fails on corner lots.

## Design

**Change since 2012** leaves the map as a view. The figure stays in every hexagon and neighbourhood pop-up
(it already is there), so nothing measured is lost.

**Tax per metre of road** (Value view toggle):
- Road length = City of Edmonton Road Network (`9j8t-zm52`) centrelines whose
  `responsible_party_description` is "City of Edmonton" and `centerline_type` is Road or Alley; railways,
  provincial roads (Henday), private and other municipalities' roads excluded. Clipped to the current
  neighbourhood polygons in EPSG:3400.
- Measure = municipal tax at full rates, 2026 ÷ metres of City road + alley in the neighbourhood. Pop-up also
  shows km of road and km of alley separately, and the likely-exempt share.
- Neighbourhoods only: choosing it switches the map to neighbourhoods and hides the Hexagons switch.
  Hexagons cut streets at arbitrary points, so their ratios are noise.
- One sequential ramp (the existing purples), breaks set after looking at the distribution. A neighbourhood
  with almost no City road (river valley, parks) is drawn in the "no assessed property" dark with its own
  legend line rather than an extreme ratio; the cut-off is set from the data and stated in the note.
- Caveat line in the view note: centreline length ignores road width, age and condition; tax at full rates.

**Valley Line West:**
- The catchment polygons are no longer drawn. Each stop is a circle at the stop's location (from the
  stations layer), area proportional to homes in its catchment (land closer to that stop than any other,
  within 800 m: the existing baseline definition, so no home is counted twice).
- Stop names as map labels. The dashed line and a faint 800 m ring stay.
- Sidebar: ranked list of the 16 stops by homes, with a small bar each; clicking a row flies to the stop and
  opens its pop-up (the existing baseline pop-up).

## Code touched

- New pure, tested function(s) in the package: City road length by polygon (filter + clip + sum), offline
  tests on small synthetic lines and polygons.
- Road Network pull added to the raw data pull (dated raw file, listed in docs/DATA.md).
- `scripts/build_neighbourhoods.py` or `scripts/export_web.py`: road metres and tax per metre per
  neighbourhood; VLW export gains stop coordinates.
- `web/app.js`, `web/index.html`, `web/style.css`: views, toggle, VLW points/labels/list.
- Docs: WEB_MAP.md, README "Try it" line, local CLAUDE.md scope line ("tax per metre of City road in; costs
  and net values out").
- Rebuild, check in the browser (desktop and phone), commit to `main`, republish `gh-pages`.

## Left to the builder

Exact breaks for the roads ramp, the low-road cut-off, circle size scale, label placement and the list's
styling, within the plain 2009-style sidebar.
