# yeg-growth-atlas

**[Open the interactive map →](https://setab-as.github.io/yeg-growth-atlas/)**

I'm building an atlas of where Edmonton grows and what its land pays in tax, with the LRT on top.

Edmonton has spent billions on LRT lines, and the City Plan wants half of new homes to come from infill, especially along transit. I wanted to see, using the City's own open data, what has actually happened around the stations. So I'm measuring four things:

- **Tax value per hectare, 2012–2026.** How much assessed value and property tax each part of the city produces for its land, and how that has changed.
- **Tax per metre of street, 2026.** How much municipal tax each neighbourhood raises for every metre of local street and alley the City has to look after (see below).
- **Where new housing went, 2009–2026.** What share of the city's new homes were permitted within 400 m and 800 m of an LRT station, year by year and line by line.
- **A Valley Line West baseline.** A dated snapshot of the corridor from downtown to Lewis Farms before the line opens (construction due to finish in 2028, then testing), so anyone can compare against it afterwards.
- These numbers are measured, not causal. They show where growth and tax value are, not that the LRT caused them.

## Tax per metre of street

Every metre of street is something the City has to plow, sweep, patch and one day rebuild, and most of that is paid for out of property tax. So for each neighbourhood I divide its 2026 municipal property tax by the length of local and collector streets and alleys the City maintains in it:

> tax per metre of street = municipal tax at full rates ÷ metres of City local street and alley

A high number means valuable buildings are packed along the streets, so each metre of street carries a lot of tax. A low number means long streets with little built along them. The middle neighbourhood carries about $470 per metre; Downtown carries about $7,000.

How I measured it:

- Roads come from the City's Road Network. I keep only roads and alleys the City maintains, so the Henday and other provincial highways, private roads and railways are left out.
- Arterials such as Whitemud Drive and 170 Street are left out of the ratio because they carry traffic for the whole city, not just the neighbourhood they cross. The map's pop-ups also give the figure with arterials counted. Shopping areas whose stores face arterials look much better on the first figure than the second, so it's worth reading both.
- Neighbourhood edges often run down the middle of a road, so road within 15 m of two neighbourhoods is split half and half.
- The City's "Anthony Henday …" and "River Valley …" strips (mostly highway and parkland) and neighbourhoods with under 1 km of City street get no figure.

What it doesn't tell you:

- It isn't an official City measure. I built it from two official datasets.
- It doesn't measure what streets cost. Road width, age and condition aren't in the open data, so a busy collector counts the same per metre as a quiet crescent.
- It doesn't say whether an area "pays its way". Servicing costs, user fees and grants aren't counted.
- Tax is worked out at full rates on all property, including exempt property such as the university and hospitals, so real bills are lower in places.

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
python scripts/build_neighbourhoods.py   # the same by City neighbourhood (outputs/neighbourhoods.gpkg)
python scripts/vlw_baseline.py        # dated Valley Line West snapshot
python scripts/export_arcgis.py       # outputs/yeg_growth_atlas.gpkg for ArcGIS Pro
python scripts/make_charts.py         # outputs/charts/*.png for the StoryMap
python scripts/export_web.py          # outputs/site/: the interactive web map (docs/WEB_MAP.md)
```

## Data

- City of Edmonton Open Data (Open Government Licence – Edmonton): property assessments, building and development permits, parcels, neighbourhoods, the road network, LRT stops and routes.
- City of Edmonton historical tax rates and tax bylaws, and the City's Valley Line West project map.
- Statistics Canada, Table 18-10-0005-01 (Alberta CPI).
- OpenStreetMap contributors (ODbL), for the two newest Metro Line stations.

Sources, years and quirks are in [`docs/DATA.md`](docs/DATA.md) and [`docs/STATIONS.md`](docs/STATIONS.md).
