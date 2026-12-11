"""City-maintained road length by area, and amounts per metre of road.

The City's Road Network table holds every centreline in Edmonton: City roads
and alleys, but also provincial highways (the Henday), private roads, roads
other municipalities look after, and railways. Only the roads and alleys the
City is responsible for are counted, because the measure built from them
(municipal tax per metre of road) is about the street network the City keeps.

Lengths are centreline lengths: a six-lane arterial counts the same per metre
as a local street, because the open data has no widths or lane counts.
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from yeg_growth_atlas.hexes import CRS_LONLAT, CRS_METRIC

CITY = "City of Edmonton"
TYPES = ("Road", "Alley")  # centreline types kept from the Road Network
# Output kinds: "Road" is a local or collector street, "Arterial" a road the City classes as arterial
# (through routes such as Whitemud Drive or 170 Street, which serve the whole city).
KINDS = ("Road", "Alley", "Arterial")


def city_roads(df: pd.DataFrame) -> gpd.GeoDataFrame:
    """Keep the City's own roads and alleys from the Road Network table.

    Args:
        df: Road Network rows read through `opendata.read_raw`, with
            `centerline_type`, `responsible_party_description`,
            `functional_class_code_description` and `geometry` (WKT text in
            EPSG:4326).

    Returns:
        GeoDataFrame in EPSG:4326 with `kind` ("Road" for local and
        collector streets, "Arterial", or "Alley") and line geometry; rows
        without a geometry are dropped.
    """
    keep = df["centerline_type"].isin(TYPES) & (df["responsible_party_description"] == CITY)
    d = df.loc[keep & df["geometry"].notna() & (df["geometry"] != "")]
    arterial = (d["centerline_type"] == "Road") & d["functional_class_code_description"].fillna("").str.startswith("Arterial")
    kind = d["centerline_type"].where(~arterial, "Arterial")
    g = gpd.GeoDataFrame({"kind": kind.to_numpy()},
                         geometry=gpd.GeoSeries.from_wkt(d["geometry"].to_numpy(), crs=CRS_LONLAT))
    return g[~g.geometry.is_empty].reset_index(drop=True)


# Neighbourhood edges mostly follow arterial roads, and a road's centreline wobbles a few metres either
# side of the edge. Road within EDGE_M of more than one area is shared evenly between them, so it isn't
# credited wholly to whichever side the wobble falls on. Lines are measured in pieces of at most PIECE_M.
EDGE_M = 15.0
PIECE_M = 10.0


def length_by_polygon(lines: gpd.GeoDataFrame, polygons: gpd.GeoDataFrame, key: str,
                      edge_m: float = EDGE_M, piece_m: float = PIECE_M) -> pd.DataFrame:
    """Metres of road and of alley in each polygon.

    Each line is cut into pieces of at most `piece_m`. A piece counts in
    every polygon within `edge_m` of its midpoint, its length shared evenly
    between them: a road crossing two areas counts its part in each, and a
    road along a shared edge is split half and half. Pieces farther than
    `edge_m` from every polygon are left out.

    Args:
        lines: Lines with a `kind` column ("Road", "Alley" or "Arterial"), any CRS.
        polygons: Areas with an id column `key`, any CRS.
        key: Name of the polygons' id column.
        edge_m: Distance in metres within which a piece is shared with an area.
        piece_m: Longest piece, in metres.

    Returns:
        DataFrame indexed by every `key` in `polygons` (in their order) with
        float columns `road_m`, `alley_m` and `arterial_m`, 0 where an area
        has none.
    """
    ln = lines.to_crs(CRS_METRIC).explode(index_parts=False)
    ln = ln[ln.length > 0].reset_index(drop=True)  # a few City lines have both points in one place
    coords, part = shapely.get_coordinates(shapely.segmentize(ln.geometry.to_numpy(), piece_m), return_index=True)
    same = part[:-1] == part[1:]  # consecutive vertices of the same line make a piece
    a, b, part = coords[:-1][same], coords[1:][same], part[:-1][same]
    mid = (a + b) / 2
    pieces = gpd.GeoDataFrame({"kind": ln["kind"].to_numpy()[part], "m": np.hypot(*(b - a).T)},
                              geometry=gpd.points_from_xy(mid[:, 0], mid[:, 1]), crs=CRS_METRIC)
    hit = gpd.sjoin(pieces, polygons[[key, "geometry"]].to_crs(CRS_METRIC), predicate="dwithin", distance=edge_m)
    hit["m"] = hit["m"] / hit.groupby(level=0)[key].transform("size")
    out = hit.pivot_table(index=key, columns="kind", values="m", aggfunc="sum")
    out = out.reindex(index=polygons[key], columns=list(KINDS)).fillna(0.0).astype(float)
    out.columns = ["road_m", "alley_m", "arterial_m"]
    out.index.name = key
    return out


def per_metre(amount: pd.Series, metres: pd.Series, min_metres: float) -> pd.Series:
    """Amount divided by length, left out where there is too little length to mean anything.

    Args:
        amount: Amounts (e.g. tax) per area.
        metres: Lengths per area, aligned with `amount`.
        min_metres: Areas with less length than this get NaN.

    Returns:
        Float Series: amount / metres, NaN below `min_metres` or where the
        amount is missing.
    """
    return (amount / metres).where(metres >= min_metres, np.nan).astype(float)


# The City's neighbourhood layer carves the Henday right-of-way and the river valley into strips named
# for the neighbourhood beside them. They are mostly highway or parkland, so a tax-per-road ratio there
# describes the land use, not a community; the road map leaves them out.
CORRIDOR_PREFIXES = ("Anthony Henday", "River Valley")


def is_corridor(names: pd.Series) -> pd.Series:
    """Flag the City's Henday corridor and River Valley strips by name.

    Args:
        names: Neighbourhood names (missing values allowed).

    Returns:
        Boolean Series aligned with `names`: True where the name starts with
        one of CORRIDOR_PREFIXES followed by a space or the end of the name.
    """
    pattern = r"^(?:" + "|".join(CORRIDOR_PREFIXES) + r")(?:\s|$)"
    return names.fillna("").str.match(pattern)
