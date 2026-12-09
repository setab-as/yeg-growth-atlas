"""Tests for baseline: stop catchments, development-permit parsing and build periods."""

import math

import numpy as np
import pytest

from yeg_growth_atlas.baseline import build_period, catchments, is_new_residential, stated_dwellings


def test_catchments_split_overlap_between_stops():
    """Two close stops split their overlap evenly and together cover exactly the union of their circles."""
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import Point

    stops = gpd.GeoDataFrame({"station_name": ["a", "b"]}, geometry=[Point(0, 0), Point(400, 0)], crs="EPSG:3400")
    c = catchments(stops, 800)
    union = stops.buffer(800, quad_segs=32).union_all().area / 10_000
    assert c["area_ha"].sum() == pytest.approx(union, rel=1e-6)
    assert c["area_ha"].iloc[0] == pytest.approx(c["area_ha"].iloc[1], rel=1e-6)
    assert c["area_ha"].iloc[0] < math.pi * 800**2 / 10_000


def test_catchments_clip():
    """Clipping to a half-plane keeps half the circle."""
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import Point, box

    stops = gpd.GeoDataFrame({"station_name": ["a"]}, geometry=[Point(0, 0)], crs="EPSG:3400")
    c = catchments(stops, 100, clip=box(0, -1000, 1000, 1000))
    assert c["area_ha"].iloc[0] == pytest.approx(math.pi * 100**2 / 2 / 10_000, rel=1e-3)


@pytest.mark.parametrize("text,expected", [
    ("To construct a Residential Use building in the form of a Single Detached House with a front attached Garage.", True),
    ("** To construct a 4 Dwelling Multi-unit Housing Development with Unenclosed Front Porches.", True),
    ("To construct a mixed-Use (main floor General Retail Store Use with 72 Dwellings of Multi-unit Housing)", True),
    ("To construct exterior alterations to a Multi-unit Housing by increasing its Height.", False),
    ("To construct an addition to a Single Detached House.", False),
    ("To demolish an existing Single Detached House.", False),
    ("To construct an Accessory building (detached Garage).", False),
    (None, False),
])
def test_is_new_residential(text, expected):
    """New residential buildings are recognised; alterations, additions, demolitions and garages aren't.

    Args:
        text: Permit description.
        expected: Whether it should count as new residential.
    """
    assert is_new_residential(text) is expected


@pytest.mark.parametrize("text,expected", [
    ("To construct a mixed-use 186 Dwelling Multi-unit Housing with Ground Floor Indoor Sales and Service.", 186),
    ("To construct a Multi-unit Housing (8 units) and General Retail Stores building", 8),
    ("To construct a 4 Dwelling Row House with unenclosed porches and 4 Secondary Suites in the Basements.", 4),
    ("To construct a Multi-unit Housing (3-Dwellings Row Housing) with balconies", 3),
    ("To construct a Residential Use building in the form of a Semi-Detached House", 2),
    ("To construct a Residential Use building in the form of a Single Detached House", 1),
    ("To construct Apartment Housing.", np.nan),
])
def test_stated_dwellings(text, expected):
    """Homes are read from the description; secondary suites aren't added.

    Args:
        text: Permit description.
        expected: Homes it should give (NaN if not stated).
    """
    got = stated_dwellings(text)
    if np.isnan(expected):
        assert np.isnan(got)
    else:
        assert got == expected


def test_build_period_edges_and_missing():
    """Years on a period edge land in the right period; missing or bad years give NaN."""
    got = build_period([1959, 1960, 1999, 2014, 2015, None, "x"]).tolist()
    assert got[:5] == ["before_1960", "1960_1979", "1980_1999", "2000_2014", "2015_on"]
    assert all(isinstance(v, float) and np.isnan(v) for v in got[5:])
