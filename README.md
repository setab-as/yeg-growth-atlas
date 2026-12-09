# yeg-growth-atlas

I'm building an atlas of where Edmonton grows and what its land pays in tax, with the LRT on top.

Edmonton has spent billions on LRT lines, and the City Plan wants half of new homes to come from infill, especially along transit. I wanted to see, using the City's own open data, what has actually happened around the stations. So I'm measuring three things:

- **Tax value per hectare, 2012–2026.** How much assessed value and property tax each part of the city produces for its land, and how that has changed.
- **Where new housing went, 2009–2026.** What share of the city's new homes were permitted within 400 m and 800 m of an LRT station, year by year and line by line.
- **A Valley Line West baseline.** A dated snapshot of the corridor from downtown to Lewis Farms before the line opens (expected 2028), so anyone can compare against it afterwards.

The end result will be an ArcGIS Online map: a hexagon heat map with a time slider, the LRT lines on top (Valley Line West shown as under construction), and rings around every station.

These numbers are measured, not causal. They show where growth and tax value are, not that the LRT caused them. A causal study is a possible later step; if I do it, I'll pre-register the rules before looking at the results, as I did in my last project.

**Status:** M3 done. About half of the building permits from 2025–2026 had no coordinates, so I wrote an address matcher that places them using the City's assessment records. Before running it I fixed the test rules: it had to put at least 90% of test permits within 50 m of their real location. On the 2019–2024 test set it scored 96.9%. Next is M4: value, tax and new homes per hectare. My full plan is in [`docs/PLAN.md`](docs/PLAN.md).

## Roadmap

| # | Step | Status |
|---|---|---|
| M0 | Plan and repo set-up | Done |
| M1 | Download the City data | Done (see [`docs/DATA.md`](docs/DATA.md)) |
| M2 | Geography: hexagons and station rings | Done |
| M3 | Address matcher for building permits | Done: 96.9% within 50 m on the test set |
| M4 | Measures: value, tax and new homes per hectare | Next |
| M5 | Valley Line West baseline | Not started |
| M6 | ArcGIS Online map + Dashboard/StoryMap | Not started |
| M7 | Write-up | Not started |

## Try it

I work on Windows / PowerShell. I keep the virtual environment on a short path because geospatial libraries can fail to load under deep folders.

```powershell
python -m venv C:\venvs\yga; C:\venvs\yga\Scripts\Activate.ps1
pip install -e ".[geo,dev]"
pytest                                # offline unit tests
python scripts/pull.py                # City open data -> data/raw (about 1.3 GB)
python scripts/pull_extra.py          # OpenStreetMap stations + City Valley Line West map
python scripts/inventory.py           # writes docs/DATA.md
python scripts/build_geography.py     # data/processed/geography.gpkg
python scripts/geocode_permits.py fill   # places permits with no coordinates
```

## Data

- City of Edmonton Open Data (Open Government Licence – Edmonton): property assessments, building and development permits, parcels, neighbourhoods, LRT stops and routes.
- City of Edmonton historical tax rates, and the City's Valley Line West project map.
- OpenStreetMap contributors (ODbL), for the two newest Metro Line stations.

Sources, years and quirks are in [`docs/DATA.md`](docs/DATA.md) and [`docs/STATIONS.md`](docs/STATIONS.md).
