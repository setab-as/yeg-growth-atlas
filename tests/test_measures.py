"""Tests for measures: tax rates, tax per account, real dollars, hex-year sums and ring shares."""

import numpy as np
import pandas as pd
import pytest

from yeg_growth_atlas.measures import (
    account_tax,
    area_summary,
    area_year_table,
    hex_ids,
    hex_year_sums,
    is_residential,
    likely_exempt_share,
    per_hectare,
    points_in_polygons,
    rate_lookup,
    ring_shares,
    to_real,
)

RATES = pd.DataFrame({
    "tax_year": ["2020", "2020", "2020", "2021"],
    "tax_class": ["residential", "non_residential", "residential", "residential"],
    "levy": ["municipal", "municipal", "education", "municipal"],
    "rate": ["0.007", "0.02", "0.0025", "0.008"],
})


def test_rate_lookup_filters_levy():
    """Only the requested levy's rates are kept, keyed by (year, class)."""
    r = rate_lookup(RATES)
    assert r == {(2020, "residential"): 0.007, (2020, "non_residential"): 0.02, (2021, "residential"): 0.008}


def test_account_tax_single_mixed_and_unknown():
    """Tax handles a missing share (100%), mixed classes, the year's own rate, and gives NaN for an unknown class or year."""
    df = pd.DataFrame({
        "year": [2020, 2020, 2021, 2020, 2019],
        "assessed_value": ["400000", "1000000", "400000", "100", "400000"],
        "assessment_class_1": ["RESIDENTIAL", "COMMERCIAL", "RESIDENTIAL", "SOMETHING NEW", "RESIDENTIAL"],
        "assessment_class_pct_1": [None, "60", "100", "100", "100"],
        "assessment_class_2": [None, "RESIDENTIAL", None, None, None],
        "assessment_class_pct_2": [None, "40", None, None, None],
    })
    t = account_tax(df, rate_lookup(RATES))
    assert t[0] == pytest.approx(400000 * 0.007)                       # missing pct = 100%
    assert t[1] == pytest.approx(1_000_000 * (0.6 * 0.02 + 0.4 * 0.007))  # mixed use
    assert t[2] == pytest.approx(400000 * 0.008)                       # rate follows the year
    assert np.isnan(t[3])                                              # unknown class -> NaN, not 0
    assert np.isnan(t[4])                                              # no rate for that year -> NaN


def test_is_residential():
    """Residential and other residential count as residential; commercial and farmland don't."""
    df = pd.DataFrame({"assessment_class_1": ["RESIDENTIAL", "OTHER RESIDENTIAL", "COMMERCIAL", "FARMLAND"]})
    assert list(is_residential(df)) == [True, True, False, False]


def test_to_real_uses_previous_year_cpi():
    """An assessment for year N is deflated with the CPI of N−1."""
    cpi = pd.Series({2019: 100.0, 2024: 120.0})
    # 2020 assessment = July 2019 values; in 2024 dollars x 1.2
    assert to_real([1000.0], [2020], cpi, 2024)[0] == pytest.approx(1200.0)
    assert to_real([1000.0], [2025], cpi, 2024)[0] == pytest.approx(1000.0)


def test_hex_ids_and_sums_and_per_hectare():
    """Points in one cell sum together, missing coordinates are dropped, and per-hectare divides by area."""
    df = pd.DataFrame({"lat": [53.5, 53.5, np.nan], "lon": [-113.5, -113.5, -113.5],
                       "year": [2020, 2020, 2020], "v": [1.0, 2.0, 5.0]})
    df["h3"] = hex_ids(df["lat"], df["lon"], 9)
    assert df["h3"].iloc[0] == df["h3"].iloc[1] and pd.isna(df["h3"].iloc[2])
    s = hex_year_sums(df, ["v"])
    assert len(s) == 1 and s.loc[0, "v"] == 3.0 and s.loc[0, "n"] == 2
    s["area_ha"] = 10.0
    assert per_hectare(s, ["v"]).loc[0, "v_per_ha"] == pytest.approx(0.3)


