"""Tests for addresses and geocode: parsing, join keys, method order and accuracy."""

import numpy as np
import pandas as pd
import pytest

from yeg_growth_atlas.addresses import (
    address_key,
    house_base,
    legal_key,
    parse_permit_address,
    plan_key,
    street_key,
)
from yeg_growth_atlas.geocode import accuracy, build_reference, geocode, haversine_m


def test_parse_permit_address_with_and_without_suite():
    """Permit addresses split into suite, house, house_base and street; bad input gives Nones."""
    assert parse_permit_address("BSMT, 7207 - 100 AVENUE NW") == {
        "suite": "BSMT", "house": "7207", "house_base": 7207, "street": "100 AVENUE NW"}
    p = parse_permit_address("11204G - 132 STREET NW")
    assert p["house"] == "11204G" and p["house_base"] == 11204 and p["suite"] is None
    assert parse_permit_address("26, 1030 - CONNELLY WAY SW")["street"] == "CONNELLY WAY SW"
    assert parse_permit_address(None)["street"] is None
    assert parse_permit_address("SOMEWHERE")["street"] is None


def test_street_key_expands_abbreviations_and_zeros():
    """Street types are spelled out and pure-number words lose leading zeros (but '073A' is kept)."""
    assert street_key("150 ST NW") == street_key("150 STREET NW") == "150 STREET NW"
    assert street_key("Casey Cres. SW") == "CASEY CRESCENT SW"
    assert street_key("073A STREET NW") == "073A STREET NW"  # not a pure number: left alone
    assert street_key("07 AVENUE SW") == "7 AVENUE SW"


def test_address_key_matches_assessment_and_permit_forms():
    """The permit and assessment forms of one address give the same key."""
    permit = parse_permit_address("10821 - 150 STREET NW")
    assert f"{permit['house']}|{permit['street']}" == address_key("10821", "150 ST NW")
    assert house_base("15687") == 15687 and house_base(None) is None


@pytest.mark.parametrize(
    "a, b",
    [
        ("Plan 2420851 Blk 49 Lot 8A", "Plan: 2420851  Block: 49  Lot: 8A"),
        ("Plan 2421579 Unit 46", "Plan: 2421579  Unit: 46"),
        ("Plan 3875P Blk 56 Lots 9-10", "Plan: 3875P  Block: 56  Lot: 9-10"),
    ],
)
def test_legal_key_joins_permit_and_assessment_spellings(a, b):
    """Permit and assessment spellings of one lot or unit give the same legal key.

    Args:
        a: Permit spelling.
        b: Assessment spelling.
    """
    assert legal_key(a) == legal_key(b) is not None


def test_legal_key_rejects_vague_descriptions():
    """Quarter sections and condo common areas get no legal key, though the plan number is still read."""
    assert legal_key("SE-18-52-23-4") is None
    assert legal_key("Condo Common Area (Plan 1324946)") is None
    assert plan_key("Condo Common Area (Plan 1324946)") == "1324946"


def _assess():
    """Five assessment rows covering every geocoding method.

    Returns:
        DataFrame in the shape `build_reference` expects.
    """
    return pd.DataFrame({
        "house_number": ["100", "110", "200", None, "300"],
        "street_name": ["MAIN STREET NW", "MAIN STREET NW", "OAK ROAD NW", None, "ELM WAY SW"],
        "legal_description": ["Plan: 111  Block: 1  Lot: 1", "Plan: 111  Block: 1  Lot: 2",
                              "Plan: 222  Block: 3  Lot: 4", "Plan: 222  Block: 3  Lot: 5",
                              "Plan: 333  Unit: 9"],
        "neighbourhood": ["Town", "Town", "Town", "Town", "Edge"],
        "latitude": ["53.50", "53.51", "53.52", "53.53", "53.60"],
        "longitude": ["-113.50", "-113.51", "-113.52", "-113.53", "-113.60"],
    })


def test_geocode_uses_methods_in_order():
    """Each permit is placed by the first method that matches, in the order fixed in docs/PLAN.md."""
    ref = build_reference(_assess())
    permits = pd.DataFrame({
        "address": ["100 - MAIN ST NW",          # exact address
                    "999 - NOWHERE ROAD NW",     # legal lot (222/3/5)
                    "112G - MAIN STREET NW",     # nearest house on same street (110)
                    "1 - NEW STREET NW",         # plan centroid (222)
                    "5 - NEW STREET NW",         # neighbourhood centroid
                    "5 - NEW STREET NW"],        # nothing
        "legal_description": ["x", "Plan 222 Blk 3 Lot 5", "x", "Plan 222 Blk 9 Lot 9", "x", "x"],
        "neighbourhood": ["TOWN", "TOWN", "TOWN", "TOWN", "EDGE", "NOWHERE"],
    })
    g = geocode(permits, ref)
    assert list(g["method"]) == ["address", "legal", "near_house", "plan", "neighbourhood", None]
    assert g.loc[0, "lat"] == pytest.approx(53.50)
    assert g.loc[1, "lat"] == pytest.approx(53.53)
    assert g.loc[2, "lat"] == pytest.approx(53.51)
    assert g.loc[3, "lat"] == pytest.approx(53.525)
    assert np.isnan(g.loc[5, "lat"])


def test_near_house_respects_max_gap():
    """A house number further than NEAR_HOUSE_MAX from any known house isn't placed."""
    ref = build_reference(_assess())
    g = geocode(pd.DataFrame({"address": ["160 - MAIN STREET NW"], "legal_description": ["x"],
                              "neighbourhood": ["NOWHERE"]}), ref)
    assert g.loc[0, "method"] is None


def test_haversine_and_accuracy():
    """Distances are right in metres, and unmatched permits count as misses."""
    # 0.001 deg latitude ~ 111 m
    assert haversine_m(53.5, -113.5, 53.501, -113.5) == pytest.approx(111.2, abs=0.5)
    got = pd.DataFrame({"lat": [53.5, 53.501, np.nan], "lon": [-113.5, -113.5, np.nan],
                        "method": ["address", "plan", None]})
    acc = accuracy([53.5, 53.5, 53.5], [-113.5, -113.5, -113.5], got)
    assert acc["n"] == 3 and acc["share_within"] == pytest.approx(1 / 3)
