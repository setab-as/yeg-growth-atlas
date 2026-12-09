"""The atlas measures: tax per account, real dollars, hex-year totals, ring shares.

Pure pandas / numpy. Reading files and joining layers lives in
scripts/build_measures.py.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# Assessment class names in the City data -> tax class in data/reference/tax_rates.csv.
CLASS_MAP = {
    "RESIDENTIAL": "residential",
    "OTHER RESIDENTIAL": "other_residential",
    "COMMERCIAL": "non_residential",
    "NON RESIDENTIAL": "non_residential",
    "FARMLAND": "farmland",
    "MA DERELICT RESIDENTIAL": "mature_area_derelict_residential",
    "DERELICT RESIDENTIAL": "mature_area_derelict_residential",
    # Taxed at the non-residential municipal rate (education at the residential rate).
    "NONRES MUNICIPAL/RES EDUCATION": "non_residential",
    "DESIGNATED IND PROPERTIES": "non_residential",
}

RESIDENTIAL_CLASSES = {"residential", "other_residential", "mature_area_derelict_residential"}


def rate_lookup(tax_rates: pd.DataFrame, levy: str = "municipal") -> dict[tuple[int, str], float]:
    """Tax rates as a lookup table for one levy.

    Args:
        tax_rates: data/reference/tax_rates.csv as read (columns tax_year,
            tax_class, levy, rate; strings are fine).
        levy: Which levy to keep, e.g. "municipal".

    Returns:
        Dict mapping (tax_year, tax_class) to the rate (tax per dollar of value).
    """
    t = tax_rates[tax_rates["levy"] == levy]
    return {(int(y), c): float(r) for y, c, r in zip(t["tax_year"], t["tax_class"], t["rate"])}


def account_tax(df: pd.DataFrame, rates: dict[tuple[int, str], float]) -> pd.Series:
    """Municipal tax per account: value × Σ class share × that year's class rate.

    A missing share on class 1 means 100%. An unknown class or missing rate
    gives NaN for that account, so gaps show up instead of becoming zero tax.
    This is tax at full rates: exemptions aren't in the data, so exempt
    property is taxed too (see docs/PLAN.md).

    Args:
        df: Accounts with year, assessed_value, assessment_class_1..3 and
            assessment_class_pct_1..3 (strings are fine).
        rates: Lookup from `rate_lookup`.

    Returns:
        Tax in dollars per account, aligned to `df.index`; NaN where unknown.
    """
    value = pd.to_numeric(df["assessed_value"], errors="coerce")
    year = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    rate_series = pd.Series(rates, dtype=float)
    rate_series.index = pd.MultiIndex.from_tuples(
        [(float(y), c) for y, c in rate_series.index]) if len(rate_series) else rate_series.index
    weighted_rate = pd.Series(0.0, index=df.index)
    known = pd.Series(True, index=df.index)
    for i in (1, 2, 3):
        cls = df.get(f"assessment_class_{i}")
        if cls is None:
            continue
        pct = pd.to_numeric(df.get(f"assessment_class_pct_{i}"), errors="coerce")
        if i == 1:
            pct = pct.fillna(100.0)
        present = cls.notna() & (pct > 0)
        tax_cls = cls.str.upper().str.strip().map(CLASS_MAP)
        key = pd.MultiIndex.from_arrays([year.astype("float"), tax_cls])
        r = pd.Series(rate_series.reindex(key).to_numpy(), index=df.index)
        known &= ~(present & r.isna())
        weighted_rate += np.where(present, pct.fillna(0) / 100 * r.fillna(0), 0.0)
    return (value * weighted_rate).where(known)


def is_residential(df: pd.DataFrame) -> pd.Series:
    """Whether each account is residential, by its main assessment class.

    Args:
        df: Accounts with an assessment_class_1 column.

    Returns:
        Boolean Series, True for any residential tax class (including other
        residential and derelict residential).
    """
    return df["assessment_class_1"].str.upper().str.strip().map(CLASS_MAP).isin(RESIDENTIAL_CLASSES)


def to_real(values, assessment_year, cpi: pd.Series, base_year: int):
    """Convert dollars to `base_year` dollars.

    An assessment for year N values the property on July 1 of N−1, so it is
    deflated with the CPI of N−1.

    Args:
        values: Dollar amounts.
        assessment_year: Assessment year of each amount (same length).
        cpi: Consumer price index, indexed by calendar year.
        base_year: Calendar year whose dollars to express the result in.

    Returns:
        Float array of amounts in `base_year` dollars.

    Raises:
        KeyError: If `base_year` is not in `cpi`.
    """
    y = pd.Series(np.asarray(assessment_year), dtype="Int64") - 1
    factor = cpi.loc[base_year] / y.map(cpi).astype(float)
    return np.asarray(values, dtype=float) * factor.to_numpy()


def hex_ids(lat, lon, res: int) -> np.ndarray:
    """H3 cell for each point.

    Args:
        lat: Latitudes (degrees).
        lon: Longitudes (degrees), same length.
        res: H3 resolution.

    Returns:
        Object array of cell ids; None where either coordinate is missing.
    """
    import h3

    out = np.empty(len(lat), dtype=object)
    for i, (a, b) in enumerate(zip(lat, lon)):
        out[i] = h3.latlng_to_cell(a, b, res) if pd.notna(a) and pd.notna(b) else None
    return out


def hex_year_sums(df: pd.DataFrame, value_cols: list[str], count_col: str = "n") -> pd.DataFrame:
    """Sum columns and count rows by hexagon and year.

    Rows with no hexagon are dropped. A group whose values are all missing
    sums to NaN, not 0.

    Args:
        df: Rows with h3 and year columns.
        value_cols: Columns to sum.
        count_col: Name for the row-count column.

    Returns:
        One row per (h3, year) with the sums and the count.
    """
    g = df.dropna(subset=["h3"]).groupby(["h3", "year"])
    out = g[value_cols].sum(min_count=1)
    out[count_col] = g.size()
    return out.reset_index()


def per_hectare(df: pd.DataFrame, cols: list[str], area_col: str = "area_ha") -> pd.DataFrame:
    """Add `<col>_per_ha` columns.

    Args:
        df: Table with the columns and an area column.
        cols: Columns to divide by area.
        area_col: Area column, in hectares.

    Returns:
        A copy of `df` with one `<col>_per_ha` column per input column.
    """
    out = df.copy()
    for c in cols:
        out[f"{c}_per_ha"] = out[c] / out[area_col]
    return out


def ring_shares(points: pd.DataFrame, weight: str, groups: list[str], within_m=(400, 800)) -> pd.DataFrame:
    """Share of each year's total lying within each distance of each station group.

    Args:
        points: Rows with year, the `weight` column and dist_<group> columns (metres).
        weight: Column to add up, e.g. "units_gross".
        groups: Station groups to measure, e.g. ["capital_metro", "vlse", "vlw"].
        within_m: Distances in metres.

    Returns:
        One row per (year, group, within_m) with the amount near the line
        (in a column named after `weight`), the city-wide total and the share
        (NaN when the year's total is 0).
    """
    rows = []
    for year, p in points.groupby("year"):
        total = p[weight].sum()
        for g in groups:
            d = p[f"dist_{g}"]
            for m in within_m:
                amount = p.loc[d <= m, weight].sum()
                rows.append({"year": year, "group": g, "within_m": m, weight: amount,
                             "citywide": total, "share": amount / total if total else np.nan})
    return pd.DataFrame(rows)
