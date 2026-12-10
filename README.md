# yeg-growth-atlas

**[Open the interactive map →](https://setab-as.github.io/yeg-growth-atlas/)**

I'm building an atlas of where Edmonton grows and what its land pays in tax, with the LRT on top.

Edmonton has spent billions on LRT lines, and the City Plan wants half of new homes to come from infill, especially along transit. I wanted to see, using the City's own open data, what has actually happened around the stations. So I'm measuring three things:

- **Tax value per hectare, 2012–2026.** How much assessed value and property tax each part of the city produces for its land, and how that has changed.
- **Where new housing went, 2009–2026.** What share of the city's new homes were permitted within 400 m and 800 m of an LRT station, year by year and line by line.
- **A Valley Line West baseline.** A dated snapshot of the corridor from downtown to Lewis Farms before the line opens (construction due to finish in 2028, then testing), so anyone can compare against it afterwards.

The end result will be an ArcGIS Online map: a hexagon heat map with a time slider, the LRT lines on top (Valley Line West shown as under construction), and rings around every station. I've also made an interactive web map of the same layers that runs in any browser ([`docs/WEB_MAP.md`](docs/WEB_MAP.md)).

These numbers are measured, not causal. They show where growth and tax value are, not that the LRT caused them. A causal study is a possible later step; if I do it, I'll pre-register the rules before looking at the results, as I did in my last project.

**Status:** M6 done. I styled the map in ArcGIS Pro ([`docs/MAP_GUIDE.md`](docs/MAP_GUIDE.md)) and published an [interactive web map](https://setab-as.github.io/yeg-growth-atlas/) of the same layers on GitHub Pages ([`docs/WEB_MAP.md`](docs/WEB_MAP.md)). Earlier, in M5, I saved a dated snapshot of the Valley Line West corridor before it opens: homes, value, tax, age of buildings, new homes permitted each year, and the development permits already approved, for each of the 16 stops ([`docs/VLW_BASELINE.md`](docs/VLW_BASELINE.md)). Beyond the stops that overlap the existing lines downtown, the corridor has about 6% of the city's homes and gets about 6% of its new ones.

## Roadmap

| # | Step | Status |
|---|---|---|
| M0 | Plan and repo set-up | Done |
| M1 | Download the City data | Done (see [`docs/DATA.md`](docs/DATA.md)) |
| M2 | Geography: hexagons and station rings | Done |
| M3 | Address matcher for building permits | Done: 96.9% within 50 m on the test set |
| M4 | Measures: value, tax and new homes per hectare | Done |
| M5 | Valley Line West baseline | Done |
| M6 | Map in ArcGIS Pro, and a web map on GitHub Pages | Done ([live map](https://setab-as.github.io/yeg-growth-atlas/)); ArcGIS Online waits on publisher rights |
| M7 | Write-up | Next |

## Try it

I work on Windows / PowerShell. I keep the virtual environment on a short path because geospatial libraries can fail to load under deep folders.

```powershell
python -m venv C:\venvs\yga; C:\venvs\yga\Scripts\Activate.ps1
pip install -e ".[geo,charts,dev]"
pytest                                # offline unit tests
python scripts/pull.py                # City open data -> data/raw (about 1.3 GB)
python scripts/pull_extra.py          # OpenStreetMap stations + City Valley Line West map
python scripts/inventory.py           # writes docs/DATA.md
python scripts/build_geography.py     # data/processed/geography.gpkg
python scripts/geocode_permits.py fill   # places permits with no coordinates
python scripts/build_measures.py      # value, tax and new homes by hexagon and year
python scripts/vlw_baseline.py        # dated Valley Line West snapshot
python scripts/export_arcgis.py       # outputs/yeg_growth_atlas.gpkg for ArcGIS Pro
python scripts/make_charts.py         # outputs/charts/*.png for the StoryMap
python scripts/export_web.py          # outputs/site/: the interactive web map (docs/WEB_MAP.md)
```

## Data

- City of Edmonton Open Data (Open Government Licence – Edmonton): property assessments, building and development permits, parcels, neighbourhoods, LRT stops and routes.
- City of Edmonton historical tax rates and tax bylaws, and the City's Valley Line West project map.
- Statistics Canada, Table 18-10-0005-01 (Alberta CPI).
- OpenStreetMap contributors (ODbL), for the two newest Metro Line stations.

Sources, years and quirks are in [`docs/DATA.md`](docs/DATA.md) and [`docs/STATIONS.md`](docs/STATIONS.md).
