# Web map

An interactive version of the atlas that runs in any browser, with no ArcGIS account needed. It is a single
page using [MapLibre GL JS](https://maplibre.org/) on a CARTO dark basemap, with four views that match maps 1–4
in `MAP_GUIDE.md`:

| View | Shows | Colours |
|---|---|---|
| Value | Assessed value per hectare, 2026 | Grey under $1M, then six purples: $1–3M, 3–5, 5–7, 7–10, 10–20, $20M+ (the same breaks as the Pro map) |
| Change since 2012 | Real change in value per hectare, 2012–2026 (2025 dollars), only for hexagons built up in 2012 | Diverging: orange fell, grey within 5%, purple rose |
| New homes | Homes permitted per hexagon in one year, with a year slider (2009–2026) and play button | Purples: 1–4, 5–19, 20–49, 50–199, 200+ |
| Valley Line West | Homes per hectare in each future stop's area (2026), with the baseline numbers in the pop-up | Purples: under 5, 5–10, 10–15, 15–40, 40+ |

LRT lines use ETS's own colours from its GTFS feed (`routes.txt`): Capital `#0081BC`, Metro `#FF0000`,
Valley Line `#008000`, with Valley Line West dashed. Metro is drawn wide and Capital thin on top, so the shared
track shows blue edged in red. Open stations are white; stations not open yet are hollow, outlined in the line
colour.

## Files

- `web/index.html`, `web/app.js`, `web/style.css`: the page (committed on `main`).
- `scripts/export_web.py`: copies the page and writes `outputs/site/data/*.geojson` from
  `outputs/yeg_growth_atlas.gpkg` (about 2.5 MB in all). Short property keys are listed at the top of `app.js`.
- `src/yeg_growth_atlas/web.py`: rounding and GeoJSON helpers, tested in `tests/test_web.py`.

## Build and check locally

```powershell
python scripts/export_arcgis.py     # if the GeoPackage is out of date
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
