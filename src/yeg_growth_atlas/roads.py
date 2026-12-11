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

from yeg_growth_atlas.hexes import CRS_LONLAT, CRS_METRIC

CITY = "City of Edmonton"
KINDS = ("Road", "Alley")


def city_roads(df: pd.DataFrame) -> gpd.GeoDataFrame:
    """Keep the City's own roads and alleys from the Road Network table.

    Args:
        df: Road Network rows read through `opendata.read_raw`, with
            `centerline_type`, `responsible_party_description` and
            `geometry` (WKT text in EPSG:4326).

    Returns:
        GeoDataFrame in EPSG:4326 with `kind` ("Road" or "Alley") and
        line geometry; rows without a geometry are dropped.
    """
    keep = df["centerline_type"].isin(KINDS) & (df["responsible_party_description"] == CITY)
    d = df.loc[keep & df["geometry"].notna() & (df["geometry"] != "")]
    g = gpd.GeoDataFrame({"kind": d["centerline_type"].to_numpy()},
                         geometry=gpd.GeoSeries.from_wkt(d["geometry"].to_numpy(), crs=CRS_LONLAT))
    return g[~g.geometry.is_empty].reset_index(drop=True)


def length_by_polygon(lines: gpd.GeoDataFrame, polygons: gpd.GeoDataFrame, key: str) -> pd.DataFrame:
    """Metres of road and of alley inside each polygon.

    Lines are cut at polygon edges, so a road crossing two areas counts its
    part in each and is never counted twice.

    Args:
        lines: Lines with a `kind` column ("Road" or "Alley"), any CRS.
        polygons: Areas with an id column `key`, any CRS.
        key: Name of the polygons' id column.

    Returns:
        DataFrame indexed by every `key` in `polygons` (in their order) with
        float columns `road_m` and `alley_m`, 0 where an area has none.
    """
    cut = gpd.overlay(lines.to_crs(CRS_METRIC), polygons[[key, "geometry"]].to_crs(CRS_METRIC),
                      how="intersection", keep_geom_type=True)
    cut["m"] = cut.length
    out = cut.pivot_table(index=key, columns="kind", values="m", aggfunc="sum")
    out = out.reindex(index=polygons[key], columns=list(KINDS)).fillna(0.0).astype(float)
    out.columns = ["road_m", "alley_m"]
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
