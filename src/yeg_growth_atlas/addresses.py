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
    """Canonical street name: upper case, single spaces, full street types, no leading zeros."""
    if not isinstance(street, str) or not street.strip():
        return None
    s = re.sub(r"[^A-Z0-9 ]+", " ", street.upper())
    words = [STREET_TYPES.get(w, w) for w in s.split()]
    words = [w.lstrip("0") or "0" if w.isdigit() else w for w in words]
    return " ".join(words)


def house_base(house) -> int | None:
    """Numeric part of a house number: '11204G' -> 11204 (garden / garage suites add a letter)."""
    if not isinstance(house, str):
        return None
    m = re.match(r"\s*(\d+)", house)
    return int(m.group(1)) if m else None


def address_key(house, street) -> str | None:
    s = street_key(street)
    h = house.strip().upper().lstrip("0") if isinstance(house, str) and house.strip() else None
    return f"{h}|{s}" if h and s else None


def parse_permit_address(addr) -> dict:
    """Split a permit address into suite, house, house_base, street_key (None where absent)."""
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
    """Plan number only, e.g. '2420851'."""
    if not isinstance(legal, str):
        return None
    m = _PLAN.search(legal.upper())
    return m.group(1) if m else None


def legal_key(legal) -> str | None:
    """'PLAN|B<block>|L<lot>' or 'PLAN|U<unit>'; None if the description isn't a plan lot/unit.

    Condo common areas and quarter-section descriptions (e.g. 'SE-18-52-23-4')
    return None: they don't pin down one building.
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
    """Vectorised `parse_permit_address`, aligned to the input index."""
    return pd.DataFrame([parse_permit_address(a) for a in addr], index=addr.index)
