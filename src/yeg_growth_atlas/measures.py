"""The atlas measures: tax per account, real dollars, area-year totals, ring shares.

Areas are H3 hexagons or neighbourhoods; the same functions serve both.
Pure pandas / numpy (geopandas for the point-in-polygon join). Reading files
lives in scripts/build_measures.py and scripts/build_neighbourhoods.py.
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

# Below this real value per hectare in 2012 (2025 dollars) an area was essentially
# unbuilt, so a % change since 2012 would divide by almost nothing.
MIN_VALUE_PER_HA_FOR_CHANGE = 100_000

ACCOUNT_SUMS = ["value", "value_real", "tax_muni", "value_res", "value_nonres", "n_res"]
PERMIT_SUMS = ["units_gross", "units_removed", "units_net", "permits_adding"]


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


def account_measures(a: pd.DataFrame, rates: dict[tuple[int, str], float], cpi: pd.Series,
                     base_year: int) -> pd.DataFrame:
    """Add tax, real value and residential columns to assessment accounts.

    Args:
        a: Accounts with year, value, assessed_value and the class columns.
        rates: Lookup from `rate_lookup`.
        cpi: Consumer price index, indexed by calendar year.
        base_year: Calendar year whose dollars `value_real` is in.

    Returns:
        `a` with tax_muni, value_real, res, value_res, value_nonres and n_res
        added (changed in place and returned).
    """
    a["tax_muni"] = account_tax(a, rates)
    a["value_real"] = to_real(a["value"], a["year"], cpi, base_year)
    a["res"] = is_residential(a)
    a["value_res"] = a["value"].where(a["res"], 0)
    a["value_nonres"] = a["value"].where(~a["res"], 0)
    a["n_res"] = a["res"].astype(int)
    return a


def likely_exempt_share(a: pd.DataFrame, key: str, zones: set[str], year: int = 2023) -> pd.Series:
    """Share of each area's value on zones where most tax-exempt property sits.

    The open data includes tax-exempt property (hospitals, schools, government,
    federal/provincial land) with no exemption flag, so this is a proxy.
    2023 is the last year before the 2024 Zoning Bylaw renamed zones.

    Args:
        a: Accounts with year, zoning, value and the `key` column.
        key: Area column, e.g. "h3" or "neighbourhood".
        zones: Zoning codes to count, e.g. {"US", "AJ"}.
        year: Assessment year whose zoning to use.

    Returns:
        Series indexed by area, named likely_exempt_share_<year>.
    """
    z = a[a["year"] == year]
    flag = z.assign(v_ex=z["value"].where(z["zoning"].isin(zones), 0)).groupby(key)[["v_ex", "value"]].sum()
    return (flag["v_ex"] / flag["value"]).rename(f"likely_exempt_share_{year}")


def hex_year_sums(df: pd.DataFrame, value_cols: list[str], count_col: str = "n", key: str = "h3") -> pd.DataFrame:
    """Sum columns and count rows by area (hexagon by default) and year.

    Rows with no area are dropped. A group whose values are all missing
    sums to NaN, not 0.

    Args:
        df: Rows with the `key` and year columns.
        value_cols: Columns to sum.
        count_col: Name for the row-count column.
        key: Area column, e.g. "h3" or "neighbourhood".

    Returns:
        One row per (area, year) with the sums and the count.
    """
    g = df.dropna(subset=[key]).groupby([key, "year"])
    out = g[value_cols].sum(min_count=1)
    out[count_col] = g.size()
    return out.reset_index()


def area_year_table(areas: pd.Series, account_sums: pd.DataFrame, permit_sums: pd.DataFrame,
                    years, key: str = "h3") -> pd.DataFrame:
    """One row per area per year, with assessment and permit sums filled in.

    Permit counts are 0 where nothing was permitted. Assessment sums are 0
    where an area had no accounts, but stay missing before 2012, when there
    is no assessment data.

    Args:
        areas: Area ids (h3 cells or neighbourhood names).
        account_sums: `hex_year_sums` of the ACCOUNT_SUMS columns, count n_accounts.
        permit_sums: `hex_year_sums` of the PERMIT_SUMS columns, count n_permits.
        years: Years to include.
        key: Area column name.

    Returns:
        DataFrame with key, year, the ACCOUNT_SUMS and PERMIT_SUMS columns,
        n_accounts and n_permits.
    """
    grid = pd.MultiIndex.from_product([areas, years], names=[key, "year"]).to_frame(index=False)
    t = grid.merge(account_sums, on=[key, "year"], how="left").merge(permit_sums, on=[key, "year"], how="left")
    for c in [*PERMIT_SUMS, "n_permits"]:
        t[c] = t[c].fillna(0)
    assessed = t["year"] >= 2012
    for c in [*ACCOUNT_SUMS, "n_accounts"]:
        t.loc[assessed, c] = t.loc[assessed, c].fillna(0)
    return t


def area_summary(area_year: pd.DataFrame, key: str = "h3") -> pd.DataFrame:
    """One row per area with the summary fields used on the maps.

    Args:
        area_year: Output of `area_year_table` plus area_ha, the per-hectare
            columns from `per_hectare` and likely_exempt_share_2023.
        key: Area column name.

    Returns:
        DataFrame indexed by area with 2012 and 2026 value per hectare, real
        change since 2012 (only where the area was built up in 2012), tax at
        full rates per hectare, accounts, new homes by period, the
        likely-exempt share and gross new homes per hectare 2016–2026.
    """
    y = area_year.set_index([key, "year"])

    def pick(col: str, year: int) -> pd.Series:
        """One column for one year, indexed by area.

        Args:
            col: Column of `area_year`.
            year: Year to take.

        Returns:
            Series indexed by area.
        """
        return y.xs(year, level="year")[col]

    s = pd.DataFrame(index=area_year[key].drop_duplicates())
    s["value_per_ha_2012"] = pick("value_per_ha", 2012)
    s["value_per_ha_2026"] = pick("value_per_ha", 2026)
    s["value_real_per_ha_2012"] = pick("value_real_per_ha", 2012)
    built_2012 = s["value_real_per_ha_2012"] >= MIN_VALUE_PER_HA_FOR_CHANGE
    s["value_real_chg_pct_2012_2026"] = ((s["value_per_ha_2026"] / s["value_real_per_ha_2012"] - 1) * 100) \
        .where(built_2012)
    s["tax_full_rate_per_ha_2026"] = pick("tax_muni_per_ha", 2026)
    s["accounts_2026"] = pick("n_accounts", 2026)
    early = area_year[area_year["year"].between(2009, 2015)].groupby(key)
    late = area_year[area_year["year"].between(2016, 2026)].groupby(key)
    s["units_gross_2009_2015"] = early["units_gross"].sum()
    s["units_gross_2016_2026"] = late["units_gross"].sum()
    s["units_net_2009_2026"] = area_year.groupby(key)["units_net"].sum()
    s["units_gross_per_ha_2016_2026"] = s["units_gross_2016_2026"] / pick("area_ha", 2026)
    s["likely_exempt_share_2023"] = pick("likely_exempt_share_2023", 2023)
    s.index.name = key
    return s


def points_in_polygons(lon, lat, polygons, name_col: str) -> np.ndarray:
    """Name of the polygon each point falls in.

    Repeated coordinates are looked up once, which matters for assessments
    (the same account appears every year).

    Args:
        lon: Longitudes (degrees).
        lat: Latitudes (degrees), same length.
        polygons: GeoDataFrame in EPSG:4326 with non-overlapping polygons.
        name_col: Column of `polygons` to return.

    Returns:
        Object array of names; None where a point is missing or in no polygon.
    """
    import geopandas as gpd

    pts = pd.DataFrame({"lon": np.asarray(lon, dtype=float), "lat": np.asarray(lat, dtype=float)})
    u = pts.dropna().drop_duplicates().reset_index(drop=True)
    g = gpd.GeoDataFrame(u, geometry=gpd.points_from_xy(u["lon"], u["lat"]), crs="EPSG:4326")
    hit = gpd.sjoin(g, polygons[[name_col, "geometry"]].to_crs("EPSG:4326"), how="left", predicate="within")
    hit = hit[~hit.index.duplicated()]  # a point on a shared edge: keep the first polygon
    u["name"] = hit[name_col].to_numpy()
    out = pts.merge(u, on=["lon", "lat"], how="left")["name"].to_numpy(dtype=object)
    return np.where(pd.isna(out), None, out)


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
