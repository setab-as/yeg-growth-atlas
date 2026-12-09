import numpy as np
import pytest

from yeg_growth_atlas.hexes import ring_label, station_key

gpd = pytest.importorskip("geopandas")
from shapely.geometry import Point, box  # noqa: E402

from yeg_growth_atlas.hexes import (  # noqa: E402
    CRS_METRIC,
    distances_by_group,
    hex_grid,
    nearest_station,
)


@pytest.mark.parametrize(
    "a, b",
    [
        ("Churchill Stop", "Churchill"),
        ("Churchill Station", "Churchill"),
        ("Government Station", "Government Centre"),
        ("Kingsway RAH Station", "Kingsway/Royal Alex"),
        ("South Campus Ft Edmonton Station", "South Campus/Fort Edmonton Park"),
        ("Bay Enterprise Square Station", "Bay/Enterprise Square"),
        ("Wîhkwêntôwin ᐄᐧᐦᑫᐧᐣᑑᐃᐧᐣ/116 Street Stop", "Wihkwentowin/116 Street"),
        ("Stony Plain Road/149 Street Stop", "Stony Plain Road/149 Street"),
        ("MacEwan Arts/112 Street Stop", "MacEwan Arts/112 Street"),
    ],
)
def test_station_key_joins_spellings(a, b):
    assert station_key(a) == station_key(b)


def test_station_key_keeps_distinct_stations_apart():
    assert station_key("MacEwan Station") != station_key("MacEwan Arts/112 Street Stop")
    assert station_key("NAIT/Blatchford Market") != station_key("Blatchford Gate")


def test_ring_label_edges():
    got = ring_label([0, 399.9, 400, 799, 800, 1600, 5000, np.nan])
    assert list(got) == ["0-400", "0-400", "400-800", "400-800", "800-1600", ">1600", ">1600", None]


def _metric_points(xy, **cols):
    g = gpd.GeoDataFrame(cols, geometry=[Point(x, y) for x, y in xy], crs=CRS_METRIC)
    return g


def test_nearest_station_distance_in_metres():
    pts = _metric_points([(0, 0), (1000, 0)])
    st = _metric_points([(300, 400), (1000, 500)], station_name=["A", "B"])
    n = nearest_station(pts, st)
    assert n.loc[0, "station"] == "A" and n.loc[0, "dist_m"] == pytest.approx(500)
    assert n.loc[1, "station"] == "B" and n.loc[1, "dist_m"] == pytest.approx(500)


def test_distances_by_group_gives_each_group():
    pts = _metric_points([(0, 0)])
    st = _metric_points(
        [(100, 0), (0, 3000)], station_name=["near", "far"], group=["capital_metro", "vlw"]
    )
    d = distances_by_group(pts, st)
    assert d.loc[0, "dist_capital_metro"] == pytest.approx(100)
    assert d.loc[0, "dist_vlw"] == pytest.approx(3000)
    assert d.loc[0, "station_vlw"] == "far"


def test_hex_grid_covers_and_clips():
    # ~2 km x 2 km square in central Edmonton
    sq_m = gpd.GeoSeries([box(0, 0, 2000, 2000)], crs=CRS_METRIC)
    centre = gpd.GeoSeries([Point(-113.49, 53.54)], crs="EPSG:4326").to_crs(CRS_METRIC).iloc[0]
    sq_m = sq_m.translate(centre.x - 1000, centre.y - 1000)
    boundary = sq_m.to_crs("EPSG:4326").iloc[0]
    g = hex_grid(boundary, res=9)
    assert g["h3"].is_unique
    # clipped hex areas add up to the square (400 ha) within rounding
    assert g["area_ha"].sum() == pytest.approx(400, rel=0.01)
    assert (g["land_share"] > 0).all() and (g["land_share"] <= 1 + 1e-9).all()
    assert (g["land_share"] < 0.99).any()  # some edge cells are partial
