#!/usr/bin/env python3
"""Compare data/mileage-rates.json against the live IRS page.

Run on a schedule. Exits non-zero when the IRS publishes a rate this dataset
does not have yet, which is the signal to open a pull request.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

IRS_URL = "https://www.irs.gov/tax-professionals/standard-mileage-rates"
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "mileage-rates.json"

UA = (
    "Mozilla/5.0 (compatible; gig-tax-data/1.0; "
    "+https://github.com/gigwriteoffs/gig-tax-data)"
)


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_irs_rates(html: str) -> dict[str, float]:
    """Pull 'period label -> business rate' out of the IRS rate table."""
    text = re.sub(r"<[^>]+>", "|", html)
    text = re.sub(r"&nbsp;?", " ", text)
    found: dict[str, float] = {}

    # Rows look like: 2026 (July 1 - Dec. 31) | 76 | 14 | 23.5 | IR-...
    row = re.compile(
        r"(20\d{2}(?:\s*\([^)]*\))?|\d{1,2}/\d{1,2}/20\d{2}\s*-\s*\d{1,2}/\d{1,2}/20\d{2})"
        r"\s*\|+\s*(\d{2}(?:\.\d)?)\s*\|+\s*14\s*\|+\s*(\d{1,2}(?:\.\d)?)"
    )
    for m in row.finditer(text):
        label = re.sub(r"\s+", " ", m.group(1)).strip()
        found[label] = float(m.group(2))
    return found


def known_business_rates() -> set[tuple[int, float]]:
    doc = json.loads(DATA.read_text(encoding="utf-8"))
    return {(r["year"], float(r["business"])) for r in doc["rates"]}


def main() -> int:
    try:
        html = fetch(IRS_URL)
    except Exception as exc:  # noqa: BLE001 - a network failure is a real result here
        print(f"could not reach the IRS page: {exc}")
        return 2

    live = parse_irs_rates(html)
    if not live:
        print("could not parse any rates from the IRS page — the layout may have changed")
        return 2

    known = known_business_rates()
    missing: list[str] = []
    for label, rate in live.items():
        year_match = re.search(r"20\d{2}", label)
        if not year_match:
            continue
        year = int(year_match.group(0))
        if (year, rate) not in known:
            missing.append(f"{label}: {rate} cents/mile")

    print(f"parsed {len(live)} periods from irs.gov, dataset holds {len(known)} year/rate pairs")

    if missing:
        print("\nthe IRS lists rates this dataset does not have:\n")
        for m in sorted(missing):
            print(f"  {m}")
        print(f"\nupdate {DATA.relative_to(ROOT)} and the last_verified date.")
        return 1

    print("dataset is up to date with irs.gov")
    return 0


if __name__ == "__main__":
    sys.exit(main())
