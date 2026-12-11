"""Build the web map site: the page from web/ plus small GeoJSON files from the GeoPackage.

    python scripts/export_web.py

Reads outputs/yeg_growth_atlas.gpkg (from export_arcgis.py) and
outputs/neighbourhoods.gpkg (from build_neighbourhoods.py), and writes
outputs/site/ (index.html, app.js, style.css, data/*.geojson). Open
outputs/site/index.html through a local server to check it:

    python -m http.server -d outputs/site 8000

Publishing to GitHub Pages is in docs/WEB_MAP.md.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd

from yeg_growth_atlas.web import feature_collection, features, stops_with_baseline, title_case, units_by_year

ROOT = Path(__file__).resolve().parents[1]
GPKG = ROOT / "outputs" / "yeg_growth_atlas.gpkg"
HOODS = ROOT / "outputs" / "neighbourhoods.gpkg"
HOOD_YEAR = ROOT / "data" / "processed" / "neighbourhood_year.parquet"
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
# Neighbourhoods: the same keys as hexagons, so the page can colour both the same way, plus totals
# for the pop-up: V value 2026, T tax at full rates 2026, k property accounts 2026; and the road
# measure (neighbourhoods only): r City local and collector street m, l alley m, A arterial m,
# q tax per metre of street and alley 2026, Q the same with arterials counted.
HOOD_PROPS = {**HEX_PROPS, "n": ("name", None), "a": ("area_ha", 0),
              "V": ("value_2026", 0), "T": ("tax_full_rate_2026", 0), "k": ("accounts_2026", 0),
              "r": ("road_m", 0), "l": ("alley_m", 0), "A": ("arterial_m", 0),
              "q": ("tax_per_road_m_2026", 0), "Q": ("tax_per_all_road_m_2026", 0)}
VLW_PROPS = {
    "n": ("station_name", None),
    "k": ("residential_accounts_2026", 0),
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

    Leaves out small edge slivers (their per-hectare values are extreme).
    Hexagons with no assessed property stay in, so the page can draw them as
    their own class (parks, river valley, roads) instead of leaving holes.

    Returns:
        GeoDataFrame in EPSG:4326 with the HEX_PROPS source columns.
    """
    h = gpd.read_file(GPKG, layer="hexes")
    hy = gpd.read_file(GPKG, layer="hex_year", columns=["h3", "year", "units_gross"], read_geometry=False)
    h = h.merge(units_by_year(hy, YEARS), left_on="h3", right_index=True, how="left")
    u = [f"u{y}" for y in YEARS]
    h[u] = h[u].fillna(0)
    h["neighbourhood"] = h["neighbourhood"].map(title_case)
    h["value_per_ha_2026"] = h["value_per_ha_2026"].fillna(0)
    return h[h["small_edge_cell"] == 0].to_crs("EPSG:4326")


def neighbourhoods() -> gpd.GeoDataFrame:
    """Neighbourhood polygons for the web map, with homes permitted per year as columns.

    Geometry is simplified by about 3 m (in EPSG:3400) to keep the file small;
    neighbours may then show hairline gaps, which are invisible at city scale.

    Returns:
        GeoDataFrame in EPSG:4326 with the HOOD_PROPS source columns,
        including 2026 value and tax totals.
    """
    if not HOODS.exists():
        raise SystemExit(f"{HOODS} not found: run scripts/build_neighbourhoods.py first")
    n = gpd.read_file(HOODS, layer="neighbourhoods")
    ny = pd.read_parquet(HOOD_YEAR, columns=["nbhd", "year", "units_gross"])
    n = n.merge(units_by_year(ny, YEARS, key="nbhd"), left_on="nbhd", right_index=True, how="left")
    u = [f"u{y}" for y in YEARS]
    n[u] = n[u].fillna(0)
    # Totals from the per-hectare figures and the exact (unrounded) area.
    n["value_2026"] = n["value_per_ha_2026"] * n["area_ha"]
    n["tax_full_rate_2026"] = n["tax_full_rate_per_ha_2026"] * n["area_ha"]
    n["geometry"] = n.geometry.to_crs("EPSG:3400").simplify(3).to_crs(n.crs)
    return n.to_crs("EPSG:4326")


def version_stamp(folder: Path) -> str:
    """Short hash of the page files and today's date, used to bust browser caches.

    GitHub Pages lets browsers keep files for 10 minutes; a new stamp in the
    page's links makes them fetch the new copies at once.

    Args:
        folder: The web/ folder.

    Returns:
        Eight hex characters.
    """
    h = hashlib.sha1(date.today().isoformat().encode())
    for f in sorted(folder.iterdir()):
        if f.is_file():
            h.update(f.read_bytes())
    return h.hexdigest()[:8]


def stamp_version(index: Path, version: str) -> None:
    """Add ?v=<version> to the page's own script and stylesheet links.

    app.js reads the stamp from its URL and adds it to the data URLs too.

    Args:
        index: The copied index.html.
        version: Stamp from `version_stamp`.
    """
    html = index.read_text(encoding="utf-8")
    for name in ('href="style.css"', 'src="app.js"'):
        if name not in html:
            raise SystemExit(f"{name} not found in {index}")
        html = html.replace(name, f'{name[:-1]}?v={version}"')
    index.write_text(html, encoding="utf-8")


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
    stamp_version(SITE / "index.html", version_stamp(WEB))
    print(f"building {SITE}")

    write("hexes", features(hexes(), HEX_PROPS, drop_zero=[f"u{y}" for y in YEARS]))
    write("hoods", features(neighbourhoods(), HOOD_PROPS, drop_zero=[f"u{y}" for y in YEARS]))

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

    # Valley Line West: one point per future stop, carrying its catchment's baseline figures.
    vlw = gpd.read_file(GPKG, layer="vlw_baseline", read_geometry=False)
    stops = stops_with_baseline(st[st["line"] == "Valley Line West"], vlw)
    write("vlw_stops", features(stops, VLW_PROPS))

    snapshot = vlw["snapshot"].iloc[0] if "snapshot" in vlw else ""
    (SITE / "data" / "meta.json").write_text(json.dumps(
        {"built": date.today().isoformat(), "snapshot": snapshot, "years": [min(YEARS), max(YEARS)]}),
        encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()
