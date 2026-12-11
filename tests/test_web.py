"""Tests for web: coordinate rounding, property cleaning, per-year spreading and feature output."""

import json

import numpy as np
import pandas as pd
import pytest

from yeg_growth_atlas.web import (
    stops_with_baseline,
    clean_value,
    feature_collection,
    features,
    round_coords,
    title_case,
    units_by_year,
)


def test_round_coords_any_depth():
    """Positions are rounded inside nested rings and polygons."""
    assert round_coords([-113.4912345678, 53.5432198765]) == [-113.49123, 53.54322]
    poly = [[[[0.123456789, 1.0], [2, 3.987654321]]]]
    assert round_coords(poly, 2) == [[[[0.12, 1.0], [2.0, 3.99]]]]


def test_clean_value_missing_numpy_and_rounding():
    """NaN and NA become None, numpy numbers become Python, and decimals 0 gives an int."""
    assert clean_value(np.nan) is None and clean_value(pd.NA) is None and clean_value(None) is None
    assert clean_value(np.float64(1234.56), 0) == 1235 and isinstance(clean_value(np.float64(2.4), 0), int)
    assert clean_value(np.float64(0.12345), 2) == 0.12
    assert clean_value("Oliver") == "Oliver"


def test_units_by_year_spreads_and_fills_zero():
    """Each year becomes a u<year> column, missing (hex, year) pairs are 0 and other years are dropped."""
    hy = pd.DataFrame({"h3": ["a", "a", "b", "b"], "year": [2020, 2021, 2021, 2009],
                       "units_gross": [3, 4, 5, 99]})
    w = units_by_year(hy, [2020, 2021, 2022])
    assert list(w.columns) == ["u2020", "u2021", "u2022"]
    assert w.loc["a"].tolist() == [3, 4, 0]
    assert w.loc["b"].tolist() == [0, 5, 0]


def test_features_rename_round_and_drop_empty():
    """Properties are renamed and rounded, missing ones left out, and zero counts dropped where asked."""
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import Point

    df = gpd.GeoDataFrame({"name": ["A", None], "value": [1234.6, np.nan], "u2020": [0, 7]},
                          geometry=[Point(-113.4912345, 53.5), Point(-113.0, 53.0)], crs="EPSG:4326")
    f = features(df, {"n": ("name", None), "v": ("value", 0), "u2020": ("u2020", 0)}, drop_zero=["u2020"])
    assert f[0]["properties"] == {"n": "A", "v": 1235}
    assert f[1]["properties"] == {"u2020": 7}
    assert f[0]["geometry"] == {"type": "Point", "coordinates": [-113.49123, 53.5]}
    fc = json.loads(feature_collection(f))
    assert fc["type"] == "FeatureCollection" and len(fc["features"]) == 2


def test_title_case_neighbourhoods():
    """All-caps names read normally, with small words kept lower case."""
    assert title_case("OLIVER") == "Oliver"
    assert title_case("UNIVERSITY OF ALBERTA") == "University of Alberta"
    assert title_case(None) is None


def _stations():
    """Two VLW stop points with the City's spellings."""
    import geopandas as gpd
    from shapely.geometry import Point
    return gpd.GeoDataFrame({"station_name": ["Alex Decoteau", "Wîhkwêntôwin"]},
                            geometry=[Point(-113.50, 53.54), Point(-113.52, 53.54)], crs="EPSG:4326")


def test_stops_with_baseline_joins_on_station_key():
    """Baseline rows join to stop points even when names differ in case and accents."""
    base = pd.DataFrame({"station_name": ["alex decoteau", "Wihkwentowin"], "residential_accounts_2026": [10, 20]})
    out = stops_with_baseline(_stations(), base)
    assert len(out) == 2
    assert out.geom_type.eq("Point").all()
    assert dict(zip(out["residential_accounts_2026"], out.geometry.x)) == {10: -113.50, 20: -113.52}


def test_stops_with_baseline_raises_on_unmatched_stop():
    """A baseline stop with no point raises and names the stop."""
    base = pd.DataFrame({"station_name": ["Alex Decoteau", "Nowhere"], "residential_accounts_2026": [10, 5]})
    with pytest.raises(ValueError, match="Nowhere"):
        stops_with_baseline(_stations(), base)
