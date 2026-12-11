"""Tests for roads: keeping City roads and alleys, length by polygon, amount per metre."""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString, box

from yeg_growth_atlas.hexes import CRS_METRIC
from yeg_growth_atlas.roads import city_roads, is_corridor, length_by_polygon, per_metre

# A point in Edmonton in EPSG:3400, so synthetic shapes sit somewhere sensible.
X0, Y0 = 30_000, 5_935_000


def _wkt_4326(line: LineString) -> str:
    """Convert a line in EPSG:3400 to WKT in EPSG:4326, as the open-data CSV carries it."""
    return gpd.GeoSeries([line], crs=CRS_METRIC).to_crs("EPSG:4326").iloc[0].wkt


def _squares(*names: str) -> gpd.GeoDataFrame:
    """Adjacent 100 m squares in a row, west to east, keyed by `nbhd`."""
    geoms = [box(X0 + 100 * i, Y0, X0 + 100 * (i + 1), Y0 + 100) for i in range(len(names))]
    return gpd.GeoDataFrame({"nbhd": list(names)}, geometry=geoms, crs=CRS_METRIC)


def _lines(rows: list[tuple[str, LineString]]) -> gpd.GeoDataFrame:
    """Lines in EPSG:4326 with a `kind` column, as `city_roads` returns them."""
    g = gpd.GeoDataFrame({"kind": [k for k, _ in rows]}, geometry=[g for _, g in rows], crs=CRS_METRIC)
    return g.to_crs("EPSG:4326")


def test_city_roads_keeps_only_city_roads_and_alleys():
    """Only City-maintained roads and alleys with a geometry are kept."""
    seg = LineString([(X0, Y0), (X0 + 50, Y0)])
    df = pd.DataFrame({
        "centerline_type": ["Road", "Alley", "Road", "Railway", "Road", "Road"],
        "responsible_party_description": ["City of Edmonton", "City of Edmonton", "Province of Alberta",
                                          "Canadian National Railway", "Private Organization", "City of Edmonton"],
        "functional_class_code_description": ["Local-Residential", None, "Local-Residential", None,
                                              "Local-Private", "Local-Residential"],
        "geometry": [_wkt_4326(seg)] * 5 + [None],
    })
    out = city_roads(df)
    assert len(out) == 2
    assert set(out["kind"]) == {"Road", "Alley"}
    assert out.crs.to_epsg() == 4326


def test_length_by_polygon_splits_lines_at_boundaries():
    """A road crossing two areas is split between them; an alley counts in its own column."""
    polys = _squares("A", "B")
    lines = _lines([("Road", LineString([(X0 + 25, Y0 + 50), (X0 + 175, Y0 + 50)])),
                    ("Alley", LineString([(X0 + 130, Y0 + 20), (X0 + 170, Y0 + 20)]))])
    out = length_by_polygon(lines, polys, "nbhd")
    assert out.loc["A", "road_m"] == pytest.approx(75, abs=0.01)
    assert out.loc["B", "road_m"] == pytest.approx(75, abs=0.01)
    assert out.loc["B", "alley_m"] == pytest.approx(40, abs=0.01)
    assert out.loc["A", "alley_m"] == 0


def test_length_by_polygon_lists_polygons_with_no_roads():
    """An area with no roads still gets a row, with zero lengths."""
    polys = _squares("A", "B", "C")
    lines = _lines([("Road", LineString([(X0 + 10, Y0 + 50), (X0 + 90, Y0 + 50)]))])
    out = length_by_polygon(lines, polys, "nbhd")
    assert list(out.index) == ["A", "B", "C"]
    assert out.loc["C", "road_m"] == 0 and out.loc["C", "alley_m"] == 0


def test_per_metre_is_nan_below_minimum():
    """Amount per metre is NaN where the length is under the minimum or the amount is missing."""
    out = per_metre(pd.Series([1000.0, 1000.0, np.nan]), pd.Series([100.0, 5.0, 100.0]), 10)
    assert out.iloc[0] == 10.0
    assert np.isnan(out.iloc[1]) and np.isnan(out.iloc[2])


def test_length_by_polygon_splits_a_road_on_a_shared_edge_evenly():
    """A road lying on the edge between two areas is shared half and half, not counted in both."""
    polys = _squares("A", "B")
    lines = _lines([("Road", LineString([(X0 + 100, Y0 + 10), (X0 + 100, Y0 + 90)]))])
    out = length_by_polygon(lines, polys, "nbhd")
    assert out.loc["A", "road_m"] == pytest.approx(40, abs=0.01)
    assert out.loc["B", "road_m"] == pytest.approx(40, abs=0.01)


def test_length_by_polygon_splits_a_boundary_road_whose_centreline_wobbles_to_one_side():
    """A road running 5 m inside one area along the shared edge is still shared half and half."""
    polys = _squares("A", "B")
    lines = _lines([("Road", LineString([(X0 + 95, Y0 + 10), (X0 + 95, Y0 + 90)]))])
    out = length_by_polygon(lines, polys, "nbhd")
    assert out.loc["A", "road_m"] == pytest.approx(40, abs=0.01)
    assert out.loc["B", "road_m"] == pytest.approx(40, abs=0.01)


def test_length_by_polygon_ignores_zero_length_lines():
    """A road whose two points are the same place (as a few in the City data are) adds nothing and doesn't fail."""
    polys = _squares("A")
    lines = _lines([("Road", LineString([(X0 + 50, Y0 + 50), (X0 + 50, Y0 + 50)])),
                    ("Road", LineString([(X0 + 10, Y0 + 50), (X0 + 40, Y0 + 50)]))])
    out = length_by_polygon(lines, polys, "nbhd")
    assert out.loc["A", "road_m"] == pytest.approx(30, abs=0.01)


def test_is_corridor_flags_henday_and_river_valley_pieces_by_name():
    """The City's Henday and River Valley strips are flagged; ordinary neighbourhoods aren't."""
    names = pd.Series(["Anthony Henday South West", "River Valley Laurier", "Anthony Henday",
                       "Riverdale", "Henderson Estates", "Laurier Heights", None])
    assert is_corridor(names).tolist() == [True, True, True, False, False, False, False]


def test_city_roads_marks_arterials():
    """City roads classed as arterial get kind "Arterial"; local and collector streets stay "Road"."""
    seg = LineString([(X0, Y0), (X0 + 50, Y0)])
    df = pd.DataFrame({
        "centerline_type": ["Road", "Road", "Road", "Alley"],
        "responsible_party_description": ["City of Edmonton"] * 4,
        "functional_class_code_description": ["Arterial-Class C (Truck Route, Low speeds)", "Local-Residential",
                                              "Collector-Industrial (Adjoining lots zoned > 50% Industrial)", None],
        "geometry": [_wkt_4326(seg)] * 4,
    })
    assert city_roads(df)["kind"].tolist() == ["Arterial", "Road", "Road", "Alley"]


def test_length_by_polygon_counts_arterials_separately():
    """Arterial length goes in its own column and not in road_m."""
    polys = _squares("A")
    lines = _lines([("Arterial", LineString([(X0 + 10, Y0 + 50), (X0 + 70, Y0 + 50)])),
                    ("Road", LineString([(X0 + 10, Y0 + 30), (X0 + 30, Y0 + 30)]))])
    out = length_by_polygon(lines, polys, "nbhd")
    assert out.loc["A", "arterial_m"] == pytest.approx(60, abs=0.01)
    assert out.loc["A", "road_m"] == pytest.approx(20, abs=0.01)
