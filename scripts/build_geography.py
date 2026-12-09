"""Build the geography layers: city boundary, stations, LRT lines, H3 hexes with rings.

    python scripts/build_geography.py

Reads the latest pulls in data/raw/ and writes data/processed/geography.gpkg
(layers: boundary, stations, lines, hexes) plus a short summary on stdout.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely import wkt
from shapely.geometry import LineString, MultiLineString, Point
from shapely.ops import unary_union

from yeg_growth_atlas.hexes import (
    CRS_LONLAT,
    CRS_METRIC,
    H3_RES,
    LINE_GROUP,
    distances_by_group,
    hex_grid,
    ring_label,
    station_key,
)
from yeg_growth_atlas.opendata import latest_raw, read_raw

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REF = ROOT / "data" / "reference"
OUT = ROOT / "data" / "processed" / "geography.gpkg"

KML = "{http://www.opengis.net/kml/2.2}"

# Reference stations with no published location; listed, not mapped.
UNLOCATED_OK = {"NAIT (temporary)"}

# OSM element ids used (stations missing from the City's stop table).
OSM_STATIONS = {11969599678: "NAIT/Blatchford Market", 11969957456: "Blatchford Gate"}


def latest(folder: Path, pattern: str) -> Path:
    """Newest file matching a pattern (names carry the pull date, so sorting works).

    Args:
        folder: Folder to search.
        pattern: Glob pattern, e.g. "vlw_map_*.kml".

    Returns:
        Path of the last match in name order.

    Raises:
        SystemExit: If nothing matches, with a hint to run scripts/pull_extra.py.
    """
    files = sorted(folder.glob(pattern))
    if not files:
        raise SystemExit(f"missing {folder / pattern}: run scripts/pull_extra.py")
    return files[-1]


def city_boundary() -> gpd.GeoDataFrame:
    """City outline, as the union of the current neighbourhoods.

    Returns:
        (boundary, neighbourhoods): a one-row GeoDataFrame named
        "City of Edmonton", and the current neighbourhood polygons; both in
        EPSG:4326.
    """
    n = read_raw(latest_raw(RAW, "neighbourhoods"))
    n = n[n["effective_end_date"].isna()]
    g = gpd.GeoDataFrame(n, geometry=n["geometry_multipolygon"].map(wkt.loads), crs=CRS_LONLAT)
    g = g.drop(columns="geometry_multipolygon")
    # Dissolve in metres and close slivers between neighbourhood polygons.
    m = g.to_crs(CRS_METRIC)
    outline = unary_union(m.geometry.buffer(1)).buffer(-1)
    boundary = gpd.GeoDataFrame({"name": ["City of Edmonton"]}, geometry=[outline], crs=CRS_METRIC)
    return boundary.to_crs(CRS_LONLAT), g


def candidate_points() -> pd.DataFrame:
    """Station locations from every source, one row per (source, key).

    Order matters: City stops first, then the City VLW map (KML), then
    OpenStreetMap, so `stations` keeps the best source for each station.

    Returns:
        DataFrame with key (from `station_key`), lon, lat and loc_source.
    """
    rows = []

    stops = read_raw(latest_raw(RAW, "lrt_stops"))
    stops["key"] = stops["lrt_stop_description"].map(station_key)
    # Two platforms per station: use their midpoint.
    for key, s in stops.groupby("key"):
        rows.append({"key": key, "lon": s["longitude"].astype(float).mean(),
                     "lat": s["latitude"].astype(float).mean(), "loc_source": "City LRT stops (fhxi-cnhe)"})

    kml = ET.parse(latest(RAW / "city_vlw", "vlw_map_*.kml")).getroot()
    for folder in kml.iter(KML + "Folder"):
        if folder.findtext(KML + "name") != "Valley Line: West":
            continue
        for p in folder.findall(KML + "Placemark"):
            name = p.findtext(KML + "name") or ""
            if not name.rstrip().endswith(("Stop", "Station")):
                continue  # bridges, transit centres, park 'n' ride
            lon, lat, *_ = map(float, p.findtext(f".//{KML}coordinates").strip().split(","))
            rows.append({"key": station_key(name), "lon": lon, "lat": lat, "loc_source": "City VLW map (KML)"})

    osm = json.loads(latest(RAW / "osm", "osm_lrt_*.json").read_text(encoding="utf-8"))["elements"]
    for e in osm:
        if e["type"] == "node" and e["id"] in OSM_STATIONS:
            rows.append({"key": station_key(OSM_STATIONS[e["id"]]), "lon": e["lon"], "lat": e["lat"],
                         "loc_source": f"OpenStreetMap node {e['id']}"})
    return pd.DataFrame(rows)


def stations() -> gpd.GeoDataFrame:
    """Reference station list (data/reference/stations.csv) with a location for each.

    Returns:
        GeoDataFrame in EPSG:4326, one row per station per line, with the
        reference columns, lon, lat, loc_source and group. Stations in
        UNLOCATED_OK are listed on stdout and left out.

    Raises:
        SystemExit: If any other station has no location.
    """
    ref = pd.read_csv(REF / "stations.csv", dtype=str, keep_default_na=False)
    ref["key"] = ref["station_name"].map(station_key)
    cand = candidate_points().drop_duplicates("key")  # City first, then KML, then OSM
    s = ref.merge(cand, on="key", how="left")
    missing = s[s["lon"].isna()]
    bad = set(missing["station_name"]) - UNLOCATED_OK
    if bad:
        raise SystemExit(f"no location for: {sorted(bad)}")
    if len(missing):
        print(f"not mapped (no published location): {sorted(missing['station_name'])}")
    s = s[s["lon"].notna()].copy()
    s["group"] = s["line"].map(LINE_GROUP)
    return gpd.GeoDataFrame(s.drop(columns="key"), geometry=[Point(x, y) for x, y in zip(s.lon, s.lat)],
                            crs=CRS_LONLAT)


def lines() -> gpd.GeoDataFrame:
    """LRT lines: open lines from the City's routes table, Valley Line West from the KML.

    Returns:
        GeoDataFrame in EPSG:4326 with line, status ("open" or
        "under_construction") and source.
    """
    r = read_raw(latest_raw(RAW, "lrt_routes"))
    city = gpd.GeoDataFrame(
        {"line": r["lrt_route_name"].replace({"Capital Line": "Capital", "Metro Line": "Metro",
                                              "Valley Line": "Valley Line SE"}),
         "status": "open", "source": "City LRT Routes (rpjw-4jft)"},
        geometry=r["lrt_route"].map(wkt.loads), crs=CRS_LONLAT)

    kml = ET.parse(latest(RAW / "city_vlw", "vlw_map_*.kml")).getroot()
    parts = []
    for folder in kml.iter(KML + "Folder"):
        if folder.findtext(KML + "name") == "Valley Line: West LRT Line":
            for ls in folder.iter(KML + "LineString"):
                pts = [tuple(map(float, c.split(",")[:2])) for c in ls.findtext(KML + "coordinates").split()]
                parts.append(LineString(pts))
    vlw = gpd.GeoDataFrame({"line": ["Valley Line West"], "status": ["under_construction"],
                            "source": ["City VLW map (KML)"]}, geometry=[MultiLineString(parts)], crs=CRS_LONLAT)
    return pd.concat([city, vlw], ignore_index=True)


def hexes(boundary: gpd.GeoDataFrame, hoods: gpd.GeoDataFrame, st: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """H3 grid over the city with station distances, rings and neighbourhood.

    Distances are measured from a point inside each (clipped) hexagon.

    Args:
        boundary: City outline from `city_boundary`.
        hoods: Neighbourhood polygons from `city_boundary`.
        st: Stations from `stations`.

    Returns:
        The `hex_grid` output plus dist_<group> and station_<group> per line
        group, dist_open (nearest open station), ring_* bands, neighbourhood
        and planning_district.
    """
    h = hex_grid(boundary.geometry.iloc[0], H3_RES)
    pts = gpd.GeoDataFrame(geometry=h.to_crs(CRS_METRIC).representative_point(), crs=CRS_METRIC)
    d = distances_by_group(pts, st)
    h = pd.concat([h, d], axis=1)
    h["dist_open"] = h[["dist_capital_metro", "dist_vlse"]].min(axis=1)  # stations open in 2026
    for c in ["dist_open", "dist_capital_metro", "dist_vlse", "dist_vlw"]:
        h["ring_" + c.removeprefix("dist_")] = ring_label(h[c])
    nb = gpd.sjoin(pts.to_crs(CRS_LONLAT), hoods[["neighbourhood_name", "planning_district", "geometry"]],
                   how="left", predicate="within")
    nb = nb[~nb.index.duplicated()]
    h["neighbourhood"] = nb["neighbourhood_name"]
    h["planning_district"] = nb["planning_district"]
    for c in h.columns:
        if c.startswith("dist_"):
            h[c] = h[c].round(1)
    return h


def main() -> None:
    """Build all four layers, write the GeoPackage and print a summary."""
    boundary, hoods = city_boundary()
    st = stations()
    ln = lines()
    hx = hexes(boundary, hoods, st)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        OUT.unlink()
    for name, layer in [("boundary", boundary), ("stations", st), ("lines", ln), ("hexes", hx)]:
        layer.to_file(OUT, layer=name, driver="GPKG")

    area_km2 = boundary.to_crs(CRS_METRIC).area.iloc[0] / 1e6
    print(f"boundary: {area_km2:,.0f} km² from {len(hoods)} neighbourhoods")
    print(f"stations: {len(st)} rows, {st['station_name'].nunique()} stations; by line:")
    print(st.groupby(["line", "loc_source"]).size().to_string())
    print(f"hexes: {len(hx):,} (res {H3_RES}), {hx['area_ha'].sum() / 100:,.0f} km²; "
          f"no neighbourhood: {hx['neighbourhood'].isna().sum()}")
    for ring in ["ring_open", "ring_vlse", "ring_vlw"]:
        print(f"{ring}: " + ", ".join(f"{k} {v / 100:,.1f} km²" for k, v in
                                      hx.groupby(ring)["area_ha"].sum().items()))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
