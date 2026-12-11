"""Build the atlas measures by City neighbourhood instead of by hexagon.

    python scripts/build_neighbourhoods.py      (after build_measures.py)

Same measures as the hexagons (value, tax at full rates, real change since
2012, homes permitted), added up inside each current neighbourhood polygon.
Accounts and permits are placed by their coordinates, so a neighbourhood's
totals use today's boundaries for every year.

Writes:
- data/processed/neighbourhood_year.parquet  one row per neighbourhood x year (2009–2026)
- outputs/neighbourhoods.gpkg                layer `neighbourhoods`: polygons with the summary fields
"""

from __future__ import annotations

import geopandas as gpd
import pandas as pd

# Run as a script, so the other scripts in this folder import directly.
from build_geography import city_boundary
from build_measures import BASE_YEAR, LIKELY_EXEMPT_ZONES, OUT, PROC, RAW, REF, YEARS, assessments

from yeg_growth_atlas.hexes import CRS_METRIC
from yeg_growth_atlas.measures import (
    ACCOUNT_SUMS,
    PERMIT_SUMS,
    account_measures,
    area_summary,
    area_year_table,
    hex_year_sums,
    likely_exempt_share,
    per_hectare,
    points_in_polygons,
    rate_lookup,
)
from yeg_growth_atlas.opendata import latest_raw, read_raw
from yeg_growth_atlas.roads import city_roads, is_corridor, length_by_polygon, per_metre

KEY = "nbhd"  # the City's neighbourhood number, as text
GPKG = OUT / "neighbourhoods.gpkg"
# Below this much City local street and alley a neighbourhood gets no tax-per-metre figure: river valley and park
# neighbourhoods would otherwise show huge or meaningless ratios. Set after looking at the distribution.
MIN_ROAD_M = 1_000


def neighbourhoods() -> gpd.GeoDataFrame:
    """Current neighbourhood polygons with their land area.

    Returns:
        GeoDataFrame in EPSG:4326 with nbhd (neighbourhood number), name
        (the City's descriptive name), planning_district, civic_ward and
        area_ha (gross, from EPSG:3400).
    """
    g = city_boundary()[1]
    g = g.rename(columns={"neighbourhood_number": KEY, "descriptive_name": "name"})
    g["area_ha"] = g.to_crs(CRS_METRIC).area / 10_000
    return g[[KEY, "name", "planning_district", "civic_ward", "area_ha", "geometry"]].reset_index(drop=True)


