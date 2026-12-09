"""Valley Line West baseline: a dated snapshot of the corridor before the line opens.

    python scripts/vlw_baseline.py      # after build_measures.py

Writes (dated with the data pull):
- outputs/vlw_baseline_<pull>.csv         one row per VLW stop, the whole corridor, and comparison areas
- outputs/vlw_baseline_<pull>.geojson     stop catchments with the same fields (for ArcGIS)
- outputs/vlw_by_year_<pull>.csv          homes permitted and development permits per stop per year
- outputs/vlw_pipeline_<pull>.csv         approved development permits for 20+ homes in the corridor, 2020 on
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd

from yeg_growth_atlas.baseline import build_period, catchments, is_new_residential, stated_dwellings
from yeg_growth_atlas.hexes import CRS_LONLAT, CRS_METRIC, H3_RES, distances_by_group
from yeg_growth_atlas.measures import account_tax, hex_ids, is_residential, rate_lookup
from yeg_growth_atlas.opendata import latest_raw, read_raw

ROOT = Path(__file__).resolve().parents[1]
RAW, REF = ROOT / "data" / "raw", ROOT / "data" / "reference"
PROC, OUT = ROOT / "data" / "processed", ROOT / "outputs"
GEO = PROC / "geography.gpkg"

RADIUS = 800
SNAPSHOT_YEAR = 2026  # assessment year; values as of July 1, 2025
PIPELINE_FROM = "2023-01-01"  # development permits counted as the recent pipeline
BIG_PROJECT = 20
GROUP_LABEL = {"vlw": "Valley Line West corridor", "vlse": "Valley Line SE corridor",
               "capital_metro": "Capital & Metro corridor"}
PERIODS = ["before_1960", "1960_1979", "1980_1999", "2000_2014", "2015_on"]


def points(df: pd.DataFrame, lat="lat", lon="lon") -> gpd.GeoDataFrame:
    """Table with lat/lon columns as a point GeoDataFrame.

    Args:
        df: Rows with latitude and longitude columns.
        lat: Name of the latitude column.
        lon: Name of the longitude column.

    Returns:
        The same rows as points in EPSG:4326.
    """
    return gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df[lon], df[lat]), crs=CRS_LONLAT)


def accounts_2026(stations, hy) -> pd.DataFrame:
    """2026 assessment accounts with tax, age, likely-exempt value and station distances.

    Args:
        stations: The stations layer.
        hy: hex_year.parquet, used for each hexagon's 2023 likely-exempt share.

    Returns:
        One row per located account: value, tax_full_rate, res (1/0), period
        (build period, residential only), value_likely_exempt, and
        dist_<group> / station_<group> for every line group.
    """
    cols = ["account_number", "assessed_value", "latitude", "longitude", "assessment_class_1",
            "assessment_class_pct_1", "assessment_class_2", "assessment_class_pct_2",
            "assessment_class_3", "assessment_class_pct_3"]
    a = read_raw(latest_raw(RAW, "assessment_current"), cols)
    info = read_raw(latest_raw(RAW, "property_info_current"), ["account_number", "year_built"])
    a = a.merge(info.drop_duplicates("account_number"), on="account_number", how="left")
    a["year"] = SNAPSHOT_YEAR
    a["value"] = pd.to_numeric(a["assessed_value"], errors="coerce")
    a["lat"] = pd.to_numeric(a.pop("latitude"), errors="coerce")
    a["lon"] = pd.to_numeric(a.pop("longitude"), errors="coerce")
    a = a[a["lat"].notna()].reset_index(drop=True)
    a["tax_full_rate"] = account_tax(a, rate_lookup(pd.read_csv(REF / "tax_rates.csv", dtype=str)))
    a["res"] = is_residential(a).astype(int)
    a["period"] = build_period(a["year_built"]).where(a["res"] == 1)
    # Approximate exempt value: each account takes its hexagon's 2023 likely-exempt share.
    a["h3"] = hex_ids(a["lat"], a["lon"], H3_RES)
    ex = hy.loc[hy["year"] == 2023].set_index("h3")["likely_exempt_share_2023"]
    a["value_likely_exempt"] = a["value"] * a["h3"].map(ex).fillna(0)
    return pd.concat([a, distances_by_group(points(a), stations)], axis=1)


def dev_permits(stations) -> pd.DataFrame:
    """Approved development permits for new residential buildings, with station distances.

    Args:
        stations: The stations layer.

    Returns:
        One row per located permit with date, year, dwellings_stated, address
        fields, and dist_<group> / station_<group> for every line group.
    """
    d = read_raw(latest_raw(RAW, "development_permits"),
                 ["row_id", "permit_type", "permit_date", "status", "description_of_development", "address",
                  "neighbourhood", "zoning", "latitude", "longitude"])
    d = d[(d["status"] == "Approved") & d["description_of_development"].map(is_new_residential)].copy()
    d["date"] = pd.to_datetime(d["permit_date"], format="mixed", errors="coerce")
    d["year"] = d["date"].dt.year
    d["dwellings_stated"] = d["description_of_development"].map(stated_dwellings)
    d["lat"] = pd.to_numeric(d.pop("latitude"), errors="coerce")
    d["lon"] = pd.to_numeric(d.pop("longitude"), errors="coerce")
    d = d[d["lat"].notna()].reset_index(drop=True)
    return pd.concat([d, distances_by_group(points(d), stations)], axis=1)


def summarize(a, p, d, area_ha) -> dict:
    """Snapshot numbers for one area, given the rows that fall inside it.

    Args:
        a: 2026 accounts inside the area (from `accounts_2026`).
        p: Located building permits inside the area.
        d: Development permits inside the area (from `dev_permits`).
        area_ha: Land area in hectares.

    Returns:
        Dict of baseline fields: accounts, homes per hectare, value and tax
        (totals and per hectare), likely-exempt and residential value shares,
        age of homes by period, homes permitted by period, and recent
        development-permit counts. Field meanings are in docs/VLW_BASELINE.md.
    """
    res = a[a["res"] == 1]
    r = {
        "area_ha": area_ha,
        "accounts_2026": len(a),
        "residential_accounts_2026": len(res),
        "residential_accounts_per_ha": len(res) / area_ha,
        "value_2026": a["value"].sum(),
        "value_per_ha_2026": a["value"].sum() / area_ha,
        "tax_full_rate_2026": a["tax_full_rate"].sum(),
        "tax_full_rate_per_ha_2026": a["tax_full_rate"].sum() / area_ha,
        "likely_exempt_value_share": a["value_likely_exempt"].sum() / a["value"].sum() if len(a) else float("nan"),
        "residential_value_share": res["value"].sum() / a["value"].sum() if len(a) else float("nan"),
    }
    known = res["period"].notna().sum()
    for per in PERIODS:
        r[f"res_built_{per}_share"] = (res["period"] == per).sum() / known if known else float("nan")
    r["units_gross_2009_2015"] = p.loc[p["year"].between(2009, 2015), "units_gross"].sum()
    r["units_gross_2016_2026"] = p.loc[p["year"].between(2016, 2026), "units_gross"].sum()
    r["units_removed_2009_2026"] = p["units_removed"].sum()
    r["units_net_2009_2026"] = p["units_net"].sum()
    r["units_gross_2024_2026"] = p.loc[p["year"].between(2024, 2026), "units_gross"].sum()
    recent = d[d["date"] >= PIPELINE_FROM]
    r["dp_new_residential_2023_2026"] = len(recent)
    r["dp_dwellings_stated_2023_2026"] = recent["dwellings_stated"].sum()
    r["dp_dwellings_unstated_2023_2026"] = int(recent["dwellings_stated"].isna().sum())
    return r


def main() -> None:
    """Build the baseline tables and GeoJSON for the VLW stops, corridors and city."""
    pull = latest_raw(RAW, "assessment_current").stem.rsplit("_", 1)[1]
    stations = gpd.read_file(GEO, layer="stations")
    boundary = gpd.read_file(GEO, layer="boundary").to_crs(CRS_METRIC).union_all()
    hy = pd.read_parquet(PROC / "hex_year.parquet")
    p = pd.read_parquet(PROC / "permits_dist.parquet")
    print("reading 2026 assessments and development permits...", flush=True)
    a = accounts_2026(stations, hy)
    d = dev_permits(stations)

    vlw = stations[stations["group"] == "vlw"].to_crs(CRS_METRIC)
    cat = catchments(vlw, RADIUS, clip=boundary)
    open_lines = stations[stations["group"] != "vlw"].to_crs(CRS_METRIC).buffer(RADIUS).union_all()
    cat["share_within_800m_of_open_line"] = cat.intersection(open_lines).area / cat.area

    rows = []
    for _, c in cat.iterrows():
        stop = c["station_name"]
        sel = lambda t: t[(t["dist_vlw"] <= RADIUS) & (t["station_vlw"] == stop)]  # noqa: E731
        rows.append({"area": stop, "area_type": "vlw_stop",
                     "share_within_800m_of_open_line": c["share_within_800m_of_open_line"],
                     **summarize(sel(a), sel(p), sel(d), c["area_ha"])})
    for grp, label in GROUP_LABEL.items():
        s = stations[stations["group"] == grp].to_crs(CRS_METRIC)
        area = s.buffer(RADIUS).union_all().intersection(boundary).area / 10_000
        sel = lambda t: t[t[f"dist_{grp}"] <= RADIUS]  # noqa: E731
        share_open = (s.buffer(RADIUS).union_all().intersection(open_lines).area / 10_000 / area
                      if grp == "vlw" else float("nan"))
        rows.append({"area": label, "area_type": "corridor", "share_within_800m_of_open_line": share_open,
                     **summarize(sel(a), sel(p), sel(d), area)})
    # Downtown stops sit inside existing-line catchments; this row is the part of the
    # corridor that the new line serves for the first time.
    new_stops = set(cat.loc[cat["share_within_800m_of_open_line"] < 0.5, "station_name"])
    nsel = lambda t: t[(t["dist_vlw"] <= RADIUS) & t["station_vlw"].isin(new_stops)]  # noqa: E731
    rows.append({"area": "Valley Line West, stops beyond existing lines", "area_type": "corridor",
                 "share_within_800m_of_open_line": float("nan"),
                 **summarize(nsel(a), nsel(p), nsel(d),
                             cat.loc[cat["station_name"].isin(new_stops), "area_ha"].sum())})
    rows.append({"area": "City of Edmonton", "area_type": "city",
                 **summarize(a, p, d, boundary.area / 10_000)})
    base = pd.DataFrame(rows)
    city = base.set_index("area").loc["City of Edmonton"]
    for c in ["area_ha", "residential_accounts_2026", "value_2026", "units_gross_2016_2026",
              "dp_dwellings_stated_2023_2026"]:
        base[f"{c}_share_of_city"] = base[c] / city[c]
    base.insert(0, "snapshot", f"assessment {SNAPSHOT_YEAR} (values at 2025-07-01); permits to {pull}")

    OUT.mkdir(parents=True, exist_ok=True)
    base.to_csv(OUT / f"vlw_baseline_{pull}.csv", index=False)
    geo = cat[["station_name", "geometry"]].merge(base.drop(columns=["area_ha"]), left_on="station_name",
                                                 right_on="area").drop(columns=["area"])
    geo["area_ha"] = cat["area_ha"].to_numpy()
    geo.to_crs(CRS_LONLAT).to_file(OUT / f"vlw_baseline_{pull}.geojson", driver="GeoJSON")

    # per stop per year
    pin = p[p["dist_vlw"] <= RADIUS].assign(stop=lambda t: t["station_vlw"])
    din = d[d["dist_vlw"] <= RADIUS].assign(stop=lambda t: t["station_vlw"])
    by = pin.groupby(["stop", "year"])[["units_gross", "units_removed", "units_net"]].sum().join(
        din.groupby(["stop", "year"]).agg(dp_new_residential=("row_id", "size"),
                                         dp_dwellings_stated=("dwellings_stated", "sum")), how="outer")
    by.fillna(0).reset_index().to_csv(OUT / f"vlw_by_year_{pull}.csv", index=False)

    big = din[(din["dwellings_stated"] >= BIG_PROJECT) & (din["date"] >= "2020-01-01")]
    big = big.sort_values("date")[["date", "stop", "dist_vlw", "address", "neighbourhood", "zoning",
                                   "dwellings_stated", "permit_type", "description_of_development"]]
    big.to_csv(OUT / f"vlw_pipeline_{pull}.csv", index=False)

    show = base.set_index("area")[["area_ha", "residential_accounts_per_ha", "value_per_ha_2026",
                                   "tax_full_rate_per_ha_2026", "likely_exempt_value_share",
                                   "units_gross_2016_2026", "units_gross_2024_2026",
                                   "dp_dwellings_stated_2023_2026", "share_within_800m_of_open_line"]]
    with pd.option_context("display.width", 250, "display.max_columns", 20):
        print(show.round(2).to_string())
        print("\nshares of city:")
        print(base.set_index("area").filter(like="_share_of_city").round(3).tail(5).to_string())
    print(f"\nbig pipeline projects (>= {BIG_PROJECT} stated homes, approved 2020 on): {len(big)}, "
          f"{big['dwellings_stated'].sum():,.0f} homes")
    print(big[["date", "stop", "address", "dwellings_stated"]].to_string(index=False))


if __name__ == "__main__":
    main()
