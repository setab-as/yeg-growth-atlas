"""Address and legal-description normalisation, so permits and assessments join.

Permits write `[SUITE, ]HOUSE - STREET NW` and `Plan 2420851 Blk 49 Lot 8A`;
assessments store house number and street separately and write
`Plan: 8023001  Block: 56  Lot: 7`. Everything here is pure string handling.
"""

from __future__ import annotations

import re

import pandas as pd

# Street-type abbreviations seen in Edmonton data -> full word used by the City.
STREET_TYPES = {
    "ST": "STREET", "AVE": "AVENUE", "AV": "AVENUE", "RD": "ROAD", "DR": "DRIVE",
    "BLVD": "BOULEVARD", "CRES": "CRESCENT", "CR": "CRESCENT", "CL": "CLOSE",
    "CT": "COURT", "PL": "PLACE", "LN": "LANE", "TRL": "TRAIL", "WY": "WAY",
    "HWY": "HIGHWAY", "GDNS": "GARDENS", "TERR": "TERRACE", "PT": "POINT",
}

_PERMIT_ADDR = re.compile(r"^(?:(?P<suite>[^,]+),\s*)?(?P<house>\d+[A-Z]?)\s*-\s*(?P<street>.+)$")


def street_key(street) -> str | None:
    """Canonical street name, so the two datasets' spellings match.

    Args:
        street: A street name such as "104 Ave NW" or "JASPER AVENUE NW".

    Returns:
        Upper case, single spaces, full street types and no leading zeros
        ("104 AVENUE NW"); None if `street` is blank or not text.
    """
    if not isinstance(street, str) or not street.strip():
        return None
    s = re.sub(r"[^A-Z0-9 ]+", " ", street.upper())
    words = [STREET_TYPES.get(w, w) for w in s.split()]
    words = [w.lstrip("0") or "0" if w.isdigit() else w for w in words]
    return " ".join(words)


def house_base(house) -> int | None:
    """Numeric part of a house number, ignoring a trailing letter.

    Garden and garage suites add a letter ('11204G'), so matching on the
    number alone finds the main house.

    Args:
        house: House number as text.

    Returns:
        The leading digits as an int ('11204G' -> 11204), or None if there are none.
    """
    if not isinstance(house, str):
        return None
    m = re.match(r"\s*(\d+)", house)
    return int(m.group(1)) if m else None


def address_key(house, street) -> str | None:
    """Join key for an address: house number and canonical street.

    Args:
        house: House number as text, possibly with a suite letter.
        street: Street name in any spelling `street_key` handles.

    Returns:
        "<HOUSE>|<STREET KEY>", e.g. "10230|104 AVENUE NW"; None if either part is missing.
    """
    s = street_key(street)
    h = house.strip().upper().lstrip("0") if isinstance(house, str) and house.strip() else None
    return f"{h}|{s}" if h and s else None


def parse_permit_address(addr) -> dict:
    """Split a permit address into its parts.

    Args:
        addr: Permit address such as "1203, 10180 - 104 STREET NW".

    Returns:
        Dict with `suite`, `house`, `house_base` and `street` (canonical);
        each is None where absent or when the address doesn't parse.
    """
    out = {"suite": None, "house": None, "house_base": None, "street": None}
    if not isinstance(addr, str):
        return out
    m = _PERMIT_ADDR.match(addr.strip().upper())
    if not m:
        return out
    out["suite"] = m["suite"].strip() if m["suite"] else None
    out["house"] = m["house"].lstrip("0") or "0"
    out["house_base"] = house_base(m["house"])
    out["street"] = street_key(m["street"])
    return out


_PLAN = re.compile(r"\bPLAN\s*:?\s*([A-Z0-9]+)")
_BLOCK = re.compile(r"\b(?:BLK|BLOCK)\s*:?\s*([A-Z0-9]+)")
_LOT = re.compile(r"\bLOTS?\s*:?\s*([A-Z0-9]+(?:-[A-Z0-9]+)?)")
_UNIT = re.compile(r"\bUNIT\s*:?\s*([A-Z0-9]+)")


def plan_key(legal) -> str | None:
    """Plan number from a legal description.

    Args:
        legal: Legal description in permit or assessment format.

    Returns:
        The plan number, e.g. '2420851'; None if there is no plan.
    """
    if not isinstance(legal, str):
        return None
    m = _PLAN.search(legal.upper())
    return m.group(1) if m else None


def legal_key(legal) -> str | None:
    """'PLAN|B<block>|L<lot>' or 'PLAN|U<unit>'; None if the description isn't a plan lot/unit.

    Condo common areas and quarter-section descriptions (e.g. 'SE-18-52-23-4')
    return None: they don't pin down one building.

    Args:
        legal: Legal description in permit or assessment format.

    Returns:
        'PLAN|B<block>|L<lot>' for a lot, 'PLAN|U<unit>' for a condo unit, or None.
    """
    if not isinstance(legal, str):
        return None
    s = legal.upper()
    p = _PLAN.search(s)
    if not p:
        return None
    u = _UNIT.search(s)
    if u:
        return f"{p.group(1)}|U{u.group(1)}"
    b, lot = _BLOCK.search(s), _LOT.search(s)
    if b and lot:
        return f"{p.group(1)}|B{b.group(1)}|L{lot.group(1)}"
    return None


def parse_permit_addresses(addr: pd.Series) -> pd.DataFrame:
    """`parse_permit_address` over a column of addresses.

    Args:
        addr: Series of permit addresses.

    Returns:
        DataFrame with `suite`, `house`, `house_base`, `street`, aligned to `addr.index`.
    """
    return pd.DataFrame([parse_permit_address(a) for a in addr], index=addr.index)
