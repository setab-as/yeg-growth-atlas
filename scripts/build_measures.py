"""Build the atlas measures from assessments, located permits and the hex grid.

    python scripts/build_measures.py

Writes:
- data/processed/hex_year.parquet   one row per hex x year (2009–2026)
- data/processed/permits_dist.parquet  located permits with hex and station distances
- outputs/citywide_by_year.csv       totals per year, with the City's own tax totals as a check
- outputs/ring_shares.csv            share of new units near each line, by year, plus baselines
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from yeg_growth_atlas.hexes import CRS_LONLAT, H3_RES, distances_by_group
from yeg_growth_atlas.measures import (
    account_tax,
    hex_ids,
    hex_year_sums,
    is_residential,
    per_hectare,
    rate_lookup,
    ring_shares,
    to_real,
)
from yeg_growth_atlas.opendata import latest_raw, read_raw

ROOT = Path(__file__).resolve().parents[1]
RAW, REF = ROOT / "data" / "raw", ROOT / "data" / "reference"
PROC, OUT = ROOT / "data" / "processed", ROOT / "outputs"
GEO = PROC / "geography.gpkg"

BASE_YEAR = 2025  # real dollars: 2026 assessments value July 2025
LIKELY_EXEMPT_ZONES = {"US", "AJ"}  # Urban Services, Alternative Jurisdiction (pre-2024 zone codes)
GROUPS = ["capital_metro", "vlse", "vlw"]
ASSESS_COLS = ["year", "assessed_value", "latitude", "longitude",
               "assessment_class_1", "assessment_class_pct_1", "assessment_class_2",
               "assessment_class_pct_2", "assessment_class_3", "assessment_class_pct_3"]


def assessments() -> pd.DataFrame:
    """All assessment years in one table: historical (2012–2025) plus current (2026).

    Returns:
        One row per account per year with year, zoning (historical only),
        the class columns, numeric value, lat and lon.
    """
    hist = read_raw(latest_raw(RAW, "assessment_hist"), ["assessment_year", "zoning", *ASSESS_COLS[1:]])
    hist = hist.rename(columns={"assessment_year": "year"})
    cur = read_raw(latest_raw(RAW, "assessment_current"), ASSESS_COLS[1:])
    cur["year"] = "2026"
    a = pd.concat([hist, cur], ignore_index=True)
    a["year"] = a["year"].astype(int)
    a["lat"] = pd.to_numeric(a.pop("latitude"), errors="coerce")
    a["lon"] = pd.to_numeric(a.pop("longitude"), errors="coerce")
    a["value"] = pd.to_numeric(a["assessed_value"], errors="coerce")
    print(f"assessments: {len(a):,} account-years, {a['year'].min()}–{a['year'].max()}", flush=True)
    return a


def main() -> None:
    """Build hex_year, permit distances, city-wide totals and ring shares.

    Writes the files listed in the module docstring and prints a summary,
    including the check of computed tax against the City's bylaw totals.
    """
    hexes = gpd.read_file(GEO, layer="hexes")
    stations = gpd.read_file(GEO, layer="stations")
    rates = rate_lookup(pd.read_csv(REF / "tax_rates.csv", dtype=str))
    cpi = pd.read_csv(REF / "cpi_alberta.csv").set_index("year")["cpi_2002_100"]

    # --- assessments -> value and tax by hex-year
    a = assessments()
    a["tax_muni"] = account_tax(a, rates)
    a["value_real"] = to_real(a["value"], a["year"], cpi, BASE_YEAR)
    a["res"] = is_residential(a)
    a["value_res"] = a["value"].where(a["res"], 0)
    a["value_nonres"] = a["value"].where(~a["res"], 0)
    a["n_res"] = a["res"].astype(int)
    print(f"tax missing (unknown class or rate): {a['tax_muni'].isna().sum():,} accounts", flush=True)
    a["h3"] = hex_ids(a["lat"], a["lon"], H3_RES)
    # The open data includes tax-exempt property (hospitals, schools, government,
    # federal/provincial land) with no exemption flag. Flag value on zones where
    # most of it sits, using 2023 zoning (the last year before the 2024 Zoning
    # Bylaw renamed zones).
    z23 = a[a["year"] == 2023]
    flag = z23.assign(v_ex=z23["value"].where(z23["zoning"].isin(LIKELY_EXEMPT_ZONES), 0)) \
              .groupby("h3")[["v_ex", "value"]].sum()
    exempt_share = (flag["v_ex"] / flag["value"]).rename("likely_exempt_share_2023")
    av = hex_year_sums(a, ["value", "value_real", "tax_muni", "value_res", "value_nonres", "n_res"], "n_accounts")

    citywide = a.groupby("year").agg(
        accounts=("value", "size"), value=("value", "sum"), value_real=("value_real", "sum"),
        tax_muni=("tax_muni", "sum"), tax_missing_accounts=("tax_muni", lambda s: s.isna().sum()),
        outside_grid=("h3", lambda s: 0))
    in_grid = a["h3"].isin(set(hexes["h3"]))
    citywide["value_outside_grid"] = a.loc[~in_grid].groupby("year")["value"].sum()

    # 2012 residential accounts by distance: baseline for "share of existing homes near the line"
    base = a[(a["year"] == 2012) & a["res"] & a["lat"].notna()]
    base_pts = gpd.GeoDataFrame(base[["year"]].assign(w=1), geometry=gpd.points_from_xy(base["lon"], base["lat"]),
                                crs=CRS_LONLAT)
    base_d = pd.concat([base_pts.drop(columns="geometry"), distances_by_group(base_pts, stations)], axis=1)
    del a

    # --- permits -> units by hex-year, and distance to each line
    p = pd.read_parquet(PROC / "building_permits_located.parquet")
    p = p[p["loc_method"] != "none"].copy()
    p["year"] = p["year"].astype(int)
    p["h3"] = hex_ids(p["lat"], p["lon"], H3_RES)
    p["units_gross"] = p["units"].clip(lower=0)
    p["units_removed"] = (-p["units"]).clip(lower=0)
    p["units_net"] = p["units"]
    p["permits_adding"] = (p["units"] > 0).astype(int)
    pts = gpd.GeoDataFrame(p, geometry=gpd.points_from_xy(p["lon"], p["lat"]), crs=CRS_LONLAT)
    p = pd.concat([p, distances_by_group(pts, stations)], axis=1)
    pv = hex_year_sums(p, ["units_gross", "units_removed", "units_net", "permits_adding"], "n_permits")

    # --- hex x year table
    years = range(2009, 2027)
    grid = pd.MultiIndex.from_product([hexes["h3"], years], names=["h3", "year"]).to_frame(index=False)
    hy = grid.merge(av, on=["h3", "year"], how="left").merge(pv, on=["h3", "year"], how="left")
    for c in ["units_gross", "units_removed", "units_net", "permits_adding", "n_permits"]:
        hy[c] = hy[c].fillna(0)
    for c in ["value", "value_real", "tax_muni", "value_res", "value_nonres", "n_res", "n_accounts"]:
        hy.loc[hy["year"] >= 2012, c] = hy.loc[hy["year"] >= 2012, c].fillna(0)  # no data before 2012
    hy = hy.merge(hexes[["h3", "area_ha", "land_share"]], on="h3", how="left")
    hy = hy.merge(exempt_share, left_on="h3", right_index=True, how="left")
    hy = per_hectare(hy, ["value", "value_real", "tax_muni", "units_gross", "units_net"])

    PROC.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    hy.to_parquet(PROC / "hex_year.parquet", index=False)
    p.drop(columns=["geometry"], errors="ignore").to_parquet(PROC / "permits_dist.parquet", index=False)

    # --- citywide totals, with the City's published tax totals as a check
    units = p.groupby("year")[["units_gross", "units_removed", "units_net"]].sum()
    cw = citywide.drop(columns="outside_grid").join(units, how="outer").reset_index()
    check = pd.read_csv(REF / "tax_totals_check.csv")[["tax_year", "municipal_tax_total"]]
    cw = cw.merge(check.rename(columns={"tax_year": "year", "municipal_tax_total": "tax_muni_city_bylaw"}),
                  on="year", how="left")
    cw.to_csv(OUT / "citywide_by_year.csv", index=False)

    # --- ring shares: new units by line and year, plus land and 2012-homes baselines
    # Downtown is within 800 m of all three line groups, so also report without it.
    rs = pd.concat([
        ring_shares(p, "units_gross", GROUPS).assign(measure="new_units_gross"),
        ring_shares(p[p["neighbourhood"].str.upper() != "DOWNTOWN"], "units_gross", GROUPS)
        .assign(measure="new_units_gross_excl_downtown"),
    ]).rename(columns={"units_gross": "amount"})
    base_rows = []
    land_total = hexes["area_ha"].sum()
    for g in GROUPS:
        for m in (400, 800):
            base_rows.append({"year": None, "group": g, "within_m": m, "measure": "land_area_ha",
                              "amount": hexes.loc[hexes[f"dist_{g}"] <= m, "area_ha"].sum(),
                              "citywide": land_total})
            n = (base_d[f"dist_{g}"] <= m).sum()
            base_rows.append({"year": 2012, "group": g, "within_m": m, "measure": "residential_accounts_2012",
                              "amount": n, "citywide": len(base_d)})
    b = pd.DataFrame(base_rows)
    b["share"] = b["amount"] / b["citywide"]
    pd.concat([rs, b], ignore_index=True).to_csv(OUT / "ring_shares.csv", index=False)

    # --- summary
    pd.set_option("display.width", 200)
    show = cw.set_index("year")
    print("\ncitywide ($B, units):")
    print((show[["value", "value_real", "tax_muni"]] / 1e9).round(2)
          .join(show[["tax_muni_city_bylaw"]] / 1e9).join(show[["units_gross", "units_net", "tax_missing_accounts"]])
          .to_string(float_format=lambda x: f"{x:,.3f}"))
    print("\nbaselines:")
    print(b.pivot_table(index=["group", "within_m"], columns="measure", values="share").round(4).to_string())
    near = rs[rs["within_m"] == 800].pivot_table(index="year", columns=["measure", "group"], values="share")
    print("\nshare of new units (gross) within 800 m (all / excluding Downtown neighbourhood):")
    print(near.to_string(float_format=lambda x: f"{x:.1%}"))
    for y in (2020, 2021):
        r = cw.set_index("year").loc[y]
        print(f"{y}: computed municipal tax at full rates ${r['tax_muni'] / 1e9:.3f}B vs City bylaw "
              f"${r['tax_muni_city_bylaw'] / 1e9:.3f}B ({r['tax_muni'] / r['tax_muni_city_bylaw'] - 1:+.1%})")
    print(f"hexes where >50% of 2023 value is on likely-exempt zones (US/AJ): {(exempt_share > 0.5).sum()}")
    print(f"\nwrote {PROC / 'hex_year.parquet'} ({len(hy):,} rows) and outputs/*.csv")


if __name__ == "__main__":
    main()
