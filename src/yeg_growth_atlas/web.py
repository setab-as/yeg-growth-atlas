"""Small GeoJSON for the web map: short property names, rounded numbers and coordinates.

The web map loads every layer at once in the browser, so files are kept small:
coordinates are rounded to 5 decimals (about 1 m), properties use short keys, and
empty values (None, NaN, and zero homes in a year) are left out of a feature
instead of written as null.
"""

from __future__ import annotations

import json
import math
from typing import Any, Iterable, Mapping

import pandas as pd

COORD_DECIMALS = 5  # ~1 m at Edmonton's latitude; finer adds bytes, not detail


def round_coords(coords: Any, decimals: int = COORD_DECIMALS) -> Any:
    """Round every number in a GeoJSON coordinate array, at any nesting depth.

    Args:
        coords: A position, or a nested list of positions (as in
            `shapely.geometry.mapping(...)["coordinates"]`).
        decimals: Decimal places to keep.

    Returns:
        The same structure as lists, with every number rounded.
    """
    if isinstance(coords, (int, float)):
        return round(float(coords), decimals)
    return [round_coords(c, decimals) for c in coords]


def clean_value(v: Any, decimals: int | None = None) -> Any:
    """A JSON-safe property value, or None if it is missing.

    Args:
        v: A value from a DataFrame cell (may be NaN, NA, numpy numbers).
        decimals: If given, round numbers to this many places; 0 gives an int.

    Returns:
        None for missing values; a Python int, float or str otherwise.
    """
    if v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NA or v is pd.NaT:
        return None
    if hasattr(v, "item"):  # numpy scalar -> Python
        v = v.item()
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool) and decimals is not None:
        return int(round(v)) if decimals == 0 else round(float(v), decimals)
    return v


def features(df: pd.DataFrame, props: Mapping[str, tuple[str, int | None]],
             drop_zero: Iterable[str] = ()) -> list[dict]:
    """GeoJSON features from a GeoDataFrame, with renamed and rounded properties.

    Args:
        df: GeoDataFrame in EPSG:4326.
        props: Output key -> (source column, decimals or None). Decimals 0
            writes an int; None leaves the value as it is (e.g. text).
        drop_zero: Output keys to leave out when their value is 0 (sparse
            counts such as homes permitted in one year).

    Returns:
        List of GeoJSON Feature dicts. Missing values are left out.
    """
    from shapely.geometry import mapping

    zero = set(drop_zero)
    out = []
    for row in df.itertuples(index=False):
        r = row._asdict()
        p = {}
        for key, (col, dec) in props.items():
            v = clean_value(r[col], dec)
            if v is None or (key in zero and v == 0):
                continue
            p[key] = v
        g = mapping(r["geometry"])
        out.append({"type": "Feature", "properties": p,
                    "geometry": {"type": g["type"], "coordinates": round_coords(g["coordinates"])}})
    return out


def feature_collection(feats: list[dict]) -> str:
    """Compact GeoJSON text (no spaces) for a list of features.

    Args:
        feats: Features from `features`.

    Returns:
        A FeatureCollection as a JSON string.
    """
    return json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":"),
                      ensure_ascii=False)


def units_by_year(hex_year: pd.DataFrame, years: Iterable[int], col: str = "units_gross",
                  key: str = "h3") -> pd.DataFrame:
    """Homes permitted per area (hexagon by default) per year, one column per year.

    Args:
        hex_year: One row per (area, year) with the `col` column.
        years: Years to keep; each becomes a column "u<year>".
        col: Column to spread out.
        key: Area column, e.g. "h3" or "nbhd".

    Returns:
        DataFrame indexed by area with columns u<year>, 0 where nothing was permitted.
    """
    years = list(years)
    w = (hex_year[hex_year["year"].isin(years)]
         .pivot_table(index=key, columns="year", values=col, aggfunc="sum", fill_value=0)
         .reindex(columns=years, fill_value=0))
    w.columns = [f"u{y}" for y in w.columns]
    return w


def title_case(name: Any) -> Any:
    """Neighbourhood names from the City's all-caps form, e.g. "OLIVER" -> "Oliver".

    Args:
        name: Name as in the open data, or a missing value.

    Returns:
        The title-cased name; missing values unchanged.
    """
    if not isinstance(name, str):
        return name
    small = {"of", "and", "the"}
    words = name.title().split(" ")
    return " ".join(w.lower() if i and w.lower() in small else w for i, w in enumerate(words))


def stops_with_baseline(stations: "gpd.GeoDataFrame", baseline: pd.DataFrame,
                        name_col: str = "station_name") -> "gpd.GeoDataFrame":
    """Put each baseline row on its stop's point.

    Names are matched through `hexes.station_key`, so case, accents and the
    Cree syllabics in some City names don't break the join. A baseline stop
    with no point is an error rather than a silently missing circle.

    Args:
        stations: Stop points with a `name_col` column (the caller filters
            them to one line).
        baseline: One row per stop with a `name_col` column and the figures.
        name_col: Name column in both tables.

    Returns:
        GeoDataFrame of points, one per baseline row, with every baseline
        column and the stations' CRS.

    Raises:
        ValueError: If any baseline stop has no matching point; the message
            lists them.
    """
    import geopandas as gpd

    from yeg_growth_atlas.hexes import station_key

    pts = stations[[name_col, "geometry"]].assign(_k=stations[name_col].map(station_key))
    pts = pts.drop_duplicates("_k").set_index("_k")["geometry"]
    keys = baseline[name_col].map(station_key)
    missing = baseline.loc[~keys.isin(pts.index), name_col].tolist()
    if missing:
        raise ValueError(f"no stop point for: {', '.join(missing)}")
    return gpd.GeoDataFrame(baseline.reset_index(drop=True), geometry=pts.loc[keys].to_numpy(), crs=stations.crs)
