"""Geocode building permits that have no coordinates, and measure the geocoder's accuracy.

    python scripts/geocode_permits.py tune     # accuracy on 2009–2018 permits (tuning set)
    python scripts/geocode_permits.py test     # accuracy on 2019–2024 permits: ONCE, result kept
    python scripts/geocode_permits.py fill     # place every permit; write data/processed/

Rules (methods, sets, 50 m / 90% pass mark) are fixed in docs/PLAN.md. The test
run writes docs/geocoder_test.json and refuses to run again if it exists, so the
first test result can't be silently replaced.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

from yeg_growth_atlas.geocode import accuracy, build_reference, geocode
from yeg_growth_atlas.opendata import latest_raw, read_raw

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
TEST_RESULT = ROOT / "docs" / "geocoder_test.json"

TUNE_YEARS = range(2009, 2019)
TEST_YEARS = range(2019, 2025)
WITHIN_M = 50
PASS_SHARE = 0.90

PERMIT_COLS = ["row_id", "permit_number", "permit_date", "year", "job_category", "building_type", "work_type",
               "units_added", "construction_value", "address", "legal_description", "neighbourhood",
               "latitude", "longitude"]


def reference() -> dict[str, pd.DataFrame]:
    """Geocoder lookup tables from every assessment year (2012–2026).

    Returns:
        The tables from `build_reference`.
    """
    cols = ["house_number", "street_name", "legal_description", "neighbourhood", "neighbourhood_name",
            "latitude", "longitude"]
    hist = read_raw(latest_raw(RAW, "assessment_hist"), cols).rename(columns={"neighbourhood_name": "neighbourhood"})
    cur = read_raw(latest_raw(RAW, "property_info_current"), cols)
    a = pd.concat([hist, cur], ignore_index=True)
    print(f"reference: {len(a):,} assessment rows (2012–2026)", flush=True)
    return build_reference(a)


def permits() -> pd.DataFrame:
    """Building permits from the latest pull, with numeric year and units.

    Returns:
        Permits with the PERMIT_COLS columns plus `units` (units added; 0 if
        blank; negative for demolitions).
    """
    p = read_raw(latest_raw(RAW, "building_permits"), PERMIT_COLS)
    p["year"] = pd.to_numeric(p["year"], errors="coerce").astype("Int64")
    p["units"] = pd.to_numeric(p["units_added"], errors="coerce").fillna(0)
    return p


def evaluate(p: pd.DataFrame, ref, years) -> dict:
    """Geocode permits that already have City coordinates and score the result.

    Args:
        p: Permits from `permits`.
        ref: Lookup tables from `reference`.
        years: Permit years to use (the tuning or test set).

    Returns:
        The `accuracy` dict plus "years" as a label like "2009–2018".
    """
    s = p[p["year"].isin(list(years)) & p["latitude"].notna()]
    got = geocode(s, ref)
    acc = accuracy(s["latitude"].astype(float), s["longitude"].astype(float), got, WITHIN_M)
    acc["years"] = f"{min(years)}–{max(years)}"
    return acc


def report(acc: dict) -> None:
    """Print an accuracy result against the pass mark.

    Args:
        acc: Result from `evaluate`.
    """
    print(f"years {acc['years']}: n={acc['n']:,}, within {WITHIN_M} m: {acc['share_within']:.1%} "
          f"(pass mark {PASS_SHARE:.0%})")
    print(acc["by_method"].to_string(index=False, float_format=lambda x: f"{x:.3f}"))


def fill(p: pd.DataFrame, ref) -> None:
    """Place permits without City coordinates and write the located permits.

    Keeps the City's own point where there is one (loc_method "city").
    Writes data/processed/building_permits_located.parquet and prints how
    many units each method placed, by year.

    Args:
        p: Permits from `permits`; changed in place (lat, lon, loc_method added).
        ref: Lookup tables from `reference`.
    """
    have = p["latitude"].notna()
    got = geocode(p[~have], ref)
    p["lat"] = pd.to_numeric(p["latitude"], errors="coerce")
    p["lon"] = pd.to_numeric(p["longitude"], errors="coerce")
    p["loc_method"] = "city"
    p.loc[~have, "lat"] = got["lat"]
    p.loc[~have, "lon"] = got["lon"]
    p.loc[~have, "loc_method"] = got["method"].fillna("none")

    PROC.mkdir(parents=True, exist_ok=True)
    out = PROC / "building_permits_located.parquet"
    p.drop(columns=["latitude", "longitude"]).to_parquet(out, index=False)

    miss = p[~have]
    print(f"permits missing coordinates: {len(miss):,} ({miss['units'].sum():,.0f} units)")
    t = (miss.groupby("loc_method")["units"].agg(["size", "sum"])
         .rename(columns={"size": "permits", "sum": "units"}))
    t["units_share"] = t["units"] / t["units"].sum()
    print(t.reindex(["address", "legal", "near_house", "plan", "neighbourhood", "none"]).dropna()
          .to_string(float_format=lambda x: f"{x:,.3f}"))
    by_year = (p.assign(m=p["loc_method"].map(
        lambda m: "city" if m == "city" else ("good" if m in ("address", "legal", "near_house") else "weak")))
        .pivot_table(index="year", columns="m", values="units", aggfunc="sum", fill_value=0))
    by_year = by_year.div(by_year.sum(axis=1), axis=0)
    print("\nshare of units by placement quality (city = City's own point):")
    print(by_year.to_string(float_format=lambda x: f"{x:.1%}"))
    print(f"wrote {out}")


def main() -> None:
    """Run the chosen mode: tune, test (once only) or fill."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["tune", "test", "fill"])
    mode = ap.parse_args().mode
    if mode == "test" and TEST_RESULT.exists():
        sys.exit(f"{TEST_RESULT.name} exists: the test set was already used. See docs/PLAN.md.")
    ref, p = reference(), permits()
    if mode == "tune":
        report(evaluate(p, ref, TUNE_YEARS))
    elif mode == "test":
        acc = evaluate(p, ref, TEST_YEARS)
        report(acc)
        TEST_RESULT.write_text(json.dumps({
            "run": date.today().isoformat(), "years": acc["years"], "n": acc["n"],
            "within_m": WITHIN_M, "share_within": round(acc["share_within"], 4),
            "pass_mark": PASS_SHARE, "passed": acc["share_within"] >= PASS_SHARE,
            "by_method": acc["by_method"].round(4).to_dict(orient="records"),
        }, indent=2))
        print(f"wrote {TEST_RESULT}")
    else:
        fill(p, ref)


if __name__ == "__main__":
    main()
