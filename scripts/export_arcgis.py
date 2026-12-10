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
from yeg_growth_atlas.measures import area_summary

ROOT = Path(__file__).resolve().parents[1]
PROC, OUT = ROOT / "data" / "processed", ROOT / "outputs"
GEO = PROC / "geography.gpkg"
GPKG = OUT / "yeg_growth_atlas.gpkg"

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
    h = hexes.set_index("h3").join(area_summary(hy, "h3"))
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
