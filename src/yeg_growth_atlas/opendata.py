"""City of Edmonton open data (Socrata) catalogue, download and inventory.

Pure helpers first (URLs, file names, per-year counts); the network call is
`download`, kept thin so tests never touch the internet.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

DOMAIN = "https://data.edmonton.ca"


@dataclass(frozen=True)
class Dataset:
    """One open-data table we use.

    `year_col` / `date_col` name the column used for per-year row counts in
    docs/DATA.md; at most one is set.

    Attributes:
        key: Short local name, used in raw file names (`<key>_<date>.csv`).
        socrata_id: The portal's dataset id, e.g. "qi6a-xuwt".
        title: Dataset title as shown on data.edmonton.ca.
        year_col: Snake_case column holding a year, if the table has one.
        date_col: Snake_case column holding a date, used when there is no year column.
    """

    key: str
    socrata_id: str
    title: str
    year_col: str | None = None
    date_col: str | None = None


DATASETS: dict[str, Dataset] = {
    d.key: d
    for d in [
        Dataset("assessment_hist", "qi6a-xuwt", "Property Assessment Data (Historical)", year_col="assessment_year"),
        Dataset("assessment_current", "q7d6-ambg", "Property Assessment Data (Current Calendar Year)"),
        Dataset("property_info_current", "dkk9-cj3x", "Property Information (Current Calendar Year)"),
        Dataset("building_permits", "24uj-dj8v", "General Building Permits", year_col="year"),
        Dataset("development_permits", "2ccn-pwtu", "Development Permits", date_col="permit_date"),
        Dataset("parcels_point", "dm3i-bp8w", "Land Parcels_Assessment Parcels (Point)"),
        Dataset("lrt_stops", "fhxi-cnhe", "LRT Stations and Stops"),
        Dataset("lrt_routes", "rpjw-4jft", "LRT Routes"),
        Dataset("lrt_tracks", "8r95-rjy4", "LRT Tracks"),
        Dataset("neighbourhoods", "65fr-66s6", "City of Edmonton - Neighbourhoods"),
        Dataset("boundary_history", "c2wd-nyfn", "City of Edmonton - Boundary (Annexation) History"),
        Dataset("road_network", "9j8t-zm52", "Road Network"),
    ]
}


def csv_url(socrata_id: str) -> str:
    """Full-table CSV export URL (one request, no paging; geometry comes as WKT).

    Args:
        socrata_id: The portal's dataset id, e.g. "24uj-dj8v".

    Returns:
        The download URL for the whole table as CSV.
    """
    return f"{DOMAIN}/api/views/{socrata_id}/rows.csv?accessType=DOWNLOAD"


def raw_path(raw_dir: Path, key: str, pulled: date) -> Path:
    """Dated file name, so every analysis can cite the pull it used.

    Args:
        raw_dir: Folder for raw downloads (data/raw).
        key: The dataset's local key, e.g. "building_permits".
        pulled: Date of the download.

    Returns:
        `<raw_dir>/<key>_<YYYY-MM-DD>.csv`.
    """
    return Path(raw_dir) / f"{key}_{pulled.isoformat()}.csv"


def latest_raw(raw_dir: Path, key: str) -> Path | None:
    """Most recent pull of a dataset, by the ISO date in its file name.

    Args:
        raw_dir: Folder for raw downloads (data/raw).
        key: The dataset's local key.

    Returns:
        Path of the newest `<key>_<date>.csv`, or None if there is no pull yet.
    """
    files = sorted(Path(raw_dir).glob(f"{key}_????-??-??.csv"))
    return files[-1] if files else None


def snake(col: str) -> str:
    """Column name to snake_case.

    The CSV export uses display names ("Assessment Class % 1", "PERMIT_DATE"),
    not the API field names, so every reader normalises headers with this.

    Args:
        col: A column header as written in the CSV export.

    Returns:
        Lower-case name with "%" spelled "pct" and other symbols turned into
        single underscores, e.g. "assessment_class_pct_1".
    """
    s = col.strip().lower().replace("%", " pct ")
    s = re.sub(r"[^0-9a-z]+", "_", s)
    return s.strip("_")


def read_raw(path: Path, columns: list[str] | None = None, **kw) -> pd.DataFrame:
    """Read a raw CSV as strings with snake_case headers.

    Everything is read as text so ids and zero-padded numbers survive;
    callers convert the columns they need.

    Args:
        path: The raw CSV file.
        columns: Snake_case names of the columns to keep; None keeps all.
        **kw: Passed on to `pandas.read_csv`.

    Returns:
        A DataFrame of strings with snake_case column names.
    """
    usecols = (lambda c: snake(c) in columns) if columns else None
    df = pd.read_csv(path, dtype=str, usecols=usecols, **kw)
    return df.rename(columns=snake)


def rows_per_year(df: pd.DataFrame, ds: Dataset) -> pd.Series:
    """Row counts by year for the data inventory.

    Args:
        df: The dataset as read by `read_raw`.
        ds: Its catalogue entry, which names the year or date column.

    Returns:
        Counts indexed by year (ascending); empty if the table has no time
        column. Rows with an unreadable year are dropped.
    """
    if ds.year_col:
        years = pd.to_numeric(df[ds.year_col], errors="coerce")
    elif ds.date_col:
        # format="mixed": SODA JSON and CSV export write dates differently.
        years = pd.to_datetime(df[ds.date_col], errors="coerce", format="mixed").dt.year
    else:
        return pd.Series(dtype="int64")
    return years.dropna().astype(int).value_counts().sort_index()


def sha256(path: Path, chunk: int = 1 << 20) -> str:
    """SHA-256 of a file, read in chunks so large downloads don't fill memory.

    Args:
        path: The file to hash.
        chunk: Bytes read per step.

    Returns:
        The hex digest, recorded in the manifest so a pull can be verified later.
    """
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def download(ds: Dataset, raw_dir: Path, pulled: date, timeout: int = 600) -> dict:
    """Stream one dataset to data/raw and return a manifest entry.

    Writes to a `.part` file first and renames it at the end, so a failed
    download never leaves a half file that looks complete.

    Args:
        ds: The dataset to download.
        raw_dir: Folder for raw downloads.
        pulled: Date stamped into the file name.
        timeout: Seconds to wait for the server before giving up.

    Returns:
        Manifest entry: key, id, title, url, date, file name, size and sha256.

    Raises:
        requests.HTTPError: If the portal answers with an error status.
    """
    import requests

    dest = raw_path(raw_dir, ds.key, pulled)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    url = csv_url(ds.socrata_id)
    with requests.get(url, stream=True, timeout=timeout, headers={"User-Agent": "yeg-growth-atlas"}) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for block in r.iter_content(1 << 20):
                f.write(block)
    tmp.replace(dest)
    return {
        "key": ds.key,
        "socrata_id": ds.socrata_id,
        "title": ds.title,
        "url": url,
        "pulled": pulled.isoformat(),
        "file": dest.name,
        "bytes": dest.stat().st_size,
        "sha256": sha256(dest),
    }


def write_manifest(entries: list[dict], path: Path) -> None:
    """Merge new entries into the manifest, keyed by file name.

    Args:
        entries: Manifest entries from `download`.
        path: The manifest JSON file; created if missing.
    """
    path = Path(path)
    old = json.loads(path.read_text()) if path.exists() else []
    by_file = {e["file"]: e for e in old}
    by_file.update({e["file"]: e for e in entries})
    path.write_text(json.dumps(sorted(by_file.values(), key=lambda e: e["file"]), indent=2))
