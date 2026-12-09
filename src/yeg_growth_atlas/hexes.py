"""Geography: station name matching, H3 hex grid, distances and rings.

All functions are pure (GeoDataFrames in, GeoDataFrames out). File reading and
assembling the City / OSM / KML sources lives in scripts/build_geography.py.
"""

from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd

# NAD83 / Alberta 10-TM (Forest): metres, low distortion across Edmonton.
CRS_METRIC = "EPSG:3400"
CRS_LONLAT = "EPSG:4326"

H3_RES = 9  # ~0.1 km² cells, ~174 m edge: finer than a 400 m ring, coarse enough to be stable.

RING_EDGES = (400, 800, 1600)

# Line -> distance group. Capital and Metro share most of their stations.
LINE_GROUP = {
    "Capital": "capital_metro",
    "Metro": "capital_metro",
    "Valley Line SE": "vlse",
    "Valley Line West": "vlw",
}

# City stop names that differ from the reference names (after station_key).
ALIASES = {
    "government": "government centre",
    "kingsway rah": "kingsway royal alex",
    "south campus ft edmonton": "south campus fort edmonton park",
}


def station_key(name: str) -> str:
    """Normalise a station name so City, OSM, KML and reference spellings join.

    Drops accents and non-Latin script (e.g. the Cree syllabics in
    "Wîhkwêntôwin ᐄᐧᐦᑫᐧᐣᑑᐃᐧᐣ/116 Street Stop"), the words stop/station,
    and punctuation.

    Args:
        name: A station name in any of the sources' spellings.

    Returns:
        Lower-case ASCII key, mapped through ALIASES where the City's name
        differs from the reference list (e.g. "government" -> "government centre").
    """
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\b(stop|station|lrt)\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return ALIASES.get(s, s)


def ring_label(dist_m, edges=RING_EDGES) -> np.ndarray:
    """Distance band label for each distance.

    Args:
        dist_m: Distances in metres (scalar or array); NaN allowed.
        edges: Upper edges of the bands, ascending.

    Returns:
        Object array of labels '0-400', '400-800', '800-1600' or '>1600'
        (for the default edges); None where the distance is NaN. A distance
        exactly on an edge goes to the band above it.
    """
    d = np.asarray(dist_m, dtype=float)
    bounds = (0, *edges)
    labels = [f"{a}-{b}" for a, b in zip(bounds[:-1], bounds[1:])] + [f">{edges[-1]}"]
    idx = np.searchsorted(np.asarray(edges, dtype=float), d, side="right")
    out = np.array(labels, dtype=object)[idx]
    out[np.isnan(d)] = None
    return out


def hex_grid(boundary, res: int = H3_RES):
    """H3 cells covering a boundary, clipped to it.

    Args:
        boundary: City outline as a shapely geometry in lon/lat (EPSG:4326).
        res: H3 resolution; 9 gives cells of about 10 ha.

    Returns:
        GeoDataFrame in EPSG:4326, one row per cell, with `h3` (cell id),
        `area_ha` (clipped area) and `land_share` (clipped / full cell area),
        so edge cells don't look emptier per hectare than they are.
    """
    import geopandas as gpd
    import h3
    from shapely.geometry import Polygon

    b = gpd.GeoSeries([boundary], crs=CRS_LONLAT)
    # Buffer by more than one cell edge so cells whose centre falls just
    # outside the boundary are still included, then clip.
    buffered = b.to_crs(CRS_METRIC).buffer(400).to_crs(CRS_LONLAT).iloc[0]
    cells = sorted(h3.geo_to_cells(buffered, res))
    polys = [Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(c)]) for c in cells]
    g = gpd.GeoDataFrame({"h3": cells}, geometry=polys, crs=CRS_LONLAT)
    full_area = g.to_crs(CRS_METRIC).area
    g["geometry"] = g.geometry.intersection(boundary)
    g = g[~g.geometry.is_empty].copy()
    clipped = g.to_crs(CRS_METRIC).area
    g["area_ha"] = clipped / 1e4
    g["land_share"] = clipped / full_area.loc[g.index]
    return g.reset_index(drop=True)


def nearest_station(points, stations, name_col: str = "station_name"):
    """Distance from each point to its nearest station, and that station's name.

    Args:
        points: GeoDataFrame of points, any CRS.
        stations: GeoDataFrame of stations, any CRS.
        name_col: Column in `stations` holding the station name.

    Returns:
        DataFrame aligned to `points.index` with `station` (name) and `dist_m`
        (metres, measured in CRS_METRIC). Ties keep one station.
    """
    import geopandas as gpd

    p = points[[points.geometry.name]].to_crs(CRS_METRIC)
    s = stations[[name_col, stations.geometry.name]].to_crs(CRS_METRIC)
    j = gpd.sjoin_nearest(p, s, how="left", distance_col="dist_m")
    j = j[~j.index.duplicated(keep="first")]  # ties: keep one
    return pd.DataFrame({"station": j[name_col], "dist_m": j["dist_m"]}, index=points.index)


def distances_by_group(points, stations, group_col: str = "group", name_col: str = "station_name"):
    """Nearest-station distance and name for each station group, as wide columns.

    One search per group, so a point near a Capital station still gets its
    distance to the nearest Valley Line West stop.

    Args:
        points: GeoDataFrame of points, any CRS.
        stations: GeoDataFrame of stations with a group column.
        group_col: Column in `stations` naming the line group.
        name_col: Column in `stations` holding the station name.

    Returns:
        DataFrame aligned to `points.index` with `dist_<group>` (metres) and
        `station_<group>` for every group.
    """
    out = pd.DataFrame(index=points.index)
    for grp, s in stations.groupby(group_col):
        n = nearest_station(points, s, name_col)
        out[f"dist_{grp}"] = n["dist_m"]
        out[f"station_{grp}"] = n["station"]
    return out