def add_road_measure(s: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Add City street, alley and arterial metres and 2026 tax per metre of street to the neighbourhoods.

    The ratio counts local and collector streets and alleys only: arterials carry traffic for the whole
    city, so charging their length to the neighbourhood they cross would distort it.

    Args:
        s: Neighbourhoods with `tax_full_rate_per_ha_2026` and `area_ha`.

    Returns:
        `s` with `road_m` (local and collector streets), `alley_m`,
        `arterial_m`, `tax_per_road_m_2026` (NaN below MIN_ROAD_M of
        street and alley, and for the Henday corridor and River
        Valley strips, which are mostly highway or parkland) and
        `tax_per_all_road_m_2026` (the same with arterials counted).

    Raises:
        SystemExit: If the Road Network has not been pulled.
    """
    path = latest_raw(RAW, "road_network")
    if path is None:
        raise SystemExit("road_network not pulled: run scripts/pull.py road_network")
    roads = city_roads(read_raw(path))
    s = s.merge(length_by_polygon(roads, s, KEY), left_on=KEY, right_index=True, how="left")
    metres = s["road_m"] + s["alley_m"]
    tax = s["tax_full_rate_per_ha_2026"] * s["area_ha"]
    s["tax_per_road_m_2026"] = per_metre(tax, metres, MIN_ROAD_M)
    # The same with arterials counted, for the pop-up: areas whose shops face arterials read very
    # differently on the two, so readers see both.
    s["tax_per_all_road_m_2026"] = per_metre(tax, metres + s["arterial_m"], MIN_ROAD_M)
    corridor = is_corridor(s["name"])
    s.loc[corridor, ["tax_per_road_m_2026", "tax_per_all_road_m_2026"]] = float("nan")
    print(f"{int(corridor.sum())} Henday corridor and River Valley strips left out of the ratio")

    whole = roads.to_crs(CRS_METRIC).length.groupby(roads["kind"]).sum()
    print(f"\nCity local and collector streets {whole.get('Road', 0) / 1e3:,.0f} km, alleys "
          f"{whole.get('Alley', 0) / 1e3:,.0f} km, arterials {whole.get('Arterial', 0) / 1e3:,.0f} km ({path.name}); "
          f"inside neighbourhoods {s['road_m'].sum() / 1e3:,.0f}, {s['alley_m'].sum() / 1e3:,.0f} and "
          f"{s['arterial_m'].sum() / 1e3:,.0f} km")
    low = s[metres < MIN_ROAD_M].sort_values("road_m")
    print(f"{len(low)} neighbourhoods under {MIN_ROAD_M:,} m of City street and alley:")
    print(low[["name", "area_ha", "road_m", "alley_m", "arterial_m", "tax_full_rate_per_ha_2026"]].to_string(
        index=False, float_format=lambda x: f"{x:,.0f}"))
    q = s["tax_per_road_m_2026"].quantile([0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 1.0])
    print("tax per metre of road, 2026 ($/m):", ", ".join(f"p{int(k * 100)} {v:,.0f}" for k, v in q.items()))
    return s


def main() -> None:
    """Build neighbourhood_year.parquet and outputs/neighbourhoods.gpkg, and print checks."""
    hoods = neighbourhoods()
    rates = rate_lookup(pd.read_csv(REF / "tax_rates.csv", dtype=str))
    cpi = pd.read_csv(REF / "cpi_alberta.csv").set_index("year")["cpi_2002_100"]

    a = account_measures(assessments(), rates, cpi, BASE_YEAR)
    a[KEY] = points_in_polygons(a["lon"], a["lat"], hoods, KEY)
    outside = a[KEY].isna() & a["lat"].notna()
    print(f"accounts with coordinates outside every neighbourhood: {outside.sum():,} "
          f"({a.loc[outside, 'value'].sum() / a['value'].sum():.2%} of value)", flush=True)
    exempt = likely_exempt_share(a, KEY, LIKELY_EXEMPT_ZONES)
    av = hex_year_sums(a, ACCOUNT_SUMS, "n_accounts", key=KEY)
    del a

    # permits_dist.parquet: located permits with the unit columns, from build_measures.py.
    p = pd.read_parquet(PROC / "permits_dist.parquet")
    p[KEY] = points_in_polygons(p["lon"], p["lat"], hoods, KEY)
    print(f"permits outside every neighbourhood: {p[KEY].isna().sum():,} "
          f"({p.loc[p[KEY].isna(), 'units_gross'].sum():,.0f} homes)", flush=True)
    pv = hex_year_sums(p, PERMIT_SUMS, "n_permits", key=KEY)

    ny = area_year_table(hoods[KEY], av, pv, YEARS, key=KEY)
    ny = ny.merge(hoods[[KEY, "name", "area_ha"]], on=KEY, how="left")
    ny = ny.merge(exempt, left_on=KEY, right_index=True, how="left")
    ny = per_hectare(ny, ["value", "value_real", "tax_muni", "units_gross", "units_net"])
    PROC.mkdir(parents=True, exist_ok=True)
    ny.to_parquet(PROC / "neighbourhood_year.parquet", index=False)

    s = hoods.merge(area_summary(ny, KEY), left_on=KEY, right_index=True, how="left")
    s = add_road_measure(s)
    OUT.mkdir(parents=True, exist_ok=True)
    if GPKG.exists():
        GPKG.unlink()
    s.to_file(GPKG, layer="neighbourhoods", driver="GPKG")

    # --- checks against the hexagon build
    hy = pd.read_parquet(PROC / "hex_year.parquet")
    for col, year in (("value", 2026), ("units_gross", None)):
        h = hy[hy["year"] == year][col].sum() if year else hy[col].sum()
        n = ny[ny["year"] == year][col].sum() if year else ny[col].sum()
        print(f"{col}{' ' + str(year) if year else ''}: neighbourhoods {n:,.0f} vs hexagons {h:,.0f} "
              f"({n / h - 1:+.2%})")
    top = s.sort_values("value_per_ha_2026", ascending=False).head(5)
    print("\nhighest value per ha, 2026:")
    print(top[["name", "area_ha", "value_per_ha_2026"]].to_string(index=False, float_format=lambda x: f"{x:,.0f}"))
    print(f"\nwrote {PROC / 'neighbourhood_year.parquet'} ({len(ny):,} rows) and {GPKG} ({len(s)} neighbourhoods)")


if __name__ == "__main__":
    main()
