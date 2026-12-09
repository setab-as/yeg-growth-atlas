"""Download the two non-Socrata sources: OpenStreetMap LRT features and the City's VLW map.

    python scripts/pull_extra.py

- OpenStreetMap (Overpass API, ODbL): NAIT/Blatchford Market and Blatchford Gate
  stations, which the City's stop table doesn't have yet.
- City of Edmonton Valley Line West project map (Google My Maps embedded on
  edmonton.ca/valleylinewest), exported as KML: the 16 VLW stops and the track.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

BBOX = "53.39,-113.72,53.72,-113.27"
OVERPASS_QUERY = f"""[out:json][timeout:120];
(
  nwr["railway"~"^(station|halt|tram_stop)$"]({BBOX});
  nwr["construction:railway"~"station|tram_stop|halt"]({BBOX});
  nwr["railway"="construction"]["construction"~"light_rail|tram"]({BBOX});
  nwr["public_transport"="station"]["construction"]({BBOX});
);
out geom tags;"""

VLW_MAP_MID = "1s78pE99lwGtjs8ZBqgEch3I9gjs"
VLW_KML_URL = f"https://www.google.com/maps/d/kml?mid={VLW_MAP_MID}&forcekml=1"

HEADERS = {"User-Agent": "yeg-growth-atlas"}


def main() -> None:
    """Download today's OSM LRT features and the City's VLW map KML into data/raw."""
    today = date.today().isoformat()

    osm = RAW / "osm" / f"osm_lrt_{today}.json"
    osm.parent.mkdir(parents=True, exist_ok=True)
    r = requests.post("https://overpass-api.de/api/interpreter", data={"data": OVERPASS_QUERY},
                      headers=HEADERS, timeout=240)
    r.raise_for_status()
    osm.write_bytes(r.content)
    print(f"{osm.name}: {len(r.content) / 1e3:.0f} kB")

    kml = RAW / "city_vlw" / f"vlw_map_{today}.kml"
    kml.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(VLW_KML_URL, headers=HEADERS, timeout=120)
    r.raise_for_status()
    kml.write_bytes(r.content)
    print(f"{kml.name}: {len(r.content) / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
