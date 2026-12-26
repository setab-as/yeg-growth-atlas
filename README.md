# yeg-growth-atlas

<a href="https://setab-as.github.io/yeg-growth-atlas/"><img src="docs/img/map-value.png" alt="The atlas's Value view: Edmonton coloured by assessed value per hectare in 2026, darker purple for higher value, with the LRT lines and stations on a dark basemap." width="100%"></a>

<p align="center"><sub>Assessed value per hectare, 2026, with the LRT lines. Click the image to open the live map.</sub></p>

**[Open the interactive map →](https://setab-as.github.io/yeg-growth-atlas/)**

I'm building an atlas of where Edmonton grows and what its land pays in tax, with the LRT on top.

## What I found

- **The share of new homes near LRT stations nearly doubled, from 6.9% to 13.6%.** That compares homes permitted within 800 m of today's Capital, Metro and Valley Line Southeast stations in 2009–2015 and 2016–2026. Those areas are 5.4% of the city's land and hold roughly 12–14% of its homes, so new building there went from lagging to keeping pace. Single years swing between 4% and 22%.
- **About 90% of the growth in property value came from land that was mostly undeveloped in 2012.** After inflation, the city's assessed value rose 22%, from $196B to $239B (2012–2026). Land that was already built up (worth over $1M per hectare in 2012) rose only 2%.
- **Valley Line West starts from a level position.** Before it opens, the 13 stops beyond the existing lines have 6.5% of the city's homes and got 6.0% of its new ones (2016–2026). That's the number to check again once trains are running.

These describe what happened; they don't show that the LRT caused it. "Homes" are homes permitted, and existing homes are counted by tax account, which undercounts rental buildings. [`scripts/headline_findings.py`](scripts/headline_findings.py) reproduces every number here.

## What I'm measuring

Edmonton has spent billions on LRT lines, and the City Plan wants half of new homes to come from infill, especially along transit. I wanted to see, using the City's own open data, what has actually happened around the stations. So I'm measuring three things:

- **Tax value per hectare, 2012–2026.** How much assessed value and property tax each part of the city produces for its land, and how that has changed.
- **Where new housing went, 2009–2026.** What share of the city's new homes were permitted within 400 m and 800 m of an LRT station, year by year and line by line.
- **A Valley Line West baseline.** A dated snapshot of the corridor from downtown to Lewis Farms before the line opens (construction due to finish in 2028, then testing), so anyone can compare against it afterwards.
- These numbers are measured, not causal. They show where growth and tax value are, not that the LRT caused them.

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/img/chart-new-homes-near-lines.png" alt="Line chart in three panels: the share of Edmonton's new homes permitted within 800 m of the Capital and Metro, Valley Line Southeast and Valley Line West corridors each year from 2009 to 2026, with a dashed line for each corridor's share of existing homes in 2012.">
    </td>
    <td width="50%" valign="top">
      <img src="docs/img/map-valley-line-west.png" alt="The atlas's Valley Line West view: the 16 future stops as purple circles sized by the homes around each, with a ranked list of stops in the sidebar.">
    </td>
  </tr>
  <tr>
    <td valign="top"><sub><b>Where new homes went.</b> Each corridor's share of the city's new homes, year by year, against its share of existing homes (dashed).</sub></td>
    <td valign="top"><sub><b>Valley Line West, before it opens.</b> The 16 future stops, sized by the homes around each one today.</sub></td>
  </tr>
</table>

## A side measure: tax per metre of street

The map also has a rougher, secondary view: each neighbourhood's 2026 municipal tax divided by the length of local street and alley the City maintains in it (arterials, provincial highways and private roads left out). It's a way to compare how much tax each metre of street carries, not an official measure and not a cost: road width, age and condition aren't in the open data, and tax is at full rates. It also favours areas with few streets (partly built industrial land on the edge of the city scores high) and counts back alleys against older neighbourhoods, so I treat it as one lens rather than a verdict.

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
python scripts/headline_findings.py  # prints the numbers under "What I found"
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
