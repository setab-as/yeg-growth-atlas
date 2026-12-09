# yeg-growth-atlas

An atlas of where Edmonton grows and what its land pays, with the LRT on top.

Using free City of Edmonton open data, this project measures:

- **Tax value per hectare, 2012–2026**: how much assessed value and property tax each part of the city produces per hectare, and how that changed.
- **Where new housing went, 2009–2026**: the share of new dwelling units permitted within 400 m and 800 m of LRT stations, year by year and line by line.
- **A Valley Line West baseline**: a dated snapshot of the corridor before the line opens, so its effects can be checked later.

The results are published as an ArcGIS Online map. The numbers are measured, not causal: they show where growth and tax value are, not that the LRT caused them.

**Status:** M1 done: all City datasets pulled and inventoried; next is M2 (hexes and station rings). See [`docs/PLAN.md`](docs/PLAN.md).

## Roadmap

| # | Step | Status |
|---|---|---|
| M0 | Plan approved; repo set up | Done |
| M1 | Data pull | Done 2026-12-08 (see `docs/DATA.md`) |
| M2 | Geography (hexes, station rings) | Not started |
| M3 | Address geocoder for building permits | Not started |
| M4 | Measures | Not started |
| M5 | Valley Line West baseline | Not started |
| M6 | ArcGIS Online map + Dashboard/StoryMap | Not started |
| M7 | Write-up | Not started |

## Data

City of Edmonton Open Data (Open Government Licence – Edmonton): property assessments, building and development permits, land parcels, LRT stops and routes, historical tax rates. Sources and years in `docs/PLAN.md`.
