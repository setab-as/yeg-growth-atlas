"""Download City of Edmonton open-data tables to data/raw (dated) and update the manifest.

    python scripts/pull.py                 # all datasets
    python scripts/pull.py lrt_stops ...   # some
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from yeg_growth_atlas.opendata import DATASETS, download, write_manifest

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"


def main() -> None:
    """Download the datasets named on the command line (default: all) and update the manifest.

    A dataset that fails to download is reported on stderr and skipped, so
    one bad table doesn't stop the rest.

    Raises:
        SystemExit: If a name isn't in DATASETS.
    """
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("keys", nargs="*", help=f"datasets to pull (default: all): {', '.join(DATASETS)}")
    args = p.parse_args()
    keys = args.keys or list(DATASETS)
    unknown = sorted(set(keys) - set(DATASETS))
    if unknown:
        p.error(f"unknown dataset(s): {', '.join(unknown)}")
    today = date.today()
    entries = []
    for k in keys:
        print(f"pulling {k} ...", flush=True)
        try:
            e = download(DATASETS[k], RAW, today)
        except Exception as exc:  # keep going; report at the end
            print(f"  FAILED: {exc}", file=sys.stderr, flush=True)
            continue
        print(f"  {e['bytes'] / 1e6:.1f} MB -> {e['file']}", flush=True)
        entries.append(e)
    write_manifest(entries, RAW / "manifest.json")


if __name__ == "__main__":
    main()
