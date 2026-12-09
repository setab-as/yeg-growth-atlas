"""Tests for measures: tax rates, tax per account, real dollars, hex-year sums and ring shares."""

import numpy as np
import pandas as pd
import pytest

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
