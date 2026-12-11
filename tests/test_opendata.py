"""Tests for opendata: catalogue, URLs, dated file names, header normalising, manifest."""

from datetime import date
import json

import pandas as pd

from yeg_growth_atlas.opendata import (
    DATASETS,
    Dataset,
    csv_url,
    latest_raw,
    raw_path,
    read_raw,
    snake,
    rows_per_year,
    write_manifest,
)


def test_dataset_ids_look_like_socrata():
    """Every catalogue id has the Socrata xxxx-xxxx form, and no dataset sets both a year and a date column."""
    for d in DATASETS.values():
        a, b = d.socrata_id.split("-")
        assert len(a) == 4 and len(b) == 4
        assert not (d.year_col and d.date_col)


def test_csv_url():
    """The export URL is the full-table CSV download for the id."""
    assert csv_url("qi6a-xuwt") == "https://data.edmonton.ca/api/views/qi6a-xuwt/rows.csv?accessType=DOWNLOAD"


def test_raw_path_and_latest(tmp_path):
    """`latest_raw` picks the newest dated file for a key and ignores other keys.

    Args:
        tmp_path: pytest's temporary folder.
    """
    for d in ["2026-01-05", "2026-12-08", "2025-06-30"]:
        raw_path(tmp_path, "lrt_stops", date.fromisoformat(d)).write_text("x")
    raw_path(tmp_path, "lrt_routes", date(2027, 1, 1)).write_text("x")
    assert latest_raw(tmp_path, "lrt_stops").name == "lrt_stops_2026-12-08.csv"
    assert latest_raw(tmp_path, "nothing") is None


def test_rows_per_year_from_year_and_date_columns():
    """Per-year counts work from a year column, a date column (mixed formats, bad values dropped) and neither."""
    ds_y = Dataset("a", "aaaa-aaaa", "A", year_col="yr")
    df = pd.DataFrame({"yr": ["2012", "2012", "2013", None]})
    assert rows_per_year(df, ds_y).to_dict() == {2012: 2, 2013: 1}

    ds_d = Dataset("b", "bbbb-bbbb", "B", date_col="d")
    df = pd.DataFrame({"d": ["2015-01-02T00:00:00.000", "2016-03-01", "bad"]})
    assert rows_per_year(df, ds_d).to_dict() == {2015: 1, 2016: 1}

    assert rows_per_year(df, Dataset("c", "cccc-cccc", "C")).empty


def test_snake_matches_api_field_names():
    """Display headers from the CSV export become the API's snake_case field names."""
    assert snake("Assessment Class % 1") == "assessment_class_pct_1"
    assert snake("PERMIT_DATE") == "permit_date"
    assert snake("Row ID") == "row_id"
    assert snake("LRT Stop Description") == "lrt_stop_description"


def test_read_raw_normalises_and_selects(tmp_path):
    """`read_raw` renames headers, keeps only the asked-for columns and keeps leading zeros.

    Args:
        tmp_path: pytest's temporary folder.
    """
    p = tmp_path / "x.csv"
    p.write_text("Account Number,Assessed Value,YEAR\n007,100,2012\n")
    df = read_raw(p, ["account_number", "year"])
    assert list(df.columns) == ["account_number", "year"]
    assert df.loc[0, "account_number"] == "007"  # kept as text, leading zeros intact


def test_write_manifest_merges_by_file(tmp_path):
    """A second manifest write replaces entries for the same file and adds new ones.

    Args:
        tmp_path: pytest's temporary folder.
    """
    m = tmp_path / "manifest.json"
    write_manifest([{"file": "a.csv", "bytes": 1}], m)
    write_manifest([{"file": "a.csv", "bytes": 2}, {"file": "b.csv", "bytes": 3}], m)
    assert json.loads(m.read_text()) == [{"file": "a.csv", "bytes": 2}, {"file": "b.csv", "bytes": 3}]


def test_road_network_is_registered():
    """The City's Road Network is in the pull list under its portal id."""
    from yeg_growth_atlas.opendata import DATASETS

    assert DATASETS["road_network"].socrata_id == "9j8t-zm52"