def test_ring_shares():
    """Shares near each line group add the right points and divide by the city-wide total."""
    pts = pd.DataFrame({"year": [2020] * 4, "units": [1, 2, 3, 4],
                        "dist_vlse": [100, 500, 900, 5000], "dist_vlw": [5000] * 4})
    r = ring_shares(pts, "units", ["vlse", "vlw"]).set_index(["group", "within_m"])
    assert r.loc[("vlse", 400), "share"] == pytest.approx(0.1)
    assert r.loc[("vlse", 800), "share"] == pytest.approx(0.3)
    assert r.loc[("vlw", 800), "share"] == 0
    assert (r["citywide"] == 10).all()


def test_hex_year_sums_by_other_key():
    """The same sums work for any area column, such as a neighbourhood."""
    df = pd.DataFrame({"nb": ["A", "A", None], "year": [2020] * 3, "v": [1.0, 2.0, 5.0]})
    s = hex_year_sums(df, ["v"], key="nb")
    assert list(s["nb"]) == ["A"] and s.loc[0, "v"] == 3.0 and s.loc[0, "n"] == 2


def test_likely_exempt_share_uses_one_year_of_zoning():
    """The share counts value on the given zones in the chosen year only."""
    a = pd.DataFrame({"nb": ["A", "A", "B", "A"], "year": [2023, 2023, 2023, 2022],
                      "zoning": ["US", "RF1", "RF1", "US"], "value": [30.0, 70.0, 50.0, 999.0]})
    s = likely_exempt_share(a, "nb", {"US", "AJ"})
    assert s.name == "likely_exempt_share_2023"
    assert s["A"] == pytest.approx(0.3) and s["B"] == 0


def test_area_year_table_fills_zeros_but_not_before_2012():
    """Every area gets every year; permit counts fill with 0, assessment sums only from 2012."""
    acc = pd.DataFrame({"nb": ["A"], "year": [2012], "value": [5.0], "value_real": [5.0], "tax_muni": [1.0],
                        "value_res": [5.0], "value_nonres": [0.0], "n_res": [1], "n_accounts": [1]})
    per = pd.DataFrame({"nb": ["B"], "year": [2011], "units_gross": [4], "units_removed": [0], "units_net": [4],
                        "permits_adding": [1], "n_permits": [1]})
    t = area_year_table(pd.Series(["A", "B"]), acc, per, range(2011, 2013), key="nb").set_index(["nb", "year"])
    assert len(t) == 4
    assert t.loc[("B", 2011), "units_gross"] == 4 and t.loc[("A", 2011), "units_gross"] == 0
    assert pd.isna(t.loc[("A", 2011), "value"]) and t.loc[("B", 2012), "value"] == 0
    assert t.loc[("A", 2012), "value"] == 5.0


def test_area_summary_change_only_where_built_in_2012():
    """Change since 2012 is left out where an area was nearly empty in 2012; homes add up by period."""
    rows = []
    for nb, v12, v26 in (("old", 1_000_000.0, 900_000.0), ("new", 10_000.0, 2_000_000.0)):
        for y in (2012, 2016, 2023, 2026):
            rows.append({"nb": nb, "year": y, "area_ha": 10.0, "units_gross": 5.0, "units_net": 4.0,
                         "n_accounts": 1, "likely_exempt_share_2023": 0.1,
                         "value_per_ha": v26 if y == 2026 else v12, "value_real_per_ha": v12,
                         "tax_muni_per_ha": 1.0})
    s = area_summary(pd.DataFrame(rows), "nb")
    assert s.loc["old", "value_real_chg_pct_2012_2026"] == pytest.approx(-10.0)
    assert pd.isna(s.loc["new", "value_real_chg_pct_2012_2026"])
    assert s.loc["old", "units_gross_2009_2015"] == 5 and s.loc["old", "units_gross_2016_2026"] == 15
    assert s.loc["old", "units_gross_per_ha_2016_2026"] == pytest.approx(1.5)
    assert s.loc["new", "likely_exempt_share_2023"] == pytest.approx(0.1)


def test_points_in_polygons():
    """Each point gets the name of the box it falls in; outside or missing points get None."""
    import geopandas as gpd
    from shapely.geometry import box

    polys = gpd.GeoDataFrame({"name": ["west", "east"]}, geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)],
                             crs="EPSG:4326")
    got = points_in_polygons([0.5, 1.5, 0.5, 5.0, np.nan], [0.5, 0.5, 0.5, 5.0, 0.5], polys, "name")
    assert list(got) == ["west", "east", "west", None, None]
