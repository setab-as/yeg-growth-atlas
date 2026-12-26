"""Print the headline numbers quoted at the top of the README.

Reads the tables written by build_measures.py and vlw_baseline.py, so run those first.
Every number is a description of what was measured; none of them says why.
"""

from pathlib import Path

import pandas as pd
import pyogrio

from yeg_growth_atlas.measures import ring_shares

PROC = Path("data/processed")
OUT = Path("outputs")
PERIODS = [(2009, 2015), (2016, 2026)]
NEAR_M = 800
BUILT_UP = 1_000_000  # 2025 dollars per hectare in 2012; below this, land was mostly undeveloped


def main() -> None:
    """Print the new-homes, value and Valley Line West numbers."""
    hexes = pyogrio.read_dataframe(PROC / "geography.gpkg", layer="hexes", read_geometry=False)
    hy = pd.read_parquet(PROC / "hex_year.parquet")
    permits = pd.read_parquet(PROC / "permits_dist.parquet")

    # Today's Capital, Metro and Valley Line SE stations, used for every year.
    lines = ["dist_capital_metro", "dist_vlse"]
    permits["dist_open"] = permits[lines].min(axis=1)
    hexes["near"] = hexes[lines].min(axis=1) <= NEAR_M

    print(f"1. New homes permitted within {NEAR_M} m of a Capital, Metro or Valley Line SE station")
    for first, last in PERIODS:
        period = permits[permits["year"].between(first, last)].assign(year=first)
        s = ring_shares(period, "units_gross", ["open"], within_m=(NEAR_M,)).iloc[0]
        print(f"   {first}-{last}: {s['units_gross']:,.0f} of {s['citywide']:,.0f} = {s['share']:.1%}")
    yearly = ring_shares(permits, "units_gross", ["open"], within_m=(NEAR_M,)).set_index("year")["share"]
    print(f"   single years range from {yearly.min():.0%} to {yearly.max():.0%}")
    hotels = permits["building_type"].str.contains("Hotel", na=False)
    print(f"   units on hotel permits: {permits.loc[hotels, 'units_gross'].sum():,.0f}; without them:",
          ", ".join(f"{ring_shares(q.assign(year=0), 'units_gross', ['open'], within_m=(NEAR_M,))['share'].iloc[0]:.1%}"
                    for q in (permits[~hotels & permits["year"].between(*p)] for p in PERIODS)))
    print(f"   those areas' share of land: {hexes.loc[hexes['near'], 'area_ha'].sum() / hexes['area_ha'].sum():.1%}")
    homes = hy.merge(hexes[["h3", "near"]], on="h3")
    for year in (2012, 2016, 2026):
        h = homes[homes["year"] == year]
        print(f"   their share of residential accounts in {year}: {h.loc[h['near'], 'n_res'].sum() / h['n_res'].sum():.1%}")

    print("2. Assessed value after inflation (2025 dollars), 2012 to 2026")
    v = hy.pivot(index="h3", columns="year", values="value_real").fillna(0)
    built = v[2012] / hexes.set_index("h3")["area_ha"].reindex(v.index) >= BUILT_UP
    gain = v[2026].sum() - v[2012].sum()
    print(f"   city: ${v[2012].sum() / 1e9:.0f}B to ${v[2026].sum() / 1e9:.0f}B ({v[2026].sum() / v[2012].sum() - 1:+.1%})")
    print(f"   land already built up in 2012: {v.loc[built, 2026].sum() / v.loc[built, 2012].sum() - 1:+.1%}; "
          f"middle hexagon {(v.loc[built, 2026] / v.loc[built, 2012] - 1).median():+.1%}")
    print(f"   share of the city's gain on land that wasn't: {(v.loc[~built, 2026] - v.loc[~built, 2012]).sum() / gain:.0%}")

    print("3. Valley Line West before it opens, the 13 stops beyond existing lines")
    path = sorted(OUT.glob("vlw_baseline_*.csv"))[-1]
    b = pd.read_csv(path).set_index("area").loc["Valley Line West, stops beyond existing lines"]
    print(f"   {path.name}: {float(b['residential_accounts_2026_share_of_city']):.1%} of residential accounts, "
          f"{float(b['units_gross_2016_2026_share_of_city']):.1%} of new homes 2016-2026, "
          f"{float(b['area_ha_share_of_city']):.1%} of land")


if __name__ == "__main__":
    main()
