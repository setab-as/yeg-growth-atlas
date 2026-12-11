# Web map

An interactive version of the atlas that runs in any browser, with no ArcGIS account needed. It is a single
page using [MapLibre GL JS](https://maplibre.org/) on a CARTO dark basemap, with three views (the Value view
matches map 1 in `MAP_GUIDE.md`). Value and New homes can be drawn by H3 hexagon or by the City's 407 current
neighbourhood polygons ("Show by"); Valley Line West draws one point per future stop:

| View | Shows | Colours |
|---|---|---|
| Value | Assessed value per hectare, 2026. The pop-ups also give the change since 2012 after inflation | Near-black for no assessed property (parks, river valley, roads), grey under $1M, then six purples: $1–3M, 3–5, 5–7, 7–10, 10–20, $20M+ (the same breaks as the Pro map) |
| Value → Tax per metre of street | Municipal tax at full rates, 2026, divided by the length of City-maintained local and collector streets and alleys (arterials left out; the pop-up also gives the figure with arterials counted); neighbourhoods only, because hexagons cut streets at arbitrary points | Near-black for the City's "Anthony Henday …" and "River Valley …" strips (mostly highway or parkland) and for neighbourhoods with under 1 km of local street and alley (parks, private roads), then six purples: under $200, 200–350, 350–500, 500–800, 800–1,500, $1,500+ per metre |
| New homes | Homes permitted per hexagon or neighbourhood in one year, with a year slider (2009–2026) and play button | Purples. Hexagons: 1–4, 5–19, 20–49, 50–199, 200+. Neighbourhoods (about 20 times bigger): 1–9, 10–49, 50–99, 100–299, 300+ |
| Valley Line West | One circle per future stop, its area in proportion to the homes in that stop's area (land closer to it than to any other stop, within 800 m), labelled, with a ranked list in the sidebar; a click opens the baseline numbers | One purple; reference circles for 1,000, 3,000 and 7,500 homes |

Neighbourhood numbers come from `scripts/build_neighbourhoods.py`: the same accounts and permits as the
hexagons, placed in today's neighbourhood boundaries by their coordinates, so the totals match the hexagons
(2026 value within 0.01%, new homes exactly). Big neighbourhoods (river valley, industrial, unbuilt suburbs)
look pale per hectare; that's the trade-off against hexagons, which are all the same size.

The road measure uses the City's Road Network (`9j8t-zm52`), keeping only roads and alleys the City maintains
(provincial roads such as the Henday, private roads and railways are left out). Roads the City classes as
arterials (1,366 km, through routes such as Whitemud Drive and 170 Street) are counted separately and left out of
the ratio, because they carry traffic for the whole city; areas whose shops face arterials score high as a result.
Lengths are centreline lengths.
Neighbourhood edges mostly follow arterials, so road within 15 m of more than one neighbourhood is shared evenly
between them rather than credited to whichever side its centreline wobbles onto. Road width, age and condition aren't published, so the ratio compares how much
tax each metre of street carries and says nothing about what the streets cost.

LRT lines use ETS's own colours from its GTFS feed (`routes.txt`): Capital `#0081BC`, Metro `#FF0000`,
Valley Line `#008000`, with Valley Line West dashed. Metro is drawn wide and Capital thin on top, so the shared
track shows blue edged in red. Open stations are white; stations not open yet are hollow, outlined in the line
colour.

## Files

- `web/index.html`, `web/app.js`, `web/style.css`: the page (committed on `main`).
- `scripts/export_web.py`: copies the page and writes `outputs/site/data/*.geojson` from
  `outputs/yeg_growth_atlas.gpkg` and `outputs/neighbourhoods.gpkg` (about 3 MB in all), including
  `vlw_stops.geojson`: the 16 Valley Line West stop points with their baseline figures. Short property keys are listed at the top of `app.js`.
- `src/yeg_growth_atlas/web.py`: rounding and GeoJSON helpers, tested in `tests/test_web.py`.

## Build and check locally

```powershell
python scripts/export_arcgis.py     # if the GeoPackage is out of date
python scripts/build_neighbourhoods.py   # if outputs/neighbourhoods.gpkg is out of date
python scripts/export_web.py        # outputs/site/
python -m http.server -d outputs/site 8000
```

Then open http://localhost:8000. Opening `index.html` straight from disk doesn't work, because the browser
blocks loading the GeoJSON from `file://`.

## Publish on GitHub Pages

The built site (page plus GeoJSON) lives only on the `gh-pages` branch. `main` stays code-only, as for the rest
of the project. The GeoJSON is derived from City of Edmonton open data, which the Open Government Licence –
Edmonton allows to be redistributed with attribution; the page credits it.

First time:

```powershell
python scripts/export_web.py
git worktree add --orphan -b gh-pages ..\yga-pages
Copy-Item -Recurse outputs\site\* ..\yga-pages\
git -C ..\yga-pages add -A
git -C ..\yga-pages commit -m "Publish web map"
git -C ..\yga-pages push -u origin gh-pages
```

Then on GitHub: **Settings → Pages → Build and deployment → Deploy from a branch → `gh-pages` / `(root)`**.
The map appears at https://setab-as.github.io/yeg-growth-atlas/ after a minute or two.

To update after a rebuild:

```powershell
python scripts/export_web.py
Get-ChildItem ..\yga-pages -Exclude .git | Remove-Item -Recurse -Force
Copy-Item -Recurse outputs\site\* ..\yga-pages\
git -C ..\yga-pages add -A
git -C ..\yga-pages commit -m "Update web map"
git -C ..\yga-pages push
```

## Embedding in a StoryMap

An ArcGIS StoryMap can show the page with an **Embed** block (paste the Pages URL), so the web map also works
inside the StoryMap without publishing hosted layers.
