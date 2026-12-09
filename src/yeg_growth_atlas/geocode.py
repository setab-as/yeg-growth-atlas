"""Place building permits on the map using assessment address points.

`build_reference` turns assessment rows into lookup tables; `geocode` applies
the methods in the order fixed in docs/PLAN.md and records which one placed
each permit. Pure pandas: no files, no network.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .addresses import address_key, house_base, legal_key, parse_permit_addresses, plan_key, street_key

METHODS = ["address", "legal", "near_house", "plan", "neighbourhood"]
NEAR_HOUSE_MAX = 20  # house-number gap allowed for method 3


def build_reference(assess: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Lookup tables from assessment rows.

    `assess` needs: house_number, street_name, legal_description, neighbourhood,
    latitude, longitude (strings are fine). Several rows per key (condo units,
    several years) are summarised by the median point.

    Args:
        assess: Assessment rows with the columns above.

    Returns:
        Dict of tables, each with lat and lon: "address", "legal", "plan" and
        "neighbourhood" are indexed by their key; "street" has one row per
        (street, house number) for the nearest-house method.
    """
    a = pd.DataFrame({
        "addr": [address_key(h, s) for h, s in zip(assess["house_number"], assess["street_name"])],
        "legal": assess["legal_description"].map(legal_key),
        "plan": assess["legal_description"].map(plan_key),
        "street": assess["street_name"].map(street_key),
        "house_n": assess["house_number"].map(house_base),
        "hood": assess["neighbourhood"].str.upper().str.strip(),
        "lat": pd.to_numeric(assess["latitude"], errors="coerce"),
        "lon": pd.to_numeric(assess["longitude"], errors="coerce"),
    }).dropna(subset=["lat", "lon"])

    def centre(col):
        """Median point of every key in one column.

        Args:
            col: Key column of `a` ("addr", "legal", "plan" or "hood").

        Returns:
            lat and lon indexed by key; rows without a key are dropped.
        """
        return a.dropna(subset=[col]).groupby(col)[["lat", "lon"]].median()

    street_pts = (a.dropna(subset=["street", "house_n"])
                  .groupby(["street", "house_n"])[["lat", "lon"]].median().reset_index())
    street_pts["house_n"] = street_pts["house_n"].astype("int64")
    return {
        "address": centre("addr"),
        "legal": centre("legal"),
        "plan": centre("plan"),
        "street": street_pts,
        "neighbourhood": centre("hood"),
    }


def _near_house(q: pd.DataFrame, street_pts: pd.DataFrame) -> pd.DataFrame:
    """Place permits at the nearest house number on the same street.

    Args:
        q: Parsed permits with street and house_base columns.
        street_pts: The "street" table from `build_reference`.

    Returns:
        lat and lon for permits with a house no more than NEAR_HOUSE_MAX
        numbers away, indexed like `q`; permits without one are left out.
    """
    q = q.dropna(subset=["street", "house_base"]).copy()
    if q.empty:
        return pd.DataFrame(columns=["lat", "lon"])
    q["house_n"] = q["house_base"].astype("int64")
    q = q.reset_index().sort_values("house_n")
    ref = street_pts.sort_values("house_n")
    m = pd.merge_asof(q, ref, on="house_n", by="street", direction="nearest", tolerance=NEAR_HOUSE_MAX)
    return m.set_index(q.columns[0])[["lat", "lon"]].dropna()


def geocode(permits: pd.DataFrame, ref: dict[str, pd.DataFrame], methods=METHODS) -> pd.DataFrame:
    """Coordinates for each permit from its address or legal description.

    Methods are tried in order; each permit keeps the first one that places it.

    Args:
        permits: Permits with address, legal_description and neighbourhood.
        ref: Lookup tables from `build_reference`.
        methods: Method names to try, in order (subset of METHODS).

    Returns:
        DataFrame aligned to `permits.index` with lat, lon and method
        (None and NaN where nothing matched).
    """
    p = parse_permit_addresses(permits["address"])
    p["addr"] = [f"{h}|{s}" if h and s else None for h, s in zip(p["house"], p["street"])]
    p["legal"] = permits["legal_description"].map(legal_key)
    p["plan"] = permits["legal_description"].map(plan_key)
    p["hood"] = permits["neighbourhood"].str.upper().str.strip()

    out = pd.DataFrame({"lat": np.nan, "lon": np.nan, "method": None}, index=permits.index)
    for method in methods:
        todo = out["method"].isna()
        if not todo.any():
            break
        q = p[todo]
        if method == "near_house":
            hit = _near_house(q, ref["street"])
        else:
            col = {"address": "addr", "legal": "legal", "plan": "plan", "neighbourhood": "hood"}[method]
            hit = q[[col]].join(ref[method], on=col)[["lat", "lon"]].dropna()
        out.loc[hit.index, ["lat", "lon"]] = hit[["lat", "lon"]].to_numpy()
        out.loc[hit.index, "method"] = method
    return out


def haversine_m(lat1, lon1, lat2, lon2) -> np.ndarray:
    """Great-circle distance in metres (accurate to well under 1 m at city scale).

    Args:
        lat1: Latitudes of the first points (degrees).
        lon1: Longitudes of the first points.
        lat2: Latitudes of the second points.
        lon2: Longitudes of the second points.

    Returns:
        Float array of distances; NaN where any coordinate is missing.
    """
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(x, dtype=float)) for x in (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * np.arcsin(np.sqrt(a))


def accuracy(true_lat, true_lon, got: pd.DataFrame, within_m: float = 50) -> dict:
    """How many permits were placed close to their true point.

    Args:
        true_lat: True latitudes.
        true_lon: True longitudes.
        got: Output of `geocode` for the same permits, in the same order.
        within_m: Distance in metres that counts as correct.

    Returns:
        Dict with "n", "share_within" (unmatched permits count as misses) and
        "by_method" (a table of count, share within and median error per method).
    """
    d = haversine_m(true_lat, true_lon, got["lat"], got["lon"])
    ok = np.nan_to_num(d, nan=np.inf) <= within_m
    by = pd.DataFrame({"method": got["method"].fillna("none"), "ok": ok, "d": d})
    return {
        "n": len(by),
        "share_within": float(ok.mean()) if len(by) else float("nan"),
        "by_method": by.groupby("method").agg(n=("ok", "size"), share_within=("ok", "mean"),
                                              median_m=("d", "median")).reset_index(),
    }
