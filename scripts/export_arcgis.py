"""Write the ArcGIS-ready GeoPackage and tables for building the map in ArcGIS Pro.

    python scripts/export_arcgis.py

Output: outputs/yeg_growth_atlas.gpkg with layers
    boundary, lines, stations, station_rings, hexes, hex_year, permits, vlw_baseline
and outputs/*.csv tables. Field meanings are in docs/MAP_GUIDE.md.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd

from yeg_growth_atlas.hexes import CRS_LONLAT, CRS_METRIC

ROOT = Path(__file__).resolve().parents[1]
PROC, OUT = ROOT / "data" / "processed", ROOT / "outputs"
GEO = PROC / "geography.gpkg"
GPKG = OUT / "yeg_growth_atlas.gpkg"

MIN_VALUE_PER_HA_FOR_CHANGE = 100_000  # 2025 $/ha in 2012; below this a hex was essentially unbuilt

GROUP_LABEL = {"capital_metro": "Capital & Metro lines", "vlse": "Valley Line Southeast",
               "vlw": "Valley Line West (under construction)"}


def rings(stations: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """400 m and 800 m buffers around each line group's stations, dissolved.

    Args:
        stations: The stations layer, with a group column.

    Returns:
        GeoDataFrame in EPSG:4326, one row per (group, distance), with
        group, line_label and within_m.
    """
    rows = []
    m = stations.to_crs(CRS_METRIC)
    for g, s in m.groupby("group"):
        for d in (400, 800):
            rows.append({"group": g, "line_label": GROUP_LABEL[g], "within_m": d,
                         "geometry": s.buffer(d).union_all()})
    return gpd.GeoDataFrame(rows, crs=CRS_METRIC).to_crs(CRS_LONLAT)


def hex_summary(hexes: gpd.GeoDataFrame, hy: pd.DataFrame) -> gpd.GeoDataFrame:
    """One row per hexagon with the summary fields used on the map.

    Args:
        hexes: The hexes layer from geography.gpkg.
        hy: hex_year.parquet from build_measures.py.

    Returns:
        `hexes` plus 2012 and 2026 value per hectare, real change since 2012
        (only where the hexagon was built up in 2012), tax at full rates,
        accounts, new homes by period, the likely-exempt share and the
        small_edge_cell flag. Field meanings are in docs/MAP_GUIDE.md.
    """
    y = hy.set_index(["h3", "year"])

    def pick(col, year):
        """One column for one year, indexed by h3.

        Args:
            col: Column of hex_year.
            year: Year to take.

        Returns:
            Series indexed by h3.
        """
        return y.xs(year, level="year")[col]

    h = hexes.set_index("h3")
    h["value_per_ha_2012"] = pick("value_per_ha", 2012)
    h["value_per_ha_2026"] = pick("value_per_ha", 2026)
    h["value_real_per_ha_2012"] = pick("value_real_per_ha", 2012)
    # Change only where something was there in 2012; new suburbs would divide by ~0.
    built_2012 = h["value_real_per_ha_2012"] >= MIN_VALUE_PER_HA_FOR_CHANGE
    h["value_real_chg_pct_2012_2026"] = ((h["value_per_ha_2026"] / h["value_real_per_ha_2012"] - 1) * 100) \
        .where(built_2012)
    h["tax_full_rate_per_ha_2026"] = pick("tax_muni_per_ha", 2026)
    h["accounts_2026"] = pick("n_accounts", 2026)
    early = hy[hy["year"].between(2009, 2015)].groupby("h3")
    late = hy[hy["year"].between(2016, 2026)].groupby("h3")
    h["units_gross_2009_2015"] = early["units_gross"].sum()
    h["units_gross_2016_2026"] = late["units_gross"].sum()
    h["units_net_2009_2026"] = hy.groupby("h3")["units_net"].sum()
    h["units_gross_per_ha_2016_2026"] = h["units_gross_2016_2026"] / h["area_ha"]
    h["likely_exempt_share_2023"] = y.xs(2023, level="year")["likely_exempt_share_2023"]
    # Tiny edge slivers give extreme per-hectare values; let the map hide them.
    h["small_edge_cell"] = (h["area_ha"] < 2).astype(int)
    return h.reset_index()


def main() -> None:
    """Write every layer of outputs/yeg_growth_atlas.gpkg, replacing the old file."""
    hexes = gpd.read_file(GEO, layer="hexes")
    stations = gpd.read_file(GEO, layer="stations")
    hy = pd.read_parquet(PROC / "hex_year.parquet")
    permits = pd.read_parquet(PROC / "permits_dist.parquet")

    OUT.mkdir(parents=True, exist_ok=True)
    if GPKG.exists():
        GPKG.unlink()

    for name in ("boundary", "lines"):
        gpd.read_file(GEO, layer=name).to_file(GPKG, layer=name, driver="GPKG")
    st = stations.drop(columns=["lon", "lat"], errors="ignore")
    st["line_label"] = st["group"].map(GROUP_LABEL)
    st.to_file(GPKG, layer="stations", driver="GPKG")
    rings(stations).to_file(GPKG, layer="station_rings", driver="GPKG")

    hs = hex_summary(hexes, hy)
    hs.to_file(GPKG, layer="hexes", driver="GPKG")

    keep = (hy["n_accounts"].fillna(0) > 0) | (hy["units_gross"] > 0) | (hy["units_removed"] > 0)
    t = hy[keep].copy()
    t["year_date"] = pd.to_datetime(t["year"].astype(str) + "-01-01")
    t = t[["h3", "year", "year_date", "area_ha", "n_accounts", "value", "value_per_ha", "value_real_per_ha",
           "tax_muni", "tax_muni_per_ha", "units_gross", "units_removed", "units_net", "units_gross_per_ha",
           "n_permits"]].rename(columns={"tax_muni": "tax_full_rate", "tax_muni_per_ha": "tax_full_rate_per_ha"})
    t = hexes[["h3", "geometry"]].merge(t, on="h3")
    gpd.GeoDataFrame(t, crs=hexes.crs).to_file(GPKG, layer="hex_year", driver="GPKG")

    p = permits[permits["units"] != 0].copy()
    p["permit_date"] = pd.to_datetime(p["permit_date"], errors="coerce", format="mixed")
    p["year_date"] = pd.to_datetime(p["year"].astype(str) + "-01-01")
    cols = ["permit_number", "year", "year_date", "permit_date", "units", "job_category", "building_type",
            "work_type", "address", "neighbourhood", "loc_method", "dist_capital_metro", "dist_vlse", "dist_vlw"]
    gpd.GeoDataFrame(p[cols], geometry=gpd.points_from_xy(p["lon"], p["lat"]), crs=CRS_LONLAT) \
        .to_file(GPKG, layer="permits", driver="GPKG")

    vlw = sorted(OUT.glob("vlw_baseline_*.geojson"))
    if vlw:  # from scripts/vlw_baseline.py
        gpd.read_file(vlw[-1]).to_file(GPKG, layer="vlw_baseline", driver="GPKG")

    print(f"wrote {GPKG} ({GPKG.stat().st_size / 1e6:.0f} MB): hexes {len(hs):,}, hex_year {len(t):,}, "
          f"permits {len(p):,}, stations {len(st)}")


if __name__ == "__main__":
    main()
