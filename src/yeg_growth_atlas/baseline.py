"""Valley Line West corridor baseline: stop catchments and development-permit parsing (pure)."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

BUILD_PERIODS = [(None, 1959, "before_1960"), (1960, 1979, "1960_1979"), (1980, 1999, "1980_1999"),
                 (2000, 2014, "2000_2014"), (2015, None, "2015_on")]

_DWELLINGS = re.compile(r"(\d+)\s*-?\s*(?:dwellings?|units?)\b", re.I)
_SINGLE = re.compile(r"single detached house", re.I)
_TWO = re.compile(r"semi-detached|duplex", re.I)
_NOT_NEW = re.compile(r"^to construct (?:an? )?(?:exterior|interior|addition|alterations?|renovation)", re.I)
_RESIDENTIAL = re.compile(r"dwelling|house|housing|apartment|residential", re.I)


def catchments(stops, radius_m: float, name_col: str = "station_name", clip=None):
    """Area within `radius_m` of each stop that is closer to it than to any other stop.

    Nearest-stop cells (Voronoi) cut to the radius, so stop areas don't overlap
    and add up to the corridor.

    Args:
        stops: GeoDataFrame of stop points in a metric CRS (e.g. EPSG:3400).
        radius_m: Catchment radius in metres.
        name_col: Column in `stops` holding the stop name.
        clip: Optional shapely geometry, same CRS, that cuts off land outside
            the city.

    Returns:
        GeoDataFrame, one row per stop in input order, with the name, the
        catchment polygon and `area_ha`.
    """
    import geopandas as gpd
    import shapely

    pts = shapely.MultiPoint(list(stops.geometry))
    extent = pts.buffer(radius_m * 4).envelope
    cells = list(shapely.voronoi_polygons(pts, extend_to=extent).geoms)
    rows = []
    for name, geom in zip(stops[name_col], stops.geometry):
        cell = next(c for c in cells if c.contains(geom))
        area = cell.intersection(geom.buffer(radius_m, quad_segs=32))
        if clip is not None:
            area = area.intersection(clip)
        rows.append({name_col: name, "geometry": area})
    out = gpd.GeoDataFrame(rows, crs=stops.crs)
    out["area_ha"] = out.area / 10_000
    return out


def is_new_residential(description) -> bool:
    """Whether a development permit builds a new building with homes in it.

    Args:
        description: The permit's "Description of Development" text.

    Returns:
        True for "To construct ..." permits that mention dwellings, houses,
        housing, apartments or residential use; False for alterations,
        additions, demolitions, garages and missing text.
    """
    if not isinstance(description, str):
        return False
    s = description.strip().lstrip("*").strip()
    return s.lower().startswith("to construct") and not _NOT_NEW.match(s) and bool(_RESIDENTIAL.search(s))


def stated_dwellings(description) -> float:
    """Homes a development permit says it builds, or NaN if it doesn't say.

    Takes the largest "N Dwellings" / "N units" figure, so secondary suites and
    second buildings in the same permit aren't added (an undercount, not an
    overcount). Single detached = 1, semi-detached or duplex = 2.

    Args:
        description: The permit's "Description of Development" text.

    Returns:
        Number of homes as a float, or NaN.
    """
    if not isinstance(description, str):
        return np.nan
    nums = [int(n) for n in _DWELLINGS.findall(description)]
    if nums:
        return float(max(nums))
    if _TWO.search(description):
        return 2.0
    if _SINGLE.search(description):
        return 1.0
    return np.nan


def build_period(year_built) -> pd.Series:
    """Bin construction years into the periods in BUILD_PERIODS.

    Args:
        year_built: Construction years (numbers or text).

    Returns:
        Series of period labels such as "1960_1979"; NaN where the year is
        missing or unreadable.
    """
    y = pd.to_numeric(pd.Series(year_built), errors="coerce")
    out = pd.Series(np.nan, index=y.index, dtype=object)
    for lo, hi, label in BUILD_PERIODS:
        m = y.notna()
        if lo is not None:
            m &= y >= lo
        if hi is not None:
            m &= y <= hi
        out[m] = label
    return out
