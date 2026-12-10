"""Build the web map site: the page from web/ plus small GeoJSON files from the GeoPackage.

    python scripts/export_web.py

Reads outputs/yeg_growth_atlas.gpkg (from export_arcgis.py) and writes
outputs/site/ (index.html, app.js, style.css, data/*.geojson). Open
outputs/site/index.html through a local server to check it:

    python -m http.server -d outputs/site 8000

Publishing to GitHub Pages is in docs/WEB_MAP.md.
"""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

import geopandas as gpd

from yeg_growth_atlas.web import feature_collection, features, title_case, units_by_year

ROOT = Path(__file__).resolve().parents[1]
GPKG = ROOT / "outputs" / "yeg_growth_atlas.gpkg"
WEB = ROOT / "web"
SITE = ROOT / "outputs" / "site"
YEARS = range(2009, 2027)

HEX_PROPS = {
    "n": ("neighbourhood", None),
    "a": ("area_ha", 1),
    "v": ("value_per_ha_2026", 0),
    "t": ("tax_full_rate_per_ha_2026", 0),
    "c": ("value_real_chg_pct_2012_2026", 1),
    "x": ("likely_exempt_share_2023", 2),
    "h": ("units_gross_2016_2026", 0),
    **{f"u{y}": (f"u{y}", 0) for y in YEARS},
}
VLW_PROPS = {
    "n": ("station_name", None),
    "a": ("area_ha", 0),
    "d": ("residential_accounts_per_ha", 1),
    "v": ("value_per_ha_2026", 0),
    "h": ("units_gross_2016_2026", 0),
    "h3": ("units_gross_2024_2026", 0),
    "dp": ("dp_dwellings_stated_2023_2026", 0),
    "old": ("res_built_1960_1979_share", 2),
    "open": ("share_within_800m_of_open_line", 2),
}


def hexes() -> gpd.GeoDataFrame:
    """Hexagons for the web map, with homes permitted per year as columns.

    Leaves out small edge slivers (their per-hectare values are extreme) and
    hexagons with no value, no measured change and no homes permitted.

    Returns:
        GeoDataFrame in EPSG:4326 with the HEX_PROPS source columns.
    """
    h = gpd.read_file(GPKG, layer="hexes")
    hy = gpd.read_file(GPKG, layer="hex_year", columns=["h3", "year", "units_gross"], read_geometry=False)
    h = h.merge(units_by_year(hy, YEARS), left_on="h3", right_index=True, how="left")
    u = [f"u{y}" for y in YEARS]
    h[u] = h[u].fillna(0)
    h["neighbourhood"] = h["neighbourhood"].map(title_case)
    keep = (h["small_edge_cell"] == 0) & (
        (h["value_per_ha_2026"] > 0) | h["value_real_chg_pct_2012_2026"].notna() | (h[u].sum(axis=1) > 0))
    return h[keep].to_crs("EPSG:4326")


def write(name: str, feats: list[dict]) -> None:
    """Write one GeoJSON file into the site's data folder and report its size.

    Args:
        name: File name without extension.
        feats: Features from `features`.
    """
    path = SITE / "data" / f"{name}.geojson"
    path.write_text(feature_collection(feats), encoding="utf-8")
    print(f"  {path.name}: {len(feats):,} features, {path.stat().st_size / 1e6:.2f} MB")


def main() -> None:
    """Copy the page files and write every GeoJSON layer into outputs/site/."""
    if not GPKG.exists():
        raise SystemExit(f"{GPKG} not found: run scripts/export_arcgis.py first")
    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "data").mkdir(parents=True)
    for f in WEB.iterdir():
        if f.is_file():
            shutil.copy2(f, SITE / f.name)
    print(f"building {SITE}")

    write("hexes", features(hexes(), HEX_PROPS, drop_zero=[f"u{y}" for y in YEARS]))

    lines = gpd.read_file(GPKG, layer="lines").to_crs("EPSG:4326")
    write("lines", features(lines, {"line": ("line", None), "status": ("status", None)}))

    st = gpd.read_file(GPKG, layer="stations").to_crs("EPSG:4326")
    write("stations", features(st, {"n": ("station_name", None), "line": ("line", None),
                                    "status": ("status", None)}))

    rings = gpd.read_file(GPKG, layer="station_rings").to_crs("EPSG:4326")
    rings = rings[rings["within_m"] == 800]
    write("rings", features(rings, {"group": ("group", None)}))

    b = gpd.read_file(GPKG, layer="boundary").to_crs("EPSG:4326")
    write("boundary", features(b, {"n": ("name", None)}))

    vlw = gpd.read_file(GPKG, layer="vlw_baseline").to_crs("EPSG:4326")
    write("vlw", features(vlw, VLW_PROPS))

    snapshot = vlw["snapshot"].iloc[0] if "snapshot" in vlw else ""
    (SITE / "data" / "meta.json").write_text(json.dumps(
        {"built": date.today().isoformat(), "snapshot": snapshot, "years": [min(YEARS), max(YEARS)]}),
        encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()
